"""Explicit NCU reference-document conditions; never infer rules from prose."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from .models import DocumentApplicability, PartnerDocumentPreparationState
from .ncu_eligibility import is_ncu
from .school_identity import same_school

POLICIES = Path(__file__).parent / "official_data/ncu/document-conditions.json"

_POLICY_INDEX_LOCK = threading.Lock()
_POLICY_INDEX_CACHE: tuple[tuple[str, int, int], dict[str, tuple[dict, ...]]] | None = None


def _policies_by_requirement() -> dict[str, tuple[dict, ...]]:
    global _POLICY_INDEX_CACHE
    path = Path(POLICIES)
    stat = path.stat()
    sig = (str(path), stat.st_mtime_ns, stat.st_size)
    cached = _POLICY_INDEX_CACHE
    if cached is not None and cached[0] == sig:
        return cached[1]
    with _POLICY_INDEX_LOCK:
        cached = _POLICY_INDEX_CACHE
        if cached is not None and cached[0] == sig:
            return cached[1]
        raw = json.loads(path.read_text(encoding="utf-8"))
        grouped: dict[str, list[dict]] = {}
        for row in raw:
            grouped.setdefault(row["requirement_name"], []).append(row)
        indexed = {name: tuple(rows) for name, rows in grouped.items()}
        _POLICY_INDEX_CACHE = (sig, indexed)
        return indexed


def preparation_state_key(school_name, academic_year=None, application_round=None, semester=None):
    return json.dumps([school_name, academic_year or "", application_round or "", semester or ""], ensure_ascii=False, separators=(",", ":"))


def document_applicability(home_university, partner_university, requirement, state=None):
    if not is_ncu(home_university):
        return None
    candidates = _policies_by_requirement().get(requirement.name)
    if not candidates:
        return None
    policy = next((p for p in candidates if same_school(p["school_name"], partner_university)), None)
    if policy is None:
        return None
    state = state or PartnerDocumentPreparationState()
    if policy.get("requires_institutional_confirmation"):
        status, reason = "needs_confirmation", policy["confirmation_note"]
    elif policy["requires_on_campus_housing"] and state.housing_choice == "off_campus":
        status, reason = "not_applicable", "已選校外住宿；這項校內宿舍文件不適用。"
    elif state.host_admission_status == "not_accepted":
        status, reason = "deferred", "尚未取得外校錄取；錄取後再依接收通知準備，暫不列初次申請必繳。"
    elif state.host_admission_status == "unknown":
        status, reason = "needs_confirmation", "外校錄取狀態未知，先確認錄取階段。"
    elif policy["requires_on_campus_housing"] and state.housing_choice == "unknown":
        status, reason = "needs_confirmation", "已取得外校錄取，住宿選擇未知；先確認是否住校內宿舍。"
    else:
        status, reason = "applicable", "已符合這份參考文件的錄取／住宿條件，可依接收通知準備。"
    return DocumentApplicability(
        requirement_name=requirement.name,
        status=status,
        note=f"{reason} {policy['scope_note']} 116當期來源適用性仍待核實，條件符合不代表當期必繳已核准。",
        source_urls=policy["source_urls"],
    )
