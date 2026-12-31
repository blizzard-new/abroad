"""Regression tests for P0+P1 CWV, /destinations slimming, backend caching, and 28-page GEO standards."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi import FastAPI
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.models import PartnerUniversity
from exchange_info.seo import SeoSettings, create_seo_router, partner_id
from exchange_info.seo_changes import ContentChanges
from exchange_info.seo_guides import COUNTRIES
from exchange_info.tools_and_data_core import FORBIDDEN_TERMS, MANDATORY_DISCLAIMER, WAVE1_PATHS
from exchange_info.university_registry import resolve_university

STATIC_DIR = Path("src/exchange_info/static")


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("cwv-dest-geo"))
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def test_gzip_middleware_and_public_boot_cache_headers(client):
    for path in (
        "/",
        "/universities",
        "/verified-window-deadlines",
        "/destinations/japan",
        "/data/english-taught-partners",
        "/static/app.js",
    ):
        resp = client.get(path, headers={"Accept-Encoding": "gzip"})
        assert resp.status_code == 200, path
        assert resp.headers.get("content-encoding") == "gzip", f"Expected gzip on {path}"

    for path in (
        "/universities",
        "/verified-window-deadlines",
        "/application-center/templates?school=%E9%95%B7%E5%BA%9A%E5%A4%A7%E5%AD%B8&program_type=exchange",
        "/application-period-options?home_school=%E9%95%B7%E5%BA%9A%E5%A4%A7%E5%AD%B8",
        "/coverage?school=%E9%95%B7%E5%BA%9A%E5%A4%A7%E5%AD%B8",
        "/destination-profiles?home_school=%E9%95%B7%E5%BA%9A%E5%A4%A7%E5%AD%B8&compact=true",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
        cc = resp.headers.get("cache-control", "")
        assert "public" in cc and "stale-while-revalidate=" in cc, f"Unexpected Cache-Control on {path}: {cc!r}"


def test_frontend_cwv_and_glide_select_optimizations():
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    select_js = (STATIC_DIR / "application-path-select.js").read_text(encoding="utf-8")
    select_css = (STATIC_DIR / "glide-select.css").read_text(encoding="utf-8")
    globe_js = (STATIC_DIR / "platform-globe.js").read_text(encoding="utf-8")
    icon_motion_js = (STATIC_DIR / "icon-motion.js").read_text(encoding="utf-8")
    motion_js = (STATIC_DIR / "motion.js").read_text(encoding="utf-8")
    home_motion_js = (STATIC_DIR / "home-motion.js").read_text(encoding="utf-8")

    # Parser-blocking lucide script deferred & unused Noto Sans TC stylesheet removed
    assert '<script src="/static/vendor/lucide/0.468.0/lucide.min.js" defer></script>' in html
    assert "notosans-tc.css" not in html

    # boot() no longer blocks splash dismissal on the 6 MB school-images.json manifest
    boot_body = app_js[app_js.index("async function boot()"):]
    assert "loadSchoolImages()" not in boot_body.split("await loadDashboard()")[0]
    assert "scheduleSchoolImagesLoad()" in boot_body
    assert '[data-lucide]:not(svg)' in app_js

    # Mobile rage-click and INP fixes for glide-select
    assert "lastViewportWidth" in select_js
    assert "touch-action:manipulation" in select_css
    assert "characterData:true" not in select_js

    # Eliminate forced layout thrashing in icon-motion / motion / home-motion / globe
    assert "function enhanceBatch(" in icon_motion_js
    assert 'if (document.getElementById("boot-splash")) return;' in motion_js
    assert '!document.getElementById("boot-splash") && visible()' in home_motion_js

    # Mobile globe sampling reduction and post-splash deferral
    assert "MOBILE_BREAKPOINT" in globe_js and "scheduleStart" in globe_js


def test_destinations_pages_are_slim_cached_and_preserve_ssr_content(client):
    japan = client.get("/destinations/japan")
    assert japan.status_code == 200
    assert len(japan.text.encode("utf-8")) < 130_000, f"/destinations/japan HTML still too large: {len(japan.text.encode('utf-8'))} B"
    cc = japan.headers.get("cache-control", "")
    assert "public" in cc and "max-age=300" in cc and "stale-while-revalidate=3600" in cc
    etag = japan.headers.get("etag")
    assert etag and etag.startswith('W/"')
    not_mod = client.get("/destinations/japan", headers={"If-None-Match": etag})
    assert not_mod.status_code == 304 and not_mod.content == b""

    soup = BeautifulSoup(japan.text, "html.parser")
    assert soup.select_one("table.cs-agreement-table") is not None
    assert "生活費" in japan.text and "不是當期名額" in japan.text
    assert soup.select_one('a[href^="/partners/japan/"]') is not None
    assert soup.select_one('a[href="/schools/cgu"]') is not None
    assert soup.select_one('a[href="/schools/ntu"]') is not None
    assert not [
        a for a in soup.select('a[href^="/schools/"]')
        if "/partners/" in a["href"] and "nofollow" not in (a.get("rel") or [])
    ]

    for slug in COUNTRIES:
        resp = client.get(f"/destinations/{slug}")
        assert resp.status_code == 200
        assert len(resp.text.encode("utf-8")) < 130_000, f"/destinations/{slug} exceeded 130KB"
        assert "stale-while-revalidate=3600" in resp.headers.get("cache-control", "")


def test_destination_cache_invalidates_when_partner_data_changes(monkeypatch, tmp_path):
    from exchange_info import seo

    homes = (resolve_university("ntu"), resolve_university("cgu"))
    monkeypatch.setattr(seo, "SUPPORTED_UNIVERSITIES", homes)
    clock = [100.0]
    monkeypatch.setattr(seo, "monotonic", lambda: clock[0])

    current = [
        PartnerUniversity(
            school_name="早稻田大學 Waseda University",
            country="日本",
            program_type="校級交換",
            availability_status="open",
            source_url="https://www.ntu.edu.tw/waseda",
        )
    ]

    app = FastAPI()
    app.include_router(
        create_seo_router(SeoSettings("https://app.uniway-tw.com", True), lambda _: (list(current), None), ContentChanges(tmp_path))
    )
    with TestClient(app) as browser:
        r1 = browser.get("/destinations/japan")
        assert r1.status_code == 200
        assert "/partners/japan/waseda-university" in r1.text
        etag1 = r1.headers["etag"]
        assert browser.get("/destinations/japan", headers={"If-None-Match": etag1}).status_code == 304

        current.append(
            PartnerUniversity(
                school_name="京都大學 Kyoto University",
                country="日本",
                program_type="校級交換",
                availability_status="open",
                source_url="https://www.ntu.edu.tw/kyoto",
            )
        )
        clock[0] += 65.0
        r2 = browser.get("/destinations/japan", headers={"If-None-Match": etag1})
        assert r2.status_code == 200
        assert r2.headers["etag"] != etag1
        assert "京都大學" in r2.text


@pytest.mark.parametrize("path", WAVE1_PATHS)
def test_all_28_tools_and_data_pages_meet_geo_citation_methodology_and_cache_standard(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    cc = resp.headers.get("cache-control", "")
    assert "public" in cc and "max-age=300" in cc and "stale-while-revalidate=3600" in cc, f"{path}: {cc!r}"
    etag = resp.headers.get("etag")
    assert etag and etag.startswith('W/"')
    r304 = client.get(path, headers={"If-None-Match": etag})
    assert r304.status_code == 304 and r304.content == b""

    soup = BeautifulSoup(resp.text, "html.parser")
    # 1. 40-60 char directly quotable conclusion
    conclusion = soup.select_one("[data-core-conclusion]")
    assert conclusion is not None, f"Missing [data-core-conclusion] on {path}"
    assert 40 <= len(conclusion.get_text(strip=True)) <= 60, f"Conclusion length out of 40-60 on {path}"

    # 2. One-click copy citation box containing app.uniway-tw.com URL
    cite_code = soup.select_one("#uw-citation-code")
    copy_btn = soup.select_one('button[data-copy-target="uw-citation-code"]')
    assert cite_code is not None and copy_btn is not None, f"Missing citation box/copy button on {path}"
    assert f"https://app.uniway-tw.com{path}" in cite_code.get_text()

    # 3. Zero-JS methodology / formula / criteria drawer + SSR reference table
    method_drawer = soup.select_one("details[data-geo-methodology]")
    assert method_drawer is not None, f"Missing [data-geo-methodology] drawer on {path}"
    assert len(method_drawer.get_text(strip=True)) >= 40, f"Methodology drawer too brief on {path}"
    assert len(soup.select("main table")) >= 1, f"Missing SSR table on {path}"

    # 4. Structured data + compliance
    ld_types = {json.loads(node.string)["@type"] for node in soup.select('script[type="application/ld+json"]')}
    expected_primary = "WebApplication" if path.startswith("/tools") else "Dataset"
    assert {"BreadcrumbList", "FAQPage", expected_primary} <= ld_types
    full_text = soup.get_text(" ", strip=True)
    assert MANDATORY_DISCLAIMER in full_text
    for term in FORBIDDEN_TERMS:
        assert term not in full_text
