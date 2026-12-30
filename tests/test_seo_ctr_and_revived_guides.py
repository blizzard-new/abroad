from __future__ import annotations

from xml.etree import ElementTree

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.seo import INDEXABLE_GUIDE_SLUGS, NOINDEX_GUIDE_SLUGS, PARTNER_TITLE_MAX_LEN
from exchange_info.seo_articles import ARTICLES, REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS
from exchange_info.seo_guides import COUNTRIES
from exchange_info.university_registry import SUPPORTED_UNIVERSITIES

NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("seo_ctr_revive"))
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def _sitemap_map(client: TestClient, path: str) -> dict[str, str]:
    resp = client.get(path)
    assert resp.status_code == 200
    root = ElementTree.fromstring(resp.content)
    result: dict[str, str] = {}
    for node in root.findall(".//sm:url", NS):
        loc = node.find("sm:loc", NS)
        lastmod = node.find("sm:lastmod", NS)
        if loc is not None and loc.text:
            result[loc.text] = lastmod.text if lastmod is not None and lastmod.text else ""
    return result


def test_revived_four_guides_are_indexable_in_sitemap_and_linked_to_exchange_data(client):
    pages_map = _sitemap_map(client, "/sitemaps/pages.xml")
    expected_revived = {
        "toeic-listening-reading-preparation",
        "toeic-part-five-word-forms",
        "toeic-part-five-prepositions-conjunctions",
        "ai-english-vocabulary-practice",
    }
    assert REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS == expected_revived

    for slug in sorted(expected_revived):
        assert slug in INDEXABLE_GUIDE_SLUGS
        assert slug not in NOINDEX_GUIDE_SLUGS
        full_url = f"https://app.uniway-tw.com/guides/{slug}"
        assert full_url in pages_map
        assert pages_map[full_url] == "2026-12-30"

        resp = client.get(f"/guides/{slug}")
        assert resp.status_code == 200
        soup = BeautifulSoup(resp.text, "html.parser")
        robots = soup.select_one('meta[name="robots"]')["content"]
        assert robots.startswith("index, follow"), f"{slug}: unexpected robots={robots!r}"

        title = soup.title.get_text(strip=True)
        desc = soup.select_one('meta[name="description"]')["content"]
        assert len(title) <= PARTNER_TITLE_MAX_LEN, f"{slug}: title len={len(title)}"
        assert 110 <= len(desc) <= 155, f"{slug}: desc len={len(desc)}"

        hrefs = {a.get("href") for a in soup.select("a[href]")}
        for required_href in (
            "/data/toeic-friendly-partners",
            "/data/language-requirements",
            "/tools/language-score-converter",
        ):
            assert required_href in hrefs, f"{slug}: missing internal link {required_href}"

        article = ARTICLES[slug]
        for rel in article.related:
            assert rel in INDEXABLE_GUIDE_SLUGS, f"{slug}: related {rel} must be indexable"

    # Unrevived secondary exam/AI guides remain noindex and out of pages.xml.
    assert len(NOINDEX_GUIDE_SLUGS) >= 10
    for slug in ("ai-english-learning", "toeic-part-seven-multiple-passages"):
        assert slug in NOINDEX_GUIDE_SLUGS
        assert f"https://app.uniway-tw.com/guides/{slug}" not in pages_map
        resp = client.get(f"/guides/{slug}")
        assert resp.status_code == 200
        soup = BeautifulSoup(resp.text, "html.parser")
        assert soup.select_one('meta[name="robots"]')["content"] == "noindex, follow"


