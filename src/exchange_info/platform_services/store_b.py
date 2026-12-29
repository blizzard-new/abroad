"""Self-contained thread-safe atomic JSON persistence and safety guards for Backend Core B (Modules 4–7).

Kept strictly independent from ``store.py`` (Core A) so Core A and Core B never
contend on the same state file or source file.
"""

from __future__ import annotations

import copy
import json
import os
import re
import threading
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar
from urllib.parse import urlsplit
from uuid import uuid4

from ..access_control import SCHOOL_EMAIL_DOMAINS
from ..university_registry import SUPPORTED_UNIVERSITIES

TAIPEI_TZ = timezone(timedelta(hours=8))
CORE_B_STATE_FILENAME = "platform_services_core_b_state.json"

_STORE_LOCK = threading.RLock()
T = TypeVar("T")

_EXTRA_SCHOOL_ROOT_DOMAINS: frozenset[str] = frozenset(
    {
        "cycu.org.tw",
        "ntut.org.tw",
    }
)


def _extract_university_root_domains() -> frozenset[str]:
    roots: set[str] = set(_EXTRA_SCHOOL_ROOT_DOMAINS)
    for suffixes in SCHOOL_EMAIL_DOMAINS.values():
        for suffix in suffixes:
            cleaned = suffix.strip().lower()
            if cleaned:
                roots.add(cleaned)
    for uni in SUPPORTED_UNIVERSITIES:
        host = (urlsplit(uni.official_url).hostname or "").strip().lower()
        if not host:
            continue
        parts = host.split(".")
        if host.endswith(".edu.tw") and len(parts) >= 3:
            roots.add(".".join(parts[-3:]))
        elif host.endswith(".org.tw") and len(parts) >= 3:
            roots.add(".".join(parts[-3:]))
    return frozenset(roots)


VERIFIED_SCHOOL_ROOT_DOMAINS: frozenset[str] = _extract_university_root_domains()

_EMAIL_RE = re.compile(r"^[A-Z0-9._%+-]+@([A-Z0-9-]+(?:\.[A-Z0-9-]+)+)$", re.IGNORECASE)

_IDENTITY_RE = re.compile(
    r"(?<![A-Z0-9_])(?:護照(?:號碼|編號)?|身[分份]證(?:字號|號碼)?|"
    r"passport(?:\s*(?:number|no\.?))?|(?:national\s+)?id(?:entification)?(?:\s*(?:number|no\.?))?)"
    r"\s*[:：#]?\s*[A-Z]{0,3}\d{6,12}(?![A-Z0-9])|"
    r"(?<![A-Z0-9])[A-Z][12]\d{8}(?![A-Z0-9])",
    re.IGNORECASE,
)

_CONTACT_RE = re.compile(
    r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}|"
    r"(?:\+?886[-\s]?)?0?9\d{2}[-\s]?\d{3}[-\s]?\d{3}(?!\d)|"
    r"\+\d{1,3}[-\s]?\d{2,4}[-\s]?\d{3,4}[-\s]?\d{3,4}(?!\d)|"
    r"(?<![A-Z0-9_])(?:Instagram|Telegram|Discord|WhatsApp|WeChat|微信)"
    r"(?:\s*(?:ID|帳號|號))?\s*[:：]?\s*@?[A-Z0-9_-]+(?:\.[A-Z0-9_-]+)*|"
    r"(?<![A-Z0-9_])(?:LINE|IG|TG)"
    r"(?:\s*(?:ID|帳號|號)\s*[:：]?\s*@?[A-Z0-9_-]{3,}(?:\.[A-Z0-9_-]+)*|"
    r"\s*[:：]\s*@?[A-Z0-9_-]{3,}(?:\.[A-Z0-9_-]+)*|"
    r"\s+@[A-Z0-9_-]{3,}(?:\.[A-Z0-9_-]+)*|"
    r"\s+(?=[A-Z0-9_-]*[\d_]|[A-Z0-9_-]+\.[A-Z0-9_-])[A-Z0-9_-]+(?:\.[A-Z0-9_-]+)*)",
    re.IGNORECASE,
)

