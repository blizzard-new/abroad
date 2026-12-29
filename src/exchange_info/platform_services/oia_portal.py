"""Module 6 — 國際處後台 (University OIA Self-Service Portal & Anonymous Analytics).

Provides a self-service maintenance portal for every supported university in
``SUPPORTED_UNIVERSITIES``, with Chang Gung University (``cgu``) configured as
an out-of-the-box pilot partner using strictly official metadata from
``university_registry``, ``verified_window_deadlines``, ``cgu_1161_intake``,
and ``cgu_demo_content``.

Privacy invariant:
- Analytics store ONLY aggregate integer counters keyed by safe category slugs.
- ZERO student IDs, names, emails, or verbatim free-text queries are ever
  stored or returned.
- Per-category counts below ``MIN_ANONYMITY_COUNT`` are masked in dashboard
  responses to prevent re-identification.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from .. import cgu_1161_intake
from ..cgu_demo_content import (
    CGU_NAVIGATOR_REGULATION_URL,
    CGU_REQUIRED_DOCUMENTS,
    CGU_SELECTION_GUIDE_URL,
    CGU_SUBSIDY_PAGE_URL,
)
from ..university_registry import SUPPORTED_UNIVERSITIES, UniversityProfile, require_university
from ..verified_window_deadlines import get_verified_school_window_card
from .store_b import (
    assert_no_identity_documents,
    assert_no_public_contact_or_bank_scam,
    load_core_b_state,
    mutate_core_b_state,
    normalize_lookup_key,
    normalize_text,
    utc_now_iso,
)

MIN_ANONYMITY_COUNT = 5
PILOT_SCHOOL_IDS: frozenset[str] = frozenset({"cgu"})
STANDARD_ANNUAL_PRICE_NTD = 48000

PartnerQuotaStatus = Literal["open", "closed", "waitlist"]
SignalKind = Literal["faq", "document_gap"]

_SIGNAL_KIND_ALIASES: dict[str, SignalKind] = {
    "faq": "faq",
    "faq_cluster": "faq",
    "faq_clusters": "faq",
    "document_gap": "document_gap",
    "doc_gap": "document_gap",
    "document_check": "document_gap",
    "document_issue": "document_gap",
}

_SAFE_CATEGORY_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")

FAQ_CATEGORY_LABELS: dict[str, str] = {
    "deadline": "申請截止時間與繳件方式",
    "required_documents": "校內應備文件與成績單排名",
    "language_requirement": "語文檢定門檻與效期認定",
    "scholarship": "出國補助與學海系列獎學金",
    "partner_quota": "姊妹校當期名額與志願數",
    "credit_transfer": "學分預審與返國抵免規定",
    "eligibility": "學業平均／GPA 與年級資格",
    "housing_and_visa": "住宿申請、簽證與保險時程",
    "other": "其他交換行政問題",
}

DOCUMENT_GAP_CATEGORY_LABELS: dict[str, str] = {
    "word_limit": "讀書計畫字數／頁數超出或不足",
    "signature_missing": "申請表／同意書缺少師長或家長簽章",
    "blank_fields": "申請表必填欄位漏填或格式未完",
    "missing_course_mapping": "讀書計畫未附姊妹校修課對照",
    "file_format_or_size": "PDF 合併格式或檔案大小超過上限",
    "language_proof_expired": "語檢成績單即將過期或缺報考證明",
    "transcript_rank_missing": "中文歷年成績單未含班級排名百分比",
    "other": "其他文件預檢提醒項目",
}


class OiaBrochureUpdateCreate(BaseModel):
    entry_key: str = Field(default="home_brochure", min_length=1, max_length=80)
    partner_school: str | None = Field(default=None, max_length=120)
    application_deadline: str | None = Field(default=None, max_length=160)
    partner_quota_status: PartnerQuotaStatus | None = None
    study_plan_limit: str | None = Field(default=None, max_length=300)
    official_notice_note: str | None = Field(default=None, max_length=600)
    official_notice_url: str | None = Field(default=None, max_length=300)

    @field_validator(
        "entry_key",
        "partner_school",
        "application_deadline",
        "study_plan_limit",
        "official_notice_note",
        "official_notice_url",
        mode="before",
    )
    @classmethod
    def _clean_optional_text(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = normalize_text(str(value))
        return cleaned or None

    @field_validator("official_notice_url")
    @classmethod
    def _validate_https_url(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("https://"):
            raise ValueError("官方公告連結必須為有效的 https:// 網址。")
        return value


class OiaBrochureEntry(BaseModel):
    entry_key: str
    partner_school: str | None = None
    application_deadline: str | None = None
    partner_quota_status: PartnerQuotaStatus | None = None
    study_plan_limit: str | None = None
    official_notice_note: str | None = None
    official_notice_url: str | None = None
    verified_by_oia: bool = False
    updated_by_officer: str | None = None
    updated_at: str | None = None
    revision_number: int = 0


class OiaRevisionRecord(BaseModel):
    revision_id: str
    revision_number: int
    school_id: str
    entry_key: str
    officer_id: str
    changes: dict[str, Any]
    recorded_at: str


class OiaInstitutionalSubscription(BaseModel):
    school_id: str
    school_name: str
    annual_plan_tier: Literal[
        "pilot_partner",
        "standard_annual",
        "campus_enterprise",
        "unsubscribed_preview",
    ]
    license_status: Literal["pilot_active", "active", "preview"]
    billing_cycle: Literal["annual"] = "annual"
    annual_list_price_ntd: int
    effective_annual_fee_ntd: int
    summary: str
    included_capabilities: list[str]


class AnonymousStatItem(BaseModel):
    category: str
    label: str
    count: int | None = None
    suppressed: bool
    display_count: str
    min_anonymity_count: int = MIN_ANONYMITY_COUNT


class AnonymousSignalReceipt(BaseModel):
    school_id: str
    kind: SignalKind
    category: str
    category_label: str
    recorded: bool = True
    meets_anonymity_threshold: bool
    min_anonymity_count: int = MIN_ANONYMITY_COUNT


class OiaDashboardResponse(BaseModel):
    school_id: str
    school_name: str
    short_name: str
    official_url: str
    partner_count_hint: int
    supported_school_count: int
    is_pilot_school: bool
    subscription: OiaInstitutionalSubscription
    base_brochure: dict[str, Any]
    effective_brochure: dict[str, Any]
    brochure_entries: list[OiaBrochureEntry]
    revision_history: list[OiaRevisionRecord]
    min_anonymity_count: int = MIN_ANONYMITY_COUNT
    privacy_notice: str
    total_faq_signals: int
    total_document_gap_signals: int
    anonymous_faq_clusters: list[AnonymousStatItem]
    anonymous_document_gap_stats: list[AnonymousStatItem]


def _build_subscription_info(uni: UniversityProfile) -> OiaInstitutionalSubscription:
    if uni.id in PILOT_SCHOOL_IDS:
        return OiaInstitutionalSubscription(
            school_id=uni.id,
            school_name=uni.school_name,
            annual_plan_tier="pilot_partner",
            license_status="pilot_active",
            annual_list_price_ntd=STANDARD_ANNUAL_PRICE_NTD,
            effective_annual_fee_ntd=0,
            summary=(
                f"{uni.school_name}為 UniWay 國際處後台優先試點校，試點期免收年費"
                f"（正式 B2B 機構年約標準價 NT${STANDARD_ANNUAL_PRICE_NTD:,}／年）。"
            ),
            included_capabilities=[
                "簡章截止日、讀書計畫規範與姊妹校名額狀態即時維護（加註『校方確認』標章）",
                "完整不可竄改修訂歷程（Append-Only Revision History）",
                f"去識別化匿名學生 FAQ 熱點與文件常見缺漏統計（滿 {MIN_ANONYMITY_COUNT} 筆始揭露計數）",
            ],
        )
    return OiaInstitutionalSubscription(
        school_id=uni.id,
        school_name=uni.school_name,
        annual_plan_tier="unsubscribed_preview",
        license_status="preview",
        annual_list_price_ntd=STANDARD_ANNUAL_PRICE_NTD,
        effective_annual_fee_ntd=STANDARD_ANNUAL_PRICE_NTD,
        summary=(
            f"已自動載入{uni.school_name}公開官方簡章基準資料；"
            f"開通機構年約（NT${STANDARD_ANNUAL_PRICE_NTD:,}／年）即可由承辦人員自主發布即時校方核定異動。"
        ),
        included_capabilities=[
            "公開官方簡章與時程檢視",
            "簡章與姊妹校名額自助維護與校方認證標章",
            f"匿名 FAQ 分類與文件缺漏統計報表（k-匿名門檻 {MIN_ANONYMITY_COUNT} 筆）",
        ],
    )


def _build_base_brochure(uni: UniversityProfile) -> dict[str, Any]:
    card = get_verified_school_window_card(uni.id)
    base: dict[str, Any] = {
        "school_id": uni.id,
        "school_name": uni.school_name,
        "short_name": uni.short_name,
        "official_url": uni.official_url,
        "partner_count_hint": uni.partner_count_hint,
        "cycle_label": card.cycle_label,
        "window_status": card.window_status,
        "window_badge": card.window_badge,
        "application_deadline": card.primary_deadline_date or card.online_deadline.value_text,
        "online_deadline_detail": card.online_deadline.value_text,
        "paper_submission_rule": card.paper_deadline.value_text,
        "study_plan_limit": card.study_plan_limit.value_text,
        "official_notice_url": card.online_deadline.source_url,
        "official_notice_title": card.online_deadline.source_title,
        "last_checked_at": card.online_deadline.last_checked_at,
        "verified_by_oia": False,
        "updated_by_officer": None,
        "required_documents": [],
        "official_references": [
            {
                "title": card.online_deadline.source_title,
                "url": card.online_deadline.source_url,
            }
        ],
    }
    if uni.id == "cgu":
        base["required_documents"] = [
            {"key": doc["key"], "title": doc["title"], "description": doc["description"]}
            for doc in CGU_REQUIRED_DOCUMENTS
        ]
        base["pilot_intake_note"] = cgu_1161_intake.DEADLINE
        base["official_references"] = [
            {"title": "長庚 116-1 出國交換及雙聯申請公告", "url": cgu_1161_intake.NOTICE},
            {"title": "長庚校內申請選送須知", "url": CGU_SELECTION_GUIDE_URL},
            {"title": "長庚出國研修補助說明", "url": CGU_SUBSIDY_PAGE_URL},
            {"title": "長庚領航者補助作業要點（2B00004）", "url": CGU_NAVIGATOR_REGULATION_URL},
            {"title": "長庚 116 年學海系列公告", "url": cgu_1161_intake.XUEHAI_116_NOTICE},
        ]
    return base


def _resolve_signal_kind(kind: str) -> SignalKind:
    key = normalize_text(kind).lower()
    resolved = _SIGNAL_KIND_ALIASES.get(key)
    if resolved is None:
        raise ValueError("匿名統計類型僅支援 faq 或 document_gap。")
    return resolved


def _validate_anonymous_category(kind: SignalKind, category: str) -> tuple[str, str]:
    cleaned = normalize_text(category).lower()
    if not cleaned or not _SAFE_CATEGORY_SLUG_RE.fullmatch(cleaned):
        raise ValueError(
            "匿名統計分類代碼僅允許小寫英數字與底線（例如 deadline、word_limit），禁止傳入學生姓名、信箱或自由文字。"
        )
    assert_no_public_contact_or_bank_scam(cleaned)
    labels = FAQ_CATEGORY_LABELS if kind == "faq" else DOCUMENT_GAP_CATEGORY_LABELS
    return cleaned, labels.get(cleaned, cleaned)


def record_anonymous_oia_signal(
    school_id: str,
    kind: str,
    category: str,
    *,
    data_dir: Path | str | None = None,
) -> AnonymousSignalReceipt:
    """Increment a strictly anonymous aggregate integer counter (ZERO PII ever persisted)."""
    uni = require_university(school_id)
    resolved_kind = _resolve_signal_kind(kind)
    safe_category, category_label = _validate_anonymous_category(resolved_kind, category)

    def _increment(state: dict[str, Any]) -> int:
        school_signals = state["oia_signals"].setdefault(
            uni.id,
            {"faq": {}, "document_gap": {}},
        )
        bucket = school_signals.setdefault(resolved_kind, {})
        next_count = int(bucket.get(safe_category, 0)) + 1
        bucket[safe_category] = next_count
        return next_count

    new_count = mutate_core_b_state(data_dir, _increment)
    return AnonymousSignalReceipt(
        school_id=uni.id,
        kind=resolved_kind,
        category=safe_category,
        category_label=category_label,
        recorded=True,
        meets_anonymity_threshold=new_count >= MIN_ANONYMITY_COUNT,
        min_anonymity_count=MIN_ANONYMITY_COUNT,
    )


def upsert_oia_brochure_update(
    school_id: str,
    payload: OiaBrochureUpdateCreate,
    officer_id: str,
    *,
    data_dir: Path | str | None = None,
) -> tuple[OiaBrochureEntry, OiaRevisionRecord]:
    """Upsert an OIA officer's brochure/quota update with verified_by_oia stamp & append-only history."""
    uni = require_university(school_id)
    cleaned_officer = normalize_text(officer_id)
    if not cleaned_officer:
        raise ValueError("更新簡章或名額狀態須提供承辦人員識別碼（officer_id）。")
    assert_no_identity_documents(
        cleaned_officer,
        payload.application_deadline,
        payload.study_plan_limit,
        payload.official_notice_note,
    )

    has_any_change = any(
        val is not None
        for val in (
            payload.application_deadline,
            payload.partner_quota_status,
            payload.study_plan_limit,
            payload.official_notice_note,
            payload.official_notice_url,
        )
    )
    if not has_any_change:
        raise ValueError("請至少提供一項欲更新的簡章截止日、名額狀態、讀書計畫規範或官方備註。")

    raw_entry_key = payload.entry_key or "home_brochure"
    is_explicit_home = (
        "entry_key" in payload.model_fields_set and raw_entry_key == "home_brochure"
    )
    is_home_label = bool(
        payload.partner_school and re.search(r"全校|簡章|母校", payload.partner_school)
    )
    if is_explicit_home or is_home_label:
        entry_key = "home_brochure"
    elif raw_entry_key == "home_brochure" and payload.partner_school:
        slug = normalize_lookup_key(payload.partner_school)
        entry_key = f"partner:{slug}"
    else:
        entry_key = raw_entry_key

    def _upsert(state: dict[str, Any]) -> tuple[OiaBrochureEntry, OiaRevisionRecord]:
        school_overrides = state["oia_overrides"].setdefault(uni.id, {})
        existing = dict(school_overrides.get(entry_key) or {})
        revisions_list = state["oia_revisions"].setdefault(uni.id, [])

        next_revision_number = len(revisions_list) + 1
        now_iso = utc_now_iso()

        changes: dict[str, Any] = {}
        for field_name in (
            "partner_school",
            "application_deadline",
            "partner_quota_status",
            "study_plan_limit",
            "official_notice_note",
            "official_notice_url",
        ):
            new_value = getattr(payload, field_name)
            if new_value is not None:
                existing[field_name] = new_value
                changes[field_name] = new_value

        existing["entry_key"] = entry_key
        existing["verified_by_oia"] = True
        existing["updated_by_officer"] = cleaned_officer
        existing["updated_at"] = now_iso
        existing["revision_number"] = next_revision_number

        school_overrides[entry_key] = existing

        revision_record: dict[str, Any] = {
            "revision_id": f"rev-{uni.id}-{next_revision_number:04d}-{uuid4().hex[:6]}",
            "revision_number": next_revision_number,
            "school_id": uni.id,
            "entry_key": entry_key,
            "officer_id": cleaned_officer,
            "changes": changes,
            "recorded_at": now_iso,
        }
        # Append-only revision log: never mutate or remove earlier revisions.
        revisions_list.append(revision_record)

        return (
            OiaBrochureEntry.model_validate(existing),
            OiaRevisionRecord.model_validate(revision_record),
        )

    return mutate_core_b_state(data_dir, _upsert)


