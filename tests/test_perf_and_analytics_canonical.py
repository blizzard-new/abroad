from __future__ import annotations

from datetime import datetime, timezone
from xml.etree import ElementTree

from bs4 import BeautifulSoup
from fastapi import FastAPI
from fastapi.testclient import TestClient

from exchange_info.analytics import AnalyticsEvent
from exchange_info.analytics_report import schools as report_schools
from exchange_info.models import PartnerUniversity
from exchange_info.seo import SeoSettings, create_seo_router
from exchange_info.seo_changes import ContentChanges
from exchange_info.university_registry import resolve_university


def _sample_partner(**overrides) -> PartnerUniversity:
    base = dict(
        school_name="烏特勒支大學 Utrecht University",
        country="荷蘭",
        program_type="校級交換",
        availability_status="open",
        quota="2",
        quota_status="published",
        application_window_status="open",
        language_requirement="IELTS 6.5 或 TOEFL iBT 90",
        eligibility="GPA 3.2 以上",
        source_url="https://www.ntu.edu.tw/exchange/utrecht",
        website="https://www.uu.nl",
    )
    base.update(overrides)
    return PartnerUniversity(**base)


def test_seo_and_data_routes_support_etag_304_and_invalidate_when_data_changes(monkeypatch, tmp_path):
    from exchange_info import cross_school_partners, data_wave3, seo, tools_and_data, tools_and_data_core, tools_and_data_wave2, tools_wave3

    homes = (resolve_university("ntu"), resolve_university("cgu"))
    for mod in (cross_school_partners, data_wave3, seo, tools_and_data, tools_and_data_core, tools_and_data_wave2, tools_wave3):
        if hasattr(mod, "SUPPORTED_UNIVERSITIES"):
            monkeypatch.setattr(mod, "SUPPORTED_UNIVERSITIES", homes)
    monkeypatch.setattr(cross_school_partners, "_ENTITY_INDEX_CACHE", {})
    monkeypatch.setattr(cross_school_partners, "_DIRECTORY_CACHE", {})
    monkeypatch.setattr(cross_school_partners, "_PAGE_DATA_CACHE", {})

    clock = [100.0]
    monkeypatch.setattr(seo, "monotonic", lambda: clock[0])

    current_partner = [_sample_partner(quota="2")]
    calls = {"count": 0}

    def catalogue(u):
        calls["count"] += 1
        return list(current_partner), None

    app = FastAPI()
    app.include_router(create_seo_router(SeoSettings("https://app.uniway-tw.com", True), catalogue, ContentChanges(tmp_path)))

    with TestClient(app) as client:
        for path in (
            "/data",
            "/data/language-requirements",
            "/data/taiwan-exchange-overview",
            "/data/top-partner-universities",
            "/tools/reverse-partner-search?q=Utrecht",
            "/partners/netherlands",
            "/partners/netherlands/utrecht-university",
            "/sitemaps/partners.xml",
        ):
            r1 = client.get(path)
            assert r1.status_code == 200
            etag = r1.headers.get("etag")
            assert etag and etag.startswith('W/"')
            r304 = client.get(path, headers={"If-None-Match": etag})
            assert r304.status_code == 304
            assert r304.content == b""
            assert r304.headers.get("etag") == etag

        initial_calls = calls["count"]
        partner_resp = client.get("/partners/netherlands/utrecht-university?home=ntu")
        old_etag = partner_resp.headers["etag"]
        assert "2" in BeautifulSoup(partner_resp.text, "html.parser").select_one("#cs-quota-summary").get_text()

        # Advance past 60s window with UNCHANGED partner objects: re-checks catalogue cleanly without breaking ETag
        clock[0] += 65.0
        still_304 = client.get("/partners/netherlands/utrecht-university?home=ntu", headers={"If-None-Match": old_etag})
        assert still_304.status_code == 304
        assert calls["count"] > initial_calls

        # Now mutate underlying partner data and advance past 60s: cache MUST invalidate and emit new ETag & body
        current_partner[0] = _sample_partner(quota="7 名（更新後）")
        clock[0] += 65.0
        refreshed = client.get("/partners/netherlands/utrecht-university?home=ntu", headers={"If-None-Match": old_etag})
        assert refreshed.status_code == 200
        assert refreshed.headers["etag"] != old_etag
        assert "7 名（更新後）" in BeautifulSoup(refreshed.text, "html.parser").select_one("#cs-quota-summary").get_text()

        sitemap_resp = client.get("/sitemaps/partners.xml")
        assert sitemap_resp.status_code == 200
        locs = [n.text for n in ElementTree.fromstring(sitemap_resp.content).findall(".//{*}loc")]
        assert "https://app.uniway-tw.com/partners/netherlands/utrecht-university" in locs


