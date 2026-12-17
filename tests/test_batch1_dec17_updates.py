"""Regression tests for 2026-12-17 official outbound exchange updates across batch-1 schools."""

from __future__ import annotations

from datetime import datetime, timezone

from exchange_info import (
    ccu_student_view,
    cgu_1161_intake,
    cgu_catalogue,
    fju_dec17_updates,
    fju_student_view,
    ncu_student_view,
    ntpu_student_view,
    ntu_dec17_updates,
    ntu_student_view,
    scu_student_view,
    student_view,
    tku_dec17_updates,
    tku_student_view,
)

DEC17 = datetime(2026, 12, 17, 2, 0, tzinfo=timezone.utc)


def test_cgu_dec17_xuehai_and_ecam_lasalle_dual_degree() -> None:
    dash = student_view.build_student_dashboard(
        [],
        fetch_partner_sheets=False,
        fetch_regulation_rules=False,
        reference_time=DEC17,
    )
    assert dash.application_periods[2].status.value == "open"
    sch_text = "\n".join(item.title + " " + " ".join(item.details) for item in dash.scholarship_info)
    assert "116 年學海系列計畫甄選" in sch_text
    assert "2027/02/01" in sch_text and "2027/03/02" in sch_text and "2027/03/10" in sch_text
    assert any(s.source_url == cgu_1161_intake.XUEHAI_116_NOTICE for s in dash.sources)

    snap = cgu_catalogue.json.loads(cgu_catalogue.BUNDLED_SNAPSHOT.read_text(encoding="utf-8"))
    partners = cgu_catalogue.validate_snapshot(snap)
    assert len(partners) == 78
    ecam = next(p for p in partners if "ECAM LaSalle" in p.school_name)
    assert "雙學位" in ecam.program_type and len(ecam.program_options) == 2


def test_ntpu_dec17_mobility_grant_and_predeparture() -> None:
    dash = ntpu_student_view.build_ntpu_student_dashboard(partner_universities=[], reference_time=DEC17)
    info = ntpu_student_view.ntpu_exchange_info(partners=[])
    assert dash.last_checked == DEC17
    sch_text = "\n".join(item.title + " " + " ".join(item.details) for item in dash.scholarship_info)
    assert "深化國際移動專業學習" in sch_text and "2027/02/26" in sch_text
    assert ntpu_student_view.NTPU_116_MOBILITY_GRANT_URL in info.source_urls
    assert any("深化國際移動專業學習" in p.title for p in ntpu_student_view.ntpu_processed_pages())


def test_ntu_dec17_finalized_292_roster_stage2_and_scholarship() -> None:
    payload = ntu_dec17_updates.validate_ntu_dec17_snapshot()
    assert payload["counts"]["partners_total"] == 292
    assert payload["counts"]["positive_quota_schools"] == 249
    assert payload["counts"]["zero_quota_schools"] == 42
    assert payload["counts"]["blank_quota_schools"] == 1

    overlay = ntu_dec17_updates.apply_dec17_partner_view(ntu_student_view.fetch_ntu_partner_universities())
    assert len(overlay) == 292
    assert sum(p.availability_status == "open" for p in overlay) == 249
    assert any("哈里發大學" in p.school_name for p in overlay)
    assert any("新烏茲別克大學" in p.school_name for p in overlay)

    dash = ntu_student_view.build_ntu_student_dashboard(reference_time=datetime.fromisoformat("2026-12-17T17:00:00+08:00"))
    assert dash.last_checked == DEC17
    stage2 = next(p for p in dash.application_periods if p.title == "第二階段志願選填")
    assert stage2.status.value == "open"
    assert ntu_dec17_updates.STAGE2_REMAIN_URL in " ".join(stage2.details)
    assert any("希望出航" in item.title and "獲獎名單" in item.title for item in dash.scholarship_info)


def test_ccu_dec17_briefing_and_spring2027_prelim_results() -> None:
    dash = ccu_student_view.build_ccu_student_dashboard(partner_universities=[], reference_time=DEC17)
    info = ccu_student_view.ccu_exchange_info(partners=[])
    assert dash.last_checked == DEC17
    sch_text = "\n".join(item.title + " " + " ".join(item.details) for item in dash.scholarship_info)
    assert "116 學海" in sch_text and "NT$5 萬～10 萬元" in sch_text
    assert any("406-1008-96864" in u for u in info.source_urls)
    assert any("406-1008-98595" in u for u in info.source_urls)


def test_ncu_dec17_ust_exchange_and_116_xuehai_sizhu() -> None:
    from pathlib import Path
    from exchange_info.models import ProcessedPage

    pages_bytes = Path("src/exchange_info/official_data/ncu/pages.jsonl").read_bytes()
    assert b"\xe2\x80\xa8" not in pages_bytes and b"\xe2\x80\xa9" not in pages_bytes
    lines = pages_bytes.decode("utf-8").splitlines()
    assert len(lines) == 1492
    for line in lines:
        ProcessedPage.model_validate_json(line)

    dash = ncu_student_view.build_ncu_student_dashboard(partner_universities=[], reference_time=DEC17)
    info = ncu_student_view.ncu_exchange_info(partners=[])
    assert dash.last_checked == DEC17
    assert any("台聯大 116 學年度" in item.title for item in dash.program_overview)
    assert any("學海惜珠" in item.title and "2027/01/04" in " ".join(item.details) for item in dash.scholarship_info)
    assert any("14788" in u for u in info.source_urls)
    assert any("14787" in u for u in info.source_urls)


def test_tku_dec17_2027_2028_en_eu_guidelines_and_interviews() -> None:
    payload = tku_dec17_updates.validate_tku_dec17_update_snapshot()
    assert payload["english_european_round"]["total_programme_rows"] == 89
    assert payload["english_european_round"]["interview_candidate_count"] == 92

    dash = tku_student_view.build_tku_student_dashboard(partner_universities=[], reference_time=DEC17)
    info = tku_student_view.tku_exchange_info(partners=[])
    assert dash.last_checked == DEC17
    assert "新版尚未核實" not in dash.application_periods[1].title
    assert "2027–2028" in dash.application_periods[1].title
    assert dash.application_periods[1].status.value == "reference_only"
    assert dash.application_periods[1].deadline_at is None
    assert any("英歐" in item.title and "89 筆" in item.title for item in dash.program_overview)
    assert any("2026/12/21" in " ".join(item.details) for item in dash.program_overview)
    assert any("英歐" in p for p in info.application_period)


def test_fju_dec17_finalized_116_1_partner_lists_and_open_window() -> None:
    payload = fju_dec17_updates.validate_fju_dec17_update_snapshot()
    assert payload["finalized_partner_lists"]["japanese_group"]["url"].endswith("file=1385")
    assert payload["finalized_partner_lists"]["non_japanese_group"]["url"].endswith("file=1386")

    dash = fju_student_view.build_fju_student_dashboard(partner_universities=[], reference_time=DEC17)
    info = fju_student_view.fju_exchange_info(partners=[])
    assert dash.last_checked == DEC17
    assert dash.application_periods[0].status.value == "closed"
    assert dash.application_periods[0].reminder_eligible is False
    assert dash.application_periods[1].status.value == "open"
    assert any("file=1385" in s.source_url for s in dash.sources)
    assert any("file=1386" in s.source_url for s in dash.sources)
    assert any("file=1385" in u for u in info.source_urls)


def test_scu_remains_clean_and_closed_on_dec17() -> None:
    dash = scu_student_view.build_scu_student_dashboard(partner_universities=[], reference_time=DEC17)
    assert all(p.status.value == "closed" for p in dash.application_periods if p.deadline_at is not None)