def test_high_rank_zero_click_ctr_targets_have_concise_titles_and_front_loaded_descriptions(client):
    pages_map = _sitemap_map(client, "/sitemaps/pages.xml")

    ctr_guide_checks = {
        "exchange-housing-checklist": ("住宿費", "電匯"),
        "vilnius-university-exchange-visa-dorm-budget": ("維爾紐斯大學", "D 類簽證"),
        "jyvaskyla-exchange-housing-migri-budget": ("于韋斯屈萊大學", "600 歐元"),
        "umons-exchange-english-courses-housing": ("蒙斯大學", "法文目錄"),
        "tsukuba-exchange-modules-housing": ("筑波大學", "每週須滿 8 節"),
    }
    for slug, (title_token, desc_token) in ctr_guide_checks.items():
        full_url = f"https://app.uniway-tw.com/guides/{slug}"
        assert pages_map.get(full_url) == "2026-12-30"
        resp = client.get(f"/guides/{slug}")
        assert resp.status_code == 200
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text(strip=True)
        desc = soup.select_one('meta[name="description"]')["content"]
        assert len(title) <= PARTNER_TITLE_MAX_LEN, f"{slug}: title len={len(title)}"
        assert 110 <= len(desc) <= 155, f"{slug}: desc len={len(desc)}"
        assert title_token in title
        assert desc_token in desc

    ctr_partner_checks = {
        "/partners/belgium": ("比利時交換學生", "比利時"),
        "/partners/lithuania/ism-university-of-management-and-economics": ("ISM", "TOEFL iBT 73"),
        "/partners/lithuania/vilnius-university": ("維爾紐斯大學", "14 所台灣大學"),
        "/partners/finland/university-of-jyvaeskylae": ("于韋斯屈萊大學", "600 歐元"),
        "/partners/japan/university-of-tsukuba": ("筑波大學", "週 8 節"),
    }
    for path, (title_token, desc_token) in ctr_partner_checks.items():
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 200, path
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text(strip=True)
        desc = soup.select_one('meta[name="description"]')["content"]
        assert len(title) <= PARTNER_TITLE_MAX_LEN, f"{path}: title len={len(title)}"
        assert 115 <= len(desc) <= 155, f"{path}: desc len={len(desc)}"
        assert title_token in title
        assert desc_token in desc
        assert "Econ…" not in desc


def test_high_citation_partner_pages_stay_indexable_and_salzburg_alias_redirects(client):
    partners_map = _sitemap_map(client, "/sitemaps/partners.xml")

    for path in (
        "/partners/belgium/universite-de-mons",
        "/partners/austria/university-of-salzburg",
    ):
        assert f"https://app.uniway-tw.com{path}" in partners_map
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 200
        soup = BeautifulSoup(resp.text, "html.parser")
        robots = soup.select_one('meta[name="robots"]')["content"]
        assert robots.startswith("index, follow")
        desc = soup.select_one('meta[name="description"]')["content"]
        assert 115 <= len(desc) <= 155, f"{path}: desc len={len(desc)}"

    alias_resp = client.get("/partners/austria/paris-lodron-university-of-salzburg", follow_redirects=False)
    assert alias_resp.status_code == 301
    assert alias_resp.headers["location"] == "/partners/austria/university-of-salzburg"


def test_core_templates_meet_bing_and_google_meta_description_length_window(client):
    template_paths = [
        "/",
        "/schools",
        "/destinations",
        "/partners",
        "/partners/belgium",
        "/partners/netherlands",
        "/guides",
        "/editorial-policy",
        *(f"/destinations/{slug}" for slug in COUNTRIES),
        *(f"/schools/{u.id}" for u in SUPPORTED_UNIVERSITIES),
    ]
    for path in template_paths:
        resp = client.get(path)
        assert resp.status_code == 200, path
        soup = BeautifulSoup(resp.text, "html.parser")
        desc = soup.select_one('meta[name="description"]')["content"]
        assert 115 <= len(desc) <= 155, f"{path}: desc len={len(desc)} ({desc!r})"

    partners_map = _sitemap_map(client, "/sitemaps/partners.xml")
    assert len(partners_map) >= 300
    for full_url in partners_map:
        path = "/" + full_url.split("://", 1)[1].split("/", 1)[1]
        resp = client.get(path)
        assert resp.status_code == 200, path
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text(strip=True)
        desc = soup.select_one('meta[name="description"]')["content"]
        assert len(title) <= PARTNER_TITLE_MAX_LEN, f"{path}: title len={len(title)}"
        assert 115 <= len(desc) <= 155, f"{path}: desc len={len(desc)} ({desc!r})"
