"""Tests for /tools/housing-remittance-calculator and the 29-page backlink share/citation widget."""
from __future__ import annotations

import json
from xml.etree import ElementTree

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.tools_and_data_core import (
    FORBIDDEN_TERMS,
    MANDATORY_DISCLAIMER,
    WAVE1_PATHS,
    sanitize_clean_share_url,
)
from exchange_info.tools_remittance import (
    HOUSING_FRAUD_CHECKLIST,
    REMITTANCE_CURRENCIES,
    REMITTANCE_TOOL_PATH,
    calculate_housing_remittance,
)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("remittance-share-seo"))
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def test_calculate_housing_remittance_four_channels_and_frequency_math():
    lump = calculate_housing_remittance(currency="EUR", amount=2400.0, frequency="lump_sum", rate=36.0)
    monthly = calculate_housing_remittance(currency="EUR", amount=2400.0, frequency="monthly_5", rate=36.0)

    assert lump["principal_twd"] == 86400
    assert len(lump["channels"]) == 4
    ids = {c["id"] for c in lump["channels"]}
    assert ids == {"swift", "card", "platform", "local"}

    lump_by = {c["id"]: c for c in lump["channels"]}
    monthly_by = {c["id"]: c for c in monthly["channels"]}
    # Splitting SWIFT wire across 5 installments adds 4 * (600 + 800) = NT$ 5,600
    assert monthly_by["swift"]["total_twd"] - lump_by["swift"]["total_twd"] == 5600
    assert lump["freq_swift_delta_twd"] == 5600
    assert monthly["freq_swift_delta_twd"] == 5600

    # With default 2% cashback vs 1.5% card fee + 0.3% scheme spread, card has very low net hidden cost
    assert lump_by["card"]["total_twd"] < lump_by["platform"]["total_twd"]

    # Adding a 2.5% school credit card surcharge flips SWIFT lump sum ahead of card
    surcharged = calculate_housing_remittance(
        currency="EUR",
        amount=2400.0,
        frequency="lump_sum",
        rate=36.0,
        card_school_surcharge=2.5,
    )
    sur_by = {c["id"]: c for c in surcharged["channels"]}
    assert sur_by["card"]["total_twd"] > sur_by["swift"]["total_twd"]

    # Large cash carry-in flags USD 10,000 customs declaration notice
    large = calculate_housing_remittance(currency="USD", amount=12000.0, frequency="lump_sum", rate=32.0)
    assert large["needs_customs_declaration"] is True
    assert "1 萬美元" in next(c["best_for"] for c in large["channels"] if c["id"] == "local")

    # Every supported currency calculates cleanly
    for cur in REMITTANCE_CURRENCIES:
        res = calculate_housing_remittance(currency=cur)
        assert res["currency"] == cur
        assert res["principal_twd"] > 0
        assert res["spread_twd"] >= 0


def test_housing_remittance_page_seo_ssr_fraud_checklist_and_links(client):
    resp = client.get(REMITTANCE_TOOL_PATH)
    assert resp.status_code == 200
    assert client.head(REMITTANCE_TOOL_PATH).status_code == 200
    assert "noindex" not in resp.headers.get("X-Robots-Tag", "")
    assert 'content="index, follow' in resp.text

    soup = BeautifulSoup(resp.text, "html.parser")
    assert soup.select_one('link[rel="canonical"]')["href"] == f"https://app.uniway-tw.com{REMITTANCE_TOOL_PATH}"

    # <title> <= 65 chars & matches target Bing keyword
    title_text = soup.title.string.strip()
    assert len(title_text) <= 65, f"Title too long ({len(title_text)} chars): {title_text}"
    assert "交換學生住宿費如何付" in title_text

    # <meta description> answers directly in first 60 chars and stays within 115-155 chars
    desc = soup.select_one('meta[name="description"]')["content"]
    assert 115 <= len(desc) <= 155
    assert "免登入" in desc
    first_60 = desc[:60]
    assert "銀行電匯" in first_60 and "海外刷卡" in first_60

    # Structured data: WebApplication + FAQPage + BreadcrumbList
    ld_types = {json.loads(n.string)["@type"] for n in soup.select('script[type="application/ld+json"]')}
    assert {"WebApplication", "FAQPage", "BreadcrumbList"} <= ld_types

    # 4 payment channels rendered in SSR comparison table
    channel_rows = soup.select("#remit-compare-tbody tr[data-remit-ch]")
    assert [r["data-remit-ch"] for r in channel_rows] == ["swift", "card", "platform", "local"]

    # Built-in 5-item anti-fraud checklist rendered SSR
    fraud_rows = soup.select("#remit-fraud-table tbody tr[data-fraud-id]")
    assert len(fraud_rows) == len(HOUSING_FRAUD_CHECKLIST) == 5

    # Internal links to budget calculator, destination costs, and /tools hub + zero ?home=
    hrefs = {a["href"] for a in soup.select("main a[href]")}
    assert {"/tools/exchange-budget-calculator", "/data/destination-costs", "/tools"} <= hrefs
    assert not soup.select('a[href*="home="]')

    # Bank estimation disclaimer & zero forbidden words
    text = soup.get_text(" ", strip=True)
    assert "以各銀行" in text
    assert MANDATORY_DISCLAIMER in text
    for forbidden in FORBIDDEN_TERMS:
        assert forbidden not in text, f"Forbidden term {forbidden!r} on {REMITTANCE_TOOL_PATH}"

    # No-JS SSR query params produce exact updated totals
    jpy_resp = client.get(f"{REMITTANCE_TOOL_PATH}?currency=JPY&amount=500000&frequency=monthly_5&rate=0.20")
    assert jpy_resp.status_code == 200
    assert "JPY 500,000" in jpy_resp.text
    assert "NT$ 100,000" in jpy_resp.text
    assert "分 5 期電匯較一次繳清多付" in jpy_resp.text


