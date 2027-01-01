"""Regression tests for SEO Audit PR 1 (J01 SEO side, J02, J04, J05).

Verifies every 'Done when' contract from seo-audit-app.uniway-tw.com:
- J01 (SEO side):
  1. Zero followable /schools/{home}/partners/{hex} links on /partners/{country}/{slug}
     (including /partners/japan/waseda-university 18 -> 0) and across /schools/* & /destinations/*.
  2. Non-indexable long-tail /partners/{country}/{slug} links on /partners, /partners/{country},
     /schools/{home}, and /destinations/{slug} carry rel="nofollow", while indexable partner hubs
     keep followable links intact (no rel="nofollow").
  3. All 37 unrevived noindex /guides/* links on /guides and #related sections carry rel="nofollow",
     while all indexable guides keep followable links intact.
  4. Parameterized /tools/*?... links emitted by seo.py (e.g., /destinations/{slug} budget calculator)
     carry rel="nofollow".
- J02:
  All 30 audited indexable /partners/{country} hubs (plus any other indexable country hubs) appear
  in /sitemaps/partners.xml with real YYYY-MM-DD lastmod, zero duplication with /sitemaps/pages.xml,
  HTTP 200, indexable robots, self-referencing canonical, and zero orphan hubs from /partners.
- J04:
  /privacy and /terms support both GET and HEAD (HTTP 200), emit self canonical and brand og:image.
- J05:
  /oia emits both <meta name="robots" content="noindex, nofollow"> and X-Robots-Tag: noindex, nofollow,
  and homepage / links to /oia with rel="nofollow".
"""
from __future__ import annotations

import re
from xml.etree import ElementTree as ET

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from exchange_info import cross_school_partners as csp
from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.seo import INDEXABLE_GUIDE_SLUGS, NOINDEX_GUIDE_SLUGS
from exchange_info.seo_guides import COUNTRIES
from exchange_info.university_registry import SUPPORTED_UNIVERSITIES

ORIGIN = "https://app.uniway-tw.com"
HEX_PARTNER_RE = re.compile(r"^/schools/[^/]+/partners/[0-9a-f]{20}$")
PARTNER_DETAIL_RE = re.compile(r"^/partners/[^/]+/[^/]+$")

J02_REQUIRED_COUNTRIES = (
    "australia",
    "austria",
    "canada",
    "czechia",
    "finland",
    "france",
    "germany",
    "hong-kong",
    "india",
    "indonesia",
    "italy",
    "japan",
    "lithuania",
    "mainland-china",
    "malaysia",
    "mexico",
    "netherlands",
    "new-zealand",
    "philippines",
    "poland",
    "russia",
    "singapore",
    "south-korea",
    "spain",
    "switzerland",
    "thailand",
    "turkey",
    "united-kingdom",
    "united-states",
    "vietnam",
)


