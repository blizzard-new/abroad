"""Module 5 — 學長姐領航 (Cross-School 30-Minute Alumni Consultation Registry & Booking).

Allows any Taiwanese university student—even from a home university with zero
prior exchange students at a target host university—to find and book a 30-minute
1-on-1 consultation with a school-email-verified alumnus from ANY Taiwan
university who previously exchanged at that partner school or country.

Strict anti-fabrication rule: ZERO fake or seeded mentors. A fresh database
always returns an empty list ``[]``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from ..university_registry import require_university, resolve_university
from .store_b import (
    assert_no_identity_documents,
    assert_no_public_contact_or_bank_scam,
    extract_email_domain,
    is_verified_school_email,
    load_core_b_state,
    mutate_core_b_state,
    normalize_lookup_key,
    normalize_text,
    utc_now_iso,
)

SESSION_DURATION_MINUTES = 30
DEFAULT_SESSION_FEE_NTD = 600
MIN_SESSION_FEE_NTD = 300
MAX_SESSION_FEE_NTD = 2000
RECOMMENDED_FEE_RANGE_NTD = (300, 1200)

DEFAULT_COMMISSION_RATE = 0.18
MIN_COMMISSION_RATE = 0.15
MAX_COMMISSION_RATE = 0.20

BookingStatus = Literal["requested", "confirmed", "completed", "cancelled"]

_VALID_STATUS_TRANSITIONS: dict[BookingStatus, frozenset[BookingStatus]] = {
    "requested": frozenset({"confirmed", "cancelled"}),
    "confirmed": frozenset({"completed", "cancelled"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
}

_COUNTRY_SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"japan", "日本", "jp"}),
    frozenset({"germany", "德國", "de"}),
    frozenset({"korea", "southkorea", "韓國", "南韓", "kr"}),
    frozenset({"france", "法國", "fr"}),
    frozenset({"uk", "unitedkingdom", "英國", "gb"}),
    frozenset({"usa", "us", "unitedstates", "美國"}),
    frozenset({"poland", "波蘭", "pl"}),
    frozenset({"vietnam", "越南", "vn"}),
    frozenset({"thailand", "泰國", "th"}),
    frozenset({"canada", "加拿大", "ca"}),
    frozenset({"australia", "澳洲", "澳大利亞", "au"}),
    frozenset({"netherlands", "荷蘭", "nl"}),
    frozenset({"czechia", "czech", "捷克", "cz"}),
)


def _country_tokens(value: str | None) -> set[str]:
    key = normalize_lookup_key(value)
    if not key:
        return set()
    for group in _COUNTRY_SYNONYM_GROUPS:
        if key in group:
            return set(group)
    return {key}


class MentorProfileCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)
    home_school: str = Field(min_length=1, max_length=80)
    partner_country: str = Field(min_length=1, max_length=60)
    partner_school: str = Field(min_length=1, max_length=120)
    exchange_term: str = Field(min_length=1, max_length=40)
    department: str = Field(min_length=1, max_length=80)
    topics: list[str] = Field(min_length=1, max_length=12)
    bio: str = Field(default="", max_length=500)
    session_fee_ntd: int = Field(
        default=DEFAULT_SESSION_FEE_NTD,
        ge=MIN_SESSION_FEE_NTD,
        le=MAX_SESSION_FEE_NTD,
    )
    available_slots: list[str] = Field(min_length=1, max_length=30)
    account_email: str | None = Field(default=None, max_length=160)
    verified_school_email: bool | None = None

    @field_validator(
        "display_name",
        "home_school",
        "partner_country",
        "partner_school",
        "exchange_term",
        "department",
        "bio",
        mode="before",
    )
    @classmethod
    def _clean_str(cls, value: Any) -> str:
        return normalize_text(str(value or ""))

    @field_validator("topics", "available_slots", mode="before")
    @classmethod
    def _clean_list(cls, value: Any) -> list[str]:
        if value is None:
            return []
        raw = [value] if isinstance(value, str) else list(value)
        cleaned: list[str] = []
        for item in raw:
            text = normalize_text(str(item or ""))
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned


class MentorProfile(BaseModel):
    mentor_id: str
    display_name: str
    verified_school_email: bool = True
    verified_school_domain: str
    home_school_id: str
    home_school_name: str
    home_short_name: str
    partner_country: str
    partner_school: str
    exchange_term: str
    department: str
    topics: list[str]
    bio: str = ""
    session_duration_minutes: int = SESSION_DURATION_MINUTES
    session_fee_ntd: int
    available_slots: list[str]
    booked_slots: list[str] = Field(default_factory=list)
    remaining_slots: list[str] = Field(default_factory=list)
    active: bool = True
    created_at: str


class BookingMessage(BaseModel):
    message_id: str
    sender_role: Literal["student", "mentor"]
    sender_alias: str
    body: str
    created_at: str


class MentorBookingCreate(BaseModel):
    student_alias: str = Field(min_length=1, max_length=60)
    student_home_school: str = Field(min_length=1, max_length=80)
    selected_slot: str = Field(min_length=1, max_length=80)
    consultation_topics: list[str] = Field(default_factory=list, max_length=10)
    note: str = Field(default="", max_length=500)
    commission_rate: float = Field(default=DEFAULT_COMMISSION_RATE)

    @field_validator("student_alias", "student_home_school", "selected_slot", "note", mode="before")
    @classmethod
    def _clean_str(cls, value: Any) -> str:
        return normalize_text(str(value or ""))

    @field_validator("consultation_topics", mode="before")
    @classmethod
    def _clean_topics(cls, value: Any) -> list[str]:
        if value is None:
            return []
        raw = [value] if isinstance(value, str) else list(value)
        cleaned: list[str] = []
        for item in raw:
            text = normalize_text(str(item or ""))
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned

    @field_validator("commission_rate")
    @classmethod
    def _validate_commission_rate(cls, value: float) -> float:
        rate = round(float(value), 4)
        if rate < MIN_COMMISSION_RATE or rate > MAX_COMMISSION_RATE:
            raise ValueError(
                f"平台服務費比例須介於 {int(MIN_COMMISSION_RATE * 100)}% 至 {int(MAX_COMMISSION_RATE * 100)}% 之間。"
            )
        return rate


class MentorBooking(BaseModel):
    booking_id: str
    mentor_id: str
    mentor_display_name: str
    mentor_home_school_id: str
    mentor_home_school_name: str
    student_user_id: str
    student_alias: str
    student_home_school_id: str
    student_home_school_name: str
    is_cross_school_match: bool
    partner_country: str
    partner_school: str
    selected_slot: str
    duration_minutes: int = SESSION_DURATION_MINUTES
    session_fee_ntd: int
    platform_fee_rate: float
    platform_fee_ntd: int
    mentor_payout_ntd: int
    status: BookingStatus = "requested"
    consultation_topics: list[str] = Field(default_factory=list)
    note: str = ""
    messages: list[BookingMessage] = Field(default_factory=list)
    contact_sharing_unlocked: bool = False
    escrow_policy: str = (
        "平台透明揭露 30 分鐘諮詢費與服務費分拆；學長姐確認時段前禁止於站內交換私訊帳號、電話或匯款帳號。"
    )
    created_at: str
    updated_at: str
    confirmed_at: str | None = None
    completed_at: str | None = None
    cancelled_at: str | None = None
    cancellation_reason: str | None = None


def compute_mentor_fee_breakdown(
    session_fee_ntd: int,
    commission_rate: float = DEFAULT_COMMISSION_RATE,
) -> dict[str, int | float]:
    """Compute transparent platform fee and mentor payout for a 30-minute consultation."""
    fee = int(session_fee_ntd)
    if fee < MIN_SESSION_FEE_NTD or fee > MAX_SESSION_FEE_NTD:
        raise ValueError(
            f"30 分鐘諮詢費用須介於 NT${MIN_SESSION_FEE_NTD} 至 NT${MAX_SESSION_FEE_NTD} 之間。"
        )
    rate = round(float(commission_rate), 4)
    if rate < MIN_COMMISSION_RATE or rate > MAX_COMMISSION_RATE:
        raise ValueError(
            f"平台抽成比例須介於 {MIN_COMMISSION_RATE:.2f} 至 {MAX_COMMISSION_RATE:.2f} 之間。"
        )
    platform_fee_ntd = int(round(fee * rate))
    mentor_payout_ntd = fee - platform_fee_ntd
    return {
        "session_fee_ntd": fee,
        "platform_fee_rate": rate,
        "platform_fee_ntd": platform_fee_ntd,
        "mentor_payout_ntd": mentor_payout_ntd,
    }


def _hydrate_mentor(raw: dict[str, Any]) -> MentorProfile:
    booked = list(raw.get("booked_slots") or [])
    available = list(raw.get("available_slots") or [])
    remaining = [slot for slot in available if slot not in booked]
    merged = dict(raw)
    merged["booked_slots"] = booked
    merged["remaining_slots"] = remaining
    return MentorProfile.model_validate(merged)


def register_mentor(
    payload: MentorProfileCreate,
    *,
    account_email: str | None = None,
    account_email_verified: bool | None = None,
    data_dir: Path | str | None = None,
) -> MentorProfile:
    """Register a verified alumnus mentor profile (requires verified school email)."""
    resolved_email = account_email if account_email is not None else payload.account_email
    if account_email_verified is not None:
        verified_flag = bool(account_email_verified)
    else:
        verified_flag = bool(payload.verified_school_email)

    if not verified_flag or not is_verified_school_email(resolved_email):
        raise PermissionError(
            "申請成為領航學長姐必須使用已驗證的台灣大專校院信箱（如 .edu.tw、cycu.org.tw 或 ntut.org.tw）。"
        )

    assert_no_public_contact_or_bank_scam(
        payload.display_name,
        payload.bio,
        payload.department,
        payload.partner_school,
        *payload.topics,
    )

    uni = require_university(payload.home_school)
    mentor_id = f"mentor-{uuid4().hex[:10]}"
    now_iso = utc_now_iso()
    record: dict[str, Any] = {
        "mentor_id": mentor_id,
        "display_name": payload.display_name,
        "verified_school_email": True,
        "verified_school_domain": extract_email_domain(resolved_email),
        "home_school_id": uni.id,
        "home_school_name": uni.school_name,
        "home_short_name": uni.short_name,
        "partner_country": payload.partner_country,
        "partner_school": payload.partner_school,
        "exchange_term": payload.exchange_term,
        "department": payload.department,
        "topics": list(payload.topics),
        "bio": payload.bio,
        "session_duration_minutes": SESSION_DURATION_MINUTES,
        "session_fee_ntd": payload.session_fee_ntd,
        "available_slots": list(payload.available_slots),
        "booked_slots": [],
        "active": True,
        "created_at": now_iso,
    }

    def _save(state: dict[str, Any]) -> MentorProfile:
        state["mentors"][mentor_id] = record
        return _hydrate_mentor(record)

    return mutate_core_b_state(data_dir, _save)


def get_mentor(
    mentor_id: str,
    *,
    data_dir: Path | str | None = None,
) -> MentorProfile | None:
    state = load_core_b_state(data_dir)
    raw = state["mentors"].get(mentor_id)
    if not raw:
        return None
    return _hydrate_mentor(raw)


def list_mentors(
    *,
    partner_school: str | None = None,
    partner_country: str | None = None,
    home_school: str | None = None,
    topic: str | None = None,
    q: str | None = None,
    only_available: bool = False,
    data_dir: Path | str | None = None,
) -> list[MentorProfile]:
    """List verified alumni mentors with cross-school partner_school/partner_country search.

    Fresh state always returns ``[]`` (zero fake or seeded mentors).
    """
    state = load_core_b_state(data_dir)
    raw_mentors = list(state["mentors"].values())
    if not raw_mentors:
        return []

    partner_school_key = normalize_lookup_key(partner_school)
    country_filter_tokens = _country_tokens(partner_country)
    home_filter_uni = resolve_university(home_school) if normalize_text(home_school) else None
    home_filter_key = normalize_lookup_key(home_school)
    topic_key = normalize_lookup_key(topic)
    q_key = normalize_lookup_key(q)

    results: list[MentorProfile] = []
    for raw in raw_mentors:
        if not raw.get("active", True):
            continue
        profile = _hydrate_mentor(raw)

        if only_available and not profile.remaining_slots:
            continue

        if partner_school_key:
            if partner_school_key not in normalize_lookup_key(profile.partner_school):
                continue

        if country_filter_tokens:
            profile_country_tokens = _country_tokens(profile.partner_country)
            profile_country_key = normalize_lookup_key(profile.partner_country)
            if not (
                country_filter_tokens & profile_country_tokens
                or any(tok in profile_country_key for tok in country_filter_tokens)
            ):
                continue

        if home_filter_key:
            if home_filter_uni is not None:
                if profile.home_school_id != home_filter_uni.id:
                    continue
            elif home_filter_key not in normalize_lookup_key(profile.home_school_name):
                continue

        if topic_key:
            if not any(topic_key in normalize_lookup_key(t) for t in profile.topics):
                continue

        if q_key:
            haystack = normalize_lookup_key(
                " ".join(
                    [
                        profile.display_name,
                        profile.home_school_name,
                        profile.partner_country,
                        profile.partner_school,
                        profile.department,
                        profile.bio,
                        *profile.topics,
                    ]
                )
            )
            if q_key not in haystack:
                continue

        results.append(profile)

    results.sort(key=lambda item: item.created_at, reverse=True)
    return results


def create_mentor_booking(
    mentor_id: str,
    payload: MentorBookingCreate,
    *,
    student_user_id: str,
    data_dir: Path | str | None = None,
) -> MentorBooking:
    """Create a 30-minute consultation booking with transparent platform commission."""
    cleaned_student_id = normalize_text(student_user_id)
    if not cleaned_student_id:
        raise ValueError("預約諮詢須提供有效的學生使用者識別碼。")

    assert_no_public_contact_or_bank_scam(
        payload.student_alias,
        payload.note,
        *payload.consultation_topics,
    )
    student_uni = require_university(payload.student_home_school)

    def _book(state: dict[str, Any]) -> MentorBooking:
        raw_mentor = state["mentors"].get(mentor_id)
        if not raw_mentor or not raw_mentor.get("active", True):
            raise LookupError(f"找不到指定的領航學長姐檔案：{mentor_id}")

        available = list(raw_mentor.get("available_slots") or [])
        booked = list(raw_mentor.get("booked_slots") or [])
        if payload.selected_slot not in available:
            raise ValueError("所選時段不在該位學長姐的可預約清單中。")
        if payload.selected_slot in booked:
            raise ValueError("此時段已被預約，請選擇其他可用時段。")

        fees = compute_mentor_fee_breakdown(
            int(raw_mentor["session_fee_ntd"]),
            payload.commission_rate,
        )
        now_iso = utc_now_iso()
        booking_id = f"bk-{uuid4().hex[:10]}"

        booked.append(payload.selected_slot)
        raw_mentor["booked_slots"] = booked

        booking_record: dict[str, Any] = {
            "booking_id": booking_id,
            "mentor_id": mentor_id,
            "mentor_display_name": raw_mentor["display_name"],
            "mentor_home_school_id": raw_mentor["home_school_id"],
            "mentor_home_school_name": raw_mentor["home_school_name"],
            "student_user_id": cleaned_student_id,
            "student_alias": payload.student_alias,
            "student_home_school_id": student_uni.id,
            "student_home_school_name": student_uni.school_name,
            "is_cross_school_match": student_uni.id != raw_mentor["home_school_id"],
            "partner_country": raw_mentor["partner_country"],
            "partner_school": raw_mentor["partner_school"],
            "selected_slot": payload.selected_slot,
            "duration_minutes": SESSION_DURATION_MINUTES,
            "session_fee_ntd": fees["session_fee_ntd"],
            "platform_fee_rate": fees["platform_fee_rate"],
            "platform_fee_ntd": fees["platform_fee_ntd"],
            "mentor_payout_ntd": fees["mentor_payout_ntd"],
            "status": "requested",
            "consultation_topics": list(payload.consultation_topics),
            "note": payload.note,
            "messages": [],
            "contact_sharing_unlocked": False,
            "created_at": now_iso,
            "updated_at": now_iso,
            "confirmed_at": None,
            "completed_at": None,
            "cancelled_at": None,
            "cancellation_reason": None,
        }
        state["mentor_bookings"][booking_id] = booking_record
        return MentorBooking.model_validate(booking_record)

    return mutate_core_b_state(data_dir, _book)


def get_mentor_booking(
    booking_id: str,
    *,
    data_dir: Path | str | None = None,
) -> MentorBooking | None:
    state = load_core_b_state(data_dir)
    raw = state["mentor_bookings"].get(booking_id)
    if not raw:
        return None
    return MentorBooking.model_validate(raw)


def list_mentor_bookings(
    *,
    student_user_id: str | None = None,
    mentor_id: str | None = None,
    status: BookingStatus | None = None,
    data_dir: Path | str | None = None,
) -> list[MentorBooking]:
    state = load_core_b_state(data_dir)
    items: list[MentorBooking] = []
    for raw in state["mentor_bookings"].values():
        if student_user_id and raw.get("student_user_id") != student_user_id:
            continue
        if mentor_id and raw.get("mentor_id") != mentor_id:
            continue
        if status and raw.get("status") != status:
            continue
        items.append(MentorBooking.model_validate(raw))
    items.sort(key=lambda b: b.created_at, reverse=True)
    return items


def transition_mentor_booking_status(
    booking_id: str,
    new_status: BookingStatus,
    *,
    reason: str | None = None,
    data_dir: Path | str | None = None,
) -> MentorBooking:
    """Advance booking lifecycle: requested -> confirmed -> completed / cancelled."""
    cleaned_reason = normalize_text(reason) if reason else None
    if cleaned_reason:
        assert_no_identity_documents(cleaned_reason)

    def _transition(state: dict[str, Any]) -> MentorBooking:
        raw = state["mentor_bookings"].get(booking_id)
        if not raw:
            raise LookupError(f"找不到預約紀錄：{booking_id}")

        current_status: BookingStatus = raw["status"]
        allowed = _VALID_STATUS_TRANSITIONS[current_status]
        if new_status not in allowed:
            raise ValueError(
                f"預約狀態無法從 {current_status} 變更為 {new_status}。"
            )

        now_iso = utc_now_iso()
        raw["status"] = new_status
        raw["updated_at"] = now_iso

        if new_status == "confirmed":
            raw["confirmed_at"] = now_iso
            raw["contact_sharing_unlocked"] = True
        elif new_status == "completed":
            raw["completed_at"] = now_iso
            raw["contact_sharing_unlocked"] = True
        elif new_status == "cancelled":
            raw["cancelled_at"] = now_iso
            raw["cancellation_reason"] = cleaned_reason
            raw["contact_sharing_unlocked"] = False
            # Release slot back to mentor availability.
            mentor_raw = state["mentors"].get(raw["mentor_id"])
            if mentor_raw and raw["selected_slot"] in mentor_raw.get("booked_slots", []):
                mentor_raw["booked_slots"] = [
                    slot
                    for slot in mentor_raw["booked_slots"]
                    if slot != raw["selected_slot"]
                ]

        return MentorBooking.model_validate(raw)

    return mutate_core_b_state(data_dir, _transition)


def post_booking_message(
    booking_id: str,
    *,
    sender_role: Literal["student", "mentor"],
    sender_alias: str,
    body: str,
    data_dir: Path | str | None = None,
) -> MentorBooking:
    """Append an in-app booking message with strict PII/contact protection before confirmation."""
    if sender_role not in ("student", "mentor"):
        raise ValueError("發送者身分必須為 student 或 mentor。")
    cleaned_alias = normalize_text(sender_alias)
    cleaned_body = normalize_text(body)
    if not cleaned_alias:
        raise ValueError("請填寫發送者匿稱。")
    if not cleaned_body:
        raise ValueError("訊息內容不可為空白。")
    if len(cleaned_body) > 1000:
        raise ValueError("單則站內訊息不可超過 1,000 字。")

    def _append(state: dict[str, Any]) -> MentorBooking:
        raw = state["mentor_bookings"].get(booking_id)
        if not raw:
            raise LookupError(f"找不到預約紀錄：{booking_id}")

        status = raw["status"]
        if status == "cancelled":
            raise ValueError("此預約已取消，無法再傳送站內訊息。")

        if status == "requested":
            # Strict PII/contact & bank-account block before confirmation.
            assert_no_public_contact_or_bank_scam(cleaned_alias, cleaned_body)
        else:
            # Once confirmed/completed, meeting links/contact coordination are allowed,
            # but national ID / passport numbers remain strictly prohibited.
            assert_no_identity_documents(cleaned_alias, cleaned_body)

        now_iso = utc_now_iso()
        message = {
            "message_id": f"msg-{uuid4().hex[:10]}",
            "sender_role": sender_role,
            "sender_alias": cleaned_alias,
            "body": cleaned_body,
            "created_at": now_iso,
        }
        raw.setdefault("messages", []).append(message)
        raw["updated_at"] = now_iso
        return MentorBooking.model_validate(raw)

    return mutate_core_b_state(data_dir, _append)
