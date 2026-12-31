"""Regression tests for 2026-12-31 live production SEO + GEO audit fixes.

Covers:
1. Public static image MIME types (.webp -> image/webp, .avif, .svg) and removal of
   X-Robots-Tag: noindex on public indexable brand/editorial images while strictly keeping
   /api/*, /openapi.json, /health, /static/index.html, /static/app-shell-panels.html, and
   non-indexable preview builds isolated with noindex.
2. Accurate non-zero status distribution in /schools/{slug} FAQPage JSON-LD and visible copy
   across all 80 supported Taiwan universities (zero misleading "0 所標示為名單列載").
3. Single-flight + SWR caching for /partners and shared catalogue_signature, content-identity
   version stability (no spurious 60s entity cache wipeout), and warm_core_pages() pre-warming
   keeping /partners and /partners/{country}/{institution} well under 200 ms.
4. Unified site-wide Organization JSON-LD (@id, logo, sameAs), /editorial-policy AboutPage +
   publishingPrinciples, /guides/* SpeakableSpecification, and high-density first-8KB /llms.txt.
"""
from __future__ import annotations

import json
import mimetypes
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from bs4 import BeautifulSoup
from fastapi import FastAPI
from fastapi.testclient import TestClient

from exchange_info import cross_school_partners as csp
from exchange_info import seo
from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.models import PartnerUniversity
from exchange_info.seo import SOCIAL_PROFILES, SeoSettings, create_seo_router
from exchange_info.university_registry import SUPPORTED_UNIVERSITIES, resolve_university


@pytest.fixture(scope="module")
def warmed_client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("seo-geo-audit-20261231"))
        app.state.seo_warm_core_pages()
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def _collect_organizations(node) -> list[dict]:
    found: list[dict] = []
    if isinstance(node, dict):
        if node.get("@type") == "Organization" and node.get("@id") == "https://app.uniway-tw.com/#organization":
            found.append(node)
        for v in node.values():
            found.extend(_collect_organizations(v))
    elif isinstance(node, list):
        for item in node:
            found.extend(_collect_organizations(item))
    return found


def test_public_static_images_have_proper_mime_and_no_noindex_while_private_routes_stay_isolated(
    warmed_client, tmp_path, monkeypatch
):
    assert mimetypes.guess_type("sample.webp")[0] == "image/webp"
    assert mimetypes.guess_type("sample.avif")[0] == "image/avif"
    assert mimetypes.guess_type("sample.svg")[0] == "image/svg+xml"

    for path, expected_ct in (
        ("/static/assets/brand/og-image.png", "image/png"),
        ("/static/assets/brand/apple-touch-icon.png", "image/png"),
        ("/static/assets/brand/uniway-mark.webp", "image/webp"),
        ("/static/assets/editorial/budget-photo.webp", "image/webp"),
        ("/favicon.ico", "image/x-icon"),
    ):
        resp = warmed_client.get(path)
        assert resp.status_code == 200, path
        ct = resp.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        assert ct == expected_ct, f"{path}: expected {expected_ct}, got {ct!r}"
        assert "noindex" not in resp.headers.get("x-robots-tag", "").lower(), f"{path}: unexpected X-Robots-Tag"

    # Private / API / app-shell / missing image endpoints must remain strictly noindex.
    for private_path in (
        "/api/public/stats/overview",
        "/api/public/openapi.json",
        "/openapi.json",
        "/docs",
        "/health",
        "/auth/me",
        "/account/workspace",
        "/static/index.html",
        "/static/app-shell-panels.html",
        "/static/assets/editorial/nonexistent-photo.webp",
    ):
        resp = warmed_client.get(private_path)
        assert "noindex" in resp.headers.get("x-robots-tag", "").lower(), f"{private_path}: missing noindex"

    # Preview / non-indexable environments still enforce noindex even on static images.
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "false")
    monkeypatch.setenv("EXCHANGE_ENVIRONMENT", "development")
    original_view = CguCatalogue.view
    monkeypatch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
    with TestClient(create_app(tmp_path / "preview")) as preview_client:
        for img_path in ("/static/assets/brand/og-image.png", "/static/assets/editorial/budget-photo.webp"):
            r = preview_client.get(img_path)
            assert r.status_code == 200
            assert "noindex" in r.headers.get("x-robots-tag", "").lower()


