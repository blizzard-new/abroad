"""Verified 10-week window deadlines, submission rules, study-plan limits, and retention hooks.

Every school card exposes three verified rules side-by-side:
1. 校內線上報名截止日 (online_deadline)
2. 紙本繳件截止日／送件規定 (paper_deadline)
3. 讀書計畫字數／頁數上限 (study_plan_limit)

Each rule carries a mandatory official HTTPS source URL and last checked date (YYYY-MM-DD).
When an official notice has not announced an exact date or closing hour, ``exact_deadline_at``
remains ``None`` rather than fabricating ``23:59``.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote, urlencode

from . import cgu_1161_intake
from .models import (
    VerifiedRuleFact,
    VerifiedSchoolWindowCard,
    VerifiedWindowDeadlineCatalog,
    VerifiedWindowSubtask,
)
from .university_registry import CATALOG_IDS, SUPPORTED_UNIVERSITIES, require_university

TAIPEI_TZ = timezone(timedelta(hours=8))
WINDOW_START_DATE = "2026-10-19"
WINDOW_END_DATE = "2026-12-31"
CATALOG_LAST_CHECKED_AT = "2026-12-17"
DEFAULT_LINE_OA_ID = "@uniway"


def _dt(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int = 0,
    second: int = 0,
) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=TAIPEI_TZ)


def _google_calendar_template_url(
    *,
    title: str,
    due_date: str,
    details: str,
    source_url: str,
    due_at: datetime | None = None,
) -> str:
    start = datetime.strptime(due_date, "%Y-%m-%d").date()
    end = start + timedelta(days=1)
    dates = f"{start.strftime('%Y%m%d')}/{end.strftime('%Y%m%d')}"
    if due_at is not None:
        stamp = due_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dates = f"{stamp}/{stamp}"
    compact_details = details if len(details) <= 140 else f"{details[:137]}..."
    query = urlencode(
        {
            "action": "TEMPLATE",
            "text": title,
            "dates": dates,
            "details": f"{compact_details}\n官方來源：{source_url}",
            "sprop": f"website:{source_url}",
        }
    )
    return f"https://calendar.google.com/calendar/render?{query}"


def _line_oa_url(message: str) -> str:
    oa_id = os.environ.get("EXCHANGE_LINE_OA_ID", DEFAULT_LINE_OA_ID).strip() or DEFAULT_LINE_OA_ID
    if not oa_id.startswith("@"):
        oa_id = f"@{oa_id}"
    compact_msg = message if len(message) <= 160 else f"{message[:157]}..."
    return f"https://line.me/R/oaMessage/{quote(oa_id, safe='@')}/?{quote(compact_msg)}"


def _escape_ics(value: str | None) -> str:
    return (
        str(value or "")
        .replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _build_subtasks(
    *,
    school_id: str,
    short_name: str,
    anchor_date: date,
    online_rule: VerifiedRuleFact,
    paper_rule: VerifiedRuleFact,
    study_plan_rule: VerifiedRuleFact,
    extra_milestones: list[tuple[str, str, str, str, str, str, str]] | None = None,
    deadline_event_title: str = "校內申請正式截止日（防漏最後確認）",
    due_at: datetime | None = None,
) -> list[VerifiedWindowSubtask]:
    """Generate preparation sub-tasks leading up to the school's deadline."""
    floor_date = date(2026, 10, 19)

    def _clamped(days_before: int) -> str:
        target = anchor_date - timedelta(days=days_before)
        if target < floor_date and anchor_date >= floor_date:
            target = floor_date
        return target.strftime("%Y-%m-%d")

    raw_tasks: list[tuple[str, str, str, str, str, str, str, str]] = [
        (
            f"{school_id}-subtask-study-plan",
            f"[{short_name}交換] 完成讀書計畫與自傳初稿（核對字數／頁數規定）",
            _clamped(14),
            "截止前 14 天",
            "documents",
            f"規定摘要：{study_plan_rule.value_text}（最後查核：{study_plan_rule.last_checked_at}）",
            study_plan_rule.source_title,
            study_plan_rule.source_url,
        ),
        (
            f"{school_id}-subtask-signatures",
            f"[{short_name}交換] 申請歷年成績單、核對語檢效期並送請師長／系所核章",
            _clamped(7),
            "截止前 7 天",
            "documents",
            f"紙本／核章規定：{paper_rule.value_text}（最後查核：{paper_rule.last_checked_at}）",
            paper_rule.source_title,
            paper_rule.source_url,
        ),
        (
            f"{school_id}-subtask-final-check",
            (f"[{short_name}交換] 確認紙本順序、交件地點與收件時間" if school_id in CATALOG_IDS
             else f"[{short_name}交換] 線上系統填報與 PDF 檔案規格最終檢查"),
            _clamped(3),
            "截止前 3 天",
            "home",
            (paper_rule.value_text if school_id in CATALOG_IDS else
             f"線上報名規定：{online_rule.value_text}（最後查核：{online_rule.last_checked_at}）"),
            online_rule.source_title,
            online_rule.source_url,
        ),
        (
            f"{school_id}-subtask-deadline",
            f"[{short_name}交換] {deadline_event_title}",
            anchor_date.strftime("%Y-%m-%d"),
            "正式截止日",
            "home",
            f"線上：{online_rule.value_text}｜紙本／送件：{paper_rule.value_text}",
            online_rule.source_title,
            online_rule.source_url,
        ),
    ]
    if extra_milestones:
        for item_id, title, due_date_str, offset_label, category, note, src_url in extra_milestones:
            raw_tasks.append(
                (
                    item_id,
                    title,
                    due_date_str,
                    offset_label,
                    category,
                    note,
                    online_rule.source_title,
                    src_url,
                )
            )

    subtasks: list[VerifiedWindowSubtask] = []
    for (
        task_id,
        title,
        due_date_str,
        offset_label,
        category,
        note,
        source_title,
        source_url,
    ) in raw_tasks:
        checked_at = (
            study_plan_rule.last_checked_at
            if "study-plan" in task_id
            else paper_rule.last_checked_at
            if "signatures" in task_id
            else online_rule.last_checked_at
        )
        subtasks.append(
            VerifiedWindowSubtask(
                id=task_id,
                title=title,
                due_date=due_date_str,
                offset_label=offset_label,
                category=category,  # type: ignore[arg-type]
                note=note,
                source_title=source_title,
                source_url=source_url,
                last_checked_at=checked_at,
                google_calendar_url=_google_calendar_template_url(
                    title=title,
                    due_date=due_date_str,
                    due_at=due_at if task_id == f"{school_id}-subtask-deadline" else None,
                    details=f"{note}\n查核依據：{source_title}（最後查核：{checked_at}）",
                    source_url=source_url,
                ),
            )
        )
    return subtasks


FCU_REVIEWED_GUIDELINES_URL = 'https://oiasap.fcu.edu.tw/pdf/d44f/逢甲大學115-1學年度選送學生出國研修簡章（校級合作）_20260629.pdf'

