from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cross_school_partners import (
    validate_cross_school_partner_compliance,
)
from exchange_info.models import CrossSchoolPartnerPageData


def _client(monkeypatch, tmp_path) -> TestClient:
    monkeypatch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://uniway.example")
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "1")
    return TestClient(create_app(data_dir=tmp_path, seo_state_dir=tmp_path / "seo"))


def test_cross_school_partner_data_and_copyright_compliance(monkeypatch, tmp_path) -> None:
    client = _client(monkeypatch, tmp_path)

    dir_res = client.get("/cross-school-partners?limit=50")
    assert dir_res.status_code == 200
    directory = dir_res.json()
    assert directory["total_partner_count"] >= 10
    assert directory["multi_school_partner_count"] >= 3
    assert len(directory["countries"]) >= 3
    slugs = {(item["country_slug"], item["institution_slug"]) for item in directory["items"]}
    assert ("germany", "technical-university-of-munich") in slugs
    assert ("japan", "waseda-university") in slugs

    for country_slug, inst_slug in [
        ("germany", "technical-university-of-munich"),
        ("japan", "waseda-university"),
        ("germany", "lmu-munich"),
    ]:
        res = client.get(f"/cross-school-partners/{country_slug}/{inst_slug}?home=ntu")
        assert res.status_code == 200
        page = CrossSchoolPartnerPageData.model_validate(res.json())
        assert page.canonical_path == f"/partners/{country_slug}/{inst_slug}"
        assert page.contracted_home_count >= 2
        assert len(page.contracted_home_schools) >= 2
        assert len(page.all_home_agreements) >= 18
        assert len(page.living_cost_references) >= 1
        assert len(page.housing_references) >= 1
        assert len(page.course_direction_references) >= 1
        # Some schools have no matched student report. Generated preparation
        # advice must not satisfy the experience count.
        assert page.experience_digests == []

        violations = validate_cross_school_partner_compliance(page)
        assert violations == [], f"Unexpected compliance violations for {inst_slug}: {violations}"


def test_cross_school_partner_upper_layer_switches_home_university(monkeypatch, tmp_path) -> None:
    client = _client(monkeypatch, tmp_path)

    tum_ntu_res = client.get("/cross-school-partners/germany/technical-university-of-munich?home=ntu")
    assert tum_ntu_res.status_code == 200
    tum_ntu = CrossSchoolPartnerPageData.model_validate(tum_ntu_res.json())
    assert tum_ntu.selected_home_id == "ntu"
    ntu_agreement = tum_ntu.selected_home_agreement
    assert ntu_agreement.home_id == "ntu"
    assert ntu_agreement.deadline_source_url.startswith("https://")
    assert len(ntu_agreement.deadline_last_checked_at) == 10
    assert ntu_agreement.internal_online_deadline
    assert ntu_agreement.study_plan_limit

    tum_cgu_res = client.get("/cross-school-partners/德國/慕尼黑工業大學?home=長庚大學")
    assert tum_cgu_res.status_code == 200
    tum_cgu = CrossSchoolPartnerPageData.model_validate(tum_cgu_res.json())
    assert tum_cgu.canonical_path == "/partners/germany/technical-university-of-munich"
    assert tum_cgu.selected_home_id == "cgu"
    assert tum_cgu.selected_home_agreement.home_id == "cgu"


