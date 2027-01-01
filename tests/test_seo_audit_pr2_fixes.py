"""Regression and Playwright E2E tests for SEO Audit PR 2 (J01 tools/data nofollow + J03 IME, telemetry, perf)."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from types import SimpleNamespace

from exchange_info.analytics import AnalyticsEvent
from exchange_info.analytics_report import TAIPEI, build_report
from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.content_governance import LocalContentGovernanceStore
from exchange_info.models import PartnerDocumentPreparationState
from exchange_info.ncu_document_conditions import POLICIES, document_applicability
from exchange_info.school_identity import school_identity_key
from exchange_info.seo import NOINDEX_GUIDE_SLUGS
from exchange_info.tku_data import load_tku_rounds, load_tku_sources
from exchange_info.tools_and_data_core import WAVE1_PATHS

expect.set_options(timeout=30_000)

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = REPO_ROOT / "src" / "exchange_info" / "static"
ORIGIN = "https://app.uniway-tw.com"

SCHOOL_PARTNER_HEX_RE = re.compile(r"^/schools/[^/]+/partners/[^/?#]+$")
CROSS_PARTNER_DETAIL_RE = re.compile(r"^/partners/([^/?#]+)/([^/?#]+)$")
CLEAN_INDEXABLE_PREFIXES = (
    "/tools",
    "/data",
    "/schools/",
    "/destinations/",
    "/guides/",
)
J01_PARAM_SAMPLE_PATHS = (
    "/data/deadlines?month=3",
    "/data/toeic-friendly-partners?country=japan",
    "/tools/partner-compare?school=ntu",
    "/tools/eligibility-matcher?school=ntu",
    "/tools/timeline-generator?school=ntu",
    "/tools/exchange-budget-calculator?country=japan",
    "/tools/language-score-converter?school=ntu",
)


@pytest.fixture(scope="module")
def app_client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", ORIGIN)
        patch.setenv("EXCHANGE_ANALYTICS", "on")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("seo-audit-pr2-client"))
        with TestClient(app, base_url="http://internal.invalid") as client:
            yield client


# --------------------------------------------------------------------------- J01


def test_j01_all_tools_and_data_pages_nofollow_params_and_noindex_links(app_client):
    """Every parameterized link, /schools/*/partners/<hex> link, and non-indexable partner link
    on /tools/* and /data/* must carry rel='nofollow', while clean canonical links must not."""
    sm = app_client.get("/sitemaps/partners.xml")
    assert sm.status_code == 200
    indexable_partner_paths = {
        loc.removeprefix(ORIGIN)
        for loc in re.findall(r"<loc>([^<]+)</loc>", sm.text)
        if loc.startswith(f"{ORIGIN}/partners/")
    }
    assert len(indexable_partner_paths) >= 100, "Expected indexable partner paths from partners.xml"

    param_nofollow_count = 0
    school_partner_nofollow_count = 0
    missing_param_nofollow: list[str] = []
    missing_school_partner_nofollow: list[str] = []
    missing_noindex_partner_nofollow: list[str] = []
    wrongly_nofollowed_clean: list[str] = []

    for path in (*WAVE1_PATHS, *J01_PARAM_SAMPLE_PATHS):
        resp = app_client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = (a.get("href") or "").strip()
            if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            if href.startswith(ORIGIN):
                href = href[len(ORIGIN):] or "/"
            if not href.startswith("/"):
                continue

            rel_tokens = {token.lower() for token in (a.get("rel") or [])}
            has_nofollow = "nofollow" in rel_tokens

            if "?" in href:
                if has_nofollow:
                    param_nofollow_count += 1
                else:
                    missing_param_nofollow.append(f"{path} -> {href}")
                continue

            base_href = href.split("#", 1)[0]
            if SCHOOL_PARTNER_HEX_RE.match(base_href):
                if has_nofollow:
                    school_partner_nofollow_count += 1
                else:
                    missing_school_partner_nofollow.append(f"{path} -> {href}")
                continue

            partner_match = CROSS_PARTNER_DETAIL_RE.match(base_href)
            if partner_match:
                if base_href in indexable_partner_paths:
                    if has_nofollow:
                        wrongly_nofollowed_clean.append(f"{path} -> {href}")
                else:
                    if not has_nofollow:
                        missing_noindex_partner_nofollow.append(f"{path} -> {href}")
                continue

            if base_href.startswith("/guides/"):
                guide_slug = base_href.removeprefix("/guides/").strip("/")
                if guide_slug in NOINDEX_GUIDE_SLUGS:
                    if not has_nofollow:
                        missing_noindex_partner_nofollow.append(f"{path} -> {href}")
                elif has_nofollow:
                    wrongly_nofollowed_clean.append(f"{path} -> {href}")
                continue

            if base_href in {"/tools", "/data"} or base_href.startswith(CLEAN_INDEXABLE_PREFIXES):
                if has_nofollow:
                    wrongly_nofollowed_clean.append(f"{path} -> {href}")

    assert missing_param_nofollow == [], f"Parameterized links missing nofollow: {missing_param_nofollow[:10]}"
    assert missing_school_partner_nofollow == [], (
        f"/schools/*/partners/<hex> links missing nofollow: {missing_school_partner_nofollow[:10]}"
    )
    assert missing_noindex_partner_nofollow == [], (
        f"Non-indexable /partners/{{c}}/{{i}} links missing nofollow: {missing_noindex_partner_nofollow[:10]}"
    )
    assert wrongly_nofollowed_clean == [], (
        f"Clean indexable links must NOT have rel='nofollow': {wrongly_nofollowed_clean[:10]}"
    )
    assert param_nofollow_count >= 200, f"Expected >= 200 parameterized nofollow links, got {param_nofollow_count}"
    assert school_partner_nofollow_count >= 1500, (
        f"Expected >= 1500 school-partner nofollow links, got {school_partner_nofollow_count}"
    )