_RAW_SPECS: list[dict[str, Any]] = [
    {
        "school_id": "yzu",
        "in_ten_week_window": True,
        "window_status": "pending_exact_date",
        "window_badge": "依各校初審與後續送件日期，無共同截止",
        "cycle_label": "115-2國際初審已截止；大陸逐校日期與適用期別分開確認",
        "primary_deadline_date": None,
        "primary_deadline_at": None,
        "anchor_date": date(2026, 10, 20),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline", label="校內初審截止",
            value_text="國際一般初審09/22中午、Early Nomination另核；赴陸同濟10/14、南京10/16、部分學校10/20，未列時刻。武漢同頁兩期日期並存；11/01為西南後續學校資料繳交日，非共同17:00截止。2026/12/17核實：115-2梯次均已截止，116-1校級簡章尚未公告。",
            exact_deadline_at=None, submission_mode="pending_notice",
            verification_status="needs_confirmation",
            source_title="元智現行赴陸表格與國際初審公告",
            source_url="https://gao.yzu.edu.tw/index.php/tw/guo-ji-jiao-liu2/fu-lu-jiao-huan",
            last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline", label="紙本與線上分工",
            value_text="校級國際初審完成線上表單與四項紙本送R70208：申請人簽章志願表、中英文成績單、英檢影本。赴陸先交成績單、志願表、台胞證影本（如果有），通過後另交接待校文件。",
            exact_deadline_at=None, submission_mode="paper_required",
            verification_status="verified_current",
            source_title="元智校級初審資料及流程",
            source_url="https://gao.yzu.edu.tw/index.php/tw/guo-ji-jiao-liu2/fu-wai-jiao-huan",
            last_checked_at="2026-10-21",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit", label="學習計畫適用階段",
            value_text="CF02複審需英文自傳、英文學習計畫各一份；赴陸明列免繳這兩項及英文推薦信。已核對表單未訂500字中文計畫門檻；接待校個別規格仍待確認。",
            verification_status="verified_current",
            source_title="元智赴外交流學生報名表CF02",
            source_url="https://gao.yzu.edu.tw/files/Outgoing_Students/IA-CP-05-CF02R3.pdf",
            last_checked_at="2026-10-21",
        ),
    },
    {
        "school_id": "ntpu",
        "in_ten_week_window": True,
        "window_status": "closed_current_round",
        "window_badge": "116-1 交換已截止（待放榜）· 深化國際移動補助開放至 2027/02/26",
        "cycle_label": "116 學年度校級赴外交換甄選（10/23 17:00 已截止；2026/12/16 深化國際移動專業學習補助開放至 2027/02/26）",
        "primary_deadline_date": "2026-10-23",
        "primary_deadline_at": _dt(2026, 10, 23, 17, 0),
        "anchor_date": date(2026, 10, 23),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="線上申請至2026/10/23（五）17:00止（已截止）；英文組11/23、11/25，中日文組11/27面試（預計2026年12月底放榜；116-2尚未公告）。2026/12/16新公告「深化國際移動專業學習補助」開放申請至2027/02/26；另有2026/10/22學海甄選辦法修正公告；法律院交換10/30 11:00已截止（僅限法律院）。",
            exact_deadline_at=_dt(2026, 10, 23, 17, 0),
            submission_mode="online",
            source_title="國立臺北大學國際事務處—116 學年度赴外交換學生甄選與 2026/12/16 深化國際移動補助公告",
            source_url="https://new.ntpu.edu.tw/oia/news/6ab396bf7085cb4f0c81831f",
            last_checked_at="2026-12-17",
            verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="申請系統填妥確認送出後，列印申請表並本人簽名，於 2026/10/23（五）17:00 前上傳公告指定 Google 表單；檔名須含中文姓名，逾期視為未完成申請",
            exact_deadline_at=_dt(2026, 10, 23, 17, 0),
            submission_mode="signed_scan_upload",
            source_title="國立臺北大學 116 學年度赴外交換學生甄選簡章 PDF",
            source_url="https://cms-carrier.ntpu.edu.tw/uploads/116_16e535159d.pdf",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="出國學習計畫書以 A4 紙直式橫書，合計 5,000 字以內，格式自訂（英文組繳英文、日文組繳日文、中文組繳中文計畫書）",
            max_chars=5000,
            source_title="國立臺北大學 116 學年度赴外交換學生甄選簡章（申請步驟及應繳文件）",
            source_url="https://cms-carrier.ntpu.edu.tw/uploads/116_16e535159d.pdf",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
    },
    {
        "school_id": "nchu",
        "in_ten_week_window": True,
        "window_status": "closed_current_round",
        "window_badge": "116-1 錄取確認 12/22・二階 12/29｜116-2 預計 02/15",
        "cycle_label": "116-1（2027 秋季班）分發確認至 12/22 17:00、二階志願至 12/29 17:00；116-2 預計 2027/02/15–03/19 開放",
        "primary_deadline_date": "2026-10-23",
        "primary_deadline_at": _dt(2026, 10, 23, 12, 0),
        "anchor_date": date(2026, 10, 23),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="116-1 第一步學生線上申請（2026/09/23–10/23 12:00）、推薦函（10/30 12:00）及補件（11/06 23:59）已截止；2026/12/17 核實進行中作業：錄取意願確認至 2026/12/22 17:00 止、第二階段志願選填至 2026/12/29 17:00 止；116-2（2028 春季班）預計 2027/02/15–03/19 開放。",
            exact_deadline_at=_dt(2026, 10, 23, 12, 0),
            submission_mode="online",
            source_title="國立中興大學 2027 秋季班（116-1）出國交換學生甄選簡章與最新錄取作業公告",
            source_url="https://www.oia.nchu.edu.tw/images/File/05_Global_Mobility/5-1-Exchange-Student-Programs/Exchange_Program_Guidelines_for_Fall_Semester_2027_TW.pdf",
            last_checked_at="2026-12-17",
            verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="申請表須完成導師／指導教授及系所核章後掃描上傳；研究生由指導教授核章。學生於 10/23 12:00 前完成線上送件，兩份教師推薦函另於 10/30 12:00 前填寫。",
            submission_mode="paperless",
            source_title="國立中興大學 2027 秋季班（116-1）出國交換學生甄選簡章 PDF",
            source_url="https://www.oia.nchu.edu.tw/images/File/05_Global_Mobility/5-1-Exchange-Student-Programs/Exchange_Program_Guidelines_for_Fall_Semester_2027_TW.pdf",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="《自傳及讀書計畫》合計至多 A4 三面，以第一志願為目標；有填海外志願須交英文版，僅申請大陸者中英文皆可。上傳檔案限 JPG 或 PDF，每檔須小於 2MB。",
            max_pages=3,
            source_title="國立中興大學 2027 秋季班出國交換學生甄選簡章（文件說明）",
            source_url="https://www.oia.nchu.edu.tw/images/File/05_Global_Mobility/5-1-Exchange-Student-Programs/Exchange_Program_Guidelines_for_Fall_Semester_2027_TW.pdf",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
        "extra_milestones": [
            (
                "nchu-subtask-recommendation",
                "[中興交換] 線上教師推薦函上傳截止（12:00 中午）",
                "2026-10-30",
                "推薦函截止",
                "documents",
                "指導教授或授課教師須於 2026/10/30 12:00 前透過系統連結完成線上推薦函上傳",
                "https://www.oia.nchu.edu.tw/images/File/05_Global_Mobility/5-1-Exchange-Student-Programs/Exchange_Program_Guidelines_for_Fall_Semester_2027_TW.pdf",
            ),
            (
                "nchu-subtask-supplement",
                "[中興交換] 初審退補件最後截止日（23:59）",
                "2026-11-06",
                "補件截止",
                "documents",
                "接獲補件通知者，須於 2026/11/06 23:59 前依簡章寄送補件至承辦人信箱；語言證明限補交截止前已取得成績的正式成績單。",
                "https://www.oia.nchu.edu.tw/images/File/05_Global_Mobility/5-1-Exchange-Student-Programs/Exchange_Program_Guidelines_for_Fall_Semester_2027_TW.pdf",
            ),
        ],
    },
    {
        "school_id": "wzu",
        "in_ten_week_window": False,
        "window_status": "closed_current_round",
        "window_badge": "115-2二招已截止；116-1日期待核實",
        "cycle_label": "115-2一般組及語言學習組（二招）",
        "primary_deadline_date": None,
        "primary_deadline_at": None,
        "anchor_date": None,
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline", label="115-2二招線上報名截止",
            value_text="2026/10/05公告二招一般組（530752／530796）及語言學習組（530751／530797），延至10/13 23:59截止；10/14發布二招報名成功名單（530925，非錄取結果，最終由接待校決定）；10/05另公告115年第2次學海飛颺開放系級交換生申請至11/16截止（530756）；尚無116-1一招公告。",
            exact_deadline_at=_dt(2026, 10, 13, 23, 59), submission_mode="online",
            source_title="文藻115-2二招公告（530752／530751）、二招報名成功名單（530925）與系級學海飛颺（530756）",
            source_url="https://d020.wzu.edu.tw/article/530752", last_checked_at="2026-10-28",
            verification_status="verified_reference",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline", label="初審上傳及分發後簽章",
            value_text="初審線上上傳學生證、身分證件、用印中文成績單及履歷；語檢與志工證明加分。分發後交換意願切結書須本人及家長簽名並蓋章，期限依通知；非初審15:00紙本收件或固定10000元保證金。",
            submission_mode="signed_scan_upload",
            source_title="文藻115-2二招簡章第2–4頁",
            source_url="https://d020.wzu.edu.tw/datas/upload/Pictures/530752-115-2交換生簡章二招.pdf",
            last_checked_at="2026-10-26", verification_status="verified_reference",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit", label="履歷（含學習計畫）合計篇幅",
            value_text="履歷含自傳、學習計畫、國際活動與獲獎等內容，合計A4五頁、12號字，不含附件；非計畫單篇五頁或各1000字。英語及華語暨東南亞語組中文與英文，其他語組中文與目標語言。返國兩週內繳返國資料。",
            source_title="文藻115-2二招簡章第2–3、6頁",
            source_url="https://d020.wzu.edu.tw/datas/upload/Pictures/530752-115-2交換生簡章二招.pdf",
            last_checked_at="2026-10-26", verification_status="verified_reference",
        ),
    },
    {
        "school_id": "pccu",
        "in_ten_week_window": True,
        "window_status": "closed_current_round",
        "window_badge": "115-2 赴陸二／三階及 116 日文系均已截止 · 國合組 116 待公告",
        "cycle_label": "115-2 赴陸二階（11/03）、三階（12/11）及 116 日文系（12/04）已截止；國合組 116 待公告",
        "primary_deadline_date": "2026-11-03",
        "primary_deadline_at": _dt(2026, 11, 3, 17, 0),
        "anchor_date": date(2026, 11, 3),
        "deadline_event_title": "赴陸第二階段線上及紙本截止（限公告名單）",
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline", label="赴陸第二階段線上申請",
            value_text="2026/12/17核實：115-2赴陸第二階段2026/11/03 17:00截止、第三階段（12/11，p/406-1300-150072）及116日文系交換（12/04，p/406-1109-149018）皆已截止；國合組已於11/25辦理116說明會並更新11/24姊妹校PDF（入口oima.pccu.edu.tw/p/412-1008-14612.php，舊頁en/study-abroad-detail5.htm已停用），116收件日期待公告。",
            exact_deadline_at=_dt(2026, 11, 3, 17, 0), submission_mode="online",
            source_title="文化大學115-2赴陸第三階段（150072）與116日文系（149018）公告",
            source_url="https://mccd.pccu.edu.tw/p/406-1300-150072,r2247.php?Lang=zh-tw",
            last_checked_at="2026-12-17", verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline", label="赴陸第二階段紙本申請",
            value_text="系統產生WORD申請表，系主任簽名、研究生另須指導教授簽名，附中文自傳、300字內學習計畫及歷年成績排名，2026/11/03 17:00前送大恩館3樓310室。韓文系115-2為電子郵件PDF，已於10/06 08:00截止。",
            exact_deadline_at=_dt(2026, 11, 3, 17, 0), submission_mode="paper_required",
            source_title="文化大學赴陸第二階段公告及附件",
            source_url="https://mccd.pccu.edu.tw/p/406-1300-148804,r2247.php?Lang=zh-tw",
            last_checked_at="2026-10-26", verification_status="verified_current",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit", label="依申請管道確認計畫格式",
            value_text="赴陸第二階段中文學習計畫300字以內；日文系115範本分動機至少200字、計畫第1–3項合計至少500字、生涯規劃至少300字；韓文系自傳動機中文或韓文，未載統一字數。不能共用1000字要求。",
            source_title="文化大學各管道計畫規定",
            source_url="https://mccd.pccu.edu.tw/p/406-1300-148804,r2247.php?Lang=zh-tw",
            last_checked_at="2026-10-26", verification_status="verified_current",
        ),
        "extra_milestones": [],
    },
    {
        "school_id": "nccu",
        "in_ten_week_window": True,
        "window_status": "open",
        "window_badge": "115-1 二階報到 12/17 16:00・116 台聯大 UST 開放至 12/28 17:00",
        "cycle_label": "115-1 二階及捷語組報到至 12/17 16:00；116 台聯大 UST 第一梯次開放至 12/28 17:00；大陸組錄取確認至 2027/01/15 17:00",
        "primary_deadline_date": "2026-11-02",
        "primary_deadline_at": _dt(2026, 11, 2, 16, 0),
        "anchor_date": date(2026, 11, 2),
        "deadline_event_title": "國際組語檢上傳截止（限已報名者）",
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="國際組語檢／大陸組申請截止",
            value_text="國際組報名已於2026/09/24 16:00截止、語檢上傳11/02 16:00（口試post/118，動態目錄保留39筆基準）、大陸組11/06 17:00已截止。2026/12/17核實：115-1二次錄取及捷語組報到暨NT$5,000保證金至2026/12/17 16:00止（post/129）；116台聯大UST第一梯次開放申請至2026/12/28 17:00；大陸組錄取確認至2027/01/15 17:00。",
            exact_deadline_at=_dt(2026, 11, 2, 16, 0),
            submission_mode="online",
            source_title="國立政治大學 115-1 校級薦外交換簡章、二階報到公告（post/129）與 116 台聯大 UST 公告",
            source_url="https://outbound.nccu.edu.tw/media/files/f353edca-d805-48ac-a6c9-9f66cf925c9e",
            last_checked_at="2026-12-17",
            verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="大陸組須線上填報並於 2026/11/06（五）17:00 前，在上班時間將親簽申請書及所列紙本資料送國合處大陸事務組（行政大樓 7 樓 160704 室）；國際組初審文件依其簡章上傳 PDF",
            exact_deadline_at=_dt(2026, 11, 6, 17, 0),
            submission_mode="paper_required",
            source_title="國立政治大學 115-1 校級薦外大陸交換生甄試簡章 PDF",
            source_url="https://oic.nccu.edu.tw/Home/Download?FileId=AC94A5C6-1ED6-421D-AD29-F673F2418670",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="國際薦外：交換計畫書與履歷表分為 2 份，電腦繕打 A4 直式橫書，每份各至少 500 字、以 2 頁為限（超出 2 頁不予計分）；赴大陸交換：自傳 1,000 字以內、研究／學習計畫 3,000 字以內（超字數不受理）",
            source_title="國立政治大學 115-1 校級國際薦外交換生甄試簡章與赴大陸交換生甄試簡章",
            source_url="https://outbound.nccu.edu.tw/media/files/f353edca-d805-48ac-a6c9-9f66cf925c9e",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
        "extra_milestones": [
            (
                "nccu-subtask-mainland-paper",
                "[政大交換] 校級赴大陸交換線上報名暨紙本送件截止（17:00）",
                "2026-11-06",
                "赴陸截止日",
                "home",
                "政大 115-1 校級薦外大陸交換生線上報名與國合處紙本收件於 2026/11/06 17:00 截止",
                "https://oic.nccu.edu.tw/Home/Download?FileId=AC94A5C6-1ED6-421D-AD29-F673F2418670",
            )
        ],
    },
    {
        "school_id": "ntu",
        "in_ten_week_window": True,
        "window_status": "open",
        "window_badge": "116-1 二階剩餘名額志願選填開放 · 12/17 16:00–12/21 16:00（92 組代碼）",
        "cycle_label": "116 學年度第 1 學期校級出國交換（初選已截止；二階志願選填 12/17 16:00–12/21 16:00，放榜 12/24 16:00）",
        "primary_deadline_date": "2026-11-09",
        "primary_deadline_at": _dt(2026, 11, 9, 16, 0),
        "anchor_date": date(2026, 11, 9),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="116-1 線上報名（2026/11/03 10:00–11/09 16:00，報名費NT$1,250、低收／中低收免繳；退補件11/12 16:00）與一階分發已結束；2026/12/17核實：二階剩餘名額志願選填於 2026/12/17 16:00 至 12/21 16:00 開放（92組剩餘代碼，即時校表292校），二階放榜12/24 16:00、報到至12/29 16:00；116-2尚未公告。",
            verification_status="verified_current",
            exact_deadline_at=_dt(2026, 11, 9, 16, 0),
            submission_mode="online",
            source_title="國立臺灣大學 116 學年度第 1 學期校級出國交換學生甄選簡章與時程專頁",
            source_url="https://studyabroad.ntu.edu.tw/wp-content/uploads/2026/07/116-1-Selection-Guidelines_CH.pdf",
            last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="校內甄選採全線上上傳 PDF 電子檔，免繳交紙本文件至國際事務處（惟須於 2026/11/09 16:00 前完成線上確認送出與報名費入帳）",
            exact_deadline_at=_dt(2026, 11, 9, 16, 0),
            submission_mode="paperless",
            source_title="國立臺灣大學 116 學年度第 1 學期校級出國交換學生甄選簡章 PDF",
            source_url="https://studyabroad.ntu.edu.tw/wp-content/uploads/2026/07/116-1-Selection-Guidelines_CH.pdf",
            last_checked_at="2026-10-07",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="出國交換計畫書：A4 兩面，至少 500 字，中文或英文撰寫；履歷表另備：A4 兩面，中文或英文，無標準格式",
            verification_status="verified_current",
            min_chars=500,
            max_pages=2,
            source_title="國立臺灣大學 116 學年度第 1 學期校級出國交換學生甄選簡章（應繳文件）",
            source_url="https://studyabroad.ntu.edu.tw/wp-content/uploads/2026/07/116-1-Selection-Guidelines_CH.pdf",
            last_checked_at="2026-10-21",
        ),
    },
    {
        "school_id": "nthu",
        "in_ten_week_window": True,
        "window_status": "open",
        "window_badge": "116 台聯大 UST 開放至 2027/01/04 16:00・赴陸港澳至 2027/02/19 12:00",
        "cycle_label": "116 台聯大 UST（至 2027/01/04 16:00）與 116-1 赴陸港澳（至 2027/02/19 12:00）開放中；海外第一梯次已截止",
        "primary_deadline_date": "2026-11-10",
        "primary_deadline_at": _dt(2026, 11, 10, 16, 0),
        "anchor_date": date(2026, 11, 10),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="2027秋／2028春海外第一梯次二階志願（11/03–11/10 16:00，puid/11521）已截止。2026/12/17核實開放中梯次：(1) 116學年度台灣聯合大學系統（UST）交換計畫收件至 2027/01/04 16:00；(2) 116-1 赴大陸及港澳地區交換生甄選報名至 2027/02/19 12:00、志願選填至 2027/02/25 12:00（p/406-1524-319829）。",
            exact_deadline_at=_dt(2026, 11, 10, 16, 0),
            submission_mode="online",
            source_title="國立清華大學 116 學年度校級、台聯大 UST 與赴陸港澳交換公告（p/406-1524-319829）",
            source_url="https://oga.site.nthu.edu.tw/var/file/524/1524/img/704171014.pdf",
            last_checked_at="2026-12-17",
            verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="第一階段：列印線上申請表，連同紙本文件於 2026/10/08 16:00 前送系所（系所可能提早截止）。錄取確認：2026/12/11 16:00 前繳同意書、家長擔保同意書及 NT$8,000 行政處理費／保證金；獲獎者另附獎學金承諾書。",
            exact_deadline_at=_dt(2026, 10, 8, 16, 0),
            submission_mode="paper_required",
            source_title="國立清華大學全球事務處—出國交換申請文件與保證金規定 PDF",
            source_url="https://oga.site.nthu.edu.tw/var/file/524/1524/img/704171014.pdf",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="每個志願各準備一份修課／讀書計畫，可用中文；本期公告未訂固定字數或頁數上限，未要求一律繳交中外文兩份計畫與自傳。",
            source_title="國立清華大學 2027 秋／2028 春出國交換申請公告（應繳文件）",
            source_url="https://oga.site.nthu.edu.tw/p/406-1524-314332,r8950.php?Lang=zh-tw",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
    },
    {
        "school_id": "ntnu",
        "in_ten_week_window": True,
        "window_status": "open",
        "window_badge": "116-1 二階缺額志願異動開放中 · 12/16–12/21（86 校／128 名額）",
        "cycle_label": "116 學年度第 1 學期校級赴外交換（初選延至 11/16 已截止；二階缺額志願異動 12/16–12/21 開放中）",
        "primary_deadline_date": "2026-11-15",
        "primary_deadline_at": _dt(2026, 11, 15, 23, 59, 59),
        "anchor_date": date(2026, 11, 15),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="116-1 校級線上申請原訂 2026/11/01–11/15 23:59:59（因系統異常延長至 2026/11/16，補件至 11/19，均已截止）。2026/12/17 核實：第二階段缺額志願異動現正開放（2026/12/16–12/21，86 校共 128 名額，二階放榜報到 12/22–12/28、最終錄取名單 12/31；入口 bds.oia.ntnu.edu.tw/bds/web/OUT 與 news-exvs）。",
            exact_deadline_at=_dt(2026, 11, 15, 23, 59, 59),
            submission_mode="online",
            source_title="國立臺灣師範大學國際事務處—赴外交換生最新公告（news-exvs）與專區（bds/web/OUT）",
            source_url="https://bds.oia.ntnu.edu.tw/bds/web/news-exvs",
            last_checked_at="2026-12-17",
            verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="校內初審上傳電子備審文件；申請書須列印、簽名後掃描。若照片無法正常列印，須貼紙本照片、本人及系主任簽名後掃描。正式申請文件於 11/15 截止；11/16 僅供通知補件者使用",
            exact_deadline_at=_dt(2026, 11, 15, 23, 59, 59),
            submission_mode="signed_scan_upload",
            source_title="國立臺灣師範大學國際事務處—赴外交換生系統申請規範",
            source_url="https://bds.oia.ntnu.edu.tw/bds/web/OUT",
            last_checked_at="2026-12-17",
            verification_status="verified_current",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="申請文件頁列自傳與計畫中英文合計 500–5,000 字，建議外文約 500–2,500 字；但同份簡章所附作業要點列 1,000 字以上。最低字數存在不一致，請向國際處確認；本平台不據此自動判定最低字數",
            max_chars=5000,
            source_title="國立臺灣師範大學赴外交換生系統應備文件規範",
            source_url="https://bds.oia.ntnu.edu.tw/bds/web/OUT",
            last_checked_at="2026-12-17",
            verification_status="needs_confirmation",
        ),
    },
    {
        "school_id": "scu",
        "in_ten_week_window": True,
        "window_status": "closed_current_round",
        "window_badge": "116 學年度校級交換已於 11/16 12:00 截止（預計 12 月底放榜）",
        "cycle_label": "116 學年度校級赴境外（國外／大陸／港澳）交換暨自費研修甄選",
        "primary_deadline_date": "2026-11-16",
        "primary_deadline_at": _dt(2026, 11, 16, 12, 0),
        "anchor_date": date(2026, 11, 16),
        "online_deadline": VerifiedRuleFact(
            verification_status="verified_current",
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="線上申請與電子備審上傳至 2026/11/16（一）12:00（中午）止（逾時系統關閉不受理；預計 2026 年 12 月底公告錄取結果）",
            exact_deadline_at=_dt(2026, 11, 16, 12, 0),
            submission_mode="online",
            source_title="東吳大學國際及兩岸學術交流處—116 學年度赴境外交換申請專頁",
            source_url="https://icae.scu.edu.tw/zh-hant/outbound-exchange/itnl/AYapply",
            last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            verification_status="verified_current",
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="全面採線上申請系統上傳 PDF 電子檔（單一檔案上限 5MB），免繳交紙本文件至國際及兩岸學術交流處",
            exact_deadline_at=_dt(2026, 11, 16, 12, 0),
            submission_mode="paperless",
            source_title="東吳大學國際及兩岸學術交流處—線上申請系統備審文件規範",
            source_url="https://icae.scu.edu.tw/zh-hant/outbound-exchange/itnl/AYapply",
            last_checked_at="2026-10-21",
        ),
        "study_plan_limit": VerifiedRuleFact(
            verification_status="verified_current",
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="自傳或履歷約2,000字；交換研修動機及讀書計畫一校一份，中、外文各約2,000字。官方使用「約」，不能當作硬性上限。Form A、B依志願序合併為PDF，各類上傳檔案以5MB為限。",
            source_title="東吳大學國際及兩岸學術交流處—線上申請系統備審文件規範",
            source_url="https://icae.scu.edu.tw/zh-hant/outbound-exchange/itnl/AYapply",
            last_checked_at="2026-10-21",
        ),
    },
    {
        "school_id": "nsysu",
        "in_ten_week_window": True,
        "window_status": "pending_exact_date",
        "window_badge": "2027–2028 國際組已截止 · 赴陸甄選預計 2027/01/15–01/26 開放",
        "cycle_label": "2027–2028 其他國家與地區（11/03–11/17）已截止待 2027 年 1 月第 2 週放榜；赴陸交換預計 2027/01/15 09:00–01/26 17:00",
        "primary_deadline_date": None,
        "primary_deadline_at": None,
        "anchor_date": date(2026, 10, 21),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline", label="2027–2028正式簡章申請時程（名額與志願表10/29公布）",
            value_text="2026/12/17核實：2027–2028 其他國家與地區出國交換甄選（正式簡章 384608 最終更新於 2026/11/06；系統申請 2026/11/03 09:00–11/17 17:00、補正 11/20 17:00）已截止，甄選結果預計於 2027 年 1 月第 2 週公告（10/29 交換校名單 239408666.pdf 及甄選要點 438775412.pdf 已發布）。赴中國大陸交換預定申請期程為 2027/01/15 09:00 至 01/26 17:00，01/12為預定簡章公告日。",
            submission_mode="pending_notice", verification_status="verified_reference",
            source_title="中山2027–2028其他國家與地區出國交換甄選簡章（384608）暨赴陸甄選時程公告",
            source_url="https://oia.nsysu.edu.tw/p/406-1308-384608,r4450.php?Lang=zh-tw",
            last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline", label="線上申請與空白表單上傳規定（志願表10/29公布）",
            value_text="依2027–2028其他國家與地區出國交換甄選簡章（p/405-1308-384608,c20621.php），採線上申請系統（partners.oia.nsysu.edu.tw/exchange/login/user/）填寫及上傳：(1)個人資料（學生證免蓋註冊章）、(2)2025/03/01後測驗之英檢證明、(3)中文歷年成績單正本掃描（本校成績單無需事先加註班排名；非本校須原校加註班排名）、(4)有利審查資料表（302391853.doc，至多10項，與證明合為單一PDF）、(5)研修計畫書（113882831.doc）、(6)空白志願表（大學生／研究所，與交換校資訊於10/29公布）。錄取後須依限繳交錄取同意書或棄權聲明書。",
            submission_mode="online", verification_status="verified_current",
            source_title="中山2027–2028其他國家與地區出國交換甄選簡章（p/405-1308-384608,c20621.php）",
            source_url="https://oia.nsysu.edu.tw/p/405-1308-384608,c20621.php?Lang=zh-tw",
            last_checked_at="2026-10-28",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit", label="研修計畫書空白表格與配分規定",
            value_text="2027–2028正式簡章（384608）與115/10/7修正通過之《國立中山大學學生出國交換甄選要點》（438775412.pdf）列研修計畫書占總分20%，須下載空白表格（113882831.doc）填寫預計修習課程及預期效益；返國報告雙語字數屬返國義務，不計入申請篇幅。",
            verification_status="verified_current",
            source_title="中山2027–2028出國交換甄選簡章與115/10/7修正甄選要點（438775412.pdf）",
            source_url="https://oia.nsysu.edu.tw/static/file/308/1308/img/4286/438775412.pdf",
            last_checked_at="2026-10-28",
        ),
    },
    {
        "school_id": "ncku",
        "in_ten_week_window": True,
        "window_status": "closed_current_round",
        "window_badge": "116-1 交換已截止（12/19 放榜）· 116-1 學海飛颺／惜珠開放至 2027/01/18",
        "cycle_label": "116-1 校級薦外交換（11/19 16:00 已截止，12/19 前放榜）；116-1 學海飛颺／惜珠開放至 2027/01/18",
        "primary_deadline_date": "2026-11-19",
        "primary_deadline_at": _dt(2026, 11, 19, 16, 0),
        "anchor_date": date(2026, 11, 19),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="116-1 校級薦外交換系統報名（2026/10/30–11/19 16:00，合併 PDF 50MB 以下；簡章 p/406-1032-306703,r3333.php 暨圖爾庫等分享會）已截止，預計 2026/12/19 23:59 前公告分發結果。2026/12/17 核實：116-1 教育部學海飛颺／學海惜珠獎學金現正開放收件至 2027/01/18 止（p/406-1032-309366,r3414.php）。",
            exact_deadline_at=_dt(2026, 11, 19, 16, 0),
            submission_mode="online",
            source_title="國立成功大學 116-1 校級薦外交換簡章（306703）與 116-1 學海飛颺／惜珠公告（309366）",
            source_url="https://oia.ncku.edu.tw/p/406-1032-306703,r3333.php?Lang=zh-tw",
            last_checked_at="2026-12-17",
            verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="全線上繳件，2026/11/19 16:00 截止。簡章一處寫申請表可系統登打下載上傳、無須印出填寫，文件表又要求本人簽名及導師／指導教授簽章後掃描；簽章實作方式有歧義，須向成大國際處確認",
            exact_deadline_at=_dt(2026, 11, 19, 16, 0),
            submission_mode="signed_scan_upload",
            source_title="國立成功大學 116 學年第 1 學期校級薦外交換學生計畫簡章 PDF",
            source_url="https://oia.ncku.edu.tw/var/file/32/1032/img/107138261.pdf",
            last_checked_at="2026-10-26",
            verification_status="needs_confirmation",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="依第一志願學校擬訂中英文讀書或研究計畫，以及中英文自傳。計畫占甄選總分 25%，自傳及其他表現合計占 25%；此簡章未列固定字數或頁數上限，第 7 項合併 PDF 須在 50MB 以下",
            source_title="國立成功大學 116 學年第 1 學期校級薦外交換學生計畫簡章（申請資料與審查方式）",
            source_url="https://oia.ncku.edu.tw/var/file/32/1032/img/107138261.pdf",
            last_checked_at="2026-10-26",
            verification_status="verified_current",
        ),
    },
    {
        "school_id": "cycu",
        "in_ten_week_window": True,
        "window_status": "upcoming",
        "window_badge": "即將開放 · 116-1 提前梯次 12/23 開放・2027/01/13 12:00 截止（13 校）",
        "cycle_label": "116-1（2027秋季班）赴國際姊妹校交換「提前梯次」遴選（13 校；2026/12/23–2027/01/13 12:00）",
        "primary_deadline_date": "2027-01-13",
        "primary_deadline_at": _dt(2027, 1, 13, 12, 0),
        "anchor_date": date(2027, 1, 13),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="2026/12/17核實：116-1（2027秋季班）赴國際姊妹校交換「提前梯次」遴選公告（?p=9903，13所姊妹校）將於 2026/12/23 開放線上表單、2027/01/13（三）中午 12:00 截止填表與送達紙本申請表正本至維澈樓 701B、2027/01/20 面試；原 115-2 國際二梯與赴陸各校梯次均已截止（出國交換專頁 ?p=6336；學海計畫說明會 2026-10-21 見 ?page_id=99）。",
            exact_deadline_at=_dt(2027, 1, 13, 12, 0),
            submission_mode="online",
            source_title="中原大學國際暨兩岸教育處—116-1（2027秋季班）赴國際姊妹校交換提前梯次遴選公告（?p=9903）",
            source_url="https://oia.cycu.edu.tw/?p=9903",
            last_checked_at="2026-12-17",
            verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="當期公告要求完成CYCU表單並將申請表正本送國際處701B；申請表須本人及系主任簽名。大陸組書審通過後，接待校申請資料電子檔寄 outgoing_exchange@cycu.edu.tw，由承辦確認後送件。國際二梯公告要求保留其餘紙本供後續需要時繳交。",
            submission_mode="paper_required",
            source_title="中原大學出國交換甄選紙本與電子備審文件規範",
            source_url="https://oia.cycu.edu.tw/?p=6340",
            last_checked_at="2026-10-21",
            verification_status="verified_current",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="國際組外文自傳與讀書計畫合計至少1,000字；大陸組中文自傳與計畫合計至少1,000字，並非每份各1,000字。另須一頁A4中文簡歷。國際組頁面同列英文必繳與可用當地語言說明，是否可替代須確認；未核實硬性字數上限。",
            source_title="中原大學出國交換甄選紙本與電子備審文件規範",
            source_url="https://oia.cycu.edu.tw/?p=6338",
            last_checked_at="2026-10-21",
            verification_status="needs_confirmation",
        ),
    },
    {
        "school_id": "ncu",
        "in_ten_week_window": True,
        "window_status": "open",
        "window_badge": "116-1 已截止 · 台聯大 UST 與學海惜珠開放至 01/04 12:00",
        "cycle_label": "116-1 校級交換線上（12/04）與紙本（12/11）已截止；116 台聯大交換與學海惜珠開放至 2027/01/04 12:00",
        "primary_deadline_date": "2026-12-04",
        "primary_deadline_at": _dt(2026, 12, 4, 12, 0),
        "anchor_date": date(2026, 12, 4),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="中央簡章第 2 頁載明 116-1 校內線上申請為 2026/11/16 09:00 至 12/04 中午 12:00（已截止；學生紙本至系辦 12/11 17:00 已截止、系辦送國際處 12/18 17:00）。2026/12/17 核實兩項開放中計畫至 2027/01/04 12:00 止：台聯大 116 學年度學期交換（14788）與 116 年教育部學海惜珠獎學金（14787）。",
            verification_status="verified_current",
            exact_deadline_at=_dt(2026, 12, 4, 12, 0),
            submission_mode="online",
            source_title="國立中央大學 116-1 交換簡章暨 2026/12/17 台聯大（14788）／學海惜珠（14787）公告",
            source_url="https://oia.ncu.edu.tw/static/file/26/1026/img/277/116exchangenotice.pdf",
            last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="學生須於 2026/12/11（五）17:00 前將完成簽核的紙本申請資料繳交至所屬系所辦公室；系所彙整後於 2026/12/18（五）17:00 前送達國際處",
            verification_status="verified_current",
            exact_deadline_at=_dt(2026, 12, 11, 17, 0),
            submission_mode="paper_required",
            source_title="國立中央大學 116 學年度第 1 梯次交換學生甄選簡章 PDF",
            source_url="https://oia.ncu.edu.tw/static/file/26/1026/img/277/116exchangenotice.pdf",
            last_checked_at="2026-10-21",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="本梯次簡章的校內繳件清單未列讀書計畫或自傳；如系所或合作校另有要求，須依其規定準備。返校心得另要求至少 800–1500 字與至少 4 張照片，不能當作申請時的讀書計畫規格。",
            verification_status="verified_current",
            source_title="國立中央大學 116 學年度第 1 梯次交換學生甄選簡章 PDF",
            source_url="https://oia.ncu.edu.tw/static/file/26/1026/img/277/116exchangenotice.pdf",
            last_checked_at="2026-10-21",
        ),
        "extra_milestones": [
            (
                "ncu-subtask-paper-dept",
                "[中央交換] 學生紙本申請資料繳交至所屬系所辦公室截止（17:00）",
                "2026-12-11",
                "系所紙本截止",
                "home",
                "中央 116-1 線上報名（12/04 12:00 截止）後，學生須於 2026/12/11 17:00 前將紙本資料送達所屬系辦",
                "https://oia.ncu.edu.tw/static/file/26/1026/img/277/116exchangenotice.pdf",
            )
        ],
    },
    {
        "school_id": "ntut",
        "in_ten_week_window": True,
        "window_status": "pending_exact_date",
        "window_badge": "116 交換初選已截止 · 116 學海惜珠收件至 2027/01/15",
        "cycle_label": "116 學年度校級交換（12/01–12/11 已截止）；116 年教育部學海惜珠紙本收件至 2027/01/15",
        "primary_deadline_date": None,
        "primary_deadline_at": None,
        "anchor_date": date(2026, 12, 11),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline", label="校內線上報名期限",
            value_text="2026/12/17核實：116學年度一般交換收件（2026/12/01–12/11，未公告具體截止時刻）已截止；116年教育部學海惜珠獎學金現正受理收件至 2027/01/15 止（詳見 p/412-1032-9411.php 與簡章 233975385.pdf，未列確切截止時刻故不建立精確時間提醒）。",
            submission_mode="pending_notice",
            source_title="臺北科大Step1申請流程頁與 116 年學海惜珠公告（p/412-1032-9411.php）",
            source_url="https://oia.ntut.edu.tw/p/412-1032-9238.php?Lang=zh-tw",
            last_checked_at="2026-12-17", verification_status="needs_confirmation",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline", label="初審送件方式",
            value_text="校級交換先在Step1連結的平台填報，再將簽名申請表及文件上傳至電子郵件所給的指定連結；初審不收紙本，也不收直接寄到公用信箱的申請件。千葉大學設計學院申請另送院辦，行前核章及返國獎助核銷另依Step3。",
            submission_mode="signed_scan_upload",
            source_title="臺北科大Step1交換及獎學金申請文件",
            source_url="https://oia.ntut.edu.tw/p/412-1032-9238.php?Lang=zh-tw",
            last_checked_at="2026-10-21", verification_status="verified_reference",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit", label="校級初審研修計畫上限",
            value_text="一般交換研修計畫限1頁A4，不必逐校撰寫，建議英文。學海惜珠另需中文1–2頁動機及1000–1500字計畫；返國心得屬不同階段，不能算入申請篇幅。",
            max_pages=1,
            source_title="臺北科大Step1研修計畫及學海惜珠文件",
            source_url="https://oia.ntut.edu.tw/p/412-1032-9238.php?Lang=zh-tw",
            last_checked_at="2026-10-21", verification_status="verified_reference",
        ),
    },
    {
        "school_id": "nycu",
        "in_ten_week_window": True,
        "window_status": "open",
        "window_badge": "申請中 · UST 12/31 16:00・校級 01/05 17:00・UMAP 01/19",
        "cycle_label": "116 台聯大 UST（12/31 16:00）、116-1 校級交換（2027/01/05 17:00）與 116-1 UMAP（01/19）均開放中",
        "primary_deadline_date": "2026-12-31",
        "primary_deadline_at": _dt(2026, 12, 31, 16, 0),
        "anchor_date": date(2026, 12, 31),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline", label="台聯大UST電子郵件收件截止",
            value_text="2026/12/17核實三項均開放中：(1) 116學年度台聯大UST第一梯次（2026-10-07公告）至 2026/12/31 16:00 寄送PDF至ex-out@nycu.edu.tw；(2) 116-1校級出國交換線上申請 2026/12/01 至 2027/01/05 17:00 止（220校開放）；(3) 116-1 UMAP第一梯次至 2027/01/19（另有2027台灣–阿聯青年交流計畫轉知）。",
            exact_deadline_at=_dt(2026, 12, 31, 16, 0), submission_mode="online",
            source_title="陽明交大 116 台聯大 UST、116-1 校級交換與 UMAP 公告列表",
            source_url="https://oia.nycu.edu.tw/oia/ch/app/data/view?module=nycu0006&id=286&serno=8ee14cf9-321b-46af-9871-9d154c9e6647",
            last_checked_at="2026-12-17", verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline", label="UST簽名及電子送件方式",
            value_text="UST申請表電腦繕打後列印親簽，將全部文件以PDF寄至承辦信箱；每種交換類別最多2志願，學期與暑期各填一份。校級115梯次則上傳本人、導師／指導教授、系主任／所長三處簽章的簽核表；不能加上家長或院長，也不能當116最新版。",
            exact_deadline_at=_dt(2026, 12, 31, 16, 0), submission_mode="signed_scan_upload",
            source_title="陽明交大UST公告與115學年度校級簽核表（歷史參考）",
            source_url="https://oia.nycu.edu.tw/oia/ch/app/data/view?module=nycu0006&id=286&serno=8ee14cf9-321b-46af-9871-9d154c9e6647",
            last_checked_at="2026-10-26", verification_status="verified_reference",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit", label="依UST／校級計畫分別準備研修計畫",
            value_text="UST使用附件研修學習計畫書，含申請動機、短期及長期計畫，欄位不足可延伸；另繳CV與一封教授英文推薦函。校級115簡章則要求中文研修計畫（含擬修課列表）與中文自傳，未列固定字數或頁數，不能改成中英文各一份。116校級新規格待確認。",
            source_title="陽明交大UST附件與115學年度校級申請簡章",
            source_url="https://oia.nycu.edu.tw/oia/ch/app/data/doc?module=nycu0006&detailNo=1442785684455690240&type=s",
            last_checked_at="2026-10-26", verification_status="verified_reference",
        ),
    },
    {
        "school_id": "fju",
        "in_ten_week_window": True,
        "window_status": "open",
        "window_badge": "申請中 · 11/01–12/24 16:30（限校內網路；12 月定案名額表已公布）",
        "cycle_label": "116-1（2027 秋季班）校級赴姊妹校交換學生申請（11/01–12/24 16:30 開放中；12/14 日語組與 12/10 非日語組定案名額表已公布）",
        "primary_deadline_date": "2026-12-24",
        "primary_deadline_at": _dt(2026, 12, 24, 16, 30),
        "anchor_date": date(2026, 12, 24),
        "online_deadline": VerifiedRuleFact(
            verification_status="verified_current",
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="2026/11/01 至 2026/12/24（四）16:30 止（線上系統 http://outgoing.oie.fju.edu.tw/ 限校內網路使用）。2026/12/17 核實：國際學生中心已發布 12/14 日語組（file=1385）與 12/10 非日語組（file=1386，143 項）定案姊妹校名額表 PDF。",
            exact_deadline_at=_dt(2026, 12, 24, 16, 30),
            submission_mode="online",
            source_title="天主教輔仁大學 116-1（2027 秋季班）赴姊妹校交換申請公告（newsID=1062）與 12 月定案名額表",
            source_url="https://iscoie.fju.edu.tw/newsDetail.jsp?newsID=1062&newsClassID=14",
            last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            verification_status="verified_current",
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="紙本申請表須電腦繕打、雙面列印，由本人與監護人親簽並完成所屬系所、學院及適用之雙主修／輔系／學程核章，於2026/12/24 16:30前交至國際學生中心；其餘書審、成績單與語測證明上傳PDF。",
            exact_deadline_at=_dt(2026, 12, 24, 16, 30),
            submission_mode="paper_required",
            source_title="天主教輔仁大學 116 學年度第 1 學期（2027 秋季班）赴姊妹校交換學生申請公告与申請表（newsID=1062、file=1345）",
            source_url="https://iscoie.fju.edu.tw/newsDetail.jsp?newsID=1062&newsClassID=14",
            last_checked_at="2026-10-21",
        ),
        "study_plan_limit": VerifiedRuleFact(
            verification_status="verified_current",
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="116-1書審資料合併為單一PDF，每個上傳檔案不超過20MB；中文讀書計畫至少500字、格式不拘、兩頁為限，中文簡歷亦以兩頁為限。其他附件依公告分類另行上傳。",
            min_chars=500,
            max_pages=2,
            source_title="天主教輔仁大學 116 學年度第 1 學期（2027 秋季班）赴姊妹校交換學生申請公告（newsID=1062）",
            source_url="https://iscoie.fju.edu.tw/newsDetail.jsp?newsID=1062&newsClassID=14",
            last_checked_at="2026-10-21",
        ),
    },
    {
        "school_id": "cgu",
        "in_ten_week_window": True,
        "window_status": "open",
        "window_badge": "申請中 · 12/21 17:00 截止（線上申請與 PDF 上傳）",
        "cycle_label": "116-1（2027 秋季班）出國交換及雙聯學位校內甄選（2026/11/02–12/21 17:00）",
        "primary_deadline_date": "2026-12-21",
        "primary_deadline_at": _dt(2026, 12, 21, 17, 0),
        "anchor_date": date(2026, 12, 21),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="2026/11/02 開放。" + " ".join(cgu_1161_intake.STEPS) + cgu_1161_intake.DEADLINE + "（12/10 另公告 116 學海系列：飛颺 02/01、惜珠 03/02 17:00、築夢 03/10）。",
            exact_deadline_at=_dt(2026, 12, 21, 17, 0),
            submission_mode="online",
            verification_status="verified_current",
            source_title="長庚大學國際事務處—116-1 出國交換及雙聯學位（85785）與 116 年學海系列（86791）公告",
            source_url="https://www.cgu.edu.tw/oia-ch/Subject/Detail/85785?nodeId=15817",
            last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text=cgu_1161_intake.DEADLINE,
            exact_deadline_at=None,
            submission_mode="signed_scan_upload",
            verification_status="verified_current",
            source_title="長庚大學國際事務處—本校116學年度第1學期出國交換及雙聯學位計畫申請公告（2026/11/06）",
            source_url="https://www.cgu.edu.tw/oia-ch/Subject/Detail/85785?nodeId=15817",
            last_checked_at="2026-11-18",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="國際處校內申請選送須知說明讀書計畫可用中文、格式不限，1 頁即可；這是準備指引，不能改寫為禁止超過 1 頁的硬性上限。合作校另有要求時須分別確認。",
            source_title="長庚大學學生赴境外學校進修交流作業要點與甄選說明",
            source_url="https://www.cgu.edu.tw/oia-ch/Contents?nodeId=15656",
            last_checked_at="2026-11-18",
        ),
    },
    {
        "school_id": "fcu",
        "in_ten_week_window": False,
        "window_status": "pending_exact_date",
        "window_badge": "115-1選送已截止 · 後續梯次日期待核實",
        "cycle_label": "115-1選送（2027春季班）；後續梯次待核實",
        "primary_deadline_date": None,
        "primary_deadline_at": None,
        "anchor_date": date(2026, 10, 21),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline", label="校內線上報名截止日",
            value_text="官方系統及115-1簡章列2026/07/27至08/10 17:00，該梯次已截止。一般介紹僅列每年6月中、12月中公告簡章，申請約1至1.5個月；不能推定下一期為2027/01/15 17:00，也未由本輪來源核實11/16–11/20說明會日期。日台交流協會獎學金原訂2026/10/27 10:00校內期限已到，官網公告列表（oia.fcu.edu.tw/announcements-list/）移除條目且詳頁為空，保留10/26核實基準並標註10/27 10:00期限已到，不推論取消或改期。",
            submission_mode="pending_notice", verification_status="needs_confirmation",
            source_title="逢甲官方研修查詢系統及出國研修介紹（含日台獎學金10/27 10:00期限紀錄）",
            source_url="https://oiasap.fcu.edu.tw/", last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline", label="115-1紙本／簽章規定（已截止梯次參考）",
            value_text="115-1採線上報名、免繳紙本；家長同意書及研究生指導教授同意書須親筆簽名後掃描，獎懲紀錄須生輔組核章後掃描。下一期規定待當期簡章確認。",
            submission_mode="signed_scan_upload", verification_status="verified_reference",
            source_title="逢甲115-1出國研修簡章，第3–4頁",
            source_url=FCU_REVIEWED_GUIDELINES_URL, last_checked_at="2026-10-21",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit", label="115-1研修計畫規格（已截止梯次參考）",
            value_text="115-1簡章列中文或英文均可、至少1,000字；包含自傳、動機、出國前後學習計畫，多個志願須分校簡述。下一期是否沿用待確認。",
            min_chars=1000, verification_status="verified_reference",
            source_title="逢甲115-1出國研修簡章，第4頁",
            source_url=FCU_REVIEWED_GUIDELINES_URL, last_checked_at="2026-10-21",
        ),
    },
    {
        "school_id": "ccu",
        "in_ten_week_window": False,
        "window_status": "closed_current_round",
        "window_badge": "2027 春季三梯次已於 09/21 截止 · 後續梯次待核實",
        "cycle_label": "2027 春季班（115-2）校級薦外交換（三梯次已於 09/21 截止）",
        "primary_deadline_date": "2026-09-21",
        "primary_deadline_at": _dt(2026, 9, 21, 17, 0),
        "anchor_date": date(2026, 9, 21),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="2027 春季班第 1–3 梯次線上申請已於 2026/08/26–09/20 23:59 截止（初審名單 10/29、行前說明會 12/11）；2026/12/17 核實 2027 秋季班（116-1）簡章與 116 學海計畫尚未公布（預計 2027 年 1 月底公告）。",
            exact_deadline_at=_dt(2026, 9, 20, 23, 59),
            submission_mode="online",
            source_title="國立中正大學國際事務處—2027 春季校級薦外交換與 12/04 說明會簡報公告",
            source_url="https://oia.ccu.edu.tw/p/406-1008-93586,r1714.php?Lang=zh-tw",
            last_checked_at="2026-12-17",
            verification_status="verified_reference",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="線上申請與紙本送件兩項均須完成（2027 春季班第 1–3 梯次紙本已分別於 2026/08/27、09/07、09/21 17:00 截止）",
            exact_deadline_at=_dt(2026, 9, 21, 17, 0),
            submission_mode="paper_required",
            source_title="國立中正大學 2027 春季出國交換甄選簡章 PDF",
            source_url="https://oia.ccu.edu.tw/var/file/8/1008/attach/78/pta_54384_797227_45763.pdf",
            last_checked_at="2026-10-21",
            verification_status="verified_reference",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="公告要求每個志願一份研修計畫；簡章允許中文或英文，包含自傳、讀書計畫與申請動機，格式不限、每項約 A4 一頁。「約一頁」為準備指引，未列硬性三頁上限",
            source_title="國立中正大學 2027 春季出國交換甄選簡章（申請文件）",
            source_url="https://oia.ccu.edu.tw/var/file/8/1008/attach/78/pta_54384_797227_45763.pdf",
            last_checked_at="2026-10-21",
            verification_status="verified_reference",
        ),
    },
    {
        "school_id": "tku",
        "in_ten_week_window": False,
        "window_status": "closed_current_round",
        "window_badge": "2027–2028 日語／英歐皆截止（英歐面試中）· 赴陸 116 待公告",
        "cycle_label": "2027–2028 日語組（09/30）與英歐語組（11/25，89 校名額、92 名考生面試）皆已截止；赴陸 116 待公告",
        "primary_deadline_date": "2026-09-30",
        "primary_deadline_at": _dt(2026, 9, 30, 12, 0),
        "anchor_date": date(2026, 11, 30),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text="2027–2028 日語組二甄（09/30 12:00）與 2026/11/04 公告之英歐語組聯合甄選（11/11 09:00–11/25 17:00，89 校名額）均已截止；2026/12/17 核實英歐語組正進入面試階段（12/21、12/28 共 92 名考生）；赴大陸 116 簡章尚未公布（11/06 說明會不是交換名額額滿）。",
            exact_deadline_at=_dt(2026, 9, 30, 12, 0),
            submission_mode="online",
            source_title="淡江大學國際暨兩岸事務處—2027–2028 英歐語組簡章與面試公告",
            source_url="https://oieie.tku.edu.tw/oieie/?page_id=55",
            last_checked_at="2026-12-17",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text="申請表本人與系主任簽名後，連同文件依各系所指定期限送系所，經系所／學院初審再送國際處。更正公告的09/30中午是線上申請期限；本輪未核實各系紙本或系所送國際處的新截止，不能直接沿用線上時刻。",
            submission_mode="paper_required",
            source_title="淡江大學 2027–2028 年赴日本姊妹校（日語組）第二次聯合甄選更正公告",
            source_url="https://oieie.tku.edu.tw/oieie/?tkuisotope=%e6%9b%b4%e6%ad%a32027-2028%e5%b9%b4%e8%b5%b4%e6%97%a5%e6%9c%ac%e5%a7%8a%e5%a6%b9%e6%a0%a1%e6%97%a5%e8%aa%9e%e7%b5%84-%e4%ba%a4%e6%8f%9b%e7%94%9f%e7%ac%ac%e4%ba%8c%e6%ac%a1%e8%81%af%e5%90%88",
            last_checked_at="2026-10-21", verification_status="needs_confirmation",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text="申請表、成績單、語言證明、推薦函、中日文自傳與研習計畫、切結書及其他證明，以 A4單面列印全部文件合計不超過16頁；不是研習計畫單篇16頁上限",
            source_title="淡江大學 2027–2028 年赴日本姊妹校（日語組）第二次聯合甄選作業簡章",
            source_url="https://oieie.tku.edu.tw/oieie/?tkuisotope=%e6%aa%a2%e9%80%812027-2028%e5%b9%b4%e8%b5%b4%e6%97%a5%e6%9c%ac%e5%a7%8a%e5%a6%b9%e6%a0%a1%e6%97%a5%e8%aa%9e%e7%b5%84-%e4%ba%a4%e6%8f%9b%e7%94%9f%e7%ac%ac%e4%ba%8c%e6%ac%a1%e8%81%af%e5%90%88",
            last_checked_at="2026-10-21",
        ),
        "extra_milestones": [
            (
                "tku-subtask-jtea-2027-1",
                "[淡江獎學金] 2027 第一期日本台灣交流協會短期留學生獎學金校內收件截止（限符合特定條件赴日交換生）",
                "2026-10-30",
                "獎學金校內截止",
                "other",
                "每月 8 萬日圓；限具台灣籍、日本相關研究、評價係數 2.30 以上且於 2027 年 4–8 月開始交換者（非所有赴日交換生皆適用），送國際處 T1006 室",
                "https://oieie.tku.edu.tw/",
            ),
            (
                "tku-subtask-info-session-2027-2028",
                "[淡江交換] 2027–2028 赴姊妹校交換生聯合甄選說明會報名截止（17:00；11/06 18:00–19:30 舉辦，額滿可候補）",
                "2026-11-05",
                "說明會報名截止",
                "home",
                "2027–2028 交換甄選說明會於 2026/11/06 18:00–19:30 在驚聲國際會議廳舉行，11/05 17:00 報名截止（說明會額滿可候補，非交換名額額滿、亦非交換申請截止）",
                "https://enroll.tku.edu.tw/course.aspx?cid=auix1106",
            ),
        ],
    },
    {
        "school_id": "ntust",
        "in_ten_week_window": True,
        "window_status": "closed_current_round",
        "window_badge": "116-1 初選已截止 · 一階確認 12/30–31・二階 01/04–06",
        "cycle_label": "116-1（2027秋季）海外暨大陸組（12/03–12/07）已截止；一階確認 12/30–12/31、二階選填 2027/01/04–01/06",
        "primary_deadline_date": "2026-12-07",
        "primary_deadline_at": _dt(2026, 12, 7, 15, 0),
        "anchor_date": date(2026, 12, 7),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline", label="校內線上報名截止日",
            value_text="2026/12/17核實：116-1海外交換與新核實之116-1大陸組（p/406-1060-151888）線上填報（2026/12/03 10:00–12/07 15:00，stu88/fall2027）均已截止；後續為一階錄取確認（2026/12/30–12/31）與二階志願選填（2027/01/04–01/06）。",
            exact_deadline_at=_dt(2026, 12, 7, 15, 0), submission_mode="online",
            source_title="臺科大116-1海外暨大陸交換生報名系統與簡章（151888）",
            source_url="https://stu88.ntust.edu.tw/outboundstudent/index/index/puid/fall2027",
            last_checked_at="2026-12-17", verification_status="verified_current",
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline", label="紙本繳件規定",
            value_text="116-1歐美亞澳校內甄選全程線上，不需另外繳紙本至國際處；研究生須上傳指導教授已簽名同意書。接待校入學階段文件另備。",
            submission_mode="paperless", source_title="臺科大116-1甄選簡章第2–3頁",
            source_url="https://oia.ntust.edu.tw/p/405-1060-62102,c9056.php?Lang=zh-tw",
            last_checked_at="2026-10-26", verification_status="verified_current",
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit", label="讀書計畫篇幅指引",
            value_text="中、英文讀書計畫各約1–2頁，合併一檔；中、英文自傳另各約1–2頁並合併另一檔。限未加密PDF，沒有硬性兩頁上限。",
            source_title="臺科大116-1甄選簡章第3頁",
            source_url="https://oia.ntust.edu.tw/p/405-1060-62102,c9056.php?Lang=zh-tw",
            last_checked_at="2026-10-26", verification_status="verified_current",
        ),
    },
]


