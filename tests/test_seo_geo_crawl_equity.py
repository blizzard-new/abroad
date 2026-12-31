"""Regression tests for PR C: GSC crawl-equity consolidation, /destinations GEO, and striking-distance school SEO.

Covers:
1. Elimination of followable noindex /schools/*/partners/<20hex> crawl-budget leaks on /destinations/*
   and /schools/*, replacing resolved links with direct canonical /partners/{country}/{slug} hubs and
   enforcing rel="nofollow" on any unresolved fallback links + canonical consolidation on /schools/*/partners/<hex>.
2. /destinations/* GEO upgrades: dateModified, SpeakableSpecification matching DOM selectors,
   40-60 char Direct Answer Capsule ([data-core-conclusion]), top 12-20 featured canonical partner hubs,
   and bidirectional links to /data/*, /tools/*, and /guides/*.
3. GSC striking-distance /schools/{id} <title> (<=65 chars, front-loaded search phrasing) and
   40-60 char Direct Answer Capsule backed by live DB counts without "其中 0 所標示為名單列載" regressions.
"""
from __future__ import annotations

import json
import re
from collections import Counter

import pytest
from bs4 import BeautifulSoup
from fastapi import FastAPI
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.models import PartnerUniversity
from exchange_info.seo import PARTNER_TITLE_MAX_LEN, SeoSettings, create_seo_router, partner_id
from exchange_info.seo_guides import COUNTRIES
from exchange_info.university_registry import SUPPORTED_UNIVERSITIES

HEX_PARTNER_RE = re.compile(r"^/schools/[^/]+/partners/[0-9a-f]{20}$")
CANONICAL_PARTNER_RE = re.compile(r"^/partners/[^/]+/[^/]+$")
FORBIDDEN_ZERO_PHRASES = ("其中 0 所標示為名單列載", "其中 0 所標示名單列載", "名單列載 0 所")


@pytest.fixture(scope="module")
def warmed_client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("seo-geo-crawl-equity"))
        app.state.seo_warm_core_pages()
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def _hex_partner_links(soup: BeautifulSoup) -> tuple[list, list]:
    all_hex = [a for a in soup.select("a[href]") if HEX_PARTNER_RE.match(a["href"])]
    followable = [a for a in all_hex if "nofollow" not in (a.get("rel") or [])]
    return all_hex, followable


def test_destinations_japan_and_all_countries_consolidate_crawl_equity_and_geo_signals(warmed_client):
    for slug in COUNTRIES:
        resp = warmed_client.get(f"/destinations/{slug}")
        assert resp.status_code == 200, slug
        assert len(resp.content) < 130_000, f"/destinations/{slug} HTML too large: {len(resp.content)} B"
        soup = BeautifulSoup(resp.text, "html.parser")

        # 1. Zero followable noindex /schools/*/partners/<hex> leaks
        _all_hex, followable_hex = _hex_partner_links(soup)
        assert followable_hex == [], f"/destinations/{slug} leaked {len(followable_hex)} followable hex links"

        # 2. Top 12-20 featured canonical /partners/{slug}/{inst} hubs in #featured-partners
        featured_section = soup.select_one("section#featured-partners")
        assert featured_section is not None, f"/destinations/{slug} missing #featured-partners"
        featured_hrefs = list(dict.fromkeys(
            a["href"] for a in featured_section.select("a[href]")
            if a["href"].startswith(f"/partners/{slug}/") and "/inst-" not in a["href"]
        ))
        assert 12 <= len(featured_hrefs) <= 20, f"/destinations/{slug} featured canonical hub count={len(featured_hrefs)}"

        # 3. Avoid repeating hundreds of duplicate /schools/{id} links in main content
        main_school_links = Counter(
            a["href"] for a in soup.select('main a[href^="/schools/"]')
            if re.fullmatch(r"/schools/[a-z0-9-]+", a["href"])
        )
        assert main_school_links, f"/destinations/{slug} missing /schools/{{id}} table links"
        assert max(main_school_links.values()) == 1, f"/destinations/{slug} duplicated home school links: {main_school_links.most_common(3)}"

        # 4. Direct Answer Capsule ([data-core-conclusion]) strictly 40-60 chars
        capsule = soup.select_one("[data-core-conclusion]")
        assert capsule is not None, f"/destinations/{slug} missing [data-core-conclusion]"
        capsule_text = capsule.get_text(strip=True)
        assert 40 <= len(capsule_text) <= 60, f"/destinations/{slug} capsule len={len(capsule_text)}: {capsule_text!r}"

        # 5. CollectionPage JSON-LD includes valid dateModified and SpeakableSpecification matching DOM
        ld_nodes = [json.loads(s.string) for s in soup.select('script[type="application/ld+json"]')]
        collection = next((n for n in ld_nodes if n.get("@type") == "CollectionPage"), None)
        assert collection is not None, f"/destinations/{slug} missing CollectionPage JSON-LD"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", collection.get("dateModified", "")), f"/destinations/{slug} invalid dateModified"
        speakable = collection.get("speakable")
        assert speakable and speakable.get("@type") == "SpeakableSpecification", f"/destinations/{slug} missing SpeakableSpecification"
        assert speakable.get("cssSelector"), f"/destinations/{slug} empty speakable cssSelector"
        for selector in speakable["cssSelector"]:
            assert soup.select_one(selector) is not None, f"/destinations/{slug} speakable selector {selector!r} missing in DOM"

        # 6. Bidirectional internal links to /data/*, /tools/*, and /guides/* inside <main>
        main_hrefs = {a["href"] for a in soup.select("main a[href]")}
        for required_link in (
            "/data/taiwan-exchange-overview",
            "/data/deadlines",
            "/data/destination-costs",
            "/data/language-requirements",
            "/tools/housing-remittance-calculator",
            "/tools/language-score-converter",
            "/tools/ects-credit-converter",
            "/guides/exchange-eligibility",
            "/guides/exchange-budget",
        ):
            assert required_link in main_hrefs, f"/destinations/{slug} missing bidirectional link {required_link}"
        assert any(h.startswith("/tools/exchange-budget-calculator") for h in main_hrefs)

        # 7. Meta description stays in Google/Bing 115-155 char sweet spot
        desc = soup.select_one('meta[name="description"]')["content"]
        assert 115 <= len(desc) <= 155, f"/destinations/{slug} desc len={len(desc)}"

    # Spot-check /destinations/japan canonical hubs & zero hex links
    japan_soup = BeautifulSoup(warmed_client.get("/destinations/japan").text, "html.parser")
    japan_hex, japan_follow = _hex_partner_links(japan_soup)
    assert japan_hex == [] and japan_follow == []
    assert japan_soup.select_one('a[href="/partners/japan/waseda-university"]') is not None
    assert japan_soup.select_one('a[href="/partners/japan/chiba-university"]') is not None


