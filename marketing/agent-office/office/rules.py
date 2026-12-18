"""Platform and brand rules the reviewer checks before anything reaches the queue.

Limits follow the platforms' published rules: Threads posts are 500 characters (emoji count as their UTF-8 bytes) with
at most 5 links and one topic tag; Instagram captions are 2,200 characters and posts take at most 5 hashtags;
YouTube titles are 100 characters and descriptions 5,000.
"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from . import humanize
from .brand import BANNED_PHRASES, BrandFacts
from .data_facts import _CURRENCY_ALIASES, build_verified_index
from .models import CarouselDraft, Slide, ThreadsAlbumDraft, ThreadsDraft, VideoScript

URL_RE = re.compile(r"https?://\S+|www\.\S+|\b[\w-]+\.(?:com|tw|net|org|io)(?:/\S*)?", re.IGNORECASE)
HASHTAG_RE = re.compile(r"#[^\s#]+")
DATE_RE = re.compile(r"\b(\d{1,2})\s*/\s*(\d{1,2})\b|(\d{1,2})\s*月\s*(\d{1,2})\s*日")
ISO_DATE_RE = re.compile(r"\b\d{4}[-/]\d{2}[-/]\d{2}\b")
FX_DATE_RE = re.compile(r"匯率參考日\s*[:：]?\s*(\d{4}[-/]\d{2}[-/]\d{2})")

PLATFORM_UNI_COUNT_RE = re.compile(
    r"(?:全台|全臺|已支援|支援|收錄)\s*(?:了\s*)?(\d[\d,]*)\s*(?:所|間)?(?:台灣|臺灣|公私立)?(?:大學|大專校院|學校|校)"
)
SCHOOL_COUNT_RE = re.compile(r"(\d[\d,]*)\s*(?:所|間)\s*(?:台灣|臺灣|公私立)?(?:大學|大專校院|學校)")
PARTNER_COUNT_RE = re.compile(r"(\d[\d,]*)\s*(?:筆|間|所|個)?\s*(?:海外)?合作校")
PUBLIC_SECTOR_RE = re.compile(r"公立\s*(\d[\d,]*)")
PRIVATE_SECTOR_RE = re.compile(r"私立\s*(\d[\d,]*)")
MONTH_DEADLINE_COUNT_RE = re.compile(r"(?<!\d)(\d{1,2})\s*月\s*(\d[\d,]*)\s*校")

FOREIGN_CURRENCY_RE = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(萬)?\s*(日圓|日幣|JPY|歐元|EUR|美元|美金|USD|韓元|韓幣|KRW|英鎊|GBP|澳幣|AUD|加幣|CAD|新幣|SGD|捷克克朗|克朗|CZK)",
    re.IGNORECASE,
)
FOREIGN_CURRENCY_PREFIX_RE = re.compile(
    r"\b(JPY|EUR|USD|KRW|GBP|AUD|CAD|SGD|CZK)\s*(\d[\d,]*(?:\.\d+)?)\s*(萬)?",
    re.IGNORECASE,
)
TWD_WAN_RANGE_RE = re.compile(
    r"(?:NT\$\s*|新台幣\s*|台幣\s*)?(?<![\d.])(\d+(?:\.\d+)?)\s*[–—\-~～]\s*(?:NT\$\s*|新台幣\s*|台幣\s*)?(\d+(?:\.\d+)?)\s*萬",
    re.IGNORECASE,
)
TWD_WAN_SINGLE_RE = re.compile(
    r"(?:NT\$\s*|新台幣\s*|台幣\s*)?(?<![\d.])(\d+(?:\.\d+)?)\s*萬",
    re.IGNORECASE,
)
TWD_NT_RE = re.compile(r"NT\$\s*(\d[\d,]+)(?:\s*[–—\-~～]\s*(?:NT\$\s*)?(\d[\d,]+))?", re.IGNORECASE)
TWD_NAMED_RE = re.compile(r"(?:新台幣|台幣)\s*(\d[\d,]+)\s*元?|(\d[\d,]{3,})\s*(?:元|新台幣|台幣)")

TOOL_COUNT_RE = re.compile(
    r"(全站|全部|共|合計|共有)?\s*(\d[\d,]*)\s*(?:款|個)(?:交換(?:學生)?)?(?:免登入)?(?:免費)?工具(?:箱)?"
)
DATA_PAGE_COUNT_RE = re.compile(
    r"(全站|全部|共|合計|共有)?\s*(\d[\d,]*)\s*(?:大|張|頁)(?:年度)?(?:公開)?(?:數據(?:頁|總表)?|總表)"
)
COUNTRY_COUNT_RE = re.compile(
    r"(?<![\d第])(\d[\d,]*)\s*(?:個\s*)?(?:熱門(?:交換)?|非英語系)?(?:國家(?:與地區)?|國)"
)
STAT_ENTITY_RE = re.compile(
    r"(\d[\d,]*)\s*(?:所|間|個)\s*(?:海外(?:合作)?(?:大學|學校|校)|外校|台灣母校|臺灣母校|母校|非英語系(?:國家)?(?:海外)?(?:大學|校)|英語授課(?:合作)?(?:名校|大學|校)|合作校頁面)"
)
BARE_FOREIGN_SCHOOL_RE = re.compile(r"(\d[\d,]*)\s*外校")
BARE_SCHOOL_UNIT_RE = re.compile(r"(?<!\d)(\d[\d,]*)\s*校")
BARE_PAGE_UNIT_RE = re.compile(r"(?<!\d)(\d[\d,]*)\s*頁")
BARE_RECORD_UNIT_RE = re.compile(r"(?<!\d)(\d[\d,]*)\s*筆")
COMMA_INT_RE = re.compile(r"(?<!\d)(\d{1,3}(?:,\d{3})+)(?!\d)")
LARGE_BARE_INT_RE = re.compile(r"(?<!\d)(\d{5,})(?!\d)")
_OVERSEAS_CTX_RE = re.compile(r"(?:海外|外國|姊妹|合作|英語授課|非英語系)")
_TOTAL_PREFIXES = frozenset({"全站", "全部", "共", "合計", "共有"})

THREADS_LIMIT = 500
IG_CAPTION_LIMIT = 2200
IG_HASHTAG_LIMIT = 5
YT_TITLE_LIMIT = 100
YT_DESCRIPTION_LIMIT = 5000


def threads_length(text: str) -> int:
    """Threads counts an emoji as its UTF-8 byte length."""
    total = 0
    for ch in text:
        if ord(ch) >= 0x1F000 or unicodedata.category(ch) == "So" or 0xFE00 <= ord(ch) <= 0xFE0F or ch == "‍":
            total += len(ch.encode("utf-8"))
        else:
            total += 1
    return total


def display_width(text: str) -> float:
    """Caption width in full-width characters: Latin letters and digits take about half a CJK character."""
    return sum(0.55 if ch.isascii() else 1 for ch in text)


def _mask_span(buf: list[str], start: int, end: int) -> None:
    for i in range(start, end):
        buf[i] = " "


def _wan_matches(raw: str, allowed: frozenset[Decimal]) -> bool:
    try:
        val = Decimal(raw)
    except InvalidOperation:
        return False
    return val in allowed or val.quantize(Decimal("0.1")) in allowed


def _claims(text: str, facts: BrandFacts, has_source: bool, *, source_context: str = "") -> list[str]:
    issues: list[str] = []
    idx = build_verified_index(facts.university_count, facts.partner_count, facts.data_facts)

    for phrase in BANNED_PHRASES:
        if phrase in text:
            issues.append(f"不能使用「{phrase}」這類誇大或暗示官方背書的說法")

    # Strip URLs before scanning numbers/dates so URL slugs or query strings never trigger false positives.
    clean = URL_RE.sub(lambda m: " " * len(m.group(0)), text)

    # Validate FX reference dates (e.g. 匯率參考日 2026-10-02) before masking ISO dates.
    if idx.has_data_facts and idx.fx_dates:
        for match in FX_DATE_RE.finditer(clean):
            iso_val = match.group(1).replace("/", "-")
            if iso_val not in idx.fx_dates:
                expected = "、".join(sorted(idx.fx_dates))
                issues.append(f"「{match.group(0)}」與簡報核實的匯率參考日（{expected}）不符")

    # Mask ISO dates (YYYY-MM-DD / YYYY/MM/DD) so they don't collide with M/D date or integer checks.
    no_iso = ISO_DATE_RE.sub(lambda m: " " * len(m.group(0)), clean)
    work_buf = list(no_iso)

    # 1. Platform total university counts (e.g. 全台 80 校 / 支援 80 所大學 -> reject stale 71/66 or inflated 95).
    for match in PLATFORM_UNI_COUNT_RE.finditer(no_iso):
        n = int(match.group(1).replace(",", ""))
        if n > facts.university_count:
            issues.append(f"「{match.group(0)}」超過平台目前支援的 {facts.university_count} 所大學")
        elif n != facts.university_count:
            issues.append(f"「{match.group(0)}」與平台目前支援的 {facts.university_count} 所大學不符")
        _mask_span(work_buf, match.start(), match.end())

    after_platform = "".join(work_buf)

    # 2. General school counts (e.g. 60 所大學, 66 所台灣大學, 2,476 所海外大學).
    for match in SCHOOL_COUNT_RE.finditer(after_platform):
        n = int(match.group(1).replace(",", ""))
        matched = match.group(0)
        prefix = no_iso[max(0, match.start() - 12):match.start()]
        is_taiwan_label = any(tok in matched for tok in ("台灣", "臺灣", "公私立"))
        if n > facts.university_count:
            if not (idx.has_data_facts and not is_taiwan_label and n in idx.foreign_school_counts and _OVERSEAS_CTX_RE.search(prefix)):
                issues.append(f"「{matched}」超過平台目前支援的 {facts.university_count} 所大學")
        elif idx.has_data_facts and n > 10:
            allowed_set = idx.taiwan_school_counts if is_taiwan_label else idx.school_and_stat_counts
            if n not in allowed_set:
                issues.append(f"數字「{matched}」不在簡報已核實的平台公開數據中")
        _mask_span(work_buf, match.start(), match.end())

    # 3. Partner counts (e.g. 10,965 筆合作校, 9,999 筆合作校).
    for match in PARTNER_COUNT_RE.finditer("".join(work_buf)):
        n = int(match.group(1).replace(",", ""))
        if n > idx.partner_count_max:
            issues.append(f"「{match.group(0)}」超過平台目前的 {facts.partner_count:,} 筆合作校資料")
        elif idx.has_data_facts and n > 10 and n not in idx.school_and_stat_counts:
            issues.append(f"數字「{match.group(0)}」不在簡報已核實的平台公開數據中")
        _mask_span(work_buf, match.start(), match.end())

    # 4. Strict /data & /tools whitelist checks when data_facts are synced.
    if idx.has_data_facts:
        # 4a. Public / private university sector counts (公立 42 / 私立 29).
        if idx.public_count is not None:
            for match in PUBLIC_SECTOR_RE.finditer("".join(work_buf)):
                n = int(match.group(1).replace(",", ""))
                if n != idx.public_count:
                    issues.append(f"「{match.group(0)}」與簡報核實的公立 {idx.public_count} 校不符")
                _mask_span(work_buf, match.start(), match.end())
        if idx.private_count is not None:
            for match in PRIVATE_SECTOR_RE.finditer("".join(work_buf)):
                n = int(match.group(1).replace(",", ""))
                if n != idx.private_count:
                    issues.append(f"「{match.group(0)}」與簡報核實的私立 {idx.private_count} 校不符")
                _mask_span(work_buf, match.start(), match.end())

        # 4b. Monthly deadline school counts (e.g. 12 月 13 校, 1 月 8 校, 2 月 10 校, 3 月 26 校).
        if idx.month_deadline_counts:
            for match in MONTH_DEADLINE_COUNT_RE.finditer("".join(work_buf)):
                month_num = int(match.group(1))
                cnt = int(match.group(2).replace(",", ""))
                if 1 <= month_num <= 12:
                    expected = idx.month_deadline_counts.get(month_num)
                    if expected is not None and cnt != expected:
                        issues.append(f"「{match.group(0)}」與簡報核實的 {month_num} 月 {expected} 校不符")
                    _mask_span(work_buf, match.start(), match.end())

        # 4c. Foreign currency amounts (e.g. 8 萬日圓 / 80,000 日圓 / JPY 80,000) — mask before TWD checks.
        for match in FOREIGN_CURRENCY_RE.finditer("".join(work_buf)):
            num_str, wan, raw_cur = match.groups()
            cur = _CURRENCY_ALIASES.get(raw_cur.lower()) or _CURRENCY_ALIASES.get(raw_cur, raw_cur.upper())
            val = int(round(float(num_str.replace(",", "")) * (10_000 if wan else 1)))
            allowed_cur = idx.foreign_currency_amounts.get(cur, frozenset())
            if val not in allowed_cur:
                issues.append(f"金額「{match.group(0)}」不在簡報已核實數據中")
            _mask_span(work_buf, match.start(), match.end())

        for match in FOREIGN_CURRENCY_PREFIX_RE.finditer("".join(work_buf)):
            raw_cur, num_str, wan = match.groups()
            cur = _CURRENCY_ALIASES.get(raw_cur.lower()) or raw_cur.upper()
            val = int(round(float(num_str.replace(",", "")) * (10_000 if wan else 1)))
            allowed_cur = idx.foreign_currency_amounts.get(cur, frozenset())
            if val not in allowed_cur:
                issues.append(f"金額「{match.group(0)}」不在簡報已核實數據中")
            _mask_span(work_buf, match.start(), match.end())

        # 4d. Rounded 「萬」 TWD budget abbreviations & ranges (14–18 萬, NT$26.1 萬, 36.4 萬) — mask before exact NT$.
        for match in TWD_WAN_RANGE_RE.finditer("".join(work_buf)):
            low_s, high_s = match.group(1), match.group(2)
            if not (_wan_matches(low_s, idx.twd_wan_values) and _wan_matches(high_s, idx.twd_wan_values)):
                issues.append(f"金額區間「{match.group(0)}」不在簡報已核實數據中")
            _mask_span(work_buf, match.start(), match.end())

        for match in TWD_WAN_SINGLE_RE.finditer("".join(work_buf)):
            val_s = match.group(1)
            if not _wan_matches(val_s, idx.twd_wan_values):
                issues.append(f"金額「{match.group(0)}」不在簡報已核實數據中")
            _mask_span(work_buf, match.start(), match.end())

        # 4e. Exact TWD amounts (NT$138,097, NT$138,097–NT$363,953, 999,999 元).
        for match in TWD_NT_RE.finditer("".join(work_buf)):
            for raw_amt in (match.group(1), match.group(2)):
                if not raw_amt:
                    continue
                val = int(raw_amt.replace(",", ""))
                if val not in idx.twd_amounts:
                    issues.append(f"金額「NT${raw_amt}」不在簡報已核實數據中")
            _mask_span(work_buf, match.start(), match.end())

        for match in TWD_NAMED_RE.finditer("".join(work_buf)):
            raw_amt = match.group(1) or match.group(2)
            val = int(raw_amt.replace(",", ""))
            if val not in idx.twd_amounts:
                issues.append(f"金額「{match.group(0)}」不在簡報已核實數據中")
            _mask_span(work_buf, match.start(), match.end())

        # 4f. Tool count & data-page count claims.
        if idx.tool_count is not None:
            for match in TOOL_COUNT_RE.finditer("".join(work_buf)):
                prefix, raw_n = match.group(1), match.group(2)
                n = int(raw_n.replace(",", ""))
                if n > idx.tool_count:
                    issues.append(f"「{match.group(0).strip()}」超過平台目前的 {idx.tool_count} 款免費工具")
                elif prefix in _TOTAL_PREFIXES and n != idx.tool_count:
                    issues.append(f"「{match.group(0).strip()}」與平台目前的 {idx.tool_count} 款免費工具不符")
                _mask_span(work_buf, match.start(), match.end())

        if idx.data_page_count is not None:
            for match in DATA_PAGE_COUNT_RE.finditer("".join(work_buf)):
                prefix, raw_n = match.group(1), match.group(2)
                n = int(raw_n.replace(",", ""))
                if n > idx.data_page_count:
                    issues.append(f"「{match.group(0).strip()}」超過平台目前的 {idx.data_page_count} 頁公開數據")
                elif prefix in _TOTAL_PREFIXES and n != idx.data_page_count:
                    issues.append(f"「{match.group(0).strip()}」與平台目前的 {idx.data_page_count} 頁公開數據不符")
                _mask_span(work_buf, match.start(), match.end())

        # 4g. Country count claims (117 國, 109 國, 12 國).
        for match in COUNTRY_COUNT_RE.finditer("".join(work_buf)):
            n = int(match.group(1).replace(",", ""))
            if n > 5 and n not in idx.country_counts:
                issues.append(f"數字「{match.group(0)}」不在簡報已核實的國家統計中")
            _mask_span(work_buf, match.start(), match.end())

        # 4h. Explicit statistical school / foreign-university / page / record counts.
        for regex, min_check in (
            (STAT_ENTITY_RE, 6),
            (BARE_FOREIGN_SCHOOL_RE, 1),
            (BARE_SCHOOL_UNIT_RE, 15),
            (BARE_PAGE_UNIT_RE, 20),
            (BARE_RECORD_UNIT_RE, 11),
        ):
            for match in regex.finditer("".join(work_buf)):
                n = int(match.group(1).replace(",", ""))
                if n >= min_check and n not in idx.school_and_stat_counts:
                    issues.append(f"數字「{match.group(0)}」不在簡報已核實的平台公開數據中")
                _mask_span(work_buf, match.start(), match.end())

        # 4i. Any remaining comma-formatted integer (e.g. 999,999, 8,888) or 5+ digit integer (999999)
        # must belong to the verified data_facts integer whitelist.
        for match in COMMA_INT_RE.finditer("".join(work_buf)):
            n = int(match.group(1).replace(",", ""))
            if n not in idx.all_verified_integers:
                issues.append(f"數字「{match.group(1)}」不在簡報已核實數據中")
            _mask_span(work_buf, match.start(), match.end())

        for match in LARGE_BARE_INT_RE.finditer("".join(work_buf)):
            n = int(match.group(1))
            if n not in idx.all_verified_integers:
                issues.append(f"數字「{match.group(1)}」不在簡報已核實數據中")
            _mask_span(work_buf, match.start(), match.end())

    # 5. Date source rule: M/D or M月D日 requires an official source_url, OR a verified /data/deadlines date
    # when the draft explicitly links /data/deadlines.
    date_matches = list(DATE_RE.finditer(no_iso))
    if date_matches and not has_source:
        full_ctx = f"{text}\n{source_context}"
        if idx.has_data_facts and idx.deadline_month_days and "/data/deadlines" in full_ctx:
            for m in date_matches:
                month_i = int(m.group(1) or m.group(3))
                day_i = int(m.group(2) or m.group(4))
                if (month_i, day_i) not in idx.deadline_month_days:
                    issues.append(f"提到未核實日期「{m.group(0)}」且沒有官方來源；請刪掉日期或改用有來源的公告")
        else:
            issues.append("提到日期但沒有官方來源；請刪掉日期或改用有來源的公告")

    return list(dict.fromkeys(issues))


def check_threads(draft: ThreadsDraft, facts: BrandFacts, source_url: str = "") -> list[str]:
    issues = []
    length = threads_length(draft.text)
    if not draft.text.strip():
        issues.append("主文是空的")
    if length > THREADS_LIMIT:
        issues.append(f"主文 {length} 字，超過 Threads 的 {THREADS_LIMIT} 字上限")
    if URL_RE.search(draft.text):
        issues.append("主文不能放網址（會降低觸及），請把連結移到第一則留言")
    if HASHTAG_RE.search(draft.text):
        issues.append("Threads 主文不要放 hashtag，改用 topic tag")
    tag = draft.topic_tag.strip().lstrip("#")
    if not tag or len(tag) > 50 or "." in tag or "&" in tag:
        issues.append("topic tag 必須是 1～50 字，且不能有句點或 &")
    if threads_length(draft.first_reply) > THREADS_LIMIT:
        issues.append("第一則留言超過 500 字")
    if len(URL_RE.findall(draft.first_reply)) > 5:
        issues.append("第一則留言的連結超過 5 個")
    if facts.site_url.split("//")[-1] not in draft.first_reply:
        issues.append(f"第一則留言要放 {facts.site_url.split('//')[-1]}")
    text = draft.text + "\n" + draft.first_reply
    issues += _claims(text, facts, bool(source_url))
    issues += humanize.check(text)
    return issues


def _hashtags(caption: str, hashtags: list[str]) -> set[str]:
    return {tag.lower() for tag in HASHTAG_RE.findall(caption)} | {
        ("#" + tag.lstrip("#")).lower() for tag in hashtags if tag.strip()
    }


def instagram_caption(caption: str, hashtags: list[str]) -> str:
    tags = " ".join("#" + tag.strip().lstrip("#") for tag in hashtags if tag.strip())
    return f"{caption.strip()}\n\n{tags}".strip()


def _slide_issues(slides: list[Slide], what: str) -> list[str]:
    """The checks every set of pages shares, whether it is an Instagram carousel or the pictures of a Threads post."""
    issues = []
    if not 3 <= len(slides) <= 10:
        issues.append(f"{what} {len(slides)} 張，請控制在 3～10 張")
    if slides and slides[0].kind != "cover":
        issues.append("第一張要是封面")
    if slides and slides[-1].kind != "cta":
        issues.append("最後一張要是行動呼籲")
    for index, slide in enumerate(slides, 1):
        if len(slide.title) > 20:
            issues.append(f"第 {index} 張大標 {len(slide.title)} 字，請縮到 20 字內")
        if len(slide.body) > 60:
            issues.append(f"第 {index} 張內文 {len(slide.body)} 字，請縮到 60 字內")
    return issues


def check_threads_album(draft: ThreadsAlbumDraft, facts: BrandFacts, source_url: str = "") -> list[str]:
    """A Threads post with pictures: the post itself follows the Threads rules, the pages follow the carousel's."""
    issues = check_threads(draft, facts, source_url)
    issues += _slide_issues(draft.slides, "圖片")
    pages = "\n".join(f"{s.title} {s.body}" for s in draft.slides)
    if "連結在主頁" in pages:
        issues.append("Threads 的連結放在第一則留言，圖片上請改寫「連結在第一則留言」，不要寫「連結在主頁」")
    if URL_RE.search(pages):
        issues.append("圖片上不要放網址，連結放在第一則留言")
    issues += _claims(pages, facts, bool(source_url), source_context=draft.first_reply)
    issues += humanize.check(pages, max_dashes=humanize.PAGES_DASHES)
    return issues