def _build_card(spec: dict[str, Any]) -> VerifiedSchoolWindowCard:
    profile = require_university(spec["school_id"])
    online_rule: VerifiedRuleFact = spec["online_deadline"]
    paper_rule: VerifiedRuleFact = spec["paper_deadline"]
    study_plan_rule: VerifiedRuleFact = spec["study_plan_limit"]
    # An internal planning anchor is not an official deadline. In particular,
    # pending cards must never turn the anchor into a "formal deadline" event.
    has_deadline = spec["primary_deadline_date"] is not None
    due_at = spec["primary_deadline_at"] if profile.id in CATALOG_IDS else None
    subtasks = _build_subtasks(
        school_id=profile.id,
        short_name=profile.short_name,
        anchor_date=spec["anchor_date"],
        online_rule=online_rule,
        paper_rule=paper_rule,
        study_plan_rule=study_plan_rule,
        extra_milestones=spec.get("extra_milestones"),
        deadline_event_title=spec.get("deadline_event_title", "校內申請正式截止日（防漏最後確認）"),
        due_at=due_at,
    ) if has_deadline else []
    primary_date = spec["primary_deadline_date"]
    event_title = spec.get("deadline_event_title", "校內申請截止與備審防漏提醒")
    gcal_title = f"[{profile.short_name}交換] {event_title}"
    gcal_details = (
        f"【{profile.school_name}】{spec['cycle_label']}\n"
        f"1. 校內線上報名截止日：{online_rule.value_text}（來源：{online_rule.source_url}｜查核：{online_rule.last_checked_at}）\n"
        f"2. 紙本繳件截止日／規定：{paper_rule.value_text}（來源：{paper_rule.source_url}｜查核：{paper_rule.last_checked_at}）\n"
        f"3. 讀書計畫字數／頁數上限：{study_plan_rule.value_text}（來源：{study_plan_rule.source_url}｜查核：{study_plan_rule.last_checked_at}）"
    )
    google_calendar_url = _google_calendar_template_url(
        title=gcal_title,
        due_date=primary_date,
        due_at=due_at,
        details=gcal_details,
        source_url=online_rule.source_url,
    ) if has_deadline else None
    line_msg = (
        f"訂閱【{profile.school_name}】交換截止日與支線任務倒數推播\n"
        f"・梯次：{spec['cycle_label']}\n"
        f"・線上截止：{online_rule.value_text}\n"
        f"・紙本規定：{paper_rule.value_text}\n"
        f"・讀書計畫：{study_plan_rule.value_text}\n"
        f"・官方來源：{online_rule.source_url}（最後查核：{online_rule.last_checked_at}）"
    )
    return VerifiedSchoolWindowCard(
        school_id=profile.id,
        school_name=profile.school_name,
        short_name=profile.short_name,
        in_ten_week_window=bool(spec["in_ten_week_window"]),
        window_status=spec["window_status"],
        window_badge=spec["window_badge"],
        cycle_label=spec["cycle_label"],
        primary_deadline_date=spec["primary_deadline_date"],
        primary_deadline_at=spec["primary_deadline_at"],
        online_deadline=online_rule,
        paper_deadline=paper_rule,
        study_plan_limit=study_plan_rule,
        subtasks=subtasks,
        ics_download_url=f"/calendar/school-window.ics?school={profile.id}" if has_deadline else None,
        google_calendar_url=google_calendar_url,
        line_oa_url=_line_oa_url(line_msg),
        line_copy_summary=line_msg,
    )


