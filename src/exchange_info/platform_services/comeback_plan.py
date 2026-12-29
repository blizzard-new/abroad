"""Module 4 — 落選復活計畫 (Comeback Plan).

Helps students who were not matched in the first selection round immediately
audit language test validity, reuse already-written application documents, and
execute 4 honest, officially grounded recovery tracks without ever fabricating
open second-round quotas.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from ..cgu_demo_content import (
    CGU_NAVIGATOR_REGULATION_URL,
    CGU_SELECTION_GUIDE_URL,
    CGU_SHORT_TERM_REGULATION_URL,
)
from ..university_registry import UniversityProfile, require_university
from ..verified_window_deadlines import get_verified_school_window_card
from .store_b import normalize_text, taipei_today

SEASON_PASS_RENEWAL_PRICE_NTD = 490
SEASON_PASS_DURATION_DAYS = 120
SECOND_ROUND_UNCONFIRMED_QUOTA_LABEL = "依母校國際處二招公告確認"
PARTNER_REFERRAL_DISCLOSURE_LABEL = "合作轉介｜含轉介分潤"
PARTNER_REFERRAL_DISCLOSURE_NOTE = (
    "本方案含合作暑期課程與語言學校轉介連結，透過 UniWay 諮詢或報名可能產生轉介分潤，"
    "不影響你的學費與價格；本站不會未經同意向外部機構傳送你的個人資料。"
)

LanguageTestType = Literal[
    "toefl_ibt",
    "ielts",
    "toeic",
    "jlpt",
    "topik",
    "delf",
    "goethe",
]

ExistingDocumentType = Literal[
    "study_plan",
    "cv",
    "autobiography",
    "recommendation",
    "transcript",
    "other",
]

ExistingDocumentStatus = Literal[
    "draft",
    "ready",
    "submitted",
    "needs_revision",
]

RecoveryTrackId = Literal[
    "second_round_remaining",
    "visiting_student",
    "next_cycle",
    "summer_and_language_referral",
]

_TEST_TYPE_ALIASES: dict[str, LanguageTestType] = {
    "toefl": "toefl_ibt",
    "toefl_ibt": "toefl_ibt",
    "toeflibt": "toefl_ibt",
    "toefl ibt": "toefl_ibt",
    "ielts": "ielts",
    "ielts academic": "ielts",
    "toeic": "toeic",
    "jlpt": "jlpt",
    "topik": "topik",
    "delf": "delf",
    "dalf": "delf",
    "delf/dalf": "delf",
    "goethe": "goethe",
    "goethe-zertifikat": "goethe",
    "goethe_zertifikat": "goethe",
}

_DOC_TYPE_ALIASES: dict[str, ExistingDocumentType] = {
    "study_plan": "study_plan",
    "studyplan": "study_plan",
    "讀書計畫": "study_plan",
    "研修計畫": "study_plan",
    "cv": "cv",
    "resume": "cv",
    "履歷": "cv",
    "autobiography": "autobiography",
    "bio": "autobiography",
    "自傳": "autobiography",
    "recommendation": "recommendation",
    "recommendation_letter": "recommendation",
    "推薦信": "recommendation",
    "推薦函": "recommendation",
    "transcript": "transcript",
    "成績單": "transcript",
    "other": "other",
}

_LANGUAGE_RULES: dict[LanguageTestType, dict[str, Any]] = {
    "toefl_ibt": {
        "display_name": "TOEFL iBT",
        "validity_years": 2,
        "validity_label": "自測驗日起 2 年有效",
        "institution_note": "多數母校與姊妹校要求送件或入學時仍在 2 年效期內，請核對簡章基準日。",
    },
    "ielts": {
        "display_name": "IELTS Academic",
        "validity_years": 2,
        "validity_label": "自測驗日起 2 年有效",
        "institution_note": "官方成績單效期為 2 年；若申請英國全學年交換請確認是否需 UKVI 組別。",
    },
    "toeic": {
        "display_name": "TOEIC 多益",
        "validity_years": 2,
        "validity_label": "自測驗日起 2 年有效",
        "institution_note": "部分台灣母校校內初審採計 2 年內多益成績，但歐美日韓多數姊妹校可能另要求 TOEFL/IELTS。",
    },
    "topik": {
        "display_name": "TOPIK 韓國語能力試驗",
        "validity_years": 2,
        "validity_label": "自成績公布／測驗日起 2 年有效",
        "institution_note": "TOPIK 有效期限為 2 年（確切到期日依官方成績單所載為準），跨梯次重投請提早確認場次。",
    },
    "jlpt": {
        "display_name": "JLPT 日本語能力試驗",
        "validity_years": None,
        "validity_label": "官方成績永久有效（無期限）",
        "institution_note": "JLPT 證書無官方到期日，惟少數姊妹校或母校可能另訂近 2–3 年內取得之規範，請依當期簡章確認。",
    },
    "delf": {
        "display_name": "DELF / DALF 法語檢定",
        "validity_years": None,
        "validity_label": "官方文憑終身有效（無期限）",
        "institution_note": "DELF/DALF 文憑永久有效；部分法國高等學院若要求近期檢定請以該校公告為準。",
    },
    "goethe": {
        "display_name": "Goethe-Zertifikat 歌德德語檢定",
        "validity_years": None,
        "validity_label": "官方證書無期限（惟部分大學要求 2 年內成績）",
        "institution_note": "歌德證書本身無到期日，但德國大學常建議或要求 2 年內取得；重投前請確認接待校規定。",
    },
}

_DOC_REUSE_TEMPLATES: dict[ExistingDocumentType, dict[str, Any]] = {
    "study_plan": {
        "label": "讀書計畫／研修計畫",
        "reusability_level": "targeted_rewrite",
        "reusable_ratio_hint": "約 65–75% 核心動機與職涯主軸可直接沿用",
        "reuse_strategy": "保留個人背景、學業目標與返國應用段落，僅將『目標學校課程與師資對照』抽換為二招／訪問生／下梯次新志願。",
        "recommended_updates": [
            "對照母校最新字數／頁數規定微調篇幅，避免因跨梯次或跨管道格式差異被扣分",
            "補上 2–3 門新目標校當期真實開設課程代碼與抵免方向",
        ],
        "applicable_tracks": ["second_round_remaining", "visiting_student", "next_cycle"],
    },
    "cv": {
        "label": "中／英文履歷表（CV）",
        "reusability_level": "direct_reuse",
        "reusable_ratio_hint": "約 90% 可直接沿用",
        "reuse_strategy": "直接沿用現有排版與經歷結構，只需補入最近一學期專案、實習、社團或最新 GPA。",
        "recommended_updates": [
            "更新最新一學期修課成果或專題作品連結",
            "確認檔案尺寸與 PDF 命名符合母校／訪問生收件規則",
        ],
        "applicable_tracks": [
            "second_round_remaining",
            "visiting_student",
            "next_cycle",
            "summer_and_language_referral",
        ],
    },
    "autobiography": {
        "label": "自傳（Autobiography）",
        "reusability_level": "light_edit",
        "reusable_ratio_hint": "約 80% 可直接沿用",
        "reuse_strategy": "個人成長與主修脈絡無須重寫，僅微調結尾與跨文化適應段落以呼應新目標國家／地區。",
        "recommended_updates": [
            "將結尾『為何選擇此交換國家／學校』改寫為新志願區域定位",
            "檢查是否符合新梯次中英文版本與總頁數限制",
        ],
        "applicable_tracks": ["second_round_remaining", "visiting_student", "next_cycle"],
    },
    "recommendation": {
        "label": "師長推薦信",
        "reusability_level": "light_edit",
        "reusable_ratio_hint": "原內容架構高度可沿用（僅須請師長更新日期與收件對象）",
        "reuse_strategy": "無須重新拜託全新推薦人；禮貌聯繫原師長說明改投二招、自費訪問生或下一梯次，請老師更新抬頭與簽署日期即可。",
        "recommended_updates": [
            "確認母校二招或目標訪問生計畫是否需要重新上傳／彌封簽名",
            "附上你更新後的 CV 與新志願清單，減少師長修改時間",
        ],
        "applicable_tracks": ["second_round_remaining", "visiting_student", "next_cycle"],
    },
    "transcript": {
        "label": "歷年成績單（含班排）",
        "reusability_level": "light_edit",
        "reusable_ratio_hint": "同梯次二招多可直接沿用；跨學期須重印含最新學期成績版",
        "reuse_strategy": "若本學期尚未結算，現有正式成績單影本通常可用於二招；待新學期成績登錄後再申請新版即可。",
        "recommended_updates": [
            "確認二招或訪問生方案是否要求英文版 GPA 或班級排名百分比",
        ],
        "applicable_tracks": [
            "second_round_remaining",
            "visiting_student",
            "next_cycle",
            "summer_and_language_referral",
        ],
    },
    "other": {
        "label": "其他有利審查／備審文件",
        "reusability_level": "direct_reuse",
        "reusable_ratio_hint": "可整理入共用備審資料夾直接沿用",
        "reuse_strategy": "作品集、證照、競賽獎狀與課外證明跨梯次皆可沿用，確認效期與掃描清晰度即可。",
        "recommended_updates": [
            "將多份有利審查附件依母校檔案大小上限整合為單一清晰 PDF",
        ],
        "applicable_tracks": [
            "second_round_remaining",
            "visiting_student",
            "next_cycle",
            "summer_and_language_referral",
        ],
    },
}


class LanguageScoreInput(BaseModel):
    test_type: LanguageTestType
    score: str = Field(min_length=1, max_length=40)
    test_date: date

    @field_validator("test_type", mode="before")
    @classmethod
    def _normalize_test_type(cls, value: Any) -> Any:
        key = normalize_text(str(value or "")).lower()
        return _TEST_TYPE_ALIASES.get(key, key)

    @field_validator("score", mode="before")
    @classmethod
    def _coerce_score(cls, value: Any) -> str:
        text = normalize_text(str(value if value is not None else ""))
        if not text:
            raise ValueError("請填寫語檢分數或級別。")
        return text


class ExistingDocumentInput(BaseModel):
    doc_type: ExistingDocumentType
    title: str = Field(min_length=1, max_length=120)
    status: ExistingDocumentStatus = "draft"
    language: str | None = Field(default=None, max_length=24)
    notes: str | None = Field(default=None, max_length=300)

    @field_validator("doc_type", mode="before")
    @classmethod
    def _normalize_doc_type(cls, value: Any) -> Any:
        key = normalize_text(str(value or "")).lower()
        return _DOC_TYPE_ALIASES.get(key, key)

    @field_validator("title", mode="before")
    @classmethod
    def _clean_title(cls, value: Any) -> str:
        return normalize_text(str(value or ""))


class ComebackPlanRequest(BaseModel):
    home_school: str | None = None
    rejected_partners: list[str] = Field(default_factory=list, max_length=20)
    language_tests: list[LanguageScoreInput] = Field(default_factory=list, max_length=15)
    existing_documents: list[ExistingDocumentInput] = Field(default_factory=list, max_length=25)
    preferred_regions: list[str] = Field(default_factory=list, max_length=12)
    reference_date: date | None = None

    @field_validator("rejected_partners", "preferred_regions", mode="before")
    @classmethod
    def _clean_string_list(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            items = [value]
        else:
            items = list(value)
        cleaned: list[str] = []
        for item in items:
            text = normalize_text(str(item or ""))
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned


class LanguageValidityResult(BaseModel):
    test_type: LanguageTestType
    display_name: str
    score: str
    test_date: str
    is_permanent: bool
    validity_rule: str
    expires_on: str | None = None
    days_until_expiry: int | None = None
    still_valid: bool
    valid_for_second_round: bool
    reusable_for_next_cycle: bool
    status_label: str
    action_advice: str
    institution_note: str


class ReusableDocumentItem(BaseModel):
    doc_type: ExistingDocumentType
    doc_type_label: str
    original_title: str
    original_status: ExistingDocumentStatus
    reusability_level: Literal["direct_reuse", "light_edit", "targeted_rewrite"]
    reusable_ratio_hint: str
    reuse_strategy: str
    recommended_updates: list[str]
    applicable_tracks: list[RecoveryTrackId]


class SeasonPassRenewalOption(BaseModel):
    product_name: str = "申請季通行證（Season Pass）續購"
    price_ntd: int = SEASON_PASS_RENEWAL_PRICE_NTD
    duration_days: int = SEASON_PASS_DURATION_DAYS
    billing_note: str = "單季一次付費（4 個月／120 天），無自動扣款"
    benefits: list[str]
    checkout_path: str = "/services#credit-map"


class RecoveryTrack(BaseModel):
    track_id: RecoveryTrackId
    title: str
    subtitle: str
    priority_order: int
    quota_status_label: str
    target_timeline_label: str
    summary: str
    action_steps: list[str]
    reusable_doc_types: list[ExistingDocumentType]
    official_source_title: str
    official_source_url: str
    last_checked_at: str
    estimated_cost_note: str
    is_partner_referral: bool = False
    disclosure_label: str | None = None
    disclosure_note: str | None = None
    season_pass_renewal: SeasonPassRenewalOption | None = None


class ComebackPlanResponse(BaseModel):
    home_school_id: str
    home_school_name: str
    home_short_name: str
    home_official_url: str
    reference_date: str
    second_round_target_date: str
    next_cycle_target_date: str
    rejected_partners: list[str]
    preferred_regions: list[str]
    school_window_summary: dict[str, Any]
    language_validity: list[LanguageValidityResult]
    reusable_documents: list[ReusableDocumentItem]
    recovery_tracks: list[RecoveryTrack]
    honesty_notice: str


def _add_years(anchor: date, years: int) -> date:
    try:
        return anchor.replace(year=anchor.year + years)
    except ValueError:
        # Handle Feb 29 -> Feb 28 in non-leap years.
        return anchor.replace(year=anchor.year + years, day=28)


def _evaluate_language_test(
    item: LanguageScoreInput,
    *,
    reference_date: date,
    second_round_target: date,
    next_cycle_target: date,
) -> LanguageValidityResult:
    rule = _LANGUAGE_RULES[item.test_type]
    years = rule["validity_years"]

    if years is None:
        return LanguageValidityResult(
            test_type=item.test_type,
            display_name=rule["display_name"],
            score=item.score,
            test_date=item.test_date.isoformat(),
            is_permanent=True,
            validity_rule=rule["validity_label"],
            expires_on=None,
            days_until_expiry=None,
            still_valid=True,
            valid_for_second_round=True,
            reusable_for_next_cycle=True,
            status_label="永久有效（無期限）",
            action_advice=(
                "官方成績無期限，可直接沿用於二招、訪問生與下一梯次；"
                "送件前仍請確認個別接待校是否限定近 2–3 年內測驗。"
            ),
            institution_note=rule["institution_note"],
        )

    expiry = _add_years(item.test_date, years)
    days_left = (expiry - reference_date).days
    still_valid = expiry >= reference_date
    valid_second_round = expiry >= second_round_target
    reusable_next = expiry >= next_cycle_target

    if not still_valid:
        status_label = "已過期（須重考）"
        action_advice = (
            f"成績已於 {expiry.isoformat()} 屆滿 2 年效期，無法直接用於新申請；"
            "請立即預約最近一場測驗，並優先確認母校二招是否接受先繳報考證明。"
        )
    elif not valid_second_round:
        status_label = "即將到期（恐不及二招）"
        action_advice = (
            f"成績將於 {expiry.isoformat()} 到期（距今僅剩 {days_left} 天），"
            f"早於二招評估基準日 {second_round_target.isoformat()}，建議立即安排重考備援。"
        )
    elif not reusable_next:
        status_label = "當期有效，但下梯次前將過期"
        action_advice = (
            f"成績有效至 {expiry.isoformat()}，可直接沿用於第二輪甄選或自費訪問生；"
            f"但將於下一梯次基準日（{next_cycle_target.isoformat()}）前到期，若走下梯次重投須提早排程重考。"
        )
    else:
        status_label = "效期充裕（可跨梯次沿用）"
        action_advice = (
            f"成績有效至 {expiry.isoformat()}（尚餘 {days_left} 天），"
            "可同時直接沿用於第二輪、自費訪問生與下一梯次重投，無須重考。"
        )

    return LanguageValidityResult(
        test_type=item.test_type,
        display_name=rule["display_name"],
        score=item.score,
        test_date=item.test_date.isoformat(),
        is_permanent=False,
        validity_rule=rule["validity_label"],
        expires_on=expiry.isoformat(),
        days_until_expiry=days_left,
        still_valid=still_valid,
        valid_for_second_round=valid_second_round,
        reusable_for_next_cycle=reusable_next,
        status_label=status_label,
        action_advice=action_advice,
        institution_note=rule["institution_note"],
    )


def _build_reusable_documents(
    existing_documents: list[ExistingDocumentInput],
    study_plan_rule_text: str,
) -> list[ReusableDocumentItem]:
    items: list[ReusableDocumentItem] = []
    for doc in existing_documents:
        template = _DOC_REUSE_TEMPLATES[doc.doc_type]
        updates = list(template["recommended_updates"])
        if doc.doc_type == "study_plan" and study_plan_rule_text:
            updates.insert(0, f"核對母校現行讀書計畫規範：{study_plan_rule_text}")
        if doc.status == "needs_revision":
            updates.insert(0, "此份文件目前標記為『待修改』，建議優先補強缺失段落後再送出。")
        items.append(
            ReusableDocumentItem(
                doc_type=doc.doc_type,
                doc_type_label=template["label"],
                original_title=doc.title,
                original_status=doc.status,
                reusability_level=template["reusability_level"],
                reusable_ratio_hint=template["reusable_ratio_hint"],
                reuse_strategy=template["reuse_strategy"],
                recommended_updates=updates,
                applicable_tracks=list(template["applicable_tracks"]),
            )
        )
    return items


def _resolve_target_dates(
    reference_date: date,
    primary_deadline_date: str | None,
    window_status: str,
) -> tuple[date, date]:
    second_round_target = reference_date + timedelta(days=45)
    if primary_deadline_date and window_status in ("open", "upcoming"):
        try:
            parsed = date.fromisoformat(primary_deadline_date)
            if parsed >= reference_date:
                second_round_target = parsed
        except ValueError:
            pass
    next_cycle_target = reference_date + timedelta(days=180)
    return second_round_target, next_cycle_target


def _build_recovery_tracks(
    uni: UniversityProfile,
    card: Any,
    *,
    rejected_partners: list[str],
    preferred_regions: list[str],
    language_results: list[LanguageValidityResult],
    reusable_docs: list[ReusableDocumentItem],
    second_round_target: date,
    next_cycle_target: date,
) -> list[RecoveryTrack]:
    reusable_doc_types: list[ExistingDocumentType] = list(
        dict.fromkeys(item.doc_type for item in reusable_docs)
    ) or ["study_plan", "cv", "autobiography"]

    expiring_for_next = [
        r for r in language_results if not r.reusable_for_next_cycle
    ]
    valid_tests = [r for r in language_results if r.still_valid]

    region_hint = "、".join(preferred_regions) if preferred_regions else "不限地區（依可銜接學期與語言門檻篩選）"
    rejected_note = (
        f"避開上一輪未錄取的 {', '.join(rejected_partners)} 單一熱門瓶頸，"
        if rejected_partners
        else ""
    )

    # Track 1: Second round & remaining quotas (strictly honest — never invent open seats!)
    second_round_steps = [
        f"立即查閱 {uni.school_name} 國際處最新公告（{card.online_deadline.source_url}），確認本學期是否開放二招、二階志願異動或遞補名單。",
        f"{rejected_note}改鎖定 {region_hint} 內仍接受現有語檢門檻的合作校，避免重複擠向同語組超額名額。",
        "直接沿用已寫好的 CV、自傳與推薦信，僅針對新志願調整讀書計畫課程對照段落，縮短補投時間。",
    ]
    if any(not r.valid_for_second_round for r in language_results):
        second_round_steps.append(
            "注意：你有語檢成績已過期或將於二招前到期，請先確認母校二招是否允許補繳新成績單或改用其他有效語檢。"
        )
    second_round_summary = (
        f"根據 {uni.short_name} 最近查核紀錄（{card.online_deadline.last_checked_at}）：{card.window_badge}。"
        "實際二招／遞補名額變動極快且依母校當期公告為準，本平台絕不預估或編造未公告之剩餘席次。"
    )
    track_1 = RecoveryTrack(
        track_id="second_round_remaining",
        title="第二輪甄選與剩餘名額",
        subtitle="最快補位路徑・直接複用現有備審",
        priority_order=1,
        quota_status_label=SECOND_ROUND_UNCONFIRMED_QUOTA_LABEL,
        target_timeline_label=f"預計檢核基準：{second_round_target.isoformat()}（實際日期待母校公告）",
        summary=second_round_summary,
        action_steps=second_round_steps,
        reusable_doc_types=[d for d in reusable_doc_types if d != "other"] or ["study_plan", "cv"],
        official_source_title=card.online_deadline.source_title,
        official_source_url=card.online_deadline.source_url,
        last_checked_at=card.online_deadline.last_checked_at,
        estimated_cost_note="比照母校校級交換免外校學費原則（仍須繳母校學雜費與海外生活費，實際依簡章為準）。",
        is_partner_referral=False,
        disclosure_label=None,
        disclosure_note=None,
    )

    # Track 2: Visiting Student (self-funded)
    visiting_url = CGU_NAVIGATOR_REGULATION_URL if uni.id == "cgu" else uni.official_url
    visiting_title = (
        "長庚大學領航者補助作業要點（含自費研修補助規範）"
        if uni.id == "cgu"
        else f"{uni.school_name} 國際事務處赴外研修公告"
    )
    visiting_steps = [
        f"針對 {region_hint} 鎖定開放國際『Visiting Student / Study Abroad（自費訪問生）』入學的海外大學，繞過校內交換名額瓶頸。",
        f"送件前先向 {uni.short_name} 國際處與系辦確認『自費出國研修』之休學／保留學籍規定與返國學分採認流程。",
        "沿用既有的中英文履歷、成績單與推薦信，並以有效語檢直接向目標海外大學國際處遞件。",
    ]
    if uni.id == "cgu":
        visiting_steps.append(
            "長庚大學同學可核對《領航者補助作業要點（2B00004）》，確認自費研修是否符合地區補助資格（第一類上限 NT$75,000／學期、第二類 NT$60,000／學期）。"
        )
    track_2 = RecoveryTrack(
        track_id="visiting_student",
        title="自費訪問生方案（Visiting Student）",
        subtitle="不受母校交換名額限制・直申海外大學一學期修課",
        priority_order=2,
        quota_status_label="依各目標海外大學自費訪問生招生簡章確認",
        target_timeline_label=f"建議於 {second_round_target.isoformat()} 前完成目標校獨立申請截止日盤點",
        summary=(
            "若不想延後出國時程且預算允許，可以自費訪問生身分直接申請海外大學一學期課程，"
            "保留學分抵免機會，不受台灣母校交換名額上限拘束。"
        ),
        action_steps=visiting_steps,
        reusable_doc_types=reusable_doc_types,
        official_source_title=visiting_title,
        official_source_url=visiting_url,
        last_checked_at=card.online_deadline.last_checked_at,
        estimated_cost_note="須自付海外大學訪問生學費與生活費；出發前可查核母校自費研修補助或教育部補助是否適用。",
        is_partner_referral=False,
        disclosure_label=None,
        disclosure_note=None,
    )

    # Track 3: Next cycle + Season Pass NT$490 renewal
    next_cycle_steps = [
        f"鎖定 {uni.short_name} 下一梯次甄選（預估檢核基準 {next_cycle_target.isoformat()}，正式日期依國際處新簡章為準）。",
        "重新盤點志願梯隊（夢幻 1 所＋穩健 2 所＋保底 1 所），避免再度集中在單一高競爭合作校。",
        "檢視本學期成績與課外實績，並以『文件健檢站』逐項對齊母校簡章字數與目標校課程對照。",
    ]
    if expiring_for_next:
        names = "、".join(f"{r.display_name}（到期：{r.expires_on or '已過期'}）" for r in expiring_for_next)
        next_cycle_steps.insert(
            1,
            f"優先重考語檢：{names} 無法涵蓋下一梯次基準日，請至少提前 60 天完成報考。",
        )
    elif valid_tests:
        names = "、".join(r.display_name for r in valid_tests)
        next_cycle_steps.insert(
            1,
            f"語檢優勢延續：{names} 效期涵蓋下一梯次，可省下重考費用並將時間投入拉高 GPA 與強化讀書計畫。",
        )
    season_pass_option = SeasonPassRenewalOption(
        product_name="申請季通行證（Season Pass）續購",
        price_ntd=SEASON_PASS_RENEWAL_PRICE_NTD,
        duration_days=SEASON_PASS_DURATION_DAYS,
        billing_note="NT$490／整個申請季（4 個月＝120 天），免自動續扣",
        benefits=[
            "完整解鎖跨校『學分抵免地圖』之課綱對照筆記與駁回原因避雷紀錄",
            "匯出跨校抵免清單 CSV 與下一梯次母校簡章截止日追蹤",
            "搭配既有備審草稿無縫銜接下一梯次志願佈局",
        ],
        checkout_path="/services#credit-map",
    )
    track_3 = RecoveryTrack(
        track_id="next_cycle",
        title="下一梯次重投排程（含申請季通行證續購）",
        subtitle="以本輪已寫完的備審為起點・補強 GPA 與志願配置",
        priority_order=3,
        quota_status_label="依母校國際處下一梯次正式簡章公告確認",
        target_timeline_label=f"下一梯次準備檢核基準：{next_cycle_target.isoformat()}",
        summary=(
            f"把本次準備的語檢與文件轉化為領先優勢，提前 4–6 個月優化 {uni.short_name} 下一梯次志願順序與備審品質，"
            f"並可選購申請季通行證續購（NT${SEASON_PASS_RENEWAL_PRICE_NTD}／4 個月）完整解鎖抵免資料庫。"
        ),
        action_steps=next_cycle_steps,
        reusable_doc_types=reusable_doc_types,
        official_source_title=f"{uni.school_name} 國際事務處官方交換生專頁",
        official_source_url=CGU_SELECTION_GUIDE_URL if uni.id == "cgu" else uni.official_url,
        last_checked_at=card.online_deadline.last_checked_at,
        estimated_cost_note=(
            f"校級交換仍享免外校學費資格；若需解鎖站內完整抵免筆記，可選購申請季通行證 NT${SEASON_PASS_RENEWAL_PRICE_NTD}／季。"
        ),
        is_partner_referral=False,
        disclosure_label=None,
        disclosure_note=None,
        season_pass_renewal=season_pass_option,
    )

    # Track 4: Summer programs & language school referral (explicit affiliate disclosure)
    summer_source_url = CGU_SHORT_TERM_REGULATION_URL if uni.id == "cgu" else uni.official_url
    summer_source_title = (
        "長庚大學補助學生參加境外短期學分課程作業要點（規章編號 2B00010）"
        if uni.id == "cgu"
        else f"{uni.school_name} 國際事務處短期交流／暑期課程專頁"
    )
    summer_steps = [
        f"先查 {uni.short_name} 校內公告之姊妹校暑期學分課程（Summer School），確認能否採認 1–3 學分與短期補助資格。",
        f"若目標為 {region_hint} 語言衝刺，可評估 4–8 週海外大學附設語言中心或合作語言學校，銜接下梯次語檢門檻。",
        "諮詢合作轉介方案前，務必逐項核對課程總費用、退費規定、住宿與簽證長度。",
    ]
    if uni.id == "cgu":
        summer_steps.insert(
            1,
            "長庚同學符合《境外短期學分課程作業要點（2B00010）》可透過系所／教師專案申請上限 NT$30,000（班排前 30% 上限 NT$40,000）補助。",
        )
    track_4 = RecoveryTrack(
        track_id="summer_and_language_referral",
        title="暑期課程與語言學校方案",
        subtitle="寒暑假短期出國修課或衝刺語言・為下梯次加分",
        priority_order=4,
        quota_status_label="依各暑期學分課程與合作語言機構當期梯次公告確認",
        target_timeline_label="建議於寒暑假出發前 60–90 天完成課程與短期簽證評估",
        summary=(
            "利用寒暑假參加海外大學暑期學分班或語言強化課程，累積跨文化修課實績並衝刺下一梯次語檢分數。"
            "本路徑包含外部語言學校與暑期專案合作轉介資訊，均已明確標示合作分潤關係。"
        ),
        action_steps=summer_steps,
        reusable_doc_types=["cv", "transcript"],
        official_source_title=summer_source_title,
        official_source_url=summer_source_url,
        last_checked_at=card.online_deadline.last_checked_at,
        estimated_cost_note="依 4–8 週課程學費、機票與住宿實際報價計算；合作轉介連結不增加學生原價。",
        is_partner_referral=True,
        disclosure_label=PARTNER_REFERRAL_DISCLOSURE_LABEL,
        disclosure_note=PARTNER_REFERRAL_DISCLOSURE_NOTE,
    )

    return [track_1, track_2, track_3, track_4]


def generate_comeback_plan(request: ComebackPlanRequest) -> ComebackPlanResponse:
    """Build an honest, structured 4-track comeback plan using verified university data."""
    uni = require_university(request.home_school)
    card = get_verified_school_window_card(uni.id)
    ref_date = request.reference_date or taipei_today()

    second_round_target, next_cycle_target = _resolve_target_dates(
        ref_date,
        card.primary_deadline_date,
        card.window_status,
    )

    language_results = [
        _evaluate_language_test(
            test_item,
            reference_date=ref_date,
            second_round_target=second_round_target,
            next_cycle_target=next_cycle_target,
        )
        for test_item in request.language_tests
    ]

    reusable_docs = _build_reusable_documents(
        request.existing_documents,
        card.study_plan_limit.value_text,
    )

    tracks = _build_recovery_tracks(
        uni,
        card,
        rejected_partners=request.rejected_partners,
        preferred_regions=request.preferred_regions,
        language_results=language_results,
        reusable_docs=reusable_docs,
        second_round_target=second_round_target,
        next_cycle_target=next_cycle_target,
    )

    school_window_summary = {
        "window_status": card.window_status,
        "window_badge": card.window_badge,
        "cycle_label": card.cycle_label,
        "primary_deadline_date": card.primary_deadline_date,
        "online_deadline_text": card.online_deadline.value_text,
        "paper_deadline_text": card.paper_deadline.value_text,
        "study_plan_limit_text": card.study_plan_limit.value_text,
        "source_title": card.online_deadline.source_title,
        "source_url": card.online_deadline.source_url,
        "last_checked_at": card.online_deadline.last_checked_at,
    }

    return ComebackPlanResponse(
        home_school_id=uni.id,
        home_school_name=uni.school_name,
        home_short_name=uni.short_name,
        home_official_url=uni.official_url,
        reference_date=ref_date.isoformat(),
        second_round_target_date=second_round_target.isoformat(),
        next_cycle_target_date=next_cycle_target.isoformat(),
        rejected_partners=list(request.rejected_partners),
        preferred_regions=list(request.preferred_regions),
        school_window_summary=school_window_summary,
        language_validity=language_results,
        reusable_documents=reusable_docs,
        recovery_tracks=tracks,
        honesty_notice=(
            "UniWay 僅引用各校官方公開簡章與查核紀錄，絕不編造第二輪剩餘名額或錄取率；"
            "二招席次、自費訪問生名額與補助條件請務必以母校國際處及目標校最新公告為準。"
        ),
    )