def test_remittance_tool_in_hub_sitemap_lastmod_and_llms(client):
    hub = client.get("/tools")
    assert hub.status_code == 200
    assert REMITTANCE_TOOL_PATH in hub.text
    assert "19 款" in hub.text

    sitemap_resp = client.get("/sitemaps/pages.xml")
    assert sitemap_resp.status_code == 200
    root = ElementTree.fromstring(sitemap_resp.content)
    url_lastmods = {
        node.findtext("{*}loc"): node.findtext("{*}lastmod")
        for node in root.findall(".//{*}url")
    }
    full_url = f"https://app.uniway-tw.com{REMITTANCE_TOOL_PATH}"
    assert full_url in url_lastmods
    assert url_lastmods[full_url] == "2026-12-30"

    llms_resp = client.get("/llms.txt")
    assert llms_resp.status_code == 200
    assert full_url in llms_resp.text


def test_sanitize_clean_share_url_strips_home_param():
    assert sanitize_clean_share_url("https://app.uniway-tw.com/tools/gpa-converter?home=ntu") == "https://app.uniway-tw.com/tools/gpa-converter"
    assert sanitize_clean_share_url("https://app.uniway-tw.com/data/deadlines?month=11&home=cgu&status=active") == "https://app.uniway-tw.com/data/deadlines?month=11&status=active"
    assert sanitize_clean_share_url("https://app.uniway-tw.com/data/destination-costs") == "https://app.uniway-tw.com/data/destination-costs"


@pytest.mark.parametrize("path", WAVE1_PATHS)
def test_all_29_tools_and_data_pages_include_clean_share_citation_widget(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")

    box = soup.select_one("section.uw-share-cite[data-share-citation-box]")
    assert box is not None, f"{path} missing [data-share-citation-box]"
    expected_url = f"https://app.uniway-tw.com{path}"
    assert box.get("data-share-url") == expected_url

    plain_btn = box.select_one('button[data-copy-target="uw-share-plain-code"][data-share-copy="plain"]')
    md_btn = box.select_one('button[data-copy-target="uw-share-md-code"][data-share-copy="markdown"]')
    assert plain_btn is not None and md_btn is not None, f"{path} missing copy buttons"

    plain_el = box.select_one("#uw-share-plain-code[data-share-plain]")
    md_el = box.select_one("#uw-share-md-code[data-share-markdown]")
    assert plain_el is not None and md_el is not None, f"{path} missing share code blocks"

    plain_text = plain_el.get_text()
    md_text = md_el.get_text()
    assert expected_url in plain_text
    assert f"]({expected_url})" in md_text
    assert "home=" not in plain_text.lower()
    assert "home=" not in md_text.lower()
    assert MANDATORY_DISCLAIMER in plain_text
    assert MANDATORY_DISCLAIMER in md_text


def test_share_citation_widget_never_leaks_home_param_even_when_requested_with_home(client):
    for route in (
        "/tools/language-score-converter?home=ntu&test=ielts&score=6.5",
        "/tools/partner-compare?home=nccu",
        "/data/language-requirements?home=scu",
        "/data/toeic-friendly-partners?home=tku",
    ):
        resp = client.get(route)
        assert resp.status_code == 200
        soup = BeautifulSoup(resp.text, "html.parser")
        box = soup.select_one("[data-share-citation-box]")
        assert box is not None
        assert "home=" not in box.get("data-share-url", "").lower()
        assert "home=" not in box.select_one("#uw-share-plain-code").get_text().lower()
        assert "home=" not in box.select_one("#uw-share-md-code").get_text().lower()
