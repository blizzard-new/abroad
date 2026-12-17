"""Verified 2026-12-17 NTU 116-1 finalized 292-school roster, Stage 2 selection, and scholarship awards.

Covers verified official National Taiwan University (國立臺灣大學) updates observed on 2026-12-17:
- `https://oia.ntu.edu.tw/outgoing/school.list/semester/1`: 48 countries, 292 schools
  (up from 289: added sn/1309 Khalifa University, sn/1310 American University of Sharjah [coming soon],
  sn/1312 New Uzbekistan University), 963 contract slots, 517.5 selection quotas, 991 selection persons
  (249 positive-quota schools, 42 zero-quota schools, 1 coming-soon blank, 291 marked updated).
- Stage 2 Vacancy Preference Selection OPEN 2026-12-17 16:00 to 2026-12-21 16:00 (results 12/24 16:00,
  check-in due 12/29 16:00) via `https://oiasystem.ntu.edu.tw/OutboundExchange/school.exam.group/remain/id/MapR7e6Jtahd/all/1`.
- New December 2026 Hope Voyage Scholarship (希望出航) 116-1 university-level awardees PDF published.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from .models import (
    ExchangeInfo,
    PageCategory,
    PartnerUniversity,
    ProcessedPage,
    SourceReference,
    StudentDashboard,
    StudentInfoItem,
)

ROOT = Path(__file__).resolve().parents[2]
UPDATE_JSON_PATH = ROOT / "sources" / "ntu" / "2026-12-17-official-update.json"
DEC17_CHECKED_AT = datetime(2026, 12, 17, 2, 0, tzinfo=timezone.utc)

LIST_SEM1_URL = "https://oia.ntu.edu.tw/outgoing/school.list/semester/1"
STAGE2_REMAIN_URL = (
    "https://oiasystem.ntu.edu.tw/OutboundExchange/school.exam.group/remain/id/MapR7e6Jtahd/all/1"
)
STAGE1_LIST_URL = (
    "https://oiasystem.ntu.edu.tw/OutboundExchange/school.exam.group/list/id/MapR7e6Jtahd"
)
LOGIN_URL = "https://oiasystem.ntu.edu.tw/OutboundExchange/student/login/id/MapR7e6Jtahd"
TIMELINE_URL = (
    "https://studyabroad.ntu.edu.tw/exchange-student/how-to-apply/sem1-20272028ay-selection-timeline/"
)
SCHOLARSHIP_WINNERS_116_1_URL = (
    "https://studyabroad.ntu.edu.tw/wp-content/uploads/2026/12/"
    "116-1臺大希望出航交換學生獎學金_獲獎名單.pdf"
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_ntu_dec17_update(update_json_path: Path = UPDATE_JSON_PATH) -> dict[str, Any]:
    payload = json.loads(update_json_path.read_text(encoding="utf-8"))
    if payload.get("school_id") != "ntu" or payload.get("checked_date") != "2026-12-17":
        raise ValueError("Invalid NTU 2026-12-17 update payload metadata")
    counts = payload.get("counts") or {}
    if counts.get("partners_total") != 292 or counts.get("positive_quota_schools") != 249:
        raise ValueError("Unexpected NTU 2026-12-17 finalized semester/1 school counts")
    if counts.get("zero_quota_schools") != 42 or counts.get("blank_quota_schools") != 1:
        raise ValueError("Unexpected NTU 2026-12-17 zero/blank quota counts")
    return payload


def validate_ntu_dec17_snapshot(update_json_path: Path = UPDATE_JSON_PATH) -> dict[str, Any]:
    payload = load_ntu_dec17_update(update_json_path)
    for source_id, entry in payload.get("source_manifest", {}).items():
        local_file = ROOT / entry["local_file"]
        if not local_file.is_file():
            raise ValueError(f"Missing archived NTU 2026-12-17 source for {source_id}: {local_file}")
        raw = local_file.read_bytes()
        if _sha256_bytes(raw) != entry["sha256"]:
            raise ValueError(f"SHA256 mismatch for archived NTU 2026-12-17 source {source_id}")
    return payload


def _runtime_counts() -> dict[str, Any]:
    if UPDATE_JSON_PATH.is_file():
        return load_ntu_dec17_update(UPDATE_JSON_PATH)["counts"]
    return {
        "countries": 48,
        "partners_total": 292,
        "positive_quota_schools": 249,
        "zero_quota_schools": 42,
        "blank_quota_schools": 1,
        "marked_updated_schools": 291,
        "contract_quota_total": 963,
        "selection_quota_total": 517.5,
        "selection_persons_total": 991,
        "stage2_remaining_program_codes": 92,
    }


def _dec17_summary_note(counts: dict[str, Any]) -> str:
    return (
        f"2026/12/17 查核更新：116-1（2027/2028）交換學校一覽表（{LIST_SEM1_URL} ）已全面定案，"
        f"共 {counts['countries']} 個國家、{counts['partners_total']} 所學校（較原 289 校新增 3 校："
        f"阿聯哈里發大學 sn/1309 [1名/2人次]、阿聯沙迦美國大學 sn/1310 [coming soon]、烏茲別克新烏茲別克大學 sn/1312 [3名/6人次]），"
        f"合計 {counts['contract_quota_total']} 合約名額、{counts['selection_quota_total']} 甄選名額、{counts['selection_persons_total']} 甄選人次"
        f"（{counts['positive_quota_schools']} 校有名額、{counts['zero_quota_schools']} 校 0 名、{counts['blank_quota_schools']} 校 coming soon，{counts['marked_updated_schools']} 校標示 updated）。"
        f"第一階段分發與報到（12/15 16:00）已結束；第二階段志願選填於 2026/12/17 16:00–12/21 16:00 開放（{counts['stage2_remaining_program_codes']} 組志願代碼，{STAGE2_REMAIN_URL} ），"
        f"第二階段錄取公布 12/24 16:00、報到至 12/29 16:00；116-2 尚未公告（semester/2 仍為 115-2 參考）。"
    )


def apply_ntu_dec17_dashboard_overlay(dashboard: StudentDashboard) -> StudentDashboard:
    counts = _runtime_counts()
    note = _dec17_summary_note(counts)
    periods = []
    for p in dashboard.application_periods:
        details = list(p.details)
        if p.title == "第二階段志願選填":
            s2_line = (
                f"2026/12/17 查核：第二階段志願選填自 2026/12/17 16:00 開放至 12/21 16:00 止；"
                f"開放學校一覽表（共 {counts['stage2_remaining_program_codes']} 組志願代碼）：{STAGE2_REMAIN_URL} ；"
                f"甄選系統登入：{LOGIN_URL} 。"
            )
            if s2_line not in details:
                details.append(s2_line)
        elif p.title == "第二階段錄取報到":
            s2r_line = f"2026/12/17 查核：第二階段錄取學校於 2026/12/24 16:00 公布，報到至 12/29 16:00 止（系統：{LOGIN_URL} ）。"
            if s2r_line not in details:
                details.append(s2r_line)
        periods.append(p.model_copy(update={"details": details, "checked_at": DEC17_CHECKED_AT}))

    overview = list(dashboard.program_overview)
    if overview:
        first_details = list(overview[0].details)
        if note not in first_details:
            first_details.append(note)
        overview[0] = overview[0].model_copy(update={"details": first_details})

    sch_title = "116-1 臺大希望出航交換學生獎學金校級獲獎名單（2026/12 公告）"
    scholarships = list(dashboard.scholarship_info)
    if not any(x.title == sch_title for x in scholarships):
        scholarships.append(
            StudentInfoItem(
                title=sch_title,
                details=[
                    f"臺大國際處已於 2026 年 12 月公布「116 學年度第 1 學期國立臺灣大學希望出航交換學生獎學金」校級交換學生獲獎名單（4 頁 PDF，含重點推動交換學校及一般組）：{SCHOLARSHIP_WINNERS_116_1_URL} 。",
                    "116-1 校級獎學金申請已於 2026/11/09 隨甄選報名截止（經濟不利學生佐證文件至 2026/12/02）；下一梯次須待 116-2 公告。",
                ],
                source=SourceReference(
                    title="116-1 臺大希望出航交換學生獎學金校級獲獎名單 PDF（2026/12）",
                    source_url=SCHOLARSHIP_WINNERS_116_1_URL,
                    category=PageCategory.SCHOLARSHIP,
                    summary="2026/12 公布之 116-1 校級希望出航交換學生獎學金獲獎名單。",
                ),
            )
        )

    sources = list(dashboard.sources)
    existing_urls = {s.source_url for s in sources}
    for title, url, cat in (
        ("臺大 116-1 交換學校一覽表（2026-12-17 定案 292 校）", LIST_SEM1_URL, PageCategory.PARTNER_SCHOOL),
        ("116-1 第二階段志願選填開放學校一覽表", STAGE2_REMAIN_URL, PageCategory.EXCHANGE_APPLICATION),
        ("116-1 臺大希望出航交換學生獎學金校級獲獎名單（2026/12）", SCHOLARSHIP_WINNERS_116_1_URL, PageCategory.SCHOLARSHIP),
    ):
        if url not in existing_urls:
            sources.append(SourceReference(title=title, source_url=url, category=cat))

    return dashboard.model_copy(
        update={
            "last_checked": DEC17_CHECKED_AT,
            "application_periods": periods,
            "program_overview": overview,
            "scholarship_info": scholarships,
            "sources": sources,
        }
    )


def apply_ntu_dec17_exchange_info_overlay(info: ExchangeInfo) -> ExchangeInfo:
    s2_ap = (
        f"2026/12/17 查核：116-1 正式名額定案（292 校／249 校有名額／517.5 名額／991 人次；新增哈里發大學、沙迦美國大學、新烏茲別克大學）；"
        f"第二階段志願選填 2026/12/17 16:00–12/21 16:00 開放（{STAGE2_REMAIN_URL} ），錄取公布 12/24 16:00、報到至 12/29 16:00；116-2 尚未公告。"
    )
    sch_ei = f"116-1 國立臺灣大學希望出航交換學生獎學金校級獲獎名單已於 2026/12 公布：{SCHOLARSHIP_WINNERS_116_1_URL}"
    periods = list(info.application_period)
    if s2_ap not in periods:
        periods.append(s2_ap)
    scholarships = list(info.scholarship_info)
    if sch_ei not in scholarships:
        scholarships.append(sch_ei)
    urls = list(info.source_urls)
    for u in (LIST_SEM1_URL, STAGE2_REMAIN_URL, SCHOLARSHIP_WINNERS_116_1_URL):
        if u not in urls:
            urls.append(u)
    return info.model_copy(
        update={
            "last_checked": DEC17_CHECKED_AT,
            "application_period": periods,
            "scholarship_info": scholarships,
            "source_urls": urls,
        }
    )


def ntu_dec17_processed_pages() -> list[ProcessedPage]:
    counts = _runtime_counts()
    note = _dec17_summary_note(counts)
    content_hash = _sha256_bytes(note.encode("utf-8"))
    if UPDATE_JSON_PATH.is_file():
        manifest = load_ntu_dec17_update(UPDATE_JSON_PATH).get("source_manifest") or {}
        content_hash = (manifest.get("ntu_stage2_remain_20261217") or {}).get("sha256") or content_hash
    return [
        ProcessedPage(
            title="國立臺灣大學：116-1 交換學校正式名額定案（292校）與第二階段志願選填開放（2026/12/17）",
            source_url=STAGE2_REMAIN_URL,
            published_at="2026-12-17",
            text=note,
            summary="2026/12/17查核：臺大116-1交換學校一覽表已全面定案（48國292校、249校有名額、517.5名額、991人次；新增阿聯與烏茲別克3校），第二階段志願選填12/17 16:00–12/21 16:00開放。",
            category=PageCategory.EXCHANGE_APPLICATION,
            crawled_at=DEC17_CHECKED_AT,
            content_hash=content_hash,
        )
    ]


def apply_dec17_partner_view(
    partners: list[PartnerUniversity],
    update_json_path: Path = UPDATE_JSON_PATH,
) -> list[PartnerUniversity]:
    """Overlay verified 2026-12-17 finalized 116-1 quotas and 3 newly added schools onto an NTU partner list."""
    payload = load_ntu_dec17_update(update_json_path)
    by_pid = {row["portal_id"]: row for row in payload["semester1_rows"]}
    seen: set[str] = set()
    updated_list: list[PartnerUniversity] = []
    for partner in partners:
        pid = (partner.source_url or "").rsplit("/", 1)[-1]
        row = by_pid.get(pid)
        if not row:
            updated_list.append(partner)
            continue
        seen.add(pid)
        sq = row["selection_quota"]
        sp = row["selection_persons"]
        if not sq:
            quota_val = None
            q_status = "not_published"
            avail = "needs_confirmation"
        elif re.match(r"^0(?:\.0+)?\s*名?$", sq):
            quota_val = "0 名"
            q_status = "zero"
            avail = "not_open"
        else:
            quota_val = f"{sq}（最多 {sp} 人次）" if sp else sq
            q_status = "published"
            avail = "open"
        updated_list.append(
            partner.model_copy(
                update={
                    "quota": quota_val,
                    "quota_status": q_status,
                    "availability_status": avail,
                    "checked_at": DEC17_CHECKED_AT,
                }
            )
        )
    for new_p in payload.get("newly_added_partners", []):
        pid = new_p["portal_id"]
        if pid in seen:
            continue
        sq = new_p["selection_quota"]
        sp = new_p["selection_persons"]
        is_coming_soon = not sq
        updated_list.append(
            PartnerUniversity(
                program_type="交換學生",
                country=new_p["country"],
                school_name=new_p["school_name"],
                quota=None if is_coming_soon else f"{sq}（最多 {sp} 人次）",
                quota_status="not_published" if is_coming_soon else "published",
                availability_status="needs_confirmation" if is_coming_soon else "open",
                eligibility=new_p["eligibility_summary"],
                source_url=new_p["detail_url"],
                academic_year="116",
                application_round="116-1（2027/2028）",
                checked_at=DEC17_CHECKED_AT,
            )
        )
    return updated_list
