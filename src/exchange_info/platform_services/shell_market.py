"""Module 3: 換殼市集 (Cross-School Handover Marketplace).

Connects outgoing and returning Taiwanese exchange students across ALL home
universities heading to the same overseas partner university for housing lease
handovers, bicycles, bedding, and study items, alongside clearly labelled
partner housing referrals.

Strict anti-fraud & anti-fabrication rules:
- Creating a `student_handover` listing OR sending an inquiry strictly requires
  BOTH `account_email_verified=True` AND `is_verified_school_email(account_email)`.
- `platform_escrow` is ALWAYS `False` (`ESCROW_POLICY`).
- `assert_no_public_contact_or_bank_scam` runs on all public listing & inquiry fields.
- `partner_housing` listings are explicitly marked `is_sponsored=True`,
  `disclosure_label="合作刊登｜業者轉介"`, `monetization_model="listing_or_referral_fee"`.
- Zero fabricated listings: fresh state returns `items=[]`, `groups=[]`, `total_count=0`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from ..models import utc_now
from ..school_identity import school_identity_key, visual_country_key
from ..university_registry import resolve_university
from .store import (
    assert_no_public_contact_or_bank_scam,
    infer_school_from_email,
    is_verified_school_email,
    load_state,
    mutate_state,
    normalize_user_key,
)

ShellCategory = Literal["housing", "bike", "bedding", "other"]
ShellListingKind = Literal["student_handover", "partner_housing"]
ShellListingStatus = Literal["open", "reserved", "closed"]
ShellMonetizationModel = Literal["free_student_handover", "listing_or_referral_fee"]

SHELL_CATEGORY_LABELS: dict[ShellCategory, str] = {
    "housing": "租屋轉讓",
    "bike": "腳踏車",
    "bedding": "寢具生活用品",
    "other": "教材與其他",
}

PARTNER_HOUSING_DISCLOSURE_LABEL = "合作刊登｜業者轉介"
ESCROW_POLICY = "初期不代收款項，請於確認租約或面交驗貨後再交易"
ANTI_FRAUD_NOTICE = "僅限驗證學校信箱使用 · 禁止張貼銀行帳號或外部聯絡方式 · 初期不代收款項"
EMPTY_SHELL_MARKET_MESSAGE = "目前尚無符合條件的換殼轉讓刊登，歡迎以認證學校信箱刊登第一筆跨校交接資訊。"


def _normalize_dt(value: datetime | None) -> datetime:
    current = value or utc_now()
    if current.tzinfo is None:
        return current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def _require_verified_school_account(
    *,
    account_email: str | None,
    account_email_verified: bool,
    action_label: str,
) -> None:
    if not account_email_verified or not is_verified_school_email(account_email):
        raise PermissionError(
            f"{action_label}僅限已完成學校信箱驗證（.edu.tw、cycu.org.tw、ntut.org.tw 等校園網域）的帳號操作。"
        )


class ShellListingCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    listing_kind: ShellListingKind = "student_handover"
    category: ShellCategory
    partner_country: str = Field(min_length=1, max_length=80)
    partner_school: str = Field(min_length=1, max_length=200)
    home_school: str | None = Field(
        default=None,
        max_length=120,
        validation_alias=AliasChoices("home_school", "home_school_id"),
    )
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=5, max_length=2000)
    price_amount: float = Field(default=0.0, ge=0.0, le=10_000_000.0)
    currency: str = Field(default="TWD", min_length=2, max_length=10)
    handover_window: str = Field(default="", max_length=120)
    location_hint: str = Field(default="", max_length=120)
    posted_by_alias: str = Field(default="認證交換生", min_length=1, max_length=80)
    partner_organization_name: str | None = Field(default=None, max_length=120)
    partner_official_url: str | None = Field(default=None, max_length=500)

    @field_validator(
        "partner_country",
        "partner_school",
        "title",
        "description",
        "currency",
        "handover_window",
        "location_hint",
        "posted_by_alias",
        mode="before",
    )
    @classmethod
    def _strip_required(cls, value: Any) -> str:
        return "" if value is None else str(value).strip()

    @field_validator("home_school", "partner_organization_name", "partner_official_url", mode="before")
    @classmethod
    def _strip_optional(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("partner_official_url")
    @classmethod
    def _validate_https_url(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("https://"):
            raise ValueError("partner_official_url 必須為 https:// 開頭的官方網址。")
        return value


class ShellListing(BaseModel):
    listing_id: str
    listing_kind: ShellListingKind
    category: ShellCategory
    category_label: str
    partner_country: str
    partner_school: str
    home_school_id: str | None = None
    home_school_name: str
    title: str
    description: str
    price_amount: float = Field(default=0.0, ge=0.0)
    currency: str = "TWD"
    handover_window: str = ""
    location_hint: str = ""
    posted_by_alias: str
    verified_school_email: bool
    is_sponsored: bool
    disclosure_label: str | None = None
    monetization_model: ShellMonetizationModel
    partner_organization_name: str | None = None
    partner_official_url: str | None = None
    platform_escrow: Literal[False] = False
    escrow_policy: str = ESCROW_POLICY
    status: ShellListingStatus = "open"
    inquiry_count: int = Field(default=0, ge=0)
    created_at: datetime


class ShellPartnerGroup(BaseModel):
    partner_country: str
    partner_school: str
    listing_count: int = Field(ge=0)
    home_schools_represented: list[str] = Field(default_factory=list)
    listings: list[ShellListing] = Field(default_factory=list)


class ShellMarketQueryResult(BaseModel):
    items: list[ShellListing] = Field(default_factory=list)
    groups: list[ShellPartnerGroup] = Field(default_factory=list)
    total_count: int = Field(default=0, ge=0)
    student_handover_count: int = Field(default=0, ge=0)
    partner_housing_count: int = Field(default=0, ge=0)
    platform_escrow: Literal[False] = False
    escrow_policy: str = ESCROW_POLICY
    anti_fraud_notice: str = ANTI_FRAUD_NOTICE
    empty_state_message: str | None = None


class ShellInquiryCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    inquirer_school: str | None = Field(
        default=None,
        max_length=120,
        validation_alias=AliasChoices("inquirer_school", "home_school", "home_school_id"),
    )
    inquirer_alias: str = Field(default="認證同學", min_length=1, max_length=80)
    message: str = Field(min_length=2, max_length=1000)

    @field_validator("inquirer_alias", "message", mode="before")
    @classmethod
    def _strip_required(cls, value: Any) -> str:
        return "" if value is None else str(value).strip()

    @field_validator("inquirer_school", mode="before")
    @classmethod
    def _strip_optional(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None


class ShellInquiry(BaseModel):
    inquiry_id: str
    listing_id: str
    inquirer_school: str
    inquirer_alias: str
    message: str
    verified_school_email: Literal[True] = True
    platform_escrow: Literal[False] = False
    escrow_policy: str = ESCROW_POLICY
    created_at: datetime


def _record_to_listing(
    record: dict[str, Any],
    *,
    inquiry_count: int = 0,
) -> ShellListing:
    kind: ShellListingKind = record["listing_kind"]
    category: ShellCategory = record["category"]
    is_sponsored = kind == "partner_housing"
    created_raw = record.get("created_at")
    created_at = (
        _normalize_dt(created_raw)
        if isinstance(created_raw, datetime)
        else _normalize_dt(datetime.fromisoformat(str(created_raw).replace("Z", "+00:00")))
    )
    return ShellListing(
        listing_id=str(record["listing_id"]),
        listing_kind=kind,
        category=category,
        category_label=SHELL_CATEGORY_LABELS[category],
        partner_country=str(record["partner_country"]),
        partner_school=str(record["partner_school"]),
        home_school_id=record.get("home_school_id"),
        home_school_name=str(record["home_school_name"]),
        title=str(record["title"]),
        description=str(record["description"]),
        price_amount=float(record.get("price_amount") or 0.0),
        currency=str(record.get("currency") or "TWD").upper(),
        handover_window=str(record.get("handover_window") or ""),
        location_hint=str(record.get("location_hint") or ""),
        posted_by_alias=str(record.get("posted_by_alias") or "認證交換生"),
        verified_school_email=bool(record.get("verified_school_email", False)),
        is_sponsored=is_sponsored,
        disclosure_label=PARTNER_HOUSING_DISCLOSURE_LABEL if is_sponsored else None,
        monetization_model=(
            "listing_or_referral_fee" if is_sponsored else "free_student_handover"
        ),
        partner_organization_name=record.get("partner_organization_name"),
        partner_official_url=record.get("partner_official_url"),
        platform_escrow=False,
        escrow_policy=ESCROW_POLICY,
        status=record.get("status") or "open",
        inquiry_count=inquiry_count,
        created_at=created_at,
    )


def _record_to_inquiry(record: dict[str, Any]) -> ShellInquiry:
    created_raw = record.get("created_at")
    created_at = (
        _normalize_dt(created_raw)
        if isinstance(created_raw, datetime)
        else _normalize_dt(datetime.fromisoformat(str(created_raw).replace("Z", "+00:00")))
    )
    return ShellInquiry(
        inquiry_id=str(record["inquiry_id"]),
        listing_id=str(record["listing_id"]),
        inquirer_school=str(record["inquirer_school"]),
        inquirer_alias=str(record["inquirer_alias"]),
        message=str(record["message"]),
        verified_school_email=True,
        platform_escrow=False,
        escrow_policy=ESCROW_POLICY,
        created_at=created_at,
    )


def create_shell_listing(
    payload: ShellListingCreate,
    *,
    account_email: str | None = None,
    account_email_verified: bool = False,
    user_key: str | None = None,
    is_partner_admin: bool = False,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> ShellListing:
    """Create a cross-school handover listing or partner housing listing."""
    if payload.listing_kind == "student_handover":
        _require_verified_school_account(
            account_email=account_email,
            account_email_verified=account_email_verified,
            action_label="換殼市集學生轉讓刊登",
        )
        if payload.partner_official_url is not None:
            raise ValueError("學生轉讓刊登不開放填寫外部業者網址。")
        if payload.home_school:
            uni = resolve_university(payload.home_school)
            if uni is None:
                raise ValueError(f"查無支援的臺灣母校：{payload.home_school}")
            home_school_id: str | None = uni.id
            home_school_name = uni.school_name
        else:
            inferred = infer_school_from_email(account_email)
            if inferred is not None:
                home_school_id = inferred.id
                home_school_name = inferred.school_name
            else:
                home_school_id = None
                home_school_name = "臺灣大專校院認證學生"
        verified_school_email = True
        is_sponsored = False
        disclosure_label = None
        monetization_model: ShellMonetizationModel = "free_student_handover"
        partner_org_name = None
        partner_url = None
    else:
        if not is_partner_admin:
            raise PermissionError("合作宿舍／租屋業者刊登僅限平台審核合作夥伴或管理員建立。")
        home_school_id = None
        home_school_name = "合作宿屋業者（全臺跨校適用）"
        verified_school_email = bool(
            account_email_verified and is_verified_school_email(account_email)
        )
        is_sponsored = True
        disclosure_label = PARTNER_HOUSING_DISCLOSURE_LABEL
        monetization_model = "listing_or_referral_fee"
        partner_org_name = payload.partner_organization_name or payload.posted_by_alias
        partner_url = payload.partner_official_url

    assert_no_public_contact_or_bank_scam(
        payload.partner_country,
        payload.partner_school,
        payload.title,
        payload.description,
        payload.handover_window,
        payload.location_hint,
        payload.posted_by_alias,
        partner_org_name or "",
    )

    current = _normalize_dt(now)
    owner_key = normalize_user_key(user_key or account_email)

    record = {
        "listing_id": f"sh-{uuid4().hex[:12]}",
        "listing_kind": payload.listing_kind,
        "category": payload.category,
        "partner_country": visual_country_key(payload.partner_country) or payload.partner_country,
        "partner_school": payload.partner_school,
        "home_school_id": home_school_id,
        "home_school_name": home_school_name,
        "title": payload.title,
        "description": payload.description,
        "price_amount": float(payload.price_amount),
        "currency": payload.currency.upper(),
        "handover_window": payload.handover_window,
        "location_hint": payload.location_hint,
        "posted_by_alias": payload.posted_by_alias,
        "posted_by_user_key": owner_key or None,
        "verified_school_email": verified_school_email,
        "is_sponsored": is_sponsored,
        "disclosure_label": disclosure_label,
        "monetization_model": monetization_model,
        "partner_organization_name": partner_org_name,
        "partner_official_url": partner_url,
        "platform_escrow": False,
        "escrow_policy": ESCROW_POLICY,
        "status": "open",
        "created_at": current.isoformat(),
    }

    def _append(state: dict[str, Any]) -> None:
        state["shell_listings"].append(record)

    mutate_state(data_dir, _append)
    return _record_to_listing(record, inquiry_count=0)


def list_shell_listings(
    *,
    partner_country: str | None = None,
    partner_school: str | None = None,
    category: str | None = None,
    listing_kind: str | None = None,
    home_school: str | None = None,
    status: str | None = "open",
    q: str | None = None,
    data_dir: Path | str | None = None,
) -> ShellMarketQueryResult:
    """List and group cross-school handover listings by `(partner_country, partner_school)`."""
    state = load_state(data_dir)
    raw_listings: list[dict[str, Any]] = list(state["shell_listings"])
    raw_inquiries: list[dict[str, Any]] = list(state["shell_inquiries"])

    inquiry_counts: dict[str, int] = {}
    for inq in raw_inquiries:
        lid = str(inq.get("listing_id") or "")
        if lid:
            inquiry_counts[lid] = inquiry_counts.get(lid, 0) + 1

    country_q = (partner_country or "").strip()
    norm_country_q = visual_country_key(country_q).casefold() if country_q else ""
    partner_school_q = (partner_school or "").strip().casefold()
    category_q = (category or "").strip().casefold()
    if category_q and category_q not in SHELL_CATEGORY_LABELS:
        raise ValueError("category 僅接受 housing、bike、bedding 或 other。")
    kind_q = (listing_kind or "").strip().casefold()
    if kind_q and kind_q not in {"student_handover", "partner_housing"}:
        raise ValueError("listing_kind 僅接受 student_handover 或 partner_housing。")
    status_q = (status or "").strip().casefold()
    if status_q == "all":
        status_q = ""
    raw_home_q = (home_school or "").strip()
    resolved_home = resolve_university(raw_home_q) if raw_home_q else None
    keyword_q = (q or "").strip().casefold()

    matched: list[ShellListing] = []
    for raw in raw_listings:
        if status_q and str(raw.get("status") or "open").casefold() != status_q:
            continue
        if category_q and str(raw.get("category") or "").casefold() != category_q:
            continue
        if kind_q and str(raw.get("listing_kind") or "").casefold() != kind_q:
            continue
        if norm_country_q:
            rec_country = visual_country_key(str(raw.get("partner_country") or "")).casefold()
            if norm_country_q not in rec_country and country_q.casefold() not in rec_country:
                continue
        if partner_school_q:
            rec_partner = str(raw.get("partner_school") or "").casefold()
            if partner_school_q not in rec_partner:
                continue
        if resolved_home is not None:
            if str(raw.get("home_school_id") or "").casefold() != resolved_home.id.casefold():
                continue
        elif raw_home_q:
            hay = f"{raw.get('home_school_id', '')} {raw.get('home_school_name', '')}".casefold()
            if raw_home_q.casefold() not in hay:
                continue
        if keyword_q:
            haystack = " ".join(
                str(raw.get(field) or "")
                for field in (
                    "partner_country",
                    "partner_school",
                    "home_school_name",
                    "title",
                    "description",
                    "location_hint",
                    "handover_window",
                    "partner_organization_name",
                )
            ).casefold()
            if keyword_q not in haystack:
                continue

        listing_id = str(raw["listing_id"])
        matched.append(_record_to_listing(raw, inquiry_count=inquiry_counts.get(listing_id, 0)))

    matched.sort(key=lambda item: item.created_at, reverse=True)

    # Group cross-school across ALL Taiwan home universities by (partner_country, partner_school)
    group_buckets: dict[tuple[str, str], list[ShellListing]] = {}
    for item in matched:
        group_key = (
            visual_country_key(item.partner_country).casefold(),
            school_identity_key(item.partner_school),
        )
        group_buckets.setdefault(group_key, []).append(item)

    groups: list[ShellPartnerGroup] = []
    for bucket in group_buckets.values():
        representative = bucket[0]
        home_schools = sorted(
            {
                entry.home_school_name
                for entry in bucket
                if entry.listing_kind == "student_handover" and entry.home_school_name
            }
        )
        groups.append(
            ShellPartnerGroup(
                partner_country=representative.partner_country,
                partner_school=representative.partner_school,
                listing_count=len(bucket),
                home_schools_represented=home_schools,
                listings=bucket,
            )
        )
    groups.sort(key=lambda grp: (-grp.listing_count, grp.partner_country, grp.partner_school))

    student_count = sum(1 for item in matched if item.listing_kind == "student_handover")
    partner_count = sum(1 for item in matched if item.listing_kind == "partner_housing")

    return ShellMarketQueryResult(
        items=matched,
        groups=groups,
        total_count=len(matched),
        student_handover_count=student_count,
        partner_housing_count=partner_count,
        platform_escrow=False,
        escrow_policy=ESCROW_POLICY,
        anti_fraud_notice=ANTI_FRAUD_NOTICE,
        empty_state_message=EMPTY_SHELL_MARKET_MESSAGE if not matched else None,
    )


def get_shell_listing(
    listing_id: str,
    *,
    data_dir: Path | str | None = None,
) -> ShellListing | None:
    state = load_state(data_dir)
    inquiry_count = sum(
        1 for inq in state["shell_inquiries"] if str(inq.get("listing_id")) == listing_id
    )
    for raw in state["shell_listings"]:
        if str(raw.get("listing_id")) == listing_id:
            return _record_to_listing(raw, inquiry_count=inquiry_count)
    return None


def update_shell_listing_status(
    listing_id: str,
    *,
    status: ShellListingStatus,
    user_key: str,
    is_admin: bool = False,
    data_dir: Path | str | None = None,
) -> ShellListing:
    if status not in {"open", "reserved", "closed"}:
        raise ValueError("status 僅接受 open、reserved 或 closed。")
    requester = normalize_user_key(user_key)

    def _mutate(state: dict[str, Any]) -> ShellListing:
        listings: list[dict[str, Any]] = state["shell_listings"]
        inquiry_count = sum(
            1 for inq in state["shell_inquiries"] if str(inq.get("listing_id")) == listing_id
        )
        for idx, raw in enumerate(listings):
            if str(raw.get("listing_id")) != listing_id:
                continue
            owner = normalize_user_key(raw.get("posted_by_user_key"))
            if not is_admin and (not requester or owner != requester):
                raise PermissionError("僅刊登者本人或平台管理員可更新刊登狀態。")
            updated = dict(raw)
            updated["status"] = status
            listings[idx] = updated
            return _record_to_listing(updated, inquiry_count=inquiry_count)
        raise KeyError(f"找不到換殼市集刊登：{listing_id}")

    return mutate_state(data_dir, _mutate)


def create_shell_inquiry(
    listing_id: str,
    payload: ShellInquiryCreate,
    *,
    account_email: str | None = None,
    account_email_verified: bool = False,
    user_key: str | None = None,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> ShellInquiry:
    """Store an in-app inquiry on a shell-market listing (verified school email required)."""
    _require_verified_school_account(
        account_email=account_email,
        account_email_verified=account_email_verified,
        action_label="換殼市集站內聯繫",
    )
    assert_no_public_contact_or_bank_scam(
        payload.inquirer_alias,
        payload.message,
        payload.inquirer_school or "",
    )

    if payload.inquirer_school:
        uni = resolve_university(payload.inquirer_school)
        inquirer_school = uni.school_name if uni is not None else payload.inquirer_school
    else:
        inferred = infer_school_from_email(account_email)
        inquirer_school = inferred.school_name if inferred is not None else "臺灣大專校院認證學生"

    current = _normalize_dt(now)
    requester_key = normalize_user_key(user_key or account_email)

    def _mutate(state: dict[str, Any]) -> ShellInquiry:
        target = next(
            (row for row in state["shell_listings"] if str(row.get("listing_id")) == listing_id),
            None,
        )
        if target is None:
            raise KeyError(f"找不到換殼市集刊登：{listing_id}")
        if str(target.get("status") or "open") == "closed":
            raise ValueError("此刊登已結案，無法再發送站內聯繫。")
        record = {
            "inquiry_id": f"inq-{uuid4().hex[:12]}",
            "listing_id": listing_id,
            "inquirer_school": inquirer_school,
            "inquirer_alias": payload.inquirer_alias,
            "inquirer_user_key": requester_key or None,
            "message": payload.message,
            "verified_school_email": True,
            "platform_escrow": False,
            "escrow_policy": ESCROW_POLICY,
            "created_at": current.isoformat(),
        }
        state["shell_inquiries"].append(record)
        return _record_to_inquiry(record)

    return mutate_state(data_dir, _mutate)


def list_shell_inquiries(
    listing_id: str,
    *,
    data_dir: Path | str | None = None,
) -> list[ShellInquiry]:
    """Return in-app inquiries for a listing (strictly `[]` when none)."""
    state = load_state(data_dir)
    inquiries = [
        _record_to_inquiry(raw)
        for raw in state["shell_inquiries"]
        if str(raw.get("listing_id")) == listing_id
    ]
    inquiries.sort(key=lambda item: item.created_at, reverse=True)
    return inquiries


__all__ = [
    "ANTI_FRAUD_NOTICE",
    "EMPTY_SHELL_MARKET_MESSAGE",
    "ESCROW_POLICY",
    "PARTNER_HOUSING_DISCLOSURE_LABEL",
    "SHELL_CATEGORY_LABELS",
    "ShellCategory",
    "ShellInquiry",
    "ShellInquiryCreate",
    "ShellListing",
    "ShellListingCreate",
    "ShellListingKind",
    "ShellListingStatus",
    "ShellMarketQueryResult",
    "ShellMonetizationModel",
    "ShellPartnerGroup",
    "create_shell_inquiry",
    "create_shell_listing",
    "get_shell_listing",
    "list_shell_inquiries",
    "list_shell_listings",
    "update_shell_listing_status",
]