def test_cross_school_partner_html_two_layer_structure_and_seo(monkeypatch, tmp_path) -> None:
    client = _client(monkeypatch, tmp_path)

    # 1. Directory page /partners
    directory_res = client.get("/partners")
    assert directory_res.status_code == 200
    assert "X-Robots-Tag" not in directory_res.headers
    dir_soup = BeautifulSoup(directory_res.text, "html.parser")
    assert dir_soup.find("h1") is not None
    assert "跨校外國合作大學總覽" in dir_soup.find("h1").get_text()
    assert dir_soup.find("a", href="/partners/germany/technical-university-of-munich") is not None
    assert dir_soup.find("a", href="/partners/japan/waseda-university") is not None

    # 2. Country directory page /partners/germany
    country_res = client.get("/partners/germany")
    assert country_res.status_code == 200
    country_soup = BeautifulSoup(country_res.text, "html.parser")
    assert "德國" in country_soup.find("h1").get_text()
    assert country_soup.find("a", href="/partners/germany/technical-university-of-munich") is not None

    # 3. Cross-school partner page /partners/germany/technical-university-of-munich
    tum_res = client.get("/partners/germany/technical-university-of-munich?home=ntu")
    assert tum_res.status_code == 200
    assert "X-Robots-Tag" not in tum_res.headers
    soup = BeautifulSoup(tum_res.text, "html.parser")

    # Canonical always points to clean /partners/germany/technical-university-of-munich
    canonical = soup.find("link", rel="canonical")
    assert canonical is not None
    assert canonical["href"] == "https://uniway.example/partners/germany/technical-university-of-munich"

    # Upper layer (上半部 · 母校規則層)
    upper = soup.find(id="home-rule-layer")
    assert upper is not None
    assert "上半部 · 母校規則層" in upper.get_text()
    active_pill = upper.find("button", attrs={"data-home-switch": "ntu"})
    assert active_pill is not None
    assert "is-active" in active_pill.get("class", [])
    assert upper.find(id="cs-quota-summary") is not None
    assert upper.find(id="cs-language-summary") is not None
    assert upper.find(id="cs-online-deadline") is not None
    assert upper.find(id="cs-paper-deadline") is not None
    assert upper.find(id="cs-study-plan-limit") is not None
    assert upper.find(id="cs-deadline-source-link")["href"].startswith("https://")

    # Conversion hooks (註冊誘因)
    btn_compare = upper.find(id="cs-btn-save-compare")
    btn_draft = upper.find(id="cs-btn-save-draft")
    assert btn_compare is not None
    assert btn_draft is not None
    assert "#partners" in btn_compare["href"]
    assert "#documents" in btn_draft["href"]

    # Lower layer (下半部 · 全台跨校情報層)
    lower = soup.find(id="cross-school-intelligence-layer")
    assert lower is not None
    assert "下半部 · 全台跨校情報層" in lower.get_text()
    assert lower.find(id="cross-school-living-cost") is not None
    assert lower.find(id="cross-school-housing") is not None
    assert lower.find(id="cross-school-courses") is not None
    assert lower.find(id="cross-school-experiences") is not None
    assert lower.find(id="cross-school-contracted-universities") is not None
    assert lower.find("blockquote") is None

    # Every structured source link in lower layer uses https:// or http://
    source_links = lower.select(".cs-intel-source a[data-official-source]")
    assert len(source_links) >= 3
    experiences = lower.find(id="cross-school-experiences")
    assert "尚未收錄可對應本校的資料" in experiences.get_text()
    assert experiences.select(".cs-intel-source a") == []
    for source_link in source_links:
        assert source_link["href"].startswith(("https://", "http://"))

    # The first page contains readable HTML and no all-school interactive payload.
    assert soup.find("script", type="application/json") is None
    assert not soup.select('a[href^="/partners/"][href*="?home="]')
    assert active_pill["aria-pressed"] == "true"
    assert len(tum_res.content) < 175_000
    assert soup.find("script", src=lambda s: s and s.startswith("/static/partner-page.js")) is not None
    schemas = [json.loads(script.string) for script in soup.select('script[type="application/ld+json"]')]
    schema = next(item for item in schemas if item["@type"] == "WebPage")
    assert schema["mainEntity"]["@type"] == "CollegeOrUniversity"
    assert schema["url"] == canonical["href"]

    # Each interaction requests only the selected school's public data.
    selection = client.get("/partners/germany/technical-university-of-munich/home-selection?home=nccu")
    assert selection.status_code == 200
    assert selection.headers["x-robots-tag"] == "noindex"
    assert "max-age=" in selection.headers["cache-control"]
    payload = selection.json()
    assert payload["agreement"]["home_id"] == "nccu"
    assert payload["status"] and payload["heat"]
    assert "政治大學" in client.get("/partners/germany/technical-university-of-munich?home=nccu").text
    monkeypatch.setattr("exchange_info.seo.ncu_window_cache_boundary", lambda: (None, None))
    ncu = client.get("/partners/germany/technical-university-of-munich/home-selection?home=ncu")
    assert ncu.status_code == 200
    assert ncu.headers["cache-control"] == "public, max-age=30"
    assert client.get("/partners/germany/technical-university-of-munich/home-selection?home=missing-school").status_code == 404

    # Chinese path resolves to the same canonical entity
    zh_res = client.get("/partners/日本/早稻田大學?home=nccu")
    assert zh_res.status_code == 200
    zh_soup = BeautifulSoup(zh_res.text, "html.parser")
    assert (
        zh_soup.find("link", rel="canonical")["href"]
        == "https://uniway.example/partners/japan/waseda-university"
    )
    assert "早稻田大學" in zh_soup.find("h1").get_text()


