"""Single-source-of-truth loader for UniWay's /data (8 public data pages) and /tools statistics.

Reads directly from the main site's data builders in ``src/exchange_info`` (zero hardcoded stale numbers),
caches the computed summary by source-file signature + Taipei date, and provides structured lookup indices
for both ``office tool briefing`` and ``office tool check``.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.abc
import importlib.machinery
import json
import re
import sys
import threading
import types
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .config import Settings

TAIPEI_TZ = ZoneInfo("Asia/Taipei")
SCHEMA_VERSION = 2

# Optional third-party packages imported by unrelated web/scraping modules in src/exchange_info
# that are never executed when reading bundled public data. Stubbed strictly within an isolated
# import context so marketing/agent-office keeps its lean dependency footprint.
_OPTIONAL_STUB_ROOTS = frozenset({
    "requests", "jsonschema", "yaml", "openpyxl", "docx",
    "odf", "supabase", "postgrest", "gotrue", "storage3", "realtime",
    "jwt", "cryptography", "urllib3", "certifi", "truststore", "multipart",
    "rank_bm25", "rapidfuzz", "sklearn", "scipy", "dotenv", "pypdfium2", "pdfplumber",
    "dateutil", "psycopg", "psycopg_pool", "redis", "openai", "google", "reportlab",
    "icalendar", "fitz", "ddgs",
})

_CURRENCY_ALIASES: dict[str, str] = {
    "日圓": "JPY",
    "日幣": "JPY",
    "jpy": "JPY",
    "歐元": "EUR",
    "eur": "EUR",
    "美元": "USD",
    "美金": "USD",
    "usd": "USD",
    "韓元": "KRW",
    "韓幣": "KRW",
    "krw": "KRW",
    "英鎊": "GBP",
    "gbp": "GBP",
    "澳幣": "AUD",
    "aud": "AUD",
    "加幣": "CAD",
    "cad": "CAD",
    "新幣": "SGD",
    "sgd": "SGD",
    "捷克克朗": "CZK",
    "克朗": "CZK",
    "czk": "CZK",
}

_FOREIGN_AMOUNT_RE = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(萬)?\s*(日圓|日幣|JPY|歐元|EUR|美元|美金|USD|韓元|韓幣|KRW|英鎊|GBP|澳幣|AUD|加幣|CAD|新幣|SGD|捷克克朗|克朗|CZK)",
    re.IGNORECASE,
)
_FOREIGN_PREFIX_AMOUNT_RE = re.compile(
    r"\b(JPY|EUR|USD|KRW|GBP|AUD|CAD|SGD|CZK)\s*(\d[\d,]*(?:\.\d+)?)\s*(萬)?",
    re.IGNORECASE,
)
_TWD_TEXT_AMOUNT_RE = re.compile(
    r"(?:NT\$\s*|新台幣\s*|台幣\s*)(\d[\d,]*(?:\.\d+)?)\s*(萬)?",
    re.IGNORECASE,
)

_MEMORY_LOCK = threading.Lock()
_MEMORY_CACHE: dict[str, dict[str, Any]] = {}


class _StubType(type):
    def __getattr__(cls, name: str) -> Any:
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return _StubType(name, (Exception,), {})

    def __mul__(cls, other: Any) -> float:
        return 1.0

    def __rmul__(cls, other: Any) -> float:
        return 1.0

    def __truediv__(cls, other: Any) -> float:
        return 1.0

    def __rtruediv__(cls, other: Any) -> float:
        return 1.0


class _StubModule(types.ModuleType):
    __path__: list[str] = []
    __version__: str = "0.0.0"

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return _StubType(name, (Exception,), {"__init__": lambda self, *a, **kw: None})


class _OptionalStubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname: str, path: Any, target: Any = None):
        if fullname.split(".", 1)[0] in _OPTIONAL_STUB_ROOTS:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        return _StubModule(spec.name)

    def exec_module(self, module) -> None:
        return None


@contextlib.contextmanager
def _exchange_info_import_context(src_dir: Path):
    added_path = str(src_dir) not in sys.path
    if added_path:
        sys.path.insert(0, str(src_dir))
    finder = _OptionalStubFinder()
    sys.meta_path.append(finder)
    try:
        yield
    finally:
        if finder in sys.meta_path:
            sys.meta_path.remove(finder)
        if added_path and str(src_dir) in sys.path:
            sys.path.remove(str(src_dir))


def _repo_data_signature(repo_root: Path, today_iso: str) -> str:
    """Fast deterministic fingerprint of main-site source modules & bundled datasets."""
    src = repo_root / "src" / "exchange_info"
    watched = (
        src / "university_registry.py",
        src / "school_bundle.py",
        src / "verified_window_deadlines.py",
        src / "cost_estimates.py",
        src / "tools_and_data_core.py",
        src / "tools_and_data_wave2.py",
        src / "data_wave3.py",
        src / "official_data" / "cgu_catalogue" / "snapshot.json",
        repo_root / "data" / "source_cache" / "cgu_catalogue.json",
    )
    parts = [f"v={SCHEMA_VERSION}", f"day={today_iso}", f"root={repo_root.resolve()}"]
    for p in watched:
        try:
            st = p.stat()
            parts.append(f"{p.name}:{st.st_size}:{st.st_mtime_ns}")
        except OSError:
            parts.append(f"{p.name}:missing")
    official_dir = src / "official_data"
    if official_dir.is_dir():
        try:
            entries = sorted(e.name for e in official_dir.iterdir() if e.is_dir())
            max_mtime = max((e.stat().st_mtime_ns for e in official_dir.iterdir()), default=0)
            parts.append(f"official:{len(entries)}:{max_mtime}")
        except OSError:
            pass
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]


def _extract_amounts_from_text(text: str) -> tuple[list[dict[str, Any]], list[int]]:
    foreign: list[dict[str, Any]] = []
    seen_f: set[tuple[str, int]] = set()
    for match in _FOREIGN_AMOUNT_RE.finditer(text or ""):
        num_str, wan, raw_cur = match.groups()
        cur = _CURRENCY_ALIASES.get(raw_cur.lower()) or _CURRENCY_ALIASES.get(raw_cur, raw_cur.upper())
        val = int(round(float(num_str.replace(",", "")) * (10_000 if wan else 1)))
        if val > 0 and (cur, val) not in seen_f:
            seen_f.add((cur, val))
            foreign.append({"currency": cur, "amount": val})
    for match in _FOREIGN_PREFIX_AMOUNT_RE.finditer(text or ""):
        raw_cur, num_str, wan = match.groups()
        cur = _CURRENCY_ALIASES.get(raw_cur.lower()) or raw_cur.upper()
        val = int(round(float(num_str.replace(",", "")) * (10_000 if wan else 1)))
        if val > 0 and (cur, val) not in seen_f:
            seen_f.add((cur, val))
            foreign.append({"currency": cur, "amount": val})
    twd: list[int] = []
    for match in _TWD_TEXT_AMOUNT_RE.finditer(text or ""):
        num_str, wan = match.groups()
        val = int(round(float(num_str.replace(",", "")) * (10_000 if wan else 1)))
        if val > 0 and val not in twd:
            twd.append(val)
    return foreign, twd


def _compute_from_repo(repo_root: Path, site_url: str) -> dict[str, Any]:
    src_dir = repo_root / "src"
    if not (src_dir / "exchange_info" / "tools_and_data_core.py").is_file():
        return {}

    with _exchange_info_import_context(src_dir):
        from exchange_info import api as api_mod
        from exchange_info import school_bundle
        from exchange_info.cgu_catalogue import CguCatalogue
        from exchange_info.cross_school_partners import build_cross_school_entity_index
        from exchange_info.data_wave3 import (
            WAVE3_DATA_SPECS,
            build_destination_costs_dataset,
            build_english_taught_dataset,
            build_scholarships_taiwan_dataset,
            build_toeic_friendly_dataset,
        )
        from exchange_info.partner_research import apply_partner_research
        from exchange_info.storage import load_partner_research
        from exchange_info.tools_and_data_core import (
            WAVE1_SPECS,
            build_all_school_deadlines,
            calculate_exchange_budget,
            summarize_schools_overview,
        )
        from exchange_info.tools_and_data_wave2 import (
            WAVE2_SPECS,
            summarize_language_requirements_survey,
            summarize_top_partner_universities,
        )
        from exchange_info.tools_wave3 import WAVE3_TOOL_SPECS

        data_dir = (repo_root / "data").resolve()
        cgu = CguCatalogue(data_dir)
        partner_cache: dict[str, tuple[list[Any], Any]] = {}

        def catalogue_loader(university):
            if university.id in partner_cache:
                return partner_cache[university.id]
            if university.id == "cgu":
                view = cgu.view(refresh=False)
                base, src = list(view.partners), view.source
            elif university.id in school_bundle.BUNDLES:
                base, src = list(school_bundle.BUNDLES[university.id].partners()), None
            else:
                fetcher = getattr(api_mod, f"fetch_{university.id}_partner_universities", None)
                base, src = (list(fetcher()) if callable(fetcher) else []), None
            research = load_partner_research(
                data_dir,
                include_bundled_baseline=True,
                home_university=university.school_name,
            )
            merged = (
                list(apply_partner_research(base, research, home_university=university.school_name, copy_nested=False))
                if research
                else base
            )
            partner_cache[university.id] = (merged, src)
            return partner_cache[university.id]

        overview = summarize_schools_overview(catalogue_loader)
        deadlines = build_all_school_deadlines()
        lang_survey = summarize_language_requirements_survey(catalogue_loader)
        entities, _ = build_cross_school_entity_index(catalogue_loader, require_complete=True)
        top_partners = summarize_top_partner_universities(catalogue_loader, entities=entities)
        toeic = build_toeic_friendly_dataset(catalogue_loader)
        costs = build_destination_costs_dataset(entities)
        english_taught = build_english_taught_dataset(entities)
        scholarships = build_scholarships_taiwan_dataset()

        all_specs = {**WAVE1_SPECS, **WAVE2_SPECS, **WAVE3_TOOL_SPECS, **WAVE3_DATA_SPECS}
        tool_paths = sorted(p for p, spec in all_specs.items() if spec.kind == "tool")
        data_paths = sorted(p for p, spec in all_specs.items() if spec.kind == "data")

        # 1. /data/taiwan-exchange-overview
        schools_sorted = sorted(
            overview["schools"],
            key=lambda r: (-r["partner_page_count"], -r["country_count"], r["school_id"]),
        )
        top_schools = [
            {
                "school_id": r["school_id"],
                "short_name": r["short_name"],
                "school_name": r["school_name"],
                "sector": r["sector"],
                "partner_page_count": r["partner_page_count"],
                "country_count": r["country_count"],
            }
            for r in schools_sorted[:10]
        ]
        school_counts = {r["short_name"]: int(r["partner_page_count"]) for r in schools_sorted}
        school_country_counts = {r["short_name"]: int(r["country_count"]) for r in schools_sorted}

        # 2. /data/deadlines
        month_counter: Counter[int] = Counter()
        pending_count = 0
        verified_dates: list[dict[str, Any]] = []
        for r in deadlines:
            if r["all_months"]:
                for m in r["all_months"]:
                    month_counter[int(m)] += 1
            else:
                pending_count += 1
            iso = r.get("deadline_iso")
            if iso and len(iso) >= 10:
                m_int, d_int = int(iso[5:7]), int(iso[8:10])
                verified_dates.append({
                    "school_id": r["school_id"],
                    "short_name": r["short_name"],
                    "school_name": r["school_name"],
                    "deadline_iso": iso,
                    "month_day": f"{m_int}/{d_int}",
                    "status_code": r["status_code"],
                    "status_label": r["status_label"],
                    "source_url": r["source_url"],
                })
        status_rank = {"open": 0, "upcoming": 1, "action_required": 2, "needs_confirmation": 3, "closed": 4, "reference_only": 5}
        verified_dates.sort(key=lambda r: (status_rank.get(r["status_code"], 9), r["deadline_iso"], r["school_id"]))
        upcoming_deadlines = [r for r in verified_dates if r["status_code"] in {"open", "upcoming", "action_required"}][:20]

        # 3. /data/destination-costs (include buffer delta & emergency reserve from calculate_exchange_budget)
        cost_rows: list[dict[str, Any]] = []
        for row in costs["rows"]:
            calc = calculate_exchange_budget(country_key=row["slug"])
            sem_twd = int(row["semester_twd"])
            high_twd = int(row["high_fx_twd"])
            cost_rows.append({
                "slug": row["slug"],
                "country_zh": row["country_zh"],
                "months": int(row["months"]),
                "currency": row["currency"],
                "monthly_foreign": int(round(row["monthly_foreign"])),
                "housing_foreign": int(round(row["housing"])),
                "food_foreign": int(round(row["food"])),
                "transport_other_foreign": int(round(row["transport_other"])),
                "monthly_twd": int(row["monthly_twd"]),
                "one_time_twd": int(row["one_time_twd"]),
                "semester_twd": sem_twd,
                "high_fx_twd": high_twd,
                "fx_buffer_delta_twd": int(calc["fx_buffer_delta_twd"]),
                "emergency_reserve_twd": int(calc["emergency_reserve_twd"]),
                "semester_wan_1dp": round(sem_twd / 10_000, 1),
                "semester_wan_int": round(sem_twd / 10_000),
                "high_fx_wan_1dp": round(high_twd / 10_000, 1),
            })
        cost_rows.sort(key=lambda r: r["semester_twd"])

        # 4. /data/language-requirements
        lang_tiers = [
            {
                "test": t["test"],
                "label": t["label"],
                "threshold": t["threshold"],
                "partner_page_hits": int(t["partner_page_hits"]),
                "unique_institutions": int(t["unique_institutions"]),
                "home_school_count": int(t["home_school_count"]),
            }
            for t in lang_survey["tiers"]
        ]

        # 5. /data/scholarships-taiwan
        schol_programs: list[dict[str, Any]] = []
        for item in scholarships["national_and_foreign"]:
            foreign_amts, twd_amts = _extract_amounts_from_text(item.get("funding", ""))
            schol_programs.append({
                "id": item["id"],
                "name": item["name"],
                "category": item["category"],
                "funding": item["funding"],
                "foreign_amounts": foreign_amts,
                "twd_amounts": twd_amts,
            })

        # 6. /data/top-partner-universities
        top_items_brief = [
            {
                "rank": int(it["rank"]),
                "display_title": it["display_title"],
                "country_name_zh": it["country_name_zh"],
                "contracted_count": int(it["contracted_count"]),
                "open_home_count": int(it["open_home_count"]),
            }
            for it in top_partners["items"][:15]
        ]
        top50_contracted_counts = sorted({int(it["contracted_count"]) for it in top_partners["items"]})

        checked_candidates = [
            toeic.get("latest_checked") or "",
            lang_survey.get("latest_checked") or "",
            top_partners.get("latest_checked") or "",
            *(r.get("latest_checked") or "" for r in overview["schools"]),
        ]
        latest_checked = max((d for d in checked_candidates if d), default=datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d"))

        return {
            "schema_version": SCHEMA_VERSION,
            "source": "UniWay 主站資料庫（src/exchange_info）",
            "site_url": site_url.rstrip("/"),
            "checked_date": latest_checked,
            "overview": {
                "path": "/data",
                "university_count": int(overview["university_count"]),
                "public_count": int(overview["public_count"]),
                "private_count": int(overview["private_count"]),
                "total_partner_pages": int(overview["total_partner_pages"]),
                "total_programme_rows": int(overview["total_programme_rows"]),
                "unique_foreign_institutions": int(overview["unique_foreign_institutions"]),
                "cross_school_entities": int(len(entities)),
                "unique_countries": int(overview["unique_countries"]),
                "tool_count": len(tool_paths),
                "data_page_count": len(data_paths),
            },
            "taiwan_exchange_overview": {
                "path": "/data/taiwan-exchange-overview",
                "top_schools": top_schools,
                "school_counts": school_counts,
                "school_country_counts": school_country_counts,
            },
            "deadlines": {
                "path": "/data/deadlines",
                "total_schools": len(deadlines),
                "month_counts": {str(m): int(month_counter.get(m, 0)) for m in range(1, 13)},
                "pending_count": pending_count,
                "upcoming": upcoming_deadlines,
                "verified_dates": verified_dates,
            },
            "toeic_friendly_partners": {
                "path": "/data/toeic-friendly-partners",
                "total_rows": int(toeic["total_rows"]),
                "home_with_toeic_count": int(toeic["home_with_toeic_count"]),
                "unique_foreign_count": int(toeic["unique_foreign_count"]),
                "under_750_count": int(toeic["under_750_count"]),
                "top_countries": toeic["countries"][:12],
                "all_country_counts": {c["name"]: int(c["count"]) for c in toeic["countries"]},
            },
            "english_taught_partners": {
                "path": "/data/english-taught-partners",
                "total_institutions": int(english_taught["total_institutions"]),
                "country_count": int(english_taught["country_count"]),
                "top_countries": english_taught["countries"][:15],
                "all_country_counts": {c["name"]: int(c["count"]) for c in english_taught["countries"]},
            },
            "destination_costs": {
                "path": "/data/destination-costs",
                "fx_date": costs["fx_date"],
                "country_count": int(costs["count"]),
                "min_twd": int(costs["min_twd"]),
                "max_twd": int(costs["max_twd"]),
                "fx_buffer_pct": 10,
                "countries": cost_rows,
            },
            "language_requirements": {
                "path": "/data/language-requirements",
                "total_partner_pages": int(lang_survey["total_partner_pages"]),
                "explicitly_parsed_pages": int(lang_survey["explicitly_parsed_pages"]),
                "tiers": lang_tiers,
            },
            "scholarships_taiwan": {
                "path": "/data/scholarships-taiwan",
                "national_and_foreign_count": len(schol_programs),
                "documented_school_count": int(scholarships["documented_school_count"]),
                "programs": schol_programs,
            },
            "top_partner_universities": {
                "path": "/data/top-partner-universities",
                "total_unique_entities": int(top_partners["total_unique_entities"]),
                "multi_school_entities": int(top_partners["multi_school_entities"]),
                "top_limit": 50,
                "top_items": top_items_brief,
                "all_top50_contracted_counts": top50_contracted_counts,
            },
            "tools": {
                "path": "/tools",
                "tool_count": len(tool_paths),
                "data_page_count": len(data_paths),
                "tool_paths": tool_paths,
                "data_paths": data_paths,
            },
        }


def _write_disk_cache(home: Path, cache_key: str, data: dict[str, Any]) -> None:
    if not home.is_dir():
        return
    disk_path = home / "data_facts_cache.json"
    try:
        tmp = home / ".data_facts_cache.tmp"
        tmp.write_text(
            json.dumps({"cache_key": cache_key, "data": data}, ensure_ascii=False),
            encoding="utf-8",
        )
        tmp.replace(disk_path)
    except OSError:
        pass


def load_data_facts(settings: Settings) -> dict[str, Any]:
    """Load verified /data (8 pages) and /tools summary from the single source of truth.

    Uses an in-memory cache plus an optional disk cache under ``settings.home`` (when that directory
    already exists), both keyed by the main repository's file signature and today's Taipei date.
    """
    src_core = settings.repo_root / "src" / "exchange_info" / "tools_and_data_core.py"
    if not src_core.is_file():
        return {}

    today_iso = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d")
    sig = _repo_data_signature(settings.repo_root, today_iso)
    cache_key = f"{sig}:{settings.site_url.rstrip('/')}"
    disk_path = settings.home / "data_facts_cache.json"

    with _MEMORY_LOCK:
        cached = _MEMORY_CACHE.get(cache_key)
        if cached is not None:
            if settings.home.is_dir() and not disk_path.is_file():
                _write_disk_cache(settings.home, cache_key, cached)
            return cached

    if disk_path.is_file():
        try:
            payload = json.loads(disk_path.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and payload.get("cache_key") == cache_key and isinstance(payload.get("data"), dict):
                with _MEMORY_LOCK:
                    _MEMORY_CACHE[cache_key] = payload["data"]
                return payload["data"]
        except (OSError, json.JSONDecodeError):
            pass

    data = _compute_from_repo(settings.repo_root, settings.site_url)
    if data:
        with _MEMORY_LOCK:
            if len(_MEMORY_CACHE) >= 8:
                _MEMORY_CACHE.clear()
            _MEMORY_CACHE[cache_key] = data
        _write_disk_cache(settings.home, cache_key, data)
    return data


def summarize_data_facts(data_facts: dict[str, Any], site_url: str) -> str:
    """Format the 8 /data pages + /tools verified facts into concise briefing lines."""
    if not data_facts:
        return ""
    base = site_url.rstrip("/")
    ov = data_facts.get("overview") or {}
    tw = data_facts.get("taiwan_exchange_overview") or {}
    dl = data_facts.get("deadlines") or {}
    toeic = data_facts.get("toeic_friendly_partners") or {}
    eng = data_facts.get("english_taught_partners") or {}
    costs = data_facts.get("destination_costs") or {}
    lang = data_facts.get("language_requirements") or {}
    schol = data_facts.get("scholarships_taiwan") or {}
    top = data_facts.get("top_partner_universities") or {}
    tools_info = data_facts.get("tools") or {}

    lines: list[str] = []
    if ov:
        lines.append(
            f"- 總覽（{base}/data）：收錄 {ov.get('university_count', 0)} 所台灣大學"
            f"（公立 {ov.get('public_count', 0)}、私立 {ov.get('private_count', 0)}）、"
            f"去重海外合作校 {ov.get('unique_foreign_institutions', 0):,} 所"
            f"（跨校清單 {ov.get('cross_school_entities', 0):,} 所、合作校頁 {ov.get('total_partner_pages', 0):,} 個）、"
            f"涵蓋 {ov.get('unique_countries', 0)} 個國家／地區。"
        )
    if tw.get("top_schools"):
        top5 = "、".join(f"{s['short_name']} {s['partner_page_count']}" for s in tw["top_schools"][:5])
        lines.append(f"- 全台交換資源總覽（{base}/data/taiwan-exchange-overview）：合作校數前五為 {top5}。")
    if dl:
        mc = dl.get("month_counts") or {}
        hot_months = "、".join(f"{m} 月 {mc[str(m)]} 校" for m in (12, 1, 2, 3) if mc.get(str(m)))
        sample_up = "、".join(f"{r['short_name']} {r['month_day']}" for r in (dl.get("upcoming") or [])[:8])
        extra = f"；近期受理梯次含 {sample_up}" if sample_up else ""
        lines.append(f"- 校內截止日總表（{base}/data/deadlines）：月份分布含 {hot_months}{extra}（均須以各校最新官方公告為準）。")
    if toeic:
        lines.append(
            f"- 多益友善清單（{base}/data/toeic-friendly-partners）：列載 {toeic.get('total_rows', 0):,} 筆 TOEIC 方案、"
            f"涵蓋 {toeic.get('home_with_toeic_count', 0)} 所台灣母校、去重 {toeic.get('unique_foreign_count', 0):,} 所海外大學；"
            f"750 分以內達標 {toeic.get('under_750_count', 0):,} 筆。"
        )
    if eng:
        top_c = "、".join(f"{c['name']} {c['count']}" for c in (eng.get("top_countries") or [])[:5])
        lines.append(
            f"- 英語授課資料庫（{base}/data/english-taught-partners）：非英語系 {eng.get('country_count', 0)} 國共 "
            f"{eng.get('total_institutions', 0):,} 所海外大學（含 {top_c}）。"
        )
    if costs.get("countries"):
        c_list = "、".join(
            f"{c['country_zh']} NT${c['semester_twd']:,}（約 {c['semester_wan_1dp']:.1f} 萬）"
            for c in costs["countries"]
        )
        lines.append(
            f"- {costs.get('country_count', 0)} 國一學期基準支出（{base}/data/destination-costs，匯率參考日 {costs.get('fx_date', '')}，含 +10% 匯差試算）：{c_list}。"
        )
    if lang.get("tiers"):
        key_labels = {"IELTS 6.0", "IELTS 6.5", "TOEFL iBT 79–80 分", "TOEFL iBT 88–90 分", "TOEIC 550 分", "TOEIC 750 分", "TOEIC 800 分", "TOEIC 860 分（金色證書）", "JLPT N2"}
        picked = [
            f"{t['label']} 達標 {t['partner_page_hits']:,} 頁（{t['unique_institutions']:,} 外校）"
            for t in lang["tiers"]
            if t["label"] in key_labels
        ]
        lines.append(f"- 語言門檻分數段（{base}/data/language-requirements）：{'；'.join(picked)}。")
    if schol:
        amt_notes = []
        for p in schol.get("programs") or []:
            for amt in p.get("foreign_amounts") or []:
                unit = "日圓" if amt["currency"] == "JPY" else amt["currency"]
                wan_txt = f"（{amt['amount'] // 10_000} 萬{unit}）" if amt["amount"] % 10_000 == 0 else ""
                amt_notes.append(f"{p['name']}：{amt['amount']:,} {unit}{wan_txt}")
        detail = "；".join(amt_notes) if amt_notes else f"收錄 {schol.get('national_and_foreign_count', 0)} 項全國／外國政府獎助"
        lines.append(f"- 台灣交換獎學金總表（{base}/data/scholarships-taiwan）：{detail}。")
    if top:
        leaders = "、".join(
            f"{it['display_title'].split('（')[0]} {it['contracted_count']} 校"
            for it in (top.get("top_items") or [])[:4]
        )
        lines.append(
            f"- 締約海外名校 Top {top.get('top_limit', 50)}（{base}/data/top-partner-universities）："
            f"2 校以上共同締約 {top.get('multi_school_entities', 0):,} 所；前段含 {leaders}。"
        )
    if tools_info:
        lines.append(
            f"- 免費工具箱（{base}/tools）：共 {tools_info.get('tool_count', 0)} 款免登入工具、"
            f"{tools_info.get('data_page_count', 0)} 頁年度公開數據。"
        )
    return "\n".join(lines)


@dataclass(frozen=True)
class VerifiedNumberIndex:
    """Structured whitelist of verified numbers derived strictly from BrandFacts + data_facts."""

    has_data_facts: bool
    university_count: int
    partner_count_max: int
    public_count: int | None = None
    private_count: int | None = None
    tool_count: int | None = None
    data_page_count: int | None = None
    school_and_stat_counts: frozenset[int] = field(default_factory=frozenset)
    taiwan_school_counts: frozenset[int] = field(default_factory=frozenset)
    foreign_school_counts: frozenset[int] = field(default_factory=frozenset)
    country_counts: frozenset[int] = field(default_factory=frozenset)
    month_deadline_counts: dict[int, int] = field(default_factory=dict)
    twd_amounts: frozenset[int] = field(default_factory=frozenset)
    twd_wan_values: frozenset[Decimal] = field(default_factory=frozenset)
    foreign_currency_amounts: dict[str, frozenset[int]] = field(default_factory=dict)
    fx_dates: frozenset[str] = field(default_factory=frozenset)
    deadline_isos: frozenset[str] = field(default_factory=frozenset)
    deadline_month_days: frozenset[tuple[int, int]] = field(default_factory=frozenset)
    all_verified_integers: frozenset[int] = field(default_factory=frozenset)


def _add_int(target: set[int], value: Any) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, int):
        target.add(value)
    elif isinstance(value, float) and value.is_integer():
        target.add(int(value))


def build_verified_index(
    university_count: int,
    partner_count: int,
    data_facts: dict[str, Any] | None,
) -> VerifiedNumberIndex:
    """Build exact numeric whitelists from BrandFacts and its synced /data snapshot."""
    if not data_facts:
        return VerifiedNumberIndex(
            has_data_facts=False,
            university_count=university_count,
            partner_count_max=partner_count,
        )

    ov = data_facts.get("overview") or {}
    tw = data_facts.get("taiwan_exchange_overview") or {}
    dl = data_facts.get("deadlines") or {}
    toeic = data_facts.get("toeic_friendly_partners") or {}
    eng = data_facts.get("english_taught_partners") or {}
    costs = data_facts.get("destination_costs") or {}
    lang = data_facts.get("language_requirements") or {}
    schol = data_facts.get("scholarships_taiwan") or {}
    top = data_facts.get("top_partner_universities") or {}
    tools_info = data_facts.get("tools") or {}

    school_stats: set[int] = {university_count, partner_count}
    taiwan_schools: set[int] = {university_count}
    foreign_counts: set[int] = set()
    country_counts: set[int] = set()
    twd_amounts: set[int] = set()
    twd_wan: set[Decimal] = set()
    foreign_cur_map: dict[str, set[int]] = {}
    fx_dates: set[str] = set()
    deadline_isos: set[str] = set()
    deadline_mds: set[tuple[int, int]] = set()
    month_counts: dict[int, int] = {}

    for key in ("university_count", "public_count", "private_count"):
        _add_int(school_stats, ov.get(key))
        _add_int(taiwan_schools, ov.get(key))
    for key in ("total_partner_pages", "total_programme_rows"):
        _add_int(school_stats, ov.get(key))
    for key in ("unique_foreign_institutions", "cross_school_entities", "total_partner_pages", "total_programme_rows"):
        _add_int(school_stats, ov.get(key))
        _add_int(foreign_counts, ov.get(key))
    _add_int(country_counts, ov.get("unique_countries"))

    # /data/taiwan-exchange-overview (all supported home universities)
    for cnt in (tw.get("school_counts") or {}).values():
        _add_int(school_stats, cnt)
        _add_int(foreign_counts, cnt)
    for cnt in (tw.get("school_country_counts") or {}).values():
        _add_int(country_counts, cnt)

    # /data/deadlines
    _add_int(school_stats, dl.get("total_schools"))
    _add_int(taiwan_schools, dl.get("total_schools"))
    _add_int(school_stats, dl.get("pending_count"))
    _add_int(taiwan_schools, dl.get("pending_count"))
    for m_str, cnt in (dl.get("month_counts") or {}).items():
        try:
            m_int = int(m_str)
            c_int = int(cnt)
        except (TypeError, ValueError):
            continue
        month_counts[m_int] = c_int
        school_stats.add(c_int)
        taiwan_schools.add(c_int)
    for row in dl.get("verified_dates") or []:
        iso = str(row.get("deadline_iso") or "")
        if len(iso) >= 10:
            deadline_isos.add(iso[:10])
            try:
                deadline_mds.add((int(iso[5:7]), int(iso[8:10])))
            except ValueError:
                pass

    # /data/toeic-friendly-partners
    for key in ("total_rows", "home_with_toeic_count", "unique_foreign_count", "under_750_count"):
        _add_int(school_stats, toeic.get(key))
    _add_int(taiwan_schools, toeic.get("home_with_toeic_count"))
    for key in ("unique_foreign_count", "total_rows"):
        _add_int(foreign_counts, toeic.get(key))
    for cnt in (toeic.get("all_country_counts") or {}).values():
        _add_int(school_stats, cnt)
        _add_int(foreign_counts, cnt)
    if toeic.get("all_country_counts"):
        country_counts.add(len(toeic["all_country_counts"]))

    # /data/english-taught-partners
    _add_int(school_stats, eng.get("total_institutions"))
    _add_int(foreign_counts, eng.get("total_institutions"))
    _add_int(country_counts, eng.get("country_count"))
    for cnt in (eng.get("all_country_counts") or {}).values():
        _add_int(school_stats, cnt)
        _add_int(foreign_counts, cnt)

    # /data/destination-costs
    if costs.get("fx_date"):
        fx_dates.add(str(costs["fx_date"]))
    _add_int(country_counts, costs.get("country_count"))
    for key in ("min_twd", "max_twd"):
        _add_int(twd_amounts, costs.get(key))
    for c in costs.get("countries") or []:
        for key in ("monthly_twd", "one_time_twd", "semester_twd", "high_fx_twd", "fx_buffer_delta_twd", "emergency_reserve_twd"):
            val = c.get(key)
            _add_int(twd_amounts, val)
        for key in ("semester_twd", "high_fx_twd"):
            val = c.get(key)
            if isinstance(val, int) and val > 0:
                # Exact 1-decimal rounded 萬 (e.g. 261,032 -> 26.1) and nearest integer 萬 (e.g. 138,097 -> 14, 177,601 -> 18)
                twd_wan.add(Decimal(f"{round(val / 10_000, 1):.1f}"))
                twd_wan.add(Decimal(str(round(val / 10_000))))
        cur = str(c.get("currency") or "").upper()
        if cur:
            bucket = foreign_cur_map.setdefault(cur, set())
            for key in ("monthly_foreign", "housing_foreign", "food_foreign", "transport_other_foreign"):
                _add_int(bucket, c.get(key))

    # /data/language-requirements
    _add_int(school_stats, lang.get("total_partner_pages"))
    _add_int(school_stats, lang.get("explicitly_parsed_pages"))
    for tier in lang.get("tiers") or []:
        for key in ("partner_page_hits", "unique_institutions"):
            _add_int(school_stats, tier.get(key))
        _add_int(foreign_counts, tier.get("unique_institutions"))

    # /data/scholarships-taiwan
    _add_int(school_stats, schol.get("national_and_foreign_count"))
    _add_int(school_stats, schol.get("documented_school_count"))
    _add_int(taiwan_schools, schol.get("documented_school_count"))
    for prog in schol.get("programs") or []:
        for amt in prog.get("twd_amounts") or []:
            _add_int(twd_amounts, amt)
            if isinstance(amt, int) and amt >= 10_000:
                twd_wan.add(Decimal(f"{round(amt / 10_000, 1):.1f}"))
                twd_wan.add(Decimal(str(round(amt / 10_000))))
        for item in prog.get("foreign_amounts") or []:
            cur = str(item.get("currency") or "").upper()
            val = item.get("amount")
            if cur and isinstance(val, int) and val > 0:
                foreign_cur_map.setdefault(cur, set()).add(val)

    # /data/top-partner-universities
    for key in ("total_unique_entities", "multi_school_entities", "top_limit"):
        _add_int(school_stats, top.get(key))
        _add_int(foreign_counts, top.get(key))
    for cnt in top.get("all_top50_contracted_counts") or []:
        _add_int(school_stats, cnt)
        _add_int(taiwan_schools, cnt)
    for it in top.get("top_items") or []:
        _add_int(school_stats, it.get("contracted_count"))
        _add_int(taiwan_schools, it.get("contracted_count"))
        _add_int(school_stats, it.get("open_home_count"))
        _add_int(taiwan_schools, it.get("open_home_count"))

    all_ints = set(school_stats) | set(country_counts) | set(twd_amounts)
    for bucket in foreign_cur_map.values():
        all_ints |= bucket

    partner_max = max(
        partner_count,
        int(ov.get("total_partner_pages") or 0),
        int(ov.get("total_programme_rows") or 0),
    )

    return VerifiedNumberIndex(
        has_data_facts=True,
        university_count=university_count,
        partner_count_max=partner_max,
        public_count=int(ov["public_count"]) if ov.get("public_count") is not None else None,
        private_count=int(ov["private_count"]) if ov.get("private_count") is not None else None,
        tool_count=int(tools_info["tool_count"]) if tools_info.get("tool_count") is not None else (
            int(ov["tool_count"]) if ov.get("tool_count") is not None else None
        ),
        data_page_count=int(tools_info["data_page_count"]) if tools_info.get("data_page_count") is not None else (
            int(ov["data_page_count"]) if ov.get("data_page_count") is not None else None
        ),
        school_and_stat_counts=frozenset(school_stats),
        taiwan_school_counts=frozenset(taiwan_schools),
        foreign_school_counts=frozenset(foreign_counts),
        country_counts=frozenset(country_counts),
        month_deadline_counts=month_counts,
        twd_amounts=frozenset(twd_amounts),
        twd_wan_values=frozenset(twd_wan),
        foreign_currency_amounts={k: frozenset(v) for k, v in foreign_cur_map.items()},
        fx_dates=frozenset(fx_dates),
        deadline_isos=frozenset(deadline_isos),
        deadline_month_days=frozenset(deadline_mds),
        all_verified_integers=frozenset(all_ints),
    )