_CARDS_BY_ID: dict[str, VerifiedSchoolWindowCard] = {
    spec["school_id"]: _build_card(spec) for spec in _RAW_SPECS
}

# These are explicit gaps discovered by the 2026-10-21 source review, not
# invented verified deadlines. The cited pages' scope is described per fact.
_REVIEW_GAPS = {
    "nkust": (
        "https://oia.nkust.edu.tw/unit-4-374-21.html",
        "高科大116學年度校級出國交換甄選簡章與新版名額表",
        "2026/12/17核實：116學年度校級出國交換線上申請（115/11/09 12:00–115/12/01 16:00）已截止，後續為正式外語成績補交（115/12/27 16:00）、審查（116/02/01–02/12）、放榜（116/02/22 16:00）與錄取意願確認（116/02/26 16:00）；116-2及院系級交換與學海飛颺確切收件期程仍待核實。",
        "needs_confirmation",
    ),
    "yuntech": (
        "https://admissions-oia.yuntech.edu.tw/oe/index/index/puid/115-2/lang/zh_TW",
        "雲科大115-2非大陸地區交換申請系統與116獎學金公告",
        "2026/12/17核實：115-2非大陸地區交換已於2026/09/24中午12:00截止，116-1校級交換下一梯次仍待核實；另已公布116年教育部學海系列獎學金（2027/03/15 12:00截止，item/1509-116）與116-1王秋雄獎學金（2027/04/29 12:00截止，item/1510-116-1）。",
        "needs_confirmation",
    ),
    "ntou": (
        "https://oia.ntou.edu.tw/p/412-1022-6958.php?Lang=zh-tw",
        "海洋大學赴外交換學生計畫與116學海獎學金公告",
        "2026/12/17核實：2027春／秋季學期校內交換報名已於2026/05/08中午12:00截止，後續交換梯次仍待核實；另已公布116年教育部學海惜珠／學海築夢計畫，校內收件至2026/12/31 17:00截止（p/406-1022-132037）。",
        "needs_confirmation",
    ),
}