def test_cross_school_partner_sitemap_and_json_api(monkeypatch, tmp_path) -> None:
    client = _client(monkeypatch, tmp_path)

    # Pages sitemap includes /partners
    pages_xml = client.get("/sitemaps/pages.xml")
    assert pages_xml.status_code == 200
    assert "https://uniway.example/partners" in pages_xml.text

    # Dedicated cross-school partners sitemap
    partners_xml = client.get("/sitemaps/partners.xml")
    assert partners_xml.status_code == 200
    root = ET.fromstring(partners_xml.text)
    locs = {
        el.text
        for el in root.findall(
            "{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
        )
    }
    assert "https://uniway.example/partners/germany/technical-university-of-munich" in locs
    assert "https://uniway.example/partners/japan/waseda-university" in locs

    # JSON API endpoints
    api_dir = client.get("/cross-school-partners?country=germany&limit=20")
    assert api_dir.status_code == 200
    dir_json = api_dir.json()
    assert dir_json["total_partner_count"] >= 1
    assert any(
        item["institution_slug"] == "technical-university-of-munich"
        for item in dir_json["items"]
    )

    api_page = client.get("/cross-school-partners/japan/waseda-university?home=ntnu")
    assert api_page.status_code == 200
    page_json = api_page.json()
    assert page_json["institution_slug"] == "waseda-university"
    assert page_json["selected_home_id"] == "ntnu"
    assert page_json["contracted_home_count"] >= 2

    for home_id in ("nkust", "yuntech", "ntou"):
        res = client.get(f"/cross-school-partners/japan/waseda-university?home={home_id}")
        assert res.status_code == 200
        assert res.json()["selected_home_id"] == home_id


def test_build_home_agreement_normalizes_single_char_quota_and_language_fields() -> None:
    from exchange_info.cross_school_partners import _build_home_agreement
    from exchange_info.models import PartnerUniversity
    from exchange_info.university_registry import NKUST

    row = PartnerUniversity(
        country="大陸地區",
        school_name="重慶大學 (Chongqing University)",
        program_type="交換學生",
        quota="4",
        language_requirement="無",
        eligibility="無",
        availability_status="open",
        source_url="https://oia.nkust.edu.tw/unit-4-374-21.html",
    )
    agreement = _build_home_agreement(NKUST, [row])
    assert agreement.home_id == "nkust"
    assert agreement.quota_summary == "4"
    assert agreement.language_requirement_summary == "無"
    assert agreement.eligibility_summary == "無"


def test_home_agreement_preserves_long_valid_rule_text(monkeypatch) -> None:
    """The document workbench must not reject source facts valid at their 600-character limit."""
    from exchange_info import cross_school_partners as partners
    from exchange_info.models import VerifiedRuleFact
    from exchange_info.university_registry import resolve_university

    card = partners.get_verified_school_window_card("cgu")
    long_text = "隔離測試說明" * 100
    updates = {}
    for key in ("online_deadline", "paper_deadline", "study_plan_limit"):
        fact = getattr(card, key).model_dump()
        fact["value_text"] = long_text
        updates[key] = VerifiedRuleFact.model_validate(fact)
    monkeypatch.setattr(partners, "get_verified_school_window_card", lambda _: card.model_copy(update=updates))
    agreement = partners._build_home_agreement(resolve_university("cgu"), None)
    assert agreement.internal_online_deadline == long_text
    assert agreement.internal_paper_deadline == long_text
    assert agreement.study_plan_limit == long_text


