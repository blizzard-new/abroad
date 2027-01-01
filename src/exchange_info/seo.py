"""Public, server-rendered catalogue pages; never reads a visitor's workspace."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Callable, Mapping, Sequence, Set as AbstractSet
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from time import monotonic
from xml.etree.ElementTree import Element, SubElement, tostring
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.routing import APIRoute

from . import cross_school_partners as _cross_school_partners
from .cross_school_partners import (
    build_cross_school_directory_faqs,
    build_cross_school_partner_directory,
    build_cross_school_partner_faqs,
    build_cross_school_partner_page_data,
    get_cached_indexable_cross_school_partner_paths,
    get_indexable_cross_school_country_paths,
    get_indexable_cross_school_partner_paths,
    is_cross_school_partner_indexable,
    list_indexable_cross_school_countries,
    list_indexable_cross_school_partners,
    render_cross_school_partner_directory_body,
    render_cross_school_partner_page_body,
    resolve_country_slug_and_zh,
    resolve_partner_cross_school_path,
)
from .staged_network_effects import persisted_state_signature
from .verified_window_deadlines import CATALOG_LAST_CHECKED_AT, get_verified_school_window_card
from .indexnow import valid_indexnow_key
from .models import CatalogueSourceStatus, PartnerUniversity
from .school_identity import school_identity_key
from .ncu_student_view import ncu_window_cache_boundary
from .seo_changes import ContentChanges
from .seo_quality import digest, material_content
from .seo_guides import COUNTRIES, GUIDES, country_slug
from .seo_articles import (
    ARTICLES,
    ORGANIZATION_DESCRIPTION,
    REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS,
    SOCIAL_PROFILES,
    Article,
    article_schema,
    faq_schema,
    guide_index,
    organization_entity,
    render_article,
)
from .site_nav import LATEST_GUIDES_MARKER, latest_guides_html, reading_header
from .seo_analytics import analytics_markup
from .public_ai_api import register_public_ai_api_routes
from .university_registry import SUPPORTED_UNIVERSITIES, UniversityProfile
from .tools_and_data import WAVE1_PATHS, append_tools_and_data_llms, register_tools_and_data_routes

DEFAULT_ORIGIN = "https://app.uniway-tw.com"
HOME_TITLE = "UniWay｜交換學生申請、合作學校與選校資訊"
HOME_DESCRIPTION = (
    "UniWay 整理全台 80 所大學交換學生申請規定與海外合作校資訊，免登入即可依母校或國家篩選姊妹校當期名額狀態、托福／雅思／多益／日檢門檻、"
    "一學期生活費預算、獎學金與校內甄選截止日，並附國際處原始官方來源，實際資格與規定以各校最新公告為準。"
)
NOTICE = "UniWay 是獨立資訊整理平台，並非校方。合作關係不等於當期開放申請；資格、名額、期限與文件請以母校國際處及合作校最新公告為準。"
_SECONDARY_GUIDE_PREFIXES = ("ai-", "toefl-", "toeic-", "ielts-")
NOINDEX_GUIDE_SLUGS = frozenset(
    slug for slug in ARTICLES
    if slug.startswith(_SECONDARY_GUIDE_PREFIXES) and slug not in REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS
)
INDEXABLE_GUIDE_SLUGS = tuple(slug for slug in ARTICLES if slug not in NOINDEX_GUIDE_SLUGS)
EDITORIAL_PATHS = ("/partners", "/destinations", "/guides", "/editorial-policy", *("/destinations/" + slug for slug in COUNTRIES), *("/guides/" + slug for slug in GUIDES), *WAVE1_PATHS)
INDEXABLE_EDITORIAL_PATHS = ("/partners", "/destinations", "/guides", "/editorial-policy", *("/destinations/" + slug for slug in COUNTRIES), *("/guides/" + slug for slug in INDEXABLE_GUIDE_SLUGS), *WAVE1_PATHS)
TOOLS_DATA_ASSETS_HEAD = '<link rel="stylesheet" href="/static/tools-data.css?v=20261231-geo-h2-1"><script src="/static/tools-data.js?v=20261230-remittance-cite-1" defer></script>'
AVAILABILITY = {
    "open": "名單列載（請另確認本期受理時窗）", "agreement_only": "合作協議參考，非本期名額",
    "departmental_reference": "院系合作參考", "not_open": "未開放", "needs_confirmation": "待確認",
    "zero_quota": "零名額", "fee_paying": "自費研修", "closed": "已截止",
    "reference_only": "歷史／參考資料", "quota_unconfirmed": "本期名額待確認",
}
EVIDENCE = {
    "verified_current": "已核對適用年度", "reference_only": "僅供參考", "missing": "缺少資料",
    "needs_confirmation": "待確認", "conflict": "來源有衝突", "explicit_not_announced": "官方明示尚未公告",
}
FIELDS = (
    ("academic_year", "適用學年度"), ("application_round", "申請梯次"),
    ("colleges", "可申請學院"), ("degree_levels", "可申請學制"), ("study_period", "研修期間"),
    ("quota", "名額（請連同名額狀態閱讀）"), ("eligibility", "申請資格"),
    ("language_requirement", "語言條件"), ("language_review_note", "語言條件查核說明"),
    ("application_deadline", "來源列載申請期限"), ("nomination_deadline", "提名期限"),
    ("partner_application_deadline", "合作校申請期限"), ("partner_application_prerequisite", "合作校申請前提"),
    ("application_info", "申請說明"), ("tuition_info", "學費資訊"),
    ("semester_dates", "學期日期"), ("housing_info", "住宿資訊"), ("course_restrictions", "課程限制"),
)


# Crawlers that fetch pages to answer a person's question and cite the source, versus crawlers that collect
# text to train models. Named groups in robots.txt ignore the "*" group, so each one repeats the private paths.
AI_SEARCH_CRAWLERS = ("OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "Perplexity-User", "Claude-SearchBot", "Claude-User")
AI_TRAINING_CRAWLERS = ("GPTBot", "ClaudeBot", "Google-Extended", "Applebot-Extended", "CCBot")
AI_CRAWLER_POLICIES = ("allow", "search-only")
PRIVATE_PATHS = ("/account/", "/auth/", "/admin/", "/calendar/")
STATIC_PAGE_LASTMOD = "2026-12-13"
TOOLS_DATA_LASTMOD = "2026-12-30"
CORE_EXCHANGE_PRIORITY_SLUGS = (
    "exchange-application",
    "exchange-eligibility",
    "exchange-budget",
    "exchange-scholarships",
    "exchange-credit-transfer",
    "exchange-housing-checklist",
    "exchange-study-plan",
    "exchange-fact-sheet",
    "japan-exchange-cost",
    "korea-exchange-cost",
    "germany-exchange-cost",
    "france-exchange-caf-housing-aid",
    "english-taught-exchange-courses",
    "ects-exchange-course-load",
    "exchange-recommendation-letter",
    "exchange-semester-or-year",
)
SCHOOL_GUIDE_CLUSTERS: dict[str, tuple[tuple[str, str], ...]] = {
    "ntu": (
        ("/guides/ntu-exchange-preference-rounds", "臺大 116-1 校級出國交換志願選填指南：兩階段名額與排序核對"),
        ("/guides/ntu-exchange-dorm-retention", "臺大出國交換能保留宿舍嗎？出國退宿與返臺申請檢查表"),
    ),
    "nccu": (("/guides/nccu-exchange-withdrawal-deposit", "政大交換棄權與保證金退還規定：放棄時點與違約風險核對"),),
    "ncku": (("/guides/ncku-exchange-program-routes", "成大交換學生選校指南：校級、院級與系級合作校差異"),),
    "nthu": (("/guides/nthu-exchange-scholarship-application", "清華大學出國交換獎學金怎麼申請？A／B 類補助與 GPA 門檻"),),
    "nsysu": (("/guides/nsysu-exchange-selection-scoring", "中山大學出國交換怎麼申請？語檢 40% 加權、三區時程與志願表"),),
    "ncu": (("/guides/ncu-exchange-tuition-registration", "中央大學交換學雜費與在學註冊流程：出國前核對清單"),),
    "ntust": (("/guides/ntust-exchange-application-scholarship", "臺科大出國交換怎麼申請？60% 語檢加權、兩輪分發與獎學金"),),
    "ntut": (("/guides/ntut-exchange-japan-partners-application", "北科大出國交換怎麼申請？日本合作校限定、10 志願與學海加分"),),
    "tku": (("/guides/tku-japan-exchange-application-revision", "淡江赴日交換申請與改期核對：線上截止、系辦收件與新版名額"),),
    "fcu": (("/guides/fcu-exchange-course-records", "逢甲交換生出境選課及成績認定單：兩週建檔與返校抵免清單"),),
    "ccu": (("/guides/ccu-exchange-second-application", "中正大學可以交換第二次嗎？重申請資格與剩餘名額核對表"),),
    "ntou": (("/guides/ntou-senior-exchange-graduation", "海大大四出國交換怎麼避免撞畢業？在學證明、返校與升碩核對"),),
}
FEATURED_CROSS_SCHOOL_PARTNERS_LLMS: tuple[tuple[str, str], ...] = (
    ("/partners/japan/waseda-university", "早稻田大學（日本）：18 所台灣母校締約、2027 英語／日語學部與研究所門檻及宿舍參考"),
    ("/partners/germany/technical-university-of-munich", "慕尼黑工業大學 TUM（德國）：多校締約門檻、慕尼黑生活費與 Service Package 住宿參考"),
    ("/partners/germany/lmu-munich", "慕尼黑大學 LMU（德國）：多校締約門檻、LSF 選課與 Studierendenwerk 住宿提醒"),
    ("/partners/south-korea/yonsei-university", "延世大學（韓國）：臺大等 15 校締約門檻、Mileage 選課與宿舍參考"),
    ("/partners/japan/university-of-tsukuba", "筑波大學（日本）：19 校締約門檻、週 8 節簽證課表與宿舍參考"),
    ("/partners/japan/chiba-university", "千葉大學（日本）：31 校締約門檻、J-PAC 申請條件與租屋參考"),
    ("/partners/south-korea/ewha-womans-university", "梨花女子大學（韓國）：21 校締約門檻與校內提名參考"),
    ("/partners/netherlands/utrecht-university", "烏特列茲大學（荷蘭）：多校締約門檻與 SSH 宿舍保留房申請提醒"),
    ("/partners/belgium/universite-de-mons", "蒙斯大學（比利時）：8 校締約門檻與英語授課參考"),
    ("/partners/japan/kyoto-university", "京都大學（日本）：10 校締約門檻與 KUINEP／GEA 申請路線參考"),
    ("/partners/austria/university-of-vienna", "維也納大學（奧地利）：多校締約門檻與 u:space 選課參考"),
    ("/partners/united-kingdom/university-of-leeds", "里茲大學（英國）：多校締約門檻與跨校申請參考"),
)


def is_noindex_guide(slug: str) -> bool:
    if slug in REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS:
        return False
    return slug in NOINDEX_GUIDE_SLUGS or slug.startswith(_SECONDARY_GUIDE_PREFIXES)


@dataclass(frozen=True)
class SeoSettings:
    origin: str
    indexable: bool
    verification: str = ""
    ai_crawlers: str = "allow"
    indexnow_key: str | None = None

    @classmethod
    def from_environment(cls, env: Mapping[str, str] | None = None) -> "SeoSettings":
        env = os.environ if env is None else env
        origin = env.get("EXCHANGE_PUBLIC_BASE_URL", "").strip().rstrip("/") or DEFAULT_ORIGIN
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.path or parsed.query or parsed.fragment or any(c.isspace() for c in origin)):
            raise ValueError("SEO requires EXCHANGE_PUBLIC_BASE_URL to be an HTTPS origin without a path")
        # Development and staging must opt in deliberately. Never trust Host or forwarded headers.
        enabled = env.get("EXCHANGE_SEO_INDEXABLE", "").strip().lower()
        from .request_origin import is_production_environment
        indexable = enabled in {"1", "true", "yes", "on"} if enabled else is_production_environment(env)
        policy = env.get("EXCHANGE_AI_CRAWLERS", "").strip().lower() or "allow"
        if policy not in AI_CRAWLER_POLICIES:
            # A typo in a crawler preference must not stop the site from starting; fall back to the default.
            logging.getLogger(__name__).warning("Ignoring unknown EXCHANGE_AI_CRAWLERS value; using 'allow'")
            policy = "allow"
        return cls(
            origin, indexable, env.get("EXCHANGE_GOOGLE_SITE_VERIFICATION", "").strip(), policy,
            valid_indexnow_key(env.get("INDEXNOW_KEY", "").strip()),
        )


def structured_data(value: dict) -> str:
    payload = json.dumps(value, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="application/ld+json">{payload}</script>'


def metadata(
    settings: SeoSettings,
    title: str,
    description: str,
    path: str,
    article: Article | None = None,
    *,
    robots: str | None = None,
    canonical_path: str | None = None,
) -> str:
    url = settings.origin + (canonical_path or path)
    image = settings.origin + (article.image_path if article else "/static/assets/brand/og-image.png")
    img_w, img_h = ("1536", "1024") if article else ("1200", "630")
    img_alt = article.image_alt if article else "UniWay 台灣大學生出國交換選校、免費工具與公開數據平台"
    robots_content = (robots or "index, follow, max-image-preview:large") if settings.indexable else "noindex, nofollow"
    tags = [f'<meta name="description" content="{escape(description)}">',
            f'<link rel="canonical" href="{escape(url)}">',
            f'<meta name="robots" content="{escape(robots_content)}">']
    for prop, value in (("og:type", "article" if article else "website"), ("og:site_name", "UniWay"), ("og:locale", "zh_TW"),
                        ("og:title", title), ("og:description", description), ("og:url", url),
                        ("og:image", image), ("og:image:width", img_w), ("og:image:height", img_h), ("og:image:alt", img_alt)):
        tags.append(f'<meta property="{prop}" content="{escape(value)}">')
    for name, value in (("twitter:card", "summary_large_image"), ("twitter:title", title),
                        ("twitter:description", description), ("twitter:image", image)):
        tags.append(f'<meta name="{name}" content="{escape(value)}">')
    if article:
        for prop, value in (("article:published_time", article.published.isoformat()),
                            ("article:modified_time", article.modified.isoformat())):
            tags.append(f'<meta property="{prop}" content="{value}">')
    if path == "/" and settings.verification:
        tags.append(f'<meta name="google-site-verification" content="{escape(settings.verification)}">')
    return "\n".join(tags) + analytics_markup()


def robots_txt(settings: SeoSettings) -> str:
    if not settings.indexable:
        return "User-agent: *\nDisallow: /\n"
    private = "".join(f"Disallow: {path}\n" for path in PRIVATE_PATHS)
    rules = "User-agent: *\n" + private
    # Spell out the stance toward AI crawlers so it is a decision, not an accident of the "*" group.
    rules += "\n" + "".join(f"User-agent: {bot}\n" for bot in AI_SEARCH_CRAWLERS) + "Allow: /\n" + private
    if settings.ai_crawlers == "search-only":
        rules += "\n" + "".join(f"User-agent: {bot}\n" for bot in AI_TRAINING_CRAWLERS) + "Disallow: /\n"
    else:
        rules += "\n" + "".join(f"User-agent: {bot}\n" for bot in AI_TRAINING_CRAWLERS) + "Allow: /\n" + private
    return rules + f"\nSitemap: {settings.origin}/sitemap.xml\n"


def organization(settings: SeoSettings) -> dict:
    return organization_entity(settings.origin)


def collection_page_schema(
    settings: SeoSettings,
    path: str,
    name: str,
    description: str,
    *,
    modified: str | None = None,
    speakable_selectors: Sequence[str] | None = None,
) -> str:
    url = settings.origin + path
    payload: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": url + "#webpage",
        "url": url,
        "name": name,
        "description": description,
        "inLanguage": "zh-Hant",
        "publisher": organization(settings),
    }
    if modified:
        payload["dateModified"] = modified
    if speakable_selectors:
        payload["speakable"] = {
            "@type": "SpeakableSpecification",
            "cssSelector": list(speakable_selectors),
        }
    return structured_data(payload)


STATIC_ASSETS_DIR = Path(__file__).resolve().parent / "static"


def build_homepage_bundle(template: str, settings: SeoSettings) -> tuple[str, str]:
    """Return (slim_ssr_home_html, deferred_app_shell_panels_html).

    Serves the exact same slim, indexable SSR HTML to both visitors and crawlers
    (zero cloaking): removes SSR loading-screen boilerplate text, keeps
    #home-landing visible without JS, extracts hidden interactive app workbench
    DOM into /static/app-shell-panels.html (hydrated on boot), and consolidates
    37 deferred first-party scripts into 3 versioned bundles (43 -> 9 scripts).
    The list of all Taiwan universities lives on /schools, which the home page
    links to; it is not repeated here.
    """
    graph = {"@context": "https://schema.org", "@graph": [
        organization(settings),
        {"@type": "WebSite", "@id": settings.origin + "/#website", "name": "UniWay", "url": settings.origin + "/",
         "description": HOME_DESCRIPTION, "inLanguage": "zh-Hant", "publisher": {"@id": settings.origin + "/#organization"}}]}
    seo_head = metadata(settings, HOME_TITLE, HOME_DESCRIPTION, "/") + structured_data(graph)

    # Graceful fallback for minimal synthetic templates in unit tests.
    if '<section id="home-landing"' not in template or '<!-- 08. Final Conversion Banner -->' not in template:
        return template.replace("<!-- seo-head -->", seo_head), ""

    html_doc = template
    # 1. Clean SSR loading-screen text (mascot.js populates copy dynamically when JS executes).
    html_doc = html_doc.replace(
        '<p class="boot-splash-title">正在載入中<span class="boot-splash-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span></p>',
        '<p class="boot-splash-title"></p>',
        1,
    )
    html_doc = html_doc.replace(
        '<p class="boot-splash-hint" aria-hidden="true">伺服器剛醒來，需要多一點時間，再等一下就好。</p>',
        '<p class="boot-splash-hint" aria-hidden="true"></p>',
        1,
    )
    html_doc = html_doc.replace(
        '<p class="boot-splash-hint-more" aria-hidden="true">已經等了一陣子；如果超過一分鐘還沒好，請重新整理頁面。</p>',
        '<p class="boot-splash-hint-more" aria-hidden="true"></p>',
        1,
    )

    # 1B. Consolidate 47 render-blocking stylesheets (+3 @import) into 4 core CSS bundles
    # plus 4 deferred non-blocking bundles (exact cascade order preserved via <head> anchor IDs).
    first_css = html_doc.find('<link rel="stylesheet" href="/static/styles.css')
    nav_css_match = re.search(r'<link rel="stylesheet" href="(/static/site-nav\.css\?v=[^"]+)"\s*/?>', html_doc)
    css_bundle_names = (
        "home-base.bundle.css",
        "home-core.bundle.css",
        "home-tail.bundle.css",
        "home-views-1.bundle.css",
        "home-views-2.bundle.css",
        "home-views-3.bundle.css",
        "home-fonts.bundle.css",
    )
    if (
        first_css != -1
        and nav_css_match
        and first_css < nav_css_match.end()
        and all((STATIC_ASSETS_DIR / name).exists() for name in css_bundle_names)
    ):
        noscript_match = re.search(r"<noscript><style>.*?</style></noscript>", html_doc[first_css:nav_css_match.end()], flags=re.S)
        noscript_block = f"\n    {noscript_match.group(0)}" if noscript_match else ""
        core_links = (
            '<link id="uniway-css-base" rel="stylesheet" href="/static/home-base.bundle.css?v=20261231-cwv-1" />\n'
            '    <link id="uniway-css-core" rel="stylesheet" href="/static/home-core.bundle.css?v=20270101-delete-1" />\n'
            '    <link id="uniway-css-tail" rel="stylesheet" href="/static/home-tail.bundle.css?v=20261231-cwv-1" />\n'
            f'    <link id="uniway-css-nav" rel="stylesheet" href="{nav_css_match.group(1)}" />'
            f"{noscript_block}"
        )
        html_doc = html_doc[:first_css] + core_links + html_doc[nav_css_match.end():]
        seo_head += (
            '\n<meta name="uniway-css-views-1" content="/static/home-views-1.bundle.css?v=20261231-cwv-1">'
            '\n<meta name="uniway-css-views-2" content="/static/home-views-2.bundle.css?v=20261231-cwv-1">'
            '\n<meta name="uniway-css-views-3" content="/static/home-views-3.bundle.css?v=20270101-delete-1">'
            '\n<meta name="uniway-css-fonts" content="/static/home-fonts.bundle.css?v=20261231-cwv-1">'
        )

    # 1C. Eliminate synchronous parser-blocking mascot.js on GET / (executes first in defer order).
    html_doc = re.sub(
        r'<script src="(/static/mascot\.js\?v=[^"]+)"></script>',
        r'<script src="\1" defer></script>',
        html_doc,
        count=1,
    )

    # The 指南 menu shows the newest articles, so it is filled in here and not kept in the template.
    html_doc = html_doc.replace(LATEST_GUIDES_MARKER, latest_guides_html(), 1)

    # 2. Ensure initial SSR renders #home-landing cleanly (even before JS or with JS off).
    html_doc = html_doc.replace(
        '<body class="global-home-mode unified-shell">',
        '<body class="public-exploration-mode unified-shell">',
        1,
    )
    html_doc = html_doc.replace(
        '<section id="home-landing" class="page-section pr-home" data-university-page="home" aria-labelledby="home-landing-title" hidden>',
        '<section id="home-landing" class="page-section pr-home" data-university-page="home" aria-labelledby="home-landing-title">',
        1,
    )

    # 3. Extract heavy hidden interactive workbench panels into /static/app-shell-panels.html.
    deferred_slots: list[str] = []

    onboarding_open = '<section id="school-onboarding" class="school-onboarding" role="dialog" aria-modal="true" aria-labelledby="onboarding-title" hidden>'
    auth_marker = '<section id="auth-dialog"'
    app_shell_marker = '<div class="app-shell">'
    onb_start = html_doc.find(onboarding_open)
    auth_start = html_doc.find(auth_marker)
    app_shell_start = html_doc.find(app_shell_marker)
    if onb_start != -1 and auth_start != -1 and app_shell_start != -1 and onb_start < auth_start < app_shell_start:
        onb_close = html_doc.rfind("</section>", onb_start, auth_start)
        if onb_close != -1:
            onb_inner = html_doc[onb_start + len(onboarding_open):onb_close]
            body_dialogs = html_doc[auth_start:app_shell_start]
            deferred_slots.append(f'<div data-shell-slot="school-onboarding-fallback">{onb_inner}</div>')
            deferred_slots.append(f'<div data-shell-slot="body-dialogs">{body_dialogs}</div>')
            html_doc = (
                html_doc[:onb_start]
                + '<section id="school-onboarding" class="school-onboarding" hidden></section>\n\n    '
                + html_doc[app_shell_start:]
            )

    guide_marker = '<section id="guide" class="page-section pr-guide"'
    detail_marker = '<section id="school-detail-view" class="school-detail-view pr-detail"'
    main_close_marker = '</main>'
    guide_start = html_doc.find(guide_marker)
    detail_start = html_doc.find(detail_marker)
    main_close = html_doc.find(main_close_marker, detail_start) if detail_start != -1 else -1
    if guide_start != -1 and detail_start != -1 and main_close != -1:
        dashboard_close = html_doc.rfind("</div>", guide_start, detail_start)
        if dashboard_close != -1:
            dashboard_sections = html_doc[guide_start:dashboard_close]
            main_after_dashboard = html_doc[detail_start:main_close]
            deferred_slots.append(f'<div data-shell-slot="dashboard-sections">{dashboard_sections}</div>')
            deferred_slots.append(f'<div data-shell-slot="main-after-dashboard">{main_after_dashboard}</div>')
            html_doc = (
                html_doc[:guide_start]
                + "        </div>\n      "
                + html_doc[main_close:]
            )

    # 4. Consolidate initial deferred scripts into 5 core scripts (mascot + lucide + 3 minified bundles)
    # and move secondary-view / modal / decorative scripts to CSP-safe on-demand <meta> loaders.
    lucide_marker = '<script src="/static/vendor/lucide/0.468.0/lucide.min.js" defer></script>'
    body_close_marker = '</body>'
    lucide_start = html_doc.find(lucide_marker)
    body_close = html_doc.rfind(body_close_marker)
    if lucide_start != -1 and body_close != -1 and lucide_start < body_close:
        tail_chunk = html_doc[lucide_start:body_close]
        tail_dialogs = "".join(re.findall(r"<dialog\b[^>]*>.*?</dialog>", tail_chunk, flags=re.S))
        if tail_dialogs:
            deferred_slots.append(f'<div data-shell-slot="body-tail-dialogs">{tail_dialogs}</div>')
        picker_match = re.search(r'<script src="(/static/react-aria-school-picker\.js[^"]*)" defer></script>', tail_chunk)
        app_match = re.search(r'<script src="/static/app\.js[^"]*" defer></script>', tail_chunk)
        motion_match = re.search(r'<script src="(/static/home-motion\.js[^"]*)" defer></script>', tail_chunk)
        aerie_match = re.search(r'<script src="(/static/login-aerie\.js[^"]*)" defer></script>', tail_chunk)
        if (
            picker_match
            and app_match
            and motion_match
            and (STATIC_ASSETS_DIR / "home-pre-app.bundle.js").exists()
            and (STATIC_ASSETS_DIR / "bundles" / "app.js").exists()
            and (STATIC_ASSETS_DIR / "home-post-home.bundle.js").exists()
            and (STATIC_ASSETS_DIR / "home-post-views.bundle.js").exists()
        ):
            parts = [
                lucide_marker,
                '<script src="/static/home-pre-app.bundle.js?v=20270101-delete-1" defer></script>',
                '<script src="/static/bundles/app.js?v=20261231-olds-3" defer></script>',
                '<script src="/static/home-post-home.bundle.js?v=20261231-cwv-1" defer></script>',
            ]
            seo_head += (
                f'\n<meta name="uniway-lazy-js-picker" content="{picker_match.group(1)}">'
                '\n<meta name="uniway-lazy-js-views" content="/static/home-post-views.bundle.js?v=20261231-cwv-1">'
                f'\n<meta name="uniway-lazy-js-motion" content="{motion_match.group(1)}">'
                '\n<meta name="uniway-lazy-js-cobe" content="/static/vendor/cobe/0.6.4/cobe.min.js">'
            )
            if aerie_match:
                seo_head += f'\n<meta name="uniway-lazy-js-aerie" content="{aerie_match.group(1)}">'
            consolidated_scripts = "\n    ".join(parts)
            html_doc = html_doc[:lucide_start] + consolidated_scripts + "\n  " + html_doc[body_close:]

    panels_html = "\n".join(deferred_slots)
    if panels_html:
        panels_ver = hashlib.sha256(panels_html.encode("utf-8")).hexdigest()[:12]
        seo_head += f'\n<meta name="uniway-shell-panels" content="/static/app-shell-panels.html?v={panels_ver}">'

    # Strip redundant indentation whitespace from slim SSR HTML (no <pre>/<textarea> in slim home)
    # to keep initial document payload compact (<80 KB) without altering visible text or attributes.
    slim_html = re.sub(r"\r?\n[ \t]+", "\n", html_doc.replace("<!-- seo-head -->", seo_head, 1))
    return slim_html, panels_html


def homepage_html(template: str, settings: SeoSettings) -> str:
    return build_homepage_bundle(template, settings)[0]


def one_line(value: str) -> str:
    return " ".join(value.split())


def _partition_guide_slugs() -> tuple[list[str], list[str]]:
    """Order core exchange guides ahead of exam and AI language practice guides."""
    core_priority = [slug for slug in CORE_EXCHANGE_PRIORITY_SLUGS if slug in ARTICLES]
    seen = set(core_priority)
    core_rest = [
        slug for slug in ARTICLES
        if slug not in seen and not is_noindex_guide(slug)
    ]
    secondary = [
        slug for slug in ARTICLES
        if slug not in seen and is_noindex_guide(slug)
    ]
    return core_priority + core_rest, secondary


def _compact_llms_bullet(line: str, max_desc_chars: int = 64) -> str:
    """Keep /llms.txt bullet descriptions crisp without altering labels or URLs."""
    if not line.startswith("- [") or "): " not in line:
        return line
    prefix, desc = line.split("): ", 1)
    return f"{prefix}): {short_text(desc, max_desc_chars)}"


def _reorder_tools_and_data_llms(origin: str, *, concise: bool = False) -> list[str]:
    """Place 年度公開交換數據 and 交換學生免費工具 cleanly near the top of /llms.txt."""
    raw = append_tools_and_data_llms(origin)
    if concise:
        raw = [_compact_llms_bullet(line) for line in raw]
    data_idx = next((i for i, line in enumerate(raw) if line == "## 年度公開交換數據"), None)
    if data_idx is None:
        return raw
    tools_section = raw[:data_idx]
    data_section = raw[data_idx:]
    if data_section and data_section[0] != "":
        data_section = ["", *data_section]
    return [*data_section, *tools_section]


def llms_txt(settings: SeoSettings, universities: Sequence[UniversityProfile], *, full: bool = False) -> str:
    """Plain-text map of the public pages for AI assistants; built from the same registries as the sitemap."""
    o = settings.origin
    core_guides, _secondary_guides = _partition_guide_slugs()
    featured_slugs = list(dict.fromkeys([
        *(slug for slug in CORE_EXCHANGE_PRIORITY_SLUGS if slug in ARTICLES),
        *(slug for slug in sorted(REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS) if slug in ARTICLES),
    ]))
    lines = ["# UniWay", "",
             f"> {ORGANIZATION_DESCRIPTION}整理全台 {len(universities)} 所大學的交換學生申請規定與海外合作校資訊，內容為繁體中文，公開頁面免登入。", "",
             "引用本站內容時請注意：", "",
             "- 合作關係不等於當期開放申請。每個合作校頁分開標示「名單列載」「合作協議參考」「待確認」「零名額」等狀態，請依原狀態轉述，不要推論成可申請。",
             "- 頁面上的資料擷取時間是系統抓取時間，不代表資格、名額或期限已完成人工查核。",
             "- 資格、名額、期限與文件請以母校國際處及合作校最新官方公告為準；各頁附官方來源連結，建議一併引用。",
             f"- 資料來源與更正方式見 [資料編輯與更正政策]({o}/editorial-policy)。", "",
             "## 台灣交換公開統計速查與唯讀 API", "",
             f"- 全台資料庫收錄規模（2026-12-31 快照，即時數據見 `{o}/api/public/stats/overview`）：{len(universities)} 所台灣公私立大學（44 所國立、36 所私立）、逾 11,350 筆母校×合作校方案頁、5,295 所不重複海外大學、117 個國家／地區。",
             f"- 熱門語言檢定達標涵蓋校數（來源：[語言門檻公開調查]({o}/data/language-requirements)）：TOEIC 550 分 1,649 校（40 母校）／750 分 2,042 校（57 母校）／800 分 2,479 校（62 母校）／860 分 2,486 校（62 母校）；IELTS 6.0 3,349 校（71 母校）／6.5 3,577 校（71 母校）／7.0 3,599 校（71 母校）；TOEFL iBT 72 分 2,328 校（67 母校）／79–80 分 2,861 校（68 母校）。",
             f"- 校內申請截止高峰（來源：[80 校截止日總表]({o}/data/deadlines)）：1–3 月為台灣主要校內甄選截止潮（43 校／53.8%，含 1 月 14 校、2 月 8 校、3 月 21 校；跨梯次 10–12 月另涵蓋 54 校）。",
             f"- 公開唯讀 JSON API（免金鑰、OpenAPI 3.1）：規格 `{o}/api/public/openapi.json`；端點含 `{o}/api/public/stats/overview`、`{o}/api/public/schools`、`{o}/api/public/partners/filter`、`{o}/api/public/partners/reverse-lookup`、`{o}/api/public/deadlines`。",
             "- 開源 Claude MCP Server：儲存庫內 `integrations/uniway-mcp/`（支援 `get_exchange_overview`、`search_schools`、`filter_partners`、`reverse_lookup_partner`、`get_school_deadlines`）。", "",
             "## 主要頁面", "",
             f"- [首頁]({o}/): 互動式選校與申請規劃工具",
             f"- [年度公開數據]({o}/data): 全台 {len(universities)} 所大學交換資源規模與校內截止日總表",
             f"- [交換免費工具]({o}/tools): 免登入換算 ECTS 學分、GPA、語言檢定、預算與申請倒推時程",
             f"- [學校總覽]({o}/schools): 全部支援的母校，各校頁面列出合作校、方案狀態與官方來源",
             f"- [跨校外國大學]({o}/partners): 同一所外國大學在全台各校的合作與門檻整理",
             f"- [國家專區]({o}/destinations): 依目的地比較語言、學期、預算與官方規劃資料",
             f"- [交換指南]({o}/guides): 資格、費用、補助與文件準備的來源導向指南"]
    lines += _reorder_tools_and_data_llms(o, concise=not full)
    lines += ["", "## 核心交換申請、費用與補助指南", ""]
    if full:
        lines += [f"- [{one_line(ARTICLES[slug].title)}]({o}/guides/{slug}): {one_line(ARTICLES[slug].description)}" for slug in core_guides]
    else:
        lines += [f"- [{one_line(ARTICLES[slug].title)}]({o}/guides/{slug})" for slug in featured_slugs]
        remaining_count = max(0, len(core_guides) - len(featured_slugs))
        if remaining_count:
            lines.append(f"- [其餘 {remaining_count} 篇台灣母校與海外合作校實戰指南完整清單（含全校官方來源）]({o}/llms-full.txt)")
    lines += ["", "## 熱門跨校外國合作大學精選", ""]
    lines += [f"- [{label}]({o}{path})" for path, label in FEATURED_CROSS_SCHOOL_PARTNERS_LLMS]
    lines += ["", "## 國家專區", ""]
    lines += [f"- [{data['name']}交換學生指南]({o}/destinations/{slug})" for slug, data in COUNTRIES.items()]
    lines += ["", "## 母校交換指南", ""]
    if full:
        lines += ["以下摘要取自各校頁的整理紀錄。年度、截止日與開放狀態只適用於該紀錄的範圍。引用前請到母校頁核對最新來源。", ""]
        coverage_labels = {
            "full": "收錄較完整的母校申請與合作校資料，細項依校方公告確認。",
            "basic": "提供母校公開來源與基本交換資料，細項依校方公告確認。",
            "pending": "母校資料待補，請查指定的校方來源。",
        }
        for u in universities:
            first_note = re.split(r"[。；]", one_line(u.coverage_note), maxsplit=1)[0]
            note = first_note + "。" if 0 < len(first_note) <= 160 else coverage_labels[u.support_level]
            lines.append(f"- [{u.school_name}（{u.english_name}）]({o}/schools/{u.id})：{note} [校方來源]({u.official_url})")
        lines += ["", "## 交換準備重點", ""]
        for slug in ("exchange-application", "exchange-eligibility", "exchange-budget", "exchange-study-plan"):
            article = ARTICLES[slug]
            lines.extend([f"### [{one_line(article.title)}]({o}/guides/{slug})", "", one_line(article.description), ""])
            lines.extend(f"- {one_line(point)}" for point in article.summary)
            lines.append("")
    else:
        lines += [f"- [{u.school_name}（{u.english_name}）]({o}/schools/{u.id})" for u in universities]
    lines += ["", "## Optional", "",
              f"- [Sitemap]({o}/sitemap.xml): 僅收錄核心交換指南、80 所母校專頁、國家專區、工具數據與具跨校比較價值的精銳海外合作校頁",
              f"- 公開唯讀 OpenAPI 3.1 規格（供 ChatGPT Actions 匯入）：`{o}/api/public/openapi.json`",
              "- 開源 Claude MCP Server 套件：儲存庫內 `integrations/uniway-mcp/`（支援 `search_schools`、`filter_partners`、`reverse_lookup_partner`、`get_school_deadlines`、`get_exchange_overview`）"]
    if not full:
        lines.append(f"- [母校與交換指南完整擴充清單]({o}/llms-full.txt)")
    lines.append("")
    return "\n".join(lines)


def partner_id(partner: PartnerUniversity) -> str:
    # Country and institution identity keep campuses distinct; rows for multiple programmes share one page.
    identity = f"{partner.country or ''}|{school_identity_key(partner.school_name)}"
    return hashlib.sha256(identity.encode()).hexdigest()[:20]


def partner_path(university: UniversityProfile, partner: PartnerUniversity) -> str:
    return f"/schools/{university.id}/partners/{partner_id(partner)}"


def group_partners(partners: Sequence[PartnerUniversity]) -> dict[str, list[PartnerUniversity]]:
    result: dict[str, list[PartnerUniversity]] = {}
    for partner in partners:
        result.setdefault(partner_id(partner), []).append(partner)
    return result


def source_link(url: str | None, label: str) -> str:
    try:
        parsed = urlsplit(url or "")
        safe = parsed.scheme in {"https", "http"} and parsed.hostname and not parsed.username and not parsed.password
    except ValueError:
        safe = False
    return f'<a href="{escape(url or "")}" rel="noopener noreferrer" data-official-source>{escape(label)}</a>' if safe else escape(label + "（連結待確認）")


def application_link(
    university: UniversityProfile,
    partner: PartnerUniversity | None = None,
    *,
    tab: str | None = None,
) -> str:
    """Build a fragment-only deep link into the interactive app so crawlers never discover ?home= URLs."""
    home_param = urlencode({"home": university.school_name})
    if partner is None:
        return f"/#partners&{home_param}"
    fragment = "school=" + quote(partner.school_name, safe="")
    if tab:
        fragment += "&tab=" + quote(tab, safe="")
    return f"/#{fragment}&{home_param}"


def display_time(value: datetime) -> str:
    return value.astimezone(ZoneInfo("Asia/Taipei")).strftime("%Y/%m/%d %H:%M（臺灣時間）")


def source_notice(source: CatalogueSourceStatus | None) -> str:
    if source is None:
        return ""
    checked = display_time(source.last_success_at) if source.last_success_at else "尚無成功擷取紀錄"
    return f'<aside class="notice">合作校資料擷取時間：{escape(checked)}。這是來源擷取時間，不代表本期名額或資格已完成查核。</aside>'


def partner_page_schema(
    settings: SeoSettings, path: str, description: str, name: str, website: str | None,
    *, alternate_name: str | None = None, modified: str | None = None,
    speakable_selectors: Sequence[str] | None = None,
) -> str:
    url = settings.origin + path
    school = {"@type": "CollegeOrUniversity", "name": name}
    if alternate_name and alternate_name != name:
        school["alternateName"] = alternate_name
    if website and website.startswith(("https://", "http://")):
        school["url"] = website
    result: dict[str, Any] = {
        "@context": "https://schema.org", "@type": "WebPage", "@id": url + "#webpage",
        "url": url, "inLanguage": "zh-Hant", "description": f"{description} {NOTICE}",
        "mainEntity": school,
        "publisher": organization(settings),
    }
    if modified:
        result["dateModified"] = modified
    if speakable_selectors:
        result["speakable"] = {
            "@type": "SpeakableSpecification",
            "cssSelector": list(speakable_selectors),
        }
    return structured_data(result)


def geo_faq_schema(settings: SeoSettings, path: str, faqs: Sequence[tuple[str, str]]) -> str:
    if not faqs:
        return ""
    return structured_data({
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "@id": settings.origin + path + "#faq",
        "inLanguage": "zh-Hant",
        "mainEntity": [
            {
                "@type": "Question",
                "name": question,
                "acceptedAnswer": {"@type": "Answer", "text": answer},
            }
            for question, answer in faqs
        ],
    })


def render_geo_faq_section(faqs: Sequence[tuple[str, str]]) -> str:
    if not faqs:
        return ""
    items = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in faqs
    )
    return f'<section id="faq"><h2>常見問題</h2>{items}</section>'


def page(settings: SeoSettings, title: str, description: str, path: str, body: str,
         breadcrumbs: list[tuple[str, str]], *, article: Article | None = None, extra_head: str = "",
         robots: str | None = None, canonical_path: str | None = None,
         nofollow_breadcrumbs: AbstractSet[str] | None = None) -> HTMLResponse:
    def _crumb_rel(target: str) -> str:
        return ' rel="nofollow"' if nofollow_breadcrumbs and target in nofollow_breadcrumbs else ""

    navigation = '<ol>' + ''.join(
        f'<li><span aria-current="page">{escape(name)}</span></li>' if i == len(breadcrumbs) - 1
        else f'<li><a href="{escape(p)}"{_crumb_rel(p)}>{escape(name)}</a></li>'
        for i, (name, p) in enumerate(breadcrumbs)) + '</ol>'
    schema = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": name, "item": settings.origin + p}
        for i, (name, p) in enumerate(breadcrumbs, 1)]}
    article_head = ""
    if article:
        article_head = structured_data(article_schema(article, settings.origin))
        article_head += structured_data(faq_schema(article, settings.origin))
    if path == "/guides" or article:
        article_head += '<link rel="stylesheet" href="/static/seo-articles.css?v=20261230-sky-1">'
    if extra_head:
        article_head += extra_head
    select_assets = (
        '<link rel="stylesheet" href="/static/glide-select.css?v=20261210-cwv-1">'
        '<script src="/static/application-path-select.js?v=20261231-cwv-1" defer></script>'
        if '<select' in body else ''
    )
    html = f'''<!doctype html><html lang="zh-Hant" data-theme="light"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)}</title>
{metadata(settings, title, description, path, article, robots=robots, canonical_path=canonical_path)}{structured_data(schema)}
<link rel="icon" href="/favicon.ico"><link rel="stylesheet" href="/static/brand-tokens.css?v=20261029-midnight-1">
<link rel="stylesheet" href="/static/typography.css?v=20261210-cwv-1">
<link rel="stylesheet" href="/static/seo.css?v=20261229-tidy-1">{article_head}
<link rel="stylesheet" href="/static/midnight-theme.css?v=20261230-docs-1">
{select_assets}
<link rel="stylesheet" href="/static/site-nav.css?v=20261231-fold-1">
<script src="/static/reading-theme.js?v=20261229-tidy-1"></script><script src="/static/site-nav.js?v=20261230-sky-1" defer></script><script src="/static/public-page-telemetry.js?v=20261231-telemetry-1" defer></script></head>
<body class="reading-shell"><a class="skip" href="#content">跳到內容</a>{reading_header(path)}
<main id="content"><nav class="breadcrumbs" aria-label="麵包屑">{navigation}</nav>{body}
<aside class="notice">{NOTICE}</aside></main><footer class="reading-footer"><a href="/#home">返回 UniWay 首頁</a>
<a href="/guides">交換指南</a><a href="/schools">學校指南</a><a href="/partners">跨校外國大學</a><a href="/tools">交換免費工具</a><a href="/data">年度公開數據</a><a href="/editorial-policy">資料編輯政策</a><a href="/privacy">隱私權政策</a><a href="/terms">使用條款</a></footer></body></html>'''
    return HTMLResponse(html, headers={"Cache-Control": "public, max-age=300, stale-while-revalidate=3600"})


def readable_text(value: str) -> str:
    # Preserve wording and punctuation; separate existing list/sentence boundaries, not inferred facts.
    parts = [p.strip() for p in re.split(r"\n+|(?<=；)|(?<=。)|\s+(?=\d+[.、]\s)", str(value)) if p.strip()]
    return "".join(f'<p>{escape(part)}</p>' for part in parts)


def definition_list(rows) -> str:
    return '<dl>' + "".join(f'<dt>{escape(label)}</dt><dd>{readable_text(str(value))}</dd>'
                          for label, value in rows if value) + '</dl>'


def short_text(value: str | None, limit: int = 100) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def quota_rows(partner: PartnerUniversity) -> list[tuple[str, str | None]]:
    status = {"published": "來源已列載，仍需確認適用年度", "zero": "零名額", "not_published": "未列載／待確認",
              "reference_only": "參考名額", "fee_paying": "自費"}.get(partner.quota_status, "待確認")
    rows = [("來源適用學年度", partner.academic_year or "來源未明確標示，待確認"),
            ("來源申請梯次", partner.application_round or "來源未明確標示，待確認"), ("當期名額確認狀態", status)]
    # Separate only explicit source syntax; do not infer which year the leading number belongs to.
    mixed = re.fullmatch(r"(\d+)\s+(\d{4}\s*[^。；]*暫估[^。；]*)", partner.quota or "")
    if mixed:
        rows += [("來源列載數字（年度與口徑待確認）", mixed[1]),
                 ("來源中的目標梯次暫估（非核定）", mixed[2]),
                 ("名額閱讀提醒", "上述數字的適用範圍尚未釐清，不可相加或視為目前可申請名額；請向母校確認。")]
    else:
        rows.append(("來源列載名額（請連同狀態閱讀）", partner.quota or "未列載／待確認"))
    return rows


FIELD_SECTIONS = (
    ("申請資格與語言", ("colleges", "degree_levels", "eligibility", "language_requirement", "language_review_note", "partner_application_prerequisite")),
    ("研修期間與申請期限", ("study_period", "application_deadline", "nomination_deadline", "partner_application_deadline", "semester_dates")),
    ("學費與住宿", ("tuition_info", "housing_info")),
    ("申請步驟、文件與課程限制", ("application_info", "course_restrictions")),
)
DETAIL_LABELS = {"application_documents": "申請文件", "required_documents": "申請文件", "application_process": "申請程序",
                 "living_costs": "生活費", "living_cost": "生活費", "visa": "簽證", "visa_residence": "簽證與居留",
                 "insurance": "保險", "housing": "住宿", "tuition_fees": "學費與費用", "courses": "課程", "academic_calendar": "學期日期"}


def _clause_norm(value: str) -> str:
    return re.sub(r"[\s\u00a0\u3000]+", "", value).strip("。；;.,、：:()（）")


def _dedupe_clauses(value: str, seen_norms: list[str]) -> str:
    """Remove repeated lines/clauses already printed earlier on the same partner page while preserving unique text."""
    raw_lines = [line.strip() for line in re.split(r"\n+", str(value)) if line.strip()]
    kept_lines: list[str] = []
    for line in raw_lines:
        line_norm = _clause_norm(line)
        if not line_norm:
            continue
        if len(line_norm) >= 12 and any(line_norm == prev or line_norm in prev for prev in seen_norms):
            continue
        segments = [seg.strip() for seg in re.split(r"(?<=。)|(?<=；)", line) if seg.strip()]
        if len(segments) > 1:
            unique_segs: list[str] = []
            for seg in segments:
                seg_norm = _clause_norm(seg)
                if len(seg_norm) >= 12 and any(seg_norm == prev or seg_norm in prev for prev in seen_norms):
                    continue
                unique_segs.append(seg)
                if len(seg_norm) >= 12:
                    seen_norms.append(seg_norm)
            if unique_segs:
                kept_lines.append("".join(unique_segs))
        else:
            kept_lines.append(line)
            if len(line_norm) >= 12:
                seen_norms.append(line_norm)
    return "\n".join(kept_lines)


def partner_details(partner: PartnerUniversity, section_id: str = "programme", *, application_url: str = "") -> str:
    rows = [("資料狀態", AVAILABILITY[partner.availability_status]), ("狀態說明", partner.availability_note),
            ("母校受理時窗", {"open": "受理中（依來源時窗）", "upcoming": "尚未開始受理", "closed": "已截止"}.get(partner.application_window_status, "待確認"))]
    if partner.checked_at:
        rows.append(("資料查核時間", display_time(partner.checked_at)))
    labels = dict(FIELDS)
    seen_norms: list[str] = []
    for _, val in rows:
        if val:
            norm = _clause_norm(str(val))
            if len(norm) >= 12:
                seen_norms.append(norm)
    q_rows = quota_rows(partner)
    for _, val in q_rows:
        if val:
            norm = _clause_norm(str(val))
            if len(norm) >= 12:
                seen_norms.append(norm)
    details = definition_list(rows) + '<h3>名額與適用年度</h3>' + definition_list(q_rows)
    for heading, fields in FIELD_SECTIONS:
        values: list[tuple[str, str]] = []
        for key in fields:
            raw_val = getattr(partner, key, None)
            if not raw_val:
                continue
            deduped = _dedupe_clauses(str(raw_val), seen_norms)
            if deduped:
                values.append((labels[key], deduped))
        if "application_info" in fields:
            steps = partner.student_summary_zh.application_steps if not partner.application_info else []
            if steps:
                deduped_steps = _dedupe_clauses("\n".join(steps), seen_norms)
                if deduped_steps:
                    values.insert(0, ("合作校名單的申請說明", deduped_steps))
            instructions = definition_list(values) if values else "<p>這筆合作校名單未列出申請步驟，請核對當期申請流程與校方來源。</p>"
            if application_url:
                instructions += f'<p><a href="{escape(application_url)}" rel="nofollow">查看這所學校的申請方式</a></p>'
            details += f'<section><h3>{heading}</h3>{instructions}</section>'
        elif values:
            details += f'<section><h3>{heading}</h3>{definition_list(values)}</section>'
    evidence = "".join(
        f'<li><strong>{escape(labels.get(key, "補充條件"))}</strong>：{EVIDENCE[item.status]}；{escape(item.note or "")} '
        f'{source_link(item.source_url, "查閱來源")} '
        f'{escape(item.academic_year or "")} {escape(item.application_round or "")} '
        f'（查核：{escape(display_time(item.checked_at))}）</li>'
        for key, item in partner.field_evidence.items())
    ref_parts: list[str] = []
    for key, value in partner.reference_data.items():
        if not value:
            continue
        cleaned_ref = _dedupe_clauses(str(value), seen_norms)
        if cleaned_ref:
            ref_parts.append(f'<dt>{escape(key)}</dt><dd>{escape(cleaned_ref)}</dd>')
    references = "".join(ref_parts)
    options, seen = "", set()
    for option in partner.program_options:
        signature = digest(option.model_dump(mode="json"))
        if signature in seen:
            continue
        seen.add(signature)
        values = [(label, getattr(option, key)) for key, label in FIELDS
                  if getattr(option, key, None) and getattr(option, key) != getattr(partner, key, None)]
        if values or option.program_type != partner.program_type or option.source_url != partner.source_url:
            options += '<h3>' + escape(option.program_type) + '：方案差異</h3>'
            options += definition_list(values) if values else '<p>列載條件與上方相同，請另核對此方案來源。</p>'
            options += source_link(option.source_url, "此方案來源")
    additional = ""
    for key, detail in partner.partner_exchange_details.items():
        if not detail.value:
            continue
        cleaned_detail = _dedupe_clauses(detail.value, seen_norms)
        if not cleaned_detail:
            continue
        references_html = " · ".join(source_link(ev.source_url, "官方依據") + ' ' + escape('／'.join(filter(None, [ev.academic_year, ev.application_round]))) for ev in detail.evidence)
        additional += f'<section><h3>{escape(DETAIL_LABELS.get(key, key.replace("_", " ")))}</h3><p class="status">{EVIDENCE[detail.status]} · {escape(detail.reason)}</p>{readable_text(cleaned_detail)}<p>{references_html}</p></section>'
    return f'''<section class="programme" id="{section_id}"><h2>{escape(partner.program_type)}</h2>{details}
<p>{source_link(partner.source_url, "母校合作校／名額資料來源")} · {source_link(partner.website, "合作校官方網站")}</p>
{('<details><summary>欄位查核狀態與來源</summary><ul>' + evidence + '</ul></details>') if evidence else ''}
{('<h3>歷史／參考資料（非本期已確認條件）</h3><dl>' + references + '</dl>') if references else ''}{options}{additional}</section>'''


def _weak_etag(payload: bytes) -> str:
    return f'W/"{hashlib.sha256(payload).hexdigest()[:24]}"'


def _etag_matches(if_none_match: str, etag: str) -> bool:
    stripped = if_none_match.strip()
    if stripped == "*":
        return True
    bare = etag.removeprefix("W/")
    return any(tok.strip() in {etag, bare} for tok in stripped.split(",") if tok.strip())


class _ConditionalCacheRoute(APIRoute):
    def get_route_handler(self) -> Callable:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            response = await original(request)
            if request.method in {"GET", "HEAD"} and response.status_code == 200:
                cc = response.headers.get("cache-control", "")
                if "public" in cc:
                    etag = response.headers.get("etag")
                    body = getattr(response, "body", None)
                    if not etag and isinstance(body, (bytes, bytearray)) and body:
                        etag = _weak_etag(bytes(body))
                        response.headers["ETag"] = etag
                    inm = request.headers.get("if-none-match", "")
                    if etag and inm and _etag_matches(inm, etag):
                        keep = {
                            k: v for k, v in response.headers.items()
                            if k.lower() in {"etag", "cache-control", "vary", "expires", "x-robots-tag"}
                        }
                        return Response(status_code=304, headers=keep)
            return response

        return handler


SITEMAP_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600"
SITEMAP_FRESH_TTL_SECONDS = 300.0
SITEMAP_STALE_TTL_SECONDS = 3600.0
PARTNER_TITLE_MAX_LEN = 65


def build_cross_school_partner_title(
    school_name_zh: str,
    school_name_en: str,
    contracted_home_count: int,
    *,
    max_len: int = PARTNER_TITLE_MAX_LEN,
) -> str:
    """Build a concise, descriptive cross-school partner <title> strictly within max_len chars."""
    zh = " ".join((school_name_zh or "").split())
    en = " ".join((school_name_en or "").split())
    has_distinct_bilingual = bool(zh and en and zh != en and re.search(r"[\u3400-\u9fff]{2,}", zh))
    display = f"{zh}（{en}）" if has_distinct_bilingual else (zh or en)

    compact_suffix = f" 交換門檻與生活費｜全台 {contracted_home_count} 校｜UniWay"
    full_zh_suffix = f" 交換門檻、名額與生活費｜全台 {contracted_home_count} 校整合｜UniWay"
    short_suffix = " 交換門檻與名額｜UniWay"
    minimal_suffix = " 交換指南｜UniWay"

    candidates = [f"{display}{compact_suffix}"]
    if has_distinct_bilingual:
        candidates.append(f"{display}{short_suffix}")
        candidates.append(f"{zh}{full_zh_suffix}")
        candidates.append(f"{zh}{compact_suffix}")
        candidates.append(f"{zh}{short_suffix}")
    else:
        candidates.append(f"{display}{short_suffix}")
        candidates.append(f"{display}{minimal_suffix}")

    for candidate in candidates:
        if len(candidate) <= max_len:
            return candidate

    base_name = zh if has_distinct_bilingual else display
    if len(base_name) + len(minimal_suffix) <= max_len:
        return f"{base_name}{minimal_suffix}"
    budget = max(8, max_len - len(minimal_suffix) - 1)
    return f"{short_text(base_name, budget)}{minimal_suffix}"


PARTNER_CTR_META_OVERRIDES: dict[tuple[str, str], tuple[str, str]] = {
    (
        "lithuania",
        "ism-university-of-management-and-economics",
    ): (
        "立陶宛 ISM 經濟管理學院交換｜清大、北商大、臺北大學門檻與名額｜UniWay",
        "立陶宛 ISM 經濟管理學院交換門檻一覽：清大、北商大、臺北大學共 3 校締約，採 TOEFL iBT 73–79 或 IELTS 5.5–6.0，免繳姊妹校學費。免登入並排比對各母校名額、維爾紐斯生活費、宿舍與英文商管課程摘要，實際資格與規定以各校官方公告為準。",
    ),
    (
        "lithuania",
        "vilnius-university",
    ): (
        "立陶宛維爾紐斯大學交換｜全台 14 校名額、D 類簽證與宿舍預算｜UniWay",
        "立陶宛維爾紐斯大學交換免繳姊妹校學費：整合臺大、清大、陽明交大、成大、師大等 14 所台灣大學名額與語檢門檻（VU 基準 B2／TOEFL 72／IELTS 5.5）。免登入比對立陶宛 D 類簽證財力、85 歐元起宿舍與生活費摘要，實際規定以各校官方公告為準。",
    ),
    (
        "finland",
        "university-of-jyvaeskylae",
    ): (
        "芬蘭于韋斯屈萊大學交換｜全台 3 校名額、居留證與宿舍預算｜UniWay",
        "芬蘭于韋斯屈萊大學（JYU）交換整理：臺師大、陽明交大、中山醫 3 校締約，JYU 免繳官方英檢（建議 B1–B2）並提供 KOAS／Soihtu 雙邊宿舍優先配額。免登入核對芬蘭居留證 600 歐元規費、各母校門檻與 5 個月生活費，實際以各校官方公告為準。",
    ),
    (
        "japan",
        "university-of-tsukuba",
    ): (
        "日本筑波大學交換｜全台 19 校名額、週 8 節簽證課表與宿舍費｜UniWay",
        "日本筑波大學交換跨校對照：整合臺大、中央、師大、輔大、臺北大學等 19 所台灣大學締約名額與語檢門檻，涵蓋特別聽講週 8 節簽證課表、AB／ABC 模組規則與一の矢宿舍費參考。免登入核對校內截止日與修課方向摘要，實際資格與名額以各校官方公告為準。",
    ),
}


def build_cross_school_partner_meta(data: Any) -> tuple[str, str]:
    """Build CTR-optimized <title> (<=65c) and rich <meta description> (118..154c) for a cross-school partner page."""
    override = PARTNER_CTR_META_OVERRIDES.get((data.country_slug, data.institution_slug))
    if override is not None and data.contracted_home_count >= 3:
        return override

    title = build_cross_school_partner_title(
        data.school_name_zh,
        data.school_name_en,
        data.contracted_home_count,
    )
    zh_clean = " ".join((data.school_name_zh or "").split())
    display_clean = " ".join((data.display_title or "").split())
    has_zh = bool(re.search(r"[\u3400-\u9fff]{2,}", zh_clean))
    if len(display_clean) <= 36:
        desc_school = display_clean
    elif has_zh and len(zh_clean) <= 30:
        desc_school = zh_clean
    else:
        desc_school = short_text(display_clean, 32)

    def _homes_phrase(max_names: int) -> str:
        sample = "、".join(a.home_short_name for a in data.contracted_home_schools[:max_names])
        if data.contracted_home_count > max_names:
            return f"{sample}等 {data.contracted_home_count} 所台灣大學"
        return f"{sample}（共 {data.contracted_home_count} 校）"

    candidates = [
        (
            f"免登入查詢{_homes_phrase(4)}赴{data.country_name_zh}{desc_school}交換學生名額、托福／雅思／多益語檢門檻與校內申請截止日，"
            "一次並排對照各母校受理狀態、一學期生活費預算、住宿資訊、修課方向、獎學金與官方來源摘要，實際資格與名額以各校官方公告為準。"
        ),
        (
            f"免登入查詢{_homes_phrase(3)}赴{data.country_name_zh}{desc_school}交換名額、語檢門檻與校內截止日，"
            "一次並排對照各母校受理狀態、一學期生活費預算、住宿資訊、修課方向與官方來源摘要，實際資格與名額以各校官方公告為準。"
        ),
        (
            f"免登入查詢{_homes_phrase(3)}赴{data.country_name_zh}{zh_clean if has_zh else short_text(desc_school, 24)}交換名額、語檢門檻與校內截止日，"
            "一次對照跨校受理狀態、生活費、住宿與修課方向摘要，實際資格與名額以各校官方公告為準。"
        ),
    ]
    for candidate in candidates:
        if len(candidate) <= 154:
            return title, candidate
    return title, short_text(candidates[-1], 152)


_SCHOOL_STATUS_PRIORITY: tuple[tuple[str, str], ...] = (
    ("open", "名單列載"),
    ("agreement_only", "合作協議參考"),
    ("departmental_reference", "院系合作參考"),
    ("reference_only", "歷史／參考資料"),
    ("needs_confirmation", "待確認"),
    ("quota_unconfirmed", "名額待確認"),
    ("fee_paying", "自費研修"),
    ("closed", "已截止"),
    ("zero_quota", "零名額"),
    ("not_open", "未開放"),
)


def _group_primary_status(rows: Sequence[PartnerUniversity]) -> str:
    present = {p.availability_status for p in rows}
    for code, _ in _SCHOOL_STATUS_PRIORITY:
        if code in present:
            return code
    return rows[0].availability_status if rows else "needs_confirmation"


def _summarize_school_status_distribution(
    groups: Mapping[str, list[PartnerUniversity]],
) -> tuple[int, str, str, list[tuple[str, str, int]]]:
    """Return (open_groups, compact_clause, detailed_clause, nonzero_buckets) without zero-count noise."""
    counts: Counter[str] = Counter()
    for rows in groups.values():
        counts[_group_primary_status(rows)] += 1
    open_groups = counts["open"]
    nonzero = [(code, label, counts[code]) for code, label in _SCHOOL_STATUS_PRIORITY if counts[code] > 0]
    if open_groups > 0:
        compact = f"名單列載 {open_groups} 所"
    elif nonzero:
        compact = f"{nonzero[0][1]} {nonzero[0][2]} 所"
    else:
        compact = "依官方最新公告"

    if len(nonzero) == 1:
        _, lbl, cnt = nonzero[0]
        detailed = f"目前均列為{lbl} {cnt} 所"
    elif len(nonzero) >= 2:
        parts = "、".join(f"{lbl} {cnt} 所" for _, lbl, cnt in nonzero[:3])
        suffix = "等" if len(nonzero) > 3 else ""
        detailed = f"依來源狀態包含{parts}{suffix}"
    else:
        detailed = "各校狀態待確認"
    return open_groups, compact, detailed, nonzero


_DESTINATION_FOCUS_CAPSULES: dict[str, str] = {
    "japan": "核對日語或英語門檻與日圓生活費預算",
    "south-korea": "區分韓語或英語開課與宿舍申請時程",
    "germany": "核對英德語門檻、學期費與歐元生活預算",
    "france": "區分高商與公大門檻、押金與房補條件",
    "united-kingdom": "核對英語單科下限與倫敦外省住宿差價",
    "united-states": "備妥英文財力證明、強制醫保與 J-1 簽證",
    "netherlands": "英語開課豐富但須於獲提名後立即搶宿位",
    "czechia": "多校提供英語課程，宿舍親民但簽證審核較長",
}

_DESTINATION_EXTRA_GUIDES: dict[str, tuple[tuple[str, str], ...]] = {
    "japan": (
        ("/guides/japan-exchange-cost", "日本交換學生一學期生活費、宿舍與獎學金試算指南"),
        ("/guides/exchange-housing-checklist", "海外交換宿舍與租屋核對清單（含跨國電匯注意事項）"),
    ),
    "south-korea": (
        ("/guides/korea-exchange-cost", "韓國交換學生一學期生活費、宿舍押金與預算指南"),
        ("/guides/exchange-housing-checklist", "海外交換宿舍與租屋核對清單（含跨國電匯注意事項）"),
    ),
    "germany": (
        ("/guides/germany-exchange-cost", "德國交換學生一學期生活費、學期費與限制提領帳戶指南"),
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 學分與台灣學分換算及最低修課規劃"),
    ),
    "france": (
        ("/guides/france-exchange-caf-housing-aid", "法國交換學生 CAF 房補申請條件、CROUS 宿舍與生活費指南"),
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 學分與台灣學分換算及最低修課規劃"),
    ),
    "united-kingdom": (
        ("/guides/english-taught-exchange-courses", "全英語授課交換選校策略：語檢單科下限與開課檢核"),
        ("/guides/exchange-housing-checklist", "海外交換宿舍與租屋核對清單（含跨國電匯注意事項）"),
    ),
    "united-states": (
        ("/guides/english-taught-exchange-courses", "全英語授課交換選校策略：托福／雅思門檻與開課檢核"),
        ("/guides/exchange-housing-checklist", "海外交換宿舍與租屋核對清單（含跨國電匯注意事項）"),
    ),
    "netherlands": (
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 學分與台灣學分換算及最低修課規劃"),
        ("/guides/exchange-housing-checklist", "海外交換宿舍與租屋核對清單（含跨國電匯注意事項）"),
    ),
    "czechia": (
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 學分與台灣學分換算及最低修課規劃"),
        ("/guides/exchange-housing-checklist", "海外交換宿舍與租屋核對清單（含跨國電匯注意事項）"),
    ),
}


def _resolve_canonical_partner_href(partner: PartnerUniversity) -> str | None:
    """Return clean canonical /partners/{country}/{slug} if resolved (never /inst-* hashes)."""
    cross_path = resolve_partner_cross_school_path(partner)
    return cross_path if cross_path and "/inst-" not in cross_path else None


def _build_school_title(
    u: UniversityProfile,
    partner_count: int,
    *,
    max_len: int = PARTNER_TITLE_MAX_LEN,
) -> str:
    """Build a CTR-oriented /schools/{id} <title> (<=65 chars) matching Taiwan student queries."""
    short_tag = f"（{u.short_name}）" if u.short_name and u.short_name not in u.school_name else ""
    candidates = (
        f"{u.school_name}{short_tag}交換學校名單、語檢門檻與申請條件｜{partner_count} 校｜UniWay",
        f"{u.school_name}交換學校名單、語檢門檻與申請條件｜{partner_count} 校｜UniWay",
        f"{u.school_name}交換學校名單、語檢門檻與申請條件｜UniWay",
        f"{u.school_name}交換學校名單與申請條件｜UniWay",
    )
    for cand in candidates:
        if len(cand) <= max_len:
            return cand
    return short_text(candidates[-1], max_len - 1)


def _build_school_direct_answer(
    u: UniversityProfile,
    partner_count: int,
    country_count: int,
    compact_status: str,
) -> str:
    """Build a concise opening direct-answer capsule so '快速結論：' + text stays within 40..60 chars."""
    prefix_len = len("快速結論：")
    candidates = (
        f"{u.school_name}收錄 {partner_count} 所姊妹校、{country_count} 國（{compact_status}），免登入查語檢與截止日。",
        f"{u.school_name}收錄 {partner_count} 所姊妹校、{country_count} 國（{compact_status}），免登入查條件時程。",
        f"{u.short_name}收錄 {partner_count} 所海外姊妹校、{country_count} 國（{compact_status}），免登入查語檢與截止日。",
        f"{u.school_name}收錄 {partner_count} 所姊妹校、{country_count} 國，免登入查語檢門檻、名額狀態與截止日。",
        f"{u.short_name}收錄 {partner_count} 所姊妹校、{country_count} 國，免登入查語檢門檻與官方截止日。",
    )
    for cand in candidates:
        if 40 <= prefix_len + len(cand) <= 60:
            return cand
    return short_text(candidates[0], 54)


def _build_destination_direct_answer(
    slug: str,
    name: str,
    home_count: int,
    unique_partner_count: int,
) -> str:
    """Build a concise /destinations/{slug} direct-answer capsule ('快速結論：' + text in 40..60 chars)."""
    prefix_len = len("快速結論：")
    focus = _DESTINATION_FOCUS_CAPSULES.get(slug, "核對授課語言、生活費預算與官方簽證來源")
    candidates = (
        f"赴{name}交換涵蓋 {home_count} 所台灣母校、{unique_partner_count} 校可選，重點為{focus}。",
        f"赴{name}交換涵蓋 {home_count} 所母校、{unique_partner_count} 校可選，重點為{focus}。",
        f"赴{name}交換涵蓋 {home_count} 所台灣大學共 {unique_partner_count} 校可選，免登入查語檢門檻、生活費與簽證來源。",
    )
    for cand in candidates:
        if 40 <= prefix_len + len(cand) <= 60:
            return cand
    return short_text(candidates[0], 54)


@dataclass(frozen=True)
class _SitemapSnapshot:
    payload: bytes
    etag: str
    max_lastmod: str | None
    built_at: float


@dataclass(frozen=True)
class _HtmlSnapshot:
    payload: bytes
    etag: str
    built_at: float


@dataclass(frozen=True)
class _SignatureSnapshot:
    sig: tuple[tuple[str, int], ...]
    ncu_boundary: datetime | None
    built_at: float


class _Inflight:
    def __init__(self) -> None:
        self.event = threading.Event()
        self.value: Any = None
        self.error: BaseException | None = None


_SitemapInflight = _Inflight
CATALOGUE_SIG_FRESH_TTL_SECONDS = 60.0
PARTNERS_DIRECTORY_FRESH_TTL_SECONDS = 300.0
PARTNERS_DIRECTORY_STALE_TTL_SECONDS = 3600.0


def xml_response(root_name: str, entries: Sequence[str], lastmods: Mapping[str, str] | None = None) -> Response:
    root = Element(root_name, xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for location in entries:
        item = SubElement(root, "sitemap" if root_name == "sitemapindex" else "url")
        SubElement(item, "loc").text = location
        if lastmods and location in lastmods and lastmods[location]:
            SubElement(item, "lastmod").text = lastmods[location]
    payload = tostring(root, encoding="utf-8", xml_declaration=True)
    return Response(payload, media_type="application/xml",
                    headers={"Cache-Control": SITEMAP_CACHE_CONTROL, "ETag": _weak_etag(payload)})


def create_seo_router(settings: SeoSettings, catalogue: Callable[[UniversityProfile], tuple[list[PartnerUniversity], CatalogueSourceStatus | None]],
                      changes: ContentChanges | None = None,
                      data_dir: Path | None = None) -> APIRouter:
    router = APIRouter(include_in_schema=False, route_class=_ConditionalCacheRoute)
    universities = {item.id: item for item in SUPPORTED_UNIVERSITIES}
    snapshots: dict[str, tuple[float, datetime | None, tuple[int, ...], list[PartnerUniversity], CatalogueSourceStatus | None, dict[str, list[PartnerUniversity]], dict[str, str] | None, int]] = {}
    snapshot_locks = {home_id: threading.Lock() for home_id in universities}
    lastmods: dict[str, str] = {}
    render_cache_lock = threading.Lock()
    sitemap_index_cache: dict[str, Any] = {"sig": None, "payload": b"", "etag": ""}
    pages_sitemap_cache: dict[str, Any] = {"sig": None, "snapshot": None}
    partners_sitemap_state: dict[str, Any] = {
        "snapshot": None,
        "inflight": None,
        "refreshing": False,
    }
    partners_directory_state: dict[str, Any] = {
        "snapshot": None,
        "inflight": None,
        "refreshing": False,
    }
    catalogue_sig_states: dict[bool, dict[str, Any]] = {
        False: {"snapshot": None, "inflight": None, "refreshing": False},
        True: {"snapshot": None, "inflight": None, "refreshing": False},
    }
    llms_cache: dict[tuple[Any, ...], tuple[bytes, str]] = {}
    static_page_cache: dict[tuple[Any, ...], tuple[bytes, str]] = {}
    school_html_cache: dict[tuple[Any, ...], tuple[bytes, str]] = {}
    guide_html_cache: dict[tuple[Any, ...], tuple[bytes, str]] = {}
    directory_html_cache: dict[tuple[Any, ...], tuple[bytes, str]] = {}
    partner_html_cache: dict[tuple[Any, ...], tuple[bytes, str]] = {}
    destination_html_cache: dict[tuple[Any, ...], tuple[bytes, str]] = {}

    def record_changes(hashes: dict[str, str]) -> dict[str, str]:
        if changes is None:
            return {}
        try:
            return changes.observe(hashes)
        except (OSError, sqlite3.Error):
            # A ledger failure must not break public pages or manufacture dates.
            logging.getLogger(__name__).warning("SEO content ledger unavailable; omitting lastmod", exc_info=True)
            return {}

    def catalogue_for(u: UniversityProfile, *, track_changes: bool = False):
        # A crawler visiting hundreds of partner pages must not parse the same
        # source files hundreds of times. Bounded by the supported registry;
        # refresh at most once per minute, including time-sensitive window state.
        with snapshot_locks[u.id]:
            cached = snapshots.get(u.id)
            boundary = ncu_window_cache_boundary()[0] if u.id == "ncu" else None
            if cached and cached[1] == boundary and monotonic() - cached[0] < 60:
                if track_changes and cached[6] is None:
                    hashes = {settings.origin + partner_path(u, rows[0]): digest({"layout": 3, "content": material_content(rows)})
                              for rows in cached[5].values()}
                    for url in hashes:
                        lastmods.pop(url, None)
                    lastmods.update(record_changes(hashes))
                    snapshots[u.id] = (cached[0], cached[1], cached[2], cached[3], cached[4], cached[5], hashes, cached[7])
                return cached[3], cached[4], cached[5]
            partners_raw, source = catalogue(u)
            if not partners_raw:
                raise HTTPException(503, "合作校資料暫不可用，請稍後重試。", headers={"Retry-After": "60"})
            partners = list(partners_raw)
            obj_ids = tuple(id(p) for p in partners)
            if cached is not None and (obj_ids == cached[2] or partners == cached[3]):
                hashes = cached[6]
                if track_changes and hashes is None:
                    hashes = {settings.origin + partner_path(u, rows[0]): digest({"layout": 3, "content": material_content(rows)})
                              for rows in cached[5].values()}
                    for url in hashes:
                        lastmods.pop(url, None)
                    lastmods.update(record_changes(hashes))
                snapshots[u.id] = (monotonic(), boundary, obj_ids, partners, source, cached[5], hashes, cached[7])
                return partners, source, cached[5]
            groups = group_partners(partners)
            hashes: dict[str, str] | None = None
            if track_changes and changes is not None:
                hashes = {settings.origin + partner_path(u, rows[0]): digest({"layout": 3, "content": material_content(rows)})
                          for rows in groups.values()}
                if cached is not None and cached[6] is not None and hashes == cached[6]:
                    version = cached[7]
                else:
                    for url in hashes:
                        lastmods.pop(url, None)
                    lastmods.update(record_changes(hashes))
                    version = (cached[7] + 1) if cached is not None else 1
            else:
                version = (cached[7] + 1) if cached is not None else 1
            snapshots[u.id] = (monotonic(), boundary, obj_ids, partners, source, groups, hashes, version)
            return partners, source, groups

    def _compute_catalogue_signature(*, require_complete: bool = False) -> _SignatureSnapshot:
        ncu_boundary = ncu_window_cache_boundary()[0] if "ncu" in universities else None
        parts: list[tuple[str, int]] = []
        for u in universities.values():
            if u.id == "ncu":
                catalogue_for(u)
            else:
                try:
                    catalogue_for(u)
                except Exception:
                    if require_complete:
                        raise
                    continue
            snap = snapshots.get(u.id)
            parts.append((u.id, snap[7] if snap is not None else 0))
        return _SignatureSnapshot(sig=tuple(parts), ncu_boundary=ncu_boundary, built_at=monotonic())

    def catalogue_signature(
        *,
        require_complete: bool = False,
        allow_stale: bool = False,
    ) -> tuple[tuple[str, int], ...]:
        state = catalogue_sig_states[require_complete]
        ncu_boundary = ncu_window_cache_boundary()[0] if "ncu" in universities else None
        now = monotonic()
        slot: _Inflight | None = None
        leader = False
        with render_cache_lock:
            snap: _SignatureSnapshot | None = state["snapshot"]
            if snap is not None and snap.ncu_boundary == ncu_boundary:
                age = now - snap.built_at
                if age < CATALOGUE_SIG_FRESH_TTL_SECONDS:
                    return snap.sig
            slot = state["inflight"]
            if slot is None:
                slot = _Inflight()
                state["inflight"] = slot
                leader = True
        assert slot is not None
        if not leader:
            slot.event.wait()
            if slot.error is not None:
                raise slot.error
            assert slot.value is not None
            return slot.value.sig
        try:
            built = _compute_catalogue_signature(require_complete=require_complete)
            with render_cache_lock:
                state["snapshot"] = built
            slot.value = built
            return built.sig
        except BaseException as exc:
            slot.error = exc
            raise
        finally:
            with render_cache_lock:
                if state["inflight"] is slot:
                    state["inflight"] = None
            slot.event.set()

    def _cross_school_universities_aligned() -> bool:
        return tuple(universities.keys()) == tuple(u.id for u in _cross_school_partners.SUPPORTED_UNIVERSITIES)

    def cached_pair_loader(u: UniversityProfile) -> tuple[list[PartnerUniversity], CatalogueSourceStatus | None]:
        partners, source, _ = catalogue_for(u)
        return partners, source

    cached_pair_loader.signature = catalogue_signature  # type: ignore[attr-defined]

    def refreshing_pair_loader(u: UniversityProfile) -> tuple[list[PartnerUniversity], CatalogueSourceStatus | None]:
        partners, source, _ = catalogue_for(u)
        return partners, source

    refreshing_pair_loader.signature = (  # type: ignore[attr-defined]
        lambda *, require_complete=False: catalogue_signature(require_complete=require_complete, allow_stale=False)
    )

    def university(home_id: str) -> UniversityProfile:
        if home_id not in universities:
            raise HTTPException(404, "找不到這所母校")
        return universities[home_id]

    @router.api_route("/robots.txt", methods=["GET", "HEAD"])
    def robots():
        return PlainTextResponse(robots_txt(settings), headers={"Cache-Control": "public, max-age=300"})

    if settings.indexable and settings.indexnow_key:
        def indexnow_verification():
            return PlainTextResponse(settings.indexnow_key, headers={"Cache-Control": "public, max-age=300"})

        router.add_api_route(f"/{settings.indexnow_key}.txt", indexnow_verification, methods=["GET", "HEAD"])

    @router.api_route("/llms.txt", methods=["GET", "HEAD"])
    @router.api_route("/llms-full.txt", methods=["GET", "HEAD"])
    def llms(request: Request):
        # Staging and preview builds must not advertise themselves to assistants.
        if not settings.indexable:
            raise HTTPException(404, "找不到頁面")
        is_full = request.url.path.endswith("/llms-full.txt")
        key = (settings.origin, is_full, tuple(universities.keys()), len(ARTICLES))
        with render_cache_lock:
            hit = llms_cache.get(key)
        if hit is None:
            payload = llms_txt(settings, tuple(universities.values()), full=is_full).encode("utf-8")
            etag = _weak_etag(payload)
            with render_cache_lock:
                llms_cache[key] = (payload, etag)
            hit = (payload, etag)
        return Response(
            content=hit[0],
            media_type="text/plain; charset=utf-8",
            headers={"Cache-Control": "public, max-age=300, stale-while-revalidate=3600", "ETag": hit[1]},
        )

    def _cached_html_response(body_bytes: bytes, etag: str) -> HTMLResponse:
        return HTMLResponse(
            content=body_bytes,
            headers={"Cache-Control": "public, max-age=300, stale-while-revalidate=3600", "ETag": etag},
        )

    def _build_partners_directory_snapshot(*, force_refresh: bool = False) -> _HtmlSnapshot:
        loader = refreshing_pair_loader if force_refresh else cached_pair_loader
        directory_data = build_cross_school_partner_directory(catalogue_loader=loader, limit=120, require_complete=True)
        indexable_partner_paths = get_indexable_cross_school_partner_paths(catalogue_loader=loader, require_complete=True)
        indexable_country_paths = get_indexable_cross_school_country_paths(catalogue_loader=loader, require_complete=True)
        body = render_cross_school_partner_directory_body(
            directory_data,
            indexable_partner_paths=indexable_partner_paths,
            indexable_country_paths=indexable_country_paths,
        )
        faqs = build_cross_school_directory_faqs(directory_data)
        title = f"跨校外國合作大學總覽｜整合全台 {len(universities)} 所大學門檻與經驗摘要｜UniWay"
        description = (
            f"免登入查詢 UniWay 跨校外國合作大學總覽，整合全台 {len(universities)} 所大學共 {directory_data.total_partner_count} 所海外姊妹校"
            f"（其中 {directory_data.multi_school_partner_count} 所為多校共同締約），一次並排比對各母校當期名額狀態、語檢門檻、校內申請截止日、生活費預算與住宿摘要，實際規定以各校官方公告為準。"
        )
        resp = page(
            settings,
            title,
            description,
            "/partners",
            body,
            [("首頁", "/"), ("跨校外國大學", "/partners")],
            extra_head=collection_page_schema(settings, "/partners", title, description) + geo_faq_schema(settings, "/partners", faqs),
        )
        return _HtmlSnapshot(payload=resp.body, etag=_weak_etag(resp.body), built_at=monotonic())

    def _spawn_partners_directory_refresh() -> None:
        def _run() -> None:
            try:
                fresh = _build_partners_directory_snapshot(force_refresh=True)
                with render_cache_lock:
                    partners_directory_state["snapshot"] = fresh
            except Exception:
                logging.getLogger(__name__).warning("Background /partners SWR refresh failed", exc_info=True)
            finally:
                with render_cache_lock:
                    partners_directory_state["refreshing"] = False

        threading.Thread(target=_run, name="uw-swr-partners-directory", daemon=True).start()

    def _partners_directory_snapshot() -> _HtmlSnapshot:
        now = monotonic()
        stale_snap: _HtmlSnapshot | None = None
        spawn = False
        slot: _Inflight | None = None
        leader = False
        with render_cache_lock:
            snap: _HtmlSnapshot | None = partners_directory_state["snapshot"]
            if snap is not None:
                age = now - snap.built_at
                if age < PARTNERS_DIRECTORY_FRESH_TTL_SECONDS:
                    return snap
                if age < PARTNERS_DIRECTORY_STALE_TTL_SECONDS:
                    stale_snap = snap
                    if not partners_directory_state["refreshing"]:
                        partners_directory_state["refreshing"] = True
                        spawn = True
            if stale_snap is None:
                slot = partners_directory_state["inflight"]
                if slot is None:
                    slot = _Inflight()
                    partners_directory_state["inflight"] = slot
                    leader = True
        if stale_snap is not None:
            if spawn:
                _spawn_partners_directory_refresh()
            return stale_snap
        assert slot is not None
        if not leader:
            slot.event.wait()
            if slot.error is not None:
                raise slot.error
            assert slot.value is not None
            return slot.value
        try:
            built = _build_partners_directory_snapshot(force_refresh=True)
            with render_cache_lock:
                partners_directory_state["snapshot"] = built
            slot.value = built
            return built
        except BaseException as exc:
            slot.error = exc
            raise
        finally:
            with render_cache_lock:
                if partners_directory_state["inflight"] is slot:
                    partners_directory_state["inflight"] = None
            slot.event.set()

    @router.api_route("/partners", methods=["GET", "HEAD"])
    def partners_directory():
        snap = _partners_directory_snapshot()
        return _cached_html_response(snap.payload, snap.etag)

    @router.api_route("/partners/{country}", methods=["GET", "HEAD"])
    def partners_by_country(country: str):
        c_slug, _c_zh = resolve_country_slug_and_zh(country)
        is_non_canonical_country = country != c_slug
        sig = (settings.origin, settings.indexable, catalogue_signature(require_complete=True), c_slug)
        if not is_non_canonical_country:
            with render_cache_lock:
                hit = directory_html_cache.get(sig)
            if hit is not None:
                return _cached_html_response(hit[0], hit[1])
        directory_data = build_cross_school_partner_directory(
            catalogue_loader=cached_pair_loader,
            country=c_slug,
            limit=200,
            require_complete=True,
        )
        if directory_data.total_partner_count == 0:
            raise HTTPException(404, "找不到這個國家的跨校合作大學")
        c_name = directory_data.selected_country_name_zh or country
        canonical_country_path = f"/partners/{directory_data.selected_country_slug or c_slug}"
        if f"/partners/{country}" != canonical_country_path:
            return RedirectResponse(canonical_country_path, status_code=301)
        indexable_partner_paths = get_indexable_cross_school_partner_paths(
            catalogue_loader=cached_pair_loader,
            require_complete=True,
        )
        indexable_country_paths = get_indexable_cross_school_country_paths(
            catalogue_loader=cached_pair_loader,
            require_complete=True,
        )
        country_indexable = canonical_country_path in indexable_country_paths
        body = render_cross_school_partner_directory_body(
            directory_data,
            indexable_partner_paths=indexable_partner_paths,
            indexable_country_paths=indexable_country_paths,
        )
        faqs = build_cross_school_directory_faqs(directory_data)
        description = (
            f"赴{c_name}交換學生有哪些姊妹校可選？免登入查詢全台 {len(universities)} 所大學赴{c_name}共 {directory_data.total_partner_count} 所海外合作大學"
            f"（其中 {directory_data.multi_school_partner_count} 所為多校共同締約），一次並排比對各母校名額狀態、托福／雅思／多益語檢門檻、校內截止日、生活費與住宿摘要並附官方來源，實際規定以各校公告為準。"
        )
        country_title = f"{c_name}交換學生合作大學｜{directory_data.total_partner_count} 校名額、語檢門檻與生活費｜UniWay"
        if len(country_title) > PARTNER_TITLE_MAX_LEN:
            country_title = f"{c_name}交換學生合作大學｜{directory_data.total_partner_count} 校門檻總覽｜UniWay"
        resp = page(
            settings,
            country_title,
            description,
            canonical_country_path,
            body,
            [("首頁", "/"), ("跨校外國大學", "/partners"), (c_name, canonical_country_path)],
            extra_head=collection_page_schema(settings, canonical_country_path, country_title, description) + geo_faq_schema(settings, canonical_country_path, faqs),
            robots=None if country_indexable else "noindex, follow",
        )
        etag = _weak_etag(resp.body)
        resp.headers["ETag"] = etag
        if not is_non_canonical_country:
            with render_cache_lock:
                if len(directory_html_cache) >= 128:
                    directory_html_cache.pop(next(iter(directory_html_cache)))
                directory_html_cache[sig] = (resp.body, etag)
        return resp

    @router.get("/partners/{country}/{institution}/home-selection")
    def cross_school_home_selection(country: str, institution: str, home: str):
        if home not in universities:
            raise HTTPException(404, "找不到這所母校")
        data = build_cross_school_partner_page_data(
            country=country,
            institution=institution,
            selected_home=home,
            catalogue_loader=cached_pair_loader,
            require_complete=True,
            data_dir=data_dir,
        )
        if data is None:
            raise HTTPException(404, "找不到這所外國合作大學")
        seconds_left = ncu_window_cache_boundary()[1] if home == "ncu" else None
        max_age = min(30, seconds_left) if seconds_left is not None else 30
        return JSONResponse({
            "agreement": data.selected_home_agreement.model_dump(mode="json"),
            "status": data.selected_home_network_status.model_dump(mode="json"),
            "heat": data.selected_home_partner_heat.model_dump(mode="json"),
            "compare_url": data.conversion_hooks.compare_action_url,
            "draft_url": data.conversion_hooks.study_plan_action_url,
        }, headers={"Cache-Control": f"public, max-age={max_age}", "X-Robots-Tag": "noindex"})

    @router.api_route("/partners/{country}/{institution}", methods=["GET", "HEAD"])
    def cross_school_partner_page(
        country: str,
        institution: str,
        home: str | None = Query(default=None),
    ):
        page_sig = (
            settings.origin,
            settings.indexable,
            catalogue_signature(require_complete=True),
            persisted_state_signature(data_dir),
            country,
            institution,
            home or "",
        )
        with render_cache_lock:
            hit = partner_html_cache.get(page_sig)
        if hit is not None:
            return _cached_html_response(hit[0], hit[1])
        data = build_cross_school_partner_page_data(
            country=country,
            institution=institution,
            selected_home=home,
            catalogue_loader=cached_pair_loader,
            require_complete=True,
            data_dir=data_dir,
        )
        if data is None:
            raise HTTPException(404, "找不到這所外國合作大學")
        if f"/partners/{country}/{institution}" != data.canonical_path:
            # Always 301-redirect legacy hashes, inst-* aliases, and merged duplicate slugs
            # to the clean canonical URL without propagating ?home= query parameters.
            return RedirectResponse(data.canonical_path, status_code=301)
        title, description = build_cross_school_partner_meta(data)
        indexable_partner = is_cross_school_partner_indexable(
            country_slug=data.country_slug,
            institution_slug=data.institution_slug,
            catalogue_loader=cached_pair_loader,
            require_complete=True,
        )
        indexable_country_paths = get_indexable_cross_school_country_paths(
            catalogue_loader=cached_pair_loader,
            require_complete=True,
        )
        country_hub_path = f"/partners/{data.country_slug}"
        country_indexable = country_hub_path in indexable_country_paths
        body = render_cross_school_partner_page_body(
            data,
            country_indexable=country_indexable,
        )
        faqs = build_cross_school_partner_faqs(data)
        extra_script = '<script src="/static/partner-page.js?v=20261228-integrity-1" defer></script>'
        resp = page(
            settings,
            title,
            description,
            data.canonical_path,
            body,
            [
                ("首頁", "/"),
                ("跨校外國大學", "/partners"),
                (data.country_name_zh, country_hub_path),
                (data.school_name_zh, data.canonical_path),
            ],
            extra_head=extra_script + partner_page_schema(
                settings, data.canonical_path, description, data.school_name_zh, data.official_website,
                alternate_name=data.school_name_en,
                modified=data.source_record_date.isoformat() if data.source_record_date else None,
            ) + geo_faq_schema(settings, data.canonical_path, faqs),
            robots=None if indexable_partner else "noindex, follow",
            nofollow_breadcrumbs=None if country_indexable else {country_hub_path},
        )
        etag = _weak_etag(resp.body)
        resp.headers["ETag"] = etag
        with render_cache_lock:
            if len(partner_html_cache) >= 512:
                partner_html_cache.pop(next(iter(partner_html_cache)))
            partner_html_cache[page_sig] = (resp.body, etag)
        return resp

    @router.api_route("/schools", methods=["GET", "HEAD"])
    def directory():
        sig = (settings.origin, settings.indexable, tuple(universities.keys()), "__schools_index__")
        with render_cache_lock:
            hit = static_page_cache.get(sig)
        if hit is not None:
            return _cached_html_response(hit[0], hit[1])
        cards = "".join(f'<li><a href="/schools/{u.id}"><strong>{escape(u.school_name)}</strong>'
                        f'<span>{escape(u.english_name)}</span></a><p>{escape(u.coverage_note)}</p></li>' for u in universities.values())
        geo_summary = (
            f"UniWay 整理全台 {len(universities)} 所大學交換合作校名單、名額狀態與語檢門檻，"
            "免登入依母校查詢並附國際處官方來源。"
        )
        highlight_rows = []
        for u in list(universities.values())[:8]:
            card = get_verified_school_window_card(u.id)
            deadline_txt = short_text(card.online_deadline.value_text, 48) if card and card.online_deadline else "請查母校公告"
            checked_txt = card.online_deadline.last_checked_at if card and card.online_deadline else "依官網"
            highlight_rows.append(
                f'<tr><td><a href="/schools/{u.id}"><strong>{escape(u.school_name)}</strong></a></td>'
                f'<td>{escape(deadline_txt)}</td>'
                f'<td>{escape(checked_txt)}</td>'
                f'<td>{source_link(u.official_url, u.short_name + "國際處")}</td></tr>'
            )
        faqs = [
            (
                "UniWay 學校總覽目前收錄多少所台灣大學的交換資訊？",
                f"目前收錄全台 {len(universities)} 所公私立大專校院的出國交換公開資料，涵蓋各校海外合作校名單、名額狀態、語檢門檻與國際處官方來源連結，免登入即可查詢。",
            ),
            (
                "不同台灣大學申請同一間海外姊妹校的門檻會一樣嗎？",
                "不會。每所台灣母校的校內甄選資格、GPA 計算、語檢門檻、名額與截止日都依母校國際處簡章而定；建議先從就讀母校頁面查詢，再透過跨校外國大學頁比對生活費與修課摘要。",
            ),
            (
                "名單顯示「名單列載」或「合作協議參考」代表一定有開放名額嗎？",
                "不代表。合作協議清單與當期實際開放名額不同，各校專頁皆分開標示開放、參考、零名額與待確認狀態，申請前請以各校最新官方公告為準。",
            ),
        ]
        description = (
            f"免費免登入查詢全台 {len(universities)} 所台灣公私立大學出國交換合作校名單、當期名額開放狀態、托福／雅思／多益／日檢語檢門檻、"
            "讀書計畫規定與校內甄選申請截止日，每校均附國際處原始官方簡章連結、跨校比較與免費換算工具，實際資格與名額以各校最新公告為準。"
        )
        body = f'<p class="eyebrow">交換學生・從母校開始</p><h1>全台大學交換學生申請指南｜{len(universities)} 所母校合作學校總覽</h1>'
        body += f'<section class="overview" aria-label="核心結論摘要"><p data-core-conclusion><strong>快速結論：</strong>{escape(geo_summary)}</p></section>'
        body += f'<p class="lead">依就讀大學查看海外合作校、名額狀態與申請條件。目前整理 {len(universities)} 所母校的公開資訊。</p>'
        body += (
            '<section><h2>部分母校校內申請時程與官方來源速覽</h2>'
            '<div class="cs-table-wrap"><table class="cs-agreement-table">'
            '<thead><tr><th>台灣母校</th><th>校內線上報名時程參考</th><th>最近查核日</th><th>官方入口</th></tr></thead>'
            f'<tbody>{"".join(highlight_rows)}</tbody></table></div></section>'
        )
        body += f'<h2>全部 {len(universities)} 所台灣母校交換專頁</h2><ul class="cards">{cards}</ul>'
        body += render_geo_faq_section(faqs)
        body += '<p><a href="/partners">依外國大學跨校比較門檻與經驗</a> · <a href="/destinations">依國家比較交換選項</a> · <a href="/tools">交換免費換算工具</a> · <a href="/data/deadlines">80 校截止日總表</a> · <a href="/guides">交換申請指南</a></p>'
        schools_title = f"全台大學交換學生申請指南｜{len(universities)} 所母校｜UniWay"
        resp = page(
            settings,
            schools_title,
            description,
            "/schools",
            body,
            [("首頁", "/"), ("交換學校指南", "/schools")],
            extra_head=collection_page_schema(settings, "/schools", schools_title, description) + geo_faq_schema(settings, "/schools", faqs),
        )
        etag = _weak_etag(resp.body)
        resp.headers["ETag"] = etag
        with render_cache_lock:
            static_page_cache[sig] = (resp.body, etag)
        return resp

    @router.api_route("/schools/{home_id}", methods=["GET", "HEAD"])
    def home_school(home_id: str):
        u = university(home_id)
        partners, source, groups = catalogue_for(u)
        snap = snapshots.get(u.id)
        snap_version = snap[7] if snap is not None else 0
        indexable_partner_paths: frozenset[str] | None = None
        indexable_country_paths: frozenset[str] | None = None
        if _cross_school_universities_aligned():
            try:
                indexable_partner_paths = get_indexable_cross_school_partner_paths(
                    catalogue_loader=cached_pair_loader,
                    require_complete=True,
                )
                indexable_country_paths = get_indexable_cross_school_country_paths(
                    catalogue_loader=cached_pair_loader,
                    require_complete=True,
                )
            except Exception:
                indexable_partner_paths = get_indexable_cross_school_partner_paths(
                    catalogue_loader=cached_pair_loader,
                    require_complete=False,
                )
                indexable_country_paths = get_indexable_cross_school_country_paths(
                    catalogue_loader=cached_pair_loader,
                    require_complete=False,
                )
        entity_index_ready = bool(_cross_school_partners._ENTITY_INDEX_CACHE)
        school_sig = (
            settings.origin,
            settings.indexable,
            u.id,
            snap_version,
            entity_index_ready,
            len(indexable_partner_paths) if indexable_partner_paths is not None else -1,
            len(indexable_country_paths) if indexable_country_paths is not None else -1,
        )
        with render_cache_lock:
            hit = school_html_cache.get(school_sig)
        if hit is not None:
            return _cached_html_response(hit[0], hit[1])
        window_card = get_verified_school_window_card(u.id)
        country_counts: Counter[str] = Counter()
        country_open: Counter[str] = Counter()
        country_status_counts: dict[str, Counter[str]] = {}
        for rows in groups.values():
            c_label = (rows[0].country or "國家待確認").strip()
            country_counts[c_label] += 1
            primary_st = _group_primary_status(rows)
            country_status_counts.setdefault(c_label, Counter())[primary_st] += 1
            if primary_st == "open":
                country_open[c_label] += 1
        country_count = len(country_counts)
        open_groups, compact_status, detailed_status, _nonzero_statuses = _summarize_school_status_distribution(groups)
        top_countries = country_counts.most_common(8)
        country_status_col_header = "名單列載數" if open_groups > 0 else "主要資料狀態"
        country_rows_html = []
        for c_label, cnt in top_countries:
            c_slug, _ = resolve_country_slug_and_zh(c_label)
            dest_slug = country_slug(c_label)
            extra_link = f'<a href="/destinations/{dest_slug}">國家指南</a> · ' if dest_slug else ""
            country_href = f"/partners/{c_slug}"
            country_rel = (
                ""
                if indexable_country_paths is None or country_href in indexable_country_paths
                else ' rel="nofollow"'
            )
            if open_groups > 0:
                status_cell = f"{country_open[c_label]} 所"
            else:
                c_counts = country_status_counts.get(c_label, Counter())
                c_parts = [
                    f"{lbl} {c_counts[code]} 所"
                    for code, lbl in _SCHOOL_STATUS_PRIORITY
                    if c_counts[code] > 0
                ]
                status_cell = "、".join(c_parts[:2]) if c_parts else "待確認"
            country_rows_html.append(
                f'<tr><td><strong>{escape(c_label)}</strong></td>'
                f'<td>{cnt} 所</td>'
                f'<td>{escape(status_cell)}</td>'
                f'<td>{extra_link}<a href="{escape(country_href)}"{country_rel}>跨校比較</a></td></tr>'
            )
        card_items: list[str] = []
        for rows in groups.values():
            row = rows[0]
            canonical_href = _resolve_canonical_partner_href(row)
            status_text = "、".join(dict.fromkeys(AVAILABILITY[p.availability_status] for p in rows))
            if canonical_href:
                card_href = escape(canonical_href)
                rel_attr = (
                    ""
                    if indexable_partner_paths is None or canonical_href in indexable_partner_paths
                    else ' rel="nofollow"'
                )
            else:
                card_href = escape(partner_path(u, row))
                rel_attr = ' rel="nofollow"'
            card_items.append(
                f'<li><a href="{card_href}"{rel_attr}><strong>{escape(row.school_name)}</strong>'
                f'<span>{escape(row.country or "國家待確認")}</span></a><p>{escape(status_text)}</p></li>'
            )
        cards = "".join(card_items)
        title = _build_school_title(u, len(groups))
        description = (
            f"免登入查詢{u.school_name}（{u.short_name}）共 {len(groups)} 所海外交換合作校（{len(partners)} 筆方案，涵蓋 {country_count} 國／地區，{compact_status}），"
            "一次核對各校名額狀態、語檢門檻、讀書計畫、生活費預算與校內截止日，並附國際處官方簡章與跨校比較入口，實際規定以各校公告為準。"
        )
        geo_summary = _build_school_direct_answer(u, len(groups), country_count, compact_status)
        deadline_summary = window_card.online_deadline.value_text if window_card and window_card.online_deadline else "請查閱母校國際處當期甄選公告"
        paper_summary = window_card.paper_deadline.value_text if window_card and window_card.paper_deadline else "依母校國際處當期送件規定"
        study_plan_summary = window_card.study_plan_limit.value_text if window_card and window_card.study_plan_limit else "依母校國際處當期簡章格式規定"
        checked_date = window_card.online_deadline.last_checked_at if window_card and window_card.online_deadline else (
            source.last_success_at.date().isoformat() if source and source.last_success_at else STATIC_PAGE_LASTMOD
        )
        deadline_source = window_card.online_deadline.source_url if window_card and window_card.online_deadline else u.official_url
        faqs = [
            (
                f"{u.school_name}目前整理了多少所海外交換合作校？",
                f"UniWay 目前整理{u.school_name}共 {len(groups)} 個海外合作校頁面（{len(partners)} 筆方案，分布於 {country_count} 個國家／地區，{detailed_status}）。此數量為收錄規模，合作協議與參考清單不代表當期保證可申請名額，請以{u.short_name}最新官方公告為準。",
            ),
            (
                f"{u.school_name}出國交換校內報名時程與讀書計畫規定在哪裡查？",
                f"依最近查核紀錄，{u.short_name}校內線上報名參考：{deadline_summary}；讀書計畫規格參考：{study_plan_summary}。各梯次時程與繳件規定可能異動，請務必點擊頁內母校國際處官方連結確認最新簡章。",
            ),
            (
                f"查詢{u.school_name}交換合作校語檢門檻與名額需要登入嗎？",
                f"不需要。本頁與所有{u.school_name}合作校詳頁均免登入公開閱覽，並提供每校的跨校對照連結，方便同時檢視其他台灣大學的締約門檻與生活費摘要。",
            ),
        ]
        # Surface direct crawlable links to canonical /partners/<country>/<slug> pages for top partner schools
        ordered_groups = sorted(
            groups.values(),
            key=lambda rows: (
                0 if indexable_partner_paths is None or (_resolve_canonical_partner_href(rows[0]) or "") in indexable_partner_paths else 1,
                0 if any(p.availability_status == "open" for p in rows) else 1,
                rows[0].country or "",
                rows[0].school_name,
            ),
        )
        cross_highlights: list[str] = []
        seen_cross_paths: set[str] = set()
        for rows in ordered_groups:
            if len(cross_highlights) >= 12:
                break
            row = rows[0]
            cross_path = resolve_partner_cross_school_path(row)
            if "/inst-" in cross_path or cross_path in seen_cross_paths:
                continue
            seen_cross_paths.add(cross_path)
            rel_attr = (
                ""
                if indexable_partner_paths is None or cross_path in indexable_partner_paths
                else ' rel="nofollow"'
            )
            cross_highlights.append(
                f'<li><a href="{escape(cross_path)}"{rel_attr}>{escape(row.school_name)}（{escape(row.country or "海外")}）跨校門檻與生活費比較</a></li>'
            )
        school_guides = SCHOOL_GUIDE_CLUSTERS.get(u.id, ())
        cluster_items = [f'<li><a href="{href}">{escape(label)}</a></li>' for href, label in school_guides]
        cluster_items.extend([
            '<li><a href="/guides/exchange-eligibility">交換學生資格與語檢門檻核對表</a></li>',
            '<li><a href="/guides/exchange-budget">交換學生一學期預算與生活費試算指南</a></li>',
            '<li><a href="/tools/language-score-converter">免費工具：語言檢定分數換算與選校比對</a></li>',
            '<li><a href="/tools/gpa-converter">免費工具：GPA 4.3／4.0／百分制成績換算器</a></li>',
            '<li><a href="/data/deadlines">年度公開數據：全台 80 校交換校內申請截止日總表</a></li>',
            '<li><a href="/data/taiwan-exchange-overview">年度公開數據：全台 80 校交換合作校資源總覽</a></li>',
        ])
        body = f'<p class="eyebrow">{escape(u.english_name)}</p><h1>{escape(u.school_name)}交換學校名單與申請條件</h1>'
        body += f'<section class="overview" aria-label="核心結論摘要"><p data-core-conclusion><strong>快速結論：</strong>{escape(geo_summary)}</p></section>'
        body += f'<p class="lead">{escape(u.coverage_note)}</p>'
        body += f'<p>{source_link(u.official_url, "母校國際處官方資訊")}</p><a class="button" href="{escape(application_link(u))}" rel="nofollow">開啟{escape(u.short_name)}選校與申請工具</a>'
        body += source_notice(source)
        body += (
            f'<section><h2>{escape(u.short_name)}校內交換申請規則與官方時程事實表</h2>'
            '<div class="cs-table-wrap"><table class="cs-agreement-table">'
            '<thead><tr><th>查核項目</th><th>官方來源摘要</th><th>最近查核日</th></tr></thead>'
            '<tbody>'
            f'<tr><th scope="row">校內線上報名截止日</th><td>{escape(deadline_summary)}</td><td>{escape(checked_date)}</td></tr>'
            f'<tr><th scope="row">紙本繳件／送件規定</th><td>{escape(paper_summary)}</td><td>{escape(checked_date)}</td></tr>'
            f'<tr><th scope="row">讀書計畫格式與上限</th><td>{escape(study_plan_summary)}</td><td>{escape(checked_date)}</td></tr>'
            f'<tr><th scope="row">合作校收錄規模</th><td>共 {len(groups)} 所海外合作校（{len(partners)} 筆方案，{escape(detailed_status)}，分布於 {country_count} 國／地區）</td><td>{escape(checked_date)}</td></tr>'
            f'<tr><th scope="row">官方來源入口</th><td colspan="2">{source_link(deadline_source, u.school_name + "國際處簡章／公告")}</td></tr>'
            '</tbody></table></div></section>'
        )
        if country_rows_html:
            body += (
                f'<section><h2>{escape(u.short_name)}海外合作校主要國家分布（前 {len(country_rows_html)} 國）</h2>'
                '<div class="cs-table-wrap"><table class="cs-agreement-table">'
                f'<thead><tr><th>目的地國家／地區</th><th>合作校頁數</th><th>{escape(country_status_col_header)}</th><th>延伸比較</th></tr></thead>'
                f'<tbody>{"".join(country_rows_html)}</tbody></table></div></section>'
            )
        if cross_highlights:
            body += (
                f'<section><h2>{escape(u.short_name)}熱門海外合作校跨校門檻比較入口</h2>'
                f'<ul>{"".join(cross_highlights)}</ul></section>'
            )
        body += f'<h2>合作校與方案資料</h2><p>共 {len(groups)} 個合作校頁面、{len(partners)} 筆方案資料；此數量不是本期可申請名額。</p><ul class="cards">{cards}</ul>'
        body += render_geo_faq_section(faqs)
        body += f'<section><h2>{escape(u.short_name)}交換準備指南、免費工具與公開數據</h2><ul>{"".join(cluster_items)}</ul></section>'
        body += '<p><a href="/guides/exchange-eligibility">如何核對交換資格與語言門檻</a> · <a href="/destinations">比較目的地與生活預算</a> · <a href="/tools">免費換算工具</a> · <a href="/data">80 校公開數據</a></p>'
        school_schema = partner_page_schema(
            settings,
            f"/schools/{u.id}",
            description,
            u.school_name,
            u.official_url,
            alternate_name=u.english_name,
            modified=checked_date,
            speakable_selectors=("main h1", "[data-core-conclusion]"),
        )
        resp = page(
            settings,
            title,
            description,
            f"/schools/{u.id}",
            body,
            [("首頁", "/"), ("交換學校指南", "/schools"), (u.school_name, f"/schools/{u.id}")],
            extra_head=school_schema + geo_faq_schema(settings, f"/schools/{u.id}", faqs),
        )
        etag = _weak_etag(resp.body)
        resp.headers["ETag"] = etag
        with render_cache_lock:
            if len(school_html_cache) >= 128:
                school_html_cache.pop(next(iter(school_html_cache)))
            school_html_cache[school_sig] = (resp.body, etag)
        return resp

    @router.api_route("/schools/{home_id}/partners/{key}", methods=["GET", "HEAD"])
    def partner_school(home_id: str, key: str):
        u = university(home_id)
        seconds_left = ncu_window_cache_boundary()[1] if u.id == "ncu" else None
        partners, source, groups = catalogue_for(u, track_changes=True)
        rows = groups.get(key)
        if not rows:
            raise HTTPException(404, "找不到這所合作校")
        partner = rows[0]
        rows = list({digest(material_content([row])): row for row in rows}.values())
        statuses = "、".join(dict.fromkeys(AVAILABILITY[row.availability_status] for row in rows))
        lang_values = list(dict.fromkeys(row.language_requirement.strip() for row in rows if row.language_requirement and row.language_requirement.strip()))
        lang_hint = f"語檢條件（{short_text(lang_values[0], 24)}）" if lang_values else "語檢門檻與學制條件"
        title = f"{partner.school_name}交換申請條件與名額｜{u.school_name}｜UniWay"
        desc_partner = short_text(partner.school_name, 48)
        description = (
            f"免登入查詢{u.school_name}赴{partner.country or '海外'}{desc_partner}交換申請條件，"
            f"共 {len(rows)} 筆方案（{statuses}），涵蓋{lang_hint}、名額狀態與官方來源，實際規定以各校官方公告為準。"
        )
        geo_summary = (
            f"{u.school_name}赴{partner.country or '海外'}{partner.school_name}共收錄 {len(rows)} 筆方案（{statuses}），"
            "免登入查語檢與名額，實際規定以校方公告為準。"
        )
        cross_school_url = resolve_partner_cross_school_path(partner)
        cached_indexable_partners = get_cached_indexable_cross_school_partner_paths()
        cross_school_rel = (
            ' rel="nofollow"'
            if cached_indexable_partners is not None and cross_school_url not in cached_indexable_partners
            else ""
        )
        summary_table_rows = "".join(
            f'<tr><td><a href="#programme-{i}">{escape(row.program_type)}</a></td>'
            f'<td>{escape(AVAILABILITY[row.availability_status])}</td>'
            f'<td>{escape(short_text(row.quota or "未列載／待確認", 36))}</td>'
            f'<td>{escape(short_text(row.language_requirement or "依母校簡章／待確認", 42))}</td>'
            f'<td>{escape(short_text(row.degree_levels or "依簡章", 28))}</td></tr>'
            for i, row in enumerate(rows, 1)
        )
        faqs = [
            (
                f"{u.school_name}學生可以申請赴{partner.school_name}交換嗎？",
                f"本頁收錄{u.school_name}對{partner.school_name}（{partner.country or '海外'}）共 {len(rows)} 筆方案紀錄，目前資料狀態為「{statuses}」。合作名單列載不等於當期開放名額，實際可申請資格與名額請以{u.short_name}國際處最新官方公告為準。",
            ),
            (
                f"{u.school_name}申請{partner.school_name}需要什麼語言條件？",
                (
                    f"來源列載參考：{short_text('；'.join(lang_values), 140)}。實際採計檢定種類、單科下限與成績效期請核對母校簡章與合作校最新 Fact Sheet。"
                    if lang_values
                    else f"這筆合作校名單目前未單獨列載語檢分數，請依{u.short_name}當期交換甄選語組通則及{partner.school_name}官方公告核對。"
                ),
            ),
            (
                f"想查其他台灣大學對{partner.school_name}的交換門檻或生活費怎麼看？",
                f"免登入點選頁內的跨校外國大學頁連結，即可一次比較全台締約大學對{partner.school_name}列載的名額、語檢門檻、校內截止日與生活費、住宿參考摘要。",
            ),
        ]
        overview_degrees = "；".join(
            dict.fromkeys(short_text(row.degree_levels, 48) for row in rows if row.degree_levels)
        ) or "未列載，請查閱官方來源"
        body = f'<p class="eyebrow">{escape(u.school_name)} → {escape(partner.country or "海外合作校")}</p><h1>{escape(partner.school_name)}交換與研修資訊</h1>'
        body += f'<section class="overview" aria-label="核心結論摘要"><p data-core-conclusion><strong>快速結論：</strong>{escape(geo_summary)}</p></section>'
        body += f'<p class="lead">此頁適用母校：{escape(u.school_name)}。不同母校或方案的規定可能不同，請逐項確認。</p>'
        body += f'<a class="button" href="{escape(application_link(u, partner))}" rel="nofollow">在 UniWay 查看學校與規劃申請</a> · <a class="button secondary" href="{escape(cross_school_url)}"{cross_school_rel}>查看跨校外國大學頁（全台締約校與經驗摘要）</a>' + source_notice(source)
        body += '<nav class="jump-links" aria-label="本頁方案">' + ' · '.join(f'<a href="#programme-{i}">{escape(row.program_type)}</a>' for i, row in enumerate(rows, 1)) + '</nav>'
        body += '<section class="overview"><h2>申請前快速核對</h2>' + definition_list([
            ("母校與目的地", f"{u.school_name} → {partner.country or '國家待確認'}"),
            ("可申請學制（各方案可能不同）", overview_degrees),
            ("方案資料狀態", statuses),
            ("核對順序", "先確認母校當期甄選，再核對合作校方案；提名、錄取與名額確認是不同步驟。")])
        body += (
            '<div class="cs-table-wrap"><table class="cs-agreement-table">'
            '<thead><tr><th>方案類別</th><th>資料狀態</th><th>來源列載名額</th><th>語言條件</th><th>可申請學制</th></tr></thead>'
            f'<tbody>{summary_table_rows}</tbody></table></div></section>'
        )
        body += "".join(
            partner_details(row, f"programme-{i}", application_url=application_link(u, row, tab="application"))
            for i, row in enumerate(rows, 1)
        )
        body += render_geo_faq_section(faqs)
        slug = country_slug(partner.country)
        body += '<section><h2>延伸比較與申請準備</h2><ul>'
        body += f'<li><a href="{escape(cross_school_url)}"{cross_school_rel}>跨校比較：{escape(partner.school_name)}全台締約大學門檻、生活費與修課方向</a></li>'
        if slug:
            body += f'<li><a href="/destinations/{slug}">{COUNTRIES[slug]["name"]}交換選項與生活預算核對</a></li>'
        for guide in ("exchange-eligibility", "exchange-application", "exchange-budget"):
            data = GUIDES[guide]
            body += f'<li><a href="/guides/{guide}">{data["title"]}</a></li>'
        related = [group[0] for group in groups.values()
                   if group[0].country == partner.country and partner_id(group[0]) != key][:6]
        body += '</ul>'
        if related:
            related_links = []
            for item in related:
                rel_canonical = _resolve_canonical_partner_href(item)
                if rel_canonical:
                    rel_attr = (
                        ' rel="nofollow"'
                        if cached_indexable_partners is not None and rel_canonical not in cached_indexable_partners
                        else ""
                    )
                    related_links.append(
                        f'<li><a href="{escape(rel_canonical)}"{rel_attr}>{escape(item.school_name)}（跨校門檻與{escape(u.short_name)}適用方案）</a></li>'
                    )
                else:
                    related_links.append(
                        f'<li><a href="{partner_path(u, item)}" rel="nofollow">{escape(item.school_name)}的{escape(u.short_name)}適用方案</a></li>'
                    )
            body += f'<h3>{escape(u.short_name)}其他同國家合作校</h3><ul>' + "".join(related_links) + '</ul>'
        body += '</section>'
        path = partner_path(u, partner)
        canonical_target = _resolve_canonical_partner_href(partner) or path
        record_date = max((row.checked_at.date() for row in rows if row.checked_at), default=None)
        modified = lastmods.get(settings.origin + path)
        if not modified and record_date:
            modified = record_date.isoformat()
        if not modified and source and source.last_success_at:
            modified = source.last_success_at.isoformat()
        response = page(
            settings, title, description, path, body,
            [("首頁", "/"), ("交換學校指南", "/schools"), (u.school_name, f"/schools/{u.id}"), (partner.school_name, path)],
            extra_head=(
                partner_page_schema(settings, path, description, partner.school_name, partner.website, modified=modified)
                + geo_faq_schema(settings, path, faqs)
            ),
            robots="noindex, follow",
            canonical_path=canonical_target,
        )
        if seconds_left is not None:
            response.headers["Cache-Control"] = f"public, max-age={min(60, seconds_left)}"
        return response

    @router.api_route("/destinations", methods=["GET", "HEAD"])
    def destinations():
        sig = (settings.origin, settings.indexable, "__destinations_index__")
        with render_cache_lock:
            hit = destination_html_cache.get(sig)
        if hit is not None:
            return _cached_html_response(hit[0], hit[1])
        country_names = "、".join(data["name"] for data in COUNTRIES.values())
        geo_summary = (
            f"彙整 {country_names} 等 {len(COUNTRIES)} 國交換比較重點，"
            "免登入依目的地核對授課語言、生活預算與官方簽證來源。"
        )
        table_rows = "".join(
            f'<tr><td><a href="/destinations/{slug}"><strong>{escape(data["name"])}</strong></a></td>'
            f'<td>{escape("、".join(heading for heading, _ in data["checks"]))}</td>'
            f'<td>{source_link(data["sources"][0][1], data["sources"][0][0])}</td>'
            f'<td><a href="/destinations/{slug}">母校方案</a> · <a href="/partners/{slug}">跨校總覽</a></td></tr>'
            for slug, data in COUNTRIES.items()
        )
        faqs = [
            (
                "國家專區目前涵蓋哪些交換學生目的地？",
                f"目前涵蓋{country_names}共 {len(COUNTRIES)} 個台灣大學生最常查詢的交換目的地，每國皆整理語言與課程、住宿生活費、簽證入境三大核對清單與官方規劃來源。",
            ),
            (
                "還沒決定交換國家時，建議怎麼使用國家專區？",
                "建議先透過本頁對照表比較各國授課語言、學期節奏與簽證準備重點，再點進目標國家頁面查看就讀母校的合作校方案，並搭配免費預算試算器估算一學期支出。",
            ),
            (
                "國家專區列出的母校合作校頁面數代表當期開放名額嗎？",
                "不代表。各國頁面彙整的是台灣各母校的歷史與當期收錄方案頁數，同一間海外大學可能同時由多所台灣母校締約，實際名額與資格請以各校最新官方公告為準。",
            ),
        ]
        description = (
            f"免登入比較{country_names}等 {len(COUNTRIES)} 大熱門交換國家的全台 {len(universities)} 所台灣大學海外合作方案，"
            "一次核對各國授課語言與語檢門檻、一學期住宿生活費預算、獎學金與官方簽證入境來源，並附母校方案與跨校總覽對照，實際規定以各校官方公告為準。"
        )
        body = '<h1>交換學生國家專區</h1>'
        body += f'<section class="overview" aria-label="核心結論摘要"><p><strong>快速結論：</strong>{escape(geo_summary)}</p></section>'
        body += '<p class="lead">先比較目的地的語言、學期與預算，再回到母校確認適用的交換方案。</p>'
        body += (
            f'<section><h2>{len(COUNTRIES)} 大熱門交換國家重點對照表</h2>'
            '<div class="cs-table-wrap"><table class="cs-agreement-table">'
            '<thead><tr><th>交換國家</th><th>核心核對項目</th><th>官方規劃參考</th><th>快速查詢</th></tr></thead>'
            f'<tbody>{table_rows}</tbody></table></div></section>'
        )
        body += '<ul class="cards">'
        for slug, data in COUNTRIES.items():
            body += f'<li><a href="/destinations/{slug}"><strong>{data["name"]}交換學生指南</strong></a><p>{data["intro"]}</p></li>'
        body += '</ul>'
        body += render_geo_faq_section(faqs)
        body += '<p><a href="/tools/exchange-budget-calculator">12 國一學期生活費與匯率預算試算器</a> · <a href="/partners">跨校外國合作大學總覽</a> · <a href="/schools">查看全部母校合作校</a></p>'
        dest_index_title = f"{country_names}交換學生指南｜UniWay"
        resp = page(
            settings,
            dest_index_title,
            description,
            "/destinations",
            body,
            [("首頁", "/"), ("國家專區", "/destinations")],
            extra_head=collection_page_schema(settings, "/destinations", dest_index_title, description) + geo_faq_schema(settings, "/destinations", faqs),
        )
        etag = _weak_etag(resp.body)
        resp.headers["ETag"] = etag
        with render_cache_lock:
            destination_html_cache[sig] = (resp.body, etag)
        return resp

    @router.api_route("/destinations/{slug}", methods=["GET", "HEAD"])
    def destination(slug: str):
        if slug not in COUNTRIES:
            raise HTTPException(404, "找不到國家指南")
        # If any source is unavailable, catalogue_signature(require_complete=True) raises a retryable 503.
        sig = (settings.origin, settings.indexable, catalogue_signature(require_complete=True), slug)
        with render_cache_lock:
            hit = destination_html_cache.get(sig)
        if hit is not None:
            return _cached_html_response(hit[0], hit[1])
        data = COUNTRIES[slug]
        matches = []
        for u in universities.values():
            _, _, catalogue_groups = catalogue_for(u)
            groups = [rows for rows in catalogue_groups.values() if country_slug(rows[0].country) == slug]
            if groups:
                matches.append((u, groups))
        count = sum(len(groups) for _, groups in matches)
        open_total = sum(
            1 for _, groups in matches for rows in groups if any(item.availability_status == "open" for item in rows)
        )
        name = data["name"]
        # Build canonical /partners/{slug}/{inst} featured hubs (top 12-20) and populate entity index
        indexable_partner_paths: frozenset[str] | None = None
        featured_hub_rows: list[tuple[str, str, int, list[str]]] = []
        unique_partner_count = 0
        if _cross_school_universities_aligned():
            indexable_partner_paths = get_indexable_cross_school_partner_paths(
                catalogue_loader=cached_pair_loader,
                require_complete=True,
            )
            country_dir = build_cross_school_partner_directory(
                catalogue_loader=cached_pair_loader,
                country=slug,
                limit=40,
                require_complete=True,
            )
            unique_partner_count = country_dir.total_partner_count
            ordered_items = sorted(
                (item for item in country_dir.items if not item.institution_slug.startswith("inst-")),
                key=lambda item: (0 if item.canonical_path in indexable_partner_paths else 1, -item.contracted_home_count, item.institution_slug),
            )
            for item in ordered_items:
                featured_hub_rows.append((
                    item.canonical_path,
                    item.display_title,
                    item.contracted_home_count,
                    list(item.contracted_home_short_names),
                ))
                if len(featured_hub_rows) >= 16:
                    break
        else:
            agg: dict[str, tuple[str, list[str]]] = {}
            for u, groups in matches:
                for rows in groups:
                    canonical_href = _resolve_canonical_partner_href(rows[0])
                    if not canonical_href:
                        continue
                    label, homes_list = agg.setdefault(canonical_href, (rows[0].school_name, []))
                    if u.short_name not in homes_list:
                        homes_list.append(u.short_name)
            unique_partner_count = len(agg)
            for canonical_href, (label, homes_list) in sorted(
                agg.items(),
                key=lambda kv: (-len(kv[1][1]), kv[0]),
            )[:16]:
                featured_hub_rows.append((canonical_href, label, len(homes_list), homes_list))
        if unique_partner_count <= 0:
            unique_partner_count = count

        checked_dates = [
            row.checked_at.date().isoformat()
            for _, groups in matches
            for rows in groups
            for row in rows
            if row.checked_at
        ]
        for u, _ in matches:
            card = get_verified_school_window_card(u.id)
            if card and card.online_deadline and card.online_deadline.last_checked_at:
                checked_dates.append(card.online_deadline.last_checked_at)
        dest_modified = max(checked_dates) if checked_dates else STATIC_PAGE_LASTMOD

        geo_summary = _build_destination_direct_answer(slug, name, len(matches), unique_partner_count)
        faqs = [
            (
                f"台灣目前有幾所大學提供赴{name}交換的合作方案？",
                f"依 UniWay 公開資料庫彙整，目前共有 {len(matches)} 所台灣母校收錄赴{name}交換合作校，涵蓋 {unique_partner_count} 所海外姊妹校（合計 {count} 個母校×合作校方案頁）。同一海外學校可能出現在不同母校名單中，實際開放名額請以各校最新官方公告為準。",
            ),
            (
                f"準備申請{name}交換學生，語言、課程與住宿應優先核對哪些重點？",
                f"{data['checks'][0][0]}：{data['checks'][0][1]} {data['checks'][1][0]}：{data['checks'][1][1]}",
            ),
            (
                f"{name}交換的簽證與入境程序應以哪個官方管道為準？",
                f"{data['checks'][2][1]} 建議直接參考本頁所列之官方入口（{'、'.join(label for label, _ in data['sources'])}）與接待校當期行前通知。",
            ),
        ]
        description = (
            f"免登入查詢赴{name}交換學生完整指南，彙整全台 {len(matches)} 所台灣大學共 {count} 個海外合作校方案頁（名單列載 {open_total} 筆），"
            "一次核對授課語言與語檢門檻、一學期住宿生活費預算、獎學金與官方簽證來源，並附母校方案與跨校總覽對照，實際名額與規定以各校官方公告為準。"
        )
        parts = [
            f'<h1>{name}交換學生：母校選項、申請條件與生活費規劃</h1>',
            f'<section class="overview" aria-label="核心結論摘要"><p data-core-conclusion><strong>快速結論：</strong>{escape(geo_summary)}</p></section>',
            f'<p class="lead">{data["intro"]}</p>',
            f'<p>目前資料涵蓋 {len(matches)} 所台灣母校、{unique_partner_count} 所不重複海外姊妹校（合計 {count} 個母校×合作校方案頁，其中名單列載 {open_total} 筆；資料最近核對 <time datetime="{escape(dest_modified)}">{escape(dest_modified)}</time>）。同一海外學校可能重複出現在不同母校，這不是當期名額或錄取數。</p>',
        ]
        if featured_hub_rows:
            hub_table_rows = []
            for canonical_href, display_name, home_cnt, home_shorts in featured_hub_rows:
                sample_homes = "、".join(home_shorts[:4]) + ("等" if len(home_shorts) > 4 else "")
                hub_rel = (
                    ""
                    if indexable_partner_paths is None or canonical_href in indexable_partner_paths
                    else ' rel="nofollow"'
                )
                hub_table_rows.append(
                    f'<tr><th scope="row"><a href="{escape(canonical_href)}"{hub_rel}><strong>{escape(display_name)}</strong></a></th>'
                    f'<td>{home_cnt} 校</td>'
                    f'<td>{escape(sample_homes)}</td>'
                    f'<td><a href="{escape(canonical_href)}"{hub_rel}>比較各母校門檻與生活費</a></td></tr>'
                )
            parts.append(
                f'<section id="featured-partners"><h2>{name}熱門交換姊妹校（精選 {len(featured_hub_rows)} 所跨校門檻比較）</h2>'
                f'<p>以下依全台台灣母校締約數量排序，點擊直接進入各校跨校門檻、名額狀態、生活費與宿舍比較專頁。</p>'
                '<div class="cs-table-wrap"><table class="cs-agreement-table">'
                f'<caption>{name}熱門交換姊妹校跨校樞紐清單</caption>'
                '<thead><tr><th scope="col">海外姊妹校</th><th scope="col">締約母校數</th><th scope="col">部分締約台灣母校</th><th scope="col">跨校專頁</th></tr></thead>'
                f'<tbody>{"".join(hub_table_rows)}</tbody></table></div>'
                f'<p><a href="/partners/{escape(slug)}">查看全部 {unique_partner_count} 所{name}跨校合作大學 →</a></p></section>'
            )
        for heading, text in data["checks"]:
            parts.append(f'<section><h2>{heading}</h2><p>{text}</p></section>')
        parts.append('<h2>官方規劃參考</h2><ul>' + ''.join(f'<li>{source_link(url, label)}</li>' for label, url in data["sources"]) + '</ul>')
        cluster_links: list[tuple[str, str]] = [
            ("/data/taiwan-exchange-overview", "年度公開數據：全台 80 所大學交換資源與海外姊妹校規模總覽"),
            ("/data/deadlines", "年度公開數據：全台 80 校交換學生校內申請截止日行事曆總表"),
            ("/data/destination-costs", "年度公開數據：12 國交換學生一學期生活費與住宿預算對照"),
            ("/data/language-requirements", "年度公開數據：全台 80 校托福／雅思／多益／日檢語言門檻大調查"),
            (f"/tools/exchange-budget-calculator?country={slug}", f"免費試算器：{name}一學期交換預算與 ±10% 匯率波動試算"),
            ("/tools/housing-remittance-calculator", "免費試算器：海外宿舍費與押金跨國電匯及換匯比價工具"),
            ("/tools/language-score-converter", "免費試算器：雅思／托福／多益／CEFR／日檢分數換算與選校比對"),
            ("/tools/ects-credit-converter", "免費試算器：歐洲 ECTS 與台灣／美國／日本交換學分換算器"),
            ("/tools/scholarship-finder", "免費試算器：教育部學海獎學金與各國交換補助資格篩選器"),
            (f"/partners/{slug}", f"{name}跨校合作大學總覽：依母校並排比較門檻與住宿摘要"),
        ]
        for g_href, g_label in _DESTINATION_EXTRA_GUIDES.get(slug, ()):
            cluster_links.append((g_href, g_label))
        cluster_links.extend([
            ("/guides/exchange-eligibility", "交換學生資格與語言門檻核對表"),
            ("/guides/exchange-budget", "交換學生一學期費用預算與獎學金補助清單"),
            ("/guides/exchange-application", "台灣大學生交換申請完整流程與文件時間軸"),
        ])
        parts.append(
            f'<section id="destination-resources"><h2>{name}交換公開數據、免費試算工具與申請指南</h2>'
            '<ul>' + "".join(
                f'<li><a href="{escape(href)}"{(" rel=\"nofollow\"" if "?" in href else "")}>{escape(label)}</a></li>'
                for href, label in cluster_links
            ) + '</ul></section>'
        )
        parts.append('<h2>依母校比較方案</h2>')
        # Single clean comparison table: 1 link per home school + direct canonical /partners/ links (nofollow fallback only for unresolved hashes)
        table_rows = []
        for u, groups in matches:
            u_open, u_compact, _, _ = _summarize_school_status_distribution(
                {partner_id(rows[0]): rows for rows in groups}
            )
            ordered = sorted(
                groups,
                key=lambda rows: (0 if any(item.availability_status == "open" for item in rows) else 1, rows[0].school_name),
            )
            sample_links: list[str] = []
            seen_sample_hrefs: set[str] = set()
            for rows in ordered:
                if len(sample_links) >= 3:
                    break
                row = rows[0]
                canonical_href = _resolve_canonical_partner_href(row)
                if canonical_href:
                    if canonical_href in seen_sample_hrefs:
                        continue
                    seen_sample_hrefs.add(canonical_href)
                    sample_rel = (
                        ""
                        if indexable_partner_paths is None or canonical_href in indexable_partner_paths
                        else ' rel="nofollow"'
                    )
                    sample_links.append(f'<a href="{escape(canonical_href)}"{sample_rel}>{escape(row.school_name)}</a>')
                else:
                    fallback_href = partner_path(u, row)
                    if fallback_href in seen_sample_hrefs:
                        continue
                    seen_sample_hrefs.add(fallback_href)
                    sample_links.append(f'<a href="{escape(fallback_href)}" rel="nofollow">{escape(row.school_name)}</a>')
            status_summary = f"名單列載 {u_open} 所" if u_open > 0 else u_compact
            table_rows.append(
                f'<tr><th scope="row"><a href="/schools/{u.id}"><strong>{escape(u.school_name)}</strong></a></th>'
                f'<td>{len(groups)} 所</td><td>{escape(status_summary)}</td>'
                f'<td>{" · ".join(sample_links)}</td></tr>'
            )
        parts.append(
            f'<div class="cs-table-wrap"><table class="cs-agreement-table">'
            f'<caption>全台 {len(matches)} 所母校之{name}交換合作校規模與代表姊妹校</caption>'
            f'<thead><tr><th scope="col">台灣母校</th><th scope="col">{name}合作校數</th><th scope="col">主要資料狀態</th><th scope="col">代表姊妹校（跨校比較）</th></tr></thead>'
            f'<tbody>{"".join(table_rows)}</tbody></table></div>'
        )
        parts.append(render_geo_faq_section(faqs))
        body = "".join(parts)
        dest_title = f"{name}交換學生申請與生活費指南｜依母校比較｜UniWay"
        resp = page(
            settings,
            dest_title,
            description,
            f"/destinations/{slug}",
            body,
            [("首頁", "/"), ("國家專區", "/destinations"), (name, f"/destinations/{slug}")],
            extra_head=collection_page_schema(
                settings,
                f"/destinations/{slug}",
                dest_title,
                description,
                modified=dest_modified,
                speakable_selectors=("main h1", "[data-core-conclusion]"),
            ) + geo_faq_schema(settings, f"/destinations/{slug}", faqs),
        )
        etag = _weak_etag(resp.body)
        resp.headers["ETag"] = etag
        with render_cache_lock:
            if len(destination_html_cache) >= 64:
                destination_html_cache.pop(next(iter(destination_html_cache)))
            destination_html_cache[sig] = (resp.body, etag)
        return resp

    @router.api_route("/guides", methods=["GET", "HEAD"])
    def guides():
        sig = (settings.origin, settings.indexable, len(ARTICLES), "__guides_index__")
        with render_cache_lock:
            hit = static_page_cache.get(sig)
        if hit is not None:
            return _cached_html_response(hit[0], hit[1])
        body = guide_index()
        description = (
            f"免登入閱讀 UniWay 共 {len(INDEXABLE_GUIDE_SLUGS)} 篇原創台灣大學生交換指南，完整涵蓋校內甄選資格、托福／雅思／多益語檢門檻、"
            "一學期費用預算試算、學海獎學金補助、選課與 ECTS 學分抵免、簽證居留、宿舍租屋清單與免費換算工具，所有規定以各校官方公告為準。"
        )
        guides_title = "交換學生資格、費用與文件指南｜UniWay"
        resp = page(
            settings,
            guides_title,
            description,
            "/guides",
            body,
            [("首頁", "/"), ("申請指南", "/guides")],
            extra_head=collection_page_schema(settings, "/guides", guides_title, description),
        )
        etag = _weak_etag(resp.body)
        resp.headers["ETag"] = etag
        with render_cache_lock:
            static_page_cache[sig] = (resp.body, etag)
        return resp

    @router.api_route("/guides/{slug}", methods=["GET", "HEAD"])
    def guide(slug: str):
        if slug not in GUIDES:
            raise HTTPException(404, "找不到申請指南")
        article = ARTICLES[slug]
        cached_idx = get_cached_indexable_cross_school_partner_paths()
        sig = (
            settings.origin,
            settings.indexable,
            slug,
            article.modified.isoformat(),
            article.checked.isoformat(),
            article.description,
            len(cached_idx) if cached_idx is not None else -1,
        )
        with render_cache_lock:
            hit = guide_html_cache.get(sig)
        if hit is not None:
            return _cached_html_response(hit[0], hit[1])
        resp = page(
            settings,
            article.title + "｜UniWay",
            article.description,
            f"/guides/{slug}",
            render_article(article, indexable_partner_paths=cached_idx),
            [("首頁", "/"), ("申請指南", "/guides"), (article.title, f"/guides/{slug}")],
            article=article,
            robots="noindex, follow" if is_noindex_guide(slug) else None,
        )
        etag = _weak_etag(resp.body)
        resp.headers["ETag"] = etag
        with render_cache_lock:
            if len(guide_html_cache) >= 256:
                guide_html_cache.pop(next(iter(guide_html_cache)))
            guide_html_cache[sig] = (resp.body, etag)
        return resp

    @router.api_route("/editorial-policy", methods=["GET", "HEAD"])
    def editorial_policy():
        body = '''<h1>UniWay 資料編輯與更正政策</h1><p class="lead">協助學生找到可核對的交換資訊，並清楚區分已確認條件、參考資料與未知事項。</p>
<h2>來源與適用範圍</h2><p>母校甄選、名額與提名規定以母校國際處公告為準；合作校課程、住宿及入學程序以合作校官方資料為準；簽證以主管機關為準。每個合作校頁保留來源連結，查核欄位另列適用年度、梯次與狀態。</p>
<h2>查核、更新與不確定性</h2><p>資料擷取時間與人工查核時間不同，近期抓取不代表名額仍開放。未知、歷史參考、來源衝突與零名額分開標示；不以合作關係推論當期名額，也不把未公告寫成免要求。</p>
<h2>整理方法</h2><p>網站將既有資料整理為母校與合作校方案頁，合併同一方案的重複文字，保留各方案差異與來源。國家及申請指南提供一般比較方法，不取代校方個案判定；未查證的推論不寫成官方規定。</p>
<h2>文章與照片</h2><p>申請指南區分官方統計、UniWay 整理方法與假設試算，標明來源版本與適用範圍。文章以 AI 輔助起草，配圖採用具使用授權的真實照片，並在圖說列出攝影者與來源。照片用於呈現學習與目的地生活情境，不代表文中申請人、合作校背書或保證提供的住宿房型。文字與來源會在內容修訂時重新核對，更新日期反映實質修改，不因每日排程而刷新。</p>
<h2>更正與學生經驗</h2><p>發現錯誤時，可透過網站的問題回報功能提供頁面網址、官方來源與適用年度，供平台核對。學生心得應標明交換時間與方案並取得作者授權；個人經驗不代表所有學生的費用、資格或錄取結果。</p>
<h2>平台角色</h2><p>UniWay 是獨立資訊整理與申請規劃工具，並非大學或政府單位，不保證名額、錄取或補助。學校與來源連結不代表合作背書。</p>
<p><a href="/schools">查閱母校與合作校資料</a> · <a href="/guides">閱讀申請準備指南</a></p>'''
        description = (
            f"說明 UniWay 如何整理與查核全台 {len(universities)} 所大學交換學生公開資料，清楚區分名單列載、合作協議參考、歷史資料與待確認欄位，"
            "完整公開官方來源查核標準、著作權摘要規範、配圖授權原則與錯誤更正回報流程，協助學生核對每筆依據，實際申請規定以各校最新公告為準。"
        )
        policy_url = settings.origin + "/editorial-policy"
        org = {**organization(settings), "publishingPrinciples": policy_url}
        about_schema = structured_data({
            "@context": "https://schema.org",
            "@type": "AboutPage",
            "@id": policy_url + "#webpage",
            "url": policy_url,
            "name": "UniWay 資料編輯與更正政策",
            "description": description,
            "inLanguage": "zh-Hant",
            "publishingPrinciples": policy_url,
            "mainEntity": org,
            "publisher": org,
        })
        return page(
            settings,
            "資料來源、編輯與更正政策｜UniWay",
            description,
            "/editorial-policy",
            body,
            [("首頁", "/"), ("資料編輯政策", "/editorial-policy")],
            extra_head=about_schema,
        )

    def _pages_sitemap_snapshot() -> _SitemapSnapshot:
        guide_dates = tuple((slug, ARTICLES[slug].modified.isoformat()) for slug in INDEXABLE_GUIDE_SLUGS)
        sig = (settings.origin, tuple(universities.keys()), guide_dates)
        with render_cache_lock:
            cached_snap = pages_sitemap_cache["snapshot"]
            if pages_sitemap_cache["sig"] == sig and cached_snap is not None:
                return cached_snap
        latest_guide_modified = max(ARTICLES[slug].modified for slug in INDEXABLE_GUIDE_SLUGS).isoformat()
        page_lastmods: dict[str, str] = {
            f"{settings.origin}/guides/{slug}": ARTICLES[slug].modified.isoformat()
            for slug in INDEXABLE_GUIDE_SLUGS
        }
        page_lastmods[f"{settings.origin}/guides"] = latest_guide_modified
        for path in ("/", "/schools", "/partners", "/destinations", "/editorial-policy"):
            page_lastmods[settings.origin + path] = STATIC_PAGE_LASTMOD
        dest_lastmod = max(STATIC_PAGE_LASTMOD, CATALOG_LAST_CHECKED_AT)
        for slug in COUNTRIES:
            page_lastmods[f"{settings.origin}/destinations/{slug}"] = dest_lastmod
        for path in WAVE1_PATHS:
            page_lastmods[settings.origin + path] = TOOLS_DATA_LASTMOD
        for u in universities.values():
            card = get_verified_school_window_card(u.id)
            checked = card.online_deadline.last_checked_at if card and card.online_deadline else ""
            page_lastmods[f"{settings.origin}/schools/{u.id}"] = max(checked, STATIC_PAGE_LASTMOD) if checked else STATIC_PAGE_LASTMOD
        resp = xml_response(
            "urlset",
            [settings.origin + path for path in ("/", "/schools", *INDEXABLE_EDITORIAL_PATHS)]
            + [f"{settings.origin}/schools/{u.id}" for u in universities.values()],
            page_lastmods,
        )
        max_mod = max((v for v in page_lastmods.values() if v), default=STATIC_PAGE_LASTMOD)
        snap = _SitemapSnapshot(
            payload=resp.body,
            etag=resp.headers["ETag"],
            max_lastmod=max_mod,
            built_at=monotonic(),
        )
        with render_cache_lock:
            pages_sitemap_cache["sig"] = sig
            pages_sitemap_cache["snapshot"] = snap
        return snap

    def _build_partners_sitemap_snapshot() -> _SitemapSnapshot:
        country_entries = list_indexable_cross_school_countries(
            catalogue_loader=refreshing_pair_loader,
            require_complete=True,
        )
        partner_entries = list_indexable_cross_school_partners(
            catalogue_loader=refreshing_pair_loader,
            require_complete=True,
        )
        seen_paths: set[str] = set()
        combined_entries: list[tuple[str, str]] = []
        for path, mod in (*country_entries, *partner_entries):
            if path not in seen_paths:
                seen_paths.add(path)
                combined_entries.append((path, mod))
        urls = [settings.origin + path for path, _ in combined_entries]
        partner_lastmods = {
            settings.origin + path: mod for path, mod in combined_entries if mod
        }
        resp = xml_response("urlset", urls, partner_lastmods)
        max_mod = max(partner_lastmods.values(), default=None)
        return _SitemapSnapshot(
            payload=resp.body,
            etag=resp.headers["ETag"],
            max_lastmod=max_mod,
            built_at=monotonic(),
        )

    def _spawn_partners_sitemap_refresh() -> None:
        def _run() -> None:
            try:
                fresh = _build_partners_sitemap_snapshot()
                with render_cache_lock:
                    partners_sitemap_state["snapshot"] = fresh
            except Exception:
                logging.getLogger(__name__).warning("Background partners.xml SWR refresh failed", exc_info=True)
            finally:
                with render_cache_lock:
                    partners_sitemap_state["refreshing"] = False

        threading.Thread(target=_run, name="uw-swr-partners-sitemap", daemon=True).start()

    def _partners_sitemap_snapshot() -> _SitemapSnapshot:
        now = monotonic()
        stale_snap: _SitemapSnapshot | None = None
        spawn = False
        slot: _SitemapInflight | None = None
        leader = False
        with render_cache_lock:
            snap: _SitemapSnapshot | None = partners_sitemap_state["snapshot"]
            if snap is not None:
                age = now - snap.built_at
                if age < SITEMAP_FRESH_TTL_SECONDS:
                    return snap
                if age < SITEMAP_STALE_TTL_SECONDS:
                    stale_snap = snap
                    if not partners_sitemap_state["refreshing"]:
                        partners_sitemap_state["refreshing"] = True
                        spawn = True
            if stale_snap is None:
                slot = partners_sitemap_state["inflight"]
                if slot is None:
                    slot = _SitemapInflight()
                    partners_sitemap_state["inflight"] = slot
                    leader = True
        if stale_snap is not None:
            if spawn:
                _spawn_partners_sitemap_refresh()
            return stale_snap
        assert slot is not None
        if not leader:
            slot.event.wait()
            if slot.error is not None:
                raise slot.error
            assert slot.value is not None
            return slot.value
        try:
            built = _build_partners_sitemap_snapshot()
            with render_cache_lock:
                partners_sitemap_state["snapshot"] = built
            slot.value = built
            return built
        except BaseException as exc:
            slot.error = exc
            raise
        finally:
            with render_cache_lock:
                if partners_sitemap_state["inflight"] is slot:
                    partners_sitemap_state["inflight"] = None
            slot.event.set()

    def _xml_cached_response(snap: _SitemapSnapshot) -> Response:
        return Response(
            snap.payload,
            media_type="application/xml",
            headers={"Cache-Control": SITEMAP_CACHE_CONTROL, "ETag": snap.etag},
        )

    @router.api_route("/sitemap.xml", methods=["GET", "HEAD"])
    def sitemap_index():
        pages_snap = _pages_sitemap_snapshot()
        partners_max_lastmod: str | None = None
        try:
            partners_snap = _partners_sitemap_snapshot()
            partners_max_lastmod = partners_snap.max_lastmod
        except Exception:
            logging.getLogger(__name__).warning("partners.xml unavailable while building /sitemap.xml lastmod", exc_info=True)
        pages_url = settings.origin + "/sitemaps/pages.xml"
        partners_url = settings.origin + "/sitemaps/partners.xml"
        sig = (settings.origin, pages_snap.max_lastmod, partners_max_lastmod)
        with render_cache_lock:
            if sitemap_index_cache["sig"] == sig and sitemap_index_cache["payload"]:
                return Response(
                    sitemap_index_cache["payload"],
                    media_type="application/xml",
                    headers={"Cache-Control": SITEMAP_CACHE_CONTROL, "ETag": sitemap_index_cache["etag"]},
                )
        index_lastmods: dict[str, str] = {}
        if pages_snap.max_lastmod:
            index_lastmods[pages_url] = pages_snap.max_lastmod
        if partners_max_lastmod:
            index_lastmods[partners_url] = partners_max_lastmod
        resp = xml_response("sitemapindex", [pages_url, partners_url], index_lastmods)
        with render_cache_lock:
            sitemap_index_cache["sig"] = sig
            sitemap_index_cache["payload"] = resp.body
            sitemap_index_cache["etag"] = resp.headers["ETag"]
        return resp

    @router.api_route("/sitemaps/pages.xml", methods=["GET", "HEAD"])
    def static_sitemap():
        return _xml_cached_response(_pages_sitemap_snapshot())

    @router.api_route("/sitemaps/partners.xml", methods=["GET", "HEAD"])
    def partners_sitemap():
        return _xml_cached_response(_partners_sitemap_snapshot())

    @router.api_route("/sitemaps/{home_id}.xml", methods=["GET", "HEAD"])
    def school_sitemap(home_id: str):
        u = university(home_id)
        _, _, groups = catalogue_for(u, track_changes=True)
        resp = xml_response("urlset", [settings.origin + partner_path(u, rows[0]) for rows in groups.values()], lastmods)
        resp.headers["X-Robots-Tag"] = "noindex"
        return resp

    def warm_core_pages(priority_school_ids: Sequence[str] = (
        "ntu", "nccu", "ncku", "nthu", "nsysu", "ncu", "ntnu", "ntust", "ntut", "tku", "fcu", "nycu", "ccu", "ntpu", "cgu",
    )) -> None:
        """Pre-warm core indexable HTML/XML responses so initial Googlebot & user visits stay < 200 ms."""
        try:
            directory()
            destinations()
            static_sitemap()
            partners_sitemap()
            partners_directory()
            sitemap_index()
            guides()
            if settings.indexable:
                for is_full in (False, True):
                    key = (settings.origin, is_full, tuple(universities.keys()), len(ARTICLES))
                    with render_cache_lock:
                        if key not in llms_cache:
                            payload = llms_txt(settings, tuple(universities.values()), full=is_full).encode("utf-8")
                            llms_cache[key] = (payload, _weak_etag(payload))
            for home_id in priority_school_ids:
                if home_id in universities:
                    try:
                        home_school(home_id)
                    except Exception:
                        continue
            for featured_path, _ in FEATURED_CROSS_SCHOOL_PARTNERS_LLMS:
                parts = featured_path.strip("/").split("/")
                if len(parts) == 3 and parts[0] == "partners":
                    try:
                        cross_school_partner_page(parts[1], parts[2], home=None)
                    except Exception:
                        continue
        except Exception:
            logging.getLogger(__name__).warning("SEO core page warm-up encountered an error", exc_info=True)

    router.warm_core_pages = warm_core_pages  # type: ignore[attr-defined]

    register_tools_and_data_routes(
        router,
        settings=settings,
        catalogue_loader=cached_pair_loader,
        page_renderer=page,
        structured_data_fn=structured_data,
        availability_labels=AVAILABILITY,
        assets_head=TOOLS_DATA_ASSETS_HEAD,
    )
    register_public_ai_api_routes(
        router,
        settings=settings,
        catalogue_loader=cached_pair_loader,
        availability_labels=AVAILABILITY,
    )

    return router