# --------------------------------------------------------------------------- J03-A static checks


def test_j03a_ime_composition_guards_present_across_search_scripts():
    analytics_js = (STATIC_DIR / "analytics.js").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    explore_js = (STATIC_DIR / "platform-explore.js").read_text(encoding="utf-8")
    tools_js = (STATIC_DIR / "tools-data.js").read_text(encoding="utf-8")

    for name, src in (
        ("analytics.js", analytics_js),
        ("app.js", app_js),
        ("tools-data.js", tools_js),
    ):
        assert "compositionstart" in src, f"{name} missing compositionstart guard"
        assert "compositionend" in src, f"{name} missing compositionend guard"
        assert "isComposing" in src, f"{name} missing event.isComposing guard"

    assert "searchComposing" in analytics_js
    assert "imeComposing" in app_js and "imeComposing" in explore_js
    assert "bindImeSafeInput" in tools_js


# --------------------------------------------------------------------------- J03-B unit checks


def _at(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, second, tzinfo=TAIPEI).astimezone(timezone.utc)


def _ev(name: str, when: datetime, visitor: str, session: str, route: str, props: dict | None = None, **extra):
    base = dict(
        device_class="mobile",
        browser="Safari",
        os="iOS",
        language="zh-TW",
        viewport="xs<480",
        home_school="",
        country="TW",
        timezone="Asia/Taipei",
    )
    return AnalyticsEvent(
        occurred_at=when,
        visitor_id=visitor,
        session_id=session,
        name=name,
        route=route,
        props=props or {},
        **{**base, **extra},
    )