def _format_anonymous_stats(
    raw_bucket: dict[str, Any],
    labels: dict[str, str],
) -> tuple[int, list[AnonymousStatItem]]:
    total = 0
    items: list[tuple[int, AnonymousStatItem]] = []
    for category, raw_val in raw_bucket.items():
        count = max(0, int(raw_val or 0))
        if count <= 0:
            continue
        total += count
        suppressed = count < MIN_ANONYMITY_COUNT
        items.append(
            (
                count,
                AnonymousStatItem(
                    category=category,
                    label=labels.get(category, category),
                    count=None if suppressed else count,
                    suppressed=suppressed,
                    display_count=(
                        f"< {MIN_ANONYMITY_COUNT}（未達匿名門檻遮罩）"
                        if suppressed
                        else str(count)
                    ),
                    min_anonymity_count=MIN_ANONYMITY_COUNT,
                ),
            )
        )
    # Sort descending by raw count (without leaking exact counts of suppressed rows).
    items.sort(key=lambda pair: (not pair[1].suppressed, pair[1].count or 0, pair[1].category), reverse=True)
    return total, [item for _, item in items]


def get_oia_dashboard(
    school_id: str = "cgu",
    *,
    data_dir: Path | str | None = None,
) -> OiaDashboardResponse:
    """Load the OIA self-service dashboard for any university in ``SUPPORTED_UNIVERSITIES``."""
    uni = require_university(school_id)
    base_brochure = _build_base_brochure(uni)
    subscription = _build_subscription_info(uni)
    state = load_core_b_state(data_dir)

    school_overrides: dict[str, dict[str, Any]] = state["oia_overrides"].get(uni.id, {})
    raw_revisions: list[dict[str, Any]] = list(state["oia_revisions"].get(uni.id, []))
    school_signals: dict[str, dict[str, Any]] = state["oia_signals"].get(
        uni.id,
        {"faq": {}, "document_gap": {}},
    )

    effective_brochure = dict(base_brochure)
    home_override = school_overrides.get("home_brochure")
    if home_override:
        for field_name in (
            "application_deadline",
            "partner_quota_status",
            "study_plan_limit",
            "official_notice_note",
            "official_notice_url",
        ):
            if home_override.get(field_name) is not None:
                effective_brochure[field_name] = home_override[field_name]
        effective_brochure["verified_by_oia"] = True
        effective_brochure["updated_by_officer"] = home_override.get("updated_by_officer")
        effective_brochure["updated_at"] = home_override.get("updated_at")
        effective_brochure["revision_number"] = home_override.get("revision_number", 0)

    brochure_entries: list[OiaBrochureEntry] = [
        OiaBrochureEntry(
            entry_key="home_brochure",
            partner_school=None,
            application_deadline=effective_brochure.get("application_deadline"),
            partner_quota_status=effective_brochure.get("partner_quota_status"),
            study_plan_limit=effective_brochure.get("study_plan_limit"),
            official_notice_note=effective_brochure.get("official_notice_note"),
            official_notice_url=effective_brochure.get("official_notice_url"),
            verified_by_oia=bool(effective_brochure.get("verified_by_oia", False)),
            updated_by_officer=effective_brochure.get("updated_by_officer"),
            updated_at=effective_brochure.get("updated_at"),
            revision_number=int(effective_brochure.get("revision_number", 0)),
        )
    ]
    for key, override in sorted(school_overrides.items()):
        if key == "home_brochure":
            continue
        brochure_entries.append(OiaBrochureEntry.model_validate(override))

    total_faq, faq_clusters = _format_anonymous_stats(
        school_signals.get("faq", {}),
        FAQ_CATEGORY_LABELS,
    )
    total_doc_gap, doc_gap_stats = _format_anonymous_stats(
        school_signals.get("document_gap", {}),
        DOCUMENT_GAP_CATEGORY_LABELS,
    )

    revisions = [OiaRevisionRecord.model_validate(rec) for rec in raw_revisions]

    return OiaDashboardResponse(
        school_id=uni.id,
        school_name=uni.school_name,
        short_name=uni.short_name,
        official_url=uni.official_url,
        partner_count_hint=uni.partner_count_hint,
        supported_school_count=len(SUPPORTED_UNIVERSITIES),
        is_pilot_school=uni.id in PILOT_SCHOOL_IDS,
        subscription=subscription,
        base_brochure=base_brochure,
        effective_brochure=effective_brochure,
        brochure_entries=brochure_entries,
        revision_history=revisions,
        min_anonymity_count=MIN_ANONYMITY_COUNT,
        privacy_notice=(
            f"【去識別化匿名統計保護】國際處後台僅儲存分類計數器，絕不記錄或揭露學生學號、姓名、信箱或原始提問內容；"
            f"任一統計分類累積達 {MIN_ANONYMITY_COUNT} 筆以上始顯示精確次數，未達門檻一律遮罩。"
        ),
        total_faq_signals=total_faq,
        total_document_gap_signals=total_doc_gap,
        anonymous_faq_clusters=faq_clusters,
        anonymous_document_gap_stats=doc_gap_stats,
    )
