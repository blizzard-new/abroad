"""The site's one navigation bar, for the pages the server writes, and the articles its 指南 menu shows.

The app keeps its copy of the bar in static/index.html, because its scripts mark the open page there. The entries, their
order and their names are the same in both; tests/test_site_nav.py holds them together.
"""
from __future__ import annotations

from html import escape

from .seo_articles import ARTICLES, Article, is_noindex_article_slug

LATEST_GUIDES_MARKER = "<!-- nav-latest-guides -->"

_ICONS = {
    "calculator": '<rect width="16" height="20" x="4" y="2" rx="2"/><path d="M8 6h8M16 14v4M16 10h.01M12 10h.01M8 10h.01M12 14h.01M8 14h.01M12 18h.01M8 18h.01"/>',
    "layers": '<path d="m12 3 9 4.5-9 4.5-9-4.5z"/><path d="m3 12 9 4.5 9-4.5"/><path d="m3 16.500 9 4.500 9-4.500"/>',
    "school": '<path d="M3 21h18M5 21V9l7-5 7 5v12M10 21v-5h4v5M9 11h.01M15 11h.01"/>',
    "moon": '<path d="M20.500 13.500A8.500 8.500 0 1 1 10.500 3.500a6.800 6.800 0 0 0 10 10z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.900 4.900l1.400 1.400M17.700 17.700l1.400 1.400M2 12h2M20 12h2M4.900 19.100l1.400-1.400M17.700 6.300l1.400-1.400"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
}


def icon(name: str, css: str = "") -> str:
    return (f'<svg class="{css}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{_ICONS[name]}</svg>')


def latest_guides(limit: int = 4) -> list[Article]:
    """Newest first. Articles published on the same day stay in name order, so the menu does not shuffle between restarts."""
    return sorted(sorted(ARTICLES.values(), key=lambda a: a.slug), key=lambda a: a.published, reverse=True)[:limit]


def short_title(article: Article) -> str:
    """The question an article answers. Its full title goes on to list what is inside, which is too long for a menu."""
    head, mark, _ = article.title.partition("？")
    return head + mark


def latest_guides_html() -> str:
    first, *rest = latest_guides()

    def when(article: Article) -> str:
        day = article.published
        return f'<time datetime="{day.isoformat()}">{day.year} 年 {day.month} 月 {day.day} 日</time>'

    def picture(article: Article) -> str:
        return f'<img src="{article.image_path}" width="1536" height="1024" loading="lazy" decoding="async" fetchpriority="low" alt="{escape(article.image_alt)}">'

    def _rel(article: Article) -> str:
        return ' rel="nofollow"' if is_noindex_article_slug(article.slug) else ""

    rows = "".join(f'<a href="/guides/{a.slug}"{_rel(a)}>{picture(a)}<span>{escape(short_title(a))}</span>{when(a)}</a>' for a in rest)
    return (f'<a class="nav-feature" href="/guides/{first.slug}"{_rel(first)}>{picture(first)}<span class="nav-feature-tag">最新</span>'
            f'<span class="nav-feature-title">{escape(short_title(first))}</span>{when(first)}</a><div class="nav-list">{rows}</div>')


def reading_header(path: str) -> str:
    """The bar on server-written pages. Links lead into the app; only the open section is marked."""

    def here(target: str) -> str:
        return ' aria-current="page"' if path == target or path.startswith(target + "/") else ""

    def summary(label: str, targets: tuple[str, ...]) -> str:
        inside = ' aria-current="true"' if any(here(t) for t in targets) else ""
        return f'<summary{inside}><span>{label}</span>{icon("chevron", "nav-menu-chevron")}</summary>'

    arrow = icon("arrow")
    tools = (("/tools", "calculator", "免費工具", "學分、GPA、語檢與預算換算"),
             ("/data", "layers", "公開數據", "各校規模、截止日與語言門檻"),
             ("/schools", "school", "各校交換專頁", "每所大學的合作校與交換辦法"))
    tool_rows = "".join(f'<a href="{to}"{here(to)}>{icon(mark)}<span>{name}</span><small>{note}</small></a>'
                        for to, mark, name, note in tools)
    return f'''<header class="reading-header site-bar">
<a class="brand" href="/#home" aria-label="UniWay 首頁"><img src="/static/assets/brand/uniway-mark.webp?v=20261004-logo-2" alt="UniWay 標誌" width="40" height="40"><strong>UniWay</strong></a>
<nav id="site-menu" aria-label="主導覽"><div class="nav-pill"><a href="/#home">首頁</a><a href="/#partners">學校搜尋</a><a href="/#forum">論壇</a>
<details class="nav-menu" id="nav-tools">{summary("工具", ("/tools", "/data", "/schools"))}<div class="nav-panel">
<a class="nav-feature nav-feature-map" href="/#credit-map"><img src="/static/assets/nav/credit-map.webp?v=20261231-map-1" alt="攤開的地圖，路線從學士帽圖釘走到打勾的終點" width="786" height="846" loading="lazy" decoding="async" fetchpriority="low" /><span class="nav-feature-title">學分抵免地圖</span><small>查看同學登錄的抵免結果</small></a><div class="nav-list">{tool_rows}</div>
<div class="nav-panel-foot"><span>用過之後，說說你的想法。</span><a href="/#feedback">用戶評價{arrow}</a></div></div></details>
<details class="nav-menu" id="nav-guides">{summary("指南", ("/guides", "/destinations", "/partners"))}<div class="nav-panel">{latest_guides_html()}
<div class="nav-panel-foot"><span class="nav-panel-links"><a href="/destinations"{here("/destinations")}>國家專區</a><a href="/partners"{here("/partners")}>跨校大學</a></span><a href="/guides"{here("/guides")}>全部指南{arrow}</a></div></div></details></div>
<a class="nav-cta" href="/#my-application"><span>我的申請</span>{arrow}</a></nav>
<div class="reading-actions"><button class="reading-theme-toggle" type="button" hidden aria-label="切換為深色模式">{icon("moon", "is-moon")}{icon("sun", "is-sun")}</button><a class="reading-planner" href="/#partners">找學校{arrow}</a><button class="reading-menu-toggle" type="button" hidden aria-controls="site-menu" aria-expanded="false" aria-label="開啟選單">{icon("menu")}</button></div></header>'''
