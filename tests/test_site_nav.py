"""One navigation bar: the app and the pages the server writes offer the same entries under the same names."""
from __future__ import annotations

from bs4 import BeautifulSoup

from exchange_info.api import STATIC_DIR
from exchange_info.seo import SeoSettings, build_homepage_bundle
from exchange_info.seo_articles import ARTICLES
from exchange_info.site_nav import LATEST_GUIDES_MARKER, latest_guides, latest_guides_html, reading_header, short_title

INDEX = (STATIC_DIR / "index.html").read_text(encoding="utf-8")


def _nav(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser").select_one("nav.uniway-public-nav, nav#site-menu")


def _entries(nav: BeautifulSoup) -> list[tuple[str, str]]:
    links = [a for a in nav.select("a") if not a["href"].startswith("/guides/")]
    return [(a["href"].replace("/#", "#"), (a.select_one("span") or a).get_text(strip=True)) for a in links]


def test_the_app_and_the_server_written_pages_offer_the_same_entries() -> None:
    app, reading = _nav(INDEX), _nav(reading_header("/guides"))
    assert _entries(app) == _entries(reading)
    names = [[s.get_text(strip=True) for s in nav.select("summary")] for nav in (app, reading)]
    assert names[0] == names[1] == ["工具", "指南"]


def test_the_guides_menu_shows_the_four_newest_articles_with_their_own_pictures() -> None:
    shown = latest_guides()
    assert len(shown) == 4
    assert min(a.published for a in shown) >= max(a.published for a in ARTICLES.values() if a not in shown)
    menu = BeautifulSoup(latest_guides_html(), "html.parser")
    assert [a["href"] for a in menu.select("a")] == [f"/guides/{a.slug}" for a in shown]
    assert [t["datetime"] for t in menu.select("time")] == [a.published.isoformat() for a in shown]
    assert all(img["loading"] == "lazy" for img in menu.select("img")), "a closed menu downloads nothing"
    for article in ARTICLES.values():
        assert (STATIC_DIR / article.image_path.removeprefix("/static/")).is_file(), article.slug
        assert 0 < len(short_title(article)) <= len(article.title)


def test_the_home_page_is_sent_with_the_articles_already_in_the_menu() -> None:
    assert INDEX.count(LATEST_GUIDES_MARKER) == 1
    slim, _ = build_homepage_bundle(INDEX, SeoSettings(origin="https://app.uniway-tw.com", indexable=True))
    assert LATEST_GUIDES_MARKER not in slim
    assert f'href="/guides/{latest_guides()[0].slug}"' in slim


def test_a_server_written_page_marks_its_own_entry_and_the_menu_it_is_in() -> None:
    for path, target, menu in (("/tools", "/tools", "nav-tools"), ("/tools/gpa-converter", "/tools", "nav-tools"),
                               ("/schools/cgu", "/schools", "nav-tools"), ("/guides", "/guides", "nav-guides"),
                               ("/destinations/japan", "/destinations", "nav-guides")):
        nav = _nav(reading_header(path))
        assert [a["href"] for a in nav.select('a[aria-current="page"]')] == [target], path
        assert [s.parent["id"] for s in nav.select("summary[aria-current]")] == [menu], path