def _build_review_gap_card(school_id: str) -> VerifiedSchoolWindowCard:
    url, title, deadline_note, status = _REVIEW_GAPS[school_id]
    profile = require_university(school_id)
    notes = {
        "online_deadline": ("校內線上報名截止日", deadline_note),
        "paper_deadline": (
            "紙本繳件截止日／送件規定",
            "本平台尚未核實下一梯次紙本、簽章或電子送件規定，請向母校確認；目前不建立日期提醒。",
        ),
        "study_plan_limit": (
            "讀書計畫字數／頁數上限",
            "本平台尚未核實下一梯次是否要求讀書計畫及其篇幅；不能將未查得上限解讀為不限字數。",
        ),
    }
    facts = {
        key: VerifiedRuleFact(
            rule_key=key, label=label, value_text=note,
            submission_mode="pending_notice", source_title=title,
            source_url=url, last_checked_at="2026-12-17",
            verification_status=status,
        )
        for key, (label, note) in notes.items()
    }
    if school_id == "nkust":
        from .nkust_source_review import DOCS, GUIDELINES
        facts["paper_deadline"] = VerifiedRuleFact(
            rule_key="paper_deadline", label="115校級送件參考／116待確認",
            value_text=DOCS[0] + "116及院系級另依公告，不套用歷史截止。",
            submission_mode="signed_scan_upload", source_title="高科大115校級簡章第2–3頁",
            source_url=GUIDELINES, last_checked_at="2026-10-21", verification_status="verified_reference")
        facts["study_plan_limit"] = VerifiedRuleFact(
            rule_key="study_plan_limit", label="115學海惜珠專用計畫",
            value_text=DOCS[2] + "不作116或一般交換共用字數。",
            source_title="高科大115校級簡章第3頁", source_url=GUIDELINES,
            last_checked_at="2026-10-21", verification_status="verified_reference")
    if school_id == "yuntech":
        from .yuntech_source_review import DOCS, GUIDELINES, MAINLAND_DOCS, PORTAL
        facts["paper_deadline"] = VerifiedRuleFact(
            rule_key="paper_deadline", label="115-2送件歷史參考",
            value_text=DOCS[0] + MAINLAND_DOCS[0] + "116確切期限待核實。",
            source_title="雲科大115-2系統及赴陸公告", source_url=PORTAL,
            last_checked_at="2026-10-21", verification_status="verified_reference")
        facts["study_plan_limit"] = VerifiedRuleFact(
            rule_key="study_plan_limit", label="計畫語言與未核實篇幅",
            value_text=DOCS[2], source_title="雲科大113交換要點第3點",
            source_url=GUIDELINES, last_checked_at="2026-10-21", verification_status="needs_confirmation")
    if school_id == "ntou":
        from .ntou_source_review import BROCHURE, DOCS, MAINLAND_DOCS
        facts["paper_deadline"] = VerifiedRuleFact(
            rule_key="paper_deadline", label="已截止梯次送件參考",
            value_text=DOCS[0] + MAINLAND_DOCS[0], source_title="海大2027簡章及115-2赴陸公告",
            source_url=BROCHURE, last_checked_at="2026-10-21", verification_status="verified_reference")
        facts["study_plan_limit"] = VerifiedRuleFact(
            rule_key="study_plan_limit", label="計畫語言及未核實篇幅",
            value_text=DOCS[1] + DOCS[3], source_title="海大2027簡章第3–4頁",
            source_url=BROCHURE, last_checked_at="2026-10-21", verification_status="needs_confirmation")
    return VerifiedSchoolWindowCard(
        school_id=profile.id, school_name=profile.school_name, short_name=profile.short_name,
        in_ten_week_window=False, window_status="pending_exact_date",
        window_badge="當期規定待核實", cycle_label="下一梯次校內交換甄選：尚未核實",
        **facts, subtasks=[], ics_download_url=None, google_calendar_url=None,
        line_oa_url=_line_oa_url(f"{profile.school_name}下一梯次交換規定待核實"),
        line_copy_summary=f"{profile.school_name}：{deadline_note} 查詢來源：{url}",
    )


