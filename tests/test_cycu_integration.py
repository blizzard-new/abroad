from __future__ import annotations

import hashlib
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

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
from exchange_info.cycu_eligibility import (
    cycu_academic_check,
    cycu_degree_check,
    cycu_language_check,
    is_cycu,
)
from exchange_info.cycu_student_view import (
    build_cycu_student_dashboard,
    cycu_exchange_info,
    cycu_processed_pages,
    fetch_cycu_partner_universities,
)
from exchange_info.school_completeness import build_school_completeness
from exchange_info.university_registry import CYCU, require_university

ROOT = Path(__file__).parents[1]
BUNDLE = ROOT / "src" / "exchange_info" / "official_data" / "cycu"


@pytest.mark.parametrize(
    "alias",
    [
        "cycu",
        "CYCU",
        "中原",
        "中原大學",
        "Chung Yuan Christian University",
    ],
)
def test_cycu_aliases(alias: str) -> None:
    assert require_university(alias) == CYCU
    assert is_cycu(alias)


@pytest.mark.parametrize(
    "email,allowed",
    [
        ("student@cycu.edu.tw", True),
        ("11123456@ice.cycu.edu.tw", True),
        ("student@cycu.org.tw", True),
        ("student@ntnu.edu.tw", False),
        ("student@gmail.com", False),
    ],
)
def test_cycu_email_domains(email: str, allowed: bool) -> None:
    assert (school_from_email(email) == CYCU) is allowed


def test_cycu_degree_and_academic_checks() -> None:
    assert cycu_degree_check("學士班", "大二")[0] == "pass"
    assert cycu_degree_check("碩士班", "碩二")[0] == "pass"
    assert cycu_degree_check("博士班", "博二")[0] == "pass"
    assert cycu_degree_check("學士班", "大一")[0] == "fail"
    assert cycu_degree_check("在職專班", "碩一")[0] == "needs_confirmation"
    assert cycu_degree_check(None, None)[0] == "needs_confirmation"

    assert cycu_academic_check("學士班", 80.0, 3.3, 40.0)[0] == "pass"
    assert cycu_academic_check("學士班", 70.0, 2.7, 25.0)[0] == "needs_confirmation"
    assert cycu_academic_check("學士班", 68.0, 2.5, 55.0)[0] == "fail"
    assert cycu_academic_check("學士班", None, None, None)[0] == "needs_confirmation"


def test_cycu_language_checks() -> None:
    assert cycu_language_check(None, None, partner_country="中國大陸")[0] == "pass"
    assert cycu_language_check("toefl", 79.0, partner_country="美國")[0] == "needs_confirmation"
    assert cycu_language_check("toefl", 50.0, partner_country="美國")[0] == "needs_confirmation"
    assert cycu_language_check("ielts", 6.0, partner_country="英國")[0] == "needs_confirmation"
    assert cycu_language_check("toeic", 750.0, partner_country="韓國")[0] == "needs_confirmation"
    assert cycu_language_check("jlpt", 2.0, partner_country="日本")[0] == "needs_confirmation"
    assert cycu_language_check("topik", 3.0, partner_country="韓國")[0] == "needs_confirmation"


def test_cycu_1161_early_round_date_aware_window() -> None:
    from datetime import datetime
    for iso, expected in [
        ("2026-12-17T12:00:00+08:00", "upcoming"),
        ("2026-12-23T12:00:00+08:00", "needs_confirmation"),
        ("2026-12-24T00:00:00+08:00", "open"),
        ("2027-01-13T12:00:00+08:00", "open"),
        ("2027-01-13T12:01:00+08:00", "closed"),
    ]:
        dash = build_cycu_student_dashboard(reference_time=datetime.fromisoformat(iso))
        assert dash.application_periods[0].opens_at is None
        assert dash.application_periods[0].status.value == expected


