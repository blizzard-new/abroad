"""CGU edition of the existing UniWay platform, in a dedicated demo process."""
from __future__ import annotations

from abc import ABC, abstractmethod
import copy
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
import hashlib
import html
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import threading
import unicodedata
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .cgu_demo_content import CGU_REQUIRED_DOCUMENTS as OFFICIAL_REQUIRED_DOCS

STATIC = Path(__file__).parent / "static"
CONTENT = Path(__file__).parent / "demo_data/content.json"
# "合作構想示意": three static, fictional pages. Served only by this demo process
# (never by the production app). The URL segment is only ever a key into this
# allowlist, so no request value is used to build a file path.
PREVIEW_DIR = Path(__file__).parent / "demo_data/preview"
PREVIEW_PAGES = {"office": "office.html", "inquiry": "inquiry.html", "report": "report.html"}
ASSET_VERSION = "20261118-cgu-online-intake"
COOKIE = "uniway_cgu_demo_session"
HOME = "長庚大學"
UPLOAD_NOTICE = "檔案僅用於完整性檢查，不會保存內容。"
MATCH_MODE_LABEL = "依國際處公告與常見問題回覆"
TAIPEI_TZ = timezone(timedelta(hours=8))
RECEIPT_PREFIX_MAP = {"APP": "A", "INQ": "Q", "RPT": "R", "A": "A", "Q": "Q", "R": "R"}
REQUIRED_DOC_MAP = {item["key"]: item for item in OFFICIAL_REQUIRED_DOCS}

RETURN_REPORT_SECTIONS: list[dict[str, str]] = [
    {"key": "preparation", "title": "出國前準備"},
    {"key": "academics", "title": "上課情形"},
    {"key": "daily_life", "title": "日常生活"},
    {"key": "extracurricular", "title": "課外活動及其他"},
]
MIN_REPORT_SECTION_CHARS = 300

STOPWORDS = (
    "虛構示範提問", "請問一下", "我想請問", "想請問", "我想問", "請問", "想問", "想了解", "請問一下喔",
    "要向哪個窗口", "找哪個窗口", "哪個窗口", "要找誰", "找誰",
    "怎麼預約", "怎麼登記", "怎麼申請", "怎麼租借", "怎麼辦理", "怎麼填", "怎麼辦",
    "如何預約", "如何申請", "如何辦理", "如何登記",
    "什麼時候", "多少錢", "是多少", "在哪裡", "在哪搭", "在哪",
    "還有", "以及", "可以", "需要", "是否", "什麼", "怎麼", "如何", "哪裡", "哪些", "哪個", "多少",
    "跟", "與", "及", "和", "或", "的", "了", "嗎", "呢", "吧", "喔", "啊", "在", "有", "要",
)

GENERIC_AUTO_TERMS = frozenset({
    "請問", "想問", "問題", "方式", "流程", "規定", "預約", "申請", "辦理", "登記", "查詢", "詢問",
    "窗口", "時間", "編號", "長庚", "長庚大學", "大學", "學校", "國際", "國際處", "國際事務處",
    "交換", "學生", "學期", "校內", "合作", "合作校", "姐妹校", "姊妹校", "特殊", "一般", "相關",
    "可以", "需要", "如果", "之後", "怎麼", "如何", "什麼",
})


class ConnectorValidationError(ValueError):
    """Domain validation error returned as HTTP 422 by demo connector endpoints."""

    def __init__(self, message: str, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.extra = extra or {}


def _now_taipei_iso() -> str:
    return datetime.now(TAIPEI_TZ).isoformat(timespec="seconds")


def _count_report_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", str(text or "")))


def _normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(text or "")).lower()
    return re.sub(r"[\s,.;:!?，。！？、；：「」『』（）()\[\]【】/\\·\-]+", "", normalized)


def _extract_auto_keywords(question: str) -> list[str]:
    cleaned = unicodedata.normalize("NFKC", str(question or "")).strip()
    cleaned = re.sub(r"[（(]虛構示範[^）)]*[）)]", " ", cleaned)
    for stop in STOPWORDS:
        cleaned = cleaned.replace(stop, " ")
    raw_tokens = re.findall(r"[\u4e00-\u9fff]{2,24}|[a-zA-Z0-9]{2,24}", cleaned)
    seen: list[str] = []

    def _add(term: str) -> None:
        low = term.strip().lower()
        if len(low) >= 2 and low not in GENERIC_AUTO_TERMS and low not in seen:
            seen.append(low)

    for tok in raw_tokens:
        if re.fullmatch(r"[\u4e00-\u9fff]+", tok):
            if len(tok) <= 6:
                _add(tok)
            for n in (3, 2):
                if len(tok) >= n:
                    for idx in range(len(tok) - n + 1):
                        _add(tok[idx : idx + n])
        else:
            _add(tok)

    if not seen and question.strip():
        norm_fallback = _normalize_text(question)[:12]
        if norm_fallback:
            seen.append(norm_fallback)
    return seen[:28]


def _partner_school_aliases(name: str) -> set[str]:
    raw = str(name or "").strip()
    full_norm = _normalize_text(raw)
    if not full_norm:
        return set()
    aliases = {full_norm}
    m = re.match(r"^([^\x00-\x7f]+?)\s+([A-Za-z].*)$", raw)
    if m:
        zh_norm = _normalize_text(m.group(1))
        en_norm = _normalize_text(m.group(2))
        if zh_norm:
            aliases.add(zh_norm)
        if en_norm:
            aliases.add(en_norm)
    return aliases


def _partner_school_matches(report_school: str, query_school: str) -> bool:
    r_aliases = _partner_school_aliases(report_school)
    q_aliases = _partner_school_aliases(query_school)
    if not r_aliases or not q_aliases:
        return False
    r_full = _normalize_text(report_school)
    q_full = _normalize_text(query_school)
    # If both carry bilingual full names, require exact full normalized equality so distinct schemes
    # (e.g. "明尼蘇達大學 University of Minnesota" vs "... (GO Minnesota方案)") never cross-bleed.
    if len(r_aliases) > 1 and len(q_aliases) > 1:
        return r_full == q_full
    return q_full in r_aliases or r_full in q_aliases