_CARDS_BY_ID.update({key: _build_review_gap_card(key) for key in _REVIEW_GAPS})


def _build_fallback_card(school_id: str) -> VerifiedSchoolWindowCard:
    profile = require_university(school_id)
    source_url = profile.official_url if profile.official_url.startswith("https://") else "https://app.uniway-tw.com/"
    fallback_spec: dict[str, Any] = {
        "school_id": profile.id,
        "in_ten_week_window": True,
        "window_status": "pending_exact_date",
        "window_badge": "依國際處當期簡章公告時程辦理",
        "cycle_label": f"{profile.school_name} 出國交換學生甄選（請依國際處最新公告時程確認）",
        "primary_deadline_date": None,
        "primary_deadline_at": None,
        "anchor_date": date(2026, 11, 30),
        "online_deadline": VerifiedRuleFact(
            rule_key="online_deadline",
            label="校內線上報名截止日",
            value_text=f"請依{profile.school_name}國際事務處當期出國交換甄選簡章公告之線上報名截止時程辦理",
            exact_deadline_at=None,
            submission_mode="online",
            source_title=f"{profile.school_name}國際事務處官方交換生專頁",
            source_url=source_url,
            last_checked_at=CATALOG_LAST_CHECKED_AT,
        ),
        "paper_deadline": VerifiedRuleFact(
            rule_key="paper_deadline",
            label="紙本繳件截止日／送件規定",
            value_text=f"請依{profile.school_name}當期交換簡章確認是否須列印紙本申請表完成系所核章後送交國際處",
            exact_deadline_at=None,
            submission_mode="pending_notice",
            source_title=f"{profile.school_name}國際事務處官方交換生專頁",
            source_url=source_url,
            last_checked_at=CATALOG_LAST_CHECKED_AT,
        ),
        "study_plan_limit": VerifiedRuleFact(
            rule_key="study_plan_limit",
            label="讀書計畫字數／頁數上限",
            value_text=f"請依{profile.school_name}當期交換生甄選簡章規定準備中、外文讀書計畫與自傳（建議篇幅約 1–2 頁 A4）",
            max_pages=2,
            source_title=f"{profile.school_name}國際事務處官方交換生專頁",
            source_url=source_url,
            last_checked_at=CATALOG_LAST_CHECKED_AT,
        ),
    }
    return _build_card(fallback_spec)