def test_schools_ntu_and_all_80_schools_converge_noindex_hex_links_and_canonicalize_detail_pages(warmed_client):
    # 1. /schools/ntu converges all 289 cards directly onto canonical /partners/{country}/{slug}
    ntu_resp = warmed_client.get("/schools/ntu")
    assert ntu_resp.status_code == 200
    ntu_soup = BeautifulSoup(ntu_resp.text, "html.parser")
    ntu_all_hex, ntu_follow_hex = _hex_partner_links(ntu_soup)
    assert ntu_follow_hex == [], f"/schools/ntu still has {len(ntu_follow_hex)} followable hex links"
    assert ntu_all_hex == [], f"/schools/ntu unexpectedly kept {len(ntu_all_hex)} raw hex links after warm index"

    ntu_card_hrefs = [a["href"] for a in ntu_soup.select(".cards a[href]")]
    assert len(ntu_card_hrefs) >= 250
    assert all(CANONICAL_PARTNER_RE.match(h) and "/inst-" not in h for h in ntu_card_hrefs)

    # 2. All 80 /schools/{id} pages emit zero followable /schools/*/partners/<hex> links
    for u in SUPPORTED_UNIVERSITIES:
        resp = warmed_client.get(f"/schools/{u.id}")
        assert resp.status_code == 200, u.id
        soup = BeautifulSoup(resp.text, "html.parser")
        _all_hex, follow_hex = _hex_partner_links(soup)
        assert follow_hex == [], f"/schools/{u.id} leaked {len(follow_hex)} followable hex links"

    # 3. /schools/ntu/partners/<hex> keeps robots=noindex, follow while pointing canonical to /partners/{country}/{slug}
    ntu_detail = warmed_client.get("/schools/ntu/partners/e9e209a55751f62a4603")
    assert ntu_detail.status_code == 200
    detail_soup = BeautifulSoup(ntu_detail.text, "html.parser")
    assert detail_soup.select_one('meta[name="robots"]')["content"] == "noindex, follow"
    canonical = detail_soup.select_one('link[rel="canonical"]')["href"]
    assert canonical.startswith("https://app.uniway-tw.com/partners/") and "/inst-" not in canonical
    assert detail_soup.select_one('meta[property="og:url"]')["content"] == canonical
    _detail_all_hex, detail_follow_hex = _hex_partner_links(detail_soup)
    assert detail_follow_hex == [], f"Detail page related links leaked {len(detail_follow_hex)} followable hex links"
    # Verify the canonical target itself resolves cleanly (200 or 301)
    canonical_path = canonical.removeprefix("https://app.uniway-tw.com")
    assert warmed_client.get(canonical_path, follow_redirects=False).status_code in {200, 301}