def _sanitize_doc_meta(doc_key: str, meta: dict[str, Any]) -> dict[str, Any]:
    if doc_key not in REQUIRED_DOC_MAP:
        raise ConnectorValidationError(f"未知的應備文件項目：{doc_key}")
    sha = str(meta.get("sha256") or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ConnectorValidationError("檔案 SHA-256 格式不正確。")
    size = int(meta.get("size") or 0)
    if size <= 0:
        raise ConnectorValidationError("檔案大小必須大於 0 位元組。")
    # Explicitly whitelist ONLY metadata keys; never persist raw content/bytes.
    return {
        "doc_key": doc_key,
        "doc_title": REQUIRED_DOC_MAP[doc_key]["title"],
        "filename": Path(str(meta.get("filename") or f"{doc_key}.pdf")).name[:120],
        "size": size,
        "content_type": str(meta.get("content_type") or "application/octet-stream")[:100],
        "sha256": sha,
        "uploaded_at": str(meta.get("uploaded_at") or _now_taipei_iso()),
    }


def _build_precheck_summary(files_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
    provided = [files_map[d["key"]] for d in OFFICIAL_REQUIRED_DOCS if d["key"] in files_map]
    missing = [d for d in OFFICIAL_REQUIRED_DOCS if d["key"] not in files_map]
    return {
        "complete": len(missing) == 0,
        "required_count": len(OFFICIAL_REQUIRED_DOCS),
        "provided_count": len(provided),
        "required_documents": OFFICIAL_REQUIRED_DOCS,
        "provided_documents": provided,
        "missing_documents": missing,
    }


def _search_content_faqs(
    question: str,
    content: dict[str, Any],
    custom_faqs: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    q_raw = str(question or "").strip()
    q_norm = _normalize_text(q_raw)
    if len(q_norm) < 2:
        raise ConnectorValidationError("請輸入至少 2 個字的問題內容。")

    sources = {row["id"]: row for row in content.get("sources", [])}
    candidates: list[dict[str, Any]] = list(custom_faqs or [])
    for faq in content.get("faqs", []):
        src = sources.get(faq.get("source", ""), {})
        candidates.append({
            "id": faq["id"],
            "topic": faq.get("topic") or faq["question"],
            "question": faq["question"],
            "keywords": faq.get("keywords", []),
            "answer": faq["answer"],
            "source_title": src.get("title", "長庚國際事務處公開公告"),
            "source_url": src.get("url", "https://www.cgu.edu.tw/oia-ch/Contents?nodeId=15656"),
        })
    for idx, rule in enumerate(content.get("rules", []), 1):
        src = sources.get(rule.get("source", ""), {})
        candidates.append({
            "id": f"rule-{idx}",
            "topic": rule["title"],
            "question": rule["title"],
            "keywords": _extract_auto_keywords(rule["title"]),
            "answer": rule["body"],
            "source_title": src.get("title", "長庚國際事務處公開公告"),
            "source_url": src.get("url", "https://www.cgu.edu.tw/oia-ch/Contents?nodeId=15656"),
        })

    matches: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for cand in candidates:
        matched_kw = []
        for kw in cand.get("keywords", []):
            kw_norm = _normalize_text(kw)
            if kw_norm and (kw_norm in q_norm or (len(q_norm) >= 2 and q_norm in kw_norm)):
                matched_kw.append(kw)
        if matched_kw and cand["id"] not in seen_ids:
            seen_ids.add(cand["id"])
            matches.append({
                "id": cand["id"],
                "topic": cand["topic"],
                "question": cand["question"],
                "answer": cand["answer"],
                "source_title": cand["source_title"],
                "source_url": cand["source_url"],
                "matched_keywords": matched_kw,
                "match_mode": MATCH_MODE_LABEL,
                "score": sum(len(_normalize_text(k)) for k in matched_kw),
            })
    matches.sort(key=lambda r: r["score"], reverse=True)
    return matches[:3]


def _safe_external_url(raw: str) -> str:
    val = str(raw or "").strip()
    if not val:
        return ""
    parsed = urlsplit(val)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise ConnectorValidationError("影片網址僅支援 http:// 或 https:// 開頭之公開連結。")
    return val[:500]


def _parse_multipart_upload(content_type: str, body: bytes) -> tuple[str, str, str, bytes]:
    """Parse multipart/form-data strictly in memory so uploaded bytes never touch disk."""
    if not content_type.lower().startswith("multipart/form-data") or "boundary=" not in content_type.lower():
        raise ConnectorValidationError("請使用 multipart/form-data 選擇檔案。")
    header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
    msg = BytesParser(policy=policy.HTTP).parsebytes(header_bytes + body)
    if not msg.is_multipart():
        raise ConnectorValidationError("無效的檔案表單格式。")
    doc_key = ""
    filename = ""
    part_mime = "application/octet-stream"
    file_bytes: bytes | None = None
    for part in msg.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        field_name = part.get_param("name", header="content-disposition") or ""
        part_filename = part.get_filename()
        payload_bytes = part.get_payload(decode=True) or b""
        if part_filename is not None or field_name == "file":
            filename = Path(str(part_filename or "document.bin")).name[:120] or "document.bin"
            part_mime = (part.get_content_type() or "application/octet-stream")[:100]
            file_bytes = payload_bytes
        elif field_name == "doc_key":
            doc_key = payload_bytes.decode("utf-8", errors="replace").strip()
    if not doc_key:
        raise ConnectorValidationError("缺少文件項目代碼（doc_key）。")
    if file_bytes is None or len(file_bytes) == 0:
        raise ConnectorValidationError("請選擇非空白檔案。")
    return doc_key, filename, part_mime, file_bytes


class SchoolConnector(ABC):
    """School integration contract. Replace MockCguConnector with a real API client when authorized."""

    @abstractmethod
    def submit_application(self, workspace_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Submit an internal exchange/dual-degree application after 5-document precheck."""

    @abstractmethod
    def send_inquiry(self, workspace_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Send a student question to the school OIA inquiry queue."""

    @abstractmethod
    def submit_return_report(self, workspace_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Submit a 4-section semester return report for OIA review."""

    @abstractmethod
    def get_status(self, workspace_id: str, receipt_id: str | None = None) -> dict[str, Any]:
        """Query application/inquiry/return-report status and notifications."""


class MockCguConnector(SchoolConnector):
    """Isolated demo implementation storing synthetic state inside the disposable demo workspace."""

    def __init__(self, storage_dir: Path, content_path: Path = CONTENT) -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.content_path = Path(content_path)
        self._lock = threading.RLock()
        self._content_cache: dict[str, Any] | None = None

    def _content(self) -> dict[str, Any]:
        if self._content_cache is None:
            self._content_cache = json.loads(self.content_path.read_text(encoding="utf-8"))
        return self._content_cache

    def _sources_by_id(self) -> dict[str, dict[str, str]]:
        return {row["id"]: row for row in self._content().get("sources", [])}

    def _workspace_path(self, workspace_id: str) -> Path:
        if not workspace_id:
            raise ConnectorValidationError("缺少有效展示工作區識別。")
        digest = hashlib.sha256(workspace_id.encode("utf-8")).hexdigest()[:28]
        return self.storage_dir / f"{digest}.json"

    def _initial_state(self) -> dict[str, Any]:
        seed = copy.deepcopy(self._content().get("oia_seed", {}))
        return {
            "sequences": {"A": 2, "Q": 1, "R": 2},
            "draft_files": {},
            "applications": seed.get("applications", []),
            "inquiries": seed.get("inquiries", []),
            "return_reports": seed.get("return_reports", []),
            "custom_faqs": [],
            "question_counts": seed.get("question_history", []),
            "notifications": [],
        }

    def _load(self, workspace_id: str) -> dict[str, Any]:
        path = self._workspace_path(workspace_id)
        if not path.exists():
            state = self._initial_state()
            self._save(workspace_id, state)
            return state
        return json.loads(path.read_text(encoding="utf-8"))

    def _save(self, workspace_id: str, state: dict[str, Any]) -> None:
        path = self._workspace_path(workspace_id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)

    def _next_receipt(self, state: dict[str, Any], kind: str) -> str:
        letter = RECEIPT_PREFIX_MAP.get(kind, "A")
        col_name = {"A": "applications", "Q": "inquiries", "R": "return_reports"}[letter]
        pattern = re.compile(rf"^CGU-116-1-{letter}(\d+)$")
        existing_max = 0
        for item in state.get(col_name, []):
            m = pattern.match(str(item.get("receipt_id") or ""))
            if m:
                existing_max = max(existing_max, int(m.group(1)))
        seqs = state.setdefault("sequences", {})
        seq = max(existing_max, int(seqs.get(letter, 0))) + 1
        seqs[letter] = seq
        return f"CGU-116-1-{letter}{seq:04d}"

    def _push_notification(
        self,
        state: dict[str, Any],
        *,
        receipt_id: str,
        title: str,
        body: str,
        action_url: str = "#my-application",
    ) -> dict[str, Any]:
        item = {
            "id": f"cgu-notif-{secrets.token_hex(6)}",
            "kind": "cgu_oia_update",
            "receipt_id": receipt_id,
            "title": title,
            "body": body,
            "action_url": action_url,
            "reminder_days": 0,
            "created_at": _now_taipei_iso(),
            "read_at": None,
        }
        state.setdefault("notifications", []).insert(0, item)
        return item

    def _bump_question_topic(self, state: dict[str, Any], topic: str) -> None:
        clean = str(topic or "").strip()[:80]
        if not clean:
            return
        rows = state.setdefault("question_counts", [])
        for row in rows:
            if row.get("topic") == clean:
                row["count"] = int(row.get("count", 0)) + 1
                return
        rows.append({"topic": clean, "count": 1})

    @staticmethod
    def _sanitize_doc_meta(doc_key: str, meta: dict[str, Any]) -> dict[str, Any]:
        return _sanitize_doc_meta(doc_key, meta)

    def record_file_metadata(
        self,
        workspace_id: str,
        *,
        doc_key: str,
        filename: str,
        size: int,
        content_type: str,
        sha256: str,
    ) -> dict[str, Any]:
        with self._lock:
            state = self._load(workspace_id)
            record = _sanitize_doc_meta(
                doc_key,
                {
                    "filename": filename,
                    "size": size,
                    "content_type": content_type,
                    "sha256": sha256,
                    "uploaded_at": _now_taipei_iso(),
                },
            )
            state.setdefault("draft_files", {})[doc_key] = record
            self._save(workspace_id, state)
            return {"notice": UPLOAD_NOTICE, "file": record, "precheck": _build_precheck_summary(state["draft_files"])}

    def remove_file_metadata(self, workspace_id: str, doc_key: str) -> dict[str, Any]:
        if doc_key not in REQUIRED_DOC_MAP:
            raise ConnectorValidationError(f"未知的應備文件項目：{doc_key}")
        with self._lock:
            state = self._load(workspace_id)
            state.setdefault("draft_files", {}).pop(doc_key, None)
            self._save(workspace_id, state)
            return {"removed": doc_key, "precheck": _build_precheck_summary(state["draft_files"])}

    def _build_precheck(self, files_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
        return _build_precheck_summary(files_map)

    def submit_application(self, workspace_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            state = self._load(workspace_id)
            merged_files = dict(state.get("draft_files", {}))
            incoming_docs = payload.get("documents")
            if isinstance(incoming_docs, dict):
                for key, val in incoming_docs.items():
                    if isinstance(val, dict):
                        merged_files[key] = self._sanitize_doc_meta(key, val)
            elif isinstance(incoming_docs, list):
                for val in incoming_docs:
                    if isinstance(val, dict) and val.get("doc_key"):
                        merged_files[str(val["doc_key"])] = self._sanitize_doc_meta(str(val["doc_key"]), val)

            precheck = self._build_precheck(merged_files)
            if not precheck["complete"]:
                missing_titles = "、".join(item["title"] for item in precheck["missing_documents"])
                raise ConnectorValidationError(
                    f"完整性預檢未通過，尚缺 {len(precheck['missing_documents'])} 項文件：{missing_titles}",
                    extra={"missing_documents": precheck["missing_documents"], "precheck": precheck},
                )

            pref1 = str(payload.get("preference_1") or "").strip()[:160]
            pref2 = str(payload.get("preference_2") or "").strip()[:160]
            if not pref1:
                raise ConnectorValidationError("請至少選擇第一志願合作校。")
            if pref2 and pref2 == pref1:
                raise ConnectorValidationError("第一志願與第二志願不可重複選擇同一所學校。")

            now_iso = _now_taipei_iso()
            receipt_id = self._next_receipt(state, "APP")
            record = {
                "receipt_id": receipt_id,
                "plan_id": str(payload.get("plan_id") or "").strip()[:64],
                "owner": "student",
                "student_name": "林小程",
                "department": "工學院・生物醫學工程學系 大三",
                "academic_year": str(payload.get("academic_year") or "116")[:12],
                "semester": str(payload.get("semester") or "116-1（2027 秋季出國）")[:40],
                "preference_1": pref1,
                "preference_2": pref2,
                "status": "submitted",
                "status_label": "已送出",
                "supplement_reason": "",
                "submitted_at": now_iso,
                "documents": [merged_files[d["key"]] for d in OFFICIAL_REQUIRED_DOCS],
                "timeline": [
                    {"step": "submitted", "label": "已送出", "state": "done", "at": now_iso, "note": "已完成 6 項應備文件完整性檢查並送出申請"},
                    {"step": "received", "label": "已收件", "state": "pending", "at": None, "note": "待國際處承辦確認收件"},
                    {"step": "review_result", "label": "要求補件／初審通過", "state": "pending", "at": None, "note": "待國際處承辦初審檢核"},
                ],
            }
            state["draft_files"] = merged_files
            state.setdefault("applications", []).insert(0, record)
            self._save(workspace_id, state)
            return record

    def search_faq(self, workspace_id: str, question: str) -> list[dict[str, Any]]:
        content = self._content()
        with self._lock:
            state = self._load(workspace_id)
            matches = _search_content_faqs(question, content, state.get("custom_faqs", []))
            if matches:
                self._bump_question_topic(state, matches[0]["topic"])
                self._save(workspace_id, state)
            return matches

    def send_inquiry(self, workspace_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        question = str(payload.get("question") or "").strip()
        if len(_normalize_text(question)) < 2:
            raise ConnectorValidationError("請輸入具體詢問內容（至少 2 個字）。")
        if len(question) > 1000:
            raise ConnectorValidationError("詢問內容請控制在 1,000 字以內。")
        with self._lock:
            state = self._load(workspace_id)
            now_iso = _now_taipei_iso()
            receipt_id = self._next_receipt(state, "INQ")
            topic = str(payload.get("topic") or question[:28]).strip()
            record = {
                "receipt_id": receipt_id,
                "owner": "student",
                "student_name": "林小程",
                "department": "工學院・生物醫學工程學系 大三",
                "topic": topic,
                "question": question,
                "escalated_from_faq": bool(payload.get("escalated_from_faq", False)),
                "matched_faq_ids": [str(x) for x in (payload.get("matched_faq_ids") or [])][:5],
                "status": "pending",
                "status_label": "待承辦回覆",
                "created_at": now_iso,
                "reply": "",
                "replied_at": None,
                "added_to_faq": False,
            }
            self._bump_question_topic(state, topic)
            state.setdefault("inquiries", []).insert(0, record)
            self._save(workspace_id, state)
            return record

    def ask_or_inquire(self, workspace_id: str, question: str, *, force_inquiry: bool = False) -> dict[str, Any]:
        if force_inquiry:
            inquiry = self.send_inquiry(workspace_id, {"question": question, "escalated_from_faq": True})
            return {
                "mode_label": MATCH_MODE_LABEL,
                "matched": False,
                "matches": [],
                "inquiry": inquiry,
            }
        matches = self.search_faq(workspace_id, question)
        if matches:
            return {
                "mode_label": MATCH_MODE_LABEL,
                "matched": True,
                "matches": matches,
                "inquiry": None,
            }
        inquiry = self.send_inquiry(workspace_id, {"question": question, "escalated_from_faq": False})
        return {
            "mode_label": MATCH_MODE_LABEL,
            "matched": False,
            "matches": [],
            "inquiry": inquiry,
        }

    def submit_return_report(self, workspace_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        partner_school = str(payload.get("partner_school") or "").strip()[:160]
        if not partner_school:
            raise ConnectorValidationError("請選擇研修合作校。")
        raw_sections = payload.get("sections")
        if not isinstance(raw_sections, dict):
            raise ConnectorValidationError("請填寫學期報告表四段內容。")

        clean_sections: dict[str, str] = {}
        char_counts: dict[str, int] = {}
        short_sections: list[dict[str, Any]] = []
        for sec in RETURN_REPORT_SECTIONS:
            key = sec["key"]
            val = str(raw_sections.get(key) or "").strip()
            if len(val) > 8000:
                raise ConnectorValidationError(f"「{sec['title']}」字數超過單段上限。")
            cnt = _count_report_chars(val)
            clean_sections[key] = val
            char_counts[key] = cnt
            if cnt < MIN_REPORT_SECTION_CHARS:
                short_sections.append({"key": key, "title": sec["title"], "count": cnt, "required": MIN_REPORT_SECTION_CHARS})

        if short_sections:
            summary = "、".join(f"{s['title']}（目前 {s['count']} 字，需滿 {MIN_REPORT_SECTION_CHARS} 字）" for s in short_sections)
            raise ConnectorValidationError(f"返國心得四段每段均須至少 {MIN_REPORT_SECTION_CHARS} 字：{summary}", extra={"short_sections": short_sections})

        video_url = _safe_external_url(str(payload.get("video_url") or ""))
        public_consent = bool(payload.get("public_consent", False))
        term = str(payload.get("term") or "116-1（2027 秋季）").strip()[:40]
        author_title = str(payload.get("author_title") or "工學院・生物醫學工程學系 大三").strip()[:80]

        with self._lock:
            state = self._load(workspace_id)
            now_iso = _now_taipei_iso()
            receipt_id = self._next_receipt(state, "RPT")
            record = {
                "receipt_id": receipt_id,
                "owner": "student",
                "student_name": "林小程",
                "author_title": author_title,
                "partner_school": partner_school,
                "term": term,
                "sections": clean_sections,
                "char_counts": char_counts,
                "video_url": video_url,
                "public_consent": public_consent,
                "status": "pending_review",
                "status_label": "待審核",
                "published": False,
                "print_url": f"/demo/connector/return-reports/{receipt_id}/print",
                "submitted_at": now_iso,
                "approved_at": None,
            }
            state.setdefault("return_reports", []).insert(0, record)
            self._save(workspace_id, state)
            return record

    def get_return_report(self, workspace_id: str, receipt_id: str) -> dict[str, Any] | None:
        with self._lock:
            state = self._load(workspace_id)
            for item in state.get("return_reports", []):
                if item.get("receipt_id") == receipt_id:
                    return item
            return None

    def get_status(self, workspace_id: str, receipt_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            state = self._load(workspace_id)
            if receipt_id:
                for collection in ("applications", "inquiries", "return_reports"):
                    for item in state.get(collection, []):
                        if item.get("receipt_id") == receipt_id:
                            return {"collection": collection, "record": item}
                raise HTTPException(status_code=404, detail=f"找不到收件編號 {receipt_id}")

            notifications = state.get("notifications", [])
            unread = sum(1 for n in notifications if not n.get("read_at"))
            return {
                "upload_notice": UPLOAD_NOTICE,
                "precheck": self._build_precheck(state.get("draft_files", {})),
                "draft_files": state.get("draft_files", {}),
                "applications": [a for a in state.get("applications", []) if a.get("owner") == "student"],
                "inquiries": [i for i in state.get("inquiries", []) if i.get("owner") == "student"],
                "return_reports": [r for r in state.get("return_reports", []) if r.get("owner") == "student"],
                "notifications": notifications,
                "unread_count": unread,
            }

    def get_oia_dashboard(self, workspace_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._load(workspace_id)
            apps = state.get("applications", [])
            inqs = state.get("inquiries", [])
            rpts = state.get("return_reports", [])

            pref_counts: dict[str, int] = {}
            for app_row in apps:
                for key in ("preference_1", "preference_2"):
                    school = str(app_row.get(key) or "").strip()
                    if school:
                        pref_counts[school] = pref_counts.get(school, 0) + 1
            school_preferences = [
                {"school": k, "count": v}
                for k, v in sorted(pref_counts.items(), key=lambda kv: (-kv[1], kv[0]))
            ]
            missing_count = sum(1 for a in apps if a.get("status") == "supplement_requested")
            top_questions = sorted(
                state.get("question_counts", []),
                key=lambda row: (-int(row.get("count", 0)), str(row.get("topic", ""))),
            )[:5]
            seed_count = (
                sum(1 for a in apps if a.get("owner") == "seed")
                + sum(1 for i in inqs if i.get("owner") == "seed")
                + sum(1 for r in rpts if r.get("owner") == "seed")
            )
            return {
                "seed_count": seed_count,
                "stats": {
                    "school_preferences": school_preferences,
                    "missing_count": missing_count,
                    "top_questions": top_questions,
                },
                "inboxes": {
                    "applications": apps,
                    "inquiries": inqs,
                    "return_reports": rpts,
                },
                "custom_faqs": state.get("custom_faqs", []),
            }

    def oia_action(self, workspace_id: str, action: str, receipt_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            state = self._load(workspace_id)
            now_iso = _now_taipei_iso()

            if action in ("confirm_receipt", "request_supplement", "approve_initial"):
                target = next((a for a in state.get("applications", []) if a.get("receipt_id") == receipt_id), None)
                if target is None:
                    raise HTTPException(status_code=404, detail=f"找不到申請案件 {receipt_id}")
                timeline = target.setdefault("timeline", [])
                recv_step = next((s for s in timeline if s.get("step") == "received"), None)
                rev_step = next((s for s in timeline if s.get("step") == "review_result"), None)

                if action == "confirm_receipt":
                    target["status"] = "received"
                    target["status_label"] = "已收件"
                    if recv_step:
                        recv_step.update(state="done", at=now_iso, note="國際處承辦已確認收件")
                    notif = self._push_notification(
                        state,
                        receipt_id=receipt_id,
                        title=f"已收件：申請案件 {receipt_id} 已確認收件",
                        body=f"志願「{target['preference_1']}」校內申請已由承辦確認收件，進入初審階段。",
                        action_url="#my-application",
                    )
                elif action == "request_supplement":
                    reason = str(payload.get("reason") or "").strip()[:400]
                    if not reason:
                        raise ConnectorValidationError("請填寫要求補件原因。")
                    target["status"] = "supplement_requested"
                    target["status_label"] = "要求補件"
                    target["supplement_reason"] = reason
                    if recv_step and recv_step.get("state") != "done":
                        recv_step.update(state="done", at=now_iso, note="國際處承辦已收件檢核")
                    if rev_step:
                        rev_step.update(label="要求補件", state="warning", at=now_iso, note=f"要求補件：{reason}")
                    plan_id = str(target.get("plan_id") or "").strip()
                    supplement_action_url = (
                        f"#my-application?plan={quote(plan_id)}&view=level&level=cgu-internal-submit"
                        if plan_id
                        else "#my-application?view=level&level=cgu-internal-submit"
                    )
                    notif = self._push_notification(
                        state,
                        receipt_id=receipt_id,
                        title=f"要求補件：申請案件 {receipt_id} 需補件",
                        body=f"承辦補件說明：{reason}",
                        action_url=supplement_action_url,
                    )
                else:  # approve_initial
                    target["status"] = "passed_initial"
                    target["status_label"] = "初審通過"
                    target["supplement_reason"] = ""
                    if recv_step and recv_step.get("state") != "done":
                        recv_step.update(state="done", at=now_iso, note="國際處承辦已確認收件")
                    if rev_step:
                        rev_step.update(label="初審通過", state="done", at=now_iso, note="初審文件檢核通過")
                    notif = self._push_notification(
                        state,
                        receipt_id=receipt_id,
                        title=f"初審通過：申請案件 {receipt_id} 初審通過",
                        body=f"志願「{target['preference_1']}」已完成初審檢核。",
                        action_url="#my-application",
                    )
                self._save(workspace_id, state)
                return {"record": target, "notification": notif}

            if action in ("reply_inquiry", "add_to_faq"):
                target = next((i for i in state.get("inquiries", []) if i.get("receipt_id") == receipt_id), None)
                if target is None:
                    raise HTTPException(status_code=404, detail=f"找不到詢問單 {receipt_id}")

                if action == "reply_inquiry":
                    reply = str(payload.get("reply") or "").strip()[:1500]
                    if not reply:
                        raise ConnectorValidationError("請輸入回覆內容。")
                    target["status"] = "replied"
                    target["status_label"] = "已回覆"
                    target["reply"] = reply
                    target["replied_at"] = now_iso
                    notif = self._push_notification(
                        state,
                        receipt_id=receipt_id,
                        title=f"承辦回覆：詢問單 {receipt_id} 已獲回覆",
                        body=reply,
                        action_url="#ask-oia",
                    )
                    if payload.get("add_to_faq"):
                        self._upsert_custom_faq(state, target, payload.get("keywords"))
                    self._save(workspace_id, state)
                    return {"record": target, "notification": notif}

                # action == "add_to_faq"
                reply = str(payload.get("reply") or target.get("reply") or "").strip()[:1500]
                if not reply:
                    raise ConnectorValidationError("請先填寫回覆內容，再加入 FAQ。")
                if not target.get("reply"):
                    target["reply"] = reply
                    target["status"] = "replied"
                    target["status_label"] = "已回覆"
                    target["replied_at"] = now_iso
                faq_item = self._upsert_custom_faq(state, target, payload.get("keywords"))
                notif = self._push_notification(
                    state,
                    receipt_id=receipt_id,
                    title=f"常見問題更新：詢問單 {receipt_id} 已納入常見問答",
                    body=f"問題「{target['question'][:40]}」之承辦回覆已收錄至常見問答。",
                    action_url="#ask-oia",
                )
                self._save(workspace_id, state)
                return {"record": target, "faq": faq_item, "notification": notif}

            if action == "approve_report":
                target = next((r for r in state.get("return_reports", []) if r.get("receipt_id") == receipt_id), None)
                if target is None:
                    raise HTTPException(status_code=404, detail=f"找不到返國心得 {receipt_id}")
                target["status"] = "approved"
                target["approved_at"] = now_iso
                target["published"] = bool(target.get("public_consent"))
                target["status_label"] = "已核可公開" if target["published"] else "已核可（學生未勾選公開）"
                action_url = f"#school={quote(target['partner_school'])}" if target["published"] else "#return-report"
                notif = self._push_notification(
                    state,
                    receipt_id=receipt_id,
                    title=f"心得審核：返國心得 {receipt_id} 已核可",
                    body=(
                        f"「{target['partner_school']}」返國心得已核可並顯示於合作校詳細頁「學長姐心得」。"
                        if target["published"]
                        else f"「{target['partner_school']}」返國心得已核可結案（因未勾選同意公開，不對外顯示）。"
                    ),
                    action_url=action_url,
                )
                self._save(workspace_id, state)
                return {"record": target, "notification": notif}

            raise ConnectorValidationError(f"不支援的承辦操作：{action}")

    def _upsert_custom_faq(self, state: dict[str, Any], inquiry: dict[str, Any], raw_keywords: Any = None) -> dict[str, Any]:
        if isinstance(raw_keywords, list) and raw_keywords:
            keywords = [str(k).strip() for k in raw_keywords if str(k).strip()][:10]
        elif isinstance(raw_keywords, str) and raw_keywords.strip():
            keywords = [k.strip() for k in re.split(r"[,，、\s]+", raw_keywords) if k.strip()][:10]
        else:
            keywords = _extract_auto_keywords(inquiry["question"])
        faq_id = f"faq-custom-{inquiry['receipt_id'].lower()}"
        faq_entry = {
            "id": faq_id,
            "topic": inquiry.get("topic") or inquiry["question"][:28],
            "question": inquiry["question"],
            "keywords": keywords,
            "answer": inquiry["reply"],
            "source_title": "長庚國際事務處｜校內申請選送須知（常見問題補充）",
            "source_url": "https://www.cgu.edu.tw/oia-ch/Contents?nodeId=15656",
        }
        custom_list = state.setdefault("custom_faqs", [])
        existing_idx = next((idx for idx, x in enumerate(custom_list) if x.get("id") == faq_id), None)
        if existing_idx is not None:
            custom_list[existing_idx] = faq_entry
        else:
            custom_list.insert(0, faq_entry)
        inquiry["added_to_faq"] = True
        return faq_entry

    def list_public_reports(self, workspace_id: str, school_name: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            state = self._load(workspace_id)
            approved = [
                r for r in state.get("return_reports", [])
                if r.get("status") == "approved" and r.get("public_consent") is True and r.get("published") is True
            ]
            if not school_name:
                return approved
            return [r for r in approved if _partner_school_matches(str(r.get("partner_school", "")), school_name)]

    def mark_notification_read(self, workspace_id: str, notification_id: str) -> dict[str, Any] | None:
        with self._lock:
            state = self._load(workspace_id)
            for item in state.get("notifications", []):
                if item.get("id") == notification_id:
                    if not item.get("read_at"):
                        item["read_at"] = _now_taipei_iso()
                    self._save(workspace_id, state)
                    return item
            return None

    def mark_all_notifications_read(self, workspace_id: str) -> list[dict[str, Any]]:
        with self._lock:
            state = self._load(workspace_id)
            now_iso = _now_taipei_iso()
            for item in state.get("notifications", []):
                if not item.get("read_at"):
                    item["read_at"] = now_iso
            self._save(workspace_id, state)
            return state.get("notifications", [])

    def delete_notification(self, workspace_id: str, notification_id: str) -> bool:
        with self._lock:
            state = self._load(workspace_id)
            before = len(state.get("notifications", []))
            state["notifications"] = [n for n in state.get("notifications", []) if n.get("id") != notification_id]
            changed = len(state["notifications"]) != before
            if changed:
                self._save(workspace_id, state)
            return changed

    def clear_notifications(self, workspace_id: str) -> None:
        with self._lock:
            state = self._load(workspace_id)
            state["notifications"] = []
            self._save(workspace_id, state)

    def reset_workspace(self, workspace_id: str) -> None:
        with self._lock:
            path = self._workspace_path(workspace_id)
            if path.exists():
                path.unlink()


HOME_REMINDERS_HTML = """
<section id="cgu-home-reminders" class="pr-section cgu-home-reminders" aria-labelledby="cgu-home-reminders-title">
  <div class="cgu-home-reminders-head">
    <span class="cgu-home-reminders-kicker">長庚大學 116-1（2027 秋季出國）重要提醒</span>
    <h2 id="cgu-home-reminders-title">長庚 116-1 申請一頁看完</h2>
    <p>交換與雙學位校內甄選期限、基本門檻與應備 6 份文件一次核對。</p>
  </div>
  <div id="cgu-home-deadline-banner" class="cgu-home-deadline-banner" hidden=""></div>
  <div id="cgu-hero-onepager" class="cgu-hero-onepager" aria-label="長庚 116-1 校內申請重點總覽">
    <div class="cgu-onepager-grid">
      <article class="cgu-onepager-card is-highlight">
        <span class="cgu-onepager-kicker">校內申請期間</span>
        <strong>11/02–12/21 17:00</strong>
        <p>2026/11/02 開放線上表單，12/21 17:00 截止；填校方第一份表單後，從信箱下載申請表及同意書，完成簽名，再由第二份表單逐項上傳 PDF（預計 2027 秋季出國）。</p>
      </article>
      <article class="cgu-onepager-card">
        <span class="cgu-onepager-kicker">校內基本門檻</span>
        <strong>學業平均 70 分、多益 700</strong>
        <p>英文可採多益 700、IELTS 5.5、TOEFL iBT 72 或 Duolingo 105 等同級檢定；合作校門檻更高或未列多益者依該校規定。</p>
      </article>
      <article class="cgu-onepager-card">
        <span class="cgu-onepager-kicker">志願數與甄選流程</span>
        <strong>最多 2 個志願</strong>
        <div class="cgu-flow-steps" aria-label="申請流程">
          <span>校內甄選</span><i aria-hidden="true">→</i><span>學校提名</span><i aria-hidden="true">→</i><span>合作校申請</span>
        </div>
      </article>
      <article class="cgu-onepager-card is-wide">
        <span class="cgu-onepager-kicker">校內應備 6 份文件</span>
        <ol class="cgu-doc-pills">
          <li><b>1</b>線上申請表</li>
          <li><b>2</b>家長同意書</li>
          <li><b>3</b>語文證明</li>
          <li><b>4</b>含班級排名的中文成績單</li>
          <li><b>5</b>本校在學證明（iCGU）</li>
          <li><b>6</b>1 頁讀書計畫</li>
        </ol>
      </article>
    </div>
    <div class="cgu-onepager-foot">
      <div class="cgu-onepager-sources">
        <span>官方來源：</span>
        <a href="https://www.cgu.edu.tw/oia-ch/Subject/Detail/85785?nodeId=15817" target="_blank" rel="noopener noreferrer">116-1 交換及雙聯申請公告 ↗</a>
        <span aria-hidden="true">·</span>
        <a href="https://www.cgu.edu.tw/oia-ch/Contents?nodeId=15656" target="_blank" rel="noopener noreferrer">校內申請選送須知 ↗</a>
        <small>查核日期：2026-11-18</small>
      </div>
      <div class="cgu-onepager-actions">
        <a class="cgu-hero-cta is-primary" href="#partners">搜尋 78 所合作校</a>
        <a class="cgu-hero-cta" href="#my-application">檢視我的申請與送件</a>
        <a class="cgu-hero-cta" href="#scholarships">查看長庚獎學金補助</a>
      </div>
    </div>
  </div>
</section>
"""

PRINT_SCRIPT_JS = """(() => {
  'use strict';
  const btn = document.getElementById('cgu-print-trigger');
  if (btn) btn.addEventListener('click', () => window.print());
})();
"""


def _render_report_print_html(report: dict[str, Any]) -> str:
    e = html.escape
    sections_html = []
    for idx, sec in enumerate(RETURN_REPORT_SECTIONS, 1):
        body_text = str(report.get("sections", {}).get(sec["key"], ""))
        cnt = _count_report_chars(body_text)
        paragraphs = "".join(f"<p>{e(line)}</p>" for line in body_text.splitlines() if line.strip()) or f"<p>{e(body_text)}</p>"
        sections_html.append(
            f"<section class='cgu-print-sec'><h2>{idx}. {e(sec['title'])} <small>（{cnt} 字）</small></h2>{paragraphs}</section>"
        )
    video = str(report.get("video_url") or "").strip()
    video_row = f"<a href='{e(video)}' target='_blank' rel='noopener noreferrer'>{e(video)}</a>" if video else "未填寫"
    consent_text = "已勾選同意公開給學弟妹" if report.get("public_consent") else "未勾選公開（僅供承辦審核結案）"
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="robots" content="noindex,nofollow,noarchive" />
  <title>返國學期報告列印版｜{e(report.get('receipt_id', ''))}</title>
  <link rel="stylesheet" href="/static/cgu-demo.css?v={ASSET_VERSION}" />
</head>
<body class="cgu-print-body">
  <main class="cgu-print-sheet">
    <header class="cgu-print-header">
      <h1>長庚大學出國研修返國學期報告表</h1>
      <p class="cgu-print-note">正式結案與報告繳交請依長庚大學國際事務處規定於返國後 2 週內辦理。</p>
      <div class="cgu-print-actions">
        <button type="button" id="cgu-print-trigger" class="cgu-pill-action is-solid">列印／另存 PDF</button>
        <a href="/#return-report" class="cgu-pill-action">返回返國心得頁</a>
      </div>
    </header>
    <table class="cgu-print-meta">
      <tbody>
        <tr><th>收件編號</th><td><strong>{e(report.get('receipt_id', ''))}</strong></td><th>目前審核狀態</th><td>{e(report.get('status_label', ''))}</td></tr>
        <tr><th>研修合作校</th><td>{e(report.get('partner_school', ''))}</td><th>研修學期</th><td>{e(report.get('term', ''))}</td></tr>
        <tr><th>填表人標示</th><td>{e(report.get('author_title', ''))}</td><th>送出時間</th><td>{e(report.get('submitted_at', ''))}</td></tr>
        <tr><th>分享影片網址</th><td>{video_row}</td><th>公開意願</th><td>{e(consent_text)}</td></tr>
      </tbody>
    </table>
    {''.join(sections_html)}
  </main>
  <script src="/demo/print.js" defer></script>
</body>
</html>"""


def public_origin(value: str) -> str:
    """A configured HTTPS origin, never inferred from forwarded request headers."""
    value = value.strip().rstrip('/')
    if not value:
        return ''
    parsed = urlsplit(value)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment or parsed.port not in (None, 443)):
        raise ValueError('CGU_DEMO_PUBLIC_ORIGIN must be an HTTPS origin without a path or credentials')
    host = parsed.hostname.lower()
    return 'https://' + ('[' + host + ']' if ':' in host else host)


def platform_html() -> str:
    """Keep the platform DOM and asset order; only constrain school/identity copy."""
    soup = BeautifulSoup((STATIC / "index.html").read_text(encoding="utf-8"), "html.parser")
    soup.title.string = "UniWay CGU｜長庚大學交換申請平台"
    soup.head.append(soup.new_tag("meta", attrs={"name": "robots", "content": "noindex,nofollow,noarchive"}))
    soup.head.append(soup.new_tag("link", rel="stylesheet", href=f"/static/cgu-demo.css?v={ASSET_VERSION}"))
    script = soup.new_tag("script", src="/demo/bootstrap.js")
    soup.head.insert(0, script)
    # Initial static choices must also be CGU-only, before the registry request resolves.
    for item in soup.select('[data-home-school]'):
        if item.get('data-home-school') != HOME:
            item.decompose()
        else:
            for status_badge in item.select('.school-option-status'):
                status_badge.string = '78 間合作校'
    for item in soup.select('.pr-supported'):
        item.decompose()

    # Hide empty User Review entrances in CGU demo while keeping Forum (#forum / #community-hub) visible.
    for selector in (
        '[data-public-route="feedback"]',
        'a[href="#feedback"]',
        'a[href^="#board="]',
        '#feedback',
        '#feedback-thanks',
        '.global-sidebar-nav',
        '.sidebar-board-list',
        '#detail-tab-community',
    ):
        for node in soup.select(selector):
            node['hidden'] = ''
    for board_link in soup.select('.featured-board-card.cgu-board-card a[data-home-school-link]'):
        board_link['href'] = '#university-feed'
        board_link.attrs.pop('data-home-school-link', None)
        board_link.attrs.pop('hidden', None)

    # Add CGU demo navigation links: 獎學金、問國際處、返國心得（校方介接移至展示工具）
    public_nav = soup.select_one('.uniway-public-nav')
    if public_nav is not None:
        nav_snippet = BeautifulSoup(
            '<a href="#scholarships" data-public-route="scholarships"><i data-lucide="badge-dollar-sign" aria-hidden="true"></i><span>獎學金</span></a>'
            '<a href="#ask-oia" data-public-route="ask-oia"><i data-lucide="help-circle" aria-hidden="true"></i><span>問國際處</span></a>'
            '<a href="#return-report" data-public-route="return-report"><i data-lucide="book-open-check" aria-hidden="true"></i><span>返國心得</span></a>',
            'html.parser',
        )
        # The two menus lead to pages this demo does not serve, so its own three entries take their place.
        for menu in public_nav.select('.nav-menu'):
            menu['hidden'] = ''
        (public_nav.select_one('.nav-pill') or public_nav).append(nav_snippet)

    sidebar_nav = soup.select_one('.university-sidebar-nav')
    if sidebar_nav is not None:
        side_snippet = BeautifulSoup(
            '<a class="nav-item" href="#ask-oia" data-section="ask-oia" data-requires-home-school><i data-lucide="help-circle" aria-hidden="true"></i><span>問國際處</span></a>'
            '<a class="nav-item" href="#return-report" data-section="return-report" data-requires-home-school><i data-lucide="book-open-check" aria-hidden="true"></i><span>返國心得</span></a>',
            'html.parser',
        )
        sidebar_nav.append(side_snippet)

    hero_section = soup.select_one('#home-landing .pr-hero')
    if hero_section is not None:
        hero_section.insert_after(BeautifulSoup(HOME_REMINDERS_HTML, 'html.parser'))
    partners_head = soup.select_one('#partners .pr-explore-head')
    if partners_head is not None and partners_head.select_one('.cgu-explore-head-actions') is None:
        view_toggle = partners_head.select_one('.pr-view-toggle')
        recents_details = soup.select_one('#partners [data-discovery-recents]')
        open_workspace = soup.select_one('#partners .discovery-open-workspace')
        if view_toggle is not None:
            head_actions = soup.new_tag('div', attrs={'class': 'cgu-explore-head-actions'})
            view_toggle.insert_before(head_actions)
            if recents_details is not None:
                head_actions.append(recents_details.extract())
            if open_workspace is not None:
                head_actions.append(open_workspace.extract())
            head_actions.append(view_toggle.extract())

    if partners_head is not None and soup.select_one('#partners #cgu-partner-filter-strip') is None:
        search_tools = soup.select_one('#partners .discovery-search-tools')
        criteria_details = soup.select_one('#partners #discovery-criteria')
        criteria_result = soup.select_one('#partners #discovery-criteria-result')
        if criteria_details is not None and criteria_details.select_one('.cgu-criteria-main') is None:
            summary_node = criteria_details.select_one('summary')
            if summary_node is not None:
                summary_node.clear()
                summary_inner = BeautifulSoup(
                    '<span class="cgu-criteria-main">'
                    '<span class="cgu-criteria-icon" aria-hidden="true"><i data-lucide="sliders-horizontal"></i></span>'
                    '<strong class="cgu-criteria-heading">我的條件</strong>'
                    '<span id="cgu-criteria-summary" class="cgu-criteria-summary">檢定成績 · 學業成績 · 學制</span>'
                    '<span id="discovery-criteria-count"></span>'
                    '</span>'
                    '<span class="cgu-criteria-action">'
                    '<span id="cgu-criteria-cta-label">設定條件</span>'
                    '<i data-lucide="chevron-down" aria-hidden="true"></i>'
                    '</span>',
                    'html.parser',
                )
                summary_node.append(summary_inner)

        filter_strip = soup.new_tag(
            'div',
            id='cgu-partner-filter-strip',
            attrs={'class': 'cgu-partner-filter-strip', 'role': 'region', 'aria-label': '計畫類型與學院篩選'},
        )
        program_tabs = soup.new_tag(
            'div',
            id='cgu-program-tabs',
            attrs={'class': 'cgu-program-tabs', 'role': 'tablist', 'aria-label': '交換與雙學位計畫分頁'},
        )
        college_bar = soup.new_tag(
            'div',
            id='cgu-college-quick-bar',
            attrs={'class': 'cgu-college-bar', 'role': 'region', 'aria-label': '長庚學院快速篩選'},
        )
        filter_strip.append(program_tabs)
        filter_strip.append(college_bar)

        mgmt_notice = soup.new_tag(
            'div',
            id='cgu-mgmt-channel-notice',
            attrs={'class': 'cgu-mgmt-notice', 'role': 'status', 'hidden': ''},
        )

        anchor = partners_head
        if search_tools is not None:
            anchor.insert_after(search_tools.extract())
            anchor = search_tools
        if criteria_result is not None:
            anchor.insert_after(criteria_result.extract())
            anchor = criteria_result
        anchor.insert_after(filter_strip)
        filter_strip.insert_after(mgmt_notice)
    scholarships_title = soup.select_one('#scholarships-title')
    if scholarships_title is not None:
        scholarships_title.string = '獎學金與出國補助'
        if scholarships_title.parent is not None:
            sub = soup.new_tag('p', attrs={'class': 'cgu-scholarships-subtitle'})
            sub.string = '依長庚大學最新規章（2B00004、2B00005、2B00010、2B00006）統一整理補助額度、申請方式、申請資格與返國義務。'
            scholarships_title.insert_after(sub)
    scholarship_summary = soup.select_one('#scholarship-match-summary')
    if scholarship_summary is not None:
        deck = soup.new_tag('div', id='cgu-scholarships-deck', attrs={'class': 'cgu-scholarships-deck'})
        scholarship_summary.insert_after(deck)

    # Inject simulated student submission panel inside #my-application route and dedicated pages inside #dashboard-view
    app_path_sec = soup.select_one('#application-path')
    if app_path_sec is not None:
        my_app_sim = soup.new_tag(
            'section',
            id='cgu-my-application-sim',
            attrs={
                'class': 'cgu-sim-hub',
                'aria-label': '校內申請送件',
                'hidden': '',
            },
        )
        app_path_sec.insert_after(my_app_sim)

    dashboard_view = soup.select_one('#dashboard-view')
    if dashboard_view is not None:
        for page_id, sec_id, label in (
            ('school-connector', 'cgu-connector-spec-page', '校方介接規格'),
            ('ask-oia', 'cgu-ask-oia-page', '問國際處'),
            ('return-report', 'cgu-return-report-page', '返國心得'),
            ('oia-view', 'cgu-oia-console-page', '國際處工作台'),
        ):
            sec = soup.new_tag(
                'section',
                id=sec_id,
                attrs={
                    'class': 'page-section cgu-sim-page',
                    'data-university-page': page_id,
                    'aria-label': label,
                    'hidden': '',
                },
            )
            dashboard_view.append(sec)

    for legend in soup.select('.application-preference-fields legend'):
        legend.string = '準備志願序（最多兩所；依長庚官方規定）'
    for selector in (
        '#eligibility-preference-3', '#eligibility-preference-4', '#eligibility-preference-5',
        '#multi-plan-preferences select[name="preference_3"]',
        '#multi-plan-preferences select[name="preference_4"]',
        '#multi-plan-preferences select[name="preference_5"]',
    ):
        for field in soup.select(selector):
            parent_label = field.find_parent('label')
            if parent_label is not None:
                parent_label['hidden'] = ''
    term_labels = {
        '2027-spring': '2027 春季（115-2）',
        '2027-fall': '2027 秋季（116-1）',
        '2028-spring': '2028 春季（116-2）',
        '2028-fall': '2028 秋季（117-1）',
    }
    for value, text in term_labels.items():
        for opt in soup.select(f'#advisor-target-term option[value="{value}"]'):
            opt.string = text
    for opt in soup.select('#partner-term-tile option[value="fall"], #discovery-criteria-form select[name="term"] option[value="fall"]'):
        opt.string = '2027 秋季（116-1）'
    for opt in soup.select('#partner-term-tile option[value="spring"], #discovery-criteria-form select[name="term"] option[value="spring"]'):
        opt.string = '2027 春季（115-2）'
    for grade_inp in soup.select('#discovery-criteria-form input[name="grade"]'):
        grade_inp['placeholder'] = '例如 78'
    for item in soup.select('.uniway-header-brand strong'):
        item.string = 'UniWay CGU'
    # Replace「切換就讀學校 / 選擇就讀學校」with fixed「長庚大學」display
    for item in soup.select('#school-switcher'):
        item['disabled'] = ''
        item['aria-label'] = '長庚大學'
        for attr in ('aria-haspopup', 'aria-controls', 'aria-expanded'):
            item.attrs.pop(attr, None)
        for small in item.select('small'):
            small.decompose()
        for chev in item.select('[data-lucide="chevron-down"]'):
            chev.decompose()
    for label in soup.select('#school-switcher-label, #mobile-school-label'):
        label.string = HOME
    for school_input in soup.select('input[name="home_university"]'):
        school_input['value'] = HOME
        school_input['readonly'] = ''
        school_input['aria-readonly'] = 'true'
        school_input['title'] = '長庚大學專屬平台固定母校'
    for item in soup.select('#logout-button, #delete-account-button, #calendar-sync-button, #document-tab-vault, input[type=file]'):
        item['disabled'] = ''
        item['title'] = '目前環境未開放此項外部同步或私人檔案庫功能'
    for item in soup.select('[data-home-pick-school]'):
        item['disabled'] = ''
        item['title'] = '長庚大學專屬平台'
    snippet = BeautifulSoup('''<aside id="cgu-demo-strip" class="cgu-demo-tools" aria-label="展示工具">
      <div id="cgu-demo-tools-panel" class="cgu-demo-tools-panel" hidden>
        <div class="cgu-demo-tools-actions">
          <button type="button" id="cgu-demo-oia-toggle" aria-pressed="false">切換國際處視角</button>
          <button type="button" id="cgu-demo-seed">載入示範申請</button>
          <button type="button" id="cgu-demo-fill-files">帶入示範檔</button>
          <button type="button" id="cgu-demo-fill-report">帶入心得草稿</button>
          <button type="button" id="cgu-demo-reset">重設資料</button>
          <button type="button" id="cgu-demo-connector">校方介接規格</button>
          <button type="button" id="cgu-demo-info">關於此展示</button>
          <details id="cgu-preview-menu" class="cgu-preview-menu"><summary>合作構想示意</summary><ul>
          <li><a href="/preview/office">國際處收件匣</a></li>
          <li><a href="/preview/inquiry">問答與轉承辦</a></li>
          <li><a href="/preview/report">返國心得</a></li></ul></details>
        </div>
      </div>
      <button type="button" id="cgu-demo-tools-toggle" class="cgu-demo-tools-toggle" aria-expanded="false" aria-controls="cgu-demo-tools-panel">展示工具</button>
      </aside><dialog id="cgu-demo-dialog" aria-label="關於此展示" aria-labelledby="cgu-demo-dialog-title">
      <h2 id="cgu-demo-dialog-title">關於此展示</h2><div id="cgu-demo-dialog-body"></div>
      <p id="cgu-demo-status" role="status"></p><div class="button-row">
      <button type="button" class="primary-button" id="cgu-demo-confirm" hidden>確認重設</button>
      <button type="button" class="secondary-button" id="cgu-demo-close">關閉</button></div></dialog>''', 'html.parser')
    soup.body.append(snippet)
    soup.body.append(soup.new_tag('script', src=f'/static/cgu-demo.js?v={ASSET_VERSION}', defer=''))
    return str(soup)


def _seed_demo_forum(runtime_root: Path) -> None:
    """Pre-seed realistic CGU exchange sample posts and replies in the isolated demo runtime."""
    from .models import (
        CommunityBoardKind,
        CommunityPost,
        CommunityPostComment,
        CommunityPostType,
        CommunityTopic,
        ModerationStatus,
        utc_now,
    )
    from .storage import save_community_post_comments, save_community_posts

    now = utc_now()
    demo_posts = [
        CommunityPost(
            id="cgu-demo-post-tum-exp",
            board_id="cgu",
            board_kind=CommunityBoardKind.UNIVERSITY_EXCHANGE,
            school_name=HOME,
            author_id="cgu-demo-author-bme",
            display_name="長庚生醫系學長",
            post_type=CommunityPostType.EXPERIENCE,
            topic=CommunityTopic.APPLICATION,
            country="德國",
            academic_year="2026 秋季",
            application_stage="accepted",
            title="長庚生醫系申請德國慕尼黑工業大學（TUM）校內甄選與一頁讀書計畫準備",
            body=(
                "我是工學院生物醫學工程學系學生，剛完成長庚大學出國交換校內甄選並獲提名前往德國慕尼黑工業大學（TUM）。"
                "準備校內初審時，我當時準備的文件包括：線上申請表（最多填列 2 個志願）、家長同意書、外語能力證明（多益 700 分以上或合作校指定托福／雅思門檻）、"
                "含班級排名百分比的中文歷年成績單，以及一頁讀書計畫。\n\n"
                "撰寫「一頁讀書計畫」時，我將版面濃縮成三個段落：第一段說明為何選擇 TUM 生醫感測與醫工實驗室課程；"
                "第二段直接列出預計選修的 3 門全英文專業課名與學分數，對應返國後每學期至少採認 3 學分的規定；"
                "第三段規劃出國前德語基礎自學與實驗室專題銜接。英文面試時委員主要針對讀書計畫中的選課可行性與海外生活適應提問，建議大家提早把目標課程大綱看熟！"
            ),
            status=ModerationStatus.APPROVED,
            comment_count=2,
            created_at=now - timedelta(days=2, hours=3),
        ),
        CommunityPost(
            id="cgu-demo-post-tohoku-sch",
            board_id="cgu",
            board_kind=CommunityBoardKind.UNIVERSITY_EXCHANGE,
            school_name=HOME,
            author_id="cgu-demo-author-hcm",
            display_name="長庚醫管系學姐",
            post_type=CommunityPostType.EXPERIENCE,
            topic=CommunityTopic.SCHOLARSHIP,
            country="日本",
            academic_year="2026 春季",
            application_stage="returned",
            title="日本東北大學交換一學期：長庚領航者補助申請、仙台宿舍與返國報告實算",
            body=(
                "上學期透過長庚校級交換計畫前往日本東北大學（Tohoku University）交換一學期（IPLA 全英文授課學程）。"
                "在獎助學金方面，通過校內甄選後即可依國際事務處公告申請「長庚大學出國交換獎助學金（領航者補助）」，同時也能評估是否符合教育部學海飛颺或學海惜珠資格。\n\n"
                "仙台生活費相較東京親民許多：入住東北大學國際學生宿舍（University House）單人房每月住宿加水電約 28,000 日圓，"
                "搭配學生食堂與自炊，每月生活與交通開銷大約落在新台幣 18,000 至 22,000 元。特別提醒學弟妹，返國後兩個月內須繳交四節式返國報告書"
                "（出國前準備、上課情形、日常生活、課外活動及其他，每節各至少 300 字）並完成每學期至少 3 學分採認，建議在海外期間就隨手記錄課堂與生活點滴！"
            ),
            status=ModerationStatus.APPROVED,
            comment_count=2,
            created_at=now - timedelta(days=4, hours=6),
        ),
        CommunityPost(
            id="cgu-demo-post-uci-exp",
            board_id="public-study-abroad",
            board_kind=CommunityBoardKind.PUBLIC_STUDY_ABROAD,
            school_name="公共留學板",
            author_id="cgu-demo-author-ee",
            display_name="長庚電機系同學",
            post_type=CommunityPostType.EXPERIENCE,
            topic=CommunityTopic.ACADEMICS,
            country="美國",
            academic_year="2026 秋季",
            application_stage="abroad",
            title="長庚工學院赴美國加州大學爾灣分校（UCI）交換修課與實驗室專題紀錄",
            body=(
                "目前正在美國加州大學爾灣分校（UC Irvine）進行秋季研修。UCI 採用學季制（Quarter System，每學季 10 週），"
                "課程節奏非常緊湊，通常第 3 到第 4 週就有第一次期中考與專題進度報告。\n\n"
                "這學季我選修了嵌入式系統、訊號處理與一門工程團隊實作課，課堂非常鼓勵隨時舉手提問與跨系組隊。"
                "出發前除了準備語言檢定與財力證明辦理簽證外，也建議先到系辦確認專業選修學分抵免原則，這樣在第一週加退選調整課表時會更有把握。"
            ),
            status=ModerationStatus.APPROVED,
            comment_count=1,
            created_at=now - timedelta(days=6, hours=2),
        ),
        CommunityPost(
            id="cgu-demo-post-nus-disc",
            board_id="public-study-abroad",
            board_kind=CommunityBoardKind.PUBLIC_STUDY_ABROAD,
            school_name="公共留學板",
            author_id="cgu-demo-author-csie",
            display_name="長庚資工系學長",
            post_type=CommunityPostType.DISCUSSION,
            topic=CommunityTopic.HOUSING,
            country="新加坡",
            academic_year="2026 春季",
            application_stage="returned",
            title="新加坡與亞洲英語授課交換：校內宿舍申請、Student's Pass 與每月開銷整理",
            body=(
                "整理一下去新加坡及亞洲英語授課合作校交換的住宿與生活費經驗。新加坡校外租屋租金較高，"
                "因此收到合作校入學許可（Offer Letter）與學號後，務必在第一時間依指示填寫校內宿舍（Hostel / Residential College）志願。\n\n"
                "若順利抽中校內宿舍，加上在校園餐廳與熟食中心（Hawker Centre）用餐、搭乘 MRT 與校車通勤，"
                "整體每月生活費可穩定控制在合理預算內。行前也別忘了留意 IPA Letter 下發時間與入境後體檢、領取 Student's Pass 的預約時段。"
            ),
            status=ModerationStatus.APPROVED,
            comment_count=1,
            created_at=now - timedelta(days=8, hours=5),
        ),
        CommunityPost(
            id="cgu-demo-post-lang-exp",
            board_id="language-school",
            board_kind=CommunityBoardKind.PUBLIC_TOPIC,
            school_name="語言學校板",
            author_id="cgu-demo-author-pt",
            display_name="長庚物治系學姐",
            post_type=CommunityPostType.EXPERIENCE,
            topic=CommunityTopic.ACADEMICS,
            country="日本",
            academic_year="2026 暑期",
            application_stage="returned",
            title="申請交換前的暑期密集外語準備：如何把口說與聽力拉到全外語授課門檻",
            body=(
                "為了銜接大三出國交換的英語與日語授課要求，我在大二暑假先安排了為期四週的短期語言密集課程，"
                "每天上午進行小班制學術簡報與聽力訓練，下午搭配主題文化參訪與小組口語發表。"
                "這段密集練習對於準備長庚校內甄選外語檢定（多益 700 分以上、托福或日檢 N2）以及英文面試非常有幫助，也能提前適應全外語課堂筆記節奏。"
            ),
            status=ModerationStatus.APPROVED,
            comment_count=1,
            created_at=now - timedelta(days=10, hours=4),
        ),
        CommunityPost(
            id="cgu-demo-post-pref-q",
            board_id="cgu",
            board_kind=CommunityBoardKind.UNIVERSITY_EXCHANGE,
            school_name=HOME,
            author_id="cgu-demo-author-lin",
            display_name="林小程",
            post_type=CommunityPostType.QUESTION,
            topic=CommunityTopic.APPLICATION,
            country="韓國",
            academic_year="2027 秋季",
            application_stage="preparing",
            title="請問長庚 116-1 出國交換志願填列（最多 2 校）建議怎麼搭配？",
            body=(
                "各位學長姐好，我是工學院生醫系大三學生，目前多益 750 分、學業平均 78 分。"
                "看到長庚校內甄選規定線上申請表最多可填列 2 個志願學校，第一志願想填歐洲或亞洲理工領域合作校，"
                "請問第二志願大家通常會怎麼搭配名額較穩定、多益 700 分即可申請的姊妹校呢？"
            ),
            status=ModerationStatus.APPROVED,
            comment_count=2,
            created_at=now - timedelta(days=1, hours=8),
        ),
        CommunityPost(
            id="cgu-demo-post-visa-q",
            board_id="public-study-abroad",
            board_kind=CommunityBoardKind.PUBLIC_STUDY_ABROAD,
            school_name="公共留學板",
            author_id="cgu-demo-author-ba",
            display_name="長庚工商系同學",
            post_type=CommunityPostType.QUESTION,
            topic=CommunityTopic.VISA,
            country="法國",
            academic_year="2027 春季",
            application_stage="accepted",
            title="拿到歐洲合作校提名與入學許可後，學生簽證與住宿證明大概要預留幾週？",
            body=(
                "已經通過校內甄選並收到歐洲合作校的提名確認信，目前正在等待正式入學許可（Letter of Acceptance）。"
                "想請問去過法國或德國交換的學長姐，簽證預約、英文財力證明與校內外住宿證明大約需要提前幾週準備比較保險？"
            ),
            status=ModerationStatus.APPROVED,
            comment_count=1,
            created_at=now - timedelta(days=3, hours=1),
        ),
    ]

    demo_comments = [
        CommunityPostComment(
            id="cgu-demo-comment-tum-1",
            post_id="cgu-demo-post-tum-exp",
            author_id="cgu-demo-author-lin",
            display_name="林小程",
            body="謝謝學長詳細整理！想請問長庚校內一頁讀書計畫的修課規劃，建議在甄選階段就直接列出合作校的英文課名嗎？",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=2, hours=1),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-tum-2",
            post_id="cgu-demo-post-tum-exp",
            author_id="cgu-demo-author-bme",
            display_name="長庚生醫系學長",
            body="建議直接寫出 2 至 3 門目標英文課名與學分數（例如 Biomedical Sensor Systems），面試委員看一頁讀書計畫時會非常清楚你的選校動機，也有助於後續確認返國每學期至少採認 3 學分的規定。",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=1, hours=20),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-tohoku-1",
            post_id="cgu-demo-post-tohoku-sch",
            author_id="cgu-demo-author-nursing",
            display_name="長庚護理系同學",
            body="請問學姐東北大學全英文授課（IPLA）的選課難度高嗎？返國抵免本系選修學分需要先給系辦看過課綱嗎？",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=4, hours=2),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-tohoku-2",
            post_id="cgu-demo-post-tohoku-sch",
            author_id="cgu-demo-author-hcm",
            display_name="長庚醫管系學姐",
            body="IPLA 課程對國際交換生很友善！強烈建議出國前先下載英文教學大綱請系辦與導師預審，返國辦理每學期至少 3 學分採認時會快很多。",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=3, hours=18),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-uci-1",
            post_id="cgu-demo-post-uci-exp",
            author_id="cgu-demo-author-csie",
            display_name="長庚資工系同學",
            body="感謝分享 Quarter 制選課節奏！提早整理課程大綱跟系辦確認抵免真的很實用。",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=5, hours=12),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-nus-1",
            post_id="cgu-demo-post-nus-disc",
            author_id="cgu-demo-author-bme",
            display_name="長庚生醫系學長",
            body="收到入學許可後第一時間送出校內宿舍申請真的很關鍵，校園餐廳搭配地鐵通勤比校外租屋省下不少預算。",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=7, hours=15),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-lang-1",
            post_id="cgu-demo-post-lang-exp",
            author_id="cgu-demo-author-lin",
            display_name="林小程",
            body="謝謝學姐分享！先用暑期密集練習口說再接正式學期交換，感覺能更快適應合作校課堂討論。",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=9, hours=10),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-pref-1",
            post_id="cgu-demo-post-pref-q",
            author_id="cgu-demo-author-ee",
            display_name="長庚電機系學長",
            body="因為校內線上申請表最多就是填列 2 個志願，建議第一志願放最想去的主力校，第二志願挑歷年名額穩定且接受多益 700 分門檻的亞洲或歐洲英語授課合作校，錄取把握度會高很多！",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=1, hours=4),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-pref-2",
            post_id="cgu-demo-post-pref-q",
            author_id="cgu-demo-author-che",
            display_name="長庚化材系學姐",
            body="也可以先用平台上的「學校搜尋 → 我的條件」篩出多益 750 分可申請的合作校，再對照各校免學費交換名額來排前兩志願。",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=1, hours=1),
        ),
        CommunityPostComment(
            id="cgu-demo-comment-visa-1",
            post_id="cgu-demo-post-visa-q",
            author_id="cgu-demo-author-hcm",
            display_name="長庚醫管系學姐",
            body="建議收到提名信就可以先看簽證中心預約時段並準備英文財力證明，正式入學許可一拿到就能馬上送件，至少預留 6 到 8 週最安心！",
            status=ModerationStatus.APPROVED,
            created_at=now - timedelta(days=2, hours=16),
        ),
    ]

    save_community_posts(demo_posts, runtime_root)
    save_community_post_comments(demo_comments, runtime_root)


