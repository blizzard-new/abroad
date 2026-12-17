"""Verified 2026-12-17 TKU 2027-2028 English/European Languages exchange update.

Covers official Tamkang University (淡江大學) announcements published after 2026-10-22:
- 2026-11-04: 2027-2028年英歐（法、德、西、俄）語組姊妹校交換生聯合甄選作業簡章
  + official Excel partner list (英語組 70 校、歐(法、德) 10 校、歐(西、俄) 9 校，合計 89 筆組別名額).
  Application window: 2026-11-11 09:00 to 2026-11-25 17:00 (dept forwarding 11/26 17:00;
  modification form 11/27 17:00; closed as of 2026-12-17).
- 2026-12-07: 2027-2028年英歐語組姊妹校交換生聯合甄選面試日程及注意事項
  (group interviews 2026-12-21 & 2026-12-28 13:10-17:10 at T1005 for 92 candidates;
  results expected late December 2026).
- Mainland/Macau/Kinmen group: 116 academic year guidelines still not published as of 2026-12-17.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from .models import ProcessedPage, SourceReference, StudentInfoItem

ROOT = Path(__file__).resolve().parents[2]
UPDATE_JSON_PATH = ROOT / "sources" / "tku" / "2026-12-17-official-update.json"
DEC17_CHECKED_AT = datetime(2026, 12, 17, 2, 0, tzinfo=timezone.utc)

EN_EU_NOTICE_URL = (
    "https://www.oieie.tku.edu.tw/oieie/?tkuisotope="
    "%e5%85%ac%e5%91%8a2027-2028%e5%b9%b4%e8%8b%b1%e6%ad%90%ef%bc%88%e6%b3%95%e3%80%81%e5%be%b7%e3%80%81%e8%a5%bf%e3%80%81%e4%bf%84%ef%bc%89%e8%aa%9e%e7%b5%84%e5%a7%8a%e5%a6%b9%e6%a0%a1%e4%ba%a4%e6%8f%9b"
)
EN_EU_GUIDELINES_PDF_URL = (
    "https://www.oieie.tku.edu.tw/oieie/wp-content/uploads/2026/11/"
    "2027-2028-年英歐語組姊妹校交換生聯合甄選作業簡章.pdf"
)
EN_EU_PARTNERS_XLSX_URL = (
    "https://www.oieie.tku.edu.tw/oieie/wp-content/uploads/2026/11/"
    "2027-28英歐語組姊妹校一覽表.xlsx"
)
EN_EU_INTERVIEW_NOTICE_URL = (
    "https://www.oieie.tku.edu.tw/oieie/?tkuisotope="
    "%e6%b7%a1%e6%b1%9f%e5%a4%a7%e5%ad%b82027-2028%e5%b9%b4%e8%8b%b1%e6%ad%90%e8%aa%9e%e7%b5%84%e5%a7%8a%e5%a6%b9%e6%a0%a1%e4%ba%a4%e6%8f%9b%e7%94%9f%e8%81%af%e5%90%88%e7%94%84%e9%81%b8%e9%9d%a2%e8%a9%a6"
)
EN_EU_INTERVIEW_PDF_URL = (
    "https://www.oieie.tku.edu.tw/oieie/wp-content/uploads/2026/12/"
    "2027-2028年英語組姊妹校交換生聯合甄選面試公告.pdf"
)
DASHBOARD_OVERVIEW_TITLE = (
    "2027-2028 年英歐（法、德、西、俄）語組聯合甄選簡章、89 筆名額與面試日程（2026-12-17 核實）"
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_tku_dec17_update_payload(
    update_json_path: Path = UPDATE_JSON_PATH,
) -> dict[str, Any]:
    payload = json.loads(update_json_path.read_text(encoding="utf-8"))
    if payload.get("school_id") != "tku" or payload.get("checked_date") != "2026-12-17":
        raise ValueError("Invalid TKU 2026-12-17 update payload metadata")
    round_info = payload.get("english_european_round") or {}
    if round_info.get("opens_at") != "2026-11-11T09:00:00+08:00":
        raise ValueError("Unexpected TKU 2027-2028 English/European opens_at")
    if round_info.get("deadline_at") != "2026-11-25T17:00:00+08:00":
        raise ValueError("Unexpected TKU 2027-2028 English/European deadline_at")
    if round_info.get("total_programme_rows") != 89:
        raise ValueError("Unexpected TKU 2027-2028 English/European partner row count")
    return payload


def validate_tku_dec17_update_snapshot(
    update_json_path: Path = UPDATE_JSON_PATH,
) -> dict[str, Any]:
    payload = load_tku_dec17_update_payload(update_json_path)
    for source_id, entry in payload.get("source_manifest", {}).items():
        local_file = ROOT / entry["local_file"]
        if not local_file.is_file():
            raise ValueError(f"Missing archived TKU 2026-12-17 source for {source_id}: {local_file}")
        raw = local_file.read_bytes()
        if _sha256_bytes(raw) != entry["sha256"]:
            raise ValueError(f"SHA256 mismatch for archived TKU 2026-12-17 source {source_id}")
    return payload


def _runtime_payload() -> dict[str, Any]:
    if UPDATE_JSON_PATH.is_file():
        return load_tku_dec17_update_payload(UPDATE_JSON_PATH)
    return {
        "english_european_round": {
            "interview_candidate_count": 92,
            "sheet_counts": {"英語組": 70, "歐(法、德)語組": 10, "歐(西、俄)語組": 9},
            "total_programme_rows": 89,
        },
        "source_manifest": {},
    }


def tku_dec17_program_overview_item() -> StudentInfoItem:
    payload = _runtime_payload()
    rd = payload["english_european_round"]
    counts = rd["sheet_counts"]
    return StudentInfoItem(
        title=DASHBOARD_OVERVIEW_TITLE,
        details=[
            "淡江大學國際處已於 2026/11/04 正式公告「2027-2028 年英歐（法、德、西、俄）語組姊妹校交換生聯合甄選作業簡章」與 2027-28 姊妹校一覽表（Excel）。",
            "校內線上申請期間：2026/11/11（三）09:00 至 2026/11/25（三）17:00（https://exchange.web.tku.edu.tw/，已截止）；系所送國際處截止 2026/11/26 17:00，申請表修改截止 2026/11/27 17:00。",
            f"官方 2027-28 姊妹校一覽表共 {rd['total_programme_rows']} 筆組別名額（合計 241 TBC）：英語組 {counts.get('英語組', 70)} 校（190 TBC）、歐（法、德）語組 {counts.get('歐(法、德)語組', 10)} 校（35 TBC）、歐（西、俄）語組 {counts.get('歐(西、俄)語組', 9)} 校（16 TBC）。",
            f"2026/12/07 公告面試日程：團體面試訂於 2026/12/21（一）與 2026/12/28（一）13:10–17:10 於驚聲大樓 10 樓 T1005 會議室舉行（共 {rd['interview_candidate_count']} 名考生，請提前 15 分鐘報到並攜學生證及語檢正本），預計 12 月下旬公告錄取名單。",
            "截至 2026/12/17，116 學年度（2027-2028）赴大陸姊妹校、澳門大學及金門大學聯合甄選簡章尚未公告（最新仍為 115 學年度）。",
        ],
        source=SourceReference(
            title="淡江大學 2027-2028 年英歐語組姊妹校交換生聯合甄選作業簡章公告（2026/11/04）",
            source_url=EN_EU_NOTICE_URL,
            summary="2026-12-17 查核：2027-2028 英歐語組已公告簡章、89 筆 Excel 名額表及 12/21、12/28 面試日程。",
        ),
    )


def tku_dec17_eligibility_item() -> StudentInfoItem:
    return StudentInfoItem(
        title="2027-2028 英歐語組聯合甄選資格（2026/11/04 簡章）",
        details=[
            "申請對象：本校大學部二年級、三年級及碩士班在學學生（不含在職專班），須經所屬系所初選推薦；限從英、法、德、西、俄語組中擇一組別報名。",
            "學業門檻：在校學業成績總平均 75 分以上或系成績百分比前 40%（碩士班一年級附大學四年成績單）。",
            "甄選方式：資料審查與面試成績合併計算，總分未達 70 分者不予錄取；志願學校不限填報數，但未達該校語檢門檻之志願將由國際處逕行刪除。",
        ],
        source=SourceReference(
            title="2027-2028 年英歐語組姊妹校交換生聯合甄選作業簡章 PDF",
            source_url=EN_EU_GUIDELINES_PDF_URL,
            summary="2027-2028 英歐語組簡章 p.2–5 申請資格與錄取標準。",
        ),
    )


def tku_dec17_language_item() -> StudentInfoItem:
    return StudentInfoItem(
        title="2027-2028 英歐語組語文檢定門檻（2026/11/04 簡章）",
        details=[
            "英語組：TOEFL iBT 70 以上（可接受 MyBest Scores）或 IELTS Academic 5.5 以上；部分姊妹校要求更高或可接受 TOEIC，須依 2027-28 Excel 各校欄位辦理。",
            "歐語組：法語組、西語組須至少 CEFR B1 以上；德語組、俄語組須至少 CEFR A2 以上（部分德國姊妹校另須檢附德文系教授推薦信）。",
        ],
        source=SourceReference(
            title="2027-2028 年英歐語組姊妹校交換生聯合甄選作業簡章 PDF",
            source_url=EN_EU_GUIDELINES_PDF_URL,
            summary="2027-2028 英歐語組簡章 p.2 語言能力檢定規定。",
        ),
    )


def tku_dec17_documents_item() -> StudentInfoItem:
    return StudentInfoItem(
        title="2027-2028 英歐語組送件與面試規定",
        details=[
            "於線上系統（https://exchange.web.tku.edu.tw/）填寫印出後，連同中文歷年成績單、語文能力證明、推薦函、自傳與研習計畫及切結書送交系所；文件總計不得超過 16 頁，A4 單面列印不裝訂，裝入單層 L 型透明資料夾。",
            "面試當天須提前 15 分鐘至驚聲大樓 T1005 會議室門口報到，並攜帶學生證及語言能力證明正本查驗。",
        ],
        source=SourceReference(
            title="2027-2028 年英語組姊妹校交換生聯合甄選面試公告 PDF（2026/12/07）",
            source_url=EN_EU_INTERVIEW_PDF_URL,
            summary="2026/12/21 及 2026/12/28 面試日程與報到規定。",
        ),
    )


def tku_dec17_sources() -> list[SourceReference]:
    return [
        SourceReference(
            title="淡江大學 2027-2028 年英歐語組姊妹校交換生聯合甄選作業簡章公告（2026/11/04）",
            source_url=EN_EU_NOTICE_URL,
            summary="2026/11/11–11/25 線上申請（已截止），附 2027-2028 簡章 PDF 與 89 筆 Excel 姊妹校一覽表。",
        ),
        SourceReference(
            title="2027-2028 年英歐語組姊妹校交換生聯合甄選作業簡章.pdf",
            source_url=EN_EU_GUIDELINES_PDF_URL,
            summary="16 頁正式簡章，含資格、語檢、送件、切結書及大四出國切結書。",
        ),
        SourceReference(
            title="2027-28 英歐語組姊妹校一覽表.xlsx",
            source_url=EN_EU_PARTNERS_XLSX_URL,
            summary="英語組 70 校（190 TBC）、歐(法、德) 10 校（35 TBC）、歐(西、俄) 9 校（16 TBC）。",
        ),
        SourceReference(
            title="淡江大學 2027-2028 年英歐語組姊妹校交換生聯合甄選面試日程及注意事項（2026/12/07）",
            source_url=EN_EU_INTERVIEW_NOTICE_URL,
            summary="2026/12/21 及 2026/12/28 13:10–17:10 驚聲大樓 T1005 團體面試，共 92 名考生。",
        ),
    ]


def tku_dec17_processed_pages() -> list[ProcessedPage]:
    payload = _runtime_payload()
    manifest = payload.get("source_manifest") or {}
    notice_sha = (manifest.get("tku_en_eu_notice_20261104") or {}).get("sha256") or _sha256_bytes(
        EN_EU_NOTICE_URL.encode("utf-8")
    )
    interview_sha = (manifest.get("tku_en_eu_interview_notice_20261207") or {}).get(
        "sha256"
    ) or _sha256_bytes(EN_EU_INTERVIEW_NOTICE_URL.encode("utf-8"))
    return [
        ProcessedPage(
            title="淡江大學：2027-2028年英歐（法、德、西、俄）語組姊妹校交換生聯合甄選作業簡章與89筆名額表",
            source_url=EN_EU_NOTICE_URL,
            published_at="2026-11-04",
            text=(
                "淡江大學國際處於2026年11月4日公告2027-2028年英歐（法、德、西、俄）語組姊妹校交換生聯合甄選作業簡章與2027-28英歐語組姊妹校一覽表。"
                "申請系統（https://exchange.web.tku.edu.tw/）開放時間為2026年11月11日09:00至11月25日17:00，系所送國際處截止11月26日17:00，修改申請表截止11月27日17:00。"
                "申請資格為大學部二、三年級及碩士班（不含在職專班），歷年總平均75分以上或系成績百分比前40%；英語組TOEFL iBT 70（接受MyBest）或IELTS Academic 5.5，法西語組CEFR B1、德俄語組CEFR A2。"
                "姊妹校一覽表共89筆組別名額（241 TBC）：英語組70校（190 TBC）、歐（法、德）語組10校（35 TBC）、歐（西、俄）語組9校（16 TBC）。承辦人：交流組陳靜（分機3669）。"
            ),
            summary="2026-11-04公告；2027-2028英歐語組聯合甄選（11/11–11/25申請，已截止），共89筆姊妹校名額，預計12月下旬公告結果。",
            category="exchange_application",
            crawled_at=DEC17_CHECKED_AT,
            content_hash=notice_sha,
        ),
        ProcessedPage(
            title="淡江大學：2027-2028年英歐語組姊妹校交換生聯合甄選面試日程及注意事項",
            source_url=EN_EU_INTERVIEW_NOTICE_URL,
            published_at="2026-12-07",
            text=(
                "淡江大學2027-2028年英語組姊妹校交換生聯合甄選面試訂於2026年12月21日（星期一）及12月28日（星期一）下午1:10至5:10於淡水校園驚聲大樓10樓T1005會議室舉行，採團體面試共92名考生。"
                "請於面試梯次開始前15分鐘報到並攜帶學生證及語言能力證明文件正本查驗。錄取名單預計於12月下旬公告。"
            ),
            summary="2026-12-07公告；2027-2028英語組交換生面試訂於2026/12/21及12/28於T1005舉行（共92名考生）。",
            category="exchange_application",
            crawled_at=DEC17_CHECKED_AT,
            content_hash=interview_sha,
        ),
    ]