def test_unresolved_partner_uses_nofollow_card_and_self_canonical_on_hex_detail():
    unresolved = PartnerUniversity(
        school_name="測試未對應學院",
        country="日本",
        program_type="校級交換",
        availability_status="open",
        source_url="https://oia.ntu.edu.tw/sample",
    )
    app = FastAPI()
    app.include_router(create_seo_router(SeoSettings("https://app.uniway-tw.com", True), lambda _: ([unresolved], None)))
    expected_hex_path = f"/schools/ntu/partners/{partner_id(unresolved)}"
    with TestClient(app) as client:
        school_soup = BeautifulSoup(client.get("/schools/ntu").text, "html.parser")
        card_link = school_soup.select_one(f'.cards a[href="{expected_hex_path}"]')
        assert card_link is not None
        assert "nofollow" in (card_link.get("rel") or [])

        detail_soup = BeautifulSoup(client.get(expected_hex_path).text, "html.parser")
        assert detail_soup.select_one('meta[name="robots"]')["content"] == "noindex, follow"
        assert detail_soup.select_one('link[rel="canonical"]')["href"] == f"https://app.uniway-tw.com{expected_hex_path}"


def test_striking_distance_and_all_80_schools_titles_capsules_and_zero_regression(warmed_client):
    striking_targets = {
        "tku": ("淡江大學", "淡江大學"),
        "fcu": ("逢甲大學", "逢甲大學"),
        "nccu": ("國立政治大學", "政大"),
        "ntu": ("國立臺灣大學", "臺大"),
        "ntou": ("國立臺灣海洋大學", "海大"),
        "ccu": ("國立中正大學", "中正"),
        "ncku": ("國立成功大學", "成大"),
    }
    for sid, (full_name, query_token) in striking_targets.items():
        resp = warmed_client.get(f"/schools/{sid}")
        assert resp.status_code == 200, sid
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text(strip=True)
        assert len(title) <= PARTNER_TITLE_MAX_LEN, f"/schools/{sid} title too long ({len(title)}): {title!r}"
        assert full_name in title and query_token in title, f"/schools/{sid} title missing query token: {title!r}"
        assert "交換學校名單、語檢門檻與申請條件" in title, f"/schools/{sid} unexpected title: {title!r}"
        assert re.search(r"\d+\s*校", title), f"/schools/{sid} title missing real partner count: {title!r}"

    # Exhaustive check across all 80 Taiwan universities
    for u in SUPPORTED_UNIVERSITIES:
        resp = warmed_client.get(f"/schools/{u.id}")
        assert resp.status_code == 200, u.id
        for bad in FORBIDDEN_ZERO_PHRASES:
            assert bad not in resp.text, f"/schools/{u.id} regressed with {bad!r}"

        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text(strip=True)
        assert len(title) <= PARTNER_TITLE_MAX_LEN, f"/schools/{u.id} title len={len(title)}: {title!r}"
        assert u.school_name in title and "交換學校名單" in title, f"/schools/{u.id}: {title!r}"

        desc = soup.select_one('meta[name="description"]')["content"]
        assert 115 <= len(desc) <= 155, f"/schools/{u.id} desc len={len(desc)}"

        capsule = soup.select_one("[data-core-conclusion]")
        assert capsule is not None, f"/schools/{u.id} missing [data-core-conclusion]"
        capsule_text = capsule.get_text(strip=True)
        assert 40 <= len(capsule_text) <= 60, f"/schools/{u.id} capsule len={len(capsule_text)}: {capsule_text!r}"
        assert re.search(r"\d+\s*所", capsule_text) and re.search(r"\d+\s*國", capsule_text), (
            f"/schools/{u.id} capsule missing real partner/country counts: {capsule_text!r}"
        )

        ld_nodes = [json.loads(s.string) for s in soup.select('script[type="application/ld+json"]')]
        webpage = next((n for n in ld_nodes if n.get("@type") == "WebPage"), None)
        assert webpage is not None, f"/schools/{u.id} missing WebPage JSON-LD"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", webpage.get("dateModified", "")), f"/schools/{u.id} missing dateModified"
        speakable = webpage.get("speakable")
        assert speakable and speakable.get("@type") == "SpeakableSpecification"
        for selector in speakable["cssSelector"]:
            assert soup.select_one(selector) is not None, f"/schools/{u.id} speakable selector {selector!r} not in DOM"
