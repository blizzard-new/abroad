"""Verified 2026-12-17 FJU 116-1 finalized partner lists update (file=1385 & file=1386).

Fu Jen Catholic University (天主教輔仁大學) updated newsID=1062 in place during
December 2026 while the 116-1 (2027 Fall) application window (2026/11/01 - 2026/12/24 16:30)
is actively open:
- Replaced draft Japanese partner list (file=1346) with finalized
  `116-1(日語組)_開放交換姊妹校一覽表(1214完成更新).pdf` (file=1385, updated 2026-12-14).
- Replaced draft Non-Japanese partner list (file=1347) with updated
  `116-1(非日語組)_開放交換姊妹校一覽表(1210更新).pdf` (file=1386, updated 2026-12-10, 8 pages, 143 items).
- Confirmed general partner list `labelID=40` unchanged since 2026-10-21 (SHA-256 identical).
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from .models import ProcessedPage, SourceReference, StudentInfoItem

ROOT = Path(__file__).resolve().parents[2]
UPDATE_JSON_PATH = ROOT / "sources" / "fju" / "2026-12-17-official-update.json"
DEC17_CHECKED_AT = datetime(2026, 12, 17, 2, 0, tzinfo=timezone.utc)

NEWS_1062_URL = "https://iscoie.fju.edu.tw/newsDetail.jsp?newsID=1062&newsClassID=14"
JP_FINAL_1214_URL = "https://iscoie.fju.edu.tw/DownloadNewsFileServlet?file=1385"
NONJP_FINAL_1210_URL = "https://iscoie.fju.edu.tw/DownloadNewsFileServlet?file=1386"
DASHBOARD_OVERVIEW_TITLE = (
    "輔大 116-1（2027秋季班）最新更新開放交換姊妹校名額表（12/10 非日語組、12/14 日語組定案，收件至 12/24 16:30）"
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_fju_dec17_update_payload(
    update_json_path: Path = UPDATE_JSON_PATH,
) -> dict[str, Any]:
    payload = json.loads(update_json_path.read_text(encoding="utf-8"))
    if payload.get("school_id") != "fju" or payload.get("checked_date") != "2026-12-17":
        raise ValueError("Invalid FJU 2026-12-17 update payload metadata")
    win = payload.get("application_window") or {}
    if win.get("opens_at") != "2026-11-01T00:00:00+08:00" or win.get("deadline_at") != "2026-12-24T16:30:00+08:00":
        raise ValueError("Unexpected FJU 116-1 application window")
    return payload


def validate_fju_dec17_update_snapshot(
    update_json_path: Path = UPDATE_JSON_PATH,
) -> dict[str, Any]:
    payload = load_fju_dec17_update_payload(update_json_path)
    for source_id, entry in payload.get("source_manifest", {}).items():
        local_file = ROOT / entry["local_file"]
        if not local_file.is_file():
            raise ValueError(f"Missing archived FJU 2026-12-17 source for {source_id}: {local_file}")
        raw = local_file.read_bytes()
        if _sha256_bytes(raw) != entry["sha256"]:
            raise ValueError(f"SHA256 mismatch for archived FJU 2026-12-17 source {source_id}")
    return payload


def _runtime_payload() -> dict[str, Any]:
    if UPDATE_JSON_PATH.is_file():
        return load_fju_dec17_update_payload(UPDATE_JSON_PATH)
    return {"finalized_partner_lists": {}, "source_manifest": {}}


def fju_dec17_program_overview_item() -> StudentInfoItem:
    payload = _runtime_payload()
    lists = payload.get("finalized_partner_lists") or {}
    jp = lists.get("japanese_group") or {}
    nonjp = lists.get("non_japanese_group") or {}
    return StudentInfoItem(
        title=DASHBOARD_OVERVIEW_TITLE,
        details=[
            "2026-12-17 查核輔大 116-1（2027秋季班）收件公告（newsID=1062）：目前受理中（2026/11/01 至 2026/12/24 16:30 止，線上系統 http://outgoing.oie.fju.edu.tw/ 限校內網路，紙本僅繳交雙面列印並完成核章之申請表）。",
            f"日語組最新名額表已定案更新：116-1(日語組)_開放交換姊妹校一覽表(1214完成更新).pdf（file=1385，取代舊草稿 file=1346；共 {jp.get('pages', 4)} 頁，含 116-1 確認名額欄位）。",
            f"非日語組最新名額表已更新：116-1(非日語組)_開放交換姊妹校一覽表(1210更新).pdf（file=1386，取代舊草稿 file=1347；共 {nonjp.get('pages', 8)} 頁、表列序號至 {nonjp.get('max_serial_number', 143)}，含 2027 年確認名額與各校語言／GPA 門檻，部分院校標示待確認或自費生不限）。",
            "公告明示：英文檢定成績須於 2024/12/24（含）以後考取（兩年有效）；日語檢定網路成績可接受於 2027/01/31 前補交證明再填報志願序；承辦聯絡窗口：國際學生中心 Luna (02)2905-3195 / outbound@mail.fju.edu.tw。",
        ],
        source=SourceReference(
            title="116-1 赴姊妹校交換學生申請公告（newsID=1062，含 12/10、12/14 更新附件）",
            source_url=NEWS_1062_URL,
            summary="2026-12-17 查核：受理至 2026/12/24 16:30，已更新 12/14 日語組（file=1385）與 12/10 非日語組（file=1386）名額表。",
        ),
    )


def fju_dec17_sources() -> list[SourceReference]:
    return [
        SourceReference(
            title="116-1(日語組)_開放交換姊妹校一覽表(1214完成更新).pdf（file=1385）",
            source_url=JP_FINAL_1214_URL,
            summary="2026/12/14 完成更新之 116-1 日語組確認名額一覽表（取代舊版參考用 file=1346）。",
        ),
        SourceReference(
            title="116-1(非日語組)_開放交換姊妹校一覽表(1210更新).pdf（file=1386）",
            source_url=NONJP_FINAL_1210_URL,
            summary="2026/12/10 更新之 116-1 非日語組 143 項開放交換姊妹校與 2027 年名額一覽表（取代舊版 file=1347）。",
        ),
    ]


def fju_dec17_processed_pages() -> list[ProcessedPage]:
    payload = _runtime_payload()
    manifest = payload.get("source_manifest") or {}
    sha = (manifest.get("fju_news_1062_20261217") or {}).get("sha256") or _sha256_bytes(
        NEWS_1062_URL.encode("utf-8")
    )
    return [
        ProcessedPage(
            title="天主教輔仁大學：116-1（2027秋季班）最新更新開放交換姊妹校一覽表（12/14日語組 file=1385、12/10非日語組 file=1386）",
            source_url=JP_FINAL_1214_URL,
            published_at="2026-12-14",
            text=(
                "輔仁大學116學年度第一學期（2027秋季班）赴姊妹校交換學生現正開放申請至2026年12月24日下午4時30分止（線上系統 http://outgoing.oie.fju.edu.tw/ 限校內網路，紙本僅繳交核章申請表）。"
                "國際學生中心已於原公告（newsID=1062）更新兩份最新名額表：116-1(日語組)_開放交換姊妹校一覽表(1214完成更新).pdf（file=1385）與 116-1(非日語組)_開放交換姊妹校一覽表(1210更新).pdf（file=1386，共8頁143項）。"
                "英文檢定須於2024/12/24以後考取；日語檢定可於2027/01/31前補交網路成績證明再填志願序。"
            ),
            summary="2026-12-14/12-10更新；輔大116-1開放交換姊妹校名額表已更新（file=1385日語組、file=1386非日語組），收件至2026/12/24 16:30。",
            category="exchange_application",
            crawled_at=DEC17_CHECKED_AT,
            content_hash=sha,
        )
    ]