def test_cycu_bundle_and_dashboard_completeness(tmp_path: Path) -> None:
    partners = fetch_cycu_partner_universities()
    assert len(partners) == 89
    assert sum(1 for p in partners if p.availability_status == "open") == 0
    assert sum(1 for p in partners if p.availability_status == "reference_only") == 20
    assert sum(1 for p in partners if p.application_window_status == "closed") == 20
    assert all(p.location and p.location.geocode_status == "verified" for p in partners)
    assert all(p.image_status == "verified" and p.image_url for p in partners)
    assert all(p.student_summary_zh is not None for p in partners)

    dashboard = build_cycu_student_dashboard()
    assert dashboard.school_name == CYCU.school_name
    assert len(dashboard.partner_universities) == 89
    assert len(dashboard.application_periods) == 3
    assert len(dashboard.document_explanations) >= 1
    assert len(dashboard.rule_explanations) >= 1
    assert len(cycu_exchange_info().scholarship_info) >= 4
    assert len(cycu_processed_pages()) >= 5

    workflows = [
        w
        for w in storage.load_bundled_application_workflows()
        if w.home_university == CYCU.school_name
    ]
    assert len(workflows) == 89
    assert all(w.review_status == "published" for w in workflows)
    assert all(w.applicability_status == "needs_confirmation" for w in workflows)

    destinations = [
        d
        for d in storage.load_destination_profiles(tmp_path, include_bundled_baseline=True)
        if d.home_university == CYCU.school_name
    ]
    assert len(destinations) == 89
    for dest in destinations:
        est = primary_estimate(extract_monthly_estimates(dest))
        assert est is not None, f"Missing primary monthly cost estimate for {dest.school_name}"
        assert est.scope == "total_living"

    templates = all_application_templates("cycu")
    assert len(templates) == 6
    assert all("cycu.edu.tw" in (t.source_url or "") for t in templates)

    provenance = json.loads((BUNDLE / "import_provenance.json").read_text(encoding="utf-8"))
    assert len(provenance["sources"]) >= 7
    for src in provenance["sources"]:
        path = ROOT / src["file"]
        assert path.is_file(), f"Missing archived source: {src['file']}"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == src["sha256"]


def test_cycu_workflow_plan_and_api_endpoints(tmp_path: Path) -> None:
    partners = fetch_cycu_partner_universities()
    sample = next(p for p in partners if p.school_name.startswith("方提斯應用科技大學"))
    workflows = storage.load_bundled_application_workflows()
    destinations = storage.load_destination_profiles(tmp_path, include_bundled_baseline=True)
    wf = select_application_workflow(
        workflows,
        ApplicationRuleContext(
            home_university=CYCU.school_name,
            partner_university=sample.school_name,
            academic_year="115",
            application_round="115-2",
        ),
    )
    assert wf is not None
    assert len(wf.steps) == 5

    dest = next(
        d
        for d in destinations
        if d.school_name == sample.school_name and d.home_university == CYCU.school_name
    )
    assert dest is not None

    plan = build_personal_application_plan(
        PersonalApplicationPlanRequest(
            home_school=CYCU.school_name,
            academic_year="115",
            application_round="115-2",
            degree_level="學士班",
            current_year="大二",
            college="商學院",
            academic_score=82.0,
            academic_gpa=3.5,
            class_rank_percent=18.0,
            language_test="toefl",
            language_score=85,
            preferences=[{"rank": 1, "school_name": sample.school_name}],
        ),
        partners,
        workflows,
        academic_score_minimum=CYCU.academic_score_minimum,
    )
    assert len(plan.choices) == 1
    checks = {c.code: c for c in plan.choices[0].checks}
    assert checks["academic_score"].status == "pass"
    assert checks["home_language_score"].status == "needs_confirmation"

    completeness = build_school_completeness(
        sample,
        dest,
        wf,
        home_university=CYCU.school_name,
    )
    assert any(item.status == "needs_confirmation" for item in completeness.items)

    client = TestClient(create_app(tmp_path))
    r_unis = client.get("/universities")
    assert r_unis.status_code == 200
    cycu_entry = next(u for u in r_unis.json() if u["id"] == "cycu")
    assert cycu_entry["partner_count"] == 89
    assert len(cycu_entry["colleges"]) == 9

    r_cov = client.get("/coverage?school=cycu")
    assert r_cov.status_code == 200
    cov = r_cov.json()
    assert cov["total_partner_schools"] == 89
    assert cov["workflow_school_count"] == 89
    assert cov["destination_profile_count"] == 89
    assert cov["image_count"] == 82
    assert cov["official_website_count"] == 89
    assert cov["experience_school_count"] >= 36