def test_all_80_schools_faq_and_copy_never_emit_misleading_zero_listed_count(warmed_client):
    forbidden_phrases = ("其中 0 所標示為名單列載", "其中 0 所標示名單列載", "名單列載 0 所")
    for u in SUPPORTED_UNIVERSITIES:
        resp = warmed_client.get(f"/schools/{u.id}")
        assert resp.status_code == 200, u.id
        for phrase in forbidden_phrases:
            assert phrase not in resp.text, f"/schools/{u.id} leaked misleading phrase {phrase!r}"
        soup = BeautifulSoup(resp.text, "html.parser")
        desc = soup.select_one('meta[name="description"]')["content"]
        assert 115 <= len(desc) <= 155, f"/schools/{u.id}: desc len={len(desc)}"
        ld_nodes = [json.loads(s.string) for s in soup.select('script[type="application/ld+json"]')]
        faq = next(n for n in ld_nodes if n.get("@type") == "FAQPage")
        first_answer = faq["mainEntity"][0]["acceptedAnswer"]["text"]
        for phrase in forbidden_phrases:
            assert phrase not in first_answer, f"/schools/{u.id} FAQ JSON-LD leaked {phrase!r}"

    # Spot-check high-profile schools previously reporting 0 open groups.
    for sid, expected_token in (
        ("ntu", "合作協議參考"),
        ("ncku", "合作協議參考"),
        ("tku", "合作協議參考"),
        ("fju", "合作協議參考"),
        ("ntust", "歷史／參考資料"),
        ("ntut", "待確認"),
    ):
        soup = BeautifulSoup(warmed_client.get(f"/schools/{sid}").text, "html.parser")
        faq = next(
            json.loads(s.string)
            for s in soup.select('script[type="application/ld+json"]')
            if json.loads(s.string).get("@type") == "FAQPage"
        )
        assert expected_token in faq["mainEntity"][0]["acceptedAnswer"]["text"], sid


def test_warmed_partners_directory_and_partner_detail_stay_under_200ms(warmed_client):
    for path in (
        "/partners",
        "/partners/japan/waseda-university",
        "/partners/germany/technical-university-of-munich",
        "/partners/lithuania/vilnius-university",
    ):
        t0 = time.perf_counter()
        resp = warmed_client.get(path)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert resp.status_code == 200, path
        assert elapsed_ms < 200.0, f"{path} took {elapsed_ms:.1f} ms (>= 200 ms)"


def test_partners_directory_and_detail_single_flight_swr_and_content_identity(monkeypatch):
    homes = (resolve_university("ntu"), resolve_university("cgu"))
    monkeypatch.setattr(csp, "SUPPORTED_UNIVERSITIES", homes)
    monkeypatch.setattr(seo, "SUPPORTED_UNIVERSITIES", homes)
    monkeypatch.setattr(csp, "_ENTITY_INDEX_CACHE", {})
    monkeypatch.setattr(csp, "_DIRECTORY_CACHE", {})
    monkeypatch.setattr(csp, "_PAGE_DATA_CACHE", {})

    clock = [2000.0]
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
        # Return fresh copied model instances every call (like CGU merged_public_partners)
        copied = [row.model_copy(deep=True) for row in current_rows]
        if len(copied) >= 2:
            bg_done.set()
        return copied, None

    app = FastAPI()
    app.include_router(create_seo_router(SeoSettings("https://app.uniway-tw.com", True), catalogue))

    with TestClient(app) as client:
        # 1. Single-flight on /partners: 6 concurrent cold requests trigger only 1 catalogue sweep.
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [pool.submit(client.get, "/partners") for _ in range(6)]
            assert entered.wait(5.0)
            time.sleep(0.05)
            gate.set()
            responses = [f.result(timeout=5.0) for f in futs]
        assert all(r.status_code == 200 for r in responses)
        assert len({r.headers["etag"] for r in responses}) == 1
        assert calls["n"] == len(homes)
        first_etag = responses[0].headers["etag"]

        # 2. Past 60s catalogue TTL (at +75s, inside /partners 300s fresh TTL):
        #    /partners serves fresh with 0 extra catalogue sweeps; partner detail re-checks once,
        #    preserves version via content-equality (fresh model copies), and does NOT wipe _ENTITY_INDEX_CACHE.
        detail_warm = client.get("/partners/netherlands/utrecht-university")
        assert detail_warm.status_code == 200
        detail_etag = detail_warm.headers["etag"]

        clock[0] += 75.0
        assert client.get("/partners").headers["etag"] == first_etag
        assert calls["n"] == len(homes)

        detail_after_60s = client.get(
            "/partners/netherlands/utrecht-university",
            headers={"If-None-Match": detail_etag},
        )
        assert detail_after_60s.status_code == 304
        assert len(csp._ENTITY_INDEX_CACHE) == 1

        # 3. Past 300s fresh TTL with IDENTICAL content (freshly allocated copies): SWR runs in background
        #    while serving stale immediately, version stays stable, and _ENTITY_INDEX_CACHE is NOT wiped.
        calls_before_swr = calls["n"]
        clock[0] += 260.0  # +335s
        r_stale_same = client.get("/partners")
        assert r_stale_same.status_code == 200
        assert r_stale_same.headers["etag"] == first_etag
        deadline = time.monotonic() + 3.0
        while calls["n"] <= calls_before_swr and time.monotonic() < deadline:
            time.sleep(0.03)
        assert calls["n"] > calls_before_swr
        assert len(csp._ENTITY_INDEX_CACHE) == 1

        # 4. Real content update after next fresh window triggers clean SWR update with new ETag.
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
        clock[0] += 350.0
        r_stale_before_add = client.get("/partners")
        assert r_stale_before_add.status_code == 200
        assert bg_done.wait(5.0)

        deadline = time.monotonic() + 3.0
        r_updated = client.get("/partners")
        while r_updated.headers["etag"] == first_etag and time.monotonic() < deadline:
            time.sleep(0.03)
            r_updated = client.get("/partners")
        assert r_updated.headers["etag"] != first_etag
        assert "京都大學" in r_updated.text


