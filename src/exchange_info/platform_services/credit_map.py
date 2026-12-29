"""Module 1: 學分抵免地圖 (Credit Transfer Map).

Allows Taiwanese exchange students to log and search real course-to-course
credit transfer outcomes (approved / rejected / partial) across Taiwan home
universities and overseas partner universities.

Monetization & honesty rules:
- Zero fabricated seed cases: a fresh store returns `[]` and count `0`.
- Free tier sees course mapping rows (`foreign_course_name -> home_course_name -> decision`).
- Detailed `syllabus_note`, `rejection_reason`, and CSV export are gated by
  Season Pass (`申請季通行證`, NT$490 / 4 個月), except that case submitters
  always see full details for their own submitted cases.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from ..models import utc_now
from ..school_identity import visual_country_key
from ..university_registry import UniversityProfile, resolve_university
from .store import (
    SEASON_PASS_NAME,
    SEASON_PASS_PRICE_NTD,
    assert_no_public_contact_or_bank_scam,
    has_active_season_pass,
    is_verified_school_email,
    load_state,
    mutate_state,
    normalize_user_key,
)

CreditTransferDecision = Literal["approved", "rejected", "partial"]

DECISION_LABELS: dict[CreditTransferDecision, str] = {
    "approved": "核准",
    "rejected": "駁回",
    "partial": "部分抵免",
}

NOTES_LOCKED_MESSAGE = (
    f"完整課綱筆記、系所駁回原因與 CSV 匯出需解鎖{SEASON_PASS_NAME}"
    f"（NT${SEASON_PASS_PRICE_NTD}／4 個月）。"
)

EMPTY_CREDIT_MAP_MESSAGE = "目前尚無符合條件的學分抵免案例，歡迎登錄你的真實抵免紀錄幫助學弟妹。"


def _normalize_dt(value: datetime | None) -> datetime:
    current = value or utc_now()
    if current.tzinfo is None:
        return current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def _resolve_required_home_school(value: str) -> UniversityProfile:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError("請指定有效的母校名稱或代碼。")
    uni = resolve_university(cleaned)
    if uni is None:
        raise ValueError(f"查無支援的臺灣母校：{cleaned}")
    return uni


class CreditTransferCaseCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    home_school: str = Field(
        min_length=1,
        max_length=120,
        validation_alias=AliasChoices("home_school", "home_school_id"),
    )
    home_department: str = Field(min_length=1, max_length=120)
    partner_country: str = Field(min_length=1, max_length=80)
    partner_school: str = Field(min_length=1, max_length=200)
    foreign_course_code: str = Field(default="", max_length=60)
    foreign_course_name: str = Field(min_length=1, max_length=240)
    foreign_credits: float = Field(ge=0.0, le=60.0)
    home_course_code: str = Field(default="", max_length=60)
    home_course_name: str = Field(min_length=1, max_length=240)
    home_credits: float = Field(ge=0.0, le=30.0)
    decision: CreditTransferDecision
    exchange_term: str = Field(min_length=2, max_length=60)
    syllabus_note: str = Field(default="", max_length=2000)
    rejection_reason: str = Field(default="", max_length=1000)
    submitted_by_alias: str = Field(default="匿名同學", min_length=1, max_length=80)

    @field_validator(
        "home_school",
        "home_department",
        "partner_country",
        "partner_school",
        "foreign_course_code",
        "foreign_course_name",
        "home_course_code",
        "home_course_name",
        "exchange_term",
        "syllabus_note",
        "rejection_reason",
        "submitted_by_alias",
        mode="before",
    )
    @classmethod
    def _strip_strings(cls, value: Any) -> str:
        if value is None:
            return ""
        return str(value).strip()


class CreditTransferCase(BaseModel):
    case_id: str
    home_school_id: str
    home_school_name: str
    home_department: str
    partner_country: str
    partner_school: str
    foreign_course_code: str = ""
    foreign_course_name: str
    foreign_credits: float
    home_course_code: str = ""
    home_course_name: str
    home_credits: float
    decision: CreditTransferDecision
    decision_label: str
    exchange_term: str
    syllabus_note: str | None = None
    rejection_reason: str | None = None
    notes_locked: bool = False
    lock_message: str | None = None
    verified_school_email: bool = False
    submitted_by_alias: str
    is_owner: bool = False
    created_at: datetime


class CreditMapQueryResult(BaseModel):
    items: list[CreditTransferCase] = Field(default_factory=list)
    total_count: int = Field(default=0, ge=0)
    approved_count: int = Field(default=0, ge=0)
    rejected_count: int = Field(default=0, ge=0)
    partial_count: int = Field(default=0, ge=0)
    has_season_pass: bool = False
    season_pass_price_ntd: int = SEASON_PASS_PRICE_NTD
    csv_export_unlocked: bool = False
    available_home_schools: list[str] = Field(default_factory=list)
    available_partner_countries: list[str] = Field(default_factory=list)
    empty_state_message: str | None = None


def _resolve_effective_season_pass(
    *,
    has_season_pass: bool | None,
    viewer_user_key: str | None,
    data_dir: Path | str | None,
) -> bool:
    if has_season_pass is not None:
        return bool(has_season_pass)
    if viewer_user_key:
        return has_active_season_pass(viewer_user_key, data_dir=data_dir)
    return False


def _record_to_case(
    record: dict[str, Any],
    *,
    has_season_pass: bool,
    viewer_user_key: str | None = None,
) -> CreditTransferCase:
    viewer_key = normalize_user_key(viewer_user_key)
    owner_key = normalize_user_key(record.get("submitted_by_user_key"))
    is_owner = bool(viewer_key and owner_key and viewer_key == owner_key)
    can_view_notes = bool(has_season_pass or is_owner)

    decision: CreditTransferDecision = record["decision"]
    created_raw = record.get("created_at")
    if isinstance(created_raw, datetime):
        created_at = _normalize_dt(created_raw)
    else:
        created_at = _normalize_dt(
            datetime.fromisoformat(str(created_raw).replace("Z", "+00:00"))
        )

    if can_view_notes:
        syllabus_note: str | None = str(record.get("syllabus_note") or "")
        rejection_reason: str | None = str(record.get("rejection_reason") or "")
        notes_locked = False
        lock_message = None
    else:
        syllabus_note = None
        rejection_reason = None
        notes_locked = True
        lock_message = NOTES_LOCKED_MESSAGE

    return CreditTransferCase(
        case_id=str(record["case_id"]),
        home_school_id=str(record["home_school_id"]),
        home_school_name=str(record["home_school_name"]),
        home_department=str(record["home_department"]),
        partner_country=str(record["partner_country"]),
        partner_school=str(record["partner_school"]),
        foreign_course_code=str(record.get("foreign_course_code") or ""),
        foreign_course_name=str(record["foreign_course_name"]),
        foreign_credits=float(record["foreign_credits"]),
        home_course_code=str(record.get("home_course_code") or ""),
        home_course_name=str(record["home_course_name"]),
        home_credits=float(record["home_credits"]),
        decision=decision,
        decision_label=DECISION_LABELS[decision],
        exchange_term=str(record["exchange_term"]),
        syllabus_note=syllabus_note,
        rejection_reason=rejection_reason,
        notes_locked=notes_locked,
        lock_message=lock_message,
        verified_school_email=bool(record.get("verified_school_email", False)),
        submitted_by_alias=str(record.get("submitted_by_alias") or "匿名同學"),
        is_owner=is_owner,
        created_at=created_at,
    )


def submit_credit_transfer_case(
    payload: CreditTransferCaseCreate,
    *,
    account_email: str | None = None,
    account_email_verified: bool = False,
    user_key: str | None = None,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> CreditTransferCase:
    """Validate and persist a real student credit transfer case."""
    uni = _resolve_required_home_school(payload.home_school)

    assert_no_public_contact_or_bank_scam(
        payload.home_department,
        payload.partner_country,
        payload.partner_school,
        payload.foreign_course_code,
        payload.foreign_course_name,
        payload.home_course_code,
        payload.home_course_name,
        payload.exchange_term,
        payload.syllabus_note,
        payload.rejection_reason,
        payload.submitted_by_alias,
    )

    verified_school = bool(
        account_email_verified and is_verified_school_email(account_email)
    )
    owner_key = normalize_user_key(user_key or account_email)
    current = _normalize_dt(now)

    record = {
        "case_id": f"ct-{uuid4().hex[:12]}",
        "home_school_id": uni.id,
        "home_school_name": uni.school_name,
        "home_department": payload.home_department,
        "partner_country": visual_country_key(payload.partner_country) or payload.partner_country,
        "partner_school": payload.partner_school,
        "foreign_course_code": payload.foreign_course_code,
        "foreign_course_name": payload.foreign_course_name,
        "foreign_credits": float(payload.foreign_credits),
        "home_course_code": payload.home_course_code,
        "home_course_name": payload.home_course_name,
        "home_credits": float(payload.home_credits),
        "decision": payload.decision,
        "exchange_term": payload.exchange_term,
        "syllabus_note": payload.syllabus_note,
        "rejection_reason": payload.rejection_reason,
        "verified_school_email": verified_school,
        "submitted_by_alias": payload.submitted_by_alias or "匿名同學",
        "submitted_by_user_key": owner_key or None,
        "created_at": current.isoformat(),
    }

    def _append(state: dict[str, Any]) -> None:
        state["credit_transfer_cases"].append(record)

    mutate_state(data_dir, _append)
    return _record_to_case(
        record,
        has_season_pass=True,
        viewer_user_key=owner_key or None,
    )


def _matches_filters(
    record: dict[str, Any],
    *,
    resolved_home_id: str | None,
    raw_home_q: str,
    department_q: str,
    partner_school_q: str,
    partner_country_q: str,
    decision_q: str,
    keyword_q: str,
    can_search_notes: bool,
) -> bool:
    if resolved_home_id:
        if str(record.get("home_school_id") or "").casefold() != resolved_home_id:
            return False
    elif raw_home_q:
        home_haystack = (
            f"{record.get('home_school_id', '')} {record.get('home_school_name', '')}"
        ).casefold()
        if raw_home_q not in home_haystack:
            return False

    if department_q:
        if department_q not in str(record.get("home_department") or "").casefold():
            return False

    if partner_school_q:
        if partner_school_q not in str(record.get("partner_school") or "").casefold():
            return False

    if partner_country_q:
        rec_country = visual_country_key(str(record.get("partner_country") or "")).casefold()
        norm_country_q = visual_country_key(partner_country_q).casefold()
        if norm_country_q not in rec_country and partner_country_q not in rec_country:
            return False

    if decision_q:
        if str(record.get("decision") or "").casefold() != decision_q:
            return False

    if keyword_q:
        searchable_parts = [
            str(record.get("home_school_name") or ""),
            str(record.get("home_department") or ""),
            str(record.get("partner_country") or ""),
            str(record.get("partner_school") or ""),
            str(record.get("foreign_course_code") or ""),
            str(record.get("foreign_course_name") or ""),
            str(record.get("home_course_code") or ""),
            str(record.get("home_course_name") or ""),
            str(record.get("exchange_term") or ""),
        ]
        if can_search_notes:
            searchable_parts.append(str(record.get("syllabus_note") or ""))
            searchable_parts.append(str(record.get("rejection_reason") or ""))
        if keyword_q not in " ".join(searchable_parts).casefold():
            return False

    return True


def query_credit_transfer_cases(
    *,
    home_school: str | None = None,
    department: str | None = None,
    partner_school: str | None = None,
    partner_country: str | None = None,
    decision: str | None = None,
    q: str | None = None,
    has_season_pass: bool | None = None,
    viewer_user_key: str | None = None,
    data_dir: Path | str | None = None,
) -> CreditMapQueryResult:
    """Filter and return persisted credit transfer cases with Season Pass gating."""
    effective_pass = _resolve_effective_season_pass(
        has_season_pass=has_season_pass,
        viewer_user_key=viewer_user_key,
        data_dir=data_dir,
    )
    state = load_state(data_dir)
    records: list[dict[str, Any]] = list(state["credit_transfer_cases"])

    raw_home_q = (home_school or "").strip()
    resolved_home = resolve_university(raw_home_q) if raw_home_q else None
    resolved_home_id = resolved_home.id.casefold() if resolved_home else None
    department_q = (department or "").strip().casefold()
    partner_school_q = (partner_school or "").strip().casefold()
    partner_country_q = (partner_country or "").strip().casefold()
    decision_q = (decision or "").strip().casefold()
    if decision_q and decision_q not in DECISION_LABELS:
        raise ValueError("decision 僅接受 approved、rejected 或 partial。")
    keyword_q = (q or "").strip().casefold()
    viewer_key = normalize_user_key(viewer_user_key)

    available_home_schools = sorted(
        {str(r.get("home_school_name") or "") for r in records if r.get("home_school_name")}
    )
    available_partner_countries = sorted(
        {str(r.get("partner_country") or "") for r in records if r.get("partner_country")}
    )

    matched: list[CreditTransferCase] = []
    for record in records:
        owner_key = normalize_user_key(record.get("submitted_by_user_key"))
        can_search_notes = bool(
            effective_pass or (viewer_key and owner_key and viewer_key == owner_key)
        )
        if not _matches_filters(
            record,
            resolved_home_id=resolved_home_id,
            raw_home_q=raw_home_q.casefold(),
            department_q=department_q,
            partner_school_q=partner_school_q,
            partner_country_q=partner_country_q,
            decision_q=decision_q,
            keyword_q=keyword_q,
            can_search_notes=can_search_notes,
        ):
            continue
        matched.append(
            _record_to_case(
                record,
                has_season_pass=effective_pass,
                viewer_user_key=viewer_user_key,
            )
        )

    matched.sort(key=lambda item: item.created_at, reverse=True)

    approved_count = sum(1 for item in matched if item.decision == "approved")
    rejected_count = sum(1 for item in matched if item.decision == "rejected")
    partial_count = sum(1 for item in matched if item.decision == "partial")

    return CreditMapQueryResult(
        items=matched,
        total_count=len(matched),
        approved_count=approved_count,
        rejected_count=rejected_count,
        partial_count=partial_count,
        has_season_pass=effective_pass,
        season_pass_price_ntd=SEASON_PASS_PRICE_NTD,
        csv_export_unlocked=effective_pass,
        available_home_schools=available_home_schools,
        available_partner_countries=available_partner_countries,
        empty_state_message=EMPTY_CREDIT_MAP_MESSAGE if not matched else None,
    )


def get_credit_transfer_case(
    case_id: str,
    *,
    has_season_pass: bool | None = None,
    viewer_user_key: str | None = None,
    data_dir: Path | str | None = None,
) -> CreditTransferCase | None:
    """Retrieve a single credit transfer case by ID with Season Pass gating."""
    effective_pass = _resolve_effective_season_pass(
        has_season_pass=has_season_pass,
        viewer_user_key=viewer_user_key,
        data_dir=data_dir,
    )
    state = load_state(data_dir)
    for record in state["credit_transfer_cases"]:
        if str(record.get("case_id")) == case_id:
            return _record_to_case(
                record,
                has_season_pass=effective_pass,
                viewer_user_key=viewer_user_key,
            )
    return None


def _safe_csv_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "@"):
        return f"'{text}"
    return text


def export_credit_map_csv(
    *,
    has_season_pass: bool | None = None,
    viewer_user_key: str | None = None,
    home_school: str | None = None,
    department: str | None = None,
    partner_school: str | None = None,
    partner_country: str | None = None,
    decision: str | None = None,
    q: str | None = None,
    data_dir: Path | str | None = None,
) -> str:
    """Export filtered credit transfer cases (including full notes) as CSV.

    Requires an active Season Pass (`NT$490`); raises ``PermissionError`` otherwise.
    """
    effective_pass = _resolve_effective_season_pass(
        has_season_pass=has_season_pass,
        viewer_user_key=viewer_user_key,
        data_dir=data_dir,
    )
    if not effective_pass:
        raise PermissionError(
            f"匯出學分抵免地圖 CSV 需具備有效的{SEASON_PASS_NAME}（NT${SEASON_PASS_PRICE_NTD}／4 個月）。"
        )

    result = query_credit_transfer_cases(
        home_school=home_school,
        department=department,
        partner_school=partner_school,
        partner_country=partner_country,
        decision=decision,
        q=q,
        has_season_pass=True,
        viewer_user_key=viewer_user_key,
        data_dir=data_dir,
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "case_id",
            "home_school_id",
            "home_school_name",
            "home_department",
            "partner_country",
            "partner_school",
            "foreign_course_code",
            "foreign_course_name",
            "foreign_credits",
            "home_course_code",
            "home_course_name",
            "home_credits",
            "decision",
            "decision_label",
            "exchange_term",
            "syllabus_note",
            "rejection_reason",
            "verified_school_email",
            "submitted_by_alias",
            "created_at",
        ]
    )
    for item in result.items:
        writer.writerow(
            [
                _safe_csv_cell(item.case_id),
                _safe_csv_cell(item.home_school_id),
                _safe_csv_cell(item.home_school_name),
                _safe_csv_cell(item.home_department),
                _safe_csv_cell(item.partner_country),
                _safe_csv_cell(item.partner_school),
                _safe_csv_cell(item.foreign_course_code),
                _safe_csv_cell(item.foreign_course_name),
                item.foreign_credits,
                _safe_csv_cell(item.home_course_code),
                _safe_csv_cell(item.home_course_name),
                item.home_credits,
                item.decision,
                item.decision_label,
                _safe_csv_cell(item.exchange_term),
                _safe_csv_cell(item.syllabus_note or ""),
                _safe_csv_cell(item.rejection_reason or ""),
                "yes" if item.verified_school_email else "no",
                _safe_csv_cell(item.submitted_by_alias),
                item.created_at.isoformat(),
            ]
        )
    return buffer.getvalue()


__all__ = [
    "DECISION_LABELS",
    "EMPTY_CREDIT_MAP_MESSAGE",
    "NOTES_LOCKED_MESSAGE",
    "CreditMapQueryResult",
    "CreditTransferCase",
    "CreditTransferCaseCreate",
    "CreditTransferDecision",
    "export_credit_map_csv",
    "get_credit_transfer_case",
    "query_credit_transfer_cases",
    "submit_credit_transfer_case",
]
