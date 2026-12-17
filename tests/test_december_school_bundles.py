"""Reviewed December catalogues, including ambiguity and expiry boundaries."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
import pytest

from exchange_info.access_control import SCHOOL_EMAIL_DOMAINS, school_from_email
from exchange_info.api import create_app
from exchange_info.application_documents import all_application_templates
from exchange_info.application_rules import select_application_workflow
from exchange_info.bundle_eligibility import eligibility_checks
from exchange_info.cost_estimates import budget_fit, extract_monthly_estimates, primary_estimate
from exchange_info.models import (
    ApplicationRuleContext,
    DestinationProfile,
    PersonalApplicationPlanRequest,
    StudentExperienceSource,
    UniversityApplicationWorkflow,
)
from exchange_info.school_bundle import BUNDLES, current_reminders
from exchange_info.university_registry import SUPPORTED_UNIVERSITIES, require_university
from exchange_info import verified_window_deadlines as deadlines
from exchange_info.workflow_structuring import structure_application_workflow, workflow_structure_issues

ROOT = Path(__file__).parents[1]
TAIPEI = ZoneInfo("Asia/Taipei")
AS_OF = datetime(2026, 12, 13, 9, tzinfo=TAIPEI)
# Partners, individual programmes, reports, colleges, academic minimum.
SCHOOLS = {
    "ntus": (38, 38, 35, 3, 70),
    "ntsu": (23, 23, 79, 4, None),
    "nhu": (27, 29, 22, 5, None),
    "stust": (103, 116, 3, 5, None),
    "hk": (49, 51, 37, 5, None),
    "tut": (27, 27, 0, 3, 80),
    "ksu": (31, 31, 1, 4, 70),
    "cgust": (74, 75, 5, 2, None),
    "fy": (12, 14, 0, 4, None),
}


def read_rows(key, basename, model):
    path = BUNDLES[key].directory / (basename + ".jsonl")
    return [model.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()]


def workflows(key):
    return [structure_application_workflow(row)
            for row in read_rows(key, "application_workflows", UniversityApplicationWorkflow)]


def test_home_directory_matches_ministry_domains_and_campus_sources():
    path = ROOT / "sources/outbound-2026-12/home-directory.json"
    receipt = json.loads(path.read_text(encoding="utf-8"))
    roster = receipt["schools"]
    assert receipt["academic_year"] == "115"
    assert len(bytes.fromhex(receipt["sha256"])) == 32
    assert {u.id for u in SUPPORTED_UNIVERSITIES} == set(roster)
    assert len({row["ministry_code"] for row in roster.values()}) == 80
    assert Counter(r["governance"] for r in roster.values()) == {"公立": 44, "私立": 36}
    for home in SUPPORTED_UNIVERSITIES:
        row = roster[home.id]
        assert home.school_name == row["school_name"]
        assert home.school_name.removeprefix("天主教") == row["ministry_name"]
        assert row["domain"] in SCHOOL_EMAIL_DOMAINS[home.id]
        site = urlsplit(row["ministry_website"]).hostname
        assert site == row["domain"] or site.endswith("." + row["domain"])

    reviewed = {row["school_name"]: row for row in roster.values() if row.get("location_review")}
    path = ROOT / "src/exchange_info/official_data/university_locations.jsonl"
    locations = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    entries = [r for r in locations if r["country"] == "臺灣" and r["school_name"] in reviewed]
    assert len(entries) == len({r["school_name"] for r in entries}) == len(reviewed) == 45
    for entry in entries:
        row = reviewed[entry["school_name"]]
        proof = row["location_review"]
        assert entry["identity_source_url"] == receipt["dataset_url"]
        assert proof["ror"].startswith("https://ror.org/")
        assert entry["source_url"] == proof["source_url"]
        assert urlsplit(proof["source_url"]).hostname in {"www.openstreetmap.org", "www.wikidata.org"}
        assert (entry["latitude"], entry["longitude"]) == (proof["latitude"], proof["longitude"])
        assert entry["city"] == proof["district"] and row["address"].startswith(entry["city"])
        assert row["address"] in entry["note"]


def test_distinguish_similarly_named_universities():
    assert len({u.id for u in SUPPORTED_UNIVERSITIES}) == 80
    for alias, expected in [
        ("國體大", "ntsu"), ("臺體大", "ntus"), ("台科大", "ntust"),
        ("長庚大學", "cgu"), ("長庚科技大學", "cgust"), ("南臺科技大學", "stust"),
    ]:
        assert require_university(alias).id == expected
    assert school_from_email("applicant@notntsu.edu.tw") is None
    assert school_from_email("applicant@ntus.edu.tw.example.org") is None


@pytest.mark.parametrize("key", SCHOOLS)
def test_reviewed_school_content_and_sources(key):
    bundle = BUNDLES[key]
    home = bundle.home
    count, programs, reports, colleges, minimum = SCHOOLS[key]
    assert require_university(home.id.upper()) == require_university(home.english_name) == home
    assert require_university(home.short_name) == home
    assert school_from_email(f"user@{key}.edu.tw") == school_from_email(f"user@mail.{key}.edu.tw") == home
    assert (ROOT / "src/exchange_info" / home.hero_image.lstrip("/")).is_file()
    dashboard = bundle.dashboard(reference_time=AS_OF)
    assert len(home.colleges) == colleges
    assert dashboard.academic_score_minimum == home.academic_score_minimum == minimum
    assert dashboard.academic_score_rule and dashboard.application_periods
    assert dashboard.eligibility and dashboard.language_requirements and dashboard.scholarship_info
    assert len(dashboard.required_documents) == len(dashboard.document_explanations) >= 6
    assert dashboard.rule_explanations and bundle.exchange_info().school_name == home.school_name
    partners = dashboard.partner_universities
    names = {row.school_name for row in partners}
    assert len(names) == len(partners) == count == home.partner_count_hint
    assert sum(len(row.program_options) for row in partners) == programs
    assert all(row.reference_data["catalogue_home"] == key for row in partners)
    assert all(row.source_url and row.application_info and row.availability_note for row in partners)
    assert sum(row.availability_status == "open" for row in partners) == (8 if key == "ntus" else 0)
    source_urls = {p.source_url for p in bundle.pages()}
    assert source_urls == set(bundle.payload("home_rules.json")["source_urls"])
    templates = all_application_templates(home.school_name)
    assert len({form.id for form in templates}) == 6
    assert all(form.source_url in source_urls and form.source_checked_at for form in templates)
    for record in bundle.payload("import-provenance.json")["sources"]:
        data = (ROOT / record["file"]).read_bytes()
        assert sha256(data).hexdigest() == record["sha256"]
        if "/evidence/" in record["file"]:
            source = json.loads(data)
            assert source["url"] in source_urls and source["reviewed_facts"]
            assert len(bytes.fromhex(source["original_sha256"])) == 32
            assert datetime.fromisoformat(source["checked_at"]).utcoffset() is not None
    path = ROOT / "sources" / key / "reports.json"
    archive = json.loads(path.read_text(encoding="utf-8"))
    assert len(archive) == reports
    assert {entry["school_name"] for entry in archive} <= names
    for entry in archive:
        assert entry["source_url"].startswith(("https://", "http://"))
        if entry["source_type"] != "video":
            assert len(bytes.fromhex(entry["sha256"])) == 32
    assert bundle.payload("verification_status.json")["counts"]["experience_report_count"] == reports


@pytest.mark.parametrize("key", SCHOOLS)
def test_all_reviewed_workflows_retire_uncited_years_and_deadlines(key):
    bundle = BUNDLES[key]
    by_name = {row.school_name: row for row in bundle.partners(AS_OF)}
    flows = workflows(key)
    assert len(flows) == len({w.workflow_id for w in flows}) == len(by_name)
    assert {w.school_name for w in flows} == set(by_name)
    for w in flows:
        partner = by_name[w.school_name]
        assert w.home_university == bundle.home.school_name
        assert w.academic_year == partner.academic_year
        assert w.application_round == partner.application_round
        assert not workflow_structure_issues(w)
        assert [s.order for s in w.steps] == [1, 2, 3, 4, 5]
        sources = {source.source_url for source in w.sources}
        assert partner.reference_data["safety_source_url"] in sources
        assert w.steps[1].document_requirements
        for step in w.steps:
            assert step.scope.home_universities == [w.home_university]
            assert step.scope.partner_universities == [w.school_name]
            assert step.source_urls and set(step.source_urls) <= sources
            assert step.action_url in sources
            assert all(set(doc.source_urls) <= sources for doc in step.document_requirements)
        assert any(step.deadline_reminder_eligible for step in current_reminders(w, AS_OF).steps) == (
            partner.availability_status == "open"
        )
        if partner.availability_status == "open":
            assert w.steps[1].submission.arrival_deadline_at == w.steps[1].deadline_at
            expired = current_reminders(w, AS_OF + timedelta(days=120))
            assert not expired.steps[1].deadline_reminder_eligible
            assert w.steps[1].deadline_reminder_eligible


def test_safety_budgets_photos_and_coordinates_have_scoped_evidence():
    totals = Counter()
    for key in SCHOOLS:
        partners = {p.school_name: p for p in BUNDLES[key].partners(AS_OF)}
        profiles = read_rows(key, "destination_profiles", DestinationProfile)
        assert len(profiles) == len(partners) == len({p.school_name for p in profiles})
        for profile in profiles:
            row = partners[profile.school_name]
            assert profile.home_university == BUNDLES[key].home.school_name
            refs = {src.source_url for src in profile.sources}
            assert profile.cost_evidence.source_url in refs
            assert row.reference_data["safety_source_url"] in refs
            assert all(set(section.source_urls) <= refs for section in profile.student_guide_sections)
            assert {"safety", "quota", "tuition_info", "language_requirement", "eligibility",
                    "housing", "application_deadline", "degree_levels", "study_period"} <= row.field_evidence.keys()
            estimates = extract_monthly_estimates(profile)
            if profile.cost_evidence.status == "verified_current":
                assert primary_estimate(estimates) is not None
                totals["monthly"] += 1
            else:
                assert budget_fit(estimates, 100_000)["status"] == "unknown"
            if int(row.reference_data["safety_level"]) >= 3:
                assert not profile.first_72_hours and not profile.buy_after_arrival
                assert not profile.packing_from_taiwan
                assert row.reference_data["safety_note"] in row.availability_note
            if row.reference_data["safety_level"] == "4":
                assert row.country in {"白俄羅斯", "烏克蘭"}
                assert [s.key for s in profile.student_guide_sections] == ["safety"]
                assert "紅色" in profile.cost_summary and "請勿" in row.application_info
                totals["red"] += 1
            totals["image"] += bool(row.image_url)
            if row.image_url:
                assert row.image_page_url and (ROOT / "src/exchange_info" / row.image_url.lstrip("/")).is_file()
            if row.location.latitude is None:
                assert row.reference_data["host_id"] in {"stust.5", "cgust.71"}
                assert row.location.longitude is None
            else:
                assert row.location.source_url and row.location.longitude is not None
                totals["location"] += 1
    assert totals == {"red": 2, "image": 315, "location": 382, "monthly": 9}


def test_bank_balance_and_refundable_deposit_are_not_monthly_budget_estimates():
    profile = next(
        p for p in read_rows("stust", "destination_profiles", DestinationProfile)
        if "Hochschule Konstanz" in p.school_name
    )
    flow = next(w for w in workflows("stust") if w.school_name == profile.school_name)
    assert any("992 歐元" in detail for detail in flow.steps[2].details)
    assert "850 歐元押金" in profile.housing_summary
    estimate = primary_estimate(extract_monthly_estimates(profile))
    assert (estimate.currency, estimate.low, estimate.high) == ("EUR", 1100, 1100)


def test_host_application_round_and_language_discrepancies_keep_their_scope():
    munich = next(p for p in BUNDLES["ntsu"].partners(AS_OF) if "慕尼黑商學" in p.school_name)
    assert munich.field_evidence["language_requirement"].status == "conflict"
    assert "iBT 80" in munich.language_requirement and "iBT 83" in munich.language_requirement
    assert "UES 學士" in munich.language_requirement
    rows = BUNDLES["stust"].partners(AS_OF)
    for school, scope in (("Chuo University", "2027 年秋季暫定"), ("Niigata University", "已結束")):
        partner = next(p for p in rows if school in p.school_name)
        assert scope in partner.partner_application_deadline
        assert scope not in partner.application_deadline
        assert partner.availability_status != "open"



@pytest.mark.parametrize("key, month, day", [("ksu", 1, 8), ("ntus", 3, 4)])
def test_timed_deadlines_use_taipei_and_expire_including_ics(monkeypatch, key, month, day):
    bundle = BUNDLES[key]
    cutoff = datetime(2027, month, day, 16, tzinfo=TAIPEI)
    after = cutoff + timedelta(seconds=1)
    active = bundle.dashboard(reference_time=cutoff)
    assert active.application_periods[0].reminder_eligible
    assert active.application_periods[0].deadline_at == cutoff
    assert bundle.cache_boundary(cutoff - timedelta(seconds=2))[1] == 2
    assert bundle.cache_boundary(after)[0] != bundle.cache_boundary(cutoff)[0]
    expired = bundle.dashboard(reference_time=after)
    assert expired.application_periods[0].status.value == "closed"
    assert not expired.application_periods[0].reminder_eligible
    assert not any(row.availability_status == "open" for row in expired.partner_universities)
    if key == "ksu":
        assert all(p.availability_status == "reference_only" for p in active.partner_universities)
    else:
        assert sum(int(p.quota.split()[0]) for p in active.partner_universities
                   if p.availability_status == "open") == 17
        chungbuk = next(p for p in expired.partner_universities if "忠北" in p.school_name)
        assert "超過 5 級" in chungbuk.availability_note
    card = deadlines._bundle_card(key, AS_OF)
    assert card.primary_deadline_at == cutoff
    stamp = f"2027{month:02}{day:02}T080000Z"
    assert parse_qs(urlsplit(card.google_calendar_url).query)["dates"] == [f"{stamp}/{stamp}"]
    monkeypatch.setattr(deadlines, "get_verified_school_window_card", lambda _: card)
    _, text = deadlines.build_school_window_ics(key)
    assert f"DTSTART:{stamp}\r\n" in text
    assert text.count("DTSTART;VALUE=DATE:") == 3
    inactive = deadlines._bundle_card(key, after)
    assert not inactive.ics_download_url and not inactive.google_calendar_url and not inactive.subtasks


def test_unconfirmed_date_only_and_closed_notices_do_not_create_events():
    first_day = datetime(2027, 2, 1, tzinfo=TAIPEI)
    next_day = datetime(2027, 4, 1, tzinfo=TAIPEI)
    for when, status in (
        (first_day - timedelta(seconds=1), "upcoming"),
        (first_day, "open"),
        (next_day - timedelta(seconds=1), "open"),
        (next_day, "closed"),
    ):
        d = BUNDLES["nhu"].dashboard(reference_time=when)
        assert d.application_periods[0].status.value == status
        assert not d.application_periods[0].deadline_at
        assert not d.application_periods[0].reminder_eligible
        assert not any(row.availability_status == "open" for row in d.partner_universities)
        assert not deadlines._bundle_card("nhu", when).subtasks
    for key in set(SCHOOLS) - {"ntus", "ksu"}:
        assert not deadlines._bundle_card(key, AS_OF).ics_download_url
    for key in ["ntsu", "fy"]:
        d = BUNDLES[key].dashboard(reference_time=datetime(2026, 1, 1, tzinfo=TAIPEI))
        assert d.application_periods[0].status.value == "closed"
        assert not any(p.reminder_eligible for p in d.application_periods)
    with pytest.raises(ValueError, match="timezone"):
        BUNDLES["ntus"].partners(datetime(2026, 12, 12))


def test_home_scope_survives_shared_hosts():
    name = "北京體育大學 Beijing Sport University"
    rows = workflows("ntsu") + workflows("ntus")
    for key, year in [("ntsu", "115"), ("ntus", "116")]:
        home = BUNDLES[key].home.school_name
        context = ApplicationRuleContext(home_university=home, partner_university=name)
        match = select_application_workflow(rows, context)
        assert match is not None and match.home_university == home
        assert match.academic_year == year and len(match.steps) == 5
        assert select_application_workflow([w for w in rows if w.home_university != home], context) is None
    both = [p for key in ("ksu", "cgust") for p in BUNDLES[key].partners(AS_OF)
            if "Queensland University of Technology" in p.school_name]
    assert len(both) == 2 and both[0].source_url != both[1].source_url
    historical, study_abroad = both
    assert historical.reference_data["host_id"] == study_abroad.reference_data["host_id"]
    assert len(historical.program_options) == 1 and len(study_abroad.program_options) == 2
    assert "舊表" in historical.quota and "13,200" not in historical.tuition_info
    assert "13,200" in study_abroad.tuition_info and "7,000" not in study_abroad.tuition_info
    campuses = [next(p for p in BUNDLES[k].partners(AS_OF) if "拉曼大學" in p.school_name)
                for k in ("hk", "cgust")]
    assert campuses[0].location.city != campuses[1].location.city
    assert campuses[0].reference_data["host_id"] != campuses[1].reference_data["host_id"]


def checks(key, name, **values):
    bundle = BUNDLES[key]
    partner = next(row for row in bundle.partners(AS_OF) if name in row.school_name)
    request = PersonalApplicationPlanRequest(
        home_school=bundle.home.school_name, preferences=[{"rank": 1, "school_name": partner.school_name}],
        **values,
    )
    return {c.code: c for c in eligibility_checks(key, request, partner, matching_workflow=True)}


def test_academic_and_language_rules_remain_specific_to_the_programme():
    ntus = checks("ntus", "筑波", academic_score=69, jlpt_level="N3", language_test="toeic", language_score=900)
    assert ntus["academic_score"].status == "needs_confirmation"
    assert ntus["language_score"].status == "needs_confirmation"
    assert checks("ntus", "筑波", jlpt_level="N2")["language_score"].status == "pass"
    korea = checks("ntus", "水原", language_test="toefl", language_score=72)
    assert korea["language_score"].status == "pass"
    assert "72" in korea["language_score"].detail
    assert checks("ntus", "忠北", language_test="toefl", language_score=90)["language_score"].status == "needs_confirmation"
    assert checks("ntsu", "北京體育", academic_score=77)["academic_score"].status == "needs_confirmation"
    assert checks("tut", "西英格蘭", academic_score=79)["academic_score"].status == "fail"
    assert checks("ksu", "", academic_score=69)["academic_score"].status == "fail"
    assert checks("cgust", "東密西根", class_rank_percent=55)["academic_score"].status == "fail"
    assert "academic_score" not in checks("cgust", "VinUniversity", class_rank_percent=55)
    assert checks("fy", "武漢", academic_score=99)["availability"].status == "fail"


def test_internship_does_not_inherit_exchange_recommendation_or_scholarship_quota():
    vin = next(p for p in BUNDLES["cgust"].partners(AS_OF) if "VinUniversity" in p.school_name)
    assert not vin.quota and "18 歲" in vin.degree_levels
    proof = vin.field_evidence["language_requirement"]
    assert "Flipbook" in proof.source_url and "母校開立" in vin.language_requirement
    assert checks("cgust", "VinUniversity")["language_score"].source_url == proof.source_url
    flow = next(w for w in workflows("cgust") if w.school_name == vin.school_name)
    documents = {doc.name: doc for doc in flow.steps[1].document_requirements}
    assert "300 至 500 詞" in documents["研究實習動機說明"].applicability_note
    assert documents["正式成績單"].conditional and documents["推薦函"].conditional
    assert documents["推薦函"].copies != 2
    assert documents["I-GESA 獎學金提名"].conditional
    assert not flow.steps[1].official_form_urls and not flow.steps[1].submission.portal_url


def test_application_and_housing_links_are_distinct_and_fees_use_the_correct_programme():
    suwon = next(w for w in workflows("ntus") if "水原" in w.school_name)
    assert urlsplit(suwon.steps[2].action_url).hostname == "oia.suwon.ac.kr"
    assert urlsplit(suwon.steps[3].action_url).hostname == "swudorm.suwon.ac.kr"
    uq = next(p for p in BUNDLES["cgust"].partners(AS_OF) if "The University of Queensland" in p.school_name)
    assert "自費" in uq.partner_application_deadline and "10 月 31 日" in uq.partner_application_deadline
    assert "2024 年" in uq.application_deadline
    assert uq.field_evidence["tuition_info"].source_url.endswith("/review-fees-and-costs")
    for key in ("hk", "cgust"):
        emu = next(p for p in BUNDLES[key].partners(AS_OF) if "Eastern Michigan" in p.school_name)
        assert "155 美元" in emu.tuition_info and "682 美元" in emu.tuition_info
        assert ("51,000 美元" in emu.tuition_info) == (key == "cgust")
        assert emu.availability_status == "reference_only"


def test_nine_home_schools_are_reachable_and_not_merged_via_the_public_api(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        index = {row["id"]: row for row in client.get("/universities").json()}
        assert len(index) == 80
        locations = [row["location"] for row in index.values()]
        assert all(loc["geocode_status"] == "verified" and loc["source_url"] for loc in locations)
        assert len({(loc["latitude"], loc["longitude"]) for loc in locations}) == 80
        assert index["ntsu"]["location"]["city"] == "桃園市龜山區"
        assert index["ntus"]["location"]["city"] == "臺中市北區"
        for key, (total, _, _, colleges, _) in SCHOOLS.items():
            home = BUNDLES[key].home.school_name
            assert index[key]["partner_count"] == total
            assert len(index[key]["colleges"]) == colleges
            response = client.get("/student-dashboard", params={"school": key})
            assert response.status_code == 200
            dashboard = response.json()
            assert dashboard["school_name"] == home
            assert len(dashboard["partner_universities"]) == total
            assert all(p["reference_data"]["catalogue_home"] == key for p in dashboard["partner_universities"])
            sample = dashboard["partner_universities"][0]
            context = {"home_school": key, "school": sample["school_name"]}
            workflow = client.get("/application-workflow", params=context).json()
            assert workflow["school_name"] == sample["school_name"]
            assert workflow["home_university"] == home and len(workflow["steps"]) == 5
            profile = client.get("/destination-profile", params=context).json()
            assert profile["home_university"] == home and profile["school_name"] == sample["school_name"]
            assert set(s["key"] for s in profile["student_guide_sections"]) >= {"safety"}
            coverage = client.get("/coverage", params={"school": key}).json()
            for field in ("total_partner_schools", "workflow_school_count", "destination_profile_count"):
                assert coverage[field] == total, (key, field, coverage[field])
            counts = BUNDLES[key].payload("verification_status.json")["counts"]
            assert coverage["image_count"] == counts["verified_campus_images"]
            assert coverage["official_website_count"] == counts["verified_official_websites"]
            # The public endpoint includes other homes' accounts of the same host.
            assert coverage["experience_school_count"] >= counts["experience_report_covered_partners"]
            assert coverage["experience_source_count"] >= counts["experience_report_count"]



def test_reviewed_stories_have_distinct_summaries_and_survive_public_filtering():
    from exchange_info.experience_collector import build_experience_digest, THEME_LABELS
    from exchange_info.life_context import reference_student_sources

    hashes, summaries, videos = [], set(), []
    for key in SCHOOLS:
        reports = read_rows(key, "student_experiences", StudentExperienceSource)
        raw = json.loads((ROOT / "sources" / key / "reports.json").read_text(encoding="utf-8"))
        by_host = {p.school_name: p for p in BUNDLES[key].partners(AS_OF)}
        for record, source in zip(raw, reports, strict=True):
            hashes.extend(r["sha256"] for r in [record, *record.get("alternate_sources", [])])
            assert source.content_hash == record["sha256"]
            assert source.exchange_term and source.exchange_term == record["year"]
            if record["source_type"] == "video":
                videos.append(record["verification"])
                if record["verification"] == "official_link_only":
                    assert source.content_status == "metadata_only" and not source.theme_summaries_zh
                    continue
                assert source.content_status == "video_excerpt" and record["digest_scope"] == "media_bytes"
                assert record["media_check"]["reviewed_seconds"]
                for t in record["media_check"]["reviewed_seconds"]:
                    assert f"{t // 60:02d}:{t % 60:02d}" in source.summary_zh
            else:
                assert source.content_status == "full_text"
            assert set(source.themes) <= THEME_LABELS.keys()
            summary = record["summary_zh"]
            assert summary in source.summary_zh and len(summary) >= 28
            assert source.theme_summaries_zh[record["summary_theme"]] == summary
            assert summary not in summaries
            summaries.add(summary)
            if key == "hk":
                assert source.report_id and source.source_url == record["portal"]
                assert record["locator"] in source.summary_zh
            if record.get("alternate_sources"):
                if key == "ntsu":
                    assert "北京體育大學" in source.school_name and source.exchange_term == "103 學年度第 2 學期"
                else:
                    assert key == "hk" and "雙聯" in source.title and "2024 年 7 月" in source.exchange_term
        for host in {r.school_name for r in reports}:
            p = by_host[host]
            digest = build_experience_digest(host, p.country, reference_student_sources(p))
            expected = {r.content_hash for r in reports if r.school_name == host}
            assert expected <= {r.content_hash for r in digest.sources}, (key, host)
    assert len(summaries) == 181
    assert Counter(videos) == {"video_excerpt": 2, "official_link_only": 1}
    assert len(hashes) == len(set(hashes)) == 184


def test_multiple_reports_on_the_same_public_page_survive_bookmark_roundtrip():
    import subprocess

    from exchange_info.discovery import DiscoveryWorkspace
    from exchange_info.life_context import reference_student_sources

    reports = read_rows("hk", "student_experiences", StudentExperienceSource)
    partner_name, _ = Counter(row.school_name for row in reports).most_common(1)[0]
    example = [r for r in reports if r.school_name == partner_name]
    partner = next(row for row in BUNDLES["hk"].partners(AS_OF) if row.school_name == partner_name)
    by_id = {r.report_id for r in example}
    assert len(by_id) == len(example) > 1 and None not in by_id
    assert len({r.source_url for r in example}) == 1
    assert by_id <= {r.report_id for r in reference_student_sources(partner)}
    result = subprocess.run(
        ["node", "-e", """
        const api = require('./src/exchange_info/static/discovery-core.js');
        const rows = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
        const saved_experiences = Object.fromEntries(rows.map(row => [api.sourceKey(row), row]));
        console.log(JSON.stringify(api.sanitize({saved_experiences})));
        """],
        cwd=ROOT, input=json.dumps([row.model_dump(mode="json") for row in example]),
        capture_output=True, text=True, check=True,
    )
    stored = DiscoveryWorkspace.model_validate_json(result.stdout)
    assert {r.report_id for r in stored.saved_experiences.values()} == by_id


def test_course_sources_do_not_extend_home_seats_or_imply_automatic_enrolment():
    tsukuba, _, _, chungbuk, worcester, hutech, *_ = BUNDLES["ntus"].partners(AS_OF)
    assert "12 學分" in tsukuba.course_restrictions
    assert "2026 年 11 月 18 日" in tsukuba.availability_note
    assert tsukuba.field_evidence["agreement"].status == "needs_confirmation"
    assert tsukuba.degree_levels == "學士班" and tsukuba.quota == "1 名"
    assert "不開放" in chungbuk.colleges and "護理學" in chungbuk.colleges
    assert "2025–26" in worcester.colleges and "2027 春季" in hutech.colleges
    assert worcester.field_evidence["colleges"].status == hutech.field_evidence["colleges"].status == "reference_only"
    assert "優先" in next(p for p in BUNDLES["ntsu"].partners(AS_OF) if "橫濱" in p.school_name).colleges


def test_no_official_website_or_fee_claim_without_a_matching_receipt():
    hosts = json.loads((ROOT / "sources/outbound-2026-12/hosts.json").read_text(encoding="utf-8"))
    host_ids = set()
    credited_assets = set()
    for key in SCHOOLS:
        verified = 0
        for row in BUNDLES[key].partners(AS_OF):
            host_id = row.reference_data["host_id"]
            host_ids.add(host_id)
            host = hosts[host_id]
            verification = host["identity_check"]
            proof = row.field_evidence["website"]
            assert datetime.fromisoformat(verification["checked_at"]).utcoffset() is not None
            if not row.website:
                assert proof.status == "missing" and proof.excerpt is None
            elif verification.get("sha256"):
                assert len(bytes.fromhex(verification["sha256"])) == 32
                assert proof.status == "verified_current" and proof.excerpt == row.website
                assert proof.source_url == verification["url"]
                verified += 1
            else:
                assert verification["method"] == "published_index"
                assert proof.status == "needs_confirmation" and proof.excerpt is None
            for field in ("apply", "expenses", "stay"):
                if ref := host.get(field):
                    assert len(bytes.fromhex(ref.get("sha256") or ref["original_sha256"])) == 32
                    assert datetime.fromisoformat(ref["checked_at"]).utcoffset() is not None
            if row.image_url:
                photo = host["photo"]
                path = ROOT / "src/exchange_info" / row.image_url.lstrip("/")
                assert sha256(path.read_bytes()).hexdigest() == photo["sha256"]
                if path.parent.name == "outbound-schools":
                    assert photo["artist"] and photo["license"] and "commons.wikimedia.org" in photo["page"]
                    assert row.reference_data["campus_photo_license"] == photo["license"]
                    assert row.reference_data["campus_photo_author"] == photo["artist"]
                    credited_assets.add(path)
        assert verified == BUNDLES[key].payload("verification_status.json")["counts"]["verified_official_websites"]
    assert host_ids == set(hosts)
    assert len(host_ids) == 344
    assert sum(bool(h.get("website") and h["identity_check"].get("sha256")) for h in hosts.values()) == 334
    assert credited_assets == set((ROOT / "src/exchange_info/static/assets/outbound-schools").glob("*"))


def test_shared_beijing_contact_keeps_distinct_home_terms_and_ucjc_has_a_living_guide():
    def partner(home, host_id):
        return next(p for p in BUNDLES[home].partners(AS_OF) if p.reference_data["host_id"] == host_id)

    taiwan_sport = partner("ntus", "ntus.7")
    national_sport = partner("ntsu", "ntus.7")
    assert taiwan_sport.availability_status == "open" and taiwan_sport.quota == "2 名"
    assert national_sport.availability_status == "closed" and national_sport.quota == "6 名"
    assert "2017 年" in taiwan_sport.housing_info and "wsc@bsu.edu.cn" in taiwan_sport.housing_info
    assert taiwan_sport.field_evidence["housing"].status == "reference_only"
    assert national_sport.housing_info == "學生宿舍費用全額自理。"
    for school in (taiwan_sport, national_sport):
        assert school.reference_data["incoming_url"] == "https://wsc.bsu.edu.cn/gywm/lxwm/index.htm"
    ucjc = partner("nhu", "nhu.11")
    assert ucjc.reference_data["incoming_url"].endswith("/en/incoming-students/")
    assert ucjc.reference_data["housing_url"].endswith("/en/living-in-madrid/")
    assert "兩至三週" in ucjc.housing_info
    assert ucjc.field_evidence["housing"].status == "reference_only"


def test_multiple_programmes_link_their_sources_and_keep_each_fee_scoped():
    for key in SCHOOLS:
        by_name = {w.school_name: w for w in workflows(key)}
        for row in BUNDLES[key].partners(AS_OF):
            if len(row.program_options) < 2:
                continue
            criteria, application = by_name[row.school_name].steps[:2]
            assert "送件清單適用於" in application.summary
            for opt in row.program_options[1:]:
                assert opt.source_url in criteria.source_urls
                assert opt.source_url in application.source_urls
                if opt.tuition_info:
                    assert opt.tuition_info in " ".join(criteria.details)
    mdx = next(p for p in BUNDLES["nhu"].partners(AS_OF) if "Middlesex" in p.school_name)
    degree, archive = mdx.program_options
    assert "3+1" in degree.study_period and "6.0" in degree.eligibility
    assert "1+1" in archive.study_period and "6.5" in archive.eligibility
    assert "歷年" in archive.program_type and "2022–23" in archive.tuition_info
    assert mdx.availability_status == "reference_only" and "6.5" not in mdx.language_requirement
    bolton = next(p for p in BUNDLES["nhu"].partners(AS_OF) if "Manchester" in p.school_name)
    assert "每週" in bolton.housing_info and "2025" in bolton.housing_info
    assert bolton.field_evidence["housing"].source_url != bolton.field_evidence["tuition_info"].source_url
    qut = next(p for p in BUNDLES["cgust"].partners(AS_OF) if "Queensland University of Technology" in p.school_name)
    semester, summer = qut.program_options
    assert "9,900 澳幣" in semester.tuition_info and "13,200 澳幣" in semester.tuition_info
    assert "1,350 澳幣" in summer.tuition_info and "13,200" not in summer.tuition_info
    assert "6 門" in qut.course_restrictions
    assert qut.field_evidence["tuition_info"].source_url.endswith("/study-abroad-program/costs")
    assert qut.reference_data["partner_guide_url"].endswith("/study-abroad-program/ready-to-apply")
    assert "不適用兩週" in qut.partner_application_deadline


def test_future_periods_and_partial_partner_rows_get_only_an_estimated_checklist():
    from exchange_info.application_rules import build_personal_application_plan

    for key in SCHOOLS:
        rows = workflows(key)
        for partner in BUNDLES[key].partners(AS_OF)[:2]:
            request = PersonalApplicationPlanRequest(
                home_school=key, academic_year="120", application_round="第一梯次",
                preferences=[{"rank": 1, "school_name": partner.school_name}],
            )
            minimal = partner.model_copy(update={"language_requirement": None})
            plan = build_personal_application_plan(request, [minimal], rows, academic_score_minimum=None)
            checks = {item.code: item for item in plan.choices[0].checks}
            assert checks["language_score"].detail
            assert all(checks[code].status == "needs_confirmation"
                       for code in ("availability", "language_score", "workflow"))
            assert plan.tasks and all(t.task_origin == "reference_year" and t.needs_confirmation
                                      and t.official_deadline_at is None for t in plan.tasks)


def test_writing_limits_match_the_scope_of_the_official_document():
    from exchange_info.application_writing_guidance import WRITING_RULES

    limits = {}
    for key in SCHOOLS:
        for name, text in (("study-plan", "plan"), ("return-report", "back")):
            rule = WRITING_RULES[(key, name)]
            source = BUNDLES[key].payload("home_rules.json")
            assert rule.verified and rule.source_url in source["source_urls"]
            if rule.min_chars or rule.max_chars:
                limits[key, name] = (rule.min_chars, rule.max_chars)
                limit = rule.min_chars or rule.max_chars
                assert f"{limit:,} 字" in source[text]
                assert rule.count_field_ids
    # Other schools specify separate sections or a combined autobiography
    # and plan. Applying their word count to the whole form would mislead.
    assert limits == {
        ("nhu", "study-plan"): (2000, None), ("nhu", "return-report"): (2000, None),
        ("ksu", "return-report"): (None, 1000),
    }

def test_liuc_distinguishes_nomination_deadlines_and_inconsistent_learning_agreement_dates():
    school = next(p for p in BUNDLES["nhu"].partners(AS_OF) if "LIUC" in p.school_name)
    flow = next(w for w in workflows("nhu") if w.school_name == school.school_name)
    assert "3 月 31 日" in flow.steps[1].timing
    assert "5 月 1 日" in school.nomination_deadline
    assert school.field_evidence["nomination_deadline"].status == "reference_only"
    assert flow.steps[2].timing == school.partner_application_deadline
    assert all(date in flow.steps[2].timing for date in ("5 月 31 日", "12 月底", "1 月 13 日"))
    assert school.field_evidence["partner_application_deadline"].status == "conflict"
    assert school.reference_data["additional_requirements_url"] in flow.steps[2].source_urls
    assert school.field_evidence["partner_documents"].source_url in flow.steps[2].source_urls
    assert all(credits in school.course_restrictions for credits in ("120 ECTS", "180 ECTS", "30 ECTS"))
    assert not any(step.deadline_at or step.deadline_reminder_eligible for step in flow.steps)


def test_host_deadlines_never_override_a_home_window_or_create_reminders():
    cases = (
        ("tut", "西英格蘭", "10 月 31 日", "9 月 30 日", "2 月 27 日"),
        ("hk", "BINUS", "5 月 16 至 30 日", "5 月 15 日", "5 月 20 日"),
        ("ntsu", "南卡羅來納", "10 月 15 日", None, "未列入 115-2"),
    )
    for key, name, deadline, nomination, home_date in cases:
        row = next(p for p in BUNDLES[key].partners(AS_OF) if name in p.school_name)
        flow = next(w for w in workflows(key) if w.school_name == row.school_name)
        evidence = row.field_evidence["partner_application_deadline"]
        assert deadline in row.partner_application_deadline
        assert home_date in row.application_deadline and home_date in flow.steps[1].timing
        assert row.application_deadline != row.partner_application_deadline == flow.steps[2].timing
        assert row.field_evidence["partner_documents"].reference_excerpt in flow.steps[2].details
        assert not any(s.deadline_at or s.deadline_reminder_eligible for s in flow.steps)
        assert evidence.source_url in flow.steps[2].source_urls
        if nomination:
            assert nomination in row.nomination_deadline and evidence.status == "reference_only"
        else:
            assert "9 月 30 日" in row.partner_application_deadline
            assert row.reference_data["additional_requirements_url"] in flow.steps[2].source_urls
            assert evidence.status == "conflict" and row.nomination_deadline is None


def test_ntsu_thammasat_short_term_window_transitions_without_timed_reminders():
    for when, status in (
        (datetime(2026, 12, 10, 23, 59, 59, tzinfo=TAIPEI), "upcoming"),
        (datetime(2026, 12, 11, 0, 0, 0, tzinfo=TAIPEI), "open"),
        (datetime(2026, 12, 17, 10, 0, 0, tzinfo=TAIPEI), "open"),
        (datetime(2026, 12, 31, 23, 59, 59, tzinfo=TAIPEI), "open"),
        (datetime(2027, 1, 1, 0, 0, 0, tzinfo=TAIPEI), "closed"),
    ):
        d = BUNDLES["ntsu"].dashboard(reference_time=when)
        period = next(p for p in d.application_periods if p.application_round == "115 法政短期交流")
        assert period.status.value == status
        assert period.scope == "short_course"
        assert period.deadline_at is None
        assert not period.reminder_eligible
        assert not any(row.availability_status == "open" for row in d.partner_universities)