@pytest.fixture(scope="module")
def warmed_client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", ORIGIN)
        patch.setenv("EXCHANGE_CONTACT_EMAIL", "hello@example.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("seo-audit-pr1"))
        app.state.seo_warm_core_pages()
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def _parse_urlset(xml_bytes: bytes) -> dict[str, str]:
    root = ET.fromstring(xml_bytes)
    result: dict[str, str] = {}
    for node in root.findall(".//{*}url"):
        loc = node.find("{*}loc")
        mod = node.find("{*}lastmod")
        if loc is not None and loc.text:
            result[loc.text] = (mod.text or "").strip() if mod is not None else ""
    return result


def _has_nofollow(tag) -> bool:
    rel = tag.get("rel") or []
    if isinstance(rel, str):
        rel = rel.split()
    return "nofollow" in [token.lower() for token in rel]


def test_j01_waseda_and_partner_pages_have_zero_followable_hex_links(warmed_client):
    for path in (
        "/partners/japan/waseda-university",
        "/partners/germany/technical-university-of-munich",
        "/partners/south-korea/yonsei-university",
        "/partners/japan/chiba-university",
        "/partners/lithuania/vilnius-university",
    ):
        resp = warmed_client.get(path)
        assert resp.status_code == 200, path
        soup = BeautifulSoup(resp.text, "html.parser")
        hex_links = [a for a in soup.select("a[href]") if HEX_PARTNER_RE.match(a["href"])]
        assert hex_links, f"{path}: expected contracted school detail links"
        followable_hex = [a["href"] for a in hex_links if not _has_nofollow(a)]
        assert followable_hex == [], f"{path}: leaked {len(followable_hex)} followable hex links"
        # Clean /schools/{id} links remain followable
        home_links = [a for a in soup.select("a.cs-home-dir-link[href^='/schools/']")]
        assert home_links and all(not _has_nofollow(a) for a in home_links)

    # Confirm Waseda specifically has >= 15 hex detail links and 0 followable hex links
    waseda_soup = BeautifulSoup(warmed_client.get("/partners/japan/waseda-university").text, "html.parser")
    waseda_hex = [a for a in waseda_soup.select("a[href]") if HEX_PARTNER_RE.match(a["href"])]
    assert len(waseda_hex) >= 15
    assert all(_has_nofollow(a) for a in waseda_hex)


def test_j01_partner_directories_schools_and_destinations_isolate_noindex_long_tail_partners(warmed_client):
    partners_map = _parse_urlset(warmed_client.get("/sitemaps/partners.xml").content)
    indexable_partner_paths = {
        loc.removeprefix(ORIGIN)
        for loc in partners_map
        if PARTNER_DETAIL_RE.match(loc.removeprefix(ORIGIN))
    }
    assert len(indexable_partner_paths) >= 300

    # 1. /partners and sample /partners/{country} hubs
    for dir_path in ("/partners", "/partners/japan", "/partners/australia", "/partners/belgium", "/partners/germany"):
        resp = warmed_client.get(dir_path)
        assert resp.status_code == 200, dir_path
        soup = BeautifulSoup(resp.text, "html.parser")
        partner_links = [a for a in soup.select("a[href]") if PARTNER_DETAIL_RE.match(a["href"])]
        assert partner_links, dir_path
        leaked_noindex = [
            a["href"] for a in partner_links
            if a["href"] not in indexable_partner_paths and not _has_nofollow(a)
        ]
        over_blocked_indexable = [
            a["href"] for a in partner_links
            if a["href"] in indexable_partner_paths and _has_nofollow(a)
        ]
        assert leaked_noindex == [], f"{dir_path}: leaked non-indexable partner links without nofollow: {leaked_noindex[:5]}"
        assert over_blocked_indexable == [], f"{dir_path}: wrongly added nofollow to indexable partners: {over_blocked_indexable[:5]}"

    # 2. All 80 /schools/{id} pages: zero followable links to non-indexable partners or hex URLs,
    #    while indexable partner hubs remain followable.
    checked_indexable_follow = 0
    checked_noindex_nofollow = 0
    for u in SUPPORTED_UNIVERSITIES:
        resp = warmed_client.get(f"/schools/{u.id}")
        assert resp.status_code == 200, u.id
        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.select("a[href]"):
            href = a["href"]
            if HEX_PARTNER_RE.match(href):
                assert _has_nofollow(a), f"/schools/{u.id}: followable hex link {href}"
            elif PARTNER_DETAIL_RE.match(href):
                if href in indexable_partner_paths:
                    assert not _has_nofollow(a), f"/schools/{u.id}: indexable partner {href} must not be nofollow"
                    checked_indexable_follow += 1
                else:
                    assert _has_nofollow(a), f"/schools/{u.id}: non-indexable partner {href} missing rel=nofollow"
                    checked_noindex_nofollow += 1
        # /schools/nuu links to /partners/other (non-indexable catch-all) with rel="nofollow"
        for a in soup.select('a[href="/partners/other"]'):
            assert _has_nofollow(a), f"/schools/{u.id}: /partners/other must be nofollow"

    assert checked_indexable_follow > 500
    assert checked_noindex_nofollow > 1000

    # 3. All /destinations/{slug} pages: zero followable links to non-indexable partners or ?country= tools
    for slug in COUNTRIES:
        resp = warmed_client.get(f"/destinations/{slug}")
        assert resp.status_code == 200, slug
        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.select("a[href]"):
            href = a["href"]
            if PARTNER_DETAIL_RE.match(href):
                if href in indexable_partner_paths:
                    assert not _has_nofollow(a), f"/destinations/{slug}: indexable partner {href} must not be nofollow"
                else:
                    assert _has_nofollow(a), f"/destinations/{slug}: non-indexable partner {href} missing rel=nofollow"
            if href.startswith(("/tools/", "/data/")) and "?" in href:
                assert _has_nofollow(a), f"/destinations/{slug}: parameterized link {href} missing rel=nofollow"


def test_j01_noindex_guides_have_nofollow_while_indexable_guides_stay_followable(warmed_client):
    assert len(NOINDEX_GUIDE_SLUGS) == 37

    # 1. /guides public index
    guides_soup = BeautifulSoup(warmed_client.get("/guides").text, "html.parser")
    cards = guides_soup.select(".editorial-card > a[href^='/guides/']")
    assert len(cards) == len(INDEXABLE_GUIDE_SLUGS) + len(NOINDEX_GUIDE_SLUGS)
    noindex_seen = 0
    indexable_seen = 0
    for a in cards:
        slug = a["href"].removeprefix("/guides/")
        if slug in NOINDEX_GUIDE_SLUGS:
            assert _has_nofollow(a), f"/guides: noindex guide {slug} missing rel=nofollow"
            noindex_seen += 1
        else:
            assert not _has_nofollow(a), f"/guides: indexable guide {slug} must not have rel=nofollow"
            indexable_seen += 1
    assert noindex_seen == 37
    assert indexable_seen == len(INDEXABLE_GUIDE_SLUGS)

    # 2. Indexable guides whose #related or cluster links touch noindex guides or non-indexable partners
    for slug in ("exchange-interview-practice", "exchange-medium-of-instruction", "natural-writing-prompts"):
        soup = BeautifulSoup(warmed_client.get(f"/guides/{slug}").text, "html.parser")
        for a in soup.select('a[href^="/guides/"]'):
            target = a["href"].removeprefix("/guides/")
            if target in NOINDEX_GUIDE_SLUGS:
                assert _has_nofollow(a), f"/guides/{slug}: related link to noindex guide {target} missing rel=nofollow"
            elif target in INDEXABLE_GUIDE_SLUGS:
                assert not _has_nofollow(a), f"/guides/{slug}: related link to indexable guide {target} must not be nofollow"

    # Non-indexable partner link in cluster links (/partners/sweden/uppsala-university) is also nofollow
    ntnu_soup = BeautifulSoup(warmed_client.get("/guides/ntnu-exchange-master-application-credits").text, "html.parser")
    uppsala = ntnu_soup.select_one('a[href="/partners/sweden/uppsala-university"]')
    assert uppsala is not None and _has_nofollow(uppsala)


def test_j02_all_30_audited_and_indexable_country_hubs_in_partners_sitemap_without_duplication(warmed_client):
    pages_map = _parse_urlset(warmed_client.get("/sitemaps/pages.xml").content)
    partners_map = _parse_urlset(warmed_client.get("/sitemaps/partners.xml").content)

    # Zero overlap between pages.xml and partners.xml
    assert set(pages_map).isdisjoint(set(partners_map))

    # Every one of the 30 audited J02 /partners/{country} hubs is present in partners.xml with valid lastmod
    for c_slug in J02_REQUIRED_COUNTRIES:
        full_url = f"{ORIGIN}/partners/{c_slug}"
        assert full_url in partners_map, f"Missing J02 country hub in /sitemaps/partners.xml: {full_url}"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", partners_map[full_url]), f"Invalid lastmod for {full_url}"

        resp = warmed_client.get(f"/partners/{c_slug}", follow_redirects=False)
        assert resp.status_code == 200, c_slug
        assert "noindex" not in resp.headers.get("x-robots-tag", "").lower(), c_slug
        soup = BeautifulSoup(resp.text, "html.parser")
        assert soup.select_one('meta[name="robots"]')["content"].startswith("index, follow"), c_slug
        assert soup.select_one('link[rel="canonical"]')["href"] == full_url, c_slug

    # Every /partners/{country} hub in partners.xml is non-orphan (linked from /partners) and 200/indexable
    dir_soup = BeautifulSoup(warmed_client.get("/partners").text, "html.parser")
    dir_country_links = {
        a["href"] for a in dir_soup.select('a[href^="/partners/"]')
        if re.fullmatch(r"/partners/[^/]+", a["href"]) and not _has_nofollow(a)
    }
    sitemap_country_paths = {
        loc.removeprefix(ORIGIN) for loc in partners_map
        if re.fullmatch(r"/partners/[^/]+", loc.removeprefix(ORIGIN))
    }
    assert len(sitemap_country_paths) >= 30
    assert sitemap_country_paths <= dir_country_links, (
        f"Orphan country hubs in partners.xml not linked from /partners: {sorted(sitemap_country_paths - dir_country_links)}"
    )

    # Non-indexable catch-all /partners/other is excluded from sitemap and marked noindex, follow
    assert f"{ORIGIN}/partners/other" not in partners_map
    other_resp = warmed_client.get("/partners/other", follow_redirects=False)
    assert other_resp.status_code == 200
    other_soup = BeautifulSoup(other_resp.text, "html.parser")
    assert other_soup.select_one('meta[name="robots"]')["content"] == "noindex, follow"

    # Non-indexable country breadcrumb & footer links on a thin country's partner page carry rel="nofollow"
    dk_resp = warmed_client.get("/partners/denmark/university-of-copenhagen", follow_redirects=False)
    assert dk_resp.status_code == 200
    dk_soup = BeautifulSoup(dk_resp.text, "html.parser")
    dk_country_links = dk_soup.select('a[href="/partners/denmark"]')
    assert dk_country_links and all(_has_nofollow(a) for a in dk_country_links)


def test_j04_privacy_and_terms_support_head_200_canonical_and_og_image(warmed_client):
    expected_og_image = f"{ORIGIN}/static/assets/brand/og-image.png"
    for path in ("/privacy", "/terms"):
        head_resp = warmed_client.head(path)
        assert head_resp.status_code == 200, f"HEAD {path} returned {head_resp.status_code}"
        assert head_resp.content == b""

        get_resp = warmed_client.get(path)
        assert get_resp.status_code == 200
        assert "{{" not in get_resp.text
        soup = BeautifulSoup(get_resp.text, "html.parser")
        assert soup.select_one('link[rel="canonical"]')["href"] == f"{ORIGIN}{path}"
        assert soup.select_one('meta[property="og:url"]')["content"] == f"{ORIGIN}{path}"
        assert soup.select_one('meta[property="og:image"]')["content"] == expected_og_image
        assert soup.select_one('meta[property="og:type"]')["content"] == "website"
        assert soup.select_one('meta[property="og:site_name"]')["content"] == "UniWay"
        assert soup.select_one('meta[property="og:title"]')["content"]
        assert soup.select_one('meta[property="og:description"]')["content"]
        assert soup.select_one('meta[name="twitter:card"]')["content"] == "summary_large_image"
        assert soup.select_one('meta[name="twitter:image"]')["content"] == expected_og_image


def test_j05_oia_has_dual_noindex_and_homepage_links_with_nofollow(warmed_client):
    oia_resp = warmed_client.get("/oia")
    assert oia_resp.status_code == 200
    assert "noindex" in oia_resp.headers.get("x-robots-tag", "").lower()
    assert "nofollow" in oia_resp.headers.get("x-robots-tag", "").lower()
    oia_soup = BeautifulSoup(oia_resp.text, "html.parser")
    robots_meta = oia_soup.select_one('meta[name="robots"]')
    assert robots_meta is not None
    assert robots_meta["content"] == "noindex, nofollow"

    # Homepage (/) links to /oia exclusively with rel="nofollow"
    home_resp = warmed_client.get("/")
    assert home_resp.status_code == 200
    home_soup = BeautifulSoup(home_resp.text, "html.parser")
    oia_links = home_soup.select('a[href="/oia"]')
    assert len(oia_links) >= 1
    assert all(_has_nofollow(a) for a in oia_links)
