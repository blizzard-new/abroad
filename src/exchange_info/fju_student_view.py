from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .models import (
    ApplicationPeriodStatus,
    ExchangeInfo,
    PartnerUniversity,
    ProcessedPage,
    StudentDashboard,
)
from .student_view import _application_period_status

FJU_OFFICIAL_DATA_DIR = Path(__file__).resolve().parent / "official_data" / "fju"
FJU_PROCESS_URL = "https://iscoie.fju.edu.tw/generalServices.jsp?labelID=39"
FJU_PARTNER_LIST_URL = "https://iscoie.fju.edu.tw/generalServices.jsp?labelID=40"


from functools import lru_cache
from .storage import file_signature


def _payload(filename: str):
    return json.loads((FJU_OFFICIAL_DATA_DIR / filename).read_text(encoding="utf-8"))


@lru_cache(maxsize=2)
def _cached_fju_partners(path: Path, sig: tuple[int, int] | None) -> tuple[PartnerUniversity, ...]:
    with path.open(encoding="utf-8") as handle:
        return tuple(PartnerUniversity.model_validate_json(line) for line in handle if line.strip())


def fetch_fju_partner_universities() -> list[PartnerUniversity]:
    path = FJU_OFFICIAL_DATA_DIR / "partners.jsonl"
    return list(_cached_fju_partners(path, file_signature(path)))


@lru_cache(maxsize=2)
def _cached_fju_dashboard_shell(path: Path, sig: tuple[int, int] | None) -> StudentDashboard:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["partner_universities"] = []
    return StudentDashboard.model_validate(raw)


from .fju_dec17_updates import (
    DEC17_CHECKED_AT,
    JP_FINAL_1214_URL,
    NONJP_FINAL_1210_URL,
    fju_dec17_processed_pages,
    fju_dec17_program_overview_item,
    fju_dec17_sources,
)


def build_fju_student_dashboard(
    *,
    partner_universities: list[PartnerUniversity] | None = None,
    reference_time: datetime | None = None,
) -> StudentDashboard:
    path = FJU_OFFICIAL_DATA_DIR / "student_dashboard.json"
    dashboard = _cached_fju_dashboard_shell(path, file_signature(path))
    now = reference_time or datetime.now(timezone.utc)
    periods = []
    for period in dashboard.application_periods:
        if period.deadline_at is None:
            periods.append(period)
            continue
        opens_at = period.opens_at
        if opens_at is None and period.academic_year == "116" and "校內收件" in (period.application_round or ""):
            opens_at = datetime.fromisoformat("2026-11-01T00:00:00+08:00")
        if opens_at is not None:
            status = _application_period_status(now, opens_at=opens_at, deadline_at=period.deadline_at)
        else:
            status = (
                ApplicationPeriodStatus.CLOSED
                if now > period.deadline_at
                else ApplicationPeriodStatus.ACTION_REQUIRED
            )
        updated_details = list(period.details)
        updated_note = period.status_note or "依輔大國際學生中心公告之甄選時程；正式送件與開放日期以當期最新公告為準。"
        if period.academic_year == "116" and "校內收件" in (period.application_round or ""):
            updated_details.append(
                "2026/12/17 查核：newsID=1062 已於 2026/12/14 更新日語組確認名額表（file=1385，30 列／26 校確認 53 名）與 2026/12/10 更新非日語組名額表（file=1386，143 項／103 項確認 290 名、7 項自費生不限、33 項待確認）。"
            )
            updated_note = "2026/12/17 查核：受理中（2026/11/01–12/24 16:30，線上系統限校內網路）；已更新 12/14 日語組（file=1385）與 12/10 非日語組（file=1386）名額表。"
        periods.append(
            period.model_copy(
                update={
                    "opens_at": opens_at,
                    "status": status,
                    "status_note": updated_note,
                    "details": updated_details,
                    "reminder_eligible": False if status == ApplicationPeriodStatus.CLOSED else period.reminder_eligible,
                    "checked_at": DEC17_CHECKED_AT if period.academic_year == "116" else period.checked_at,
                }
            )
        )
    overview = [fju_dec17_program_overview_item(), *dashboard.program_overview]
    existing_urls = {s.source_url for s in dashboard.sources}
    extra_sources = [s for s in fju_dec17_sources() if s.source_url not in existing_urls]
    return dashboard.model_copy(
        update={
            "last_checked": DEC17_CHECKED_AT,
            "application_periods": periods,
            "program_overview": overview,
            "sources": [*extra_sources, *dashboard.sources],
            "partner_universities": (
                list(partner_universities)
                if partner_universities is not None
                else fetch_fju_partner_universities()
            ),
        }
    )


@lru_cache(maxsize=2)
def _cached_fju_exchange_info(path: Path, sig: tuple[int, int] | None) -> ExchangeInfo:
    return ExchangeInfo.model_validate(json.loads(path.read_text(encoding="utf-8")))


def fju_exchange_info(partners: list[PartnerUniversity] | None = None) -> ExchangeInfo:
    path = FJU_OFFICIAL_DATA_DIR / "exchange_info.json"
    info = _cached_fju_exchange_info(path, file_signature(path))
    resolved = partners if partners is not None else fetch_fju_partner_universities()
    extra_urls = [u for u in (JP_FINAL_1214_URL, NONJP_FINAL_1210_URL) if u not in info.source_urls]
    extra_period = (
        "2026/12/17 查核：116-1（2027秋季班）受理至 2026/12/24 16:30；已更新 12/14 日語組確認名額表（file=1385）與 12/10 非日語組名額表（file=1386，143 項）。"
    )
    periods = list(info.application_period)
    if extra_period not in periods:
        periods.insert(0, extra_period)
    return info.model_copy(
        update={
            "last_checked": DEC17_CHECKED_AT,
            "application_period": periods,
            "source_urls": [*extra_urls, *info.source_urls],
            "partner_universities": [p.school_name for p in resolved],
        }
    )


@lru_cache(maxsize=2)
def _cached_fju_pages(path: Path, sig: tuple[int, int] | None) -> tuple[ProcessedPage, ...]:
    with path.open(encoding="utf-8") as handle:
        return tuple(ProcessedPage.model_validate_json(line) for line in handle if line.strip())


def fju_processed_pages() -> list[ProcessedPage]:
    path = FJU_OFFICIAL_DATA_DIR / "pages.jsonl"
    return [*fju_dec17_processed_pages(), *_cached_fju_pages(path, file_signature(path))]


def fju_school_location(partner: PartnerUniversity, fallback, data_dir: Path | None = None):
    if data_dir is not None:
        from .university_locations import local_location_override

        operator = local_location_override(data_dir, partner.school_name, partner.country)
        if operator is not None:
            return operator
    if partner.location is not None and partner.location.geocode_status == "verified":
        return partner.location
    return fallback