def _bundle_card(school_id: str, reference_time: datetime | None = None) -> VerifiedSchoolWindowCard:
    from .school_bundle import BUNDLES

    bundle = BUNDLES[school_id]
    rules = bundle.payload("home_rules.json")
    period = rules["periods"][0]
    deadline = bundle.dashboard(partner_universities=[], reference_time=reference_time).application_periods[0]
    checked = rules["checked_at"][:10]
    key = period["source"]
    source = dict(
        source_title=rules["source_titles"][key],
        source_url=rules["links"][key],
        last_checked_at=checked,
    )
    paper = school_id in {"ntus", "ntsu", "ksu"}
    online = school_id == "stust"
    timing = rules["deadline"]
    when = deadline.deadline_at
    state = deadline.status.value
    status = {"closed": "closed_current_round", "open": "open", "upcoming": "upcoming"}.get(
        state, "pending_exact_date")
    badge = {
        "closed_current_round": "此梯校內收件已截止",
        "open": "校內收件中，接待校名額仍須確認" if school_id == "ksu" else "已公告校內收件",
        "upcoming": "已公告日期，尚未開始收件",
        "pending_exact_date": "依學期或系所收件，當期時間待確認",
    }[status]
    active = when if deadline.reminder_eligible and state in {"open", "upcoming"} else None
    # This is the original catalogue's fixed October–December window. Test
    # overlap with the actual application interval, not an annual pattern.
    window = period["window"]
    overlaps = bool(
        window.get("first_day") and window.get("last_day") and window.get("confirmed")
        and window["first_day"] <= WINDOW_END_DATE and window["last_day"] >= WINDOW_START_DATE
    )
    online_rule = VerifiedRuleFact(
        rule_key="online_deadline", label="線上申請",
        value_text=("本期校內以紙本送件，未另列線上截止時刻。" if paper else
                    timing if online else "未核實獨立的校內線上截止時刻。" + timing),
        submission_mode="online" if online else "pending_notice",
        verification_status="verified_reference" if online or paper else "needs_confirmation",
        **source,
    )
    paper_rule = VerifiedRuleFact(
        rule_key="paper_deadline", label="校內收件與文件",
        value_text=timing + rules["submit"], exact_deadline_at=when if paper else None,
        submission_mode="paper_required" if paper else "pending_notice",
        verification_status=("verified_current" if active else "needs_confirmation"
                             if school_id == "fy" else "verified_reference"),
        **source,
    )
    plan_rule = VerifiedRuleFact(
        rule_key="study_plan_limit", label="學習計畫與自傳格式", value_text=rules["plan"],
        min_chars=2000 if school_id == "nhu" else None,
        source_url=rules["plan_source"], source_title=bundle.home.school_name + "研修申請及表件規定",
        last_checked_at=checked, verification_status="verified_reference",
    )
    return _build_card(dict(
        school_id=school_id, in_ten_week_window=overlaps, window_status=status, window_badge=badge,
        cycle_label=bundle.home.short_name + " " + (deadline.title if window else rules["cycle"]),
        primary_deadline_date=active.date().isoformat() if active else None, primary_deadline_at=active,
        anchor_date=active.date() if active else None, online_deadline=online_rule,
        paper_deadline=paper_rule, study_plan_limit=plan_rule,
        deadline_event_title="校內紙本送件截止" + (active.strftime(" %H:%M（臺灣時間）") if active else ""),
    ))