def test_unified_organization_graph_about_page_speakable_and_llms_density(warmed_client):
    expected_same_as = set(SOCIAL_PROFILES)

    for path in (
        "/",
        "/guides/exchange-budget",
        "/schools",
        "/schools/ntu",
        "/partners",
        "/partners/belgium",
        "/partners/japan/waseda-university",
        "/destinations",
        "/destinations/japan",
        "/guides",
        "/editorial-policy",
    ):
        resp = warmed_client.get(path)
        assert resp.status_code == 200, path
        soup = BeautifulSoup(resp.text, "html.parser")
        ld_nodes = [json.loads(s.string) for s in soup.select('script[type="application/ld+json"]')]
        orgs = _collect_organizations(ld_nodes)
        assert orgs, f"{path}: missing unified Organization node"
        for org in orgs:
            assert org["logo"]["url"] == "https://app.uniway-tw.com/static/assets/brand/apple-touch-icon.png"
            assert set(org.get("sameAs", ())) == expected_same_as, f"{path}: incomplete sameAs"

    # /editorial-policy includes AboutPage + publishingPrinciples E-E-A-T JSON-LD
    ep_soup = BeautifulSoup(warmed_client.get("/editorial-policy").text, "html.parser")
    ep_nodes = [json.loads(s.string) for s in ep_soup.select('script[type="application/ld+json"]')]
    about = next((n for n in ep_nodes if n.get("@type") == "AboutPage"), None)
    assert about is not None
    assert about["publishingPrinciples"] == "https://app.uniway-tw.com/editorial-policy"
    assert about["mainEntity"]["@id"] == "https://app.uniway-tw.com/#organization"

    # /guides/* includes SpeakableSpecification matching actual rendered selectors
    g_soup = BeautifulSoup(warmed_client.get("/guides/exchange-budget").text, "html.parser")
    g_nodes = [json.loads(s.string) for s in g_soup.select('script[type="application/ld+json"]')]
    article = next(n for n in g_nodes if n.get("@type") == "Article")
    speakable = article.get("speakable")
    assert speakable and speakable["@type"] == "SpeakableSpecification"
    assert speakable["cssSelector"]
    for selector in speakable["cssSelector"]:
        assert g_soup.select_one(selector) is not None, f"Speakable selector {selector!r} did not match DOM"

    # /llms.txt puts dense public exchange stats & read-only API inside the first 8 KB and stays compact
    llms_resp = warmed_client.get("/llms.txt")
    llms_full_resp = warmed_client.get("/llms-full.txt")
    assert llms_resp.status_code == 200 and llms_full_resp.status_code == 200
    assert len(llms_resp.content) < 48_000, f"/llms.txt too large: {len(llms_resp.content)} B"
    assert len(llms_resp.content) < len(llms_full_resp.content) * 0.55
    for line in llms_resp.text.splitlines():
        if line.startswith("- ["):
            assert len(line) <= 220, f"/llms.txt link line too verbose ({len(line)} chars): {line!r}"
    first_8kb = llms_resp.content[:8192].decode("utf-8", errors="ignore")
    for token in (
        "80 所台灣公私立大學",
        "5,295",
        "117 個國家",
        "TOEIC",
        "IELTS",
        "TOEFL iBT",
        "1–3 月",
        "/api/public/openapi.json",
        "/api/public/stats/overview",
        "integrations/uniway-mcp/",
    ):
        assert token in first_8kb, f"/llms.txt missing {token!r} in first 8 KB"
