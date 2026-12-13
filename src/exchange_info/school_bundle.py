"""Read a reviewed home-school bundle without contacting the schools at request time."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import lru_cache
import json
from pathlib import Path
from typing import TypeVar
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from .models import (
    ApplicationPeriodDateStatus,
    ApplicationPeriodItem,
    ApplicationPeriodStatus,
    ExchangeInfo,
    PartnerUniversity,
    ProcessedPage,
    StudentDashboard,
    UniversityApplicationWorkflow,
)
from .storage import file_signature
from .university_locations import local_location_override
from .university_registry import CATALOG_UNIVERSITIES, UniversityProfile

_T = TypeVar("_T", bound=BaseModel)
_TAIPEI = ZoneInfo("Asia/Taipei")
_ROOT = Path(__file__).parent / "official_data"
HOME_NAMES = frozenset(home.school_name for home in CATALOG_UNIVERSITIES)


@lru_cache(maxsize=64)
def _rows(path: Path, signature: tuple | None, model: type[_T]) -> tuple[_T, ...]:
    with path.open(encoding="utf-8") as stream:
        return tuple(model.model_validate_json(line) for line in stream if line.strip())


@lru_cache(maxsize=64)
def _payload(path: Path, signature: tuple | None) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=24)
def _dashboard(path: Path, signature: tuple | None) -> StudentDashboard:
    return StudentDashboard.model_validate(_payload(path, signature))


def _local_time(at: datetime | None) -> datetime:
    if at is None:
        return datetime.now(_TAIPEI)
    if at.utcoffset() is None:
        raise ValueError("reference_time must include a timezone")
    return at.astimezone(_TAIPEI)


def _as_of(item: ApplicationPeriodItem, window: dict, now: datetime) -> ApplicationPeriodItem:
    """Date-only announcements can change labels, but never create timed reminders."""
    if not window:
        return item
    start = window.get("first_day")
    end = window.get("last_day")
    if (
        (not start and not item.opens_at and item.status == ApplicationPeriodStatus.CLOSED)
        or (item.deadline_at and now > item.deadline_at)
        or (end and now.date() > date.fromisoformat(end))
    ):
        status = ApplicationPeriodStatus.CLOSED
    elif (item.opens_at and now < item.opens_at) or (start and now.date() < date.fromisoformat(start)):
        status = ApplicationPeriodStatus.UPCOMING
    elif window.get("confirmed") and (item.deadline_at or end):
        status = ApplicationPeriodStatus.OPEN
    else:
        status = ApplicationPeriodStatus.NEEDS_CONFIRMATION
    active = status in {ApplicationPeriodStatus.OPEN, ApplicationPeriodStatus.UPCOMING}
    return item.model_copy(update={
        "status": status,
        "status_note": window.get(status.value, item.status_note),
        "reminder_eligible": (
            active
            and item.date_status == ApplicationPeriodDateStatus.VERIFIED_EXACT
            and window.get("reminders", False)
        ),
    })


class SchoolBundle:
    def __init__(self, home: UniversityProfile):
        self.home = home
        self.directory = _ROOT / home.id

    def payload(self, filename: str) -> dict:
        path = self.directory / filename
        return _payload(path, file_signature(path))

    def _periods(self, at: datetime) -> list[ApplicationPeriodItem]:
        path = self.directory / "student_dashboard.json"
        periods = _dashboard(path, file_signature(path)).application_periods
        windows = self.payload("home_rules.json")["windows"]
        return [_as_of(item, windows.get(item.application_round, {}), at) for item in periods]

    def cache_boundary(self, reference_time: datetime | None = None) -> tuple[tuple, int | None]:
        """Expire HTTP and application caches when a home deadline passes."""
        now = _local_time(reference_time)
        periods = self._periods(now)
        edges = [value for item in periods for value in (item.opens_at, item.deadline_at) if value]
        for window in self.payload("home_rules.json")["windows"].values():
            for key, days in (("first_day", 0), ("last_day", 1)):
                if window.get(key):
                    day = date.fromisoformat(window[key]) + timedelta(days=days)
                    edges.append(datetime.combine(day, time.min, _TAIPEI))
        ttl = min((int((edge - now).total_seconds()) for edge in edges if edge >= now), default=None)
        key = tuple(item.status for item in periods) + tuple(
            file_signature(self.directory / name)
            for name in ("partners.jsonl", "student_dashboard.json", "home_rules.json")
        )
        return key, ttl

    def partners(self, reference_time: datetime | None = None) -> list[PartnerUniversity]:
        path = self.directory / "partners.jsonl"
        rows = _rows(path, file_signature(path), PartnerUniversity)
        periods = {
            item.application_round: item for item in self._periods(_local_time(reference_time))
            if item.scope == "home_application"
        }
        result = []
        for row in rows:
            # Only explicitly listed seats can follow a campus-wide application window.
            # Historical offers, agreements and pending rosters never inherit "open".
            key = row.reference_data.get("confirmed_round")
            if not key or key not in periods:
                result.append(row)
                continue
            status = periods[key].status.value
            availability = "needs_confirmation" if status == "upcoming" else status
            if availability == row.availability_status and status == row.application_window_status:
                result.append(row)
                continue
            notes = [
                row.reference_data.get("safety_note")
                if row.reference_data.get("safety_level") in {"3", "4"} else None,
                periods[key].status_note, row.reference_data.get("qualification_note"),
            ]
            result.append(row.model_copy(update={
                "application_window_status": status,
                "availability_status": availability,
                "availability_note": " ".join(filter(None, notes)),
            }))
        return result

    def dashboard(
        self,
        *,
        partner_universities: list[PartnerUniversity] | None = None,
        reference_time: datetime | None = None,
    ) -> StudentDashboard:
        path = self.directory / "student_dashboard.json"
        shell = _dashboard(path, file_signature(path))
        now = _local_time(reference_time)
        partners = self.partners(now) if partner_universities is None else list(partner_universities)
        return shell.model_copy(update={
            "partner_universities": partners,
            "application_periods": self._periods(now),
        })

    def exchange_info(self, partners: list[PartnerUniversity] | None = None) -> ExchangeInfo:
        rows = self.partners() if partners is None else partners
        return ExchangeInfo.model_validate({
            **self.payload("exchange_info.json"),
            "partner_universities": [row.school_name for row in rows],
        })

    def pages(self) -> list[ProcessedPage]:
        path = self.directory / "pages.jsonl"
        return list(_rows(path, file_signature(path), ProcessedPage))


BUNDLES = {home.id: SchoolBundle(home) for home in CATALOG_UNIVERSITIES}


def current_reminders(
    workflow: UniversityApplicationWorkflow, reference_time: datetime | None = None,
) -> UniversityApplicationWorkflow:
    """Keep the cited deadline for review and never schedule a past submission."""
    now = _local_time(reference_time)
    steps = list(workflow.steps)
    changed = False
    for i, step in enumerate(steps):
        if step.deadline_reminder_eligible and step.deadline_at and now > step.deadline_at:
            steps[i] = step.model_copy(update={"deadline_reminder_eligible": False})
            changed = True
    return workflow.model_copy(update={"steps": steps}) if changed else workflow


def school_location(partner: PartnerUniversity, fallback, data_dir: Path | None = None):
    if data_dir is not None:
        override = local_location_override(data_dir, partner.school_name, partner.country)
        if override is not None:
            return override
    # A same-name legacy entry can refer to another institution or campus.
    return partner.location if partner.location is not None else fallback


def attach_images(dashboard: StudentDashboard, base_url: str) -> StudentDashboard:
    partners = [
        row.model_copy(update={"image_url": base_url.rstrip("/") + row.image_url})
        if row.image_url and row.image_url.startswith("/static/assets/") else row
        for row in dashboard.partner_universities
    ]
    return dashboard.model_copy(update={"partner_universities": partners})