def get_verified_school_window_card(school: str) -> VerifiedSchoolWindowCard:
    profile = require_university(school)
    if profile.id in CATALOG_IDS:
        return _bundle_card(profile.id)
    card = _CARDS_BY_ID.get(profile.id)
    if card is None:
        card = _build_fallback_card(profile.id)
        _CARDS_BY_ID[profile.id] = card
    return card


def build_verified_window_deadline_catalog(
    school: str | None = None,
) -> VerifiedWindowDeadlineCatalog:
    all_items = [get_verified_school_window_card(u.id) for u in SUPPORTED_UNIVERSITIES]
    if school:
        items = [get_verified_school_window_card(school)]
    else:
        items = all_items
    ten_week_count = sum(1 for item in all_items if item.in_ten_week_window)
    return VerifiedWindowDeadlineCatalog(
        window_start_date=WINDOW_START_DATE,
        window_end_date=WINDOW_END_DATE,
        ten_week_school_count=ten_week_count,
        total_supported_school_count=len(SUPPORTED_UNIVERSITIES),
        last_checked_at=max(card.paper_deadline.last_checked_at for card in items),
        items=items,
    )


def build_school_window_ics(school: str) -> tuple[str, str]:
    """Build a public, zero-login iCalendar (.ics) file with deadlines, sub-tasks, and VALARM."""
    card = get_verified_school_window_card(school)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//UniWay Taiwan//Verified Exchange Window Deadlines//ZH-TW",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape_ics(f'UniWay {card.short_name} 交換截止日與防漏支線任務')}",
        "X-WR-TIMEZONE:Asia/Taipei",
    ]
    reminder_days = (14, 7, 3, 1, 0)

    for subtask in card.subtasks:
        start = datetime.strptime(subtask.due_date, "%Y-%m-%d").date()
        end = start + timedelta(days=1)
        schedule = [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{end:%Y%m%d}"]
        if (card.school_id in CATALOG_IDS and card.primary_deadline_at
                and subtask.id == f"{card.school_id}-subtask-deadline"):
            # A timed deadline is a point in time. An all-day event would alert at midnight.
            schedule = [f"DTSTART:{card.primary_deadline_at.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"]
        description = (
            f"{subtask.note}\n"
            f"校內線上報名截止日：{card.online_deadline.value_text}\n"
            f"紙本繳件截止日／規定：{card.paper_deadline.value_text}\n"
            f"讀書計畫字數／頁數上限：{card.study_plan_limit.value_text}\n"
            f"官方來源：{subtask.source_url}\n"
            f"最後查核日期：{subtask.last_checked_at}"
        )
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{_escape_ics(subtask.id)}@uniway.tw",
                f"DTSTAMP:{stamp}",
                *schedule,
                f"SUMMARY:{_escape_ics(subtask.title)}",
                f"DESCRIPTION:{_escape_ics(description)}",
                f"URL:{_escape_ics(subtask.source_url)}",
            ]
        )
        for days in reminder_days:
            trigger = f"-P{days}D" if days > 0 else "PT0M"
            lines.extend(
                [
                    "BEGIN:VALARM",
                    f"TRIGGER:{trigger}",
                    "ACTION:DISPLAY",
                    f"DESCRIPTION:{_escape_ics(subtask.title)}",
                    "END:VALARM",
                ]
            )
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    filename = f"uniway-{card.school_id}-exchange-deadlines.ics"
    content = "\r\n".join(lines) + "\r\n"
    return filename, content