def test_content_changes_skips_redundant_writes_and_closes_sqlite_handle(tmp_path):
    ledger = ContentChanges(tmp_path)
    t1 = datetime(2026, 12, 8, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 9, 0, 0, tzinfo=timezone.utc)

    assert ledger.observe({"https://app.uniway-tw.com/p/1": "hash-a"}, now=t1) == {}
    sig_after_first = ledger.path.stat().st_mtime_ns

    # Unchanged observation hits in-memory state without touching SQLite
    assert ledger.observe({"https://app.uniway-tw.com/p/1": "hash-a"}, now=t2) == {}
    assert ledger.path.stat().st_mtime_ns == sig_after_first

    # Changed hash writes updated lastmod
    changed = ledger.observe({"https://app.uniway-tw.com/p/1": "hash-b"}, now=t2)
    assert changed == {"https://app.uniway-tw.com/p/1": "2026-12-09T00:00:00+00:00"}


def test_analytics_report_canonicalizes_country_synonyms():
    now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
    countries = {
        "北京大學": "大陸地區",
        "復旦大學": "中國大陸",
        "上海交通大學": "中國",
        "首爾大學": "韓國",
        "延世大學": "南韓",
        "曼徹斯特大學": "聯合王國",
        "愛丁堡大學": "UK",
    }
    events: list[AnalyticsEvent] = []
    specs = [
        ("北京大學", 12, "v1"),
        ("復旦大學", 10, "v2"),
        ("上海交通大學", 2, "v3"),
        ("首爾大學", 12, "v4"),
        ("延世大學", 6, "v5"),
        ("曼徹斯特大學", 3, "v6"),
        ("愛丁堡大學", 2, "v7"),
    ]
    for school_name, count, visitor in specs:
        for idx in range(count):
            events.append(
                AnalyticsEvent(
                    occurred_at=now,
                    visitor_id=f"{visitor}_{idx}",
                    session_id=f"s_{visitor}_{idx}",
                    name="school_open",
                    route="partners:list",
                    home_school="長庚大學",
                    props={"school": school_name},
                )
            )
    summary = report_schools(events, countries)
    by_country = {row["country"]: row["opens"] for row in summary["countries"]}
    assert by_country["大陸地區"] == 24
    assert "中國大陸" not in by_country
    assert "中國" not in by_country
    assert by_country["韓國"] == 18
    assert "南韓" not in by_country
    assert by_country["英國"] == 5
    assert "聯合王國" not in by_country and "UK" not in by_country


def test_guides_cards_always_include_descriptive_img_alt():
    app = FastAPI()
    p = _sample_partner()
    app.include_router(create_seo_router(SeoSettings("https://app.uniway-tw.com", True), lambda _: ([p], None)))
    with TestClient(app) as client:
        guides_html = client.get("/guides").text
        soup = BeautifulSoup(guides_html, "html.parser")
        card_imgs = soup.select(".editorial-card img")
        assert card_imgs
        for img in card_imgs:
            assert img.get("alt", "").strip(), f"Missing alt text on editorial card image {img.get('src')}"
