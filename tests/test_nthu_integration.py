from __future__ import annotations

import hashlib
import json
from pathlib import Path
from exchange_info import storage
from exchange_info.access_control import school_from_email
from exchange_info.api import create_app
from exchange_info.application_documents import all_application_templates
from exchange_info.application_rules import (
    build_personal_application_plan,
    select_application_workflow,
)
from exchange_info.cost_estimates import extract_monthly_estimates, primary_estimate
from exchange_info.models import ApplicationRuleContext, PersonalApplicationPlanRequest
from exchange_info.nthu_eligibility import (
    is_nthu,
    nthu_academic_check,
    nthu_degree_check,
    nthu_language_check,
)
from exchange_info.nthu_student_view import (
    build_nthu_student_dashboard,
    fetch_nthu_partner_universities,
    nthu_exchange_info,
    nthu_processed_pages,
)
from exchange_info.school_completeness import build_school_completeness
from exchange_info.university_registry import NTHU, require_university
from fastapi.testclient import TestClient
import pytest

ROOT = Path(__file__).parents[1]
BUNDLE = ROOT / "src" / "exchange_info" / "official_data" / "nthu"


@pytest.mark.parametrize(
    "alias",
    [
        "nthu",
        "NTHU",
        "清大",
        "清華大學",
        "國立清華大學",
        "Tsing Hua University",
        "National Tsing Hua University",
    ],
)
def test_nthu_aliases(alias: str) -> None:
    assert require_university(alias) == NTHU
    assert is_nthu(alias)


@pytest.mark.parametrize(
    "email,allowed",
    [
        ("student@nthu.edu.tw", True),
        ("s111001@gapp.nthu.edu.tw", True),
        ("s111001@m112.nthu.edu.tw", True),
        ("s111001@oz.nthu.edu.tw", True),
        ("s111001@mx.nthu.edu.tw", True),
        ("s111001@my.nthu.edu.tw", True),
        ("student@ntu.edu.tw", False),
        ("student@gmail.com", False),
    ],
)
def test_nthu_email_domains(email: str, allowed: bool) -> None:
    assert (school_from_email(email) == NTHU) is allowed


def test_nthu_degree_and_academic_checks() -> None:
    assert nthu_degree_check("學士班", "大一")[0] == "fail"
    assert nthu_degree_check("學士班", "大二")[0] == "pass"
    assert nthu_degree_check("學士班", "大三")[0] == "pass"
    assert nthu_degree_check("碩士班", "碩一")[0] == "pass"
    assert nthu_degree_check("碩士班", "碩二")[0] == "pass"
    assert nthu_degree_check("博士班", "博二")[0] == "pass"
    assert nthu_degree_check("在職專班", "碩二")[0] == "fail"
    assert nthu_degree_check("學士班", "延畢")[0] == "pass"
    assert nthu_degree_check(None, None)[0] == "needs_confirmation"

    assert nthu_academic_check("學士班", 82.0, 3.6, 20.0)[0] == "pass"
    assert nthu_academic_check("學士班", 75.0, 2.8, 35.0)[0] == "pass"
    assert nthu_academic_check("學士班", 72.0, 2.5, 65.0)[0] == "fail"
    assert nthu_academic_check("碩士班", 80.0, 3.4, None)[0] == "pass"
    assert nthu_academic_check("學士班", None, None, None)[0] == "needs_confirmation"


def test_nthu_language_checks() -> None:
    assert nthu_language_check(None, None, partner_country="中國大陸")[0] == "pass"
    assert (
        nthu_language_check(None, None, partner_country="美國")[0]
        == "needs_confirmation"
    )
    assert nthu_language_check("toefl", 79.0, partner_country="美國")[0] == "pass"
    assert nthu_language_check("toefl", 72.0, partner_country="美國")[0] == "fail"
    assert nthu_language_check("ielts", 6.0, partner_country="英國")[0] == "pass"
    assert nthu_language_check("ielts", 5.5, partner_country="英國")[0] == "fail"
    assert nthu_language_check("toeic", 900.0, partner_country="美國")[0] == "fail"
    assert nthu_language_check("jlpt", 2.0, partner_country="日本")[0] == "pass"
    assert nthu_language_check("jlpt", 3.0, partner_country="日本")[0] == "fail"
    assert nthu_language_check("topik", 4.0, partner_country="韓國")[0] == "pass"
    assert nthu_language_check("topik", 3.0, partner_country="韓國")[0] == "fail"