_BANK_SCAM_RE = re.compile(
    r"(?:銀行帳號|匯款帳號|轉帳帳號|郵局帳號|帳戶號碼|匯款戶頭|收款帳號|IBAN)\s*[:：#]?\s*[A-Z0-9-\s]{6,}|"
    r"(?<!\d)(?:\d{3,4}[-\s]){2,3}\d{4,6}(?!\d)|"
    r"(?<!\d)\d{10,16}(?!\d)",
    re.IGNORECASE,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def taipei_today() -> date:
    return datetime.now(TAIPEI_TZ).date()


def normalize_text(value: str | None) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split()).strip()


def normalize_lookup_key(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", normalized)


def is_verified_school_email(email: str | None) -> bool:
    """Return True if ``email`` belongs to a recognized Taiwan university email domain."""
    cleaned = unicodedata.normalize("NFKC", str(email or "")).strip().lower()
    if not cleaned:
        return False
    match = _EMAIL_RE.fullmatch(cleaned)
    if not match:
        return False
    domain = match.group(1).lower()
    parts = domain.split(".")
    if domain.endswith(".edu.tw") and len(parts) >= 3 and all(parts):
        return True
    for root in VERIFIED_SCHOOL_ROOT_DOMAINS:
        if domain == root or domain.endswith(f".{root}"):
            return True
    return False


def extract_email_domain(email: str | None) -> str:
    cleaned = unicodedata.normalize("NFKC", str(email or "")).strip().lower()
    match = _EMAIL_RE.fullmatch(cleaned)
    return match.group(1).lower() if match else ""


def assert_no_identity_documents(*values: str | None) -> None:
    """Reject passport numbers or national ID numbers in any user-submitted field."""
    text = unicodedata.normalize("NFKC", " ".join(str(v) for v in values if v))
    if _IDENTITY_RE.search(text):
        raise ValueError("請勿填寫護照號碼或身分證字號等敏感身分資料。")


def assert_no_public_contact_or_bank_scam(*values: str | None) -> None:
    """Reject phone numbers, emails, social handles, IDs, or bank account numbers in public/pre-confirm fields."""
    assert_no_identity_documents(*values)
    text = unicodedata.normalize("NFKC", " ".join(str(v) for v in values if v))
    if _CONTACT_RE.search(text):
        raise ValueError("請勿直接填寫 Email、手機號碼或 LINE／IG／Telegram 等私人聯絡帳號。")
    if _BANK_SCAM_RE.search(text):
        raise ValueError("請勿在公開欄位或確認前訊息填寫銀行／郵局匯款帳號，以防詐騙風險。")


def _empty_state() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "mentors": {},
        "mentor_bookings": {},
        "oia_overrides": {},
        "oia_revisions": {},
        "oia_signals": {},
        "survival_progress": {},
    }


def _resolve_state_path(data_dir: Path | str | None) -> Path | None:
    if data_dir is None:
        return None
    return Path(data_dir) / CORE_B_STATE_FILENAME


def _read_state_unlocked(path: Path | None) -> dict[str, Any]:
    base = _empty_state()
    if path is None or not path.exists():
        return base
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return base
    if not isinstance(raw, dict):
        return base
    for key in (
        "mentors",
        "mentor_bookings",
        "oia_overrides",
        "oia_revisions",
        "oia_signals",
        "survival_progress",
    ):
        value = raw.get(key)
        if isinstance(value, dict):
            base[key] = copy.deepcopy(value)
    return base


def _atomic_write_json_unlocked(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    encoded = json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True)
    try:
        with tmp_path.open("w", encoding="utf-8") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def load_core_b_state(data_dir: Path | str | None) -> dict[str, Any]:
    """Read a defensive copy of the Core B persisted JSON state."""
    path = _resolve_state_path(data_dir)
    with _STORE_LOCK:
        return copy.deepcopy(_read_state_unlocked(path))


def mutate_core_b_state(
    data_dir: Path | str | None,
    mutator: Callable[[dict[str, Any]], T],
) -> T:
    """Atomically load, mutate, and persist Core B state under an in-process lock."""
    path = _resolve_state_path(data_dir)
    with _STORE_LOCK:
        state = _read_state_unlocked(path)
        result = mutator(state)
        if path is not None:
            _atomic_write_json_unlocked(path, state)
        return result
