from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.staged_network_effects import (
    UNLOCK_THRESHOLD_MIN,
    VIRAL_PEAK_THRESHOLD,
    build_partner_specific_preference_heat,
    build_school_staged_network_status,
)
from exchange_info.university_registry import SUPPORTED_UNIVERSITIES


def test_fresh_state_has_zero_fabricated_counts_and_connections(tmp_path: Path) -> None:
    """Fresh state must never fabricate plan counts, preference heat, or admitted students."""
    client = TestClient(create_app(data_dir=tmp_path))

    for school_id in ("ntu", "nccu", "cgu", "ntpu"):
        resp = client.get("/network-effects/status", params={"school": school_id})
        assert resp.status_code == 200
        status = resp.json()
        assert status["school_id"] == school_id
        assert status["active_plan_count"] == 0
        assert status["stage"] == "solo_tools_only"
        assert status["preference_heat_unlocked"] is False
        assert status["plans_needed_to_unlock"] == UNLOCK_THRESHOLD_MIN
        for item in status["partner_preference_heat"]:
            assert item["heat_unlocked"] is False
            assert item["total_interested_count"] is None
            assert item["first_choice_count"] is None
            assert item["second_or_third_choice_count"] is None
            assert item["anonymous_applicant_tags"] == []

    catalog_resp = client.get("/network-effects/catalog")
    assert catalog_resp.status_code == 200
    catalog = catalog_resp.json()
    assert catalog["unlock_threshold_min"] == UNLOCK_THRESHOLD_MIN
    assert catalog["viral_peak_threshold"] == VIRAL_PEAK_THRESHOLD
    assert catalog["unlocked_heat_school_count"] == 0
    assert catalog["solo_stage_school_count"] == len(SUPPORTED_UNIVERSITIES)
    assert all(school["active_plan_count"] == 0 for school in catalog["schools"])
    assert {school["school_id"] for school in catalog["schools"]} == {
        school.id for school in SUPPORTED_UNIVERSITIES
    }

    for country, institution, home in (
        ("japan", "waseda-university", "ntu"),
        ("germany", "technical-university-of-munich", "nccu"),
        ("germany", "lmu-munich", "cgu"),
        ("netherlands", "utrecht-university", "ntu"),
    ):
        page_resp = client.get(
            f"/cross-school-partners/{country}/{institution}",
            params={"home": home},
        )
        assert page_resp.status_code == 200
        page_data = page_resp.json()
        assert page_data["selected_home_network_status"]["active_plan_count"] == 0
        assert page_data["selected_home_network_status"]["preference_heat_unlocked"] is False
        assert page_data["selected_home_partner_heat"]["heat_unlocked"] is False
        assert page_data["selected_home_partner_heat"]["total_interested_count"] is None
        connect = page_data["admitted_student_connect"]
        assert connect["admitted_count"] == 0
        assert connect["connections"] == []
        assert connect["participating_home_schools"] == []
        assert "目前尚無本屆錄取生報到" in connect["dcard_admission_wave_post_template"]
        assert "交換生 A 同學" not in connect["dcard_admission_wave_post_template"]


def test_cold_start_protection_for_2_people_never_shows_zero_applicants(tmp_path: Path) -> None:
    """If a school only has 2 plans, never show '目前 0 人填志願' and highlight 3 solo tools."""
    status = build_school_staged_network_status("cgu", data_dir=tmp_path, override_plan_count=2)
    assert status.stage == "solo_tools_only"
    assert status.preference_heat_unlocked is False
    assert status.active_plan_count == 2
    assert status.unlock_threshold_min == UNLOCK_THRESHOLD_MIN
    assert status.plans_needed_to_unlock == 28
    assert len(status.solo_tool_pillars) == 3
    pillar_ids = [p.pillar_id for p in status.solo_tool_pillars]
    assert pillar_ids == [
        "cross_school_partner_page",
        "deadline_calendar_hook",
        "study_plan_workbench",
    ]
    for item in status.partner_preference_heat:
        assert item.heat_unlocked is False
        assert item.total_interested_count is None
        assert item.first_choice_count is None
        assert item.second_or_third_choice_count is None
        assert item.anonymous_applicant_tags == []
        assert "0 人填志願" not in item.competition_status_label

    _, heat = build_partner_specific_preference_heat(
        home_school="cgu",
        country_slug="germany",
        institution_slug="technical-university-of-munich",
        partner_name_zh="慕尼黑工業大學",
        partner_name_en="Technical University of Munich",
        country_name_zh="德國",
        quota_hint="校級交換約 2–4 名",
        data_dir=tmp_path,
        override_plan_count=2,
    )
    assert heat.heat_unlocked is False
    assert heat.total_interested_count is None
    assert heat.first_choice_count is None
    assert heat.second_or_third_choice_count is None
    assert heat.anonymous_applicant_tags == []
    assert "0 人填志願" not in heat.competition_status_label