def create_demo_app(connector_factory=None) -> FastAPI:
    # The shared module constructs its app on import. Prepare a disposable runtime
    # BEFORE importing it, and refuse use in an already-running normal API process.
    if 'exchange_info.api' in sys.modules:
        raise RuntimeError('CGU demo must run in a separate process; do not mount it in the production app')
    hosted_origin = public_origin(os.environ.get('CGU_DEMO_PUBLIC_ORIGIN', ''))
    if os.environ.get('EXCHANGE_ENVIRONMENT') == 'production' or any(
        value for name, value in os.environ.items()
        if name.startswith(('SUPABASE', 'GOOGLE_OAUTH', 'SMTP_', 'OPENAI_API_KEY'))
    ):
        raise RuntimeError('CGU demo refuses production/service credentials; use an isolated service environment')
    for name in list(os.environ):
        if name.startswith('EXCHANGE_'):
            del os.environ[name]
    runtime = tempfile.TemporaryDirectory(prefix='uniway-cgu-demo-')
    os.environ.update(EXCHANGE_INFO_DATA_DIR=runtime.name, EXCHANGE_ENVIRONMENT='development',
                      EXCHANGE_ANALYTICS='off', EXCHANGE_WARM_CACHES='off', EXCHANGE_AUTH_METHODS='email')
    if hosted_origin:
        os.environ['EXCHANGE_PUBLIC_BASE_URL'] = hosted_origin
    from . import api
    from .application_path import load_registry, save_registry
    from .cgu_demo_content import FrozenCatalogue, journey_levels, source_dashboard
    from .models import (
        AccountApplicationWorkspace,
        AccountSelectionConditions,
        AccountSelectionProfile,
        AccountSessionRecord,
        ApplicationCenterContext,
        ProductAccessTier,
        UserAccount,
        utc_now,
    )

    runtime_root = Path(runtime.name)
    catalogue = FrozenCatalogue(runtime_root)
    _seed_demo_forum(runtime_root)
    connector: SchoolConnector = (
        connector_factory(runtime_root / 'cgu_connector')
        if connector_factory is not None
        else MockCguConnector(runtime_root / 'cgu_connector', content_path=CONTENT)
    )
    platform = api.create_app(runtime_root, cgu_catalogue_factory=lambda _: catalogue,
                              application_path_levels=journey_levels, fetch_dashboard_documents=False, university_scope=HOME,
                              cgu_dashboard_transform=source_dashboard)
    repository = platform.state.account_repository

    @asynccontextmanager
    async def lifespan(app):
        try:
            async with platform.router.lifespan_context(platform):
                yield
        finally:
            runtime.cleanup()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.runtime = runtime  # only this process owns and removes this directory
    app.state.platform = platform
    app.state.school_connector = connector
    lock = threading.Lock()

    def session(token):
        return repository.authenticate_by_token_hash(hashlib.sha256(token.encode()).hexdigest()) if token else None

    def require_account(request: Request):
        found = session(request.state.demo_token)
        if not found:
            raise HTTPException(401, '請先開啟展示首頁以建立隔離工作區。')
        return found[0]

    def new_session():
        if len(repository.list_accounts()) >= 500:
            raise HTTPException(503, '展示工作區已滿，請管理者於預演後重啟展示服務。')
        default_workspace = AccountApplicationWorkspace(
            home_school=HOME,
            application_context=ApplicationCenterContext(
                school_name=HOME,
                college='工學院',
                department='生物醫學工程學系',
                degree_level='大學部',
                academic_year='116',
                application_round='第1學期',
                semester='第一學期',
                flags=['subsidy'],
            ),
            selection_conditions=AccountSelectionConditions(
                profile=AccountSelectionProfile(
                    college='工學院',
                    department='生物醫學工程學系',
                    current_year='大三',
                    degree_level='大學部',
                    academic_score=78.0,
                    language_test='toeic',
                    language_score=750.0,
                    target_term='2027-fall',
                    needs_scholarship=True,
                    academic_year='116',
                    application_round='第1學期',
                ),
            ),
        )
        account = UserAccount(
            display_name='林小程',
            home_university=HOME,
            followed_boards=[HOME],
            product_tier=ProductAccessTier.SUBSCRIPTION,
            application_workspaces=[default_workspace],
        )
        repository.save_account(account)
        token = secrets.token_urlsafe(40)
        repository.save_session(AccountSessionRecord(account_id=account.id,
            token_hash=hashlib.sha256(token.encode()).hexdigest(), expires_at=utc_now() + timedelta(hours=24)))
        return token

    def cookie(response, token, request):
        response.set_cookie(COOKIE, token, httponly=True, samesite='strict', secure=bool(hosted_origin) or os.environ.get('CGU_DEMO_SECURE_COOKIE') == '1' or request.url.scheme == 'https',
                            max_age=86400, path='/')

    @app.middleware('http')
    async def isolation(request: Request, call_next):
        path = request.url.path
        token = request.cookies.get(COOKIE, '')
        # Never forward production session, Authorization or anonymous credentials.
        request.scope['headers'] = [(k, v) for k, v in request.scope['headers']
            if k.lower() not in (b'cookie', b'authorization', b'x-anonymous-token')]
        if token:
            request.scope['headers'].append((b'cookie', f'{api.AUTH_COOKIE_NAME}={token}'.encode()))
        request.state.demo_token = token
        query = dict(parse_qsl(request.scope.get('query_string', b'').decode()))
        for key in ('home_school', 'home_university', 'home'):
            if key in query:
                query[key] = HOME
        if path in ('/student-dashboard', '/coverage', '/sources', '/documents', '/exchange-info',
                    '/deadlines', '/verified-window-deadlines', '/calendar/school-window.ics',
                    '/application-center/templates', '/application-center/catalog', '/network-effects/status'):
            query['school'] = HOME
        if path.startswith('/account/application-') or path == '/account/workspace':
            query['home_school'] = HOME
        if path.startswith('/cross-school-partners'):
            query['home'] = HOME
        request.scope['query_string'] = urlencode(query).encode()
        forbidden = path.startswith(('/admin', '/auth/oauth', '/auth/email', '/auth/register', '/auth/login',
            '/auth/student', '/auth/me', '/account/vault', '/calendar/feed', '/analytics', '/feedback',
            '/maintenance', '/docs', '/redoc', '/openapi.json'))
        plan_write = (path == '/account/application-paths' and request.method == 'POST') or (
            re.fullmatch(r'/account/application-paths/[^/]+/(?:profile|archive|workspace|steps/[^/]+)', path) and request.method == 'PUT') or (
            re.fullmatch(r'/account/application-paths/[^/]+', path) and request.method == 'DELETE') or (
            re.fullmatch(r'/account/application-paths/[^/]+/workspace/preview', path) and request.method == 'POST')
        connector_write = (
            (path in (
                '/demo/connector/files',
                '/demo/connector/applications',
                '/demo/connector/ask',
                '/demo/connector/inquiries',
                '/demo/connector/return-reports',
                '/demo/connector/oia/actions',
            ) and request.method == 'POST')
            or (re.fullmatch(r'/demo/connector/files/[a-z_]+', path) and request.method == 'DELETE')
            or (path == '/account/notifications/read-all' and request.method == 'PATCH')
            or (re.fullmatch(r'/account/notifications/[^/]+/read', path) and request.method == 'PATCH')
            or (path == '/account/notifications' and request.method == 'DELETE')
            or (re.fullmatch(r'/account/notifications/[^/]+', path) and request.method == 'DELETE')
        )
        allowed_write = plan_write or connector_write or (path == '/account/workspace' and request.method == 'PUT') or (
            re.fullmatch(r'/community/posts/[^/]+/bookmark', path) and request.method == 'PUT') or (
            path.startswith('/account/application-drafts/') and request.method in ('POST', 'PUT')) or (
            path in ('/application-plan', '/application-plan/evaluate', '/application-plan/schedule', '/advisor/plan',
                     '/application-center/pdf', '/application-center/docx', '/public-translations', '/auth/community-identity') and request.method == 'POST')
        if forbidden or (request.method not in ('GET', 'HEAD') and not allowed_write and path != '/demo/reset'):
            response = JSONResponse({'detail': '此展示尚未開放正式登入、私人文件、外部同步或送件。'}, status_code=403)
        elif request.method not in ('GET', 'HEAD') and (
            request.headers.get('origin') != (hosted_origin or str(request.base_url).rstrip('/'))
            or (hosted_origin and (request.url.hostname != urlsplit(hosted_origin).hostname
                                   or request.url.port not in (None, 443)))
        ):
            response = JSONResponse({'detail': '請由此展示網站操作。'}, status_code=403)
        else:
            if allowed_write:
                body = await request.body()
                if len(body) > 256_000:
                    return JSONResponse({'detail': '展示內容過大。'}, status_code=413)
                ctype = request.headers.get('content-type', '').lower()
                if not ctype.startswith('multipart/form-data'):
                    try:
                        payload = json.loads(body)
                    except (ValueError, TypeError):
                        payload = {}
                    if isinstance(payload, dict) and payload.get('home_school', HOME) != HOME:
                        return JSONResponse({'detail': '此站僅提供長庚大學情境。'}, status_code=422)
            response = await call_next(request)
            if path == '/account/application-paths' and request.method == 'POST' and response.status_code == 201:
                found = session(token)
                if found:
                    _sync_cgu_doc_steps(found[0].id)
        response.headers['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
        response.headers['Cache-Control'] = ('public, max-age=3600' if path.startswith('/static/')
                                             and not path.endswith('.html') else 'no-store')
        for key, value in api._browser_security_headers().items():
            response.headers.setdefault(key, value)
        # The production cookie name never leaves this service.
        response.raw_headers = [(k, v) for k, v in response.raw_headers if not (
            k.lower() == b'set-cookie' and v.startswith(api.AUTH_COOKIE_NAME.encode() + b'='))]
        return response

    @app.get('/')
    @app.get('/cgu')
    def home(request: Request):
        token = request.state.demo_token
        with lock:
            if session(token) is None:
                token = new_session()
        response = HTMLResponse(platform_html())
        cookie(response, token, request)
        return response

    @app.get('/static/index.html')
    def static_home(request: Request):
        return home(request)

    @app.get('/demo/bootstrap.js')
    def bootstrap():
        return Response((STATIC / 'cgu-demo-bootstrap.js').read_text(encoding='utf-8'), media_type='text/javascript')

    @app.get('/demo/print.js')
    def print_script():
        return Response(PRINT_SCRIPT_JS, media_type='text/javascript')

    @app.get('/demo/content')
    def content():
        return json.loads(CONTENT.read_text(encoding='utf-8'))

    @app.get('/preview/{page}')
    def preview(page: str):
        # Read-only static HTML: no session, no repository access, no writes.
        name = PREVIEW_PAGES.get(page)
        if name is None:
            raise HTTPException(404, '找不到此示意頁。')
        return HTMLResponse((PREVIEW_DIR / name).read_text(encoding='utf-8'))

    fallback_draft_files: dict[str, dict[str, dict[str, Any]]] = {}
    CGU_DOC_STEP_SIG = 'cgu-doc-file-sync'

    def _apply_doc_steps_to_plan(plan_row: dict[str, Any], files_map: dict[str, dict[str, Any]], now_str: str) -> bool:
        steps = plan_row.setdefault('steps', {})
        changed = False
        for doc in OFFICIAL_REQUIRED_DOCS:
            step_id = f"cgu-doc-{doc['key']}"
            meta = files_map.get(doc['key'])
            cur = steps.get(step_id) or {}
            cur_val = str(cur.get('value') or '')
            has_custom_study_draft = (
                doc['key'] == 'study_plan'
                and bool(cur_val.strip())
                and not cur_val.startswith('已選取檔案：')
                and cur.get('source_signature') != CGU_DOC_STEP_SIG
            )
            if isinstance(meta, dict) and meta.get('filename'):
                if has_custom_study_draft:
                    if cur.get('confirmed') is not True:
                        steps[step_id] = {
                            **cur,
                            'confirmed': True,
                            'updated_at': now_str,
                            'recorded_by': 'student',
                        }
                        changed = True
                else:
                    expected_val = f"已選取檔案：{meta['filename']}"
                    if cur.get('value') != expected_val or cur.get('confirmed') is not True:
                        steps[step_id] = {
                            'value': expected_val,
                            'confirmed': True,
                            'version_id': None,
                            'applicable': None,
                            'updated_at': now_str,
                            'recorded_by': 'student',
                            'source_signature': CGU_DOC_STEP_SIG,
                        }
                        changed = True
            else:
                if has_custom_study_draft:
                    if cur.get('confirmed'):
                        steps[step_id] = {
                            **cur,
                            'confirmed': False,
                            'updated_at': now_str,
                            'recorded_by': 'student',
                        }
                        changed = True
                elif isinstance(cur, dict) and (
                    cur.get('source_signature') == CGU_DOC_STEP_SIG
                    or cur_val.startswith('已選取檔案：')
                ):
                    if cur.get('confirmed') or cur_val:
                        steps[step_id] = {
                            'value': '',
                            'confirmed': False,
                            'version_id': None,
                            'applicable': None,
                            'updated_at': now_str,
                            'recorded_by': 'student',
                            'source_signature': None,
                        }
                        changed = True
        return changed

    def _current_files_map(account_id: str) -> dict[str, dict[str, Any]]:
        if hasattr(connector, 'record_file_metadata'):
            st = connector.get_status(account_id)
            return dict(st.get('draft_files', {})) if isinstance(st, dict) else {}
        with lock:
            return dict(fallback_draft_files.get(account_id, {}))

    def _sync_cgu_doc_steps(
        account_id: str,
        files_map: dict[str, dict[str, Any]] | None = None,
        *,
        target_plan_id: str | None = None,
    ) -> None:
        resolved_files = _current_files_map(account_id) if files_map is None else files_map
        draft_service = platform.state.form_draft_service
        now_str = utc_now().isoformat()
        with lock:
            registry = load_registry(draft_service, account_id, HOME)
            changed = False
            for plan_row in registry.get('plans', []):
                if plan_row.get('archived'):
                    continue
                if target_plan_id and plan_row.get('id') != target_plan_id:
                    continue
                if _apply_doc_steps_to_plan(plan_row, resolved_files, now_str):
                    plan_row['updated_at'] = now_str
                    changed = True
            if changed:
                save_registry(draft_service, account_id, HOME, registry)

    def _apply_result_step_to_plan(plan_row: dict[str, Any], app_record: dict[str, Any], now_str: str) -> None:
        receipt_id = str(app_record.get('receipt_id') or '').strip()
        status_label = str(app_record.get('status_label') or '').strip()
        reason = str(app_record.get('supplement_reason') or '').strip()
        summary = f'{receipt_id}：{status_label}' if receipt_id else status_label
        if app_record.get('status') == 'supplement_requested' and reason:
            summary = f'{summary}（{reason}）'
        plan_row.setdefault('steps', {})['cgu-internal-result'] = {
            'value': summary,
            'confirmed': False,
            'version_id': None,
            'applicable': None,
            'updated_at': now_str,
            'recorded_by': 'oia',
            'source_signature': None,
        }

    def _sync_cgu_result_step(account_id: str, app_record: dict[str, Any] | None) -> None:
        if not isinstance(app_record, dict) or not app_record.get('receipt_id'):
            return
        draft_service = platform.state.form_draft_service
        now_str = utc_now().isoformat()
        target_plan_id = str(app_record.get('plan_id') or '').strip()
        pref1 = str(app_record.get('preference_1') or '').strip()
        with lock:
            registry = load_registry(draft_service, account_id, HOME)
            active_plans = [p for p in registry.get('plans', []) if not p.get('archived')]
            target_plan = (
                next((p for p in active_plans if p.get('id') == target_plan_id), None)
                if target_plan_id
                else None
            ) or next(
                (p for p in active_plans if (p.get('context') or {}).get('target_school') == pref1),
                None,
            )
            if target_plan is None:
                return
            _apply_result_step_to_plan(target_plan, app_record, now_str)
            target_plan['updated_at'] = now_str
            save_registry(draft_service, account_id, HOME, registry)

    @app.get('/demo/connector/spec')
    def connector_spec():
        data = json.loads(CONTENT.read_text(encoding='utf-8'))
        return {
            'connector_class': type(connector).__name__,
            'interface_class': SchoolConnector.__name__,
            **data.get('connector_spec', {}),
        }

    @app.get('/demo/connector/status')
    def connector_status(request: Request, receipt_id: str | None = None):
        account = require_account(request)
        res = connector.get_status(account.id, receipt_id=receipt_id)
        if receipt_id is None and isinstance(res, dict) and not hasattr(connector, 'record_file_metadata'):
            with lock:
                staged = dict(fallback_draft_files.get(account.id, {}))
            if 'draft_files' not in res or not res.get('draft_files'):
                res = {
                    'upload_notice': UPLOAD_NOTICE,
                    **res,
                    'draft_files': staged,
                    'precheck': _build_precheck_summary(staged),
                }
        return res

    @app.post('/demo/connector/files')
    async def connector_upload_file(request: Request):
        account = require_account(request)
        try:
            body = await request.body()
            doc_key, filename, content_type, file_bytes = _parse_multipart_upload(
                request.headers.get('content-type', ''),
                body,
            )
            size = len(file_bytes)
            sha256 = hashlib.sha256(file_bytes).hexdigest()
            # Discard file content immediately after hashing in memory; never touch disk.
            del file_bytes
            del body
            if hasattr(connector, 'record_file_metadata'):
                result = connector.record_file_metadata(
                    account.id,
                    doc_key=doc_key,
                    filename=filename,
                    size=size,
                    content_type=content_type,
                    sha256=sha256,
                )
                _sync_cgu_doc_steps(account.id)
                return result
            record = _sanitize_doc_meta(
                doc_key,
                {
                    'filename': filename,
                    'size': size,
                    'content_type': content_type,
                    'sha256': sha256,
                    'uploaded_at': _now_taipei_iso(),
                },
            )
            with lock:
                files_map = fallback_draft_files.setdefault(account.id, {})
                files_map[doc_key] = record
                snapshot = dict(files_map)
                summary = _build_precheck_summary(files_map)
            _sync_cgu_doc_steps(account.id, snapshot)
            return {'notice': UPLOAD_NOTICE, 'file': record, 'precheck': summary}
        except ConnectorValidationError as exc:
            return JSONResponse({'detail': exc.message, **exc.extra}, status_code=422)

    @app.delete('/demo/connector/files/{doc_key}')
    def connector_delete_file(request: Request, doc_key: str):
        account = require_account(request)
        try:
            if hasattr(connector, 'remove_file_metadata'):
                result = connector.remove_file_metadata(account.id, doc_key)
                _sync_cgu_doc_steps(account.id)
                return result
            if doc_key not in REQUIRED_DOC_MAP:
                raise ConnectorValidationError(f'未知的應備文件項目：{doc_key}')
            with lock:
                files_map = fallback_draft_files.setdefault(account.id, {})
                files_map.pop(doc_key, None)
                snapshot = dict(files_map)
                summary = _build_precheck_summary(files_map)
            _sync_cgu_doc_steps(account.id, snapshot)
            return {'removed': doc_key, 'precheck': summary}
        except ConnectorValidationError as exc:
            return JSONResponse({'detail': exc.message, **exc.extra}, status_code=422)

    @app.post('/demo/connector/applications')
    async def connector_submit_application(request: Request):
        account = require_account(request)
        try:
            payload = await request.json()
        except ValueError:
            payload = {}
        clean_payload = dict(payload) if isinstance(payload, dict) else {}
        draft_service = platform.state.form_draft_service
        registry = load_registry(draft_service, account.id, HOME)
        active_plans = [p for p in registry.get('plans', []) if not p.get('archived')]
        if not active_plans:
            return JSONResponse(
                {'detail': '請先建立申請計畫，再送交國際處。', 'code': 'missing_application_plan'},
                status_code=422,
            )
        requested_plan_id = str(clean_payload.get('plan_id') or '').strip()
        if requested_plan_id:
            target_plan = next((p for p in active_plans if p.get('id') == requested_plan_id), None)
            if target_plan is None:
                return JSONResponse(
                    {'detail': '找不到有效的申請計畫，請先建立或選擇申請計畫。', 'code': 'missing_application_plan'},
                    status_code=422,
                )
        else:
            target_plan = max(active_plans, key=lambda p: str(p.get('updated_at') or ''))
        plan_ctx = target_plan.get('context') or {}
        clean_payload['plan_id'] = target_plan['id']
        if not str(clean_payload.get('preference_1') or '').strip():
            clean_payload['preference_1'] = str(plan_ctx.get('target_school') or '').strip()
        if not str(clean_payload.get('academic_year') or '').strip():
            clean_payload['academic_year'] = str(plan_ctx.get('academic_year') or '116').strip()
        if not str(clean_payload.get('semester') or '').strip():
            from .cgu_demo_content import _cgu_plan_term_info
            clean_payload['semester'] = _cgu_plan_term_info(plan_ctx)['term_label']
        if not hasattr(connector, 'record_file_metadata') and 'documents' not in clean_payload:
            with lock:
                staged = dict(fallback_draft_files.get(account.id, {}))
            if staged:
                clean_payload['documents'] = [
                    staged[d['key']] for d in OFFICIAL_REQUIRED_DOCS if d['key'] in staged
                ]
        try:
            record = connector.submit_application(account.id, clean_payload)
        except ConnectorValidationError as exc:
            return JSONResponse({'detail': exc.message, **exc.extra}, status_code=422)
        files_snapshot = _current_files_map(account.id)
        with lock:
            latest_registry = load_registry(draft_service, account.id, HOME)
            latest_plan = next(
                (p for p in latest_registry.get('plans', []) if p.get('id') == target_plan['id'] and not p.get('archived')),
                None,
            )
            if latest_plan is not None:
                now_str = utc_now().isoformat()
                _apply_doc_steps_to_plan(latest_plan, files_snapshot, now_str)
                latest_plan.setdefault('steps', {})['cgu-internal-submit'] = {
                    'value': f"已送交國際處（收件編號：{record['receipt_id']}）",
                    'confirmed': True,
                    'version_id': None,
                    'applicable': None,
                    'updated_at': now_str,
                    'recorded_by': 'student',
                    'source_signature': None,
                }
                _apply_result_step_to_plan(latest_plan, record, now_str)
                latest_plan['updated_at'] = now_str
                save_registry(draft_service, account.id, HOME, latest_registry)
        return JSONResponse({'application': record, 'plan_id': target_plan['id']}, status_code=201)

    @app.post('/demo/connector/ask')
    async def connector_ask(request: Request):
        account = require_account(request)
        try:
            payload = await request.json()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        try:
            question = str(payload.get('question') or '')
            force_inquiry = bool(payload.get('force_inquiry', False))
            if hasattr(connector, 'ask_or_inquire'):
                return connector.ask_or_inquire(
                    account.id,
                    question,
                    force_inquiry=force_inquiry,
                )
            if not force_inquiry:
                content_data = json.loads(CONTENT.read_text(encoding='utf-8'))
                matches = _search_content_faqs(question, content_data)
                if matches:
                    return {
                        'mode_label': MATCH_MODE_LABEL,
                        'matched': True,
                        'matches': matches,
                        'inquiry': None,
                    }
            inquiry = connector.send_inquiry(account.id, {**payload, 'question': question, 'escalated_from_faq': force_inquiry})
            return {'mode_label': MATCH_MODE_LABEL, 'matched': False, 'matches': [], 'inquiry': inquiry}
        except ConnectorValidationError as exc:
            return JSONResponse({'detail': exc.message, **exc.extra}, status_code=422)

    @app.post('/demo/connector/inquiries')
    async def connector_send_inquiry(request: Request):
        account = require_account(request)
        try:
            payload = await request.json()
        except ValueError:
            payload = {}
        try:
            inquiry = connector.send_inquiry(account.id, payload if isinstance(payload, dict) else {})
            return JSONResponse({'inquiry': inquiry}, status_code=201)
        except ConnectorValidationError as exc:
            return JSONResponse({'detail': exc.message, **exc.extra}, status_code=422)

    @app.post('/demo/connector/return-reports')
    async def connector_submit_report(request: Request):
        account = require_account(request)
        try:
            payload = await request.json()
        except ValueError:
            payload = {}
        try:
            report = connector.submit_return_report(account.id, payload if isinstance(payload, dict) else {})
            return JSONResponse({'report': report}, status_code=201)
        except ConnectorValidationError as exc:
            return JSONResponse({'detail': exc.message, **exc.extra}, status_code=422)

    @app.get('/demo/connector/return-reports/{receipt_id}/print')
    def connector_print_report(request: Request, receipt_id: str):
        account = require_account(request)
        report: dict[str, Any] | None = None
        if hasattr(connector, 'get_return_report'):
            report = connector.get_return_report(account.id, receipt_id)
        else:
            status_data = connector.get_status(account.id, receipt_id=receipt_id)
            if isinstance(status_data, dict):
                cand = status_data.get('record')
                if isinstance(cand, dict) and status_data.get('collection') in (None, 'return_reports'):
                    report = cand
                else:
                    report = next(
                        (r for r in status_data.get('return_reports', []) if isinstance(r, dict) and r.get('receipt_id') == receipt_id),
                        None,
                    )
        if report is None:
            raise HTTPException(404, f'找不到返國心得 {receipt_id}')
        return HTMLResponse(_render_report_print_html(report))

    @app.get('/demo/connector/public-reports')
    def connector_public_reports(request: Request, school: str | None = None):
        found = session(request.state.demo_token)
        if not found:
            return {'items': []}
        if hasattr(connector, 'list_public_reports'):
            return {'items': connector.list_public_reports(found[0].id, school_name=school)}
        status_data = connector.get_status(found[0].id)
        reports = [
            r for r in (status_data.get('return_reports', []) if isinstance(status_data, dict) else [])
            if isinstance(r, dict) and r.get('status') == 'approved' and r.get('public_consent') is True and r.get('published') is True
        ]
        if school:
            reports = [r for r in reports if _partner_school_matches(str(r.get('partner_school', '')), school)]
        return {'items': reports}

    @app.get('/demo/connector/oia/dashboard')
    def connector_oia_dashboard(request: Request):
        account = require_account(request)
        if not hasattr(connector, 'get_oia_dashboard'):
            raise HTTPException(501, '目前連接器未啟用承辦工作台')
        return connector.get_oia_dashboard(account.id)

    @app.post('/demo/connector/oia/actions')
    async def connector_oia_actions(request: Request):
        account = require_account(request)
        if not hasattr(connector, 'oia_action'):
            raise HTTPException(501, '目前連接器未啟用承辦工作台')
        try:
            payload = await request.json()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        try:
            action_name = str(payload.get('action') or '')
            res = connector.oia_action(
                account.id,
                action_name,
                str(payload.get('receipt_id') or ''),
                payload,
            )
            if action_name in ('confirm_receipt', 'request_supplement', 'approve_initial') and isinstance(res, dict) and isinstance(res.get('record'), dict):
                _sync_cgu_result_step(account.id, res['record'])
            return res
        except ConnectorValidationError as exc:
            return JSONResponse({'detail': exc.message, **exc.extra}, status_code=422)

    # Integrate simulated OIA notifications with the shared platform's notification bell endpoints
    @app.get('/account/notifications')
    def demo_notifications_list(request: Request, limit: int = 50):
        found = session(request.state.demo_token)
        if not found:
            return {'items': [], 'unread_count': 0}
        status_data = connector.get_status(found[0].id)
        all_items = status_data.get('notifications', []) if isinstance(status_data, dict) else []
        items = all_items[: max(1, min(limit, 100))]
        unread = (
            int(status_data['unread_count'])
            if isinstance(status_data, dict) and isinstance(status_data.get('unread_count'), int)
            else sum(1 for item in all_items if not item.get('read_at'))
        )
        return {'items': items, 'unread_count': unread}

    @app.patch('/account/notifications/read-all')
    def demo_notifications_read_all(request: Request):
        account = require_account(request)
        if hasattr(connector, 'mark_all_notifications_read'):
            items = connector.mark_all_notifications_read(account.id)
        else:
            items = []
        return {'items': items, 'unread_count': 0}

    @app.patch('/account/notifications/{notification_id}/read')
    def demo_notification_mark_read(request: Request, notification_id: str):
        account = require_account(request)
        if hasattr(connector, 'mark_notification_read'):
            updated = connector.mark_notification_read(account.id, notification_id)
            if updated is not None:
                return updated
        raise HTTPException(404, '找不到通知項目')

    @app.delete('/account/notifications/{notification_id}')
    def demo_notification_delete(request: Request, notification_id: str):
        account = require_account(request)
        if hasattr(connector, 'delete_notification'):
            connector.delete_notification(account.id, notification_id)
        return {'deleted': True}

    @app.delete('/account/notifications')
    def demo_notifications_clear(request: Request):
        account = require_account(request)
        if hasattr(connector, 'clear_notifications'):
            connector.clear_notifications(account.id)
        return {'items': [], 'unread_count': 0}

    @app.post('/demo/reset')
    def reset(request: Request):
        with lock:
            found = session(request.state.demo_token)
            if found:
                fallback_draft_files.pop(found[0].id, None)
                if hasattr(connector, 'reset_workspace'):
                    connector.reset_workspace(found[0].id)
                platform.state.form_draft_service.purge_account(found[0].id)
                repository.delete_account(found[0].id)
            token = new_session()
        response = JSONResponse({'reset': True})
        cookie(response, token, request)
        return response

    @app.get('/universities')
    def universities():
        from .models import SupportedUniversity
        from .university_registry import CGU
        return [SupportedUniversity(id='cgu', school_name=HOME, short_name='長庚',
            english_name=CGU.english_name, official_url=CGU.official_url,
            colleges=list(CGU.colleges), hero_image=CGU.hero_image,
            partner_count=len(catalogue.view().partners),
            coverage_note='78 所合作校已與主站同步（含中央當期名單與院級官方參考）；116-1 校內申請至 2026/12/21 17:00。')]

    @app.get('/auth/providers')
    def providers():
        return []

    @app.get('/health')
    def health():
        return {'status': 'ok', 'mode': 'cgu-demo', 'ui': 'shared-uniway-platform', 'persistence': 'isolated-temporary-runtime',
                'revision': os.environ.get('CGU_DEMO_REVISION', 'local')}

    @app.get('/robots.txt')
    def robots():
        return Response('User-agent: *\nDisallow: /\n', media_type='text/plain')

    app.mount('/static', StaticFiles(directory=STATIC), name='shared-static')
    app.mount('/', platform)
    return app
