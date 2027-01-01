"""Regression tests for PR D: homepage SSR hub links, GEO H2 capsules, ECTS optimization, and public telemetry."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.tools_and_data_core import FORBIDDEN_TERMS, WAVE1_PATHS

ORIGIN = "https://app.uniway-tw.com"
REPO_ROOT = Path(__file__).resolve().parents[1]
TELEMETRY_JS_PATH = REPO_ROOT / "src" / "exchange_info" / "static" / "public-page-telemetry.js"

EXPECTED_HOME_SCHOOL_LINKS = (
    "/schools/ntu",
    "/schools/nccu",
    "/schools/ncku",
    "/schools/nthu",
    "/schools/nycu",
    "/schools/ntnu",
    "/schools/tku",
    "/schools/fcu",
    "/schools/ccu",
    "/schools/ntou",
    "/schools/cgu",
    "/schools/ntpu",
)

EXPECTED_HOME_DESTINATION_LINKS = (
    "/destinations/japan",
    "/destinations/germany",
    "/destinations/south-korea",
    "/destinations/united-states",
    "/destinations/united-kingdom",
    "/destinations/france",
    "/destinations/netherlands",
    "/destinations/czechia",
    "/partners/poland",
    "/partners/singapore",
)

STANDALONE_TELEMETRY_SAMPLES = (
    "/guides/exchange-application",
    "/tools/ects-credit-converter",
    "/data/taiwan-exchange-overview",
    "/schools/ntu",
    "/partners/japan",
    "/destinations/japan",
)

INLINE_HANDLER_RE = re.compile(r"\son[a-z]+\s*=", re.IGNORECASE)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", ORIGIN)
        patch.setenv("EXCHANGE_ANALYTICS", "on")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("seo-geo-hub-telemetry"))
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def test_homepage_ssr_contains_validated_school_and_destination_hub_links(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert len(resp.content) < 85_000, f"Homepage slim HTML too large: {len(resp.content)} B"

    soup = BeautifulSoup(resp.text, "html.parser")
    hub = soup.select_one("section#home-popular-hubs")
    assert hub is not None, "Homepage missing below-the-fold SSR #home-popular-hubs section"

    hrefs = {a.get("href", "") for a in hub.select("a[href]")}
    for expected in EXPECTED_HOME_SCHOOL_LINKS:
        assert expected in hrefs, f"Homepage hub missing top school link: {expected}"
    for expected in EXPECTED_HOME_DESTINATION_LINKS:
        assert expected in hrefs, f"Homepage hub missing top destination/partner link: {expected}"

    # Verify every hub link resolves to HTTP 200 (zero 404 internal links)
    for target in (*EXPECTED_HOME_SCHOOL_LINKS, *EXPECTED_HOME_DESTINATION_LINKS):
        check = client.get(target)
        assert check.status_code == 200, f"Homepage hub link {target} returned HTTP {check.status_code}"

    # Confirm zero extra inline scripts or blocking scripts were added to /
    scripts = soup.find_all("script")
    exec_scripts = [s for s in scripts if (s.get("type") or "").lower() not in {"application/ld+json", "application/json"}]
    assert len(exec_scripts) <= 5
    for s in exec_scripts:
        assert s.get("src"), "Homepage must not contain inline executable scripts"
        assert s.has_attr("defer"), f"Homepage script must stay deferred: {s.get('src')}"


@pytest.mark.parametrize("path", WAVE1_PATHS)
def test_all_tools_and_data_pages_have_semantic_h2_and_direct_answer_capsules(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")

    h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2") if h.get_text(strip=True)]
    assert len(h2s) >= 3, f"{path}: expected >= 3 <h2> headings for GEO passage ranking, got {len(h2s)}: {h2s}"

    capsules = [
        el.get_text(" ", strip=True)
        for el in soup.select("[data-core-conclusion], [data-section-capsule]")
        if el.get_text(strip=True)
    ]
    assert len(capsules) >= 3, f"{path}: expected >= 3 direct answer capsules, got {len(capsules)}"
    for text in capsules:
        assert 40 <= len(text) <= 60, f"{path}: capsule len {len(text)} not in 40..60: {text!r}"
        for forbidden in FORBIDDEN_TERMS:
            assert forbidden not in text, f"{path}: forbidden term {forbidden!r} in capsule {text!r}"


def test_ects_credit_converter_striking_distance_seo_and_ssr_comparison_table(client):
    resp = client.get("/tools/ects-credit-converter")
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")

    title = (soup.title.string or "").strip()
    assert title.startswith("ECTS 學分"), f"ECTS title should front-load 'ECTS 學分': {title!r}"
    assert "台灣學分" in title and 15 <= len(title) <= 65

    desc = (soup.select_one('meta[name="description"]').get("content") or "").strip()
    assert "ECTS 學分" in desc and "台灣學分" in desc and "免登入" in desc
    assert 115 <= len(desc) <= 155

    core = soup.select_one("[data-core-conclusion]").get_text(strip=True)
    assert "ECTS 學分" in core and "台灣學分" in core and "30 ECTS" in core and 40 <= len(core) <= 60

    table_h2 = soup.select_one("h2#ects-table-heading")
    assert table_h2 is not None, "ECTS page missing visible SSR comparison table heading"
    assert table_h2.find_parent("details") is None, "ECTS comparison table should be visible SSR outside <details>"
    table_section = table_h2.find_parent("section")
    assert table_section is not None
    table_text = table_section.get_text(" ", strip=True)
    for token in ("歐洲 ECTS", "台灣學分", "30 ECTS", "15", "6 ECTS"):
        assert token in table_text, f"ECTS SSR table missing {token!r}"


def test_public_page_telemetry_script_size_and_opt_out_contract():
    assert TELEMETRY_JS_PATH.is_file()
    raw_bytes = TELEMETRY_JS_PATH.read_bytes()
    assert len(raw_bytes) < 3_500, f"public-page-telemetry.js must be < 3.5 KB raw, got {len(raw_bytes)} B"

    src = raw_bytes.decode("utf-8")
    for required_token in (
        "/analytics/events",
        "uniway-analytics-optout",
        'fl==="off"',
        'fl==="on"',
        "sendBeacon",
        "keepalive",
        "referrer",
        "utm_",
        "page_view",
        "engagement",
        "visibilitychange",
        "pagehide",
        "webdriver",
    ):
        assert required_token in src, f"Telemetry script missing {required_token!r}"
    assert "app.js" not in src
    assert "http://" not in src and "https://" not in src


@pytest.mark.parametrize("path", STANDALONE_TELEMETRY_SAMPLES)
def test_standalone_public_pages_load_deferred_telemetry_without_inline_scripts(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    assert not INLINE_HANDLER_RE.search(resp.text), f"{path}: contains forbidden inline on*= handler"

    soup = BeautifulSoup(resp.text, "html.parser")
    scripts = soup.find_all("script")
    telemetry_scripts = [
        s for s in scripts if (s.get("src") or "").startswith("/static/public-page-telemetry.js")
    ]
    assert len(telemetry_scripts) == 1, f"{path}: expected exactly 1 public-page-telemetry.js tag"
    assert telemetry_scripts[0].has_attr("defer"), f"{path}: public-page-telemetry.js must be deferred"

    for s in scripts:
        s_type = (s.get("type") or "").strip().lower()
        if s_type in {"application/ld+json", "application/json"}:
            continue
        src = s.get("src") or ""
        assert src.startswith("/static/"), f"{path}: non-first-party or inline script found: {s}"
        assert "app.js" not in src, f"{path}: standalone SEO page must not load SPA app.js"


def test_public_page_telemetry_payload_ingests_cleanly_via_analytics_endpoint(client):
    payload = {
        "v": 1,
        "context": {
            "visitor_id": "abc1234567890def",
            "session_id": "fed0987654321cba",
            "new_visitor": True,
            "language": "zh-TW",
            "timezone": "Asia/Taipei",
            "viewport": "lg<1440",
            "referrer_host": "chatgpt.com",
            "utm": {"source": "chatgpt.com", "medium": "referral"},
            "automated": False,
        },
        "events": [
            {
                "n": "page_view",
                "r": "/tools/ects-credit-converter",
                "a": 0,
                "p": {
                    "path": "/tools/ects-credit-converter",
                    "title": "ECTS 學分換算器",
                    "surface": "public_seo",
                    "referrer_path": "/tools",
                },
            }
        ],
    }
    resp = client.post(
        "/analytics/events",
        json=payload,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0"},
    )
    assert resp.status_code == 202
    assert resp.json() == {"accepted": 1, "dropped": 0}