@pytest.mark.parametrize("quota", ["2", "名額條件" * 100])
@pytest.mark.parametrize("plan_count", [2, 30])
def test_partner_heat_preserves_valid_agreement_quota_bounds(tmp_path: Path, quota: str, plan_count: int) -> None:
    _, heat = build_partner_specific_preference_heat(
        home_school="cgu",
        country_slug="japan",
        institution_slug="example-university",
        partner_name_zh="測試大學",
        partner_name_en="Example University",
        country_name_zh="日本",
        quota_hint=quota,
        data_dir=tmp_path,
        override_plan_count=plan_count,
    )
    assert heat.quota_hint == quota
    assert heat.heat_unlocked is (plan_count >= UNLOCK_THRESHOLD_MIN)
    if heat.heat_unlocked:
        # Even when unlocked via override_plan_count, counts/tags remain strictly real (0 / [] on fresh state).
        assert heat.total_interested_count == 0
        assert heat.first_choice_count == 0
        assert heat.second_or_third_choice_count == 0
        assert heat.anonymous_applicant_tags == []


def test_dynamic_unlock_from_zero_to_30_real_signals_with_exact_counts(tmp_path: Path) -> None:
    """Submitting 30 real signals unlocks heat with exact persisted counts and tags (zero synthetic offsets)."""
    client = TestClient(create_app(data_dir=tmp_path))

    initial_resp = client.get("/network-effects/status", params={"school": "ntpu"})
    assert initial_resp.status_code == 200
    initial = initial_resp.json()
    assert initial["school_id"] == "ntpu"
    assert initial["active_plan_count"] == 0
    assert initial["stage"] == "solo_tools_only"
    assert initial["preference_heat_unlocked"] is False
    assert initial["plans_needed_to_unlock"] == 30

    payload = {}
    # Submit 20 real signals choosing Waseda #1 and TUM #2
    for idx in range(1, 21):
        post_resp = client.post(
            "/network-effects/preference-signal",
            json={
                "home_school": "ntpu",
                "first_choice_partner": "Waseda University",
                "second_choice_partner": "Technical University of Munich",
                "college_or_major": "商學院",
                "language_score_tag": "日檢 N1",
            },
        )
        assert post_resp.status_code == 200
        payload = post_resp.json()
        assert payload["active_plan_count"] == idx
        assert payload["preference_heat_unlocked"] is False

    # Submit 9 more signals choosing TUM #1 (total = 29 -> still locked)
    for idx in range(21, 30):
        post_resp = client.post(
            "/network-effects/preference-signal",
            json={
                "home_school": "ntpu",
                "first_choice_partner": "Technical University of Munich",
                "college_or_major": "工學院",
                "language_score_tag": "托福 96",
            },
        )
        assert post_resp.status_code == 200
        payload = post_resp.json()
        assert payload["active_plan_count"] == idx
        assert payload["preference_heat_unlocked"] is False
        assert payload["plans_needed_to_unlock"] == 30 - idx

    # 30th real signal unlocks preference_heat_active with exact real counts!
    post_resp = client.post(
        "/network-effects/preference-signal",
        json={
            "home_school": "ntpu",
            "first_choice_partner": "Technical University of Munich",
            "college_or_major": "工學院",
            "language_score_tag": "托福 96",
        },
    )
    assert post_resp.status_code == 200
    payload = post_resp.json()
    assert payload["active_plan_count"] == 30
    assert payload["preference_heat_unlocked"] is True
    assert payload["stage"] == "preference_heat_active"
    assert payload["plans_needed_to_unlock"] == 0

    by_slug = {item["institution_slug"]: item for item in payload["partner_preference_heat"]}
    waseda = by_slug["waseda-university"]
    assert waseda["heat_unlocked"] is True
    assert waseda["first_choice_count"] == 20
    assert waseda["second_or_third_choice_count"] == 0
    assert waseda["total_interested_count"] == 20
    assert waseda["anonymous_applicant_tags"] == ["商學院 · 日檢 N1"]

    tum = by_slug["technical-university-of-munich"]
    assert tum["heat_unlocked"] is True
    assert tum["first_choice_count"] == 10
    assert tum["second_or_third_choice_count"] == 20
    assert tum["total_interested_count"] == 30
    assert set(tum["anonymous_applicant_tags"]) == {"工學院 · 托福 96", "商學院 · 日檢 N1"}

    lmu = by_slug["lmu-munich"]
    assert lmu["heat_unlocked"] is True
    assert lmu["first_choice_count"] == 0
    assert lmu["second_or_third_choice_count"] == 0
    assert lmu["total_interested_count"] == 0
    assert lmu["anonymous_applicant_tags"] == []

    # 20 additional real signals reach VIRAL_PEAK_THRESHOLD (50)
    for _ in range(20):
        post_resp = client.post(
            "/network-effects/preference-signal",
            json={
                "home_school": "ntpu",
                "first_choice_partner": "Waseda University",
            },
        )
        assert post_resp.status_code == 200
        payload = post_resp.json()
    assert payload["active_plan_count"] == VIRAL_PEAK_THRESHOLD
    assert payload["stage"] == "viral_final_week"
    assert "/partners?home=ntpu" in payload["viral_last_week_share_body"]


