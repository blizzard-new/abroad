"""Regression tests for Google indexing structural fixes (2026-12-30).

Covers:
1. /sitemaps/partners.xml pruning to high-consensus + allowlisted/curated hubs (200-350 URLs)
   and thin long-tail partners marked ``noindex, follow`` without harming /partners directories.
2. Zero blank/missing <lastmod> in /sitemaps/partners.xml and dynamic child <lastmod> on /sitemap.xml.
3. Single-flight + SWR in-memory sitemap caching and Cache-Control headers (< 200 ms warmed).
4. Reversed 301 fix for Shanghai University of Finance and Economics (fiance -> finance) and
   <= 65-char title enforcement across ICHEC Brussels Management School and all partner entities.
"""
from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree as ET

import pytest
from bs4 import BeautifulSoup
from fastapi import FastAPI
from fastapi.testclient import TestClient

from exchange_info import cross_school_partners as csp
from exchange_info import seo
from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.models import PartnerUniversity
from exchange_info.seo import (
    PARTNER_TITLE_MAX_LEN,
    SeoSettings,
    build_cross_school_partner_title,
    create_seo_router,
)
from exchange_info.university_registry import resolve_university


@pytest.fixture(scope="module")
def warmed_client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("google-index-fix"))
        app.state.seo_warm_core_pages()
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def _parse_urlset(xml_bytes: bytes) -> dict[str, str | None]:
    root = ET.fromstring(xml_bytes)
    out: dict[str, str | None] = {}
    for node in root.findall(".//{*}url"):
        loc = node.find("{*}loc")
        mod = node.find("{*}lastmod")
        if loc is not None and loc.text:
            out[loc.text] = (mod.text or "").strip() if mod is not None else None
    return out


def test_partners_sitemap_pruned_valid_lastmods_and_exact_index_lastmods(warmed_client):
    index_resp = warmed_client.get("/sitemap.xml")
    pages_resp = warmed_client.get("/sitemaps/pages.xml")
    partners_resp = warmed_client.get("/sitemaps/partners.xml")

    for resp in (index_resp, pages_resp, partners_resp):
        assert resp.status_code == 200
        cc = resp.headers.get("cache-control", "")
        assert "public" in cc and "max-age=300" in cc and "stale-while-revalidate=3600" in cc
        etag = resp.headers.get("etag", "")
        assert etag.startswith('W/"')
        r304 = warmed_client.get(str(resp.request.url.path), headers={"If-None-Match": etag})
        assert r304.status_code == 304 and r304.content == b""

    pages_map = _parse_urlset(pages_resp.content)
    partners_map = _parse_urlset(partners_resp.content)

    # Pruned partners.xml sits cleanly inside the target range (200-350 partner hubs + 30-45 country hubs)
    country_hubs = [loc for loc in partners_map if re.fullmatch(r"https://app\.uniway-tw\.com/partners/[^/]+", loc)]
    partner_hubs = [loc for loc in partners_map if re.fullmatch(r"https://app\.uniway-tw\.com/partners/[^/]+/[^/]+", loc)]
    assert 30 <= len(country_hubs) <= 50, f"Unexpected country hub count in partners.xml: {len(country_hubs)}"
    assert 200 <= len(partner_hubs) <= 350, f"Unexpected partner hub count in partners.xml: {len(partner_hubs)}"
    assert len(partners_map) == len(country_hubs) + len(partner_hubs)
    assert not any("/inst-" in loc for loc in partners_map)
    assert not any("?home=" in loc for loc in partners_map)

    # Every URL in partners.xml has a valid YYYY-MM-DD <lastmod> (zero blank/missing)
    for loc, mod in partners_map.items():
        assert mod is not None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", mod), f"Invalid lastmod for {loc}: {mod!r}"
    # Multiple authentic check dates are preserved instead of stamping a single synthetic date
    assert len(set(partners_map.values())) >= 2

    # /sitemap.xml exposes dynamic <lastmod> matching the max date of each child sitemap
    idx_root = ET.fromstring(index_resp.content)
    child_mods = {
        node.find("{*}loc").text: (node.find("{*}lastmod").text or "").strip()
        for node in idx_root.findall(".//{*}sitemap")
        if node.find("{*}loc") is not None and node.find("{*}lastmod") is not None
    }
    assert child_mods == {
        "https://app.uniway-tw.com/sitemaps/pages.xml": max(v for v in pages_map.values() if v),
        "https://app.uniway-tw.com/sitemaps/partners.xml": max(v for v in partners_map.values() if v),
    }

    # Warmed sitemap latency stays well below 200 ms
    for path in ("/sitemap.xml", "/sitemaps/pages.xml", "/sitemaps/partners.xml"):
        t0 = time.perf_counter()
        r = warmed_client.get(path)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert r.status_code == 200
        assert elapsed_ms < 200.0, f"{path} took {elapsed_ms:.1f} ms (>= 200 ms)"


