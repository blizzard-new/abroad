"""Wave 1B regression tests: /tools/* & /data/* caching, single-flight anti-stampede, SWR, warmup, and 28-page GEO."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from bs4 import BeautifulSoup
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.tools_and_data_core import (
    FORBIDDEN_TERMS,
    HIGH_POTENTIAL_HOME_SCHOOLS,
    MANDATORY_DISCLAIMER,
    WAVE1_PATHS,
    CachedHtmlStore,
    SingleFlightTtlCache,
    _parse_language_thresholds_text,
)


@pytest.fixture(scope="module")
def warmed_client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        patch.setenv("EXCHANGE_WARM_TOOLS_DATA", "1")
        patch.setenv("EXCHANGE_WARM_TOOLS_DATA_DELAY_SECONDS", "0")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("wave1b-warmed"))
        # Wait for the background tools/data warmup daemon to complete
        for th in threading.enumerate():
            if th.name == "uw-tools-data-warmup":
                th.join(timeout=90.0)
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def test_cached_html_store_single_flight_prevents_cache_stampede():
    calls = {"n": 0}
    gate = threading.Event()
    entered = threading.Event()
    store = CachedHtmlStore(max_entries=32, fresh_ttl=300.0, stale_ttl=3600.0)

    def slow_builder() -> HTMLResponse:
        calls["n"] += 1
        entered.set()
        assert gate.wait(5.0)
        return HTMLResponse("<html><body>hello wave1b</body></html>")

    def worker(_idx: int):
        return store.get_or_build(("k",), slow_builder)

    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = [pool.submit(worker, i) for i in range(10)]
        assert entered.wait(5.0)
        time.sleep(0.05)
        gate.set()
        responses = [f.result(timeout=5.0) for f in futs]

    assert calls["n"] == 1, f"Expected single-flight 1 build, got {calls['n']}"
    etags = {r.headers["etag"] for r in responses}
    assert len(etags) == 1
    assert all(r.status_code == 200 and b"hello wave1b" in r.body for r in responses)


def test_cached_html_store_stale_while_revalidate_serves_stale_then_refreshes():
    clock = [1000.0]
    version = [1]
    refreshed = threading.Event()
    store = CachedHtmlStore(max_entries=16, fresh_ttl=60.0, stale_ttl=600.0, clock=lambda: clock[0])

    def builder() -> HTMLResponse:
        v = version[0]
        if v >= 2:
            refreshed.set()
        return HTMLResponse(f"<html><body>v{v}</body></html>")

    r1 = store.get_or_build(("p",), builder)
    assert b"v1" in r1.body
    etag1 = r1.headers["etag"]

    # Within fresh TTL: stays v1 without invoking builder
    version[0] = 2
    clock[0] += 30.0
    r2 = store.get_or_build(("p",), builder)
    assert r2.headers["etag"] == etag1
    assert not refreshed.is_set()

    # Past fresh TTL (within stale window): immediately serves stale v1 while triggering 1 background refresh
    clock[0] += 40.0
    r3 = store.get_or_build(("p",), builder)
    assert b"v1" in r3.body
    assert refreshed.wait(5.0)
    # Wait briefly for background thread to commit _store_response
    deadline = time.monotonic() + 2.0
    r4 = store.get_or_build(("p",), builder)
    while b"v2" not in r4.body and time.monotonic() < deadline:
        time.sleep(0.01)
        r4 = store.get_or_build(("p",), builder)
    assert b"v2" in r4.body
    assert r4.headers["etag"] != etag1


def test_single_flight_ttl_cache_deduplicates_and_swr_refreshes():
    clock = [100.0]
    calls = {"n": 0}
    done_bg = threading.Event()
    cache = SingleFlightTtlCache(max_entries=16, fresh_ttl=30.0, stale_ttl=300.0, clock=lambda: clock[0])

    def build():
        calls["n"] += 1
        if calls["n"] >= 2:
            done_bg.set()
        return {"gen": calls["n"]}

    assert cache.get_or_build("ds", build) == {"gen": 1}
    assert cache.get_or_build("ds", build) == {"gen": 1}
    assert calls["n"] == 1

    clock[0] += 45.0
    assert cache.get_or_build("ds", build) == {"gen": 1}
    assert done_bg.wait(5.0)
    deadline = time.monotonic() + 2.0
    val = cache.get_or_build("ds", build)
    while val["gen"] != 2 and time.monotonic() < deadline:
        time.sleep(0.01)
        val = cache.get_or_build("ds", build)
    assert val == {"gen": 2}


def test_parse_language_thresholds_fast_prechecks_remain_exact():
    _parse_language_thresholds_text.cache_clear()
    ielts, toefl, toeic, cefr, jlpt = _parse_language_thresholds_text(
        "需具備 IELTS Academic 6.5 或 TOEFL iBT 80（不含 TOEFL ITP 550）或多益 785，日語組需 JLPT N2 以上，CEFR B2"
    )
    assert ielts == (6.5,)
    assert toefl == (80.0,)
    assert toeic == (785.0,)
    assert cefr == ("B2",)
    assert jlpt == ("N2",)

    assert _parse_language_thresholds_text("一般交換生申請資格：大學部二年級以上，GPA 3.0") == ((), (), (), (), ())


@pytest.mark.parametrize("path", WAVE1_PATHS)
def test_all_28_pages_sub_300ms_and_full_wave1b_geo_contract(warmed_client, path):
    t0 = time.perf_counter()
    resp = warmed_client.get(path)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    assert elapsed_ms < 300.0, f"Warmed TTFB on {path} was {elapsed_ms:.1f} ms (>= 300 ms)"

    cc = resp.headers.get("cache-control", "")
    assert "public" in cc and "max-age=300" in cc and "stale-while-revalidate=3600" in cc
    etag = resp.headers.get("etag", "")
    assert etag.startswith('W/"')
    assert warmed_client.get(path, headers={"If-None-Match": etag}).status_code == 304

    soup = BeautifulSoup(resp.text, "html.parser")

    # 1. Meta description strictly 115-155 chars and mentions 免登入
    meta_desc = soup.select_one('meta[name="description"]')
    assert meta_desc is not None
    desc = meta_desc.get("content", "")
    assert 115 <= len(desc) <= 155, f"{path} meta description length {len(desc)} outside 115..155"
    assert "免登入" in desc, f"{path} meta description missing 免登入"

    # 2. Top-of-page TL;DR bar + citation box BEFORE primary tool/hub card
    tldr = soup.select_one("section.uw-tldr-bar")
    assert tldr is not None, f"{path} missing top .uw-tldr-bar"
    conclusion = tldr.select_one("[data-core-conclusion]")
    assert conclusion is not None and 40 <= len(conclusion.get_text(strip=True)) <= 60
    cite_code = tldr.select_one("#uw-citation-code")
    assert cite_code is not None
    cite_text = cite_code.get_text(strip=True)
    assert f"https://app.uniway-tw.com{path}" in cite_text
    assert MANDATORY_DISCLAIMER in cite_text
    assert tldr.select_one('button[data-copy-target="uw-citation-code"]') is not None
    # Verify TL;DR appears before primary card/grid in HTML document order
    tldr_pos = resp.text.index('class="uw-tldr-bar"')
    first_card_pos = min(
        (resp.text.index(marker) for marker in ('class="uw-tool-card"', 'class="uw-hub-grid"', 'class="uw-kpi-grid"') if marker in resp.text),
    )
    assert tldr_pos < first_card_pos, f"{path}: TL;DR bar must appear at top before main card/grid"

    # 3. Valid JSON-LD with real YYYY-MM-DD dateModified on primary schema (WebApplication or Dataset)
    ld_nodes = [json.loads(n.string) for n in soup.select('script[type="application/ld+json"]')]
    ld_by_type = {n.get("@type"): n for n in ld_nodes}
    primary_type = "WebApplication" if path.startswith("/tools") else "Dataset"
    assert {"BreadcrumbList", "FAQPage", primary_type} <= set(ld_by_type.keys())
    dm = ld_by_type[primary_type].get("dateModified", "")
    assert len(dm) == 10 and dm.startswith("2026-"), f"{path} invalid {primary_type}.dateModified={dm!r}"
    assert dm in cite_text, f"{path}: citation date should reflect real dateModified {dm}"

    # 4. Zero ?home= links anywhere on the page
    home_param_links = [a["href"] for a in soup.select('a[href*="home="]')]
    assert home_param_links == [], f"{path} still emits ?home= links: {home_param_links[:5]}"

    # 5. Clean bidirectional internal links to all 9 high-potential schools + topic-matched guides (no off-topic guides)
    school_hrefs = {a["href"] for a in soup.select('a[href^="/schools/"]')}
    for sid, _ in HIGH_POTENTIAL_HOME_SCHOOLS:
        assert f"/schools/{sid}" in school_hrefs, f"{path} missing /schools/{sid} link"
    guide_hrefs = [a["href"] for a in soup.select('a[href^="/guides/"]')]
    assert len(guide_hrefs) >= 2, f"{path} missing topical /guides/ internal links"
    for gh in guide_hrefs:
        assert not gh.startswith(("/guides/ai-english-", "/guides/toefl-", "/guides/toeic-")), (
            f"{path} must not link to off-topic guide {gh}"
        )

    # 6. Images alt completeness + compliance
    for img in soup.select("img"):
        assert (img.get("alt") or "").strip(), f"{path} image missing alt: {img.get('src')}"
    full_text = soup.get_text(" ", strip=True)
    for forbidden in FORBIDDEN_TERMS:
        assert forbidden not in full_text, f"Forbidden term {forbidden!r} on {path}"


def test_key_interactive_tools_expose_copy_result_text_and_school_alias(warmed_client):
    expected_copy_targets = {
        "/tools/ects-credit-converter": "ects-summary-copy",
        "/tools/gpa-converter": "gpa-summary-copy",
        "/tools/language-score-converter": "lang-summary-copy",
        "/tools/exchange-budget-calculator": "budget-summary-copy",
        "/tools/timeline-generator": "tl-summary-copy",
        "/tools/partner-compare": "pk-summary-copy",
        "/tools/preference-ranker": "pref-summary-copy",
    }
    for path, copy_id in expected_copy_targets.items():
        resp = warmed_client.get(path)
        assert resp.status_code == 200
        soup = BeautifulSoup(resp.text, "html.parser")
        btn = soup.select_one(f'button[data-copy-target="{copy_id}"]')
        pre = soup.select_one(f"#{copy_id}")
        assert btn is not None and pre is not None, f"{path} missing copy result target #{copy_id}"
        assert "app.uniway-tw.com" in pre.get_text()
        assert soup.select_one("[data-copy-share-url]") is not None

    # Backward compatibility: ?school= and ?home= both resolve cleanly
    for route in (
        "/tools/language-score-converter",
        "/tools/partner-compare",
        "/tools/scholarship-finder",
        "/tools/test-validity-checker",
        "/tools/eligibility-matcher",
        "/tools/preference-ranker",
    ):
        r_school = warmed_client.get(f"{route}?school=scu")
        r_home = warmed_client.get(f"{route}?home=scu")
        assert r_school.status_code == 200 and r_home.status_code == 200
        assert "東吳大學" in r_school.text and "東吳大學" in r_home.text