def test_partner_page_upper_preference_heat_and_lower_admitted_connect(tmp_path: Path) -> None:
    """Fresh partner page renders locked clean UI + honest empty state; unlocks after real data."""
    client = TestClient(create_app(data_dir=tmp_path))

    # Fresh state: both CGU and NTU are locked (0 plans) and admitted connect is empty (0 students)
    for home in ("cgu", "ntu"):
        html_resp = client.get(
            "/partners/germany/technical-university-of-munich",
            params={"home": home},
        )
        assert html_resp.status_code == 200
        html = html_resp.text
        assert 'id="preference-heat"' in html
        assert 'data-school-stage="solo_tools_only"' in html
        assert 'id="cs-heat-state-box"' in html
        assert "cs-heat-locked-box" in html
        assert "單人工具" in html
        assert 'id="admitted-connect"' in html
        assert 'id="cs-admitted-connect-grid"' in html
        assert 'id="cs-admitted-connect-form"' in html
        assert "本屆「慕尼黑工業大學」錄取生跨校連線" in html
        assert "目前尚無本屆錄取生報到，成為第一位跨校連線同學" in html
        # Clean minimal UI: no verbose gray note blocks and no unnecessary Dcard copy buttons when locked/empty
        assert "cs-anti-cold-start-note" not in html
        assert "cs-privacy-banner" not in html
        assert 'id="cs-btn-copy-viral-heat"' not in html
        assert 'id="cs-btn-copy-dcard-admitted-post"' not in html
        # Zero fabricated student aliases
        assert "交換生 A 同學" not in html
        assert "臺大電資 K 同學" not in html

    # Unlock NTU with 30 real signals for TUM and register 1 real admitted student
    for _ in range(30):
        res = client.post(
            "/network-effects/preference-signal",
            json={
                "home_school": "ntu",
                "first_choice_partner": "Technical University of Munich",
                "college_or_major": "電機資訊學院",
            },
        )
        assert res.status_code == 200

    reg_resp = client.post(
        "/network-effects/admitted-connect",
        json={
            "home_school": "ntu",
            "country": "germany",
            "institution": "technical-university-of-munich",
            "exchange_term": "115-1（2026 秋季班）",
            "display_alias": "臺大電機真實報到同學",
            "major_or_college": "電機資訊學院",
            "looking_for_tags": ["合租找房"],
            "intro_note_zh": "剛收到校內提名，想找同屆赴慕尼黑交換的同學討論宿舍。",
        },
    )
    assert reg_resp.status_code == 201

    page_json_resp = client.get(
        "/cross-school-partners/germany/technical-university-of-munich",
        params={"home": "ntu"},
    )
    assert page_json_resp.status_code == 200
    page_data = page_json_resp.json()
    assert page_data["selected_home_network_status"]["school_id"] == "ntu"
    assert page_data["selected_home_network_status"]["active_plan_count"] == 30
    assert page_data["selected_home_network_status"]["stage"] == "preference_heat_active"
    assert page_data["selected_home_network_status"]["preference_heat_unlocked"] is True
    assert page_data["selected_home_partner_heat"]["heat_unlocked"] is True
    assert page_data["selected_home_partner_heat"]["first_choice_count"] == 30
    assert page_data["selected_home_partner_heat"]["total_interested_count"] == 30
    assert page_data["selected_home_partner_heat"]["anonymous_applicant_tags"] == ["電機資訊學院"]
    assert page_data["admitted_student_connect"]["admitted_count"] == 1
    assert page_data["admitted_student_connect"]["participating_home_schools"] == ["臺大"]

    from exchange_info.models import (
        AdmittedStudentConnectHub,
        PartnerPreferenceHeatItem,
        SchoolStagedNetworkStatus,
    )
    from exchange_info.staged_network_effects import (
        render_admitted_student_connect_lower_html,
        render_partner_network_effects_upper_html,
    )

    upper_html = render_partner_network_effects_upper_html(
        SchoolStagedNetworkStatus.model_validate(page_data["selected_home_network_status"]),
        PartnerPreferenceHeatItem.model_validate(page_data["selected_home_partner_heat"]),
    )
    lower_html = render_admitted_student_connect_lower_html(
        AdmittedStudentConnectHub.model_validate(page_data["admitted_student_connect"]),
        "ntu",
    )
    assert 'data-school-stage="preference_heat_active"' in upper_html
    assert "cs-heat-unlocked-box" in upper_html
    assert "cs-anti-cold-start-note" not in upper_html
    assert 'id="cs-btn-copy-viral-heat"' in upper_html
    assert "30 人" in upper_html
    assert 'id="cs-btn-copy-dcard-admitted-post"' in lower_html
    assert "臺大電機真實報到同學" in lower_html
    assert "目前尚無本屆錄取生報到，成為第一位跨校連線同學" not in lower_html


