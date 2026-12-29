"""Shared thread-safe persistence, anti-scam guards, school-email verification,
and Season Pass entitlements for UniWay Platform Services (Core A).

Strict anti-fabrication contract (PRODUCT.md):
- Fresh state files ALWAYS initialize with empty collections (`[]` / `{}`).
- Never seed synthetic student cases, fake listings, fake orders, or fake counts.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Literal, TypeVar
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel, Field

from ..access_control import SCHOOL_EMAIL_DOMAINS, school_from_email
from ..models import utc_now
from ..settings import DEFAULT_DATA_DIR
from ..university_registry import SUPPORTED_UNIVERSITIES, UniversityProfile

T = TypeVar("T")

STATE_FILENAME = "platform_services_state.json"

SEASON_PASS_NAME = "申請季通行證"
SEASON_PASS_PRICE_NTD = 490
SEASON_PASS_DURATION_DAYS = 120
SEASON_PASS_BENEFITS: tuple[str, ...] = (
    "學分抵免地圖：完整解鎖課綱筆記、駁回原因與 CSV 匯出",
    "申請季 4 個月（120 天）一次付費免自動續扣",
    "落選復活計畫下一梯次優先續購保障",
)

_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[Path, threading.RLock] = {}

# Strictly validated RFC-like email syntax (no whitespace, valid labels).
_EMAIL_SYNTAX_RE = re.compile(
    r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)

# Explicit non-.edu.tw university mail domains plus all access_control domains.
_EXPLICIT_EXTRA_SCHOOL_DOMAINS: tuple[str, ...] = (
    "cycu.org.tw",
    "ntut.org.tw",
)


def _collect_trusted_school_domains() -> frozenset[str]:
    domains: set[str] = set(_EXPLICIT_EXTRA_SCHOOL_DOMAINS)
    for suffixes in SCHOOL_EMAIL_DOMAINS.values():
        for suffix in suffixes:
            cleaned = suffix.strip().lower().lstrip(".")
            if cleaned:
                domains.add(cleaned)
    for uni in SUPPORTED_UNIVERSITIES:
        host = (urlsplit(uni.official_url or "").hostname or "").strip().lower()
        if host and (host.endswith(".edu.tw") or host.endswith(".org.tw")):
            domains.add(host)
    return frozenset(domains)


TRUSTED_SCHOOL_EMAIL_DOMAINS: frozenset[str] = _collect_trusted_school_domains()


def _normalize_datetime(value: datetime | None) -> datetime:
    current = value or utc_now()
    if current.tzinfo is None:
        return current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def _parse_iso_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return _normalize_datetime(value)
    if isinstance(value, str) and value.strip():
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return _normalize_datetime(parsed)
    return None


def normalize_user_key(user_key: str | None) -> str:
    return (user_key or "").strip().casefold()


def state_file_path(data_dir: Path | str | None = None) -> Path:
    base = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    return base / STATE_FILENAME


def _lock_for_path(path: Path) -> threading.RLock:
    resolved = path.resolve()
    with _LOCKS_GUARD:
        lock = _PATH_LOCKS.get(resolved)
        if lock is None:
            lock = threading.RLock()
            _PATH_LOCKS[resolved] = lock
        return lock


def default_state() -> dict[str, Any]:
    """Return an empty initial store state with zero fabricated entries."""
    return {
        "version": 1,
        "season_passes": {},
        "credit_transfer_cases": [],
        "document_review_orders": [],
        "shell_listings": [],
        "shell_inquiries": [],
    }


def _normalize_state_dict(raw: Any) -> dict[str, Any]:
    base = default_state()
    if not isinstance(raw, dict):
        return base
    base["version"] = int(raw.get("version") or 1)
    if isinstance(raw.get("season_passes"), dict):
        base["season_passes"] = dict(raw["season_passes"])
    for list_key in (
        "credit_transfer_cases",
        "document_review_orders",
        "shell_listings",
        "shell_inquiries",
    ):
        value = raw.get(list_key)
        if isinstance(value, list):
            base[list_key] = list(value)
    return base


def _read_state_unlocked(path: Path) -> dict[str, Any]:
    if not path.exists():
        return default_state()
    raw_text = path.read_text(encoding="utf-8")
    if not raw_text.strip():
        return default_state()
    return _normalize_state_dict(json.loads(raw_text))


def _write_state_atomic_unlocked(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(state, ensure_ascii=False, indent=2, default=str)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".platform_services_",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def load_state(data_dir: Path | str | None = None) -> dict[str, Any]:
    """Thread-safely read the persisted state (returns a deep copy)."""
    path = state_file_path(data_dir)
    with _lock_for_path(path):
        return copy.deepcopy(_read_state_unlocked(path))


def save_state(state: dict[str, Any], data_dir: Path | str | None = None) -> Path:
    """Thread-safely atomically persist the full state dictionary."""
    path = state_file_path(data_dir)
    normalized = _normalize_state_dict(state)
    with _lock_for_path(path):
        _write_state_atomic_unlocked(path, normalized)
    return path


def mutate_state(
    data_dir: Path | str | None,
    mutator: Callable[[dict[str, Any]], T],
) -> T:
    """Atomically load, mutate in-place under lock, and write back state."""
    path = state_file_path(data_dir)
    with _lock_for_path(path):
        state = _read_state_unlocked(path)
        result = mutator(state)
        _write_state_atomic_unlocked(path, _normalize_state_dict(state))
        return result


# ── Verified School Email Checks ─────────────────────────────────────────────


def is_verified_school_email(email: str | None) -> bool:
    """Return True if *email* is a valid email on a Taiwan university mail domain.

    Accepts:
    - Any valid institution subdomain under `.edu.tw` (e.g. `ntu.edu.tw`, `g.nccu.edu.tw`,
      NOT bare `user@edu.tw`)
    - Explicit campus domains `cycu.org.tw`, `ntut.org.tw` and their subdomains
    - Every school domain registered in `access_control.SCHOOL_EMAIL_DOMAINS` and
      `university_registry.SUPPORTED_UNIVERSITIES`
    """
    if not email or not isinstance(email, str):
        return False
    normalized = email.strip().lower()
    if not normalized or not _EMAIL_SYNTAX_RE.fullmatch(normalized):
        return False
    _, _, domain = normalized.rpartition("@")
    if not domain or domain == "edu.tw":
        return False
    labels = domain.split(".")
    if domain.endswith(".edu.tw") and len(labels) >= 3 and all(labels):
        return True
    for suffix in TRUSTED_SCHOOL_EMAIL_DOMAINS:
        if domain == suffix or domain.endswith(f".{suffix}"):
            return True
    return False


def infer_school_from_email(email: str | None) -> UniversityProfile | None:
    """Resolve the Taiwan UniversityProfile corresponding to a school email, if known."""
    if not is_verified_school_email(email):
        return None
    direct = school_from_email(email)
    if direct is not None:
        return direct
    domain = (email or "").strip().lower().rpartition("@")[2]
    for uni in SUPPORTED_UNIVERSITIES:
        host = (urlsplit(uni.official_url or "").hostname or "").strip().lower()
        if not host:
            continue
        # Compare registrable campus base domain, e.g., oia.cgu.edu.tw -> cgu.edu.tw
        parts = host.split(".")
        if len(parts) >= 3 and host.endswith(".edu.tw"):
            campus_root = ".".join(parts[-3:])
            if domain == campus_root or domain.endswith(f".{campus_root}"):
                return uni
    return None


# ── Anti-Contact & Anti-Bank-Scam Guard ──────────────────────────────────────

_EMAIL_IN_TEXT_RE = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    re.IGNORECASE,
)

_PHONE_IN_TEXT_RE = re.compile(
    r"(?:\+?886[-\s]?)?0?9\d{2}[-\s]?\d{3}[-\s]?\d{3}\b|"
    r"\+\d{1,3}[-\s]?\(?\d{1,4}\)?[-\s]?\d{3,4}[-\s]?\d{3,4}\b|"
    r"(?:電話|手機|聯絡電話|\btel\b|\bphone\b|\bmobile\b)\s*[:：#]?\s*\+?[\d\s\-()]{7,18}",
    re.IGNORECASE,
)

_SOCIAL_HANDLE_RE = re.compile(
    r"(?:\b(?:LINE|IG|Instagram|Telegram|TG|Discord|WeChat|WhatsApp|KakaoTalk)\b"
    r"\s*(?:ID|帳號|帳|群|號碼|號)?\s*[:：=@]?\s*@?[A-Za-z0-9_.-]{3,})|"
    r"(?:(?:加\s*賴|賴\s*(?:ID|帳號)|微信\s*(?:ID|帳號|號)?)\s*[:：=@]?\s*@?[A-Za-z0-9_.-]{3,})|"
    r"(?:https?://)?(?:line\.me|t\.me|wa\.me|instagram\.com|ig\.me)/[A-Za-z0-9_.~/-]+",
    re.IGNORECASE,
)

_IDENTITY_DOC_RE = re.compile(
    r"\b[A-Z][1289]\d{8}\b|"
    r"\b3\d{8}\b|"
    r"(?:護照(?:號碼|編號)?|身[分份]證(?:字號|號碼)?|居留證(?:字號|號碼)?|"
    r"\bpassport(?:\s*(?:number|no\.?))?\b|\b(?:national\s+)?id(?:entification)?(?:\s*(?:number|no\.?))?\b)"
    r"\s*[:：#]?\s*[A-Z]{0,3}\d{6,12}(?![A-Z0-9])",
    re.IGNORECASE,
)

# IBAN (e.g. DE89 3704 0044 0532 0130 00, FR76 ..., GB29 ...)
_IBAN_RE = re.compile(
    r"\b[A-Z]{2}\d{2}(?:[\s-]?[A-Z0-9]{4}){3,7}(?:[\s-]?[A-Z0-9]{1,4})?\b"
)

# Explicit bank/wire/crypto transfer instructions or labeled account numbers
_BANK_SCAM_LABEL_RE = re.compile(
    r"(?:銀行帳號|匯款帳號|轉帳帳號|郵局帳號|帳戶號碼|局號帳號|分行帳號|"
    r"先匯款|先轉帳|匯款至|轉帳至|電匯至|訂金匯至|保證金匯至|預付訂金至|"
    r"西聯匯款|\bWestern\s*Union\b|\bMoneyGram\b|\bUSDT\b|\bTRC20\b|\bERC20\b|"
    r"\bIBAN\b|\bSWIFT(?:\s*CODE)?\b|\bBIC\b|\bwire\s*transfer\b|"
    r"\bbank\s*account(?:\s*(?:number|no\.?))?\b|\brouting\s*(?:number|no\.?)\b)"
    r"(?:\s*[:：#]?\s*[A-Za-z0-9\s-]{4,34})?",
    re.IGNORECASE,
)

# Taiwan bank code + multi-segment account or raw 10-16 digit bank/card account numbers
_BANK_ACCOUNT_DIGITS_RE = re.compile(
    r"(?<!\d)(?:00[4-9]|01[1-9]|02[1-9]|05[0-9]|081|10[1-9]|700|80[3-9]|81[0-9]|82[2-9])"
    r"[-\s]\d{3,4}[-\s]\d{3,4}(?:[-\s]\d{2,6})?(?!\d)|"
    r"(?<!\d)\d{3,5}(?:[-\s]\d{3,5}){2,3}(?!\d)|"
    r"(?<!\d)\d{10,16}(?!\d)"
)


def assert_no_public_contact_or_bank_scam(*values: str) -> None:
    """Reject public contact details, personal IDs, and bank/wire-transfer numbers.

    Raises ``ValueError`` with a clear Traditional Chinese explanation when any
    prohibited pattern is detected.
    """
    combined = unicodedata.normalize(
        "NFKC",
        " ".join(str(v) for v in values if v is not None and str(v).strip()),
    )
    if not combined:
        return

    if _IDENTITY_DOC_RE.search(combined):
        raise ValueError("公開欄位嚴禁填寫身分證字號、居留證號或護照號碼等敏感個資。")

    if _IBAN_RE.search(combined) or _BANK_SCAM_LABEL_RE.search(combined) or _BANK_ACCOUNT_DIGITS_RE.search(combined):
        raise ValueError(
            "公開欄位禁止張貼銀行帳號、IBAN／SWIFT 匯款代碼、先匯款指示或加密貨幣轉帳資訊，以防範交易詐騙。"
        )

    if _EMAIL_IN_TEXT_RE.search(combined):
        raise ValueError("公開欄位請勿直接填寫個人 Email，請透過站內安全訊息聯繫。")

    if _PHONE_IN_TEXT_RE.search(combined):
        raise ValueError("公開欄位請勿直接填寫手機或聯絡電話，請透過站內安全訊息聯繫。")

    if _SOCIAL_HANDLE_RE.search(combined):
        raise ValueError("公開欄位請勿直接填寫 LINE、IG、Telegram、WhatsApp 等私人社群帳號或連結。")


# ── Season Pass Entitlements (NT$490 / 4 個月 = 120 天) ──────────────────────


class SeasonPassEntitlement(BaseModel):
    pass_id: str = ""
    user_key: str = ""
    plan_name: str = SEASON_PASS_NAME
    price_ntd: int = SEASON_PASS_PRICE_NTD
    duration_days: int = SEASON_PASS_DURATION_DAYS
    status: Literal["inactive", "pending_payment", "active", "expired"] = "inactive"
    is_active: bool = False
    payment_method: str | None = None
    payment_reference: str | None = None
    purchased_at: datetime | None = None
    activated_at: datetime | None = None
    expires_at: datetime | None = None
    days_remaining: int = Field(default=0, ge=0)
    renewal_count: int = Field(default=0, ge=0)
    benefits: list[str] = Field(default_factory=lambda: list(SEASON_PASS_BENEFITS))
    updated_at: datetime = Field(default_factory=utc_now)


def _record_to_season_pass(
    record: dict[str, Any] | None,
    *,
    user_key: str,
    now: datetime,
) -> SeasonPassEntitlement:
    if not record:
        return SeasonPassEntitlement(
            pass_id="",
            user_key=user_key,
            status="inactive",
            is_active=False,
            days_remaining=0,
            updated_at=now,
        )

    raw_status = str(record.get("status") or "inactive")
    purchased_at = _parse_iso_datetime(record.get("purchased_at"))
    activated_at = _parse_iso_datetime(record.get("activated_at"))
    expires_at = _parse_iso_datetime(record.get("expires_at"))
    updated_at = _parse_iso_datetime(record.get("updated_at")) or now

    status: Literal["inactive", "pending_payment", "active", "expired"]
    is_active = False
    days_remaining = 0

    if raw_status == "active" and expires_at is not None:
        if expires_at > now:
            status = "active"
            is_active = True
            remaining_seconds = (expires_at - now).total_seconds()
            days_remaining = max(1, int((remaining_seconds + 86399) // 86400))
        else:
            status = "expired"
    elif raw_status == "pending_payment":
        status = "pending_payment"
    elif raw_status == "expired":
        status = "expired"
    else:
        status = "inactive"

    return SeasonPassEntitlement(
        pass_id=str(record.get("pass_id") or ""),
        user_key=str(record.get("user_key") or user_key),
        plan_name=str(record.get("plan_name") or SEASON_PASS_NAME),
        price_ntd=int(record.get("price_ntd") or SEASON_PASS_PRICE_NTD),
        duration_days=int(record.get("duration_days") or SEASON_PASS_DURATION_DAYS),
        status=status,
        is_active=is_active,
        payment_method=record.get("payment_method"),
        payment_reference=record.get("payment_reference"),
        purchased_at=purchased_at,
        activated_at=activated_at,
        expires_at=expires_at,
        days_remaining=days_remaining,
        renewal_count=int(record.get("renewal_count") or 0),
        benefits=list(SEASON_PASS_BENEFITS),
        updated_at=updated_at,
    )


def get_season_pass_status(
    user_key: str | None,
    *,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> SeasonPassEntitlement:
    """Return the Season Pass status for *user_key* (inactive when absent)."""
    current = _normalize_datetime(now)
    key = normalize_user_key(user_key)
    if not key:
        return _record_to_season_pass(None, user_key="", now=current)
    state = load_state(data_dir)
    record = state["season_passes"].get(key)
    return _record_to_season_pass(record, user_key=key, now=current)


def has_active_season_pass(
    user_key: str | None,
    *,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> bool:
    return get_season_pass_status(user_key, data_dir=data_dir, now=now).is_active


def create_or_activate_season_pass(
    user_key: str,
    *,
    payment_reference: str | None = None,
    payment_method: str = "bank_transfer",
    activate_immediately: bool = False,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> SeasonPassEntitlement:
    """Create a pending Season Pass checkout, activate it, or renew an existing pass.

    - Price is fixed at NT$490 per 120-day (4-month) cycle.
    - When ``activate_immediately=False``, creates/updates a ``pending_payment`` record
      unless the user already has an active pass (in which case a pending renewal keeps
      current active expiry untouched until activated, or stores pending checkout info).
    - When ``activate_immediately=True``, activates for 120 days from *now*, or extends
      by +120 days from the existing ``expires_at`` if already active (incrementing
      ``renewal_count``).
    """
    key = normalize_user_key(user_key)
    if not key:
        raise ValueError("請提供有效的使用者帳號識別碼（user_key）。")
    cleaned_ref = (payment_reference or "").strip() or None
    cleaned_method = (payment_method or "bank_transfer").strip() or "bank_transfer"
    current = _normalize_datetime(now)

    def _mutate(state: dict[str, Any]) -> SeasonPassEntitlement:
        passes: dict[str, Any] = state["season_passes"]
        existing = passes.get(key)
        existing_expires = _parse_iso_datetime(existing.get("expires_at")) if existing else None
        existing_active = bool(
            existing
            and existing.get("status") == "active"
            and existing_expires is not None
            and existing_expires > current
        )
        existing_had_activated = bool(existing and existing.get("activated_at"))

        if activate_immediately:
            if existing_active and existing_expires is not None:
                # Renewal on top of active pass: stack 120 days from current expiry.
                new_expires = existing_expires + timedelta(days=SEASON_PASS_DURATION_DAYS)
                renewal_count = int(existing.get("renewal_count") or 0) + 1
                activated_at = _parse_iso_datetime(existing.get("activated_at")) or current
            elif existing_had_activated:
                # Renewal after expiry: start fresh 120-day cycle from now.
                new_expires = current + timedelta(days=SEASON_PASS_DURATION_DAYS)
                renewal_count = int(existing.get("renewal_count") or 0) + 1
                activated_at = current
            else:
                new_expires = current + timedelta(days=SEASON_PASS_DURATION_DAYS)
                renewal_count = int(existing.get("renewal_count") or 0) if existing else 0
                activated_at = current

            record = {
                "pass_id": (existing.get("pass_id") if existing else None) or f"sp-{uuid4().hex[:12]}",
                "user_key": key,
                "plan_name": SEASON_PASS_NAME,
                "price_ntd": SEASON_PASS_PRICE_NTD,
                "duration_days": SEASON_PASS_DURATION_DAYS,
                "status": "active",
                "payment_method": cleaned_method,
                "payment_reference": cleaned_ref or (existing.get("payment_reference") if existing else None),
                "purchased_at": (existing.get("purchased_at") if existing and existing.get("purchased_at") else current.isoformat()),
                "activated_at": activated_at.isoformat(),
                "expires_at": new_expires.isoformat(),
                "renewal_count": renewal_count,
                "updated_at": current.isoformat(),
            }
            passes[key] = record
            return _record_to_season_pass(record, user_key=key, now=current)

        # Pending checkout / bank transfer creation
        if existing_active:
            # Keep active entitlement intact while recording pending renewal reference.
            record = dict(existing)
            record["payment_method"] = cleaned_method
            if cleaned_ref:
                record["payment_reference"] = cleaned_ref
            record["updated_at"] = current.isoformat()
            passes[key] = record
            return _record_to_season_pass(record, user_key=key, now=current)

        record = {
            "pass_id": (existing.get("pass_id") if existing else None) or f"sp-{uuid4().hex[:12]}",
            "user_key": key,
            "plan_name": SEASON_PASS_NAME,
            "price_ntd": SEASON_PASS_PRICE_NTD,
            "duration_days": SEASON_PASS_DURATION_DAYS,
            "status": "pending_payment",
            "payment_method": cleaned_method,
            "payment_reference": cleaned_ref,
            "purchased_at": current.isoformat(),
            "activated_at": existing.get("activated_at") if existing else None,
            "expires_at": existing.get("expires_at") if existing else None,
            "renewal_count": int(existing.get("renewal_count") or 0) if existing else 0,
            "updated_at": current.isoformat(),
        }
        passes[key] = record
        return _record_to_season_pass(record, user_key=key, now=current)

    return mutate_state(data_dir, _mutate)


__all__ = [
    "SEASON_PASS_BENEFITS",
    "SEASON_PASS_DURATION_DAYS",
    "SEASON_PASS_NAME",
    "SEASON_PASS_PRICE_NTD",
    "STATE_FILENAME",
    "TRUSTED_SCHOOL_EMAIL_DOMAINS",
    "SeasonPassEntitlement",
    "assert_no_public_contact_or_bank_scam",
    "create_or_activate_season_pass",
    "default_state",
    "get_season_pass_status",
    "has_active_season_pass",
    "infer_school_from_email",
    "is_verified_school_email",
    "load_state",
    "mutate_state",
    "normalize_user_key",
    "save_state",
    "state_file_path",
]