def test_thin_long_tail_partners_are_noindex_follow_and_directories_intact(warmed_client):
    partners_map = _parse_urlset(warmed_client.get("/sitemaps/partners.xml").content)

    # Previously leaked single-home / mis-matched digest / low-home thin pages are now noindex, follow
    for thin_path in (
        "/partners/south-korea/yonsei-university-mirae-campus",
        "/partners/south-korea/anyang-university",
        "/partners/south-korea/hanyang-university-seoul-campus",
        "/partners/belgium/ichec-brussels-management-school",
    ):
        resp = warmed_client.get(thin_path, follow_redirects=False)
        assert resp.status_code == 200, thin_path
        soup = BeautifulSoup(resp.text, "html.parser")
        assert soup.select_one('meta[name="robots"]')["content"] == "noindex, follow", thin_path
        assert soup.select_one('link[rel="canonical"]')["href"] == f"https://app.uniway-tw.com{thin_path}"
        assert f"https://app.uniway-tw.com{thin_path}" not in partners_map

    # Substring digest mis-matches are eliminated on distinct campuses / schools
    for no_digest_path in (
        "/partners/south-korea/yonsei-university-mirae-campus",
        "/partners/south-korea/anyang-university",
        "/partners/south-korea/hanyang-university-seoul-campus",
    ):
        soup = BeautifulSoup(warmed_client.get(no_digest_path).text, "html.parser")
        assert "尚未收錄可對應本校的資料" in soup.find(id="cross-school-experiences").get_text()

    # Curated, allowlisted, and high-consensus hubs remain index, follow and present in partners.xml
    for keep_path in (
        "/partners/japan/waseda-university",
        "/partners/germany/technical-university-of-munich",
        "/partners/netherlands/utrecht-university",
        "/partners/austria/university-of-salzburg",
        "/partners/mainland-china/shanghai-university-of-finance-and-economics",
    ):
        resp = warmed_client.get(keep_path, follow_redirects=False)
        assert resp.status_code == 200, keep_path
        soup = BeautifulSoup(resp.text, "html.parser")
        assert soup.select_one('meta[name="robots"]')["content"].startswith("index, follow"), keep_path
        assert f"https://app.uniway-tw.com{keep_path}" in partners_map

    # /partners and /partners/{country} directory pages remain index, follow with intact canonicals
    for dir_path in ("/partners", "/partners/belgium", "/partners/mainland-china", "/partners/south-korea", "/partners/japan"):
        resp = warmed_client.get(dir_path, follow_redirects=False)
        assert resp.status_code == 200, dir_path
        soup = BeautifulSoup(resp.text, "html.parser")
        assert soup.select_one('meta[name="robots"]')["content"].startswith("index, follow"), dir_path
        assert soup.select_one('link[rel="canonical"]')["href"] == f"https://app.uniway-tw.com{dir_path}"