def test_admitted_student_connect_registration_and_pii_guard(tmp_path: Path) -> None:
    """Admitted count increments from 0 to 1 upon real registration, and PII is rejected with 422."""
    client = TestClient(create_app(data_dir=tmp_path))

    before_resp = client.get("/network-effects/admitted-connect/germany/technical-university-of-munich")
    assert before_resp.status_code == 200
    before_hub = before_resp.json()
    assert before_hub["admitted_count"] == 0
    assert before_hub["connections"] == []
    assert before_hub["participating_home_schools"] == []

    create_resp = client.post(
        "/network-effects/admitted-connect",
        json={
            "home_school": "cgu",
            "country": "germany",
            "institution": "technical-university-of-munich",
            "exchange_term": "115-1（2026 秋季班）",
            "display_alias": "長庚醫技 L 同學",
            "major_or_college": "醫學院醫學生物技術暨檢驗學系",
            "looking_for_tags": ["合租找房", "同班機／接機"],
            "intro_note_zh": "已收到長庚校內錄取通知，想找慕尼黑合租室友與一起從桃園飛慕尼黑的旅伴！",
        },
    )
    assert create_resp.status_code == 201
    hub = create_resp.json()
    assert hub["admitted_count"] == 1
    assert len(hub["connections"]) == 1
    assert hub["participating_home_schools"] == ["長庚"]
    assert any("長庚校內錄取通知" in c["intro_note_zh"] for c in hub["connections"])

    # Reject LINE ID / phone / email in intro_note_zh
    pii_resp = client.post(
        "/network-effects/admitted-connect",
        json={
            "home_school": "ntu",
            "country": "germany",
            "institution": "technical-university-of-munich",
            "exchange_term": "115-1（2026 秋季班）",
            "display_alias": "臺大資工同學",
            "major_or_college": "電機資訊學院",
            "looking_for_tags": ["合租找房"],
            "intro_note_zh": "加我 line id: abc12345 或打 0912-345-678 聯絡",
        },
    )
    assert pii_resp.status_code == 422

    after_resp = client.get("/network-effects/admitted-connect/germany/technical-university-of-munich")
    assert after_resp.status_code == 200
    assert after_resp.json()["admitted_count"] == 1


def test_social_media_launch_drafts_action4_section_present() -> None:
    drafts_path = Path(__file__).resolve().parents[1] / "docs" / "social-media-launch-drafts.md"
    content = drafts_path.read_text(encoding="utf-8")
    assert "行動 4：疊加網路效應" in content
    assert "本屆錄取生跨校連線" in content
    assert "#preference-heat" in content
    assert "#admitted-connect" in content
    assert "全台第一" not in content