def test_j03b_analytics_report_counts_engaged_standalone_visits_as_non_bounced():
    start = _at(30, 0)
    end = _at(31, 23, 59, 59)
    route = "/tools/ects-credit-converter"
    events = [
        # S1: dwell >= 10s -> engaged (non-bounced), not explicit click/interactive
        _ev("page_view", _at(31, 10, 0, 0), "v_dwell_01", "s_dwell_01", route, {"surface": "public_seo"}),
        _ev(
            "engagement",
            _at(31, 10, 0, 11),
            "v_dwell_01",
            "s_dwell_01",
            route,
            {"active_ms": 10_500, "max_scroll_pct": 12, "trigger": "dwell", "surface": "public_seo"},
        ),
        # S2: scroll >= 35% in < 10s -> engaged (non-bounced), does not inflate interactive_session_share
        _ev("page_view", _at(31, 10, 5, 0), "v_scroll_02", "s_scroll_02", route, {"surface": "public_seo"}),
        _ev(
            "engagement",
            _at(31, 10, 5, 4),
            "v_scroll_02",
            "s_scroll_02",
            route,
            {"active_ms": 3_200, "max_scroll_pct": 48, "trigger": "scroll", "surface": "public_seo"},
        ),
        # S3: clicked internal link -> engaged & interactive
        _ev("page_view", _at(31, 10, 10, 0), "v_click_03", "s_click_03", route, {"surface": "public_seo"}),
        _ev(
            "click",
            _at(31, 10, 10, 3),
            "v_click_03",
            "s_click_03",
            route,
            {"target": "/tools/gpa-converter", "trigger": "click", "surface": "public_seo"},
        ),
        # S4: true shallow bounce (< 10s, < 35% scroll, 1 page, no clicks)
        _ev("page_view", _at(31, 10, 15, 0), "v_bounce_04", "s_bounce_04", route, {"surface": "public_seo"}),
        _ev(
            "engagement",
            _at(31, 10, 15, 2),
            "v_bounce_04",
            "s_bounce_04",
            route,
            {"active_ms": 2_000, "max_scroll_pct": 18, "trigger": "scroll", "surface": "public_seo"},
        ),
    ]
    report = build_report(events, [], start=start, end=end, now=end)
    cur = report["overview"]["current"]
    assert cur["sessions"] == 4
    assert cur["bounce_rate"] == 25.0
    assert cur["engaged_session_share"] == 75.0
    assert cur["interactive_session_share"] == 25.0


# --------------------------------------------------------------------------- J03-C unit & perf checks


def test_j03c_per_home_workflow_loader_matches_full_scan():
    store = LocalContentGovernanceStore(REPO_ROOT / "data")
    all_workflows = store.load_published_workflows()

    for home in ("長庚大學", "國立中央大學", "國立臺灣大學", "國立政治大學", "淡江大學", "逢甲大學"):
        expected = [
            w for w in all_workflows if school_identity_key(w.home_university) == school_identity_key(home)
        ]
        actual = store.load_published_workflows_for_home(home)
        assert [w.workflow_id for w in actual] == [w.workflow_id for w in expected], f"Mismatch for {home}"
        assert len(actual) > 0, f"Expected published workflows for {home}"


def test_j03c_ncu_and_tku_cached_loaders_are_deterministic_and_isolated():
    rows = json.loads(POLICIES.read_text(encoding="utf-8"))
    assert rows
    sample = rows[0]
    req = SimpleNamespace(name=sample["requirement_name"])
    state = PartnerDocumentPreparationState(host_admission_status="accepted", housing_choice="on_campus")
    first = document_applicability("國立中央大學", sample["school_name"], req, state)
    second = document_applicability("國立中央大學", sample["school_name"], req, state)
    assert first is not None and first == second

    sources_a = load_tku_sources()
    assert sources_a
    original_first = dict(sources_a[0])
    sources_a[0]["_mutated_by_test"] = True
    sources_b = load_tku_sources()
    assert "_mutated_by_test" not in sources_b[0]
    assert sources_b[0] == original_first

    rounds_a = load_tku_rounds()
    assert rounds_a
    original_round = dict(rounds_a[0])
    rounds_a[0]["_mutated_by_test"] = True
    rounds_b = load_tku_rounds()
    assert "_mutated_by_test" not in rounds_b[0]
    assert rounds_b[0] == original_round


def test_j03c_study_plan_workbench_cache_headers_determinism_and_warm_latency(app_client):
    first = app_client.get("/application-center/study-plan-workbench", params={"school": "cgu"})
    assert first.status_code == 200
    cc = first.headers.get("cache-control", "")
    assert "public" in cc and "max-age=300" in cc and "stale-while-revalidate=3600" in cc

    t0 = time.perf_counter()
    second = app_client.get("/application-center/study-plan-workbench", params={"school": "cgu"})
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert second.status_code == 200
    assert second.json() == first.json()
    assert elapsed_ms < 150.0, f"Warm study-plan-workbench took {elapsed_ms:.1f} ms"

    partner_first = app_client.get(
        "/application-center/study-plan-workbench",
        params={"school": "ncku", "target_partner": "慕尼黑工業大學"},
    )
    assert partner_first.status_code == 200
    t1 = time.perf_counter()
    partner_second = app_client.get(
        "/application-center/study-plan-workbench",
        params={"school": "ncku", "target_partner": "慕尼黑工業大學"},
    )
    partner_ms = (time.perf_counter() - t1) * 1000
    assert partner_second.status_code == 200
    assert partner_second.json() == partner_first.json()
    assert partner_ms < 150.0, f"Warm study-plan-workbench with partner took {partner_ms:.1f} ms"

    catalog = app_client.get("/application-center/study-plan-workbench/catalog")
    assert catalog.status_code == 200
    assert "max-age=300" in catalog.headers.get("cache-control", "")