def test_shanghai_finance_reversed_301_fixed_and_zero_fiance_typo(warmed_client):
    canonical_path = "/partners/mainland-china/shanghai-university-of-finance-and-economics"
    typo_path = "/partners/mainland-china/shanghai-university-of-fiance-and-economics"

    for query in ("", "?home=ncu", "?home=nccu"):
        r301 = warmed_client.get(f"{typo_path}{query}", follow_redirects=False)
        assert r301.status_code == 301
        assert r301.headers["location"] == canonical_path

    resp = warmed_client.get(canonical_path, follow_redirects=False)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")
    assert soup.select_one('link[rel="canonical"]')["href"] == f"https://app.uniway-tw.com{canonical_path}"
    title = soup.title.string or ""
    assert len(title) <= PARTNER_TITLE_MAX_LEN, f"SUFE title too long ({len(title)}): {title!r}"
    assert "上海財經大學" in title
    assert "fiance" not in resp.text.lower()
    assert "Shanghai University of Finance and Economics" in resp.text

    partners_map = _parse_urlset(warmed_client.get("/sitemaps/partners.xml").content)
    assert f"https://app.uniway-tw.com{canonical_path}" in partners_map
    assert f"https://app.uniway-tw.com{typo_path}" not in partners_map


def test_ichec_and_all_partner_titles_within_65_chars(warmed_client):
    ichec_resp = warmed_client.get("/partners/belgium/ichec-brussels-management-school", follow_redirects=False)
    assert ichec_resp.status_code == 200
    ichec_title = BeautifulSoup(ichec_resp.text, "html.parser").title.string or ""
    assert len(ichec_title) <= PARTNER_TITLE_MAX_LEN, f"ICHEC title too long ({len(ichec_title)}): {ichec_title!r}"
    assert "ICHEC" in ichec_title and "UniWay" in ichec_title

    # Exhaustive check over every aggregated partner entity in the real 80-school index
    entities, _ = next(reversed(csp._ENTITY_INDEX_CACHE.values()))
    assert len(entities) >= 3500
    for ent in entities.values():
        t = build_cross_school_partner_title(ent.school_name_zh, ent.school_name_en, len(ent.home_rows))
        assert len(t) <= PARTNER_TITLE_MAX_LEN, f"{ent.canonical_path} title len {len(t)} > 65: {t!r}"
        assert t.endswith("｜UniWay")

    # Edge-case synthetic ultra-long names (bilingual, Chinese-only, English-only)
    for zh, en in (
        ("超級長中文名稱的國際大學附設人文與社會科學院實驗教育中心分校", "Extremely Long Official English University Name With Many Words And Campus Suffix"),
        ("超級長純中文校名範例大學附設全球國際事務與商學管理應用科技學院分校國際教育中心", ""),
        ("", "Super Long English Only Foreign Partner Institution Name With Multiple Campuses And Faculties"),
    ):
        built = build_cross_school_partner_title(zh, en, 12)
        assert len(built) <= PARTNER_TITLE_MAX_LEN
        assert built.endswith("｜UniWay")


