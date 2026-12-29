"""Home is the product-story landing; the community feed lives at 論壇 (#forum) in the menu."""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup

STATIC = Path("src/exchange_info/static")
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
SCRIPT = (STATIC / "app.js").read_text(encoding="utf-8")


def _menu() -> BeautifulSoup:
    return BeautifulSoup(HTML, "html.parser").select_one("nav.uniway-public-nav")


def test_the_bar_has_five_public_entries_and_the_personal_space_apart_from_them() -> None:
    capsule = _menu().select_one(".nav-pill")
    top = [(entry.name, entry.select_one("span").get_text(strip=True)) for entry in capsule.select(":scope > a, :scope > details > summary")]
    assert top == [("a", "首頁"), ("a", "學校搜尋"), ("a", "論壇"), ("summary", "工具"), ("summary", "指南")]
    assert [a["href"] for a in capsule.select(":scope > a")] == ["#home", "#partners", "#forum"]
    # Everything in the capsule is open to everyone; 我的申請 needs an account and stands on its own.
    personal = _menu().select(":scope > a")
    assert [(a["href"], a.get_text(strip=True)) for a in personal] == [("#my-application", "我的申請")]


def test_the_two_menus_hold_the_public_tools_and_the_guides() -> None:
    routes = {menu["id"]: [a["data-public-route"] for a in menu.select("a[data-public-route]")] for menu in _menu().select("details.nav-menu")}
    assert routes == {"nav-tools": ["credit-map", "tools", "data", "schools", "feedback"], "nav-guides": ["guides"]}
    assert "交換服務" not in _menu().get_text(), "the services live inside the pages they belong to"


def test_every_link_to_the_all_posts_feed_goes_to_the_forum() -> None:
    links = re.findall(r'<a [^>]*data-community-route="all"[^>]*>', HTML)
    assert links and all('href="#forum"' in link for link in links), links


def test_the_home_address_shows_the_landing_and_the_forum_address_the_feed() -> None:
    assert '"#forum": "all"' in SCRIPT and '"#home": "all"' not in SCRIPT
    assert re.search(r'function isPublicExplorationRoute\(.*?\) \{\s*return hash === "#home"', SCRIPT, re.S)
    assert 'const sectionId = hash === "#home" ? "home"' in SCRIPT
    titles = SCRIPT.split("const UNIVERSITY_PAGE_TITLES = {", 1)[1].split("};", 1)[0]
    assert re.search(r'^  home: "首頁",$', titles, re.M)
    assert re.search(r'<section id="home-landing"[^>]*data-university-page="home"', HTML)


def test_the_guide_is_its_own_page_and_the_old_community_hub_address_still_opens_the_forum() -> None:
    assert re.search(r'const guideRoute = hash\.match\(/\^#guide\(\?:=\(\.\+\)\)\?\$/\)', SCRIPT)
    assert "window.UniWayGuide?.show(" in SCRIPT
    assert re.search(r'<section id="guide"[^>]*data-university-page="guide"', HTML)
    assert '"#forum" : "#home"' in SCRIPT, "the old #community-hub address opens the forum"


def test_the_brand_and_back_links_still_lead_to_the_new_home() -> None:
    assert 'class="uniway-header-brand" href="#home"' in HTML
    assert HTML.count('href="#home"') >= 5