def test_j03c_application_plan_evaluate_parity_and_warm_latency(app_client):
    for home in ("國立中央大學", "淡江大學", "國立臺灣大學", "長庚大學"):
        dash = app_client.get("/student-dashboard", params={"school": home})
        assert dash.status_code == 200
        partners = [
            p["school_name"] for p in dash.json().get("partner_universities", []) if p.get("school_name")
        ][:2]
        assert partners, f"No partners returned for {home}"

        body = {
            "home_school": home,
            "college": "工學院",
            "department": "資訊工程學系",
            "degree_level": "大學部",
            "academic_score": 85,
            "language_test": "ielts",
            "language_score": 6.5,
            "academic_year": "116",
            "application_round": "第一梯次",
            "preferences": [
                {"rank": rank, "school_name": school_name}
                for rank, school_name in enumerate(partners, start=1)
            ],
        }
        first = app_client.post("/application-plan/evaluate", json=body)
        assert first.status_code == 200, f"evaluate failed for {home}: {first.text[:300]}"
        first_payload = first.json()
        assert len(first_payload.get("choices") or []) == len(partners)

        t0 = time.perf_counter()
        second = app_client.post("/application-plan/evaluate", json=body)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert second.status_code == 200
        second_payload = second.json()
        first_cmp = {k: v for k, v in first_payload.items() if k != "generated_at"}
        second_cmp = {k: v for k, v in second_payload.items() if k != "generated_at"}
        assert second_cmp == first_cmp
        assert elapsed_ms < 250.0, f"Warm /application-plan/evaluate for {home} took {elapsed_ms:.1f} ms"


# --------------------------------------------------------------------------- Playwright E2E (J03-A + J03-B)