def test_public_partner_route_keeps_production_override_private(monkeypatch, tmp_path):
    from exchange_info import api

    client = _client(monkeypatch, tmp_path)
    route = "/cross-school-partners/{country}/{institution}"
    parameters = client.app.openapi()["paths"][route]["get"]["parameters"]
    assert {(p["in"], p["name"]) for p in parameters} == {
        ("path", "country"), ("path", "institution"), ("query", "home"), ("query", "override_plan_count"),
    }
    requested = {}

    def capture_lookup(**kwargs):
        requested.update(kwargs)
        return None

    monkeypatch.setenv("EXCHANGE_ENVIRONMENT", "production")
    monkeypatch.setattr(api, "build_cross_school_partner_page_data", capture_lookup)
    response = client.get("/cross-school-partners/japan/waseda-university?home=ntu&override_plan_count=99")
    assert response.status_code == 404
    assert (requested["country"], requested["institution"], requested["selected_home"]) == (
        "japan", "waseda-university", "ntu",
    )
    assert requested["override_plan_count"] is None


def test_p0_partner_dedup_inst_cleanup_and_clean_redirects(monkeypatch, tmp_path) -> None:
    client = _client(monkeypatch, tmp_path)

    partners_xml = client.get("/sitemaps/partners.xml")
    assert partners_xml.status_code == 200
    root = ET.fromstring(partners_xml.text)
    locs = [
        el.text
        for el in root.findall(
            "{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
        )
        if el.text
    ]
    # Quality-tiered partners.xml retains high-consensus/allowlisted/curated partners (200–360)
    # plus indexable /partners/{country} hubs (30–50), excluding thin single-home long-tail pages.
    assert 230 <= len(locs) <= 420
    assert not any("/inst-" in loc for loc in locs)
    assert not any("?home=" in loc for loc in locs)
    for high_value in (
        "https://uniway.example/partners/netherlands/utrecht-university",
        "https://uniway.example/partners/south-korea/yonsei-university",
        "https://uniway.example/partners/japan/waseda-university",
        "https://uniway.example/partners/germany/technical-university-of-munich",
    ):
        assert high_value in locs

    # Legacy inst-* Utrecht page (with or without ?home=) redirects cleanly to canonical slug
    for query in ("", "?home=ntu"):
        res = client.get(f"/partners/netherlands/inst-1ee055f953fe{query}", follow_redirects=False)
        assert res.status_code == 301
        assert res.headers["location"] == "/partners/netherlands/utrecht-university"

    # Legacy 20-hex ZHAW URL with ?home= redirects cleanly without ?home=
    zhaw = client.get("/partners/switzerland/4cadc4d3de12271f98cc?home=nsysu", follow_redirects=False)
    assert zhaw.status_code == 301
    assert zhaw.headers["location"] == "/partners/switzerland/zurich-university-of-applied-sciences"

    # Consolidated Utrecht page combines NTU, NSYSU, and NCCU without public ?home= partner links
    utrecht_api = client.get("/cross-school-partners/netherlands/utrecht-university").json()
    assert utrecht_api["contracted_home_count"] >= 3
    contracted_ids = {item["home_id"] for item in utrecht_api["contracted_home_schools"]}
    assert {"ntu", "nsysu", "nccu"} <= contracted_ids

    for path in (
        "/partners/netherlands/utrecht-university",
        "/partners/belgium/universite-de-mons",
        "/partners/france/universite-lumiere-lyon2",
        "/partners/spain/jaume-i-university",
        "/partners/switzerland/zurich-university-of-applied-sciences",
    ):
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        soup = BeautifulSoup(resp.text, "html.parser")
        assert not soup.select('a[href^="/partners"][href*="?home="]')
        assert soup.select_one("section#faq") is not None
        ld_types = [json.loads(s.string)["@type"] for s in soup.select('script[type="application/ld+json"]')]
        assert "FAQPage" in ld_types
        desc = soup.select_one('meta[name="description"]')["content"]
        assert 65 <= len(desc) <= 155