def check_carousel(draft: CarouselDraft, facts: BrandFacts, source_url: str = "") -> list[str]:
    issues = _slide_issues(draft.slides, "輪播")
    caption = instagram_caption(draft.caption, draft.hashtags)
    if len(caption) > IG_CAPTION_LIMIT:
        issues.append(f"說明欄 {len(caption)} 字，超過 {IG_CAPTION_LIMIT} 字")
    if len(_hashtags(draft.caption, draft.hashtags)) > IG_HASHTAG_LIMIT:
        issues.append(f"hashtag 超過 {IG_HASHTAG_LIMIT} 個")
    if URL_RE.search(draft.caption):
        issues.append("Instagram 說明欄的網址不能點，請改寫「連結在主頁」")
    text = "\n".join([draft.caption, *(f"{s.title} {s.body}" for s in draft.slides)])
    issues += _claims(text, facts, bool(source_url))
    issues += humanize.check(text, max_dashes=humanize.PAGES_DASHES)
    return issues


def check_video(script: VideoScript, facts: BrandFacts, length: str, source_url: str = "") -> list[str]:
    issues = []
    total = sum(scene.seconds for scene in script.scenes)
    low, high = (15, 60) if length == "short" else (60, 300)
    if not low <= total <= high:
        issues.append(f"影片長度 {total:.0f} 秒，{'直式短影音' if length == 'short' else '長影片'}請控制在 {low}～{high} 秒")
    if not script.scenes or script.scenes[0].kind != "hook":
        issues.append("第一個畫面要是鉤子")
    elif length == "short" and script.scenes[0].seconds > 3.5:
        issues.append("鉤子要在 3 秒左右講完")
    if script.scenes and script.scenes[-1].kind != "cta":
        issues.append("最後一個畫面要是品牌片尾")
    for index, scene in enumerate(script.scenes, 1):
        for line in scene.lines:
            if display_width(line) > 16:
                issues.append(f"第 {index} 個畫面字幕「{line}」太長，一行請在 16 字內")
    if len(script.youtube_title) > YT_TITLE_LIMIT:
        issues.append(f"YouTube 標題超過 {YT_TITLE_LIMIT} 字")
    if len(script.youtube_description) > YT_DESCRIPTION_LIMIT:
        issues.append(f"YouTube 描述超過 {YT_DESCRIPTION_LIMIT} 字")
    if len(_hashtags(script.caption, script.hashtags)) > IG_HASHTAG_LIMIT:
        issues.append(f"hashtag 超過 {IG_HASHTAG_LIMIT} 個")
    if URL_RE.search(script.caption):
        issues.append("Reels 說明欄的網址不能點，請改寫「連結在主頁」")
    text = "\n".join(
        [script.caption, script.youtube_title, *(f"{s.heading} {' '.join(s.lines)}" for s in script.scenes)]
    )
    claims_text = f"{text}\n{script.youtube_description}" if script.youtube_description else text
    issues += _claims(claims_text, facts, bool(source_url))
    issues += humanize.check(text, max_dashes=humanize.PAGES_DASHES)
    return issues