def test_nthu_bundle_and_dashboard_completeness(tmp_path: Path) -> None:
    partners = fetch_nthu_partner_universities()
    assert len(partners) == 176
    assert sum(1 for p in partners if p.availability_status == "open") == 158
    assert (
        sum(1 for p in partners if p.availability_status == "agreement_only")
        == 18
    )
    assert sum(1 for p in partners if p.application_window_status == "open") == 17
    assert (
        sum(1 for p in partners if p.application_window_status == "closed")
        == 159
    )
    assert all(
        p.location and p.location.geocode_status == "verified" for p in partners
    )
    assert all(p.image_status == "verified" and p.image_url for p in partners)
    assert all(p.student_summary_zh is not None for p in partners)
    overseas_with_tier = [
        p
        for p in partners
        if p.reference_data and p.reference_data.get("popularity_tier")
    ]
    assert len(overseas_with_tier) == 142

    dashboard = build_nthu_student_dashboard()
    assert dashboard.school_name == NTHU.school_name
    assert len(dashboard.partner_universities) == 176
    assert len(dashboard.application_periods) >= 2
    assert len(dashboard.document_explanations) >= 1
    assert len(dashboard.rule_explanations) >= 1
    assert len(nthu_exchange_info().scholarship_info) >= 4
    assert len(nthu_processed_pages()) >= 5

    workflows = [
        w
        for w in storage.load_bundled_application_workflows()
        if w.home_university == NTHU.school_name
    ]
    assert len(workflows) == 176
    assert all(w.review_status == "published" for w in workflows)
    assert all(w.applicability_status == "verified" for w in workflows)

    destinations = [
        d
        for d in storage.load_destination_profiles(
            tmp_path, include_bundled_baseline=True
        )
        if d.home_university == NTHU.school_name
    ]
    assert len(destinations) == 176
    for dest in destinations:
        est = primary_estimate(extract_monthly_estimates(dest))
        assert (
            est is not None
        ), f"Missing primary monthly cost estimate for {dest.school_name}"
        assert est.scope == "total_living"

    templates = all_application_templates("nthu")
    assert len(templates) == 6
    assert all("nthu.edu.tw" in (t.source_url or "") for t in templates)

    provenance = json.loads(
        (BUNDLE / "import_provenance.json").read_text(encoding="utf-8")
    )
    assert len(provenance["sources"]) >= 16
    for src in provenance["sources"]:
        path = ROOT / src["file"]
        assert path.is_file(), f"Missing archived source: {src['file']}"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == src["sha256"]


def test_nthu_workflow_plan_and_api_endpoints(tmp_path: Path) -> None:
    partners = fetch_nthu_partner_universities()
    sample = next(p for p in partners if p.availability_status == "open")
    workflows = storage.load_bundled_application_workflows()
    destinations = storage.load_destination_profiles(
        tmp_path, include_bundled_baseline=True
    )
    wf = select_application_workflow(
        workflows,
        ApplicationRuleContext(
            home_university=NTHU.school_name,
            partner_university=sample.school_name,
            academic_year="116",
            application_round=sample.application_round,
        ),
    )
    assert wf is not None
    assert len(wf.steps) == 5

    dest = next(
        d
        for d in destinations
        if d.school_name == sample.school_name
        and d.home_university == NTHU.school_name
    )
    assert dest is not None

    plan = build_personal_application_plan(
        PersonalApplicationPlanRequest(
            home_school=NTHU.school_name,
            academic_year="116",
            application_round=sample.application_round,
            degree_level="學士班",
            current_year="大二",
            college="電機資訊學院",
            academic_score=85.0,
            academic_gpa=3.8,
            class_rank_percent=15.0,
            language_test="toefl",
            language_score=95,
            preferences=[{"rank": 1, "school_name": sample.school_name}],
        ),
        partners,
        workflows,
        academic_score_minimum=NTHU.academic_score_minimum,
    )
    assert len(plan.choices) == 1
    checks = {c.code: c for c in plan.choices[0].checks}
    assert checks["academic_score"].status == "pass"
    assert checks["home_language_score"].status == "pass"

    completeness = build_school_completeness(
        sample,
        dest,
        wf,
        home_university=NTHU.school_name,
    )
    assert completeness.available_count >= 8

    client = TestClient(create_app(tmp_path))
    r_unis = client.get("/universities")
    assert r_unis.status_code == 200
    nthu_entry = next(u for u in r_unis.json() if u["id"] == "nthu")
    assert nthu_entry["partner_count"] == 176
    assert len(nthu_entry["colleges"]) == 13

    r_cov = client.get("/coverage?school=nthu")
    assert r_cov.status_code == 200
    cov = r_cov.json()
    assert cov["total_partner_schools"] == 176
    assert cov["workflow_school_count"] == 176
    assert cov["destination_profile_count"] == 176
    assert cov["image_count"] == 153
    assert cov["official_website_count"] == 176
    assert cov["experience_school_count"] >= 70