def test_partners_sitemap_ttl_cache_single_flight_and_swr(monkeypatch):
    homes = (resolve_university("ntu"), resolve_university("cgu"))
    monkeypatch.setattr(csp, "SUPPORTED_UNIVERSITIES", homes)
    monkeypatch.setattr(seo, "SUPPORTED_UNIVERSITIES", homes)
    monkeypatch.setattr(csp, "_ENTITY_INDEX_CACHE", {})
    monkeypatch.setattr(csp, "_DIRECTORY_CACHE", {})
    monkeypatch.setattr(csp, "_PAGE_DATA_CACHE", {})

    clock = [1000.0]
    monkeypatch.setattr(seo, "monotonic", lambda: clock[0])

    calls = {"n": 0}
    gate = threading.Event()
    entered = threading.Event()
    bg_done = threading.Event()
    current_rows = [
        PartnerUniversity(
            school_name="烏特勒支大學 Utrecht University",
            country="荷蘭",
            program_type="校級交換",
            availability_status="open",
            quota="2",
            quota_status="published",
            source_url="https://oia.ntu.edu.tw/utrecht",
        )
    ]

    def catalogue(_uni):
        calls["n"] += 1
        if calls["n"] == 1:
            entered.set()
            assert gate.wait(5.0)
        if len(current_rows) >= 2:
            bg_done.set()
        return list(current_rows), None

    app = FastAPI()
    app.include_router(create_seo_router(SeoSettings("https://app.uniway-tw.com", True), catalogue))

    with TestClient(app) as client:
        # 1. Single-flight: 6 concurrent cold requests trigger only 1 catalogue sweep (2 homes)
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [pool.submit(client.get, "/sitemaps/partners.xml") for _ in range(6)]
            assert entered.wait(5.0)
            time.sleep(0.05)
            gate.set()
            responses = [f.result(timeout=5.0) for f in futs]

        assert all(r.status_code == 200 for r in responses)
        assert len({r.headers["etag"] for r in responses}) == 1
        assert calls["n"] == len(homes)
        first_etag = responses[0].headers["etag"]

        # 2. Past 60s catalogue TTL but inside 300s Sitemap fresh TTL: zero catalogue calls
        clock[0] += 75.0
        r_fresh = client.get("/sitemaps/partners.xml")
        assert r_fresh.status_code == 200
        assert r_fresh.headers["etag"] == first_etag
        assert calls["n"] == len(homes)

        # /sitemap.xml also serves from cached snapshots with zero extra catalogue calls
        r_idx = client.get("/sitemap.xml")
        assert r_idx.status_code == 200
        assert calls["n"] == len(homes)

        # 3. Past 300s fresh TTL (inside 3600s SWR window): serves stale immediately and refreshes in background
        current_rows.append(
            PartnerUniversity(
                school_name="京都大學 Kyoto University",
                country="日本",
                program_type="校級交換",
                availability_status="open",
                quota="3",
                quota_status="published",
                source_url="https://oia.ntu.edu.tw/kyoto",
            )
        )
        clock[0] += 260.0  # total +335s > 300s fresh TTL
        r_stale = client.get("/sitemaps/partners.xml")
        assert r_stale.status_code == 200
        assert r_stale.headers["etag"] == first_etag
        assert bg_done.wait(5.0)

        deadline = time.monotonic() + 3.0
        r_new = client.get("/sitemaps/partners.xml")
        while r_new.headers["etag"] == first_etag and time.monotonic() < deadline:
            time.sleep(0.02)
            r_new = client.get("/sitemaps/partners.xml")
        assert r_new.headers["etag"] != first_etag
        assert "https://app.uniway-tw.com/partners/japan/kyoto-university" in r_new.text


def test_sitemap_index_stays_200_if_partners_catalogue_is_temporarily_503(monkeypatch):
    from fastapi import HTTPException

    homes = (resolve_university("ntu"), resolve_university("cgu"))
    monkeypatch.setattr(csp, "SUPPORTED_UNIVERSITIES", homes)
    monkeypatch.setattr(seo, "SUPPORTED_UNIVERSITIES", homes)
    monkeypatch.setattr(csp, "_ENTITY_INDEX_CACHE", {})

    def failing_catalogue(_uni):
        raise HTTPException(503, "source unavailable", headers={"Retry-After": "60"})

    app = FastAPI()
    app.include_router(create_seo_router(SeoSettings("https://app.uniway-tw.com", True), failing_catalogue))
    with TestClient(app) as client:
        assert client.get("/sitemaps/partners.xml").status_code == 503
        idx = client.get("/sitemap.xml")
        assert idx.status_code == 200
        root = ET.fromstring(idx.content)
        sitemaps = {
            n.find("{*}loc").text: (n.find("{*}lastmod").text if n.find("{*}lastmod") is not None else None)
            for n in root.findall(".//{*}sitemap")
        }
        assert sitemaps["https://app.uniway-tw.com/sitemaps/pages.xml"] is not None
        assert sitemaps["https://app.uniway-tw.com/sitemaps/partners.xml"] is None