@pytest.fixture(scope="module")
def e2e_server(tmp_path_factory):
    root = tmp_path_factory.mktemp("seo-audit-pr2-e2e")
    data_dir = root / "app-data"
    data_dir.mkdir(parents=True, exist_ok=True)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("EXCHANGE_", "SUPABASE", "GOOGLE_OAUTH", "SMTP_", "OPENAI_API_KEY"))
    }
    env["EXCHANGE_INFO_DATA_DIR"] = str(data_dir)
    env["EXCHANGE_ANALYTICS"] = "on"
    env["EXCHANGE_SEO_INDEXABLE"] = "true"
    env["EXCHANGE_PUBLIC_BASE_URL"] = ORIGIN
    env["PYTHONPATH"] = str(REPO_ROOT / "src")

    url = f"http://127.0.0.1:{port}"
    with (root / "uvicorn.log").open("w+", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "exchange_info.api:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-proxy-headers",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(240):
                if proc.poll() is not None:
                    log.seek(0)
                    pytest.fail(log.read()[-4000:])
                try:
                    if requests.get(url + "/health", timeout=1).ok:
                        break
                except requests.RequestException:
                    pass
                time.sleep(0.4)
            else:
                pytest.fail("Isolated PR2 E2E server did not start")
            yield {"url": url, "data_dir": data_dir}
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


@pytest.fixture(scope="module")
def e2e_browser():
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        yield browser
        browser.close()


def _read_analytics_rows(data_dir: Path, visitor_id: str | None = None) -> list[dict]:
    folder = data_dir / "analytics"
    rows: list[dict] = []
    if not folder.exists():
        return rows
    for path in sorted(folder.glob("events-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if row.get("visitor_id") == "server":
                    continue
                if visitor_id is None or row.get("visitor_id") == visitor_id:
                    rows.append(row)
    return rows


def _wait_analytics(data_dir: Path, visitor_id: str, predicate, timeout: float = 12.0) -> list[dict]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rows = _read_analytics_rows(data_dir, visitor_id)
        if predicate(rows):
            return rows
        time.sleep(0.25)
    raise AssertionError(
        f"Timed out waiting for analytics events for {visitor_id}; saw {[r['name'] for r in _read_analytics_rows(data_dir, visitor_id)]}"
    )


def test_j03a_e2e_japanese_ime_composition_sends_zero_premature_searches_and_zero_rage_clicks(
    e2e_server, e2e_browser
):
    context = e2e_browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.add_init_script("localStorage.setItem('uniway-analytics-force', '1');")
    page.add_init_script("sessionStorage.setItem('exchange-guide-browse-first', '1');")

    page.goto(f"{e2e_server['url']}/?view=list#partners", wait_until="domcontentloaded")
    expect(page.locator("#partner-search")).to_be_visible()
    if not page.locator("#partner-table .school-detail-trigger").first.is_visible():
        list_btn = page.locator("[data-partner-view='list']").first
        if list_btn.is_visible():
            list_btn.click()
    expect(page.locator("#partner-table .school-detail-trigger").first).to_be_visible()

    # Start Japanese IME composition: にほ -> にｎ -> にほｎ (pausing > 900ms + rage clicking submit)
    page.evaluate(
        """() => {
            const el = document.getElementById('partner-search');
            el.focus();
            el.dispatchEvent(new CompositionEvent('compositionstart', { bubbles: true, data: '' }));
            el.value = 'にほ';
            el.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: true, data: 'にほ' }));
        }"""
    )
    page.wait_for_timeout(1100)
    page.evaluate(
        """() => {
            const el = document.getElementById('partner-search');
            el.value = 'にｎ';
            el.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: true, data: 'にｎ' }));
            const btn = document.getElementById('partner-search-submit');
            if (btn) { btn.click(); btn.click(); btn.click(); btn.click(); }
            el.value = 'にほｎ';
            el.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: true, data: 'にほｎ' }));
            el.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Enter', isComposing: true, keyCode: 229 }));
        }"""
    )
    page.wait_for_timeout(1200)
    page.evaluate("window.UniWayAnalytics && window.UniWayAnalytics.flush()")
    page.wait_for_timeout(400)

    visitor_id = page.evaluate("localStorage.getItem('uniway-analytics-visitor')")
    assert visitor_id
    mid_rows = _read_analytics_rows(e2e_server["data_dir"], visitor_id)
    assert [r for r in mid_rows if r["name"] == "search"] == [], (
        f"IME mid-composition must NOT send search events; got {mid_rows}"
    )
    assert [r for r in mid_rows if r["name"] == "rage_click"] == [], (
        f"IME mid-composition submit clicks must NOT trigger rage_click; got {mid_rows}"
    )

    # Commit Japanese IME: 日本
    page.evaluate(
        """() => {
            const el = document.getElementById('partner-search');
            el.value = '日本';
            el.dispatchEvent(new CompositionEvent('compositionend', { bubbles: true, data: '日本' }));
            el.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: false, data: '日本' }));
        }"""
    )
    page.wait_for_timeout(1300)
    page.evaluate("window.UniWayAnalytics && window.UniWayAnalytics.flush()")

    rows = _wait_analytics(
        e2e_server["data_dir"],
        visitor_id,
        lambda rs: any(r["name"] == "search" for r in rs),
    )
    searches = [r for r in rows if r["name"] == "search"]
    assert len(searches) == 1, f"Expected exactly 1 clean search event, got {searches}"
    assert searches[0]["props"]["q"] == "日本"
    assert [r for r in rows if r["name"] == "rage_click"] == []
    context.close()


def test_j03a_e2e_zhuyin_ime_on_tools_reverse_search_fires_zero_premature_requests(
    e2e_server, e2e_browser
):
    context = e2e_browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    reverse_requests: list[str] = []
    page.on(
        "request",
        lambda req: reverse_requests.append(req.url) if "/tools/reverse-partner-search.json" in req.url else None,
    )

    page.goto(f"{e2e_server['url']}/tools/reverse-partner-search", wait_until="domcontentloaded")
    page.wait_for_function("document.documentElement.classList.contains('js-tools')")
    expect(page.locator("#rev-q")).to_be_visible()
    reverse_requests.clear()

    # Simulate Zhuyin composition: ㄖˋ -> ㄅㄣˇ with composing Enter
    page.evaluate(
        """() => {
            const el = document.getElementById('rev-q');
            el.focus();
            el.dispatchEvent(new CompositionEvent('compositionstart', { bubbles: true, data: '' }));
            el.value = 'ㄖˋ';
            el.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: true, data: 'ㄖˋ' }));
        }"""
    )
    page.wait_for_timeout(450)
    page.evaluate(
        """() => {
            const el = document.getElementById('rev-q');
            el.value = 'ㄅㄣˇ';
            el.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: true, data: 'ㄅㄣˇ' }));
            el.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Enter', isComposing: true, keyCode: 229 }));
        }"""
    )
    page.wait_for_timeout(450)
    assert reverse_requests == [], f"Zhuyin mid-composition fired premature API requests: {reverse_requests}"

    # Commit Zhuyin IME: 早稻田
    page.evaluate(
        """() => {
            const el = document.getElementById('rev-q');
            el.value = '早稻田';
            el.dispatchEvent(new CompositionEvent('compositionend', { bubbles: true, data: '早稻田' }));
            el.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: false, data: '早稻田' }));
        }"""
    )
    page.wait_for_timeout(600)
    assert len(reverse_requests) == 1, f"Expected 1 clean reverse-search request, got {reverse_requests}"
    assert "%E6%97%A9%E7%A8%BB%E7%94%B0" in reverse_requests[0] or "早稻田" in reverse_requests[0]
    context.close()


def test_j03b_e2e_public_telemetry_optout_single_shot_engagement_and_bounce_report(
    e2e_server, e2e_browser
):
    base_url = e2e_server["url"]
    data_dir = e2e_server["data_dir"]

    # Case 1: ?analytics=off sends 0 telemetry requests even after scrolling & clicking
    ctx_off = e2e_browser.new_context(viewport={"width": 1280, "height": 720})
    p_off = ctx_off.new_page()
    p_off.add_init_script("localStorage.setItem('uniway-analytics-force', '1');")
    off_posts: list[str] = []
    p_off.on("request", lambda req: off_posts.append(req.url) if "/analytics/events" in req.url else None)
    p_off.goto(f"{base_url}/tools/ects-credit-converter?analytics=off", wait_until="networkidle")
    p_off.evaluate("window.scrollTo(0, document.documentElement.scrollHeight * 0.6)")
    p_off.wait_for_timeout(500)
    p_off.locator("main details summary").first.click()
    p_off.evaluate("window.dispatchEvent(new Event('pagehide'))")
    p_off.wait_for_timeout(500)
    assert off_posts == [], f"?analytics=off must send 0 events, saw {off_posts}"
    ctx_off.close()

    # Case 2: ?analytics=on + scroll >= 35% -> sends exactly 1 page_view + 1 engagement (no duplicate on click/scroll)
    ctx_scroll = e2e_browser.new_context(viewport={"width": 390, "height": 844})
    p_scroll = ctx_scroll.new_page()
    p_scroll.add_init_script("localStorage.setItem('uniway-analytics-force', '1');")
    p_scroll.goto(f"{base_url}/tools/ects-credit-converter?analytics=on", wait_until="networkidle")
    p_scroll.wait_for_timeout(300)
    vid_scroll = p_scroll.evaluate("localStorage.getItem('uniway-analytics-visitor')")
    assert vid_scroll
    _wait_analytics(data_dir, vid_scroll, lambda rs: any(r["name"] == "page_view" for r in rs))

    p_scroll.evaluate("window.scrollTo(0, Math.max(500, Math.round(document.documentElement.scrollHeight * 0.55)))")
    p_scroll.wait_for_timeout(450)
    p_scroll.evaluate("window.scrollTo(0, Math.round(document.documentElement.scrollHeight * 0.85))")
    p_scroll.locator("main details summary").first.click()
    p_scroll.evaluate("window.dispatchEvent(new Event('pagehide'))")
    p_scroll.wait_for_timeout(450)

    scroll_rows = _wait_analytics(data_dir, vid_scroll, lambda rs: any(r["name"] == "engagement" for r in rs))
    assert [r["name"] for r in scroll_rows].count("page_view") == 1
    eng_rows = [r for r in scroll_rows if r["name"] in {"engagement", "click", "outbound_click"}]
    assert len(eng_rows) == 1, f"Expected single-shot engagement event, got {eng_rows}"
    assert eng_rows[0]["name"] == "engagement"
    assert eng_rows[0]["props"]["trigger"] == "scroll"
    assert eng_rows[0]["props"]["max_scroll_pct"] >= 35
    assert eng_rows[0]["props"]["surface"] == "public_seo"

    # Verify analytics_report treats this exact recorded session as non-bounced
    models = [AnalyticsEvent.model_validate(r) for r in scroll_rows]
    now = datetime.now(timezone.utc)
    rep_scroll = build_report(
        models,
        [],
        start=models[0].occurred_at.replace(hour=0, minute=0, second=0, microsecond=0),
        end=now,
        include_bots=True,
        now=now,
    )
    assert rep_scroll["overview"]["current"]["sessions"] == 1
    assert rep_scroll["overview"]["current"]["bounce_rate"] == 0.0
    assert rep_scroll["overview"]["current"]["engaged_session_share"] == 100.0
    ctx_scroll.close()

    # Case 3: ?analytics=on + click on internal interactive control -> exactly 1 click, non-bounced
    ctx_click = e2e_browser.new_context(viewport={"width": 1280, "height": 800})
    p_click = ctx_click.new_page()
    p_click.add_init_script("localStorage.setItem('uniway-analytics-force', '1');")
    p_click.goto(f"{base_url}/tools/ects-credit-converter?analytics=on", wait_until="networkidle")
    vid_click = p_click.evaluate("localStorage.getItem('uniway-analytics-visitor')")
    assert vid_click
    _wait_analytics(data_dir, vid_click, lambda rs: any(r["name"] == "page_view" for r in rs))

    p_click.locator("main details summary").first.click()
    p_click.wait_for_timeout(300)
    p_click.evaluate("window.scrollTo(0, document.documentElement.scrollHeight * 0.7)")
    p_click.evaluate("window.dispatchEvent(new Event('pagehide'))")
    p_click.wait_for_timeout(450)

    click_rows = _wait_analytics(data_dir, vid_click, lambda rs: any(r["name"] == "click" for r in rs))
    eng_click_rows = [r for r in click_rows if r["name"] in {"engagement", "click", "outbound_click"}]
    assert len(eng_click_rows) == 1, f"Expected single-shot click event, got {eng_click_rows}"
    assert eng_click_rows[0]["name"] == "click"
    assert eng_click_rows[0]["props"]["surface"] == "public_seo"
    models_click = [AnalyticsEvent.model_validate(r) for r in click_rows]
    now = datetime.now(timezone.utc)
    rep_click = build_report(
        models_click,
        [],
        start=models_click[0].occurred_at.replace(hour=0, minute=0, second=0, microsecond=0),
        end=now,
        include_bots=True,
        now=now,
    )
    assert rep_click["overview"]["current"]["bounce_rate"] == 0.0
    ctx_click.close()

    # Case 4: ?analytics=on + immediate pagehide with NO scroll & NO click -> stays a bounce (0 engagement)
    ctx_bounce = e2e_browser.new_context(viewport={"width": 1280, "height": 900})
    p_bounce = ctx_bounce.new_page()
    p_bounce.add_init_script("localStorage.setItem('uniway-analytics-force', '1');")
    p_bounce.goto(f"{base_url}/tools/ects-credit-converter?analytics=on", wait_until="networkidle")
    vid_bounce = p_bounce.evaluate("localStorage.getItem('uniway-analytics-visitor')")
    assert vid_bounce
    _wait_analytics(data_dir, vid_bounce, lambda rs: any(r["name"] == "page_view" for r in rs))

    p_bounce.evaluate("window.dispatchEvent(new Event('pagehide'))")
    p_bounce.wait_for_timeout(450)
    bounce_rows = _read_analytics_rows(data_dir, vid_bounce)
    assert [r["name"] for r in bounce_rows] == ["page_view"], f"Immediate leave should not send engagement: {bounce_rows}"
    models_bounce = [AnalyticsEvent.model_validate(r) for r in bounce_rows]
    now = datetime.now(timezone.utc)
    rep_bounce = build_report(
        models_bounce,
        [],
        start=models_bounce[0].occurred_at.replace(hour=0, minute=0, second=0, microsecond=0),
        end=now,
        include_bots=True,
        now=now,
    )
    assert rep_bounce["overview"]["current"]["bounce_rate"] == 100.0
    ctx_bounce.close()
