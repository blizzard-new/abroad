from __future__ import annotations

import base64
import hashlib
import hmac
import html
import io
import json
import os
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Literal

from docx import Document
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .models import (
    ApplicationCenterContext,
    ApplicationCopyType,
    ApplicationDocumentCatalog,
    ApplicationDocumentCatalogItem,
    ApplicationDocumentSelection,
    ApplicationDocumentTemplate,
    ApplicationFieldPreviewItem,
    ApplicationFieldType,
    ApplicationFormField,
    ApplicationPacketManifest,
    ApplicationPacketAttachmentItem,
    ApplicationPacketManifestItem,
    ApplicationPacketRequest,
    ApplicationRuleContext,
    ApplicationSupportStatus,
    ApplicationWorkflowReviewStatus,
    UniversityApplicationWorkflow,
)
from .task_documents import document_requirements_for_step
from .application_rules import select_application_workflow
from .application_writing_guidance import apply_writing_guidance
from . import cgu_1161_intake
from .ccu_sources import CHECKED_AT as CCU_SOURCE_CHECKED_AT
from .ncu_document_conditions import document_applicability, preparation_state_key
from .university_registry import CJCU, AU, CMU, CSMU, CYCU, FCU, FGU, FJU, ISU, KMU, KNU, MCU, NCCU, NCHU, NCKU, NCNU, NCUE, NCUT, NCYU, NDHU, NFU, NKNU, NKUHT, NKUST, NPUST, NQU, NSYSU, NTHU, NTNU, NTOU, NTPU, NTU, NTUB, NTUE, NUTC, NTUST, NTUT, NUU, NCU, NUK, NYCU, PCCU, PU, SCU, SHU, THU, TMU, TNNUA, TPCU, USC, UTAIPEI, NTCU, TNUA, NTUA, WZU, YUNTECH, YZU, NUTN, NIU, NPTU, NPU, NTUNHS, NTTU, ASIA, TTU, TCU, MCUT, CYUT, require_university, resolve_university
from .ntu_student_view import NTU_GUIDELINES_URL
from .ncu_student_view import NCU_GUIDELINES_URL, NCU_CHECKED_AT, NCU_FORMS_URL
from .fju_student_view import FJU_PROCESS_URL

FJU_SOURCE_CHECKED_AT = datetime(2026, 10, 16, tzinfo=timezone.utc)
SCU_SOURCE_CHECKED_AT = datetime(2026, 10, 16, tzinfo=timezone.utc)
NTNU_SOURCE_CHECKED_AT = datetime(2026, 10, 28, tzinfo=timezone.utc)
CYCU_SOURCE_CHECKED_AT = datetime(2026, 10, 28, tzinfo=timezone.utc)
NTUST_SOURCE_CHECKED_AT = datetime(2026, 10, 16, tzinfo=timezone.utc)
YZU_SOURCE_CHECKED_AT = datetime(2026, 10, 17, tzinfo=timezone.utc)
FCU_SOURCE_CHECKED_AT = datetime(2026, 10, 17, tzinfo=timezone.utc)
NSYSU_SOURCE_CHECKED_AT = datetime(2026, 10, 28, tzinfo=timezone.utc)
NCHU_SOURCE_CHECKED_AT = datetime(2026, 10, 18, tzinfo=timezone.utc)
NTUT_SOURCE_CHECKED_AT = datetime(2026, 10, 18, tzinfo=timezone.utc)
NCCU_SOURCE_CHECKED_AT = datetime(2026, 10, 18, tzinfo=timezone.utc)
NCKU_SOURCE_CHECKED_AT = datetime(2026, 10, 18, tzinfo=timezone.utc)
NYCU_SOURCE_CHECKED_AT = datetime(2026, 10, 19, tzinfo=timezone.utc)
NTHU_SOURCE_CHECKED_AT = datetime(2026, 10, 19, tzinfo=timezone.utc)
PCCU_SOURCE_CHECKED_AT = datetime(2026, 10, 19, tzinfo=timezone.utc)
WZU_SOURCE_CHECKED_AT = datetime(2026, 10, 19, tzinfo=timezone.utc)
NKUST_SOURCE_CHECKED_AT = datetime(2026, 10, 20, tzinfo=timezone.utc)
YUNTECH_SOURCE_CHECKED_AT = datetime(2026, 10, 20, tzinfo=timezone.utc)
NTOU_SOURCE_CHECKED_AT = datetime(2026, 10, 20, tzinfo=timezone.utc)
NCUE_SOURCE_CHECKED_AT = datetime(2026, 10, 20, tzinfo=timezone.utc)
NKNU_SOURCE_CHECKED_AT = datetime(2026, 10, 20, tzinfo=timezone.utc)
TMU_SOURCE_CHECKED_AT = datetime(2026, 10, 20, tzinfo=timezone.utc)
CSMU_SOURCE_CHECKED_AT = datetime(2026, 10, 21, tzinfo=timezone.utc)
CMU_SOURCE_CHECKED_AT = datetime(2026, 10, 21, tzinfo=timezone.utc)
KMU_SOURCE_CHECKED_AT = datetime(2026, 10, 21, tzinfo=timezone.utc)
MCU_SOURCE_CHECKED_AT = datetime(2026, 10, 21, tzinfo=timezone.utc)
NTUB_SOURCE_CHECKED_AT = datetime(2026, 10, 22, tzinfo=timezone.utc)
NCNU_SOURCE_CHECKED_AT = datetime(2026, 10, 27, tzinfo=timezone.utc)
NDHU_SOURCE_CHECKED_AT = datetime(2026, 10, 28, tzinfo=timezone.utc)
THU_SOURCE_CHECKED_AT = datetime(2026, 10, 28, tzinfo=timezone.utc)
SHU_SOURCE_CHECKED_AT = datetime(2026, 10, 30, tzinfo=timezone.utc)
PU_SOURCE_CHECKED_AT = datetime(2026, 10, 30, tzinfo=timezone.utc)
USC_SOURCE_CHECKED_AT = datetime(2026, 10, 30, tzinfo=timezone.utc)
NUK_SOURCE_CHECKED_AT = datetime(2026, 10, 30, tzinfo=timezone.utc)
NCYU_SOURCE_CHECKED_AT = datetime(2026, 10, 30, tzinfo=timezone.utc)
NUTC_SOURCE_CHECKED_AT = datetime(2026, 10, 31, tzinfo=timezone.utc)
NFU_SOURCE_CHECKED_AT = datetime(2026, 10, 31, tzinfo=timezone.utc)
UTAIPEI_SOURCE_CHECKED_AT = datetime(2026, 10, 31, tzinfo=timezone.utc)
NTCU_SOURCE_CHECKED_AT = datetime(2026, 10, 31, tzinfo=timezone.utc)
TNUA_SOURCE_CHECKED_AT = datetime(2026, 11, 1, tzinfo=timezone.utc)
NTUA_SOURCE_CHECKED_AT = datetime(2026, 11, 1, tzinfo=timezone.utc)


NTUE_SOURCE_CHECKED_AT = datetime(2026, 10, 31, tzinfo=timezone.utc)


NCUT_SOURCE_CHECKED_AT = datetime(2026, 11, 1, tzinfo=timezone.utc)


NPUST_SOURCE_CHECKED_AT = datetime(2026, 10, 31, tzinfo=timezone.utc)
CJCU_SOURCE_CHECKED_AT = datetime(2026, 11, 2, tzinfo=timezone.utc)
NQU_SOURCE_CHECKED_AT = datetime(2026, 11, 2, tzinfo=timezone.utc)


ISU_SOURCE_CHECKED_AT = datetime(2026, 11, 2, tzinfo=timezone.utc)


FGU_SOURCE_CHECKED_AT = datetime(2026, 11, 2, tzinfo=timezone.utc)


NKUHT_SOURCE_CHECKED_AT = datetime(2026, 11, 2, tzinfo=timezone.utc)


NUU_SOURCE_CHECKED_AT = datetime(2026, 11, 2, tzinfo=timezone.utc)


TNNUA_SOURCE_CHECKED_AT = datetime(2026, 11, 3, tzinfo=timezone.utc)


TPCU_SOURCE_CHECKED_AT = datetime(2026, 11, 1, tzinfo=timezone.utc)


AU_SOURCE_CHECKED_AT = datetime(2026, 11, 3, tzinfo=timezone.utc)
KNU_SOURCE_CHECKED_AT = datetime(2026, 11, 3, tzinfo=timezone.utc)
NUTN_SOURCE_CHECKED_AT = datetime(2026, 11, 6, tzinfo=timezone.utc)
NIU_SOURCE_CHECKED_AT = datetime(2026, 11, 5, tzinfo=timezone.utc)
NPTU_SOURCE_CHECKED_AT = datetime(2026, 11, 5, tzinfo=timezone.utc)
NPU_SOURCE_CHECKED_AT = datetime(2026, 11, 4, tzinfo=timezone.utc)
NTUNHS_SOURCE_CHECKED_AT = datetime(2026, 11, 6, tzinfo=timezone.utc)
NTTU_SOURCE_CHECKED_AT = datetime(2026, 11, 6, tzinfo=timezone.utc)
ASIA_SOURCE_CHECKED_AT = datetime(2026, 11, 8, tzinfo=timezone.utc)
TTU_SOURCE_CHECKED_AT = datetime(2026, 11, 8, tzinfo=timezone.utc)
TCU_SOURCE_CHECKED_AT = datetime(2026, 11, 9, tzinfo=timezone.utc)
MCUT_SOURCE_CHECKED_AT = datetime(2026, 11, 9, tzinfo=timezone.utc)
CYUT_SOURCE_CHECKED_AT = datetime(2026, 11, 10, tzinfo=timezone.utc)


FLOW_SOURCE_URL = "https://www.cgu.edu.tw/oia-ch/Subject?nodeId=15680"
INITIAL_SOURCE_URL = "https://www.cgu.edu.tw/oia-ch/Subject/Detail/56388?nodeId=15680"
PREDEPARTURE_SOURCE_URL = "https://www.cgu.edu.tw/oia-ch/Subject/Detail/56390?nodeId=15680"
SHORT_TERM_SOURCE_URL = (
    "https://www.cgu.edu.tw/regulation/RegulationManagement/RegulationDetail/"
    "188edb21-5c53-4cbe-9e55-81089f90528b"
)
SOURCE_CHECKED_AT = datetime(2026, 7, 16, tzinfo=timezone.utc)
NTPU_SOURCE_CHECKED_AT = datetime(2026, 10, 3, tzinfo=timezone.utc)
NTU_SOURCE_CHECKED_AT = datetime(2026, 10, 7, tzinfo=timezone.utc)
NTPU_EXCHANGE_GUIDELINES_URL = (
    "https://cms-carrier.ntpu.edu.tw/uploads/116_16e535159d.pdf"
)


@dataclass(frozen=True)
class _AttachmentPayload:
    field_id: str
    field_label: str
    file_name: str
    media_type: str
    raw: bytes
    page_count: int | None
    placement: Literal["after_document", "inside_document"]
SHORT_TERM_SOURCE_CHECKED_AT = datetime(2026, 7, 29, tzinfo=timezone.utc)
CGU_OFFICIAL_FORM_DOWNLOADS = {
    "2B0001001": "https://www.cgu.edu.tw/regulation/ServerFile/Get/bee3b146-0cb7-4095-8441-cbf5913cb245",
    "2B0001002": "https://www.cgu.edu.tw/regulation/ServerFile/Get/401314f7-0304-431f-8432-ff219f4bf434",
    "2B0001003": "https://www.cgu.edu.tw/regulation/ServerFile/Get/3436f7fa-57fa-4581-a354-e4056de768f6",
    "2B0001004": "https://www.cgu.edu.tw/regulation/ServerFile/Get/c738f57d-1808-4103-a2ef-e903ce1e1926",
}


def _field(
    field_id: str,
    label: str,
    *,
    field_type: ApplicationFieldType = ApplicationFieldType.TEXT,
    required: bool = False,
    profile: str | None = None,
    placeholder: str | None = None,
    help_text: str | None = None,
    options: Iterable[str] = (),
    sensitive: bool = False,
    max_length: int | None = None,
    min_files: int = 0,
    max_files: int = 6,
) -> ApplicationFormField:
    return ApplicationFormField(
        id=field_id,
        label=label,
        field_type=field_type,
        required=required,
        reusable_profile_key=profile,
        placeholder=placeholder,
        help_text=help_text,
        options=list(options),
        sensitive=sensitive or field_type == ApplicationFieldType.FILES,
        max_length=max_length,
        min_files=min_files,
        max_files=max_files,
    )


PROFILE_FIELDS = [
    _field("student_name_zh", "中文姓名", required=True, profile="student_name_zh"),
    _field("student_name_en", "護照英文姓名", required=True, profile="student_name_en"),
    _field("student_id", "學號", required=True, profile="student_id"),
    _field("college", "學院", required=True, profile="college"),
    _field("department", "系所／學程", required=True, profile="department"),
    _field("degree_level", "學制", required=True, profile="degree_level", field_type=ApplicationFieldType.SELECT, options=("大學部", "碩士班", "博士班")),
    _field("year_level", "年級", required=True, profile="year_level", field_type=ApplicationFieldType.SELECT, options=("一年級", "二年級", "三年級", "四年級", "五年級以上")),
    _field("email", "Email", required=True, profile="email", field_type=ApplicationFieldType.EMAIL),
    _field("phone", "手機", required=True, profile="phone", field_type=ApplicationFieldType.TEL),
]


def _template(
    template_id: str,
    title: str,
    short_title: str,
    *,
    category: str,
    stage: str,
    description: str,
    fields: list[ApplicationFormField],
    source_url: str,
    copies: int = 1,
    destinations: Iterable[str] = (),
    signatures: Iterable[str] = (),
    stamps: Iterable[str] = (),
    program_types: Iterable[str] = ("exchange", "dual_degree", "internship"),
    flags: Iterable[str] = (),
    conditional_note: str | None = None,
    official_layout: bool = False,
    official_form_number: str | None = None,
    official_file_name: str | None = None,
    official_download_url: str | None = None,
    paper_size: str = "A4",
    print_sides: Literal["single_sided", "double_sided", "confirm_official"] | None = None,
    print_note: str | None = None,
    attachment_field_order: Iterable[str] = (),
    version: str = "2026-07-16",
    source_checked_at: datetime | None = None,
) -> ApplicationDocumentTemplate:
    file_field_ids = [
        field.id for field in fields if field.field_type == ApplicationFieldType.FILES
    ]
    ordered_attachment_fields = list(attachment_field_order) or file_field_ids
    if not set(ordered_attachment_fields) <= set(file_field_ids):
        raise ValueError(f"{template_id} 的附件順序包含非檔案欄位。")
    resolved_print_sides = print_sides or (
        "confirm_official" if official_layout else "single_sided"
    )
    resolved_print_note = print_note
    if resolved_print_note is None:
        resolved_print_note = (
            "官方未明確標示單雙面，請依當期表格與承辦單位指示列印。"
            if resolved_print_sides == "confirm_official"
            else "系統整理頁以 A4 單面列印；校方另有格式時以官方最新版為準。"
        )
    return ApplicationDocumentTemplate(
        id=template_id,
        title=title,
        short_title=short_title,
        category=category,
        stage=stage,
        description=description,
        fields=fields,
        default_copies=copies,
        destinations=list(destinations),
        signatures=list(signatures),
        stamps=list(stamps),
        program_types=list(program_types),
        condition_flags=list(flags),
        conditional_note=conditional_note,
        official_layout=official_layout,
        official_form_number=official_form_number,
        official_file_name=official_file_name,
        official_download_url=(
            official_download_url
            or CGU_OFFICIAL_FORM_DOWNLOADS.get(official_form_number or "")
        ),
        paper_size=paper_size,
        print_sides=resolved_print_sides,
        print_note=resolved_print_note,
        attachment_field_order=ordered_attachment_fields,
        source_url=source_url,
        source_checked_at=source_checked_at or (
            SHORT_TERM_SOURCE_CHECKED_AT
            if official_form_number in CGU_OFFICIAL_FORM_DOWNLOADS
            else SOURCE_CHECKED_AT
        ),
        version=version,
    )


def _profile_subset(*field_ids: str) -> list[ApplicationFormField]:
    selected = set(field_ids)
    return [field.model_copy(deep=True) for field in PROFILE_FIELDS if field.id in selected]


APPLICATION_TEMPLATES = [
    _template(
        "exchange-application-data",
        "校內交換申請資料整理表",
        "校內申請資料",
        category="申請",
        stage="校內申請",
        description="整理個人、成績、語言與志願資料。長庚 116-1 須先填寫校方申請表，再由信箱下載申請表與同意書，分別完成師長及家長簽名後，透過文件繳交表上傳 PDF。",
        fields=[
            *PROFILE_FIELDS,
            _field("academic_average", "歷年學業平均", required=True, field_type=ApplicationFieldType.NUMBER),
            _field("class_rank_percent", "班級排名百分比", field_type=ApplicationFieldType.NUMBER, help_text="大學部學生填寫"),
            _field("language_test", "語言檢定", required=True, field_type=ApplicationFieldType.SELECT, options=("TOEIC", "IELTS", "TOEFL iBT", "Duolingo", "JLPT", "DELF", "其他")),
            _field("language_score", "語言成績／級別", required=True),
            _field("language_result_date", "成績取得日或預計取得日", required=True, field_type=ApplicationFieldType.DATE),
            _field("school_choices", "申請志願順序", required=True, field_type=ApplicationFieldType.TEXTAREA, placeholder="每行一間學校，依志願順序填寫", max_length=1500),
            _field("supporting_achievements", "其他有利審查資料", field_type=ApplicationFieldType.TEXTAREA, placeholder="獲獎、專題、社團或國際經驗，沒有可留白", max_length=2500),
        ],
        source_url=cgu_1161_intake.NOTICE,
        source_checked_at=cgu_1161_intake.CHECKED_AT,
        destinations=("學生自存備份", "長庚線上申請表填寫參考"),
    ),
    _template(
        "guardian-consent",
        "交換研修家長／監護人同意資料表",
        "家長同意書",
        category="同意書",
        stage="校內申請",
        description="填好學生與監護人資料後產生列印版；官方同意書會在填完校內線上申請後寄至學生信箱。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "college", "department", "year_level"),
            _field("guardian_name", "家長／監護人姓名", required=True, profile="guardian_name"),
            _field("guardian_relation", "與學生關係", required=True, profile="guardian_relation"),
            _field("guardian_id_number", "家長／監護人身分證字號", required=True, profile="guardian_id_number", sensitive=True, help_text="只用於產生文件，請勿出現在公開貼文"),
            _field("planned_start_date", "預計出國日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("planned_end_date", "預計返國日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("overseas_institution", "海外學校／機構", required=True),
        ],
        source_url=cgu_1161_intake.NOTICE,
        source_checked_at=cgu_1161_intake.CHECKED_AT,
        destinations=("長庚大學國際事務處",),
        signatures=("家長或監護人親筆簽名", "簽署日期"),
        conditional_note="116-1 請使用校方寄到信箱的正式同意書，由家長或監護人簽名並掃描為 PDF，透過第二份文件繳交表上傳。",
    ),
    _template(
        "study-plan",
        "交換研修讀書計畫",
        "讀書計畫",
        category="計畫書",
        stage="校內申請",
        description="依長庚目前公開要求產生一頁中文讀書計畫，也可保留英文欄位供合作校申請重用。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "department"),
            _field("motivation", "申請動機", required=True, field_type=ApplicationFieldType.TEXTAREA, help_text="說明交換和你的學習方向、職涯目標有什麼關聯。", max_length=1800),
            _field("school_reason", "選擇這間學校的原因", required=True, field_type=ApplicationFieldType.TEXTAREA, help_text="具體寫出課程、師資或資源，不只描述國家與城市。", max_length=1800),
            _field("learning_goals", "研修目標", required=True, field_type=ApplicationFieldType.TEXTAREA, help_text="列出可驗證的語言、專業與跨文化目標。", max_length=1800),
            _field("course_plan", "預計修讀課程與安排", required=True, field_type=ApplicationFieldType.TEXTAREA, help_text="填入課名、學分與預計抵免方式；正式選課仍以合作校為準。", max_length=2200),
            _field("expected_outcomes", "預期成果", required=True, field_type=ApplicationFieldType.TEXTAREA, help_text="例如完成課程、作品、檢定或成果分享。", max_length=1600),
            _field("return_plan", "返國後規劃", required=True, field_type=ApplicationFieldType.TEXTAREA, help_text="說明學分採認、成果分享及後續學習安排。", max_length=1600),
            _field("english_version", "英文版讀書計畫（選填）", field_type=ApplicationFieldType.TEXTAREA, help_text="合作校要求英文版時可填；系統不會自行翻譯或改寫你的申請內容。", max_length=8000),
        ],
        source_url=INITIAL_SOURCE_URL,
        destinations=("校內初審資料", "合作校申請資料（如要求）"),
    ),
    _template(
        "selection-consent",
        "校內初審同意聲明資料表",
        "同意聲明書",
        category="聲明書",
        stage="校內初審通過後",
        description="確認接受校內推薦結果及後續申請責任；正式格式與期限以國際處通知為準。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "department", "email"),
            _field("nominated_school", "獲推薦學校", required=True),
            _field("acknowledge_deadlines", "我了解須自行完成合作校申請與期限", required=True, field_type=ApplicationFieldType.CHECKBOX),
            _field("acknowledge_costs", "我了解簽證、機票、保險及生活費等責任", required=True, field_type=ApplicationFieldType.CHECKBOX),
        ],
        source_url=INITIAL_SOURCE_URL,
        destinations=("長庚大學國際事務處",),
        signatures=("學生親筆簽名", "簽署日期"),
        conditional_note="初審結果公告後才需要，請依國際處當次通知期限送件。",
    ),
    _template(
        "course-preapproval",
        "學生赴境外修課與學分預選資料表",
        "課程預選／抵免",
        category="課程",
        stage="錄取後／出國前",
        description="把海外課程、學分與預計抵免科目先整理成表，方便與導師、授課老師及系所確認。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "college", "department", "degree_level"),
            _field("overseas_institution", "海外學校", required=True),
            _field("study_period", "研修期間", required=True),
            _field("overseas_courses", "海外課程與學分", required=True, field_type=ApplicationFieldType.TEXTAREA, placeholder="每行：課號｜課名｜學分", max_length=4000),
            _field("credit_mapping", "預計採認／抵免方式", required=True, field_type=ApplicationFieldType.TEXTAREA, placeholder="每行：海外課程 → 長庚課程或選修學分", max_length=4000),
            _field("advisor_name", "導師／授課教師", required=True),
        ],
        source_url=PREDEPARTURE_SOURCE_URL,
        copies=2,
        destinations=("系所／學程辦公室", "教務處註冊組或研教組"),
        signatures=("學生親筆簽名", "導師或授課教師簽名"),
        stamps=("系主任／所長核章", "相關行政單位核章"),
        conditional_note="官方申請表未包含在目前公開下載檔中，本頁先產生完整資料整理表。",
    ),
    _template(
        "dual-enrollment",
        "雙重學籍申請資料表",
        "雙重學籍申請",
        category="雙聯學位",
        stage="錄取後／出國前",
        description="僅雙聯學位學生需要，整理兩校、修讀期間與錄取資料，列印後附上國外大學錄取通知。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "college", "department", "degree_level"),
            _field("overseas_institution", "合作大學", required=True),
            _field("dual_degree_program", "雙聯學位計畫名稱", required=True),
            _field("planned_start_date", "開始日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("planned_end_date", "預計完成日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("admission_notice", "國外大學錄取通知", required=True, field_type=ApplicationFieldType.FILES, help_text="PDF 或圖片；列印時仍須附上完整通知"),
        ],
        source_url=PREDEPARTURE_SOURCE_URL,
        copies=2,
        destinations=("系所／學程辦公室", "教務處"),
        signatures=("學生親筆簽名",),
        stamps=("系所與院級核章",),
        program_types=("dual_degree",),
        conditional_note="只有修讀雙聯學位者需要。",
    ),
    _template(
        "overseas-affidavit",
        "出國研修切結書資料表",
        "出國研修切結書",
        category="切結書",
        stage="錄取後／出國前",
        description="確認保險、安全、學籍、聯繫及遵守兩校規定等責任，列印後由學生親簽。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "department", "email", "phone"),
            _field("overseas_institution", "海外學校", required=True),
            _field("overseas_address", "海外住宿地址", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=500),
            _field("emergency_contact", "緊急聯絡人", required=True, profile="emergency_contact"),
            _field("emergency_phone", "緊急聯絡電話", required=True, profile="emergency_phone", field_type=ApplicationFieldType.TEL),
            _field("insurance_provider", "保險公司／方案", required=True),
            _field("acknowledge_rules", "我已閱讀並同意遵守出國研修規定", required=True, field_type=ApplicationFieldType.CHECKBOX),
        ],
        source_url=PREDEPARTURE_SOURCE_URL,
        destinations=("長庚大學國際事務處",),
        signatures=("學生親筆簽名", "簽署日期"),
    ),
    _template(
        "military-service-overseas",
        "在學役男奉派或推薦出國資料表",
        "役男出國申請",
        category="出國程序",
        stage="錄取後／出國前",
        description="出國日前八週整理役男出國申請資料，並搭配已核簽的境外修課申請表辦理。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "college", "department", "year_level"),
            _field("id_number", "身分證字號", required=True, profile="id_number", sensitive=True),
            _field("birth_date", "出生日期", required=True, profile="birth_date", field_type=ApplicationFieldType.DATE, sensitive=True),
            _field("passport_number", "護照號碼", required=True, profile="passport_number", sensitive=True),
            _field("destination_country", "前往國家", required=True),
            _field("overseas_institution", "海外學校／機構", required=True),
            _field("planned_start_date", "出國日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("planned_end_date", "返國日期", required=True, field_type=ApplicationFieldType.DATE),
        ],
        source_url=PREDEPARTURE_SOURCE_URL,
        copies=2,
        destinations=("系所／學程與院級核簽", "學務處生輔組"),
        signatures=("學生親筆簽名",),
        stamps=("系所與院級核章",),
        flags=("military_service",),
        conditional_note="只有具有在學役男身分者需要，須在出國日前八週辦理。",
    ),
    _template(
        "predeparture-notice",
        "出國通報資料表",
        "出國通報",
        category="出國程序",
        stage="錄取後／出國前",
        description="將出國日期、航班、住宿與緊急聯絡資料整理完成，再依長庚公告連結填寫正式線上通報單。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "email", "phone"),
            _field("passport_number", "護照號碼", required=True, profile="passport_number", sensitive=True),
            _field("destination_country", "研修國家", required=True),
            _field("overseas_institution", "海外學校", required=True),
            _field("departure_flight", "去程航班", required=True),
            _field("planned_start_date", "出國日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("planned_end_date", "預計返國日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("overseas_address", "海外住宿地址", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=500),
            _field("emergency_contact", "緊急聯絡人", required=True, profile="emergency_contact"),
            _field("emergency_phone", "緊急聯絡電話", required=True, profile="emergency_phone", field_type=ApplicationFieldType.TEL),
        ],
        source_url=PREDEPARTURE_SOURCE_URL,
        destinations=("長庚出國通報線上表單", "學生自存備份"),
        conditional_note="正式通報單須在出國前一個月於長庚公告的 Google 表單送出。",
    ),
    _template(
        "subsidy-receipt",
        "出國研修補助個人收據",
        "補助個人收據",
        category="補助",
        stage="補助核定後",
        description="產生兩份個人收據；依校方公開說明，金額與日期留白，列印後由學生本人親簽。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "department"),
            _field("id_number", "身分證字號", required=True, profile="id_number", sensitive=True),
            _field("mailing_address", "通訊地址", required=True, profile="mailing_address", field_type=ApplicationFieldType.TEXTAREA, max_length=500),
            _field("bank_last_five", "本人帳戶末五碼", required=True, sensitive=True, help_text="完整帳戶仍以校務資訊系統資料為準"),
            _field("subsidy_program", "補助計畫", required=True, field_type=ApplicationFieldType.SELECT, options=("長庚大學領航者補助", "教育部學海惜珠", "其他")),
        ],
        source_url=PREDEPARTURE_SOURCE_URL,
        copies=2,
        destinations=("長庚大學國際事務處",),
        signatures=("學生本人親筆簽名（每份都要）",),
        conditional_note="金額與日期依官方要求保留空白，收到承辦人通知後再辦理。",
        flags=("subsidy",),
        version="2026-10-03",
    ),
    _template(
        "administrative-contract",
        "出國研修補助行政契約資料表",
        "補助行政契約",
        category="補助",
        stage="補助核定後",
        description="把契約共用資料一次填入並產生一式三份；學生簽署後送國際處辦理學校蓋印。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "college", "department", "email", "phone"),
            _field("id_number", "身分證字號", required=True, profile="id_number", sensitive=True),
            _field("mailing_address", "通訊地址", required=True, profile="mailing_address", field_type=ApplicationFieldType.TEXTAREA, max_length=500),
            _field("overseas_institution", "研修學校", required=True),
            _field("destination_country", "研修國家", required=True),
            _field("study_period", "研修期間", required=True),
            _field("subsidy_program", "補助計畫", required=True, field_type=ApplicationFieldType.SELECT, options=("長庚大學領航者補助", "教育部學海惜珠", "其他")),
            _field("approved_amount", "核定補助金額", required=True, field_type=ApplicationFieldType.NUMBER),
        ],
        source_url=PREDEPARTURE_SOURCE_URL,
        copies=3,
        destinations=("長庚大學國際事務處（辦理用印）",),
        signatures=("學生親筆簽名（每份都要）",),
        stamps=("長庚大學用印",),
        flags=("subsidy",),
        conditional_note="依實際獲核定的補助類型選用國際處提供的最新版契約（長庚大學領航者補助作業要點行政契約書，或教育部學海惜珠之行政契約書）。",
        version="2026-10-03",
    ),
    _template(
        "arrival-checkin",
        "抵達國外報到資料表",
        "抵達國外報到",
        category="海外期間",
        stage="抵達後 14 天內",
        description="整理抵達日期、當地地址與緊急聯絡方式，再填入長庚公告的抵達國外報到表。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "email", "phone"),
            _field("overseas_institution", "海外學校", required=True),
            _field("arrival_date", "抵達日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("overseas_address", "海外住宿地址", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=500),
            _field("local_phone", "當地電話", required=True, field_type=ApplicationFieldType.TEL),
            _field("emergency_contact", "緊急聯絡人", required=True, profile="emergency_contact"),
            _field("emergency_phone", "緊急聯絡電話", required=True, profile="emergency_phone", field_type=ApplicationFieldType.TEL),
        ],
        source_url=FLOW_SOURCE_URL,
        destinations=("長庚抵達國外報到線上表單", "學生自存備份"),
        conditional_note="須於抵達國外後 14 天內完成官方線上表單。",
    ),
    _template(
        "semester-report",
        "海外研修學期／學季報告",
        "學期／學季報告",
        category="海外期間",
        stage="海外研修期間",
        description="一年以上研修者在第一學期／學季結束後整理課程、生活與進度，產生上傳用報告。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "department"),
            _field("overseas_institution", "海外學校", required=True),
            _field("reporting_period", "報告期間", required=True),
            _field("courses_summary", "本期修課與學習進度", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=4500),
            _field("life_summary", "生活與適應狀況", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=3500),
            _field("issues_and_support", "遇到的問題與需要協助事項", field_type=ApplicationFieldType.TEXTAREA, max_length=2500),
            _field("activity_photos", "照片與圖說", field_type=ApplicationFieldType.FILES, help_text="最多 4 張，產生 PDF 時會排入報告", max_files=4),
        ],
        source_url=FLOW_SOURCE_URL,
        destinations=("長庚海外研修報告線上表單",),
        flags=("full_year",),
        conditional_note="就讀一學年以上者，第一學期／學季結束後 30 天內完成。",
    ),
    _template(
        "return-report",
        "出國研修返國心得與成果報告",
        "返國成果報告",
        category="返國",
        stage="返國後",
        description="把海外期間累積的筆記、照片與影片連結整理成可上傳及列印的返國成果報告。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "department"),
            _field("overseas_institution", "海外學校", required=True),
            _field("study_period", "研修期間", required=True),
            _field("courses_summary", "修課與學習成果", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=4500),
            _field("life_summary", "生活與文化適應", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=3500),
            _field("reflection", "心得與給學弟妹的建議", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=4500),
            _field("video_url", "心得影片連結", field_type=ApplicationFieldType.TEXT),
            _field("activity_photos", "照片與圖說", field_type=ApplicationFieldType.FILES, help_text="最多 4 張，產生 PDF 時會排入報告", max_files=4),
        ],
        source_url=FLOW_SOURCE_URL,
        destinations=("長庚大學國際事務處", "學生個人備份"),
    ),
    _template(
        "credit-transfer",
        "返國學分採認資料表",
        "返國學分採認",
        category="返國",
        stage="返國後",
        description="整理海外成績、課綱與預選結果，方便向系所與教務單位辦理學分採認。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "college", "department", "degree_level"),
            _field("overseas_institution", "海外學校", required=True),
            _field("completed_courses", "已完成課程與成績", required=True, field_type=ApplicationFieldType.TEXTAREA, placeholder="每行：課號｜課名｜學分｜成績", max_length=5000),
            _field("requested_mapping", "申請採認方式", required=True, field_type=ApplicationFieldType.TEXTAREA, placeholder="每行：海外課程 → 長庚課程或選修學分", max_length=5000),
            _field("transcript_attachment", "海外正式成績單", required=True, field_type=ApplicationFieldType.FILES),
            _field("syllabus_attachment", "課綱／授課內容", required=True, field_type=ApplicationFieldType.FILES),
        ],
        source_url=FLOW_SOURCE_URL,
        copies=2,
        destinations=("系所／學程辦公室", "教務處註冊組或研教組"),
        signatures=("學生親筆簽名",),
        stamps=("系所審核", "教務單位核章"),
    ),
    _template(
        "short-term-application-2b0001001",
        "長庚大學補助學生參加境外短期學分課程申請表",
        "短期課程申請表",
        category="短期學分",
        stage="短期課程申請",
        description="依長庚正式 2B0001001 範本填入教師、課程、海外機構、補助與學生名冊資料。",
        fields=[
            _field("application_date", "申請日期", required=True, field_type=ApplicationFieldType.DATE),
            _field("teacher_name", "申請教師姓名", required=True),
            _field("teacher_unit", "申請單位", required=True),
            _field("overseas_course_name", "境外課程名稱", required=True),
            _field("cgu_course_name", "本校課程名稱", required=True),
            _field("course_start_date", "課程開始日", required=True, field_type=ApplicationFieldType.DATE),
            _field("course_end_date", "課程結束日", required=True, field_type=ApplicationFieldType.DATE),
            _field("institution_name_zh", "海外學校／機構中文名稱", required=True),
            _field("institution_name_en", "海外學校／機構英文名稱", required=True),
            _field("institution_country", "國家", required=True),
            _field("contact_name", "海外聯絡人", required=True),
            _field("contact_phone", "海外聯絡電話", required=True, field_type=ApplicationFieldType.TEL),
            _field("contact_email", "海外聯絡 Email", required=True, field_type=ApplicationFieldType.EMAIL),
            _field("institution_address", "海外機構地址", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=700),
            _field("student_count", "參與學生人數", required=True, field_type=ApplicationFieldType.NUMBER),
            _field("airfare_per_student", "每位學生機票補助預估", required=True, field_type=ApplicationFieldType.NUMBER),
            _field("total_subsidy", "全團補助總額（新台幣）", required=True, field_type=ApplicationFieldType.NUMBER),
            _field("student_roster", "學生名冊", required=True, field_type=ApplicationFieldType.TEXTAREA, placeholder="每行：姓名｜學號｜系別｜生理性別｜Email（最多 5 人）", max_length=3000),
        ],
        source_url=SHORT_TERM_SOURCE_URL,
        destinations=("長庚大學國際事務處",),
        signatures=("申請教師簽名",),
        stamps=("申請單位核章",),
        program_types=("short_term_credit",),
        official_layout=True,
        official_form_number="2B0001001",
        official_file_name="2B0001001_長庚大學補助學生參加境外短期學分課程申請表.docx",
        version="2025-10-28",
    ),
    _template(
        "short-term-plan-2b0001002",
        "長庚大學補助學生參加境外短期學分課程計畫書",
        "短期課程計畫書",
        category="短期學分",
        stage="短期課程申請",
        description="依長庚正式 2B0001002 範本填入動機、執行方式、遴選資格、成果與返國義務。",
        fields=[
            _field("motivation", "動機與目標", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=3500),
            _field("implementation", "執行方式、時間、地點", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=3500),
            _field("selection_criteria", "學生遴選資格", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=2800),
            _field("expected_outcomes", "預期成效", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=2800),
            _field("return_obligations", "學生返國義務", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=2800),
            _field("other_information", "其他資料", field_type=ApplicationFieldType.TEXTAREA, max_length=2000),
        ],
        source_url=SHORT_TERM_SOURCE_URL,
        destinations=("長庚大學國際事務處",),
        program_types=("short_term_credit",),
        official_layout=True,
        official_form_number="2B0001002",
        official_file_name="2B0001002_長庚大學補助學生參加境外短期學分課程計畫書.docx",
        version="2025-10-28",
    ),
    _template(
        "short-term-guardian-consent-2b0001003",
        "長庚大學補助學生參加境外短期學分課程家長或監護人同意書",
        "短期課程家長同意書",
        category="短期學分",
        stage="短期課程申請",
        description="依長庚正式 2B0001003 範本填入學生、監護人、課程日期與海外機構，簽名欄保持空白。",
        fields=[
            *_profile_subset("student_name_zh", "student_id", "college", "department", "year_level"),
            _field("guardian_name", "家長／監護人姓名", required=True, profile="guardian_name"),
            _field("guardian_relation", "與學生關係", required=True, profile="guardian_relation"),
            _field("guardian_id_number", "家長／監護人身分證字號", required=True, profile="guardian_id_number", sensitive=True),
            _field("course_start_date", "課程開始日", required=True, field_type=ApplicationFieldType.DATE),
            _field("course_end_date", "課程結束日", required=True, field_type=ApplicationFieldType.DATE),
            _field("overseas_institution", "海外學校／機構", required=True),
        ],
        source_url=SHORT_TERM_SOURCE_URL,
        destinations=("長庚大學國際事務處",),
        signatures=("家長或監護人親筆簽名", "簽署日期"),
        program_types=("short_term_credit",),
        official_layout=True,
        official_form_number="2B0001003",
        official_file_name="2B0001003_長庚大學補助學生參加境外短期學分課程家長或監護人同意書.docx",
        version="2025-10-28",
    ),
    _template(
        "short-term-report-2b0001004",
        "長庚大學補助學生參加境外短期學分課程報告",
        "短期課程成果報告",
        category="短期學分",
        stage="短期課程返國後",
        description="依長庚正式 2B0001004 範本填入課程、活動、成果、心得、照片圖說及影片連結。",
        fields=[
            *_profile_subset("student_name_zh", "student_id"),
            _field("cgu_course_name", "本校課程名稱", required=True),
            _field("overseas_institution", "學校／機構／企業名稱", required=True),
            _field("course_start_date", "課程開始日", required=True, field_type=ApplicationFieldType.DATE),
            _field("course_end_date", "課程結束日", required=True, field_type=ApplicationFieldType.DATE),
            _field("activities", "課程經過及活動", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=4500),
            _field("outcomes", "課程成果", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=3500),
            _field("reflection", "心得與建議", required=True, field_type=ApplicationFieldType.TEXTAREA, max_length=4500),
            _field("video_url", "1 分鐘影片雲端連結", required=True),
            _field("activity_photos", "至少 4 張照片與圖說", required=True, field_type=ApplicationFieldType.FILES, help_text="選擇 4 張照片；系統會排入正式報告", min_files=4, max_files=4),
            _field("other_information", "其他", field_type=ApplicationFieldType.TEXTAREA, max_length=1800),
        ],
        source_url=SHORT_TERM_SOURCE_URL,
        destinations=("長庚大學國際事務處",),
        program_types=("short_term_credit",),
        official_layout=True,
        official_form_number="2B0001004",
        official_file_name="2B0001004_長庚大學補助學生參加境外短期學分課程報告.docx",
        version="2025-10-28",
    ),
]


def _ntpu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    if template.id.startswith("short-term-"):
        return None
    replacements = (
        ("長庚大學", "國立臺北大學"),
        ("長庚", "臺北大學"),
        ("抵達後 14 天內", "抵達後 1 個月內"),
    )

    def replace(value: str) -> str:
        for original, updated in replacements:
            value = value.replace(original, updated)
        return value

    updates: dict[str, Any] = {
        "title": replace(template.title),
        "short_title": replace(template.short_title),
        "description": replace(template.description),
        "stage": replace(template.stage),
        "source_url": NTPU_EXCHANGE_GUIDELINES_URL,
        "destinations": [replace(value) for value in template.destinations],
        "signatures": [replace(value) for value in template.signatures],
        "stamps": [replace(value) for value in template.stamps],
        "conditional_note": replace(template.conditional_note) if template.conditional_note else None,
        "fields": [
            field.model_copy(
                deep=True,
                update={
                    "label": replace(field.label),
                    "placeholder": replace(field.placeholder) if field.placeholder else None,
                    "help_text": replace(field.help_text) if field.help_text else None,
                    "options": (
                        ["教育部學海飛颺", "教育部學海惜珠", "其他"]
                        if field.id == "subsidy_program"
                        else [replace(option) for option in field.options]
                    ),
                },
            )
            for field in template.fields
        ],
        "official_layout": False,
        "official_form_number": None,
        "official_file_name": None,
        "official_download_url": None,
        "version": "116學年度",
        "source_checked_at": NTPU_SOURCE_CHECKED_AT,
    }
    ntpu_overrides: dict[str, dict[str, Any]] = {
        "guardian-consent": {
            "description": "如合作校或個別計畫要求家長同意，可先整理簽署資料。",
            "destinations": ["學生自存備份"],
            "conditional_note": "臺北大學 116 學年度校級甄選初審的必繳清單未列家長同意書。",
        },
        "exchange-application-data": {
            "description": "整理臺北大學赴外交換線上申請所需的個人、成績、語言與志願資料；正式送出仍須在校方系統完成並上傳簽名申請表。",
            "destinations": ["臺北大學赴外交換生線上申請系統", "指定文件上傳表單", "學生自存備份"],
        },
        "guardian-consent": {
            "stage": "校內甄選通過後",
            "description": "獲校內推薦後，依國際處通知整理家長同意資料並完成親筆簽名。",
            "destinations": ["國立臺北大學國際事務處", "學生自存備份"],
        },
        "study-plan": {
            "description": "依所選語組撰寫交換研修計畫，包含學習背景、申請動機與未來研修規劃；A4 自由格式，最多 5,000 字。",
        },
        "selection-consent": {
            "title": "校內甄選錄取確認資料表",
            "short_title": "錄取確認",
            "stage": "校內甄選通過後",
            "description": "依國際處通知確認接受或放棄分發結果；接受後不得自行更換合作校。",
        },
        "course-preapproval": {
            "title": "出國選課行前申請資料表",
            "short_title": "出國選課行前申請",
            "description": "出國前先整理預計修課與學分採認方向，送系所及相關單位核章；返國後仍須依正式成績單與課程大綱辦理採認。",
        },
        "predeparture-notice": {
            "title": "出國前行程與緊急聯絡資料表",
            "short_title": "行前聯絡資料",
            "stage": "出國前",
            "description": "出國前整理航班、住宿、保險與緊急聯絡資料，作為個人行前檢查及臨時聯繫備份。",
            "destinations": ["學生自存備份"],
            "conditional_note": "此為準備工具；是否須另向校方通報，以國際處當期通知為準。",
        },
        "arrival-checkin": {
            "stage": "抵達後 1 個月內",
            "description": "抵達合作校 1 個月內回報當地聯絡資料與生活狀況，建立緊急聯絡網。",
            "destinations": ["國立臺北大學國際事務處", "學生自存備份"],
        },
        "return-report": {
            "description": "返國 1 個月內整理交換心得與成果，依國際處指定方式繳交。",
            "destinations": ["國立臺北大學國際事務處", "學生個人備份"],
        },
    }
    updates.update(ntpu_overrides.get(template.id, {}))
    return template.model_copy(deep=True, update=updates)


def _ntu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理臺大116-1校級甄選個人資料與附件；正式報名須在校方甄選系統完成。學士生以學年GPA至少2.44或班排前50%擇一符合，研究生無校內成績門檻。",
        "study-plan": "撰寫臺大出國交換計畫書：中／英文、A4兩面、至少500字；履歷另備A4兩面。正式附件以當期簡章為準。",
        "course-preapproval": "整理預計修課、課程大綱與學分採認問題，向臺大所屬系所確認；這份準備表不代替校方正式表格。",
        "predeparture-notice": "整理航班、住宿、保險與緊急聯絡資料；正式繳交內容與期限依臺大當期行前通知。",
        "return-report": "整理交換學習與生活成果；正式心得格式、繳交方式與期限依臺大當期返國及補助通知。",
        "credit-transfer": "整理合作校成績單、課程大綱與學分採認需求；採認須依臺大所屬系所及教務規定辦理。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺灣大學").replace("長庚", "臺大")
        if isinstance(value, list):
            return [adapt(item) for item in value]
        if isinstance(value, dict):
            return {key: adapt(item) for key, item in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    language_groups = ["一般組", "日語組", "德語組", "法語組", "韓語組", "西語組", "中語組"]
    english_tests = ["TOEFL iBT（舊制120分）", "TOEFL iBT（新制6分）", "IELTS Academic", "GEPT", "BESTEP"]
    substitutes = ["母語證明（須先洽國際處）", "國外前一學位證明（須先洽國際處）"]
    group_tests = {
        "一般組": english_tests + ["其他簡章列明語言證明"] + substitutes,
        "日語組": ["JLPT"] + substitutes,
        "德語組": ["德語檢定", "FLPT（德語）"] + english_tests + substitutes,
        "法語組": ["法語檢定", "FLPT（法語）"] + english_tests + substitutes,
        "韓語組": ["TOPIK", "KLAT"] + english_tests + substitutes,
        "西語組": ["西語檢定", "FLPT（西語）"] + english_tests + substitutes,
        "中語組": ["TOCFL", "HSK"],
    }
    if template.id == "exchange-application-data":
        payload["fields"][0:0] = [
            _field("language_group", "臺大甄選語組", required=True,
                   field_type=ApplicationFieldType.SELECT, options=language_groups).model_dump(mode="json"),
            _field("international_degree_student", "是否為國際學位生", required=True,
                   field_type=ApplicationFieldType.SELECT, options=["否", "是"],
                   help_text="中語組一般申請者無校內語檢要求；國際學位生須提供TOCFL或HSK。合作校要求另查。").model_dump(mode="json"),
        ]
    for field in payload["fields"]:
        if field["id"] == "academic_average":
            field.update({"label": "適用學年GPA或班排名", "field_type": "text", "required": False,
                          "help_text": "學士生填名次證明上的GPA或前幾%；研究生可留空。此欄不用百分制平均代替GPA。"})
        if field["id"] in {"language_test", "language_score", "language_result_date"}:
            field["required"] = False
            field["required_when"] = [
                {"language_group": language_groups[:-1]},
                {"language_group": ["中語組"], "international_degree_student": ["是"]},
            ]
        if field["id"] == "language_test":
            field["options"] = list(dict.fromkeys(test for tests in group_tests.values() for test in tests))
            field["options_by_field"] = {"language_group": group_tests}
            field["help_text"] = "依116-1簡章第4個PDF頁的語組規定；TOEIC及Duolingo不列為臺大校內英語證明。替代證明須於報名前洽國際處，合作校仍可能要求語檢。"
        if field["id"] == "language_score":
            field["label"] = "語言成績／級別／替代證明說明"
        if field["id"] == "language_result_date":
            field["label"] = "實際考試日期／替代證明日期"
            field["help_text"] = "英語檢定須於2025-05-01（含）後考試取得；填實際考試日，預計取得日不能充作有效證明。替代證明填文件日期，效力須先洽國際處。"
    if template.id == "exchange-application-data":
        payload["fields"].append(_field("language_planned_result_date", "預計取得語檢成績日（規劃用）",
            field_type=ApplicationFieldType.DATE, help_text="僅供個人規劃，不代替實際考試日期或正式語言證明。").model_dump(mode="json"))
    payload.update({
        "description": descriptions[template.id], "stage": {
            "predeparture-notice": "出國前（依當期通知）", "return-report": "返國後（依當期通知）",
        }.get(template.id, "申請與文件準備（依當期通知）"),
        "source_url": NTU_GUIDELINES_URL, "source_checked_at": NTU_SOURCE_CHECKED_AT,
        "official_layout": False, "official_form_number": None, "official_file_name": None,
        "official_download_url": None, "version": "116-1準備工具-2026-10-08.3",
        "destinations": ["學生自存備份"], "signatures": [], "stamps": [],
        "conditional_note": "此為個人準備工具；正式表格、簽章、送件與期限以臺大當期系統及通知為準。系所推薦表由校方系統產生，研究生推薦信由系統邀請教授完成。",
    })
    return ApplicationDocumentTemplate.model_validate(payload)


def _ncu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理中央116-1個人資料與校內附件；正式報名須完成校方線上申請、列印簽核及系所紙本繳件。大學部平均60分、研究生70分，在職專班可申請但無研修獎學金。",
        "study-plan": "個人研修與選課規劃工具；中央116-1校內必繳清單沒有列研修計畫。外校若要求，須依該校格式另備。",
        "course-preapproval": "出發前向中央所屬系所確認學分採認；依外校修課規定，無規定時至少兩門且一門專業課。學則另規定兩門或六學分，須分別核對。",
        "predeparture-notice": "出國前兩週完成中央行前程序單並繳文件；自行辦理護照、簽證、足額醫療／意外／急難救助保險及役男許可。此工具不代替中央正式表格。",
        "return-report": "返國後一週內填中央返校程序單；心得須WORD電子檔800–1500字並至少四張照片。此工具協助草擬，正式程序單須依國際處通知取得。",
        "credit-transfer": "整理外校原始成績證明與課程資料；依中央系所規定於畢業前完成採認，延畢生另核對校際選課兩階段程序及學雜費。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str): return value.replace("長庚大學", "國立中央大學").replace("長庚", "中央")
        if isinstance(value, list): return [adapt(x) for x in value]
        if isinstance(value, dict): return {k:adapt(v) for k,v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "degree_level" and field["options"]:
            field["options"] = list(dict.fromkeys([*field["options"], "在職碩士班"]))
        if field["id"] == "class_rank_percent":
            field["help_text"] = "中央校內須中文成績名次證明；本欄僅整理資料，不替代正式文件。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT", "TOEFL ITP（第4頁；與第6頁PBT差異須確認）", "IELTS Academic", "GEPT（複試通過）", "TOEIC（聽讀）", "Linguaskill（實用組）", "BESTEP", "志願校接受之第三外語檢定"]
            field["help_text"] = "校內必繳正式外語檢定成績，不限分數級數；英文檢定须兩年內有效。簡章第4頁列ITP、第6頁列PBT，先向國際處確認。合作校規定之語檢另查，提名前須具備。"
        if field["id"] == "language_result_date":
            field["label"] = "實際考試日期"
            field["field_type"] = "date"
            field["help_text"] = "填已發生的實際考試日期；正式英檢在校內申請及外校送件時均須有效。預計日期或網路截圖不能代替校內必繳正式成績。"
    payload.update(description=descriptions[template.id], source_url=NCU_GUIDELINES_URL,
        source_checked_at=NCU_CHECKED_AT, official_layout=False, official_form_number=None,
        official_file_name=None, official_download_url=None, default_copies=1, signatures=[], stamps=[],
        stage={"predeparture-notice":"出國前兩週", "return-report":"返國後一週"}.get(template.id,"申請與文件準備"),
        version="116-1準備工具-2026-10-08.1", destinations=["學生自存備份"],
        conditional_note="此為個人準備工具；中央正式申請表由系統列印完成簽核。家長／個資同意書請用中央現行下載檔。校內文件與外校文件分開，份數與其他正式表格依承辦通知。")
    return ApplicationDocumentTemplate.model_validate(payload)


def application_field_required(field: ApplicationFormField, values: dict[str, Any]) -> bool:
    return field.required or any(
        all(str(values.get(key, "")) in allowed for key, allowed in clause.items())
        for clause in field.required_when
    )


def _ncu_language_validation(template: ApplicationDocumentTemplate, values: dict[str, Any]) -> dict[str, str]:
    if template.source_url != NCU_GUIDELINES_URL or template.id != "exchange-application-data":
        return {}
    errors = {}
    test = str(values.get("language_test") or "")
    allowed = next(field.options for field in template.fields if field.id == "language_test")
    if test and test not in allowed:
        errors["language_test"] = "請依中央116-1正式語檢種類選擇；外校接受的其他測驗不能直接取代校內必繳證明。"
    actual = str(values.get("language_result_date") or "")
    if actual:
        try:
            date = datetime.strptime(actual, "%Y-%m-%d").date()
            today = datetime.now(timezone.utc).date()
            if date > today:
                errors["language_result_date"] = "須填已發生的實際考試日期；預計日期不能代替正式語檢成績。"
            elif test and test != "志願校接受之第三外語檢定":
                try:
                    expiry = date.replace(year=date.year + 2)
                except ValueError:
                    expiry = date.replace(year=date.year + 2, day=28)
                if expiry < today:
                    errors["language_result_date"] = "英文檢定已超過中央兩年效期；實際送件當日亦須有效，請備妥正式成績。"
        except ValueError:
            errors["language_result_date"] = "請填有效的實際考試日期。"
    return errors


def _ntu_language_validation(template: ApplicationDocumentTemplate, values: dict[str, Any]) -> dict[str, str]:
    if template.source_url != NTU_GUIDELINES_URL or template.id != "exchange-application-data":
        return {}
    errors = {}
    test = str(values.get("language_test") or "")
    group = str(values.get("language_group") or "")
    for field in template.fields:
        if field.id in {"language_group", "international_degree_student"} and values.get(field.id) and values[field.id] not in field.options:
            errors[field.id] = "請選擇清單中的有效身分／語組。"
    test_field = next(field for field in template.fields if field.id == "language_test")
    allowed = test_field.options_by_field["language_group"].get(group, test_field.options)
    if test and test not in allowed:
        errors["language_test"] = "此語檢種類不適用所選臺大甄選語組；請依簡章提供證明。"
    if test in {"TOEFL iBT（舊制120分）", "TOEFL iBT（新制6分）", "IELTS Academic", "GEPT", "BESTEP"}:
        actual = str(values.get("language_result_date") or "")
        if actual:
            try:
                exam_date = datetime.strptime(actual, "%Y-%m-%d").date()
                if not datetime(2025, 5, 1).date() <= exam_date <= datetime.now(timezone.utc).date():
                    errors["language_result_date"] = "須填2025-05-01（含）後且已發生的實際考試日期；預計日期不具證明效力。"
            except ValueError:
                errors["language_result_date"] = "請填有效的實際考試日期。"
    return errors


def _fju_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理輔大出國交換個人基本資料、志願學校（最多 5 校）、歷年學業成績（總平均達 70 分或系排名前 50%）及外語能力檢定資料；正式送件須完成 Google 線上報名表並將系主任與院長簽章之紙本申請表送交耕莘樓 A113 國際學生中心。",
        "study-plan": "撰寫輔大校內甄選必繳之讀書計畫（Study Plan）與自傳（A4 雙面列印、不超過 2 頁／4 面；外語組以英文或交換國語言撰寫、日語組以日文或英文撰寫、中語組以中文撰寫）。",
        "course-preapproval": "出國前規劃於接待姊妹校修習之科目與學分（依輔大實施辦法第 10 條，每學期至少應修習相當於輔大 2 學分以上之科目），並先與所屬系所確認學分抵免原則。",
        "predeparture-notice": "錄取後確認繳交保證金 NT$10,000（大陸中語組免繳）、辦理接待校入學許可、學生簽證、海外醫療及意外保險與輔大在學註冊繳費。",
        "return-report": "返國後 1 個月內應繳交 2,000 字以上之交換學習心得報告與外校正式成績單，以辦理學分抵免及無息退還保證金。",
        "credit-transfer": "返國後檢附接待姊妹校核發之正式成績單與課程大綱，向所屬系所及教務處辦理國外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "天主教輔仁大學").replace("長庚", "輔大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "輔大校內須檢附含歷年學業總平均及系排名百分比之中文歷年成績單正本（總平均達 70 分或系排名前 50%）。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（不接受 Home Edition）", "IELTS Academic", "JLPT（N1–N4）", "TOPIK", "DELF / DALF / TCF（法語）", "Goethe / TestDaF（德語）", "DELE（西語）", "TOEIC（僅供部分學校或換分參考）", "中語組免附外語檢定"]
            field["help_text"] = "英語組基本門檻為 TOEFL iBT 79 或 IELTS 6.0；外語組語檢成績佔甄選總分 25%（依 labelID=44 換分表 40–100 分計算）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://iscoie.fju.edu.tw/generalServices.jsp?labelID=43",
        source_checked_at=FJU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number=None,
        official_file_name=None,
        official_download_url=None,
        default_copies=1,
        signatures=["申請學生簽名", "系主任簽章", "學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=[],
        stage={"predeparture-notice": "出國前準備", "return-report": "返國後一個月內"}.get(template.id, "校內甄選收件（A4左上角裝訂）"),
        version="116-1準備工具-2026-10-16.1",
        destinations=["耕莘樓 1 樓 A113 室（國際學生中心）", "學生自存備份"],
        conditional_note="此為個人準備工具；請先完成輔大 Google 線上報名表並使用國際學生中心當期公告之正式申請表、保證書與個資同意書，依序排列於左上角裝訂（勿用資料夾）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _scu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理東吳大學 116 學年度校級赴外／赴陸交換及自費研修之個人基本資料、志願序（最多 6 個志願，含學校與學期）、累計班排名／歷年平均成績及外語檢定資料；正式申請須於 2026/11/16 中午 12:00 前登入 https://api.sys.scu.edu.tw/exchange/Login.aspx 完成線上填報與 PDF 上傳（免交紙本）。",
        "study-plan": "撰寫東吳校內甄選必繳之自傳或履歷（約 2,000 字）與一校一份之交換研修動機及讀書計畫（各約 2,000 字以內；赴外交換須同時填寫中文 Form A 與外文 Form B 並依志願序將所有中文表格排在前、外文在後合併為單一 PDF；赴陸交換使用中文表格）。",
        "course-preapproval": "出國前規劃於接待協議校修習之科目（依東吳《學生出境期間有關學業及學籍處理辦法》，於境外每學期至少應修習 1 門課程；歐洲 2 個 ECTS 約等於東吳 1 學分），並先與所屬學系確認抵免原則。",
        "predeparture-notice": "獲推薦名單公告後 1 週內繳交家長親筆簽名之「東吳大學學生赴協議學校交換研習確認書」與保證金 NT$5,000，並辦理外校入學申請、學生簽證、海外保險與東吳日間部全額學雜費註冊。",
        "return-report": "交換結束返臺後 1 個月內應繳交 1,500–2,000 字之交換研習心得報告並分享經驗，且於開學 1 週內完成學分抵免（或申請不抵免學分）程序，始得無息退還保證金 NT$5,000。",
        "credit-transfer": "交換結束返臺後，至遲應於開學 1 週內檢附外校成績單與課程大綱完成抵免簽核手續（無須抵免學分者亦須辦理「申請不抵免學分」簽核）。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "東吳大學").replace("長庚", "東吳")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "東吳大學部累計班排名須達前 85% 以內（學業採計：歷年平均×45%＋(1－累計班排名百分比)×100×55%）；碩博班入學後總平均須達 80 分以上；操行須達 80 分以上。舊生由國際處統一向電算中心查核，免自行上傳成績單。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT / ITP", "IELTS Academic", "JLPT（N1–N3，2024/01/31後核發）", "TOEIC（不接受校園考）", "TOPIK（韓檢）", "DELF / DALF / TCF（法語）", "Goethe / TestDaF（德語）", "DELE（西語）", "赴大陸交換免附外語檢定"]
            field["help_text"] = "赴外交換須符合《116學年度校級赴外交換學校一覽表》目標學校任一語檢門檻（英歐語須為 2025/01/31 後核發、JLPT 為 2024/01/31 後核發，不接受多益校園考）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://icae.scu.edu.tw/zh-hant/outbound-exchange/itnl/AYapply",
        source_checked_at=SCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number=None,
        official_file_name=None,
        official_download_url=None,
        default_copies=1,
        signatures=["家長／監護人簽名", "申請學生簽名"] if template.id == "predeparture-notice" else [],
        stamps=[],
        stage={"predeparture-notice": "錄取確認（1週內繳交確認書與保證金）", "return-report": "返臺後一個月內", "credit-transfer": "返臺開學一週內"}.get(template.id, "線上申請系統 PDF 上傳（免交紙本）"),
        version="116準備工具-2026-10-16.1",
        destinations=["東吳赴外交換線上申請系統（https://api.sys.scu.edu.tw/exchange/Login.aspx）", "國際與兩岸事務中心（雙溪 A313 / 城中 2110）"],
        conditional_note="此為個人準備工具；東吳校內甄選採全線上申請（免交紙本），各類文件請合併為單一 PDF 檔（上限 5MB，檔名僅限中英數字符號）上傳至 https://api.sys.scu.edu.tw/exchange/Login.aspx 。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntnu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺灣師範大學 116-1（2027 春季出國）校級赴外交換生甄選之個人資料、志願序（四語組擇一組別報名，最多選填 10 個志願）、歷年成績與全英語授課（EMI）修課紀錄、語言檢定及報名費 NT$500 繳費收據；正式申請須於 2026/11/01–11/15 23:59:59 前登入 https://bds.oia.ntnu.edu.tw/bds/OE 完成線上填報與上傳（免繳紙本）。",
        "study-plan": "撰寫臺師大校級赴外交換必繳之「自傳與出國學習計畫」（合併為一份文件，占甄選總成績 20%；中文或外文撰寫、格式不限，線上上傳清單規定中英文合計須介於 500–5,000 字，建議加附外文版本約 500–2,500 字；簡章申請資料欄另載「一千字以上」，兩處規定不同時可寫滿 1,000 字以上並向國際處確認）。官方未規定內容項目，簡章 FAQ 說明重點是讓審查委員瞭解你的特質、背景、赴國外的研習計畫與自我期許。",
        "course-preapproval": "出國前規劃於接待姊妹校修習之科目（依臺師大簡章規定，赴外交換每學期至少須修習 2 門課程或 6 學分，歐洲 2 ECTS 折算臺師大 1 學分；赴大陸地區修習之學分不得採認或抵免師資培育職前教育專業課程學分）。",
        "predeparture-notice": "分發錄取後於系統完成線上確認（第 1 次分發 2026/12/11、第 2 次分發 12/15–12/18），並依姊妹校申請截止日準備外校入學申請文件、財力證明、護照、簽證與海外醫療及意外保險（確認錄取後無不可抗力放棄者須繳納 NT$5,000 行政手續費且在學期間不得再報名校級交換）。",
        "return-report": "交換期滿返國後 1 個月內於國際事務處系統上傳赴外交換學生返國心得報告及照片，並配合國際處經驗分享活動（若領取校內或教育部學海飛颺／惜珠獎助學金，須完成返國報告及核銷始撥付尾款）。",
        "credit-transfer": "交換期滿返國後，檢附接待姊妹校核發之正式成績單正本、修課大綱（Syllabus）及修課時數證明，依教務處與所屬系所規定辦理國外修習科目學分採認／抵免（大陸地區學分不得抵免師培專業課程）。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺灣師範大學").replace("長庚", "臺師大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "臺師大校級甄選「在校學業及相關表現」占 30%（含全英語授課 EMI 課程修習表現 5%：修滿 5 門以上得滿分 5%）；請準備教務處核發之最新歷年中文或英文成績單及名次證明。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（不採計 MyBest Scores）", "IELTS Academic", "JLPT（N1–N3）", "TOPIK（韓檢 2–6 級）", "TOEIC（僅部分學校採認）", "GEPT 全民英檢中高級以上", "DELF / DALF / TCF（法語）", "Goethe / TestDaF（德語）", "DELE（西語）", "中文組免附外語檢定"]
            field["help_text"] = "分「英歐語組、日語組、韓語組、中文組」四組擇一報名（語言能力占總成績 30%），須符合目標姊妹校於《116-1 赴外交換學校一覽表》所列標準，且不採計 TOEFL MyBest Scores 拼分成績。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://bds.oia.ntnu.edu.tw/api/v1/pt/dl?f=/pt/contents/2014100104/doc_OE116-1%20SPRING2027-1013.pdf",
        source_checked_at=NTNU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number=None,
        official_file_name=None,
        official_download_url=None,
        default_copies=1,
        signatures=["申請學生簽名", "系所主管核章（线上列印申請表後簽核上傳）"] if template.id == "exchange-application-data" else [],
        stamps=[],
        stage={"predeparture-notice": "分發確認與外校提名送件", "return-report": "返國後一個月內", "credit-transfer": "返國開學後"}.get(template.id, "赴外交換生線上申請系統上傳（免交紙本）"),
        version="116-1準備工具-2026-10-16.1",
        destinations=["臺師大赴外交換生線上申請系統（https://bds.oia.ntnu.edu.tw/bds/OE）", "國際事務處學術合作組"],
        conditional_note="此為個人準備工具；臺師大校級赴外交換甄選採全線上申請（免繳紙本），請於 2026/11/01–11/15 23:59:59 前於 https://bds.oia.ntnu.edu.tw/bds/OE 填寫並列印申請表經系所核章後連同各項證明與 NT$500 繳費收據掃描上傳。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _cycu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理中原大學 115-2（2027 春季出國）出國交換研修計畫之個人資料、志願學校、歷年學業成績（GPA 3.0 以上或班級排名前 30%；建築學系為前 50%）、外語能力檢定證明與保證人同意書資訊；正式申請須檢附導師、系主任、院長核章之校內申請表送交國際暨兩岸教育處（維澈樓 704 室）。",
        "study-plan": "撰寫中原大學出國交換甄選必繳之中文及英文讀書計畫（Study Plan）與中文及英文自傳，連同個人履歷表（CV）以國際處規定格式之電子檔寄送；官方資料未規定讀書計畫的內容項目或字數。非大陸地區的校內甄選面試表現占總成績 40%，其細項中讀書計畫占 20%。",
        "course-preapproval": "出國前規劃於接待姊妹校修習之科目（依中原大學《選送學生出國研習實施辦法》規定，出國交換期間每學期至少應修習二門科目或相當於中原大學六學分之課程，並填寫學生出國修習課程申請表經系所預審）。",
        "predeparture-notice": "通過校內甄選並獲推薦提名後，依姊妹校規定準備外校入學申請表、英文財力證明、有效護照、簽證、家長／保證人同意書及海外醫療與意外保險證明。",
        "return-report": "領取《中原大學學生赴海外姊妹校交換學習助學辦法》助學金者，須於返國後二週內向國際暨兩岸教育處提交研習成果報告書辦理核銷，並出席國際處辦理之交換生說明會；官方資料未公布心得報告的字數、照片或授權格式，請依國際處通知準備。",
        "credit-transfer": "交換期滿返國後，持接待姊妹校核發之正式成績單正本、修課大綱（Syllabus）及修課時數證明，依中原大學教務處與所屬學系規定辦理國外修習科目學分採認／抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "中原大學").replace("長庚", "中原")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "中原大學規定歷年學業總平均須達 GPA 3.0（平均 75 分）以上或班級排名前 30%（建築學系為歷年排名前 50% 且建築設計一～六均及格）；請檢附教務處核發之歷年中文與英文成績單正本（含排名百分比）。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT", "IELTS Academic", "TOEIC", "JLPT（N1–N4）", "TOPIK（韓檢 2–6 級）", "DELF / DALF / TCF（法語）", "Goethe / TestDaF（德語）", "DELE（西語）", "赴大陸交換免附外語檢定"]
            field["help_text"] = "申請國際及香港姊妹校須檢附兩年內有效之外語能力檢定證明，並符合《中原大學出國交換研修申請學校一覽表》與各校 Fact Sheet 標準；申請大陸地區姊妹校免附外語檢定。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.cycu.edu.tw/?p=6336",
        source_checked_at=CYCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number=None,
        official_file_name=None,
        official_download_url="https://oia.cycu.edu.tw/?page_id=2968&lang=zh",
        default_copies=1,
        signatures=["申請學生簽名", "家長／保證人簽章", "導師簽章", "系主任簽章", "院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=[],
        stage={"predeparture-notice": "外校提名與簽證保險準備", "return-report": "返國後二週內（領取助學金者）", "credit-transfer": "返國開學後"}.get(template.id, "校內申請表件送件（維澈樓 704 室）"),
        version="115-2準備工具-2026-10-16.1",
        destinations=["中原大學國際暨兩岸教育處（維澈樓 704 室）", "所屬學系／學院辦公室"],
        conditional_note="此為個人準備工具；中原大學正式出國交換申請表件請自 https://oia.cycu.edu.tw/?page_id=2968&lang=zh 下載，完成導師、系主任及院長核章後於截止日前送交國際暨兩岸教育處（維澈樓 704 室）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntust_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺灣科技大學 116-1（2027 秋季班）赴海外交換學生計畫甄選簡章（_中文_20260915.pdf）暨 115-2（2027 春季班）海外與大陸地區交換生甄選之個人資料、志願序、歷年成績與名次證明（海外交換須全班前 70%；大陸交換須大學部平均 75 分、研究所 80 分以上）及外語檢定成績（語言能力占總成績 60%、在校成績占 20%、課外表現占 20%）。",
        "study-plan": "撰寫臺科大出國交換甄選必繳之出國學習計畫書（Study Plan）與自傳（歐美亞澳簡章：中、英文讀書計畫與中、英文自傳各一份，格式不拘、每份約 1–2 頁；計畫書可針對特定國家或學校撰寫，亦可概述目前的學習規劃及交換期間與交換後的安排）。校內總積分僅計外語檢定 60%、在校學業 20%、課外表現證明 20%，計畫書與自傳不另計分。",
        "course-preapproval": "出國前規劃於接待姊妹校修習之科目（依臺科大《學生出國期間有關學業及學籍處理要點》規定，交換期間須維持臺科大在學學籍並依規定修課，返國後辦理學分採認抵免）。",
        "predeparture-notice": "放榜錄取後於期限內繳交《錄取資格確認書》（或放棄聲明書），並依國際處與姊妹校規定準備外校線上申請表、英文歷年成績單、英文在學證明、英文財力證明、護照、簽證與海外醫療保險。",
        "return-report": "交換期滿返國後 1 個月內，登入臺科大國際事務處出國交換學生心得分享系統（https://oia.ntust.edu.tw/p/404-1060-66857.php?Lang=zh-tw）填寫並上傳研修心得報告及照片，始得完成結案與獎學金尾款核銷。",
        "credit-transfer": "交換期滿返國後，檢附接待姊妹校核發之正式成績單正本、課程大綱（Syllabus）及學分時數證明，依臺科大教務處與所屬系所規定辦理國外修習科目學分採認／抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺灣科技大學").replace("長庚", "臺科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "臺科大海外交換規定歷年名次須在全班前 70% 以內（大陸地區交換為大學部歷年總平均 75 分以上、研究所 80 分以上）；在校學業成績占校內書審總分 20%。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT", "IELTS Academic", "TOEIC", "GEPT 全民英檢中級複試以上", "JLPT（N1–N2）", "TOPIK（韓檢 3–6 級）", "TestDaF / Goethe（德語 B1+）", "DELF / TCF（法語 B1+）", "DELE（西語 B1+）", "赴大陸交換免附外語檢定"]
            field["help_text"] = "語言能力占校內甄選總分 60%（基本門檻：TOEIC 550 / TOEFL iBT 57 / IELTS 4.0 / JLPT N2 / CEFR B1；校內獎學金門檻：TOEIC 750 / TOEFL iBT 79 / IELTS 6.0 / JLPT N2；第二外語達 B1 另加總分 1 分）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ntust.edu.tw/p/405-1060-62102,c9056.php?Lang=zh-tw",
        source_checked_at=NTUST_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number=None,
        official_file_name=None,
        official_download_url="https://oia.ntust.edu.tw/p/405-1060-62102,c9056.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生簽名", "指導教授簽名（研究生適用）", "系所主管核章"] if template.id == "exchange-application-data" else [],
        stamps=[],
        stage={"predeparture-notice": "錄取確認與外校提名送件", "return-report": "返國後一個月內", "credit-transfer": "返國開學後"}.get(template.id, "線上報名並列印申請表送交系所與國際處"),
        version="115-2準備工具-2026-10-16.1",
        destinations=["臺科大出國交換生報名系統", "國際事務處（國際大樓 IB-401）"],
        conditional_note="此為個人準備工具；臺科大出國交換生甄選須先完成線上報名並列印申請表，經系所（及指導教授）核章後連同備審資料於截止日前送交國際事務處。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _yzu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理元智大學 115-2（2027 春季班）出國暨赴大陸地區交換學生志願表（CF-01-R1）與申請表（CF-02-R3）之個人基本資料、志願學校（校級至多 2 志願、管院院級至多 2 志願）、歷年學業總平均與排名百分比（GPA 2.5 或平均 65 分以上）、外語能力檢定證明（校級第一階段校內評比為系排名 50%＋英文檢定 50%）及保證金 NT$5,000 繳費資訊。",
        "study-plan": "撰寫元智大學出國交換甄選之中英文讀書計畫（Study Plan；赴大陸交換須含 500 字以上中文讀書計畫）；說明會簡報與申請表勾選清單另列英文自傳及英文學習計畫書為複審文件，請向全球事務處確認當期要求。CF-02-R3 為《出國交換學生申請表》（須經導師／指導教授及系所主任簽章），並非研修計畫書。第一階段校內評比公式（系排名 50%＋英文檢定 50%）不含讀書計畫與自傳；官方未公布計畫內容項目與字數規定（大陸交換之 500 字除外）。",
        "course-preapproval": "出國前填寫《學生境外選課申請單》（表單編號 1-51），依元智大學《學生境外選課實施要點》規定，大學部每學期至少修習相當於元智大學 6 學分、研究生至少修習 1 門課（3 學分），並經所屬學系預審核可。",
        "predeparture-notice": "通過校內甄選放榜後繳交《錄取資格確認書》（CF-04），並依全球事務處與姊妹校規定準備外校線上申請表、英文歷年成績單、英文財力證明、有效護照、簽證與海外醫療及意外保險證明。",
        "return-report": "交換期滿返國後 2 週內，向全球事務處繳交 1,500 字以上之研修心得報告與 6 張照片，並完成學分抵免後，NT$5,000 保證金始全額無息退還；領取獎助學金者另須依切結書（CF-04）第十七條於回國後 14 日內繳交電子機票、來回登機證正本及對方學校學生證副本等文件（切結書第十條另規定交換期滿後兩個月內須返回元智大學，此為返校期限，並非心得報告期限）。",
        "credit-transfer": "交換期滿返國後，持接待姊妹校核發之正式成績單正本、修課大綱（Syllabus）及修課時數證明，連同原核准之《學生境外選課申請單》（表單 1-51）向教務處與所屬學系辦理國外修習科目學分採認／抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "元智大學").replace("長庚", "元智")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if template.id == "return-report" and field["id"] == "activity_photos":
            field["max_files"] = 6
            field["help_text"] = "學校要求 6 張照片；最多 6 張，產生 PDF 或 Word 時會排入報告"
        if field["id"] == "class_rank_percent":
            field["help_text"] = "元智大學規定歷年學業總平均須達 65 分或 GPA 2.5 以上（管理學院院級為 GPA 2.75 以上）；校級第一階段校內評比以系排名占 50%；請檢附教務處核發之歷年中文與英文成績單正本（含排名百分比）。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT", "IELTS Academic", "TOEIC", "JLPT（N1–N4）", "TOPIK（韓檢 1–6 級）", "DELF / DALF / TCF（法語）", "Goethe / TestDaF（德語）", "DELE（西語）", "赴大陸交換免附外語檢定"]
            field["help_text"] = "校級第一階段校內評比以英文檢定成績占 50%（基本門檻：TOEIC 550 / TOEFL iBT 57 / IELTS 4.5 / JLPT N4 / TOPIK 1級，且須符合各姊妹校申請門檻；管理學院院級為 TOEFL iBT 79 / IELTS 6.0 / TOEIC 750；赴大陸交換免附外語檢定）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://www.yzu.edu.tw/admin/ao/index.php/tw/2016-03-28-08-35-08/2016-05-06-03-07-02/1319-2026-09-09-02-40-50",
        source_checked_at=YZU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="CF-01-R1" if template.id == "exchange-application-data" else ("1-51" if template.id == "course-preapproval" else None),
        official_file_name=None,
        official_download_url="https://www.yzu.edu.tw/admin/ao/index.php/tw/2016-03-28-08-35-08/2016-04-21-01-33-53",
        default_copies=1,
        signatures=["申請學生簽名", "家長／監護人簽章", "導師／指導教授簽章", "系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=[],
        stage={"predeparture-notice": "錄取確認（CF-04）與外校提名送件", "return-report": "返國後 2 週內（辦理保證金退還）", "credit-transfer": "返國開學後"}.get(template.id, "線上填表並列印紙本送交全球事務處（七館 3 樓 R70306）"),
        version="115-2準備工具-2026-10-17.1",
        destinations=["元智大學全球事務處（七館 3 樓 R70306）", "管理學院國際事務辦公室（六館 R60404，管院院級適用）"],
        conditional_note="此為個人準備工具；元智大學正式出國交換申請表件（CF-01-R1、CF-02-R3 等）請自全球事務處表單下載區下載，完成導師及系主任核章並連同 NT$5,000 保證金繳費收據於截止日前送交全球事務處（R70306）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _fcu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理逢甲大學選送學生出國研修申請資訊簡表（oiasap 系統線上填報，至多 5 所志願學校）、家長同意書（附件一）、研究生指導教授同意書（附件三）、生輔組核章之在校獎懲紀錄、歷年成績單（GPA 3.0 以上）與外語檢定證明。",
        "study-plan": "撰寫逢甲大學出國研修簡章必繳之《研修計畫》（簡章附件二，中英文撰寫均可，字數至少 1,000 字；簡章要求分段詳述個人自傳、赴國外研修之動機、出國前於本校之研修學習計畫，及赴國外大學之研修學習計畫，有多個志願學校時請分校簡述）。",
        "course-preapproval": "規劃出國研修期間之選課清單與學分抵免預審（大學部一至三年級每學期至少 12 學分、大學部四年級至少 9 學分、碩博士班至少 3 學分；獲教育部學海飛颺／惜珠獎學金者須修讀至少 4 學分本科系相關專業課程）。",
        "predeparture-notice": "取得姊妹校正式入學許可（LOA）後 2 週內繳交保證金（獲獎助或學費互免交換生 NT$10,000、自費交換生 NT$5,000），並依國際事務處與姊妹校規定完成複審文件、宿舍申請、簽證及海外醫療及意外保險。",
        "return-report": "交換期滿返國後 1 個月內繳交 2,000 字以上之出國研習報告書，且修課及格率達 1/2 以上、學費互免／獲獎生完成每學期 50 小時（兩學期 100 小時）志工服務後，辦理保證金無息退還。",
        "credit-transfer": "交換期滿返國後，持接待姊妹校核發之正式成績單正本及修課大綱（Syllabus），依逢甲大學學生抵免學分辦法向所屬學系及教務處註冊課務組辦理學分抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "逢甲大學").replace("長庚", "逢甲")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "逢甲大學規定在校歷年總平均須達 GPA 3.0（含）以上（約 75 分以上），申請一學年學費互免交換者歷年系排名須達前 50%；初審時將依歷年系排名百分比自動審核「逢甲大學出國研修獎助學金」。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT", "IELTS Academic", "TOEIC", "JLPT（N1–N3）", "TOPIK（韓檢 1–6 級）", "DELF / DALF / TCF（法語）", "Goethe / TestDaF（德語）", "DELE（西語）", "赴大陸交換免附外語檢定"]
            field["help_text"] = "申請國際及香港地區必繳（須為 2024/10/01 後考試取得並符合 oiasap 系統各校門檻）；申請大陸地區免附外語檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.fcu.edu.tw/sap/introduction/",
        source_checked_at=FCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="附件一" if template.id == "exchange-application-data" else ("附件二" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oiasap.fcu.edu.tw/",
        default_copies=1,
        signatures=["申請學生簽名", "家長親筆簽名（附件一）", "指導教授親筆簽名（附件三，研究生適用）"] if template.id == "exchange-application-data" else [],
        stamps=["學務處生活輔導組（行政二館一樓）獎懲紀錄確認章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "取得入學許可 2 週內繳交保證金與複審送件", "return-report": "返國後 1 個月內（含 50 小時志工服務）", "credit-transfer": "返國開學後"}.get(template.id, "於 oiasap 系統（https://oiasap.fcu.edu.tw/）全線上無紙化上傳"),
        version="115-1準備工具-2026-10-17.1",
        destinations=["逢甲大學國際事務處（行政二館 3 樓 304 室）", "逢甲大學出國研修申請系統（https://oiasap.fcu.edu.tw/）"],
        conditional_note="此為個人準備工具；逢甲大學正式出國研修申請採全線上無紙化作業，請於申請期間登入 https://oiasap.fcu.edu.tw/ 填報並上傳家長同意書、1,000 字以上研修計畫、生輔組核章獎懲紀錄、歷年成績單及外語檢定證明。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nsysu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立中山大學出國交換學生甄選系統（https://partners.oia.nsysu.edu.tw/exchange/login/user/）線上申請資料、志願表、中文歷年成績單（須註明歷年班排名）、合格語言檢定證明與有利審查資料（上限 10 項）。",
        "study-plan": "撰寫國立中山大學出國交換簡章必繳之《研修計畫書》（占甄選總成績 20%；赴其他國家須含中、英文各 1 頁 A4 為限，赴日本須含中、日文各 1 頁 A4，赴中國大陸以中文 1–2 頁 A4 撰寫，詳述選課與研究規劃）。",
        "course-preapproval": "規劃出國交換期間之修課清單與學分採認預審（每學期至少修習並通過 2 門課程，含至少 1 門專業課程；學海惜珠／乘風萬里受獎生須通過至少 3 門課程，並依 18 授課小時抵免 1 學分原則辦理）。",
        "predeparture-notice": "於校內放榜後規定期限內登入系統點選「確認錄取」並上傳本人及家長／監護人簽署之《錄取確認書（保證人同意書）》，確認「西灣領航計畫」自動獎助資格（每月 NT$10,000–15,000），並依提名通知辦理姊妹校複審、宿舍、簽證與海外保險。",
        "return-report": "交換期滿返國後 2 個月內繳交返國報告書（含中文 1,500–2,000 字、英文 1,000–1,500 字心得及 4 張具圖說照片；赴中國者免附英文心得）及正式成績單查驗，以領取交換學生證明書及核銷獎助學金尾款。",
        "credit-transfer": "交換期滿返國後，持交換學校核發之正式成績單正本及修課大綱（Syllabus），依《國立中山大學處理交換學生選課及成績作業要點》（18 授課小時抵免 1 學分）向所屬系所及教務處註冊課務組辦理學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立中山大學").replace("長庚", "中山")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立中山大學出國交換書面審查採計「歷年班排名」（赴日本及其他國家占總分 30%、赴中國大陸占總分 60%，總成績未達 60 分不予錄取；碩一學生可以大學歷年成績單及班排名申請）。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（60+）", "IELTS Academic（5.0+）", "TOEIC（600+）", "Cambridge PET（154+）", "Duolingo（80+）", "BESTEP 培力英檢聽讀（170+）", "JLPT 日檢（N1–N5）", "DELF / Goethe / DELE（歐語 CEFR）", "赴中國大陸交換免附語檢"]
            field["help_text"] = "赴日本及其他國家語言能力占甄選總分 40%（須為報名截止日前 2 年內取得並符合交換校個別標準）；赴中國大陸本國籍學生免附語言檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.nsysu.edu.tw/p/405-1308-384608,c20621.php?Lang=zh-tw",
        source_checked_at=NSYSU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="志願表" if template.id == "exchange-application-data" else ("研修計畫書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://partners.oia.nsysu.edu.tw/exchange/login/user/",
        default_copies=1,
        signatures=["申請學生親筆簽名", "父親、母親或監護人親筆簽章（錄取確認書／保證人同意書）"] if template.id == "exchange-application-data" else [],
        stamps=[],
        stage={"predeparture-notice": "錄取公告後線上確認並上傳錄取確認書", "return-report": "返國後 2 個月內繳交雙語報告書與成績單", "credit-transfer": "返國開學後（18 授課小時抵免 1 學分）"}.get(template.id, "於出國交換學生甄選系統（https://partners.oia.nsysu.edu.tw/exchange/login/user/）全線上上傳 PDF"),
        version="116準備工具-2026-10-28.1",
        destinations=["國立中山大學國際事務處學生交換事務組（行政大樓 2 樓 2004 室）", "管理學院職涯發展暨國際交流辦公室（管院院級適用）"],
        conditional_note="此為個人準備工具；國立中山大學正式出國交換申請採全線上作業（2027-2028 其他國家與地區正式簡章 https://oia.nsysu.edu.tw/p/405-1308-384608,c20621.php?Lang=zh-tw ：11/3 9:00 至 11/17 17:00 開放系統申請、審核及補正至 11/20 17:00，交換校資訊和志願表 10/29 公布），請於各線報名期間登入 https://partners.oia.nsysu.edu.tw/exchange/login/user/ 填報並上傳志願表、中文歷年成績單、2025/03/01 後測驗之語檢證明、研修計畫書（113882831.doc）及有利審查資料（302391853.doc）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nchu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立中興大學出國計畫線上申請系統（https://oiawp.nchu.edu.tw/out-going-program-online-application/）應繳資料、交換學生申請表（海外最多 5 志願＋大陸最多 5 志願，經導師／指導教授及系主任／所長核章）、中文歷年成績單、歷年名次證明書、語檢證明、第一志願家長同意書與 2 份線上教師推薦函。",
        "study-plan": "撰寫國立中興大學出國交換簡章必繳之《自傳及讀書計畫》（至多 A4 三面，以第一志願學校為目標撰寫，含「個人特質與經歷」及「交換計畫與未來展望」；國外組占總成績 30%、大陸組占 45%，有填海外志願須交英文版）。",
        "course-preapproval": "規劃出國交換期間之修課清單與學分抵免預審（每學期至少應選修相當於中興大學 6 學分或修課時間 108 小時之課程；領取獎學金者須含至少 1 門與本系所專業相關之課程）。",
        "predeparture-notice": "於兩階段志願分發放榜後完成錄取資格確認，由國際處辦理姊妹校官方提名（Nomination），並於每年 2–3 月申請教育部學海飛颺／惜珠、中興大學選送學生赴海外研修獎學金或希望之橋獎學金，抵校後填報抵達通知單。",
        "return-report": "交換期滿返國後 2 個月內（領取獎學金者於返國後 2 週內）繳交交換學生心得報告，並於畢業前參與國際處舉辦之經驗分享活動至少 3 小時。",
        "credit-transfer": "交換期滿返國後 1 個月內，檢具接待校正式成績單辦理學分抵免（依《國立中興大學選送學生出國交換甄選辦法》第 14 條，不論是否採認學分，皆須跑完學分抵免程序始得辦理畢業離校手續）。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立中興大學").replace("長庚", "中興")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立中興大學學士班申請人歷年在校總平均分數須達 60 分（含）以上，並須上傳歷年成績單與歷年名次證明書（國外組在校成績占 30%、大陸組占 50%；申請學海飛颺或興大海外研修獎學金者須歷年名次前 50% 或平均 80 分以上）。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（72+ / 新制 4+）", "TOEFL ITP（543+）", "IELTS Academic（5.5+）", "TOEIC（785+）", "JLPT 日檢（N1–N5）", "TOPIK 韓檢（1–6 級）", "德／法／西語檢定（CEFR）", "僅申請大陸地區姊妹校免附語檢"]
            field["help_text"] = "申請國外姊妹校外語能力占總成績 35%（須達 CEFR B2：TOEFL iBT 72 / ITP 543 / IELTS 5.5 / TOEIC 785，或非英語系國家接受之第二外語檢定）；僅申請大陸地區免附。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.nchu.edu.tw/images/File/02_Exchange_Program/5-1-1/Exchange_Program_Guidelines_for_Fall_Semester_2027_TW.pdf",
        source_checked_at=NCHU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="交換學生申請表" if template.id == "exchange-application-data" else ("自傳及讀書計畫" if template.id == "study-plan" else None),
        official_file_name="outgoing_form.doc" if template.id == "exchange-application-data" else None,
        official_download_url="https://www.oia.nchu.edu.tw/images/File/02_Exchange_Program/5-1-1/outgoing_form.doc" if template.id == "exchange-application-data" else "https://oiawp.nchu.edu.tw/out-going-program-online-application/",
        default_copies=1,
        signatures=["申請學生親筆簽名", "導師或指導教授簽章", "系主任／所長核章", "法定代理人親筆簽名（第一志願家長同意書）"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "兩階段分發放榜確認後辦理提名與抵達通報", "return-report": "返國後 2 個月內（受獎生 2 週內）繳交心得報告", "credit-transfer": "返國後 1 個月內必辦學分抵免程序"}.get(template.id, "於出國計畫線上申請系統（https://oiawp.nchu.edu.tw/out-going-program-online-application/）上傳 JPG/PDF（單檔 2 MB 內）"),
        version="116準備工具-2026-10-18.1",
        destinations=["國立中興大學國際事務處學術交流組（行政大樓 3 樓）", "所屬系所辦公室（導師／指導教授與系主任／所長核章）"],
        conditional_note="此為個人準備工具；國立中興大學正式出國交換申請須先完成《交換學生申請表》導師／指導教授與系主任／所長核章，並於截止前登入 https://oiawp.nchu.edu.tw/out-going-program-online-application/ 完成上傳及設定 2 份線上教師推薦函。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntut_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    from .ntut_source_review import DOCS, OBLIGATIONS, SCHOLARSHIPS, STEP1, STEP2, STEP3
    descriptions = {
        "exchange-application-data": " ".join(DOCS[:3]),
        "study-plan": DOCS[3],
        "course-preapproval": OBLIGATIONS[1] + "出國前持課程資料與系所討論；不能把未核實的TOEFL57分條件加進校內初審。",
        "predeparture-notice": OBLIGATIONS[0],
        "return-report": OBLIGATIONS[2] + " " + OBLIGATIONS[3],
        "credit-transfer": "出國前與系所確認選課；返國以交換校成績單辦理D3學分抵免，實習抵免另附研修證明。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺北科技大學").replace("長庚", "臺北科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if template.id == "return-report" and field["id"] == "activity_photos":
            field["max_files"] = 5
            field["help_text"] = "校方要求五張本人入鏡照片，JPG/JPEG/PNG另打包ZIP上傳；本工具報告中的照片不代替ZIP送件。"
        if field["id"] == "class_rank_percent":
            field["help_text"] = DOCS[1] + "校級交換無共同成績門檻；學海平均70分是另一項獎助條件。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT", "IELTS Academic", "TOEIC", "JLPT", "TOPIK", "其他語檢（依接待校要求）"]
            field["help_text"] = "交換語檢依接待校；學海基本門檻另列IELTS5、舊制iBT60、TOEIC聽讀600等，不作普遍入學標準。"
    initial = template.id in {"exchange-application-data", "study-plan"}
    url = STEP1 if initial else STEP2 if template.id == "credit-transfer" else STEP3
    payload.update(
        description=descriptions[template.id], source_url=url,
        source_checked_at=datetime(2026, 10, 21, tzinfo=timezone.utc),
        official_layout=False, official_form_number=None, official_file_name=None,
        official_download_url=url, default_copies=1, signatures=[], stamps=[],
        stage="校級初審：簽名申請表與文件上傳指定連結" if initial else "行前或返國：依適用程序與通知辦理",
        version="校級交換準備工具-2026-10-21.1",
        destinations=["Step1電子郵件指定上傳連結"] if initial else ["依Step2／Step3適用程序辦理"],
        print_sides="confirm_official", print_note="一般校級初審不收紙本；行前核章、返國獎助核銷與院級流程另依公告。",
        conditional_note="本工具只協助整理；正式申請表須由校方平台產生並簽名上傳，工具輸出不能取代官方申請表。千葉設計學院與雙聯計畫另依各自規定。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nccu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立政治大學校級赴國外（八大語組）及赴大陸地區交換學生甄選應繳資料：iNCCU 線上報名表、語言能力檢定成績單正本（驗畢退還）及影本、英文在學證明正本、英文成績單正本（學士班另須附中文前學期全班排名百分比證明；赴大陸交換繳交中文成績單與排名證明）、交換計畫書與履歷表（含簡歷及自傳）、報名費新臺幣 700 元收據正本及家長（監護人）同意書。",
        "study-plan": "撰寫國立政治大學校級交換甄選必繳之《交換計畫書》與《履歷表（含簡歷及自傳）》（校級國際薦外交換：須分為 2 份文件撰寫，合計占甄選總成績 20%，限電腦繕打、A4 直式橫書，每份各至少 500 字、以 2 頁為限，超出 2 頁不予計分，皆以報考語組之語言撰寫；赴大陸交換：個人自傳 1,000 字以內、研究／學習計畫 3,000 字以內，超過字數恕不受理，書面審查占總成績 35%）。",
        "course-preapproval": "規劃出國交換期間之修課清單與學分採認預審（依《國立政治大學選送學生出國進修與交流實施辦法》及簡章規定，交換生於交換期間每學期至少須修習該校 1 門科目且成績及格；大陸交換大學部須修習 2 門以上、研究所至少 1 門，返國後檢附正式成績單及授課大綱辦理學分採認）。",
        "predeparture-notice": "於志願選填及放榜後完成錄取報到確認、繳納保證金新臺幣 5,000 元，配合國際合作事務處完成姊妹校官方提名（Nomination），並依《錄取校級赴外交換生行前須知》辦理役男出境、護照簽證、海外醫療及意外保險與政大註冊選課。",
        "return-report": "交換期滿返國後 2 個月內依規定格式繳交交換學生心得報告電子檔至國際合作事務處（outbound@nccu.edu.tw；官方未公布固定字數下限），並於返國 2 年內完成國際活動義工服務至少 1 次（大陸交換為參與至少 2 項兩岸交流活動），檢具交換學校修課及格證明辦理保證金 5,000 元無息退還。",
        "credit-transfer": "交換期滿返國後持交換姊妹校核發之正式成績單正本與修課大綱（Syllabus），依國立政治大學學生抵免學分辦法向所屬系所及教務處註冊組申請國外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立政治大學").replace("長庚", "政大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立政治大學校級赴國外交換：研究生前學期總平均成績須達 70 分以上或 GPA 2.44 以上，學士班依前學期全班排名百分比換算在校成績（101 減去班排百分比，占總成績 20%）；赴大陸交換在校成績占 30%。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（75+）", "IELTS Academic（6.0+）", "JLPT 日檢（N1–N4）", "Goethe / TestDaF（德語 B1–C1）", "DELF / DALF / TCF（法語 B1–C1）", "DELE / SIELE（西語 B1–B2）", "TOPIK 韓檢（1–4 級）", "TORFL 俄語 / TÖMER 土語", "TOEIC（僅布拉格經濟大學、里昂三大及部分亞洲校採認）", "赴大陸交換免附外語檢定"]
            field["help_text"] = "政大校級赴國外交換分為八大語組（語言能力檢定成績占甄選總分 30%、口試占 30%、交換計畫書及履歷表占 20%、在校成績占 20%，不得跨語組選填志願），須繳交距離報名截止日兩年內有效之合格檢定正本查驗；赴大陸地區交換免附。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://outbound.nccu.edu.tw/",
        source_checked_at=NCCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="校級交換生甄選報名表" if template.id == "exchange-application-data" else ("交換計畫書與履歷表" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://outbound.nccu.edu.tw/",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名（家長／監護人同意書）"] if template.id == "exchange-application-data" else [],
        stamps=["政大出納組收訖章或自動繳費機收據（報名費 700 元 / 保證金 5,000 元）"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "志願分發放榜確認後繳交保證金 5,000 元與辦理提名", "return-report": "返國後 2 個月內繳交交換心得報告電子檔並完成義工服務退還保證金", "credit-transfer": "返國開學後持姊妹校正式成績單辦理學分抵免"}.get(template.id, "於 iNCCU 線上報名並上傳／繳交備審資料至國際合作事務處（行政大樓 8 樓）"),
        version="115準備工具-2026-10-19.1",
        destinations=["國立政治大學國際合作事務處（行政大樓 8 樓）", "所屬系所辦公室"],
        conditional_note="此為個人準備工具；國立政治大學校級交換甄選須先於 iNCCU 校園資訊系統完成線上報名，依當期簡章規定上傳交換計畫書及履歷表（各至少 500 字、2 頁為限），並於截止前完成報名費 700 元繳納與語言檢定正本查驗。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ncku_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立成功大學校級薦外交換學生甄選應繳資料：核章申請表（須經系所單位主管核章）、線上志願表（最多選填 15 個志願）、歷年成績單（大學部須附歷年名次證明，總平均達 77 分以上或名次列全班前 50% 以內）、有效外語能力成績證明（前往中國學校交換者仍須提出本校要求之外語能力成績證明）、第一志願之中文及英文讀書或研究計畫、中文及英文自傳（含學、經歷）與優秀表現證明，依序合併為單一 PDF 檔案（上限 50MB）上傳至成大交換生報名系統。",
        "study-plan": "撰寫國立成功大學校級薦外交換甄選必繳之《中文及英文讀書或研究計畫》（占校內甄選總成績 25%）與《中文及英文自傳（含學、經歷）》（與其餘表現合計占總成績 25%）；須就所選填志願學校之「第一志願」分別擬訂中、英文版本，官方簡章未規定固定字數或頁數上限。",
        "course-preapproval": "規劃出國交換期間之修課清單與學分採認預審（依成大簡章規定，交換生於交換期間每學期至少須選修並通過 3 門學分課程，返國後檢附正式成績單及授課大綱向所屬系所及教務處辦理學分抵免）。",
        "predeparture-notice": "於甄選錄取公告後依限完成網路意願確認、繳交紙本家長同意書及繳納保證金新臺幣 8,000 元（低收／中低收入戶為 2,000 元；逾期未確認或確認後無故放棄者不退還），並配合國際事務處國際教育組完成姊妹校官方提名（Nomination）、簽證、海外保險與成大在學註冊選課。",
        "return-report": "交換期滿返國後兩個月內依規定格式完成交換生心得報告（繳交可編輯之 Word 及 PDF 檔各乙份；官方簡章未公布固定字數下限），連同交換校成績單及返國問卷調查寄至國際處業務承辦人信箱，經認定完成交換生義務後始得辦理保證金 8,000 元（低收／中低收入戶 2,000 元）退還；領取跨國雙向研修獎助學金者須於赴外研修結束之日起 1 個月內繳交出國報告書。",
        "credit-transfer": "交換期滿返國後持交換姊妹校核發之正式成績單正本與修課大綱（Syllabus），依國立成功大學學生抵免學分辦法向所屬系所及教務處註冊組申請國外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立成功大學").replace("長庚", "成大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立成功大學校級交換：學士班前一學期止歷年學業總平均須達 77 分以上或歷年名次列全班人數前 50% 以內（須檢附歷年成績單及歷年名次證明，在校學業成績占校內甄選總成績 50%）；碩、博士班無最低平均或排名門檻，惟須檢附大學及研究所歷年成績單並經系所主管核章。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（72+ / CEFR B2）", "TOEFL ITP（543+ / CEFR B2）", "IELTS Academic（5.5+ / CEFR B2）", "TOEIC 聽讀（785+）＋說寫（口說 160+、寫作 150+）", "GEPT 全民英檢中高級複試通過", "Cambridge Main Suite FCE（B2 First）以上", "JLPT 日語檢定（N1–N3）", "TOPIK 韓語檢定", "Goethe / TestDaF（德語 B1+）", "DELF / DALF / TCF（法語 B1+）", "DELE / SIELE（西語 B1+）"]
            field["help_text"] = "申請英語系及非英語系國家（日韓德法西語組除外）須具備相當於 CEFR B2（高階級）以上之英語檢定成績且符合志願校門檻（不接受托福拼分 MyBest Scores，多益須同時具備聽讀 785 及說寫達標證明）；申請日韓德法西語組須符合各組或志願校門檻；欲前往中國學校交換者仍須提出本校要求之外語能力成績證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ncku.edu.tw/var/file/32/1032/img/3271/424584871.pdf",
        source_checked_at=NCKU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換生申請表" if template.id == "exchange-application-data" else ("第一志願中英文自傳與讀書或研究計畫" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.ncku.edu.tw/p/404-1032-229870.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "系所單位主管簽章", "家長或監護人親筆簽名（錄取後繳交家長同意書）"] if template.id == "exchange-application-data" else [],
        stamps=["系所單位主管核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取公告後完成網路意願確認、繳交家長同意書與保證金 8,000 元", "return-report": "返國後兩個月內繳交交換心得報告 Word/PDF 檔與成績單退還保證金", "credit-transfer": "返國開學後持姊妹校正式成績單辦理學分抵免"}.get(template.id, "於成大赴外交換生報名系統完成線上填報並將第 1–6 項申請文件依序合併為單一 PDF 檔（上限 50MB）上傳"),
        version="116-1準備工具-2026-10-19.1",
        destinations=["國立成功大學赴外交換生線上報名系統", "國立成功大學國際事務處國際教育組（光復校區雲平大樓東棟 7 樓）"],
        conditional_note="此為個人準備工具；國立成功大學校級交換甄選採線上報名與單一 PDF 檔案上傳（檔案上限 50MB），請先於線上系統填寫並列印申請表完成系所單位主管核章，連同第一志願中英文讀書或研究計畫、中英文自傳、成績單與外語檢定證明依序合併上傳；錄取後另依限繳交家長同意書及保證金 8,000 元（低收／中低收入戶 2,000 元）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nycu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "校級115學年度歷史參考：系統填報後上傳中文歷年成績單、中文在學證明、中文研修計畫、中文自傳、語檢、其他有利文件及簽核表；簽核表只有本人、導師／指導教授與系主任／所長三處簽章。116學年度校級新規格待確認，不能套用UST申請。",
        "study-plan": "校級115簡章要求中文研修計畫，包含擬修課列表；另附中文自傳。115-2公告允許中文非母語者使用英文，本輪未核實固定字數或頁數上限。UST須使用該計畫附件，不能用本工具取代。",
        "course-preapproval": "校級交換依實施辦法及接待校要求規劃課程，須取得系所採認；此準備工具不代表課程已核准。",
        "predeparture-notice": "校級115錄取後同意聲明與保證金另依當期通知；初審三處簽核不得與錄取後連帶保證人簽名混為一談。116及UST依各自公告辦理。",
        "return-report": "校級交換期中及期末心得依實施辦法、當期公告及實際研修期間繳交；附3至5張學校生活或活動照片。不能由本工具自動判定已符合保證金退還條件。",
        "credit-transfer": "交換結束後取得接待校正式成績單，回校登錄全部修課成績並向所屬系所申請學分採認；換算與採認依實施辦法及系所審核。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立陽明交通大學").replace("長庚", "陽明交大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "115校級簡章要求中文等第制成績單，大學部含精準排名；研究所新生無本校成績時提供前一學位含畢業排名成績單。審查總分60分不等於學業平均60分。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT", "IELTS Academic", "TOEIC（須含口說及寫作）", "GEPT（複試通過）", "接待校接受的第三外語檢定"]
            field["help_text"] = "115校級國外及港澳組須語檢，分數依接待校，不能僅以名稱判通過；可先提供含姓名的成績截圖。UST另依各方案及語檢有效期要求。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.nycu.edu.tw/oia/ch/app/data/doc?module=nycu0006&detailNo=1501852894511501312&type=s",
        source_checked_at=datetime(2026, 10, 21, tzinfo=timezone.utc),
        official_layout=False, official_form_number=None, official_file_name=None,
        official_download_url="https://oia.nycu.edu.tw/oia/ch/app/data/doc?module=nycu0006&detailNo=1501852894419226624&type=s",
        default_copies=1,
        signatures=["申請人簽章", "導師／指導教授簽章", "系主任／所長簽章"] if template.id == "exchange-application-data" else [],
        stamps=[], stage="115校級交換歷史準備參考；116與UST須另核對當期文件",
        version="115校級參考-2026-10-21.1", destinations=["校級計畫依系統指定；UST另依電子郵件公告"],
        conditional_note="本工具不能取代官方申請表；來源為115學年度校級簡章，非116校級新簡章或UST表單。UST116第一梯次另須完整PDF於2026/12/31 16:00前寄承辦信箱，依其附件辦理。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nthu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立清華大學校級赴海外及陸港澳交換學生甄選應繳資料：線上申請表（於 https://oga-exchange.vm.nthu.edu.tw/ 填報至多 15 所志願校後匯出 PDF，經導師／指導教授及系所主管核章）、英文歷年成績單（大學部須含累計系排名百分比，須達 GPA 3.20 以上或系排前 50%）、有效外語能力證明（海外交換必備 TOEFL iBT 79+ 或 IELTS 6.5+ 或申請學校要求之同等語言檢定，且成績須於 2 年有效期內）、學習計畫書（Study Plan，中英文撰寫）、自傳（中英文撰寫）、推薦信 2 封及其他有助審查之佐證資料，按順序合併為單一 PDF 檔上傳。",
        "study-plan": "撰寫國立清華大學赴外交換甄選必繳之《學習計畫書（Study Plan）》與《自傳》（以中文及英文撰寫，具體說明交換動機、前五志願姊妹校之選校理由、擬修習專業課程清單與清大畢業學分銜接規劃、跨文化研究或學術交流目標，以及返國後之學習與經驗分享規劃）。",
        "course-preapproval": "規劃出國交換期間之修課清單與學分抵免預審（依國立清華大學出國期間有關學業及學籍處理要點，出國交換期間每學期至少須修習相當於清大 6 學分或至少 2 門課程，返國後持姊妹校正式成績單及課程大綱向系所及教務處註冊組申請學分抵免）。",
        "predeparture-notice": "於初審甄選結果公告後，依限於線上系統確認錄取資格並繳交計畫行政費新臺幣 2,000 元（一經繳交概不退費，經濟不利生檢附證明免繳）及保證金新臺幣 5,000 元（履行交換義務並繳交心得報告後無息退還），配合全球事務處全球移動力組完成姊妹校官方提名（Nomination），並視資格申請清大出國交換獎學金、教育部學海飛颺／學海惜珠或竹竹苗區圓夢獎助金。",
        "return-report": "交換期滿返國後 1 個月內，於全球事務處線上系統上傳交換學生心得報告（至少 2,000 字，含修課經驗、住宿生活、簽證與花費建議及至少 4 張具代表性之交換照片）並填寫問卷，經審核通過後始得辦理新臺幣 5,000 元保證金無息退還及領取後半額度獎學金。",
        "credit-transfer": "交換期滿返國後持姊妹校核發之正式成績單正本、修課大綱（Syllabus）與授課時數證明，依《國立清華大學出國期間有關學業及學籍處理要點》向所屬系所、院及教務處註冊組辦理國外修習科目學分抵免採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立清華大學").replace("長庚", "清大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立清華大學赴外交換學業成績門檻為「歷年累計 GPA 達 3.20 以上（T 分數 78 分）」或「歷年累計學業成績系排名百分比在前 50% 以內」；大學部申請人須檢附載明累計系排名百分比之英文歷年成績單。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（清大基本門檻 79+，不接受 MyBest Scores / Home Edition）", "IELTS Academic（清大基本門檻 6.5+，不接受 One Skill Retake）", "JLPT 日語檢定（N1 / N2，限申請日語授課組別）", "TOPIK 韓語檢定（3–6 級，限申請韓語授課組別）", "Goethe / TestDaF（德語 B1/B2+，限申請德語授課組別）", "DELF / DALF / TCF（法語 B1/B2+，限申請法語授課組別）", "DELE / SIELE（西語 B1/B2+，限申請西語授課組別）", "赴大陸交換免附外語檢定（港澳及海外交換必繳）"]
            field["help_text"] = "申請清大海外交換者，須檢附報名截止日前 2 年內有效之 TOEFL iBT 79 分以上或 IELTS Academic 6.5 以上（或欲申請姊妹校要求之日／韓／德／法／西語檢定）成績單；申請大陸地區交換免附外語檢定。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oga.site.nthu.edu.tw/p/412-1524-21359.php?Lang=zh-tw",
        source_checked_at=NTHU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換學生線上申請表" if template.id == "exchange-application-data" else ("中英文學習計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oga.site.nthu.edu.tw/p/406-1524-294575,r8946.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "導師或指導教授簽章", "系所（學位學程）主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["系所辦公室戳章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "初審放榜後線上確認錄取並繳交 2,000 元行政費與 5,000 元保證金", "return-report": "返國後 1 個月內上傳交換心得報告（2,000 字以上）退還保證金", "credit-transfer": "返國開學後持姊妹校正式成績單辦理學分抵免"}.get(template.id, "於清大全球處出國交換線上申請系統（https://oga-exchange.vm.nthu.edu.tw/）填報至多 15 個志願並合併單一 PDF 上傳"),
        version="115準備工具-2026-10-19.1",
        destinations=["國立清華大學出國交換生線上申請系統（https://oga-exchange.vm.nthu.edu.tw/）", "國立清華大學全球事務處全球移動力組（旺宏館 2 樓 246 室）"],
        conditional_note="此為個人準備工具；國立清華大學校級出國交換甄選採全線上填報與單一 PDF 檔案上傳，請先於線上系統填報至多 15 個志願並匯出申請表完成導師／指導教授及系所主管核章後，依檢核順序連同英文歷年成績單（含系排名）、2 年內有效外語檢定、中英文學習計畫書、中英文自傳及 2 封推薦信合併上傳至 https://oga-exchange.vm.nthu.edu.tw/ 。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _pccu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    from .pccu_source_review import ACADEMIC, AWARDS, DOCS, GUIDE, LANGUAGE, OBLIGATIONS, PERIOD
    descriptions = {
        "exchange-application-data": "依申請管道分別備件。" + " ".join(DOCS[k][0] for k in ("oima", "jp", "kr", "mainland", "fr_ru")),
        "study-plan": DOCS["jp"][1] + " " + DOCS["kr"][1] + " " + DOCS["mainland"][0],
        "course-preapproval": OBLIGATIONS[1] + "赴陸名單另分可抵學分與不可抵學分方案，先向系所確認。",
        "predeparture-notice": "母校提名後仍須依接待校規定申請及取得錄取。" + OBLIGATIONS[0] + " ".join(AWARDS),
        "return-report": OBLIGATIONS[3],
        "credit-transfer": "持接待校正式成績單及課程資料，依所屬系所與教務處規定申請抵免。" + OBLIGATIONS[1],
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "中國文化大學").replace("長庚", "文大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = ACADEMIC
        if field["id"] == "language_test":
            field["options"] = ["尚未取得正式語檢", "TOEFL iBT", "IELTS", "TOEIC", "JLPT", "TOPIK", "其他"]
            field["help_text"] = LANGUAGE
            field["required"] = False
        if field["id"] == "language_score":
            field["required"] = False
        if field["id"] == "english_version":
            field["help_text"] = "語言依管道：赴陸中文、韓文系中文或韓文、法文組中法文；其他依當期表單。"
            field["required"] = False
    payload.update(
        description=descriptions[template.id], source_url=GUIDE,
        source_checked_at="2026-10-21", official_layout=False,
        official_form_number=None, official_file_name=None, official_download_url=None,
        default_copies=1, signatures=[], stamps=[],
        stage="依所選管道及當期通知辦理，不共用簽章或截止時間。",
        version="部分來源核對-2026-10-21.1",
        destinations=["國合組／日文系／韓文系／法俄組／赴陸承辦，依所選管道"],
        conditional_note="個人準備工具，非官方申請表。" + PERIOD + "韓文系以電子郵件繳一份PDF；赴陸第二階段線上加紙本送大恩館310室。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _wzu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    from .wzu_source_review import ACADEMIC, DOCS, GENERAL_PDF, LANGUAGE, OBLIGATIONS, PERIOD, SECOND
    descriptions = {
        "exchange-application-data": DOCS[0] + " " + DOCS[2],
        "study-plan": DOCS[1],
        "course-preapproval": OBLIGATIONS[0] + " " + OBLIGATIONS[3],
        "predeparture-notice": DOCS[3] + " " + OBLIGATIONS[3],
        "return-report": OBLIGATIONS[4],
        "credit-transfer": "返國後依所屬系科及教務處規定申請境外學分採認；出國前先確認擬修課程與抵免條件。" + OBLIGATIONS[4],
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "文藻外語大學").replace("長庚", "文藻")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = ACADEMIC + "上傳教務處用印之中文歷年成績單含排名，沒有要求所有初審者另繳英文版。"
        if field["id"] == "language_test":
            field["options"] = ["尚未取得正式語檢證明", "TOEFL iBT", "IELTS", "TOEIC", "JLPT", "其他正式語檢"]
            field["help_text"] = LANGUAGE
            field["required"] = False
        if field["id"] == "language_score":
            field["required"] = False
        if field["id"] == "english_version":
            field["label"] = "外文版本"
            field["help_text"] = "英語及華語暨東南亞語組用中文與英文，其他語組用中文與目標語言；與履歷其他內容合計五頁。"
        if field["id"] == "activity_photos":
            field["help_text"] = "此工具最多排入4張照片；不是校方要求張數，返國資料依當期通知。"
    payload.update(description=descriptions[template.id], source_url=SECOND,
        source_checked_at=datetime(2026, 10, 21, tzinfo=timezone.utc),
        official_layout=False, official_form_number="履歷表（包含自傳與學習計畫）" if template.id == "study-plan" else None,
        official_file_name=None, official_download_url=GENERAL_PDF, default_copies=1,
        signatures=[], stamps=[], version="115-2部分核對-2026-10-21.1",
        stage={"predeparture-notice": "分發後依通知繳交換意願切結書並辦理行前程序",
               "return-report": "抵達兩週內報到；返國兩週內線上繳返國資料",
               "credit-transfer": "返國依系科規定辦理抵免"}.get(template.id, "115-2線上初審準備"),
        destinations=["文藻國合處當期公告指定Google表單"],
        conditional_note="此為個人準備工具，初審使用當期Google表單。履歷包含自傳、學習計畫等合計A4五頁、12號字，不含附件；分發後本人及家長簽章另辦。" + PERIOD)
    return ApplicationDocumentTemplate.model_validate(payload)


def _nkust_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    from .nkust_source_review import ACADEMIC, AWARDS, DOCS, GUIDELINES, LANGUAGE, OBLIGATIONS, PERIOD
    descriptions = {
        "exchange-application-data": "以下為115校級歷史流程；116及院系級另依公告。" + " ".join(DOCS[:2]),
        "study-plan": DOCS[2],
        "course-preapproval": OBLIGATIONS[1],
        "predeparture-notice": DOCS[4] + OBLIGATIONS[0] + OBLIGATIONS[2],
        "return-report": OBLIGATIONS[3] + AWARDS[3],
        "credit-transfer": "赴外先與系所確認課程與抵免；返國依教務及系所規定辦理。" + OBLIGATIONS[1],
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立高雄科技大學").replace("長庚", "高科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = ACADEMIC
        if field["id"] == "language_test":
            field["options"] = ["TOEFL", "IELTS", "TOEIC", "JLPT", "TOPIK", "其他證明", "待確認是否需附"]
            field["help_text"] = LANGUAGE
            field["required"] = False
        if field["id"] in {"language_score", "english_version"}:
            field["required"] = False
        if field["id"] == "english_version":
            field["help_text"] = "115校級一般交換免附研修計畫；學海惜珠計畫篇幅約1000–1500字，未列所有文件須中英雙語。"
    payload.update(description=descriptions[template.id], source_url=GUIDELINES,
        source_checked_at="2026-10-21", official_layout=False, official_form_number=None,
        official_file_name=None, official_download_url=None, default_copies=1, signatures=[], stamps=[],
        stage="依申請年度及校級／院系級／雙聯管道確認",
        version="部分來源核對-2026-10-21.1", destinations=["高科大國際處或院系承辦，依申請管道"],
        conditional_note="此為個人準備工具。" + PERIOD + "115校級志願表簽章後掃描上傳，非全員裝訂紙本送件。")
    return ApplicationDocumentTemplate.model_validate(payload)


def _yuntech_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    from .yuntech_source_review import ACADEMIC, AWARDS, DOCS, GUIDELINES, LANGUAGE, MAINLAND_DOCS, OBLIGATIONS, PERIOD
    descriptions = {
        "exchange-application-data": " ".join(DOCS[:2] + MAINLAND_DOCS),
        "study-plan": DOCS[2] + "赴陸使用中文，依當期公告。",
        "course-preapproval": OBLIGATIONS[1] + AWARDS[4],
        "predeparture-notice": OBLIGATIONS[0] + OBLIGATIONS[2],
        "return-report": OBLIGATIONS[3] + AWARDS[5],
        "credit-transfer": OBLIGATIONS[1],
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立雲林科技大學").replace("長庚", "雲科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = ACADEMIC
        if field["id"] == "language_test":
            field["options"] = ["TOEIC", "TOEFL", "IELTS", "JLPT", "TOPIK", "其他證明", "赴陸適用文件待確認"]
            field["help_text"] = LANGUAGE
            field["required"] = False
        if field["id"] in {"language_score", "english_version"}:
            field["required"] = False
        if field["id"] == "english_version":
            field["help_text"] = DOCS[2]
    payload.update(description=descriptions[template.id], source_url=GUIDELINES,
        source_checked_at="2026-10-21", official_layout=False, official_form_number=None,
        official_file_name=None, official_download_url=None, default_copies=1,
        signatures=["申請人及指導老師或導師、系所與院主管（申請表）"] if template.id == "exchange-application-data" else [],
        stamps=[], stage="依非大陸／赴陸及申請或獎助階段備件",
        version="部分來源核對-2026-10-21.1", destinations=["雲科大國際事務處，依當期公告指定方式送件"],
        conditional_note="此為個人準備工具。" + PERIOD + " " + DOCS[3])
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntou_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    from .ntou_source_review import ACADEMIC, AWARDS, BROCHURE, DOCS, LANGUAGE, MAINLAND_DOCS, OBLIGATIONS, PERIOD
    descriptions = {
        "exchange-application-data": " ".join(DOCS[:3] + MAINLAND_DOCS[:1]),
        "study-plan": DOCS[3] + DOCS[1],
        "course-preapproval": OBLIGATIONS[1] + AWARDS[4],
        "predeparture-notice": OBLIGATIONS[0] + OBLIGATIONS[3],
        "return-report": OBLIGATIONS[2] + AWARDS[3],
        "credit-transfer": OBLIGATIONS[1],
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺灣海洋大學").replace("長庚", "海大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = ACADEMIC
        if field["id"] == "language_test":
            field["options"] = ["TOEFL（需確認分制）", "IELTS Academic", "TOEIC", "JLPT", "TOPIK", "其他語言證明", "赴陸依規定得免附"]
            field["help_text"] = LANGUAGE
            field["required"] = False
        if field["id"] in {"language_score", "english_version"}:
            field["required"] = False
        if field["id"] == "english_version":
            field["help_text"] = "非大陸可依第一志願選中文或英文一份，非全員中英文各份；赴陸另依公告。"
    payload.update(description=descriptions[template.id], source_url=BROCHURE,
        source_checked_at="2026-10-21", official_layout=False, official_form_number=None,
        official_file_name=None, official_download_url=None, default_copies=1,
        signatures=["申請人、系所及學院核章；研究生另指導教授"] if template.id == "exchange-application-data" else [],
        stamps=[], stage="依非大陸／赴陸及申請或獎助階段備件",
        version="部分來源核對-2026-10-21.1", destinations=["海大國際事務處，依各管道當期公告指定承辦與方式送件"],
        conditional_note="此為個人準備工具。" + PERIOD + DOCS[0])
    return ApplicationDocumentTemplate.model_validate(payload)


def _ncue_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立彰化師範大學出國交換學生暨學海飛颺／惜珠獎學金甄選應繳資料：1. 出國交換學生申請表（國外姊妹校至多填報 10 個志願、大陸地區姊妹校至多填報 3 個志願；須經家長或監護人簽章、導師或指導教授簽章及系所主管核章）與申請資料確認單、2. 中文歷年成績單正本（含學業總平均與班級排名百分比；操行成績平均須達 80 分以上且無小過以上處分，學海飛颺申請者學業總平均須達 80 分以上或班排前 30%）及英文歷年成績單正本、3. 符合報考語組及姊妹校門檻之有效外語檢定成績單影本（大陸地區免附）、4. 中文自傳（800 字以內）與中文讀書計畫（1,500 字以內）及外文自傳與讀書計畫（各 2 頁為限）、5. 師長推薦信 1 封（中英文皆可）、6. 有效護照基本資料頁影本與其他優秀表現證明；於截止日 15:00 前送交進德校區行政大樓 2 樓國際暨兩岸事務處。",
        "study-plan": "撰寫國立彰化師範大學交換生甄選必繳之《中文自傳》（800 字以內）與《中文讀書計畫》（1,500 字以內），並檢附英文（或留學國語言）自傳與讀書計畫（各以 2 頁為限；大陸地區交換生繳交中文自傳與讀書計畫合計 2,500 字以內）。書面資料審查佔校內初審總成績 35%，請具體說明出國動機、擬於志願姊妹校修習之專業領域課程（每學期至少須修讀 1 門課或進行論文研究）及返國後學分抵免與職涯銜接規劃。",
        "course-preapproval": "規劃赴境外姊妹校交換期間之修課清單與學分抵免預審（依《國立彰化師範大學學生出國交換學習實施要點》及《辦理學生抵免學分辦法》規定，出國交換期間須完成彰師大註冊並繳交全額學雜費，每學期於姊妹校至少須修習 1 門課程或進行論文研究；返國後持姊妹校正式成績單與課程大綱向系所及教務處註冊組申請學分採認）。",
        "predeparture-notice": "於國際暨兩岸事務處公告正備取名單後，依限繳交《錄取資格確認書》、《家長同意書》及新臺幣 3,000 元保證金（無正當理由放棄者沒收），配合國際合作組辦理姊妹校官方提名（Nomination）與外校入學申請；出國前須完成役男出境核准、購買涵蓋全期之海外醫療及意外保險、填寫出國程序單，並完成《教育部學海飛颺／惜珠》或《彰師大出國交換學生獎學金》行政契約簽署。",
        "return-report": "交換期滿返國抵臺（以桃園機場入境日計）後 2 週（14 日）內，須向國際暨兩岸事務處繳交 2,500 字以內之《交換學生返國心得報告》（含 5–6 張研修與生活照片，同時提供 Word 檔與 PDF 檔）及回國程序單，並檢附姊妹校正式成績單、護照出入境章影本、登機證正本與電子機票收據，辦理新臺幣 3,000 元保證金無息退還與獎學金尾款核銷（學海受獎生另須義務協助國際處推動國際化業務 8 小時及參加經驗分享會）。",
        "credit-transfer": "交換期滿返國後持姊妹校核發之正式成績單正本與修課大綱（Syllabus），依《國立彰化師範大學學生出國交換學習實施要點》及《辦理學生抵免學分辦法》向所屬系（所）及教務處註冊組辦理境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立彰化師範大學").replace("長庚", "彰師大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "彰師大《學生出國交換學習實施要點》規定在學期間操行成績平均須達 80 分以上且無小過以上處分（歷年學業成績佔校內初審 20%）；申請教育部《學海飛颺》獎學金者，歷年學業總平均須達 80 分以上或班級排名前 30%。請檢附含排名百分比之中英文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEIC 聽讀測驗（英語組校內基準 550+；歐美紐澳多要求 B2=785+）", "TOEFL iBT（英語組校內基準 61+；歐美名校 72–80+）", "IELTS 學術組（英語組校內基準 5.0+；歐美名校 5.5–6.5+）", "GEPT 全民英檢（中高級初試以上）", "JLPT 日語能力試驗（日語組基準 N3+；明治／愛知／廣島／千葉／鳴門 N1–N2+）", "TOPIK 韓語能力測驗（韓語組基準 2 級以上；首爾市立／中央／釜山 3–4 級）", "Goethe / TestDaF 德語（B1–B2+）或 DELF 法語／DELE 西語（A2–B2+）", "大陸地區姊妹校（免附外語能力檢定證明）"]
            field["help_text"] = "依彰師大 116 學年度交換簡章規定，報考國外非大陸姊妹校須具備至少 CEFR B1（TOEIC 550 / TOEFL iBT 61 / IELTS 5.0 / GEPT 中高級初試 / JLPT N3 / TOPIK 2 級）或各姊妹校指定之更高外語門檻（外語能力佔校內初審 20%）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oicaweb.ncue.edu.tw/p/406-1019-28981,r174.php?Lang=zh-tw",
        source_checked_at=NCUE_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換學生申請表、申請資料確認單與家長同意書" if template.id == "exchange-application-data" else ("中英文自傳（800字內）與讀書計畫（1,500字內）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oicaweb.ncue.edu.tw/var/file/19/1019/img/542278849.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後繳交確認書、家長同意書及 $3,000 保證金並辦理提名與獎學金簽約", "return-report": "返國抵臺後 14 日內繳交 2,500 字內心得報告（Word+PDF）與核銷單據退還保證金", "credit-transfer": "返國後持姊妹校正式成績單辦理境外學分採認"}.get(template.id, "備齊紙本申請表與附件（經家長、導師／指導教授及系所主管簽章）於截止日 15:00 前送交進德校區行政大樓 2 樓國際暨兩岸事務處"),
        version="116準備工具-2026-10-20.1",
        destinations=["國立彰化師範大學國際暨兩岸事務處（進德校區行政大樓 2 樓）"],
        conditional_note="此為個人準備工具；彰師大出國交換甄選須於截止日（大陸春季班 115/10/27 15:00、國外非大陸 116 學年 116/01/13 15:00）前，將經家長、導師（或指導教授）及系所主管核章之申請表、申請資料確認單、中英文歷年成績單正本（含排名）、外語檢定證明、中英文自傳與讀書計畫及推薦信送交進德校區行政大樓 2 樓國際暨兩岸事務處（欲申請教育部學海飛颺／惜珠獎學金者須於校內收件截止日前一併繳交申請資料）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nknu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立高雄師範大學選送學生出國研修暨學海飛颺／惜珠獎助學金甄選應繳資料：1. 出國交換／出國研修獎助學金申請表（須經指導教授或導師、系所主管及院長簽章推薦）、2. 家長或監護人同意書、3. 歷年成績單正本（含學業總平均、GPA 與班級排名；非大陸地區須附英文成績單，大陸地區附中文成績單；學士班須達 GPA 2.44／70 分以上且班排前 50%，碩博士班須達 GPA 3.38／80 分以上，操行 80 分以上且無記過處分）、4. 兩年內有效之外語能力檢定證明影本（大陸地區免附；申請校內獎助須達 CEFR B1／B2）、5. 出國研究計畫書與自傳（A4 兩頁為限；非大陸地區須以英文或該國語言撰寫）、6. 教師推薦信 2 封（非大陸地區須為英文或該國語言）；經系所及學院初審核章後，於截止日前送交和平校區行政大樓 6 樓國際事務處。",
        "study-plan": "撰寫國立高雄師範大學出國交換甄選必繳之《出國研究計畫書》與《自傳》（A4 兩頁為限），若申請非大陸地區之國外姊妹校，須使用英文或該國語言撰寫（大陸地區使用中文撰寫）。書面資料審查佔校內甄選總成績 35%，請具體說明出國動機、擬於志願姊妹校修習之專業領域課程、語言能力準備及返國後學分抵免與職涯銜接規劃。",
        "course-preapproval": "規劃赴境外姊妹校交換期間之修課清單與學分抵免預審（依《國立高雄師範大學學生出國期間有關學業及學籍處理要點》規定，出國交換期間須辦理高師大註冊並繳交全額學雜費；返國後持姊妹校正式成績單與課程大綱向系所及教務處申請境外修習科目學分採認）。",
        "predeparture-notice": "於國際事務處公告甄選錄取名單後，依限繳交《錄取資格確認書》及新臺幣 5,000 元保證金（無正當理由放棄者沒收，全額撥入校務基金），配合國際事務處辦理姊妹校官方提名（Nomination）與外校入學申請；出國前須完成役男出境核准、購買涵蓋全期之海外醫療及意外保險、填寫出國報告單，並完成《教育部學海飛颺／惜珠》或《高師大學生出國研修獎助學金》行政契約簽署。",
        "return-report": "交換期滿返國後 1 個月內，須向國際事務處繳交 3,000 字以上之《出國研修心得報告》電子檔（含研修生活照片 4 張以上），並檢附姊妹校正式成績單、護照出入境章影本、登機證正本與電子機票收據，辦理新臺幣 5,000 元保證金無息退還與獎助學金尾款核銷（受獎生並有義務配合參加出國研修經驗分享會）。",
        "credit-transfer": "交換期滿返國後持姊妹校核發之正式成績單正本與修課大綱（Syllabus），依《國立高雄師範大學學生出國期間有關學業及學籍處理要點》及《學生抵免學分辦法》向所屬系（所）及教務處辦理境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立高雄師範大學").replace("長庚", "高師大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "高師大《選送學生出國研修實施要點》規定：學士班歷年學業總平均須達 GPA 2.44（百分制 70 分）以上且班級排名前 50%，碩博士班歷年學業總平均須達 GPA 3.38（百分制 80 分）以上，操行 80 分以上且無記過處分（學業成績佔校內甄選 20%）。請檢附含 GPA 與排名之歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEIC 聽讀測驗（校內獎助亞洲 B1=550+／歐美紐澳 B2=785+）", "TOEFL iBT（校內獎助 B1=42+／歐美紐澳 B2=72+；雪梨／維多利亞 79–85+）", "IELTS 學術組（校內獎助 B1=4.0+／歐美紐澳 B2=5.5+；雪梨／維多利亞 6.0–6.5+）", "GEPT 全民英檢（中級複試 B1／中高級複試 B2 以上）", "JLPT 日語能力試驗（日本姊妹校 N3–N2+；大阪教育／法政／中央／三重 N2+）", "TOPIK 韓語能力測驗（韓國姊妹校 2–3 級以上；梨花／漢陽／韓國外大 3–4 級）", "Goethe / TestDaF 德語（B1–B2+）或 DELF 法語／DELE 西語（B1–B2+）", "大陸地區姊妹校（免附外語能力檢定證明）"]
            field["help_text"] = "依高師大《選送學生出國研修實施要點》與《學生出國研修獎助學金支給要點》規定，報考國外非大陸姊妹校須具備兩年內有效外語檢定證明（外語能力佔校內甄選 20%），申請校內出國研修獎助學金者須達 CEFR B1（亞洲地區）或 CEFR B2（歐美紐澳地區）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.nknu.edu.tw/exchange-programs.php",
        source_checked_at=NKNU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換／出國研修獎助學金申請表與家長同意書" if template.id == "exchange-application-data" else ("出國研究計畫書與自傳（A4兩頁為限）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.nknu.edu.tw/uploads/files/20251007113419_68e48a3b07252.doc",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章", "所屬學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章", "所屬學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後繳交確認書及 $5,000 保證金並辦理提名與獎助學金簽約", "return-report": "返國後 1 個月內繳交 3,000 字以上心得報告與核銷單據退還保證金", "credit-transfer": "返國後持姊妹校正式成績單辦理境外學分採認"}.get(template.id, "備齊紙本申請表與附件（經家長、導師／指導教授、系所主管及院長簽章）於截止日前送交和平校區行政大樓 6 樓國際事務處"),
        version="115準備工具-2026-10-20.1",
        destinations=["國立高雄師範大學國際事務處（和平校區行政大樓 6 樓）"],
        conditional_note="此為個人準備工具；高師大出國交換暨學海飛颺／惜珠獎助學金甄選須於截止日（秋季班每年 2 月底、春季班每年 9 月中旬至 10 月中旬）前，將經家長、導師（或指導教授）、系所主管及院長核章之申請表、歷年成績單正本（含 GPA 與班級排名）、有效外語檢定證明、出國研究計畫書與自傳（A4 兩頁內）及 2 封推薦信送交和平校區行政大樓 6 樓國際事務處。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _tmu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理臺北醫學大學選送學生出國研修暨學海四項計畫（飛颺／惜珠／築夢／新南向築夢）及校內《境外研修暨見實習獎勵辦法》甄選應繳資料：1. 出國研修／境外研修獎補助申請表（須經指導教授或導師、系所主管及學院院長初審核章）、2. 歷年成績單正本（含學業總平均、GPA 與班／系排名；學海飛颺及惜珠須於北醫大就讀一學期以上且歷年成績達每系所排名前 40% 或每班排名前 30%［研究所免附排名］、操行成績 80 分以上；跨國雙聯學位須達 GPA 3.0／約 75 分以上）、3. 有效外語能力檢定證明影本（學海飛颺／惜珠英語系國家須達 TOEFL iBT 79 或 IELTS 5.5，非英語系國家須達 TOEFL iBT 75 或 IELTS 5.0，日語須達 JLPT N2；校內境外研修獎學金須達 CEFR B2［TOEFL iBT 72 / IELTS 5.5 / TOEIC 785］）、4. 出國研修計畫書與自傳（含動機、擬修習專業課程或臨床見實習與實驗室研究規劃）、5. 國外盟校入學許可或邀請函（Offer / Invitation Letter）、6. 師長推薦信與家長同意書；經各學院初審推薦排序後，於截止日前送交醫學綜合大樓後棟 4 樓國際事務處。",
        "study-plan": "撰寫臺北醫學大學出國交換、跨國雙聯、海外研究或臨床見實習必繳之《出國研修計畫書》與《個人自傳》。請具體說明赴外動機、擬於目標盟校修習之專業領域課程或臨床見實習／實驗室研究內容、外語能力準備，以及返國後學分抵免（授課滿 18 小時計 1 學分、實驗或見實習 36–54 小時計 1 學分）與醫學／生醫專業職涯銜接規劃。",
        "course-preapproval": "辦理赴境外大學校院修讀課程或見實習之《學生境外研修簽報表》教務備查與學分採認預審（依《臺北醫學大學學生境外修讀課程實施辦法》規定，修讀雙聯學位須於研修前 1 個月、修習學分或研究見實習須於研修前 3 個工作日由所屬系所檢具簽報表與雙方合作協議送教務處備查；境外研修期間必須辦理北醫大註冊，休學期間修習之學分不予採計；大陸地區醫事人員高等學校學分不予採認）。",
        "predeparture-notice": "於國際事務處或學院公告錄取及獎學金核定名單後，配合國際事務處完成國外盟校提名（Nomination）與外校入學許可取得；出國前須完成所屬系所《學生境外研修簽報表》送教務處備查、簽署《教育部學海計畫行政契約書》或《校內境外研修獎學金切結書》、購買涵蓋境外全期之海外醫療及意外保險（役男另辦緩徵出境），並確認已完成北醫大當學期註冊。",
        "return-report": "境外研修期滿返國後，學海計畫受獎生須於返國 14 日內登入教育部學海計畫資訊網填報問卷並上傳 1,000 字以內中／英文成果報告書（含研修照片 4 張以上），並於返國後 1 個月內檢附來回電子機票收據、登機證正本、護照出入境章影本、盟校正式成績單（或見實習證明）及成果報告書，向國際事務處辦理獎補助款核銷結案與參加經驗分享會。",
        "credit-transfer": "境外研修期滿返國後持國外盟校核發之正式成績單正本（或修業完成證明）與課程大綱（Syllabus），依《臺北醫學大學學生境外修讀課程實施辦法》及《學生抵免學分要點》（授課 18 小時計 1 學分，實驗、見實習 36–54 小時計 1 學分）向所屬系（所）、學院及教務處註冊組申請境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "臺北醫學大學").replace("長庚", "北醫大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "北醫大《教育部學海飛颺及學海惜珠甄選簡章》規定：須於北醫大就讀一學期以上，歷年成績達每系所排名前 40% 或每班排名前 30%（研究所免附排名），且操行成績達 80 分以上；申請跨國雙聯學位者歷年 GPA 須達 3.0（約 75 分）以上。請檢附含 GPA 與排名之歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（學海英語系國家 79+／非英語系 75+；校內獎學金 B2=72+；CWRU／OSU／USC 80–100+）", "IELTS 學術組（學海英語系國家 5.5+／非英語系 5.0+；校內獎學金 B2=5.5+；Kings／Dundee／Salford 6.0–6.5+）", "TOEIC 聽讀測驗（校內境外研修獎學金 CEFR B2=785+）", "GEPT 全民英檢（中高級複試 B2 以上）", "JLPT 日語能力試驗（學海日本盟校 N2+；東北／北海道／東京理科／九州 N2+）", "其他歐洲／東南亞外語檢定（依學海新南向築夢或盟校規定）", "大陸地區交流（大陸醫事人員高等學校學分不予採認，且不得涉及醫學人才培養）"]
            field["help_text"] = "依北醫大《教育部學海飛颺／惜珠甄選簡章》與《境外研修暨見實習獎勵辦法》規定：學海飛颺／惜珠英語系國家須達 TOEFL iBT 79 或 IELTS 5.5、非英語系國家須達 TOEFL iBT 75 或 IELTS 5.0、日語須達 JLPT N2；申請校內境外研修獎學金須達 CEFR B2（TOEFL iBT 72 / IELTS 5.5 / TOEIC 785）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oge.tmu.edu.tw/tmu-goes-international/grants-overview/",
        source_checked_at=TMU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國研修／境外研修獎補助申請表與學生境外研修簽報表" if template.id == "exchange-application-data" else ("出國研修計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oge.tmu.edu.tw/wp-content/uploads/2025/11/%E6%95%99%E8%82%B2%E9%83%A8115%E5%B9%B4%E5%BA%A6%E9%81%B8%E9%80%81%E5%AD%B8%E7%94%9F%E5%87%BA%E5%9C%8B%E7%A0%94%E4%BF%AE%E8%A8%88%E7%95%AB%EF%BC%9A%E5%AD%B8%E6%B5%B7%E9%A3%9B%E9%A3%9B%E3%80%81%E5%AD%B8%E6%B5%B7%E6%83%9C%E7%8F%A0%E7%94%84%E9%81%B8%E7%B0%A1%E7%AB%A0.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "指導教授或導師簽章", "所屬系所主管簽章", "所屬學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章", "所屬學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後辦理系所《學生境外研修簽報表》教務處備查、盟校提名及獎學金簽約", "return-report": "返國 14 日內上傳學海 1,000 字內成果報告（含照片 4 張以上）並於 1 個月內完成核銷", "credit-transfer": "返國後持盟校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "先向所屬學院提交申請表件初審排序，再由學院於截止日（1月15日／5月15日／9月7日）前彙送醫學綜合大樓後棟 4 樓國際事務處"),
        version="115準備工具-2026-10-20.1",
        destinations=["臺北醫學大學所屬學院辦公室（初審推薦）", "臺北醫學大學國際事務處全球合作組（信義校區醫學綜合大樓後棟 4 樓）"],
        conditional_note="此為個人準備工具；北醫大教育部學海四項計畫（每年 12 月各學院收件、1 月 15 日國際處截止；第二次徵求 8 月各學院收件、9 月初截止）與校內《境外研修暨見實習獎勵辦法》（每年 1 月 15 日及 5 月 15 日截止）須先經系所與學院初審核章，出國前並須依《學生境外修讀課程實施辦法》由系所將《學生境外研修簽報表》送教務處備查（雙聯前 1 個月、修習學分或見實習前 3 個工作日）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _csmu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理中山醫學大學選送學生出國研修、跨國雙聯學位暨教育部學海四項計畫（學海飛颺／惜珠／築夢／新南向築夢）及校內《獎勵學生出國研修辦法》甄選應繳資料：1. 出國交換／雙聯學位／學海計畫申請表（須經導師或指導教授、所屬系所主管及學院院長初審核章）、2. 歷年成績單正本（含學業總平均、GPA 與班級／系所排名；學海飛颺及惜珠須於中山醫就讀一學期以上且歷年成績達系所前 40% 或班級前 30%［研究所免附排名］、操行成績 80 分以上；跨國雙聯學位及校級交換須達各專案規定 GPA，如奧克蘭大學生醫雙聯 GPA 3.2、安德魯大學 3.5+0.5+1 MBA GPA 2.50–2.75）、3. 有效外語能力檢定證明影本（例如奧克蘭大學生醫 4+1/4+2 雙聯 TOEFL iBT 79 / IELTS 6.5 / Duolingo 105、安德魯大學 MBA TOEFL iBT 80 / IELTS 6.5、日本姊妹校 JLPT N2–N3、韓國姊妹校 TOPIK 2–3 級或英語檢定證明）、4. 出國讀書計畫書與中英文自傳（含申請動機、擬於目標姊妹校修習之專業領域課程或臨床見實習／實驗室研究規劃）、5. 師長推薦信與家長同意書；經各系所與學院初審推薦後，於截止日前送交正心樓國際事務處。",
        "study-plan": "撰寫中山醫學大學出國交換、跨國雙聯（奧克蘭大學生醫系 4+1/4+2、安德魯大學 3.5+0.5+1 MBA、杜肯大學碩士銜接、德島文理大學 4+2 藥學雙聯）、海外研究（UCSD 暑期研究獎學金）或臨床見實習必繳之《出國讀書計畫書》與《個人自傳》。請具體說明赴外動機、擬於目標姊妹校修習之專業課程或臨床見實習／實驗室研究內容、外語能力準備，以及返國後學分抵免（依《中山醫學大學辦理學生境外學習及跨校修讀雙聯學位實施辦法》，兩校修業時間合計須達學士班至少 32 個月、碩士班至少 12 個月、博士班至少 24 個月，且於單一學校修習學分數不得低於畢業應修總學分數三分之一）與醫療健康專業職涯規劃。",
        "course-preapproval": "辦理赴境外大學校院修讀課程、跨國雙聯或臨床見實習之選課預審與教務核備（依《中山醫學大學辦理學生境外學習及跨校修讀雙聯學位實施辦法》與《學生抵免學分辦法》規定，出國前須由所屬系所及教務處確認擬修習科目與返國學分抵免對照；出國期間必須辦理中山醫學大學註冊並保有在學學籍；大陸地區醫事人員高等學校學分依教育部規定不予採認醫事國考資格）。",
        "predeparture-notice": "於國際事務處或學院公告錄取及獎學金核定名單後，配合國際事務處完成國外姊妹校提名（Nomination）與入學許可（Offer / Invitation Letter）取得；出國前須簽署《教育部學海計畫行政契約書》或《校內出國研修補助切結書》、完成役男緩徵出境申請、購買涵蓋境外全期之海外醫療及意外保險，並確認已完成中山醫當學期註冊。",
        "return-report": "境外研修期滿返國後，教育部學海計畫受獎生須於返國 14 日內登入教育部學海計畫資訊網填報問卷並上傳 1,000–2,000 字中／英文成果報告書（含研修與生活照片 4 張以上），並於返國後 1 個月內檢附來回電子機票收據、登機證正本、護照出入境章影本、姊妹校正式成績單（或見實習證明）及出國交換心得報告（提供國際事務處刊登於《出國交換學生經驗分享》專區），向國際事務處辦理獎補助款核銷結案及參加成果分享會。",
        "credit-transfer": "境外研修期滿返國後持國外姊妹校核發之正式成績單正本（或修業完成證明）與課程大綱（Syllabus），依《中山醫學大學辦理學生境外學習及跨校修讀雙聯學位實施辦法》及《學生抵免學分辦法》向所屬系（所）、學院及教務處註冊課務組申請境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "中山醫學大學").replace("長庚", "中山醫")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "中山醫《教育部學海飛颺及學海惜珠甄選規定》與《獎勵學生出國研修辦法》：須於中山醫就讀一學期以上，歷年成績達系所前 40% 或班級前 30%（研究所免附排名），且操行成績達 80 分以上；申請奧克蘭大學生醫系 4+1/4+2 雙聯須達 GPA 3.2（約 80 分）、安德魯大學 3.5+0.5+1 MBA 須達 GPA 2.50–2.75。請檢附含 GPA 與排名之歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（奧克蘭大學雙聯 79+／安德魯大學 MBA 80+／學海飛颺 72–79+）", "IELTS 學術組（奧克蘭大學／安德魯大學雙聯 6.5+／學海飛颺 5.5+）", "Duolingo English Test（奧克蘭大學生醫雙聯 105+）", "TOEIC 聽讀測驗（校內出國研修補助 CEFR B1=550+／B2=785+）", "GEPT 全民英檢（中級複試 B1／中高級複試 B2 以上）", "JLPT 日語能力試驗（東京醫科齒科／東北／長崎／高崎健康福祉／目白／德島文理 N2–N3+）", "TOPIK 韓語能力測驗（高麗／嘉泉／乙支／水原 2–3 級以上或英語檢定）", "大陸與澳門姊妹校（免外語檢定；依各專案簡章辦理，大陸醫事學歷不予採認考照）"]
            field["help_text"] = "依中山醫《辦理學生境外學習及跨校修讀雙聯學位實施辦法》、《獎勵學生出國研修辦法》與各專案簡章規定：申請非華語區姊妹校交換、雙聯或學海計畫須檢附有效外語能力證明（如奧克蘭雙聯 TOEFL 79 / IELTS 6.5 / Duolingo 105、安德魯 MBA TOEFL 80 / IELTS 6.5、日本姊妹校 JLPT N2–N3）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.csmu.edu.tw/p/412-1017-105.php?Lang=zh-tw",
        source_checked_at=CSMU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換／雙聯學位／學海計畫申請表" if template.id == "exchange-application-data" else ("出國讀書計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.csmu.edu.tw/p/412-1017-6339.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章", "所屬學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章", "所屬學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後辦理選課預審、姊妹校提名及學海或校內獎補助簽約", "return-report": "返國 14 日內上傳學海成果報告並於 1 個月內繳交交換經驗分享報告與核銷單據", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "備齊申請表與附件（經家長、導師／指導教授、系所主管及院長簽章）於截止日前送交正心樓國際事務處"),
        version="115準備工具-2026-10-21.1",
        destinations=["中山醫學大學所屬系所與學院辦公室（初審推薦）", "中山醫學大學國際事務處（臺中市南區建國北路一段110號正心樓）"],
        conditional_note="此為個人準備工具；中山醫教育部學海四項計畫（每年 2–3 月收件）、跨國雙聯學位（奧克蘭大學生醫系 4+1/4+2、安德魯大學 3.5+0.5+1 MBA、杜肯大學、德島文理大學 4+2）與校級交換／臨床見實習甄選須先經系所與學院核章，出國期間須維持中山醫在學註冊，且於單一學校修習學分數不得低於畢業應修總學分數三分之一。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _cmu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理中國醫藥大學選送學生出國研修、跨國雙聯學位（Queen's University Belfast 4+1、KGI、Georgia State University、University of Texas Health Science Center at Houston 等 7 校 11 學程）暨教育部學海四項計畫（學海飛颺／惜珠／築夢／新南向築夢）及校內《獎勵學生出國研習及開拓國際視野辦法》甄選應繳資料：1. 出國交換／雙聯學位／學海計畫申請表（須經導師或指導教授、所屬系所主管及學院院長初審核章）、2. 歷年成績單正本（含學業總平均、GPA 與班級／系所排名；依《選送學生出國研修辦法》第四條，須於中國醫藥大學就讀滿一學年以上、歷年學業總平均達 80 分［GPA 3.0／A-］以上或名列全班前 20%，且前一學期操行成績達 80 分以上；學海飛颺須名列全班前 50%）、3. 有效外語能力檢定證明影本（校內最低基準為 TOEFL iBT 57 / ITP 500、IELTS 4.0、TOEIC 550 或 GEPT 中級複試；雙聯學位如英國貝爾法斯特女王大學須達 IELTS 6.5、日本姊妹校須達 JLPT N2–N3、韓國姊妹校須達 TOPIK 2–3 級或英語檢定）、4. 中英文自傳與出國研修讀書計畫書（含申請動機、擬於目標盟校修習之專業領域課程或海外臨床見實習／實驗室研究規劃）、5. 師長推薦信與家長同意書；經各系所與學院初審推薦排序後，於截止日前送交水湳校區卓越大樓國際事務處。",
        "study-plan": "撰寫中國醫藥大學出國交換、跨國雙聯學位（英國 Queen's University Belfast 藥學／生技 4+1、美國 Keck Graduate Institute 藥學／生醫、Georgia State University 物理治療／運醫、UTHealth Houston 公共衛生、法國圖盧茲大學等）、海外研究或醫牙中醫藥護物治臨床見實習必繳之《出國研修讀書計畫書》與《個人自傳》。請具體說明赴外動機、擬於目標盟校修習之專業課程或臨床見實習／實驗室研究內容、外語能力準備，以及返國後學分抵免（依《中國醫藥大學與境外大學校院辦理跨國雙聯學制實施辦法》，兩校修業時間合計須達學士班至少 32 個月、碩士班至少 12 個月、博士班至少 24 個月，且於兩校修習學分數合計須超過畢業應修總學分數三分之一）與醫藥生技專業職涯規劃。",
        "course-preapproval": "辦理赴境外大學校院修讀課程、跨國雙聯學位或海外臨床見實習之選課預審與教務核備（依《中國醫藥大學學生出國期間有關學業及學籍處理要點》與《辦理跨國雙聯學制實施辦法》規定，出國前須由所屬系所及教務處確認擬修習科目與返國學分抵免對照；出國研修期間必須維持中國醫藥大學在學註冊，休學期間修習之學分不予採認；大陸地區醫事人員高等學校學歷依教育部規定不予採認醫事國考資格）。",
        "predeparture-notice": "於國際事務處或各學院公告錄取及獎學金核定名單後，配合國際事務處完成國外盟校提名（Nomination）與入學許可（Offer / Invitation Letter）取得；出國前須簽署《教育部學海計畫行政契約書》或《校內出國研習補助切結書》、完成役男緩徵出境申請、購買涵蓋境外全期之海外醫療及意外保險，並確認已完成中國醫藥大學當學期註冊。",
        "return-report": "境外研修期滿返國後，教育部學海計畫受獎生須於返國 14 日內登入教育部學海計畫資訊網填報問卷並上傳 1,000–2,000 字中／英文成果報告書（含研修與生活照片 4 張以上），並於返國後 1 個月內檢附來回電子機票收據、登機證正本、護照出入境章影本、盟校正式成績單（或臨床見實習證明）及出國研修成果報告（提供國際事務處刊登於《出國交換／實習成果報告》專區），向國際事務處辦理獎補助款核銷結案及參加國際移動力成果分享會。",
        "credit-transfer": "境外研修期滿返國後持國外盟校核發之正式成績單正本（或修業完成證明）與課程大綱（Syllabus），依《中國醫藥大學學生出國期間有關學業及學籍處理要點》、《辦理跨國雙聯學制實施辦法》及《學生抵免學分辦法》向所屬系（所）、學院及教務處註冊課務組申請境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "中國醫藥大學").replace("長庚", "中國醫")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "中國醫藥大學《選送學生出國研修辦法》第四條與《教育部學海飛颺及學海惜珠甄選簡章》規定：須於中國醫就讀滿一學年以上，歷年學業總平均達 80 分（GPA 3.0／A-）以上或名列全班前 20%（學海飛颺須名列全班前 50%），且前一學期操行成績達 80 分以上。請檢附含 GPA 與排名百分比之歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（中國醫基準 57+／學海飛颺及歐美雙聯 79–90+）", "TOEFL ITP（中國醫基準 500+）", "IELTS 學術組（中國醫基準 4.0+／學海飛颺 5.5–6.0+／QUB 雙聯 6.5+）", "TOEIC 聽讀測驗（中國醫基準 550+／校內獎補助 B2=785+）", "GEPT 全民英檢（中級複試 B1／中高級複試 B2 以上）", "JLPT 日語能力試驗（東京科學大學／京都／東北／北海道／長崎／日本藥科／新瀉醫療福祉 N2–N3+）", "TOPIK 韓語能力測驗（首爾大學／延世／高麗／成均館／慶熙／漢陽／中央／釜山 2–4 級或英語檢定）", "大陸與港澳姊妹校（免外語檢定；依各專案簡章辦理，大陸醫事學歷不予採認考照）"]
            field["help_text"] = "依中國醫藥大學《選送學生出國研修辦法》第四條與《獎勵學生出國研習及開拓國際視野辦法》規定：申請非華語區盟校交換、雙聯或學海計畫須檢附兩年內有效外語能力證明（校內基準 TOEFL iBT 57 / ITP 500、IELTS 4.0、TOEIC 550 或 GEPT 中級複試；雙聯學位與歐美名校須達 IELTS 6.0–6.5 或 TOEFL iBT 79–90+）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://cmucia.cmu.edu.tw/s_exchange.html",
        source_checked_at=CMU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換／雙聯學位／學海計畫申請表" if template.id == "exchange-application-data" else ("出國研修讀書計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://cmucia.cmu.edu.tw/doc/exchange/exchange_attach.odt",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章", "所屬學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章", "所屬學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後辦理選課預審、盟校提名及學海或校內出國研習獎補助簽約", "return-report": "返國 14 日內上傳學海成果報告並於 1 個月內繳交交換／實習成果報告與核銷單據", "credit-transfer": "返國後持盟校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "備齊申請表與附件（經家長、導師／指導教授、系所主管及院長簽章）於截止日前送交水湳校區卓越大樓國際事務處"),
        version="115準備工具-2026-10-21.1",
        destinations=["中國醫藥大學所屬系所與學院辦公室（初審推薦）", "中國醫藥大學國際事務處（臺中市北屯區經貿路一段100號水湳校區卓越大樓）"],
        conditional_note="此為個人準備工具；中國醫藥大學教育部學海四項計畫（每年 12 月至翌年 2 月收件）、跨國雙聯學位（7 校 11 學程）與校級交換／臨床見實習甄選須先經系所與學院核章，出國期間須維持中國醫藥大學在學註冊，且修讀雙聯學位者於兩校修業時間合計須達學士班至少 32 個月、碩士班至少 12 個月、博士班至少 24 個月。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _kmu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理高雄醫學大學選送學生出國研修、海外見實習暨教育部學海四項計畫（學海飛颺／惜珠／築夢／新南向築夢）、校內《學生國際移動力獎助金辦法》與各學院交換／雙聯學位（如杜肯大學藥學雙聯）甄選應繳資料：1. 國際事務處／各學院國際交換生或學海計畫申請表（須經導師或指導教授、所屬系所主管及學院院長初審核章；醫學院另須填具選填志願表與資料繳交檢核表）、2. 中英文歷年成績單正本（含學業總平均、GPA 與班級排名；依《選送學生出國研修辦法》第三條，須於高醫大就讀一學期以上且歷年學業總平均達 70 分［GPA 2.44］或班級排名前 50%，操行成績平均達 80 分以上且無懲處紀錄；申請學海飛颺者須達班排前 50% 或 GPA 3.0 以上，醫學院交換甄選佔總成績 40%）、3. 有效外語能力檢定證明影本（英語組須具 TOEFL iBT 69 / IELTS 6.0 / TOEIC 650 / 全民英檢中高級初試以上，日語組須具 JLPT N4 以上；醫學院日語組加分採計 N1–N5，歐美名校如賓州大學／哈佛／牛津／UCLA／杜肯雙聯須達 TOEFL iBT 80–100 或 IELTS 6.5–7.0）、4. 中英文自傳、個人履歷表（CV）與出國研修讀書／見實習計畫書（含申請動機、擬於目標姊妹校修習之專業領域課程或附設醫院海外臨床見實習／實驗室研究規劃）、5. 師長推薦信與家長同意書；經各系所與學院初審推薦排序後，於截止日前送交勵學大樓 4 樓國際事務處。",
        "study-plan": "撰寫高雄醫學大學出國交換、海外臨床見實習（醫學系 Clerkship、牙醫系、藥學系 APPE、護理系、物理治療、職能治療、呼吸治療、醫技、醫社、心理等）、海外實驗室研究或跨國雙聯學位（如美國杜肯大學 Duquesne University 藥學雙聯）必繳之《出國研修讀書／實習計畫書》與《中英文個人自傳／CV》。請具體說明赴外動機、擬於目標姊妹校修習之專業課程或臨床見實習科別／實驗室研究內容、外語能力準備，以及返國後學分抵免（依《高雄醫學大學學生出國期間有關學業及學籍處理要點》與《辦理跨國雙聯學制實施辦法》，兩校修業時間合計須達學士班至少 32 個月、碩士班至少 12 個月、博士班至少 24 個月，且於兩校修習學分數合計須超過畢業應修總學分數三分之一）與醫藥健康專業職涯規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀課程、跨國雙聯學位或海外臨床見實習之選課預審與教務核備（依《高雄醫學大學學生出國期間有關學業及學籍處理要點》與《辦理跨國雙聯學制實施辦法》規定，出國前須由所屬系所及教務處確認擬修習科目或臨床見實習學分與返國抵免對照；出國研修期間必須維持高雄醫學大學在學註冊，休學期間修習之學分不予採認；大陸地區醫事人員高等學校學歷依教育部規定不予採認醫事國考資格）。",
        "predeparture-notice": "於國際事務處或各學院公告錄取及獎學金核定名單後，配合國際事務處完成國外姊妹校提名（Nomination）、免疫接種與健康檢查證明（Immunization Record，歐美日醫牙藥護臨床見實習必備）及入學／見實習許可（Offer / Invitation Letter）取得；出國前須簽署《教育部學海計畫行政契約書》或《高醫大國際移動力獎助金切結書》、完成役男緩徵出境申請、購買涵蓋境外全期之海外醫療、意外及臨床實習責任保險（Malpractice Insurance），並確認已完成高雄醫學大學當學期註冊。",
        "return-report": "境外交換或見實習期滿返國後，教育部學海計畫受獎生須於返國 14 日內登入教育部學海計畫資訊網填報問卷並上傳 1,000–2,000 字中／英文成果報告書（含研修與臨床見實習照片 4 張以上），並於返國後 1 個月內檢附來回電子機票收據、登機證正本、護照出入境章影本、姊妹校正式成績單（或臨床見實習評估表／結業證書）及出國研修成果報告（提供國際事務處刊登於《學生國際交流經驗分享》專區），向國際事務處辦理獎補助款核銷結案及參加國際移動力成果分享會。",
        "credit-transfer": "境外交換或見實習期滿返國後持國外姊妹校核發之正式成績單正本（或臨床見實習評估表／修業完成證明）與課程大綱（Syllabus），依《高雄醫學大學學生出國期間有關學業及學籍處理要點》、《辦理跨國雙聯學制實施辦法》及《學生抵免學分辦法》向所屬系（所）、學院及教務處註冊課務組申請境外修習科目與實習學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "高雄醫學大學").replace("長庚", "高醫大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "高雄醫學大學《選送學生出國研修辦法》第三條與《教育部學海計畫甄選簡章》規定：須於高醫大就讀一學期以上，歷年學業總平均達 70 分（GPA 2.44）或班級排名前 50%（申請教育部學海飛颺者須達班級排名前 50% 或 GPA 3.0 以上），且操行成績平均達 80 分以上、在學期間無懲處紀錄。請檢附含 GPA 與班級排名百分比之中英文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（高醫大英語組基準 69+／歐美臨床見實習及雙聯 79–100+）", "IELTS 學術組（高醫大英語組基準 6.0+／歐美名校及雙聯 6.5–7.0+）", "TOEIC 聽讀測驗（高醫大英語組基準 650+／校內獎助 CEFR B2=785+）", "GEPT 全民英檢（中高級初試以上）", "JLPT 日語能力試驗（高醫大日語組基準 N4+；醫學院加分採計 N1–N5；東大／東北／慶應／長崎／昭和 N2–N3+）", "其他歐洲／東南亞外語檢定（依學海新南向築夢或姊妹校規定）", "大陸與香港姊妹校（香港大學／香港中文大學須英語證明；大陸姊妹校免外語檢定，大陸醫事學歷不予採認考照）"]
            field["help_text"] = "依高雄醫學大學《選送學生出國研修辦法》、《學生國際移動力獎助金辦法》與各學院交換甄選簡章規定：申請英語組須具 TOEFL iBT 69、IELTS 6.0、TOEIC 650 或全民英檢中高級初試以上，申請日語組須具 JLPT N4 以上（醫學院日語組加分採計 N1–N5，部分日本姊妹校要求 N2–N3）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://ciae2.kmu.edu.tw/index.php/zh-tw",
        source_checked_at=KMU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換／海外見實習／學海計畫申請表" if template.id == "exchange-application-data" else ("出國研修讀書／實習計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://ciae2.kmu.edu.tw/index.php/zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章", "所屬學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章", "所屬學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後辦理選課預審、姊妹校提名、免疫體檢與責任保險及學海或校內獎助簽約", "return-report": "返國 14 日內上傳學海成果報告並於 1 個月內繳交交換／見實習成果報告與核銷單據", "credit-transfer": "返國後持姊妹校正式成績單或見實習評估表辦理境外學分採認"}.get(template.id, "備齊申請表與附件（經家長、導師／指導教授、系所主管及院長簽章）於截止日前送交所屬學院及勵學大樓 4 樓國際事務處"),
        version="115準備工具-2026-10-28.1",
        destinations=["高雄醫學大學所屬系所與學院辦公室（初審推薦）", "高雄醫學大學國際事務處（高雄市三民區十全一路100號勵學大樓4樓）"],
        conditional_note="此為個人準備工具；高雄醫學大學教育部學海四項計畫（每年 12 月至翌年 2 月收件）、校內《學生國際移動力獎助金辦法》、各學院海外交換與臨床見實習（如醫學院每年 9–10 月甄選）及跨國雙聯學位須先經系所與學院核章，出國期間須維持高醫大在學註冊，且修讀雙聯學位者於兩校修業時間合計須達學士班至少 32 個月、碩士班至少 12 個月、博士班至少 24 個月。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _mcu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理銘傳大學選送學生出國研修（交換生／跨國雙聯學位）、大陸知名高校（985／211／省部共建）交換暨教育部學海計畫（學海飛颺／惜珠）及校內《甄選交換生獎助辦法》應繳資料：1. 出國研習線上申請表（於國教處線上表單完成填報後列印紙本，須經家長或監護人簽章同意，並送交系所主任核章推薦；每人最多可選填 5 所交換志願學校）、2. 中英文歷年成績單正本（含學業總平均、GPA 與班級排名；依《銘傳大學辦理學生出國研修實施細則》第三條，須於銘傳就讀滿一學期以上且歷年學業總平均達 70 分以上、操行成績平均達 80 分以上且無小過以上處分；申請教育部學海飛颺者須達歷年學業總平均 80 分以上或班排前 20%）、3. 兩年內有效之外語能力檢定證明影本（英語組基準為 TOEFL iBT 61 / IELTS 5.5 / TOEIC 550，歐美名校及雙聯學位須達 TOEFL iBT 79–80 / IELTS 6.0–6.5；日語組基準為 JLPT N2–N3；韓語組基準為 TOPIK 2–3 級或英語檢定；大陸高校交換免附外語檢定）、4. 中英文自傳與出國讀書計畫書（含申請動機、擬於目標姊妹校修習之專業領域課程及返國學分抵免與職涯規劃）、5. 師長推薦信與家長同意書；於截止日（秋季班 3 月中旬、春季班 9 月下旬）前送交台北校區 B 棟 2 樓或桃園校區 Q 棟 1 樓國際教育交流處。",
        "study-plan": "撰寫銘傳大學出國交換（歐美亞澳 65 所當期開放交換校及 42 所大陸 985／211 高校）與跨國雙聯學位（美國賽基諾州立大學／北阿拉巴馬大學／德州大學聖安東尼奧分校／紐約市立大學約翰杰刑事司法學院／林肯紀念大學、英國西英格蘭大學／諾桑比亞大學／艾塞克斯大學／巴斯思巴大學、日本產業能率大學等 10 校 14 學程）必繳之《出國讀書計畫書》與《中英文個人自傳》。請具體說明赴外動機、擬於目標姊妹校修習之專業課程、外語能力準備，以及返國後學分抵免（依《銘傳大學辦理學生出國研修實施細則》規定，出國期間須維持銘傳在學註冊，每學期至少修習相當於銘傳 6 學分或 2 門以上課程；深圳大學學分不得抵免）與國際職涯規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《銘傳大學辦理學生出國研修實施細則》與《與境外大學校院辦理跨國雙聯學制實施辦法》規定，出國前須由所屬系所及教務處確認擬修習科目與返國學分抵免對照；出國研修期間必須辦理銘傳大學註冊並繳交全額學雜費［雙聯學位依兩校協議繳交］，且每學期至少應修習相當於銘傳 6 學分或 2 門以上課程；注意大陸地區深圳大學非教育部認可名冊，所修學分不得抵免銘傳畢業學分）。",
        "predeparture-notice": "於國際教育交流處公告甄選錄取名單（面試佔 50%、在校成績 30%、書審讀書計畫 20%）後，依限繳交《錄取資格確認書》、《家長同意書》及保證金，配合國際教育交流處或大陸教育交流處完成姊妹校官方提名（Nomination）與入學許可（Offer Letter）取得；出國前須參加行前說明會、簽署《教育部學海計畫行政契約書》或《銘傳大學交換生獎助切結書》、完成役男緩徵出境申請、購買涵蓋境外全期之海外醫療及意外保險，並確認已完成銘傳當學期註冊繳費。",
        "return-report": "境外交換或雙聯研修期滿返國後 2 週至 1 個月內，須向國際教育交流處（或大陸教育交流處）繳交 1,500–2,000 字以上之《出國研習／交換學生心得報告書》電子檔與紙本（含研修與生活照片 4–6 張以上，提供刊登於國教處《心得分享》專區），教育部學海受獎生另須於返國 14 日內登入學海計畫資訊網上傳成果報告與問卷，並檢附來回電子機票收據、登機證正本、護照出入境章影本及姊妹校正式成績單辦理獎助學金核銷與保證金退還。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後持國外姊妹校核發之正式成績單正本與課程大綱（Syllabus），依《銘傳大學辦理學生出國研修實施細則》、《與境外大學校院辦理跨國雙聯學制實施辦法》及《學生抵免學分辦法》向所屬系（所）、學院及教務處註冊組申請境外修習科目學分採認（深圳大學學分不予採認）。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "銘傳大學").replace("長庚", "銘傳")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "銘傳大學《辦理學生出國研修實施細則》第三條與《教育部學海飛颺甄選簡章》規定：須於銘傳就讀滿一學期以上，歷年學業總平均達 70 分以上、操行成績平均達 80 分以上且無小過以上處分（在校學業成績佔甄選總分 30%）；申請教育部學海飛颺獎學金者，歷年學業總平均須達 80 分以上或班級排名前 20%。請檢附含 GPA 與班級排名之中英文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（銘傳英語組基準 61+／歐美名校及雙聯 79–80+）", "IELTS 學術組（銘傳英語組基準 5.5+／歐美名校及雙聯 6.0–6.5+）", "TOEIC 聽讀測驗（銘傳英語組基準 550+／部分歐亞姊妹校採計 600–785+）", "JLPT 日語能力試驗（銘傳日語組基準 N2–N3+；早稻田／明治／法政／中央／金澤／產能大雙聯 N1–N2+）", "TOPIK 韓語能力測驗（韓國姊妹校 2–4 級或英語檢定證明）", "歐洲語言檢定（德語 Goethe B1–B2／法語 DELF B1–B2，或修讀英語授課學程）", "大陸地區 985／211 高校交換（免外語檢定，依在學成績、讀書計畫與面試甄選）"]
            field["help_text"] = "依銘傳大學《辦理學生出國研修實施細則》與《2027-2028 交換學校資料庫一覽表》規定：申請英語組須具 TOEFL iBT 61、IELTS 5.5 或 TOEIC 550 以上（歐美名校與雙聯學位多要求 TOEFL iBT 79–80 或 IELTS 6.0–6.5），日語組須具 JLPT N2 或 N3 以上，韓語組須具 TOPIK 2–3 級或英語檢定。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://iee.mcu.edu.tw/%e7%94%b3%e8%ab%8b%e8%a6%81%e9%bb%9e/",
        source_checked_at=MCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國研習交換生／雙聯學位／學海計畫申請表" if template.id == "exchange-application-data" else ("出國讀書計畫書與中英文自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://iee.mcu.edu.tw/wp-content/uploads/sites/11/2026/02/MCU_Exchange_University_Database_Template_2027-2028.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後繳交確認書、家長同意書與保證金並辦理姊妹校提名及學海／校內獎助簽約", "return-report": "返國 14 日內上傳學海報告並於 1 個月內繳交交換心得報告與核銷單據", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "完成線上申請並列印紙本（經家長及系所主管簽章）於截止日前送交台北校區 B 棟 2 樓或桃園校區 Q 棟 1 樓國際教育交流處"),
        version="116準備工具-2026-10-21.1",
        destinations=["銘傳大學國際教育交流處（台北校區 B 棟 2 樓／桃園校區 Q 棟 1 樓）", "銘傳大學大陸教育交流處（台北校區 H 棟 3 樓，大陸高校交換）"],
        conditional_note="此為個人準備工具；銘傳大學出國交換（秋季班每年 3 月中旬截止、春季班每年 9 月下旬截止，最多選填 5 所志願）、大陸知名高校交換與跨國雙聯學位須先完成線上填報並列印紙本經家長及系所主管簽章，出國期間須維持銘傳在學註冊且每學期至少修讀相當於銘傳 6 學分或 2 門以上課程（深圳大學學分不得抵免）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntub_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺北商業大學海外及大陸地區交換學生、跨國雙聯學位暨教育部學海飛颺／惜珠與《王春滿清寒短期研修交流助學金》甄選應繳資料：1. 線上申請表與紙本核章表（於北商大出國交換學生申請系統 https://exchange.ntub.edu.tw/ 完成線上填報後列印紙本親筆簽名，送交系科所初審）、2. 家長或監護人切結書正本（2026 年版）、3. 出國進修計畫書（2026 年版，含自傳與讀書計畫，格式以 1,000–1,500 字為原則；依《學生申請交換生及雙聯學位生作業要點》p/406-1006-91803,r134.php 附件 PDF 第七點，需繳交外語證明之海外國家按「外語成績 60%＋在校歷年學業平均成績 20%＋在校歷年平均班級名次百分比 20%」計分，免附外語證明之大陸地區按「在校歷年學業平均成績 50%＋在校歷年平均班級名次百分比 50%」計分）、4. 歷年成績單正本（含學業總平均與歷年平均班級名次百分比；申請人須為研究所、二技一年級第二學期以上、四技二年級以上或五專四年級以上在學學生，且符合「在校學業總平均 80 分以上且前一學年每學期操行成績均為 A 以上」或「歷年平均班級名次前 70% 且前一學年每學期操行成績均為 A 以上」；申請學海飛颺須達總平均 80 分或班排前 40% 以內）、5. 2 年內有效外語能力檢定證明正本（英語組姊妹校只接受 TOEFL iBT 或 IELTS，不接受多益 TOEIC！日語組要求 JLPT N2 以上，韓語組要求 TOPIK 3 級以上；大陸地區姊妹校免附外語檢定）；將平台申請結果列印親筆簽名後，連同歷年成績單及正本外語成績單繳交至所屬系所。",
        "study-plan": "撰寫國立臺北商業大學交換生及雙聯學位甄選必繳之《出國進修計畫書》（2026 年版官方表格，含個人自傳與讀書計畫，1,000–1,500 字）。請具體說明赴外動機、擬於志願姊妹校修習之專業領域課程（出國期間每學期至少應修習與就讀系所相關之 2 門科目或 6 學分以上）、外語能力準備，以及返國後學分抵免與國際商管／創新設計職涯銜接規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《國立臺北商業大學學生申請交換生及雙聯學位生作業要點》規定，出國交換期間須維持北商大在學註冊並繳交全額學雜費，每學期至少應選修與就讀系所相關之 2 門科目或 6 學分以上；研究所學生交換期間以一學期為限）。",
        "predeparture-notice": "於國際事務處公告甄選錄取名單（依總積分高低及志願序分發）後，依限繳交《錄取同意書》（2026 年版）及《赴海外交換及雙聯研修計畫行政契約書》（一式三份，領取獎助學金者適用），配合國際事務處完成姊妹校官方提名（Nomination）與外校入學申請；出國前須參加行前說明會、完成役男緩徵出境申請、購買涵蓋境外全期之海外醫療及意外保險，並確認已完成北商大當學期註冊繳費。",
        "return-report": "境外交換或雙聯研修期滿返國後 1 個月內，須填寫《返校報到單》並繳交至少 1,000 字以上之《交換生心得報告》（含至少 4 張照片，含上課照片 1 張），教育部學海計畫受獎生另須於返國 14 日內上傳成果報告至教育部學海計畫資訊網，並檢附來回電子機票收據、登機證正本、護照出入境紀錄及姊妹校正式成績單向國際事務處辦理獎助學金核銷與返校銷假。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後持國外姊妹校核發之正式成績單正本與課程大綱（Syllabus），依《國立臺北商業大學學生申請交換生及雙聯學位生作業要點》及《學生抵免學分辦法》向所屬系（所）、學院及教務處申請境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺北商業大學").replace("長庚", "北商大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "北商大〈姊妹校交換作業辦法〉與《學生申請交換生及雙聯學位生作業要點》規定：申請人須為研究所、二技一年級第二學期以上、四技二年級以上或五專四年級以上在學學生，且符合「在校學業總平均 80 分以上且前一學年每學期操行成績均為 A 以上」或「歷年平均班級名次前 70% 且前一學年每學期操行成績均為 A 以上」（海外組甄選總積分：外語成績 60%＋歷年學業平均成績 20%＋歷年平均班級名次百分比 20%；大陸組：歷年學業平均成績 50%＋歷年平均班級名次百分比 50%）；申請教育部《學海飛颺》獎助學金者，須達總平均 80 分以上或歷年平均班級名次前 40% 以內。請檢附含總平均與歷年平均班級名次百分比之中文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（英語組只接受托福或雅思！韓國天主教 65+／匹茲堡州立 68+／一般英語組 73+／荷德法澳雙聯 80+／捷克理工 87+／舊金山州立 88+／萊茵瓦爾碩士 100+）", "IELTS 學術組（英語組只接受托福或雅思！一般英語組 5.5+／匹茲堡州立及荷德法澳雙聯 6.0+／捷克理工及舊金山州立與萊茵瓦爾碩士 6.5+）", "JLPT 日語能力試驗（日語組千葉商大／小樽商大／人間環境／亞細亞 N2+；新潟大學須同時具備 N2 及 TOEFL 73 / IELTS 5.5）", "TOPIK 韓語能力測驗（韓語組慶北／光雲／全北／東亞 3 級以上，或以 TOEFL 73 / IELTS 5.5 申請英語組）", "大陸地區姊妹校（免附外語檢定證明；按歷年學業平均成績 50%＋歷年平均班級名次百分比 50% 計分）"]
            field["help_text"] = "依北商大〈姊妹校交換作業辦法〉明文規定：2 年內有效外語成績單，英文「只」接受托福（TOEFL iBT）或雅思（IELTS）成績，不接受多益（TOEIC）成績！外語成績佔海外組甄選總積分 60%（依《外語成績積分對照表》換算，最高 60 分；大陸地區免附外語檢定，按學業平均 50%＋班排 50% 計分）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ntub.edu.tw/p/405-1006-57507,c3152.php?Lang=zh-tw",
        source_checked_at=NTUB_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國進修計畫書（2026年版）、家長切結書與錄取同意書" if template.id == "exchange-application-data" else ("出國進修計畫書（2026年版，含自傳與讀書計畫）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.ntub.edu.tw/p/412-1006-3153.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後繳交錄取同意書與行政契約書（一式三份）並辦理姊妹校提名", "return-report": "返國後 1 個月內繳交返校報到單與至少 1,000 字以上交換生心得報告（含至少 4 張照片）並完成核銷", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "於出國交換學生申請系統（exchange.ntub.edu.tw）完成線上申請並將簽名紙本連同歷年成績單與正本外語成績單繳交至所屬系所"),
        version="116準備工具-2026-10-28.1",
        destinations=["國立臺北商業大學各所屬系所（初審收件）", "國立臺北商業大學國際事務處（複審）"],
        conditional_note="此為個人準備工具；北商大海外及大陸地區交換學生甄選每年分兩梯次（每年 11/1–11/30［逢例假日順延一天，於申請之隔年度出國交換一學期或一學年］及 5/1–5/31［就 11 月申請梯次交換後剩餘名額，開放二技及研究所優先申請，於申請之隔年度第 2 學期出國交換一學期］），須先於出國交換學生申請系統（https://exchange.ntub.edu.tw/）完成線上填報，並將簽名紙本、2026 年版出國進修計畫書、家長切結書、歷年成績單正本（含班排百分比）及 2 年內有效外語檢定證明正本（英語組僅採認托福或雅思，不接受多益）繳交至所屬系所。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ncnu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立暨南國際大學出國交換學生、跨國雙聯學位暨教育部學海飛颺／惜珠與校內《學生出國研修獎助學金》甄選應繳資料：1. 出國交換學生申請表（經導師／指導教授及所屬系所主管核章，至多選填 3 至 5 所志願姊妹校）、2. 家長或監護人同意書正本、3. 中／英文研修計畫書與自傳（Study Plan & Autobiography，約 1,000–2,000 字；校內甄選依書面審查 50%［歷年學業成績、語言檢定、研修計畫］與口試 50% 評定）、4. 中／英文歷年成績單正本（含學業總平均或 GPA 及歷年班級名次百分比；校內交換基準為歷年平均 70 分以上或班排前 50% 且操行 80 分以上，申請教育部《學海飛颺》須達班排前 30% 或 GPA 3.0 以上）、5. 有效外語能力檢定證明影本（英語組基準為 TOEFL iBT 79／IELTS 6.0／TOEIC 750／全民英檢中高級，日語組為 JLPT N2–N3，韓語組為 TOPIK 2–4 級；大陸地區姊妹校免附外語檢定）、6. 教授推薦信及在學證明；於收件截止日前將紙本與電子檔送交行政大樓 3 樓國際及兩岸事務處國際合作組。",
        "study-plan": "撰寫國立暨南國際大學出國交換生、雙聯學位及學海飛颺甄選必繳之《中／英文出國研修計畫書與自傳》（Study Plan & Autobiography，約 1,000–2,000 字；書面審查佔甄選總分 50%）。請具體說明赴外動機、擬於志願姊妹校修習之專業領域課程（依《選送學生出國研修辦法》規定，出國交換期間須維持暨大在學註冊，每學期於姊妹校至少應修習相當於暨大 6 學分或 2 門以上課程）、外語能力準備，以及返國後學分抵免與職涯發展規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《國立暨南國際大學選送學生出國研修辦法》規定，出國交換期間須完成暨大註冊並繳交全額學雜費，每學期至少應選修相當於暨大 6 學分或 2 門以上專業課程；雙聯學位生須依兩校雙聯協議修畢規定學分）。",
        "predeparture-notice": "於國際及兩岸事務處公告甄選錄取名單（書面審查 50%＋口試 50%）後，依限繳交《錄取資格確認書》及《家長同意書》，配合國際合作組完成姊妹校官方提名（Nomination）與外校入學申請；出國前須參加行前說明會、完成役男緩徵出境申請、簽署《教育部學海計畫或校內出國研修獎助行政契約書》、購買涵蓋境外全期之海外醫療及意外保險，並確認已完成暨大當學期註冊繳費。",
        "return-report": "境外交換或雙聯研修期滿返國後 1 個月內，須向國際及兩岸事務處繳交 1,500–2,000 字以上之《出國交換／研修心得報告書》（含研修與生活照片 4 張以上，供刊登於國際處《心得分享》專區），教育部學海計畫受獎生另須於返國 14 日內上傳成果報告至教育部學海計畫資訊網，並檢附來回電子機票收據、登機證正本、護照出入境紀錄及姊妹校正式成績單辦理獎助學金核銷與返校程序。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後持國外姊妹校核發之正式成績單正本與課程大綱（Syllabus），依《國立暨南國際大學選送學生出國研修辦法》及《學生抵免學分辦法》向所屬系（所）、學院及教務處申請境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立暨南國際大學").replace("長庚", "暨大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "暨大《選送學生出國研修辦法》規定：歷年學業成績總平均須達 70 分以上（或歷年班級排名百分比前 50% 以內），且操行成績平均達 80 分以上；申請教育部《學海飛颺》獎助學金者，須達歷年學業成績班排前 30% 以內（或 GPA 3.0 以上）。請檢附含總平均與歷年班級名次百分比之中／英文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（英語組一般基準 79+／部分姊妹校 61–72+／歐美雙聯 80–90+）", "IELTS 學術組（英語組一般基準 6.0+／部分姊妹校 5.5+／歐美雙聯 6.5+）", "TOEIC 多益測驗（校內英語組基準 750+ 或全民英檢中高級，惟須確認目標姊妹校是否接受 TOEIC）", "JLPT 日語能力試驗（日語組專門課程 N2+／日語研修或部分日本姊妹校 N3+）", "TOPIK 韓語能力測驗（韓語組韓國姊妹校 2–4 級以上，或以英語檢定申請英語授課課程）", "大陸地區姊妹校（免附外語檢定證明；以歷年學業成績、研修計畫與口試成績評選）"]
            field["help_text"] = "依暨大《選送學生出國研修辦法》及《115-2 出國交換學生申請簡章》規定：英語組姊妹校一般要求 TOEFL iBT 79、IELTS 6.0、TOEIC 750 或全民英檢中高級以上（實際依各姊妹校門檻為準），日語組要求 JLPT N2 或 N3 以上，韓語組要求 TOPIK 2–4 級以上。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ncnu.edu.tw/p/412-1017-269.php?Lang=zh-tw",
        source_checked_at=NCNU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換學生申請表、家長同意書與錄取確認書" if template.id == "exchange-application-data" else ("中／英文出國研修計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.ncnu.edu.tw/p/412-1017-273.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取後繳交錄取確認書與學海／校內獎助行政契約書並辦理姊妹校提名", "return-report": "返國後 1 個月內繳交 1,500–2,000 字以上出國研修心得報告書並完成獎助核銷", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "備齊核章紙本申請表與必繳附件於截止日前送交行政大樓 3 樓國際及兩岸事務處國際合作組"),
        version="116準備工具-2026-10-27.1",
        destinations=["國立暨南國際大學國際及兩岸事務處國際合作組（行政大樓 3 樓）"],
        conditional_note="此為個人準備工具；暨大出國及赴大陸地區交換學生甄選每年分兩梯次（秋季班約每年 2–3 月、春季班約每年 9–10 月截止），須檢附經家長及系所主管簽章之申請表、中英文歷年成績單正本（含班排）、中英文研修計畫與自傳及有效外語檢定證明送交國際及兩岸事務處。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ndhu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立東華大學國際暨大陸地區出國交換學生、國際移動力先鋒計畫、跨國雙聯學位暨教育部學海飛颺／惜珠與校內《出國交換獎助學金》甄選應繳資料：1. 線上申請表（於出國交換學生申請系統 http://ias.ndhu.edu.tw/intstud/ 選填 2 至 6 個志願，首次申請者優先分發）、2. 家長或監護人同意書正本、3. 讀書計畫（Study Plan，佔書審總分 35%）與任務企劃書（Mission Proposal，佔書審總分 35%，規劃於交換期間推廣臺灣與東華或執行跨文化任務）、4. 中／英文歷年成績單正本（含 GPA，前一學期或歷年平均 GPA 須達 2.5／4.5 以上；申請校內出國交換獎助學金須歷年 GPA 達 3.3 以上）、5. 有效外語能力檢定證明影本（與學業成績合計佔書審 20%；英語組基準為 TOEFL iBT 61–80／IELTS 5.5–6.5／TOEIC 650–785，日語組為 JLPT N1–N3，韓語組為 TOPIK 2–4 級；大陸地區姊妹校免附外語檢定）、6. 其他優秀表現佐證資料（佔書審 10%；具國際處接待義工證明加總分 1 分、修畢全球研究與國際事務學程加總分 1 分）。",
        "study-plan": "撰寫國立東華大學出國交換生、先鋒計畫、雙聯學位及出國交換獎助學金甄選必繳之《讀書計畫（Study Plan，佔書審 35%）與任務企劃書（Mission Proposal，佔書審 35%）》（兩項合計佔校內書面審查總分 70%）。讀書計畫請具體說明赴外動機、擬於志願姊妹校修習之課程（依《國際交換學生出國計畫作業辦法》規定，交換期間須維持東華在學註冊，每學期至少修讀 2 門課［含 1 門專業課程、1 門非專業課程］且成績及格）與返國學分抵免規劃；任務企劃書請說明預計於海外交換期間執行之臺灣與東華校園推廣或跨文化專題計畫。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《國立東華大學國際交換學生出國計畫作業辦法》與《學生出國選修課程實施辦法》規定，出國交換期間須完成東華註冊並繳交全額學雜費，每學期至少修讀 2 門課［含 1 門專業課程、1 門非專業課程］且及格；歐洲 ECTS 學分 × 1/2、英國 CATS 學分 × 1/4、美日陸約 1:1 折算）。",
        "predeparture-notice": "於國際事務處公告甄選錄取名單（2027年第一次甄選於 2026/10/30 12:00 公告）後，依限於 2026/10/27～11/02 完成線上確認並繳交《家長同意書》，配合全球移動組完成姊妹校官方提名（Nomination）與外校入學申請；出國前須參加行前說明會、完成《出國程序單》、簽署《教育部學海計畫或校內出國交換獎助行政契約書》、購買涵蓋境外全期之海外醫療及意外保險（保額至少新臺幣 100 萬元以上），並確認已完成東華當學期註冊繳費。",
        "return-report": "境外交換或雙聯研修期滿返國後 1 個月內（春季班於 3 月 31 日前、秋季班於 10 月 31 日前），須向國際事務處繳交《回國程序單》、姊妹校正式成績單、1,500–2,000 字之《出國交換學生心得報告》（含任務企劃書執行成果與照片 4 張以上）及 5 頁以上簡報或 3–5 分鐘影片，並檢附來回電子機票收據、登機證正本及護照出入境紀錄辦理獎助學金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後 1 個月內持國外姊妹校核發之正式成績單正本與課程大綱（Syllabus），依《國立東華大學學生出國選修課程實施辦法》（歐洲 2 ECTS 折算 1 學分、英國 4 CATS 折算 1 學分、美日陸約 1:1 折算）向所屬系（所）、學院及教務處申請境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立東華大學").replace("長庚", "東華")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "東華《2027年第一次國際交換學生甄選簡章》與《國際交換學生出國計畫作業辦法》規定：前一學期或歷年平均 GPA 須達 2.5（滿分 4.5，約百分制 70 分）以上；申請校內出國交換獎助學金者，歷年平均 GPA 須達 3.3 以上且具外語檢定證明。請檢附含 GPA 之中／英文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（英語組一般基準 61–79+／歐美澳名校與雙聯學位 79–90+）", "IELTS 學術組（英語組一般基準 5.5–6.0+／歐美澳名校與雙聯學位 6.0–6.5+）", "TOEIC 多益測驗（校內英語組與亞洲英語授課學程基準 650–785+）", "JLPT 日語能力試驗（日語組北海道／東北／青山／立教／廣島等 N1–N2+，部分日本姊妹校接受 N3+）", "TOPIK 韓語能力測驗（韓語組中央／韓外大／首爾市立／慶北／全南等 2–4 級以上）", "大陸地區姊妹校（中文授課免附外語檢定證明；若有外語成績仍可納入書審 20% 評分）"]
            field["help_text"] = "依東華《2027年第一次國際交換學生甄選簡章》規定：學業成績與外語能力合計佔校內書面審查 20%，申請國際交換及校內獎助學金均須檢附符合志願校門檻之有效外語能力證明（大陸交換免附）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ndhu.edu.tw/p/412-1027-21499.php?Lang=zh-tw",
        source_checked_at=NDHU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換學生線上申請表（2–6志願）、家長同意書與出返國程序單" if template.id == "exchange-application-data" else ("讀書計畫（35%）與任務企劃書（35%）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.ndhu.edu.tw/p/412-1027-21500.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "於 2026/10/27～11/02 完成線上錄取確認、簽署行政契約書與辦理出國程序單", "return-report": "返國後 1 個月內（春季班 3/31 前、秋季班 10/31 前）繳交回國程序單、1,500–2,000 字心得報告與簡報／影片", "credit-transfer": "返國後 1 個月內持姊妹校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "於出國交換申請系統 ias.ndhu.edu.tw 完成線上填報（2–6志願）並上傳書審文件"),
        version="116準備工具-2026-10-28.1",
        destinations=["國立東華大學國際事務處全球移動組（花蓮縣壽豐鄉大學路二段 1 號行政大樓 601 室）"],
        conditional_note="此為個人準備工具；東華出國交換學生甄選每年分兩梯次（第一次於 8–10 月申請次年春季班及秋季班，第二次於 2–3 月申請同年秋季班剩餘名額），須於 http://ias.ndhu.edu.tw/intstud/ 選填 2–6 個志願並上傳讀書計畫（35%）、任務企劃書（35%）、歷年成績單（GPA 2.5+）與外語檢定證明。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _thu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理東海大學赴全球姊妹校交換甄試（分為「全球暨港澳組」與「大陸組」）、美國 13 校跨國雙聯學位暨教育部學海飛颺／惜珠與校內《高教深耕國際移動力活動獎補助》甄選應繳資料：1. 線上申請表與紙本送件檢核表（須經系主任或指導教授簽章；自 2026 年秋季甄試起取消口試，改依書面加權總分排序並參加「現場唱名選填學校」）、2. 家長同意書正本及報名費新臺幣 500 元繳費收據（至總務處出納組繳交，報名後概不退還）、3. 歷年成績單與歷年學期名次證明書正本（全球暨港澳組歷年 GPA 須達 2.5 以上，大陸組歷年 GPA 須達 2.0 以上；甄試成績含歷年學期班排名百分比平均 20%＋歷年學期 GPA 平均 15%）、4. 有效外語能力檢定證明（佔甄試成績 30%，採認 TOEFL ITP 430+／TOEFL iBT 42+／IELTS 5.0+／CEFR B1–C2／JLPT N5–N1／TOPIK 1–6 級；大陸組免附且外語 0%）、5. 學行優良表現佐證資料（佔甄試成績 35%，最多列計 7 項，含培力英檢 BESTEP、EMI 全英授課及格、學業優良獎、社團幹部等）與基本勞作教育完成證明（加總分 5 分）。",
        "study-plan": "撰寫東海大學赴全球姊妹校交換甄試、雙聯學位及教育部學海飛颺／惜珠獎補助必繳之《出國學習計畫書》（約 1,000–2,000 字）。請具體說明赴外動機、擬於志願姊妹校修習之課程規劃（依《學生境外學習辦法》規定，交換期間須維持東海在學學籍並繳交東海全額學雜費，每學期於姊妹校至少須修讀 2 門課或 6 學分以上）、個人學行優良表現（EMI 修課、國際交流經驗或專業競賽成果），以及返國後學分抵免與職涯銜接規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或美國雙聯學位之選課預審與教務核備（依《東海大學學生境外學習辦法》規定，出國交換期間須辦理東海註冊並繳交東海全額學雜費［自費交換生則同時繳交東海與姊妹校學雜費］，每學期至少修讀 2 門課或 6 學分以上；同一教育階段赴境外研修期限除雙聯學位外合計以一學年為限）。",
        "predeparture-notice": "於國際暨兩岸合作處公告甄試成績排序並完成「現場唱名選填學校」（2027 春季甄試於 2026/10/28 下午 2:00 舉行，本人或代理人須攜帶身分證或學生證正本出席，唱名三次未到視同棄權）後，繳交保證金新臺幣 10,000 元（至出納組繳交，完成交換返國繳交心得報告後無息退還；無故放棄者沒收）、配合國際處辦理姊妹校提名（Nomination）與外校入學申請，並完成行前說明會、役男緩徵出境及海外醫療保險。",
        "return-report": "境外交換或雙聯研修期滿返國後 1 個月內，須向國際暨兩岸合作處繳交 1,000–2,000 字以上之《返國交換學生研修心得報告書》（含研修與生活照片，供刊登於國際處《心得分享》專區）、姊妹校正式成績單及出入境證明，辦理保證金新臺幣 10,000 元無息退還與教育部學海計畫／高教深耕國際移動力獎補助核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後持國外姊妹校核發之正式成績單正本與課程大綱（Syllabus），依《東海大學學生境外學習辦法》及《學生抵免學分辦法》向所屬系（所）、學院及教務處註冊課務組申請境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "東海大學").replace("長庚", "東海")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "東海《赴全球姊妹校交換甄試簡章》規定：全球暨港澳組歷年學期 GPA 須達 2.5（約 70 分）以上，大陸組歷年學期 GPA 須達 2.0 以上；甄試總分含歷年學期班排名百分比平均 20%＋歷年學期 GPA 平均 15%＋學行優良表現 35%（完成基本勞作教育另加總分 5 分）。請檢附歷年成績單與歷年學期名次證明書正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（Level A 114+ 30%／Level B 102+ 25%／Level C 95+ 20%／Level D 87+ 18%／Level E 72+ 15%／Level F 42+ 8%）", "IELTS 學術組（Level A 8.5+ 30%／Level B 7.5+ 25%／Level C 7.0+ 20%／Level D 6.5 18%／Level E 6.0 15%／Level F 5.0–5.5 8%）", "TOEFL ITP（Level B 660+ 25%／Level C 627+ 20%／Level D 585+ 18%／Level E 543+ 15%／Level F 460+ 8%／Level G 430+ 4%）", "JLPT 日語能力試驗（N1 滿分 Level A 30%／N1 合格 Level B 25%／N2 Level C 20%／N3 Level E 15%／N4 Level F 8%／N5 Level G 4%）", "TOPIK 韓語能力測驗（6級 Level A 30%／5級 Level B 25%／4級 Level D 18%／3級 Level E 15%／2級 Level F 8%／1級 Level G 4%）", "大陸組姊妹校（免附外語檢定證明；外語能力項目 30% 於大陸組一律不計分）"]
            field["help_text"] = "依東海《赴全球姊妹校交換甄試簡章》外語能力計分表（佔甄試總分 30%，擇最優單一成績採計）：採認 TOEFL ITP、TOEFL iBT、IELTS、CEFR 歐語檢定、JLPT 及 TOPIK（培力英檢 BESTEP 可於學行優良表現加 5 分；一般交換不採計 TOEIC）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oir.thu.edu.tw/front/301_ex_overview/302_Out_EX_Prog/302_1_Qualifica?lang=tw",
        source_checked_at=THU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="赴全球姊妹校交換甄試申請表、家長同意書與學行優良表現證明" if template.id == "exchange-application-data" else ("出國學習計畫書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oir.thu.edu.tw/upload/ck/files/2027%E5%B9%B4%E6%98%A5%E5%AD%B8%E6%9C%9F%E6%9D%B1%E6%B5%B7%E5%A4%A7%E5%AD%B8%E8%B5%B4%E5%85%A8%E7%90%83%E5%A7%8A%E5%A6%B9%E6%A0%A1%E4%BA%A4%E6%8F%9B%E7%94%84%E8%A9%A6%E7%B0%A1%E7%AB%A01012%E6%9B%B4.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "所屬系所主任或指導教授簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "出席現場唱名選填學校並繳交保證金 $10,000 元，配合辦理姊妹校提名與入學申請", "return-report": "返國後 1 個月內繳交研修心得報告書與正式成績單辦理保證金 $10,000 元退還及獎補助核銷", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "完成線上報名並將核章紙本申請表、家長同意書、報名費 $500 收據、歷年成績單（含名次證明）與外語／學行優良證明送交國際暨兩岸合作處"),
        version="116準備工具-2026-10-28.1",
        destinations=["東海大學國際暨兩岸合作處境外學生事務組（臺中市西屯區臺灣大道四段 1727 號語文館 LF102）"],
        conditional_note="此為個人準備工具；東海大學赴全球姊妹校交換甄試每年分兩梯次（春季甄試約 9–10 月報名、秋季甄試約 2–3 月報名，自 2026 秋季甄試起取消口試），須完成線上申請並將核章紙本、報名費 500 元收據、歷年成績單與名次證明（全球暨港澳組 GPA 2.5+、大陸組 GPA 2.0+）、外語檢定（30%）與學行優良表現證明（35%）送交國際暨兩岸合作處，並依時出席「現場唱名選填學校」。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _shu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理世新大學赴國外及大陸港澳姊妹校交換學生甄選、跨國雙聯學位暨教育部學海飛颺／惜珠與校內出國研修獎助學金應繳資料：1. 交換學生甄選申請表（須經系所主任簽章）、2. 家長或監護人同意書正本、3. 歷年成績單正本（含班／系排名百分比；赴國外交換一般須歷年平均 75 分或班排前 50%，赴大陸交換一般須歷年平均 70 分以上且操行 80 分以上）、4. 中英文自傳與出國研修讀書計畫書（約 1,000–1,500 字）、5. 有效外語能力檢定證明（英語組 TOEFL iBT 61–80／IELTS 5.5–6.5／TOEIC 600–750、日語組 JLPT N2–N3、韓語組 TOPIK 2–4 級；大陸及港澳地區免附外語檢定）與師長推薦信及相關獲獎／社團有利審查資料。",
        "study-plan": "撰寫世新大學赴國外及大陸港澳姊妹校交換甄選、雙聯學位及教育部學海飛颺／惜珠獎補助必繳之《出國研修讀書計畫書》（約 1,000–1,500 字）。請具體說明赴外動機、擬於志願姊妹校修習之傳播、管理、人文社會或法律專業課程規劃（依世新大學《學生出國選修課程實施辦法》規定，交換期間須維持世新在學學籍並繳交世新全額學雜費，每學期於姊妹校至少須修習相當於本校 6 學分或 2 門課以上）、語言準備及返國後學分抵免與職涯銜接規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或雙聯學位之選課預審與教務核備（依《世新大學學生出國選修課程實施辦法》及《學生抵免學分辦法》規定，出國交換期間須辦理世新註冊並繳交全額學雜費，每學期至少修讀相當於本校 6 學分或 2 門課以上；出國交換以一學期或一學年為原則）。",
        "predeparture-notice": "獲國際暨兩岸事務處公告錄取後於期限內繳交《錄取確認書》與保證金新臺幣 5,000 元（完成交換返國繳交心得報告及辦理離校手續後無息退還；無故放棄者沒收），配合辦理姊妹校提名（Nomination）與外校入學申請，並完成行前說明會、役男出境緩徵及海外醫療與意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後 1 個月內，須向國際暨兩岸事務處（或兩岸事務處）繳交 1,500–2,000 字以上之《交換學生返國研修心得報告書》（含研修與生活照片至少 4–6 張，供刊登於國際處《歷屆交換生心得》專區）、姊妹校正式成績單及出入境證明，辦理保證金新臺幣 5,000 元無息退還與教育部學海計畫／校內獎助學金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後持境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《世新大學學生出國選修課程實施辦法》及《學生抵免學分辦法》向所屬系（所）、院及教務處註冊課務組申請境外修習科目學分採認。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "世新大學").replace("長庚", "世新")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "世新《選送學生出國研修甄選辦法》及簡章規定：赴國外交換歷年學業總平均一般須達 75 分（GPA 3.0）以上或班排名前 50%（赴大陸交換一般須達 70 分以上），且操行成績平均達 80 分以上；申請教育部學海飛颺者歷年成績須達班排名前 30%（或 GPA 3.2 以上）。請檢附含班／系排名之歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（一般交換 61–79+／歐美及雙聯 79–80+）", "IELTS 學術組（一般交換 5.5–6.0+／歐美及雙聯 6.0–6.5+）", "TOEIC 多益聽讀（亞洲及部分英語授課姊妹校採認 600–750+）", "JLPT 日語能力試驗（日本姊妹校一般要求 N2 或 N3 以上）", "TOPIK 韓語能力測驗（韓國語授課組要求 2–4 級以上；英語授課組可憑英檢申請）", "大陸及港澳地區姊妹校（免附外語檢定證明；以歷年學業成績、讀書計畫及面試審查）"]
            field["help_text"] = "依世新《赴國外姊妹校交換學生甄選簡章》規定：英語組採認 TOEFL iBT、IELTS、TOEIC 或全民英檢中高級；日語組採認 JLPT N1–N3；韓語組採認 TOPIK 2–6 級；赴大陸及港澳地區交換免外語檢定。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://global.web.shu.edu.tw/%e5%ad%b8%e7%94%9f%e4%ba%a4%e6%b5%81-%e8%b5%b4%e5%a4%96%e7%a0%94%e4%bf%ae/",
        source_checked_at=SHU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="交換學生甄選申請表、家長同意書與自傳讀書計畫" if template.id == "exchange-application-data" else ("出國研修讀書計畫書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://global.web.shu.edu.tw/wp-content/uploads/sites/46/2026/09/2027%E6%98%A5%E5%AD%A3%E7%8F%AD%E8%B5%B4%E5%A4%96%E4%BA%A4%E6%8F%9B%E7%94%84%E9%81%B8%E7%B0%A1%E7%AB%A0.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "所屬系所主任或指導教授簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "繳交錄取確認書與保證金 $5,000 元，配合辦理姊妹校提名與入學申請", "return-report": "返國後 1 個月內繳交研修心得報告書與正式成績單辦理保證金 $5,000 元退還及獎補助核銷", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱辦理境外學分採認"}.get(template.id, "完成校內甄選報名並將核章紙本申請表、家長同意書、歷年成績單（含排名）、自傳、讀書計畫與外語檢定證明送交國際暨兩岸事務處（或兩岸事務處）"),
        version="116準備工具-2026-10-30.1",
        destinations=["世新大學國際暨兩岸事務處／兩岸事務處（臺北市文山區木柵路一段 17 巷 1 號舍我樓 R201／M201）"],
        conditional_note="此為個人準備工具；世新大學赴國外及大陸港澳姊妹校交換甄選每年分兩梯次（春季班約前一年 9–10 月報名、秋季班約當年 2–3 月報名），須將核章紙本申請表、家長同意書、歷年成績單（含班排）、中英文自傳、讀書計畫及外語檢定證明送交國際暨兩岸事務處（赴大陸及港澳送交兩岸事務處），並參加校內面試審查。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _pu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理靜宜大學（411遊留學中心）出國交換、大陸交換、ISEP 國際交換計畫、跨國雙聯學位暨教育部學海飛颺／惜珠與 411 出國留學圓夢計畫應繳資料：1. 出國交換／雙聯研修申請表（須經系所主任簽章）、2. 家長或監護人同意書正本、3. 中英文歷年成績單正本（含班／系排名百分比；赴國外交換一般須歷年平均 70 分／GPA 2.5 以上或班排前 50%，歐美／ISEP／雙聯一般須 75 分／GPA 3.0 以上，且操行 80 分以上）、4. 中英文自傳與出國研修讀書計畫書（約 1,000–1,500 字）、5. 有效外語能力檢定證明（英語組 TOEFL iBT 61–79／IELTS 5.5–6.0／TOEIC 550–750、日語組 JLPT N2–N4、韓語組 TOPIK 2–4 級、西語 DELE A2–B2、法語 DELF／德語 Goethe；大陸地區交換免附外語檢定）與師長推薦信。",
        "study-plan": "撰寫靜宜大學赴國外及大陸姊妹校交換甄選、ISEP、雙聯學位及教育部學海飛颺／惜珠獎補助必繳之《出國研修讀書計畫書》（約 1,000–1,500 字）。請具體說明赴外動機、擬於志願姊妹校修習之專業或語言課程規劃（依靜宜大學《出國研修學生科目學分抵免辦法》規定，交換期間須維持靜宜在學註冊，交換生繳交靜宜全額學費並免繳雜費，且返國後至少須辦理抵免一科以上）、語言準備及返國後學分抵免與職涯銜接規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程、ISEP 或雙聯學位之選課預審與教務核備（依《靜宜大學與境外大學辦理雙聯學制實施辦法》及《出國研修學生科目學分抵免辦法》規定，交換生出國期間繳交靜宜全額學費並免繳雜費、雙聯生繳交靜宜全額學雜費；歐洲學分按 2 ECTS = 靜宜 1 學分、英國學分按 4 CATS = 靜宜 1 學分、美日韓及大陸按 1:1 換算，且返國後至少須抵免一科）。",
        "predeparture-notice": "獲國際暨兩岸事務處（411遊留學中心）公告錄取後於期限內完成錄取確認，配合辦理姊妹校或 ISEP 提名（Nomination）與外校入學申請，並完成行前說明會、役男出境緩徵及海外醫療與意外保險。",
        "return-report": "境外交換、ISEP 或雙聯研修期滿返國後 1 個月內，須向國際暨兩岸事務處（411遊留學中心）繳交 1,500–2,000 字以上之《出國交換／研修學生心得報告書》（含研修與生活照片至少 4–6 張，供刊登於 411 遊留學中心《經驗分享》專區）、姊妹校正式成績單及出入境證明，辦理教育部學海計畫／411 出國留學圓夢計畫／寰宇外語教育獎助學金核銷。",
        "credit-transfer": "境外交換、ISEP 或雙聯研修期滿返國後次學期開學兩個月內，須持境外姊妹校核發之正式成績單正本與課程大綱（Syllabus），依《靜宜大學出國研修學生科目學分抵免辦法》向所屬系（所）、院及綜合業務處申請境外修習科目學分抵免（強制規定至少須抵免一科）。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "靜宜大學").replace("長庚", "靜宜")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "靜宜《出國研修辦法》及 411 遊留學中心甄選規定：赴國外及大陸交換歷年學業總平均一般須達 70 分（GPA 2.5）以上或班排名前 50%（歐美、ISEP 及雙聯學位一般須達 75 分／GPA 3.0 以上），且操行成績平均達 80 分以上；申請教育部學海飛颺者歷年成績須達班排名前 30%（或 GPA 3.0 以上）。請檢附含班／系排名之中英文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（一般交換 61–79+／ISEP 及雙聯 79–80+）", "IELTS 學術組（一般交換 5.5–6.0+／ISEP 及雙聯 6.0–6.5+）", "TOEIC 多益聽讀（亞洲及部分英語授課姊妹校採認 550–750+）", "JLPT 日語能力試驗（日本姊妹校要求 N1–N4，一般交換要求 N2 或 N3 以上）", "TOPIK 韓語能力測驗（韓國姊妹校韓語授課組要求 2–4 級以上）", "DELE 西語檢定／DELF 法語檢定／Goethe 德語檢定（西語、法語、德語區姊妹校採認 A2–B2）", "大陸地區姊妹校（免附外語檢定證明；以歷年學業成績、讀書計畫及面試審查）"]
            field["help_text"] = "依靜宜 411 遊留學中心甄選規定：英語組採認 TOEFL iBT、IELTS、TOEIC 或全民英檢中高級；日語組採認 JLPT N1–N4；韓語組採認 TOPIK 2–6 級；西語組採認 DELE A2–B2；赴大陸地區交換免外語檢定。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://411.pu.edu.tw/p/426-1073-4.php?Lang=zh-tw",
        source_checked_at=PU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="411出國研修申請表、家長同意書與自傳讀書計畫" if template.id == "exchange-application-data" else ("出國研修讀書計畫書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://411.pu.edu.tw/var/file/73/1073/img/1593/827651153.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "所屬系所主任或指導教授簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "完成錄取確認並配合辦理姊妹校／ISEP 提名與外校入學申請", "return-report": "返國後 1 個月內繳交研修心得報告書與正式成績單辦理學海／圓夢獎助學金核銷", "credit-transfer": "返國後次學期開學兩個月內持正式成績單與課綱辦理學分抵免（至少須抵免一科）"}.get(template.id, "完成校內甄選報名並將核章紙本申請表、家長同意書、中英文歷年成績單（含排名）、自傳、讀書計畫與外語檢定證明送交國際暨兩岸事務處（411遊留學中心）"),
        version="116準備工具-2026-10-30.1",
        destinations=["靜宜大學國際暨兩岸事務處（411遊留學中心，臺中市沙鹿區臺灣大道七段 200 號主顧樓 111 室）"],
        conditional_note="此為個人準備工具；靜宜大學（411遊留學中心）每學期辦理三次出國交換生甄選（春季班為前一年 8 月底、9 月底、10 月底；秋季班為當年 2 月底、3 月底、4 月底；雙聯學位秋季入學為 3 月 31 日截止），交換生出國期間繳交靜宜全額學費並免繳雜費，返國後次學期開學兩個月內強制規定至少須抵免一科。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _usc_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理實踐大學（國際暨兩岸事務處 OIA）出國交換、雙聯學制、海外自費研修、中國大陸地區交換暨教育部學海飛颺／惜珠與校內出國留學獎學金應繳資料：1. 線上申請表（於實踐大學出國交換學生報名系統 oia-exchange.vercel.app 填寫最多 3 個志願後匯出 PDF，須經家長簽章、所屬學系主任及院長或國際學程主任核章）、2. 中文歷年成績單正本（含班排百分比；歷年學業總平均須達 75 分／GPA 3.0 以上或班排名前 50%，且歷年操行平均 80 分以上）、3. 中文或外文自傳及出國研修讀書計畫書（約 1,000–1,500 字）、4. 有效外語能力檢定證明（英語組 TOEFL iBT 61–80／IELTS 5.5–6.5／TOEIC 550–785、日語組 JLPT N1–N3、韓語組 TOPIK 2–4 級；中國大陸地區交換免附外語檢定）、5. 設計學院及相關專業學系申請者另須準備個人作品集（Portfolio）。",
        "study-plan": "撰寫實踐大學赴國外及大陸姊妹校交換甄選、雙聯學制、海外自費研修及教育部學海飛颺／惜珠獎補助必繳之《出國研修讀書計畫書》（約 1,000–1,500 字）。請具體說明赴外動機、擬於志願姊妹校修習之專業或語言課程規劃（依《實踐大學辦理學生赴境外大學研修要點》規定，交換期間須辦理實踐在學註冊並繳交全額學雜費，每學期至少應修習相當於實踐 6 學分——研究所至少 1 科 3 學分——且至少 1 門須為所屬學系專業課程）、語言準備及返國後學分抵免與職涯銜接規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程、雙聯學制或海外自費研修之選課預審與教務核備（依《實踐大學辦理學生赴境外大學研修要點》及《與境外大學辦理雙聯學制實施辦法》規定，出國前須填具《實踐大學出國研修學習協議書 Learning Agreement》及《境外研修學分認定申請表》經系主任核准；每學期至少修習相當於實踐 6 學分且含至少 1 門專業課程，學分換算：美日韓陸 1:1、歐洲 ECTS×0.5、英國 CATS×0.25）。",
        "predeparture-notice": "獲國際暨兩岸事務處公告甄選錄取後，須於規定期限內繳交《實踐大學出國交換學生錄取確認暨家長同意切結書》（大四申請者另須簽署延畢切結書），配合辦理姊妹校提名（Nomination）與外校入學申請，並參加行前說明會、辦理役男出境緩徵及投保海外醫療與意外保險。",
        "return-report": "境外交換、雙聯學制或海外自費研修期滿返國後 1 個月內，須依《實踐大學出國研修心得報告格式》向國際暨兩岸事務處繳交 1,500–2,000 字以上之《出國交換／雙聯研修學生心得報告書》（含研修與生活照片至少 4–6 張，供上傳至 OIA 歷屆交換學生心得分享雲端專區）、姊妹校正式成績單及出入境證明，辦理教育部學海飛颺／惜珠及校內出國留學獎學金核銷。",
        "credit-transfer": "境外交換、雙聯學制或自費研修期滿返國後開學規定期限內，須持境外姊妹校核發之正式成績單正本、課程大綱（Syllabus）及原核准之學習協議書，填具《實踐大學學生抵免學分申請書（境外研修專用）》向所屬學系（所）、院及教務處（或高雄校區教務組）申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "實踐大學").replace("長庚", "實踐")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "實踐《辦理學生赴境外大學研修要點》及出國交換簡章規定：歷年學業總平均須達 75 分（GPA 3.0）以上或班排名前 50%，且歷年操行成績平均達 80 分以上；申請校內《出國留學獎學金》者須達 GPA 3.38 以上或班排名前 30%（加碼全額學雜費減免須達 GPA 3.75 以上或班排前 10%）；申請教育部學海飛颺者須達班排名前 30%。請檢附含班排名之中文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（一般交換 61–79+／雙聯及歐美名校 79–80+）", "IELTS 學術組（一般交換 5.5–6.0+／雙聯及歐美名校 6.0–6.5+）", "TOEIC 多益聽讀（亞洲及部分歐洲英語授課姊妹校採認 550–785+）", "JLPT 日語能力試驗（日本姊妹校要求 N1–N3，一般交換要求 N2 或 N3 以上）", "TOPIK 韓語能力測驗（韓國姊妹校韓語授課組要求 2–4 級以上）", "法語 DELF／德語 Goethe／西語 DELE（歐洲母語授課組依姊妹校要求 A2–B2）", "中國大陸地區姊妹校（免附外語檢定證明；僅限第一階段申請，以歷年成績、讀書計畫與面試審查）"]
            field["help_text"] = "依實踐國際暨兩岸事務處（OIA）簡章及語言能力對照表：英語組採認 TOEFL iBT、IELTS、TOEIC 或全民英檢中高級；日語組採認 JLPT N1–N3；韓語組採認 TOPIK 2–6 級；赴中國大陸地區交換免外語檢定（僅於第一階段開放申請）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://uscoia.usc.edu.tw/p/412-1049-1331.php?Lang=zh-tw",
        source_checked_at=USC_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換線上報名表與家長同意書" if template.id == "exchange-application-data" else ("出國研修讀書計畫書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://uscoia.usc.edu.tw/var/file/49/1049/img/1593/777101909.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "所屬學系（所）主任簽章", "所屬學院院長或國際學程主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "完成錄取確認切結書繳交並配合辦理姊妹校提名與外校入學申請", "return-report": "返國後 1 個月內繳交出國研修心得報告書與正式成績單辦理學海／校內獎學金核銷", "credit-transfer": "返國後開學規定期限內持正式成績單、課綱與學習協議書辦理境外學分採認抵免"}.get(template.id, "於實踐大學出國交換學生報名系統（oia-exchange.vercel.app）完成線上填報（最多 3 個志願）並匯出申請表，經系主任與院長核章後連同備審資料上傳或送交國際暨兩岸事務處"),
        version="115-2準備工具-2026-10-30.1",
        destinations=["實踐大學國際暨兩岸事務處（臺北校區：臺北市中山區大直街 70 號 A 棟 4 樓；高雄校區：高雄市內門區大學路 200 號教學大樓 1 樓國際事務組）"],
        conditional_note="此為個人準備工具；實踐大學每學期分兩階段於線上報名系統（oia-exchange.vercel.app）辦理出國交換、雙聯學制暨海外自費研修甄選（如 115-2 第一階段 2026/09/01–10/01、第二階段 2026/10/19–10/29 17:00，中國大陸地區交換僅限第一階段申請），出國期間須繳交實踐全額學雜費，每學期至少修習相當於實踐 6 學分且至少 1 門為所屬學系專業課程。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nuk_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立高雄大學（國際事務處國際交流組 DIA）校級赴境外交換生甄選、跨國雙聯學位暨教育部學海飛颺／惜珠與校內海外交換獎助學金應繳資料：1. 出國交換學生申請表（含基本資料表與志願表，須經本人簽名、家長或監護人簽章及所屬系所主任核章）、2. 家長同意書正本（研究所在職生可免）、3. 歷年中文成績單與英文成績單正本各乙份（須由教務處註冊組列印並載明班級排名與班級人數；學士班排名佔 65%，碩博班排名佔 35%）、4. 中英文讀書計畫及履歷表（佔 35%，含國際生活學伴、國際課輔學伴、夏日學校隊輔、SDG 志工大使等校內國際活動加分證明）、5. 有效外語能力檢定證明影本（TOEFL iBT 64／TOEFL ITP 510／IELTS 5.0／TOEIC 590／JLPT N3／TOPIK 3 級／法德西語 A1；赴大陸地區交換免附外語檢定）、6. 碩博士班研究生另須檢附指導教授推薦信（佔 30%）。",
        "study-plan": "撰寫國立高雄大學赴國外及大陸姊妹校交換甄選、跨國雙聯學位及教育部學海飛颺／惜珠獎補助必繳之《中英文讀書計畫及履歷表》（約 1,000–1,500 字，佔校內甄選總分 35%）。請具體說明赴外動機、個人學業與國際活動表現（如國際生活學伴、國際課輔學伴、夏日學校隊輔、SDG 志工大使）、擬於志願姊妹校修習之專業或語言課程規劃（依《國立高雄大學學生出國期間有關學業及學籍處理要點》規定，交換期間須維持高大在學註冊，每學期至少修讀相當於高大 6 學分或 2 門以上課程）、語言準備及返國後學分抵免與職涯銜接規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《國立高雄大學學生出國期間有關學業及學籍處理要點》及《與國外大學校院辦理跨國雙聯學制實施辦法》規定，交換生出國期間須維持高大在學註冊並繳交高大平安保險費與學雜費，免繳姊妹校學費；每學期至少修讀相當於高大 6 學分或 2 門以上課程，歐洲學分按 2 ECTS = 高大 1 學分、美日韓及大陸按 1:1 換算）。",
        "predeparture-notice": "獲國際事務處公告甄選錄取後，須於規定期限內繳交《錄取資格確認書》及保證金新臺幣 3,000 元，配合辦理姊妹校提名（Nomination）與外校入學申請，並完成出國選課、役男出境緩徵及海外醫療與意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後兩個月內，須向國際事務處國際交流組繳交 2,000 字以上之《出國交換學生返國研修心得報告書》（含研修與生活照片至少 4–6 張，供刊登於國際處《心得分享》專區）、姊妹校正式成績單及出入境證明，始得辦理保證金新臺幣 3,000 元無息退還及教育部學海飛颺／惜珠與校內海外交換獎助學金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後開學規定期限內，須持境外姊妹校核發之正式成績單正本與課程大綱（Syllabus），依《國立高雄大學學生出國期間有關學業及學籍處理要點》向所屬學系（所）、院及教務處註冊組申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立高雄大學").replace("長庚", "高大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "高大《選送學生出國研修審查作業要點》規定：學士班甄選總成績以「班排名（65%）＋讀書計畫（35%）」計算；碩博士班以「班排名（35%）＋讀書計畫（35%）＋指導教授推薦信（30%）」計算，總分須達 70 分以上始具錄取資格；申請教育部學海飛颺者須達班排名前 30%（或 GPA 3.0 以上）。請檢附教務處註冊組列印並載明班級排名與班級人數之中英文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（校內標準 64+／學海計畫 68+／歐美及雙聯依姊妹校要求 79–90+）", "TOEFL ITP（校內標準 510+／學海計畫 520+／多所亞洲及歐洲姊妹校採認 500–550+）", "IELTS 學術組（校內標準 5.0+／學海計畫 5.5+／歐美及雙聯依姊妹校要求 6.0–6.5+）", "TOEIC 多益聽讀（校內標準 590+／學海計畫 700+）", "JLPT 日語能力試驗（校內標準 N3+／學海計畫 N2+／日本姊妹校多要求 N1–N3）", "TOPIK 韓語能力測驗（校內標準 3 級+／學海計畫 4 級+／首爾大學要求 5 級、崇實大學要求 4 級）", "法語 DELF／德語 Goethe／西語 DELE（校內標準 A1+／學海計畫 A2+／歐洲母語授課組依姊妹校要求 A2–B2）", "大陸地區姊妹校（免附外語檢定證明；以班排名、讀書計畫及推薦信審查）"]
            field["help_text"] = "依《國立高雄大學選送優秀學生出國研修之語文能力證明標準》：兩年內有效之英語組採認 TOEFL iBT 64+、TOEFL ITP 510+、IELTS 5.0+、TOEIC 590+ 或全民英檢中高級初試／中級複試；日語組 JLPT N3+；韓語組 TOPIK 3 級+；法德西語 A1+；越南語 B／B1+；赴大陸地區交換免附外語檢定。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://dia.nuk.edu.tw/p/404-1034-54746.php?Lang=zh-tw",
        source_checked_at=NUK_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換學生申請表與家長同意書" if template.id == "exchange-application-data" else ("中英文讀書計畫及履歷表" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://dia.nuk.edu.tw/var/file/34/1034/img/397/939423886.docx",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "所屬學系（所）主任或指導教授簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "繳交錄取資格確認書與保證金 $3,000 元，配合辦理姊妹校提名與外校入學申請", "return-report": "返國後兩個月內繳交 2,000 字以上研修心得報告書與正式成績單辦理保證金 $3,000 元退還及獎補助核銷", "credit-transfer": "返國後開學規定期限內持正式成績單與課綱向系所及教務處註冊組辦理境外學分採認抵免"}.get(template.id, "將核章紙本申請表、家長同意書、中英文歷年成績單（含班排）、中英文讀書計畫與履歷表、外語檢定證明（及碩博指導教授推薦信）送交國際事務處國際交流組（行政大樓南棟 4 樓）"),
        version="115-1準備工具-2026-10-30.1",
        destinations=["國立高雄大學國際事務處國際交流組（81148 高雄市楠梓區高雄大學路 700 號 行政大樓南棟 4 樓）"],
        conditional_note="此為個人準備工具；國立高雄大學每學期辦理校級赴境外交換生甄選（如 115 學年度第 1 學期甄選於 2025/12/29–2026/02/26 17:00 收件，2026/03/13 公告錄取，2026/03/23 前繳交錄取資格確認書與保證金新臺幣 3,000 元），返國後兩個月內須繳交 2,000 字以上心得報告始得辦理保證金退還。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ncyu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立嘉義大學（國際事務處國際合作交流組 OIA）薦外交換學生甄選、跨國雙聯學位暨教育部學海飛颺／惜珠與校內《薦外姊妹校交換學生獎補助金》應繳資料：1. 國立嘉義大學薦外交換學生甄選申請表（含基本資料、最多 2 志願學校選填、進修課程規劃同意書與經費預算表；須經導師或指導教授、系所主管及學院院長核章，且進修課程需檢附該系、所務會議同意之會議紀錄）、2. 家長同意書正本（1141031更新版）、3. 歷年中文成績單與英文成績單正本（須含學期平均成績與全班排名百分比；在校成績須達全班前 20% 以內，或學期平均大學部 75 分［含］以上、研究生 80 分［含］以上；班級排名佔非華語地區 40%、華語地區 80%）、4. 讀書計畫（佔 20%，含申請動機、選課規劃、語言準備及預期效益）、5. 有效外語能力檢定證明影本（非華語地區佔 40%：英語 A級 TOEFL iBT 79–93／IELTS 6.5、B級 iBT 60–78／IELTS 6.0、C級 iBT 46–59／IELTS 5.5、D級 iBT 35–45／IELTS 5.0 或 CEFR B1 TOEIC 550+；日語 JLPT N1–N3；華語地區免附語檢）。",
        "study-plan": "撰寫國立嘉義大學薦外交換學生甄選、跨國雙聯學位及教育部學海飛颺／惜珠與校內交換獎補助金必繳之《讀書計畫》（佔校內審查總成績 20%，建議約 1,000–1,500 字）與《進修課程規劃同意書》（若選填 2 個志願學校，需分別撰寫 2 份課程規劃與經費預算表，並檢附所屬系、所務會議同意之會議紀錄）。請具體說明赴外動機、擬於志願姊妹校修習之專業領域或語言課程、外語能力準備，以及返國後學分抵免與職涯銜接規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之《進修課程規劃同意書》系所務會議審議與教務核備（依《國立嘉義大學薦外交換學生審查要點》及《與國外大學校院辦理跨國雙聯學制實施辦法》規定，申請時所擬進修課程需檢附該系、所務會議同意之會議紀錄；交換期間須完成嘉大註冊並繳交學雜費，保有嘉大在學學籍，不得辦理休學或畢業）。",
        "predeparture-notice": "獲國際事務處公告甄選錄取後，配合國際合作交流組辦理姊妹校官方提名（Nomination）與外校入學申請；出國前須詳閱《國立嘉義大學海外研修手冊》與《薦外交換生手冊》、完成簽證申辦、役男出境緩徵、購買涵蓋海外全期之醫療及意外保險，並簽署《教育部學海飛颺／惜珠》或《國立嘉義大學薦外姊妹校交換學生獎補助金》契約。",
        "return-report": "境外交換或雙聯研修期滿返國後規定期限內，須依《國立嘉義大學薦外交換生手冊》及《薦外姊妹校交換學生獎補助金發放要點》向國際事務處繳交《交換學生返國研修心得報告書》（建議 1,500–2,000 字以上，含研修與生活照片，供收錄於嘉大國際處經驗分享專區與雲端資料庫）、姊妹校正式成績單、護照出入境章影本、登機證正本與電子機票收據，辦理教育部學海計畫及校內交換獎補助金尾款核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後開學規定期限內，須持境外姊妹校核發之正式成績單正本與課程大綱（Syllabus），依先前經系、所務會議審議通過之進修課程規劃及《國立嘉義大學學生抵免學分辦法》，向所屬學系（所）、院及教務處註冊與課務組申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立嘉義大學").replace("長庚", "嘉大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "嘉大《薦外交換學生審查要點》第二點及第五點規定：在校成績需達全班前 20% 以內，或學期平均成績大學部 75 分（含）以上、研究生 80 分（含）以上，且各科（含操行）成績須達及格標準。審查計分：非華語地區班級排名百分比佔 40%（前10%得40%、11–20%得37%、21–30%得35%），華語地區班級排名百分比佔 80%。請檢附載明班級排名百分比之中英文歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT（A級 79–93 得40%／B級 60–78 得36%／C級 46–59 得32%／D級 35–45 得24%；歐洲B1門檻57+）", "IELTS 學術組（A級 6.5 得40%／B級 6.0 得36%／C級 5.5 得32%／D級 5.0 得24%）", "TOEIC 多益聽讀（CEFR B1=550+／CEFR B2=785+）", "TOEFL ITP（CEFR B1=460+／CEFR B2=543+）", "JLPT 日語能力試驗（A級 N1 得40%／B級 N2 得36%／C級 N3 得32%／D級 N4 得24%；日本姊妹校多要求 N2–N3）", "TOPIK 韓語能力測驗（韓國姊妹校韓語授課組要求 3–4 級以上）", "法語 DELF／德語 Goethe／西語 DELE（歐洲姊妹校母語授課組要求 B1–B2）", "華語地區姊妹校（中國大陸姊妹校免附語言測驗成績；以班排 80%＋讀書計畫 20% 審查）"]
            field["help_text"] = "依《國立嘉義大學薦外交換學生審查要點》第五點及《英語能力檢定測驗門檻對照表》：非華語地區語言能力佔審查總分 40%（分 A/B/C/D 四級給分），華語地區免附語言測驗成績。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://www.ncyu.edu.tw/oia/Contents?nodeId=57878",
        source_checked_at=NCYU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="薦外交換學生甄選申請表（1141031更新）與家長同意書" if template.id == "exchange-application-data" else ("讀書計畫與進修課程規劃同意書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://www.ncyu.edu.tw/Uploads/Item/03db4fa7-b9e0-445d-88bb-0d9918b55249.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系（所）主管簽章", "所屬學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所）及學院辦公室核章（含系、所務會議同意進修課程規劃之會議紀錄）"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取後配合國際處辦理姊妹校提名與入學申請，完成行前手續與獎補助金簽約", "return-report": "返國後依限繳交研修心得報告書與正式成績單辦理學海／校內交換獎補助金核銷", "credit-transfer": "返國後開學規定期限內持正式成績單與課綱向系所及教務處辦理境外學分採認抵免"}.get(template.id, "備齊經系所及學院核章之申請表（含系、所務會議同意進修課程之會議紀錄）、家長同意書、中英文成績單（含班排）、讀書計畫與外語檢定證明送交國際事務處國際合作交流組（蘭潭校區行政大樓 3 樓）"),
        version="114準備工具-2026-10-30.1",
        destinations=["國立嘉義大學國際事務處國際合作交流組（600355 嘉義市東區學府路 300 號 蘭潭校區行政大樓 3 樓）"],
        conditional_note="此為個人準備工具；國立嘉義大學每年分兩梯次辦理薦外交換學生甄選（秋季班出國於前一年 12 月收件、春季班出國於前一年 5–6 月收件），每人最多可選填 2 志願學校，且進修課程規劃須檢附該系、所務會議同意之會議紀錄。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nutc_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺中科技大學（國際事務處 OIA，三民校區中正大樓 1 樓 3105 室）出國交換留學甄選、大陸地區協議學校研習暨教育部學海飛颺／惜珠計畫應繳資料：1. 國立臺中科技大學交換留學申請表／赴大陸地區協議學校研習申請表／學海系列計畫申請表（貼妥 2 吋照片）、2. 家長同意書正本及個資提供同意書、3. 歷年成績單正本＋最近一學期含班級排名之中英文版成績單（國外交換各科 70 分以上、大陸交換歷年平均 80 分以上，操行平均皆須 80 分以上）、4. 中外文自傳與讀書計畫（含預計選修課程與本校抵免對應規劃；申請設計類學部另附作品集）、5. 有效外語能力檢定證明影本（日本 JLPT N2 以上；韓國全北大學 TOPIK 初級＋TOEIC 550、三育大學韓語證明；歐美及東南亞 GEPT 中級或 TOEFL iBT 60 / TOEIC 550 以上；大陸港澳免附）及教授推薦信。",
        "study-plan": "撰寫國立臺中科技大學出國交換留學、大陸協議學校研習及教育部學海飛颺／惜珠計畫必繳之《中、外文自傳與讀書計畫》（建議 1,000–1,500 字）。請具體說明留學動機、擬於姊妹校修習之專業科目與中科大對應抵免規劃、外語學習準備，以及留學期間配合國際處粉專投稿與返國後 20 小時國際交流志願服務規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或英國西蘇格蘭大學（UWS）雙聯學位之選課與學分抵免預先規劃（交換期間須於國立臺中科技大學完成註冊並繳交全額學雜費以保留學籍；返國後 2 週內須持姊妹校正式成績單向所屬系所報到並向教務處註冊組辦理學分抵免）。",
        "predeparture-notice": "獲國際事務處公告甄選錄取後，配合國際事務處辦理姊妹校官方提名（Nomination）與外校入學申請（含財力證明與健康檢查表）；出國前須完成簽證申辦、役男出境緩徵、購買涵蓋全期之海外醫療及意外保險，獲教育部學海計畫補助者須於出國前 1 個月簽訂行政契約書。",
        "return-report": "境外交換研修期間赴日、韓交換生須定期投稿國際處粉絲專頁（1 學期至少 5 篇、1 學年至少 10 篇）；返國後 1 個月內須繳交中文心得報告電子檔、參加交換留學分享會並完成國際事務處志願服務 20 小時（獲教育部學海計畫補助者須於計畫結束後 2 週內至學海系統上傳 1500 字心得與問卷辦理經費核銷）。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後 2 週內，須持境外姊妹校核發之正式成績單正本與課程大綱，向所屬系所報到並向教務處註冊組申請境外修習科目學分抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺中科技大學").replace("長庚", "中科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "中科大《學生申請教育部學海系列計畫審查要點》及交換簡章規定：國外交換留學各科成績皆須達 70 分以上且操行成績平均達 80 分以上；赴大陸協議學校歷年學業總平均及操行成績均須達 80 分以上。請同時檢附「歷年成績單正本」與「最近一學期含班級排名之中英文版成績單」。"
        if field["id"] == "language_test":
            field["options"] = ["JLPT 日語能力試驗（日本姊妹校規定須通過 N2 級及格以上；新潟大學經濟學部另須 TOEIC 550+）", "TOPIK 韓語能力測驗＋TOEIC 多益（全北大學須 TOPIK 初級＋TOEIC 550；三育大學須韓語能力證明，TOPIK 3級以上尤佳）", "TOEFL iBT / TOEIC / GEPT 全民英檢（歐美及東南亞姊妹校：GEPT 中級以上或 TOEFL iBT 60 / TOEIC 550–605 / IELTS 5.0–6.0）", "大陸及澳門地區協議學校（免附外語能力檢定證明，惟歷年學業總平均及操行均須達 80 分以上）"]
            field["help_text"] = "依《國立臺中科技大學學生申請教育部學海系列計畫審查要點》第四點第（十）款及各姊妹校交換留學簡章填報有效期限內之外語檢定成績。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.nutc.edu.tw/p/412-1026-8451.php?Lang=zh-tw",
        source_checked_at=NUTC_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立臺中科技大學交換留學申請表與家長同意書" if template.id == "exchange-application-data" else ("中外文自傳與讀書計畫" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.nutc.edu.tw/var/file/26/1026/attach/98/pta_96597_1136748_50891.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師或指導教授簽章", "系（所、科）主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所、科）及學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取後配合國際處辦理姊妹校提名、入學申請與學海計畫行政契約簽署", "return-report": "留學期間定期投稿國際處粉專，返國後繳交中文心得報告、參加分享會並完成 20 小時志願服務", "credit-transfer": "返國後 2 週內持正式成績單向系所報到並向教務處註冊組辦理學分抵免"}.get(template.id, "備齊申請表、家長同意書、歷年含班排中英文成績單、自傳讀書計畫、語檢證書與推薦信送達三民校區中正大樓 1 樓 3105 室國際事務處"),
        version="115準備工具-2026-10-31.1",
        destinations=["國立臺中科技大學國際事務處（404336 臺中市北區三民路三段 129 號 中正大樓 1 樓 3105 室）"],
        conditional_note="此為個人準備工具；國立臺中科技大學春季班交換於前一年 9–10 月收件、秋季班交換於當年 3–5 月收件、教育部學海系列計畫於每年 1–3 月初收件（115年度為 3 月 4 日國際處截止）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nfu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立虎尾科技大學（國際事務處 OIA，第一校區行政大樓 4 樓）選送優秀學生出國研修（交換學生／學海飛颺／學海惜珠）暨 3+1+1 雙聯學制應繳 13 項自檢資料：1. 交換學生甄選報名表（電腦打字、貼妥大頭照，至多可填 3 所志願校）、2. 申請時應附表件自檢表（置於首頁）、3. 歷年成績單（中文及英文版各乙份，須含班排名）、4. 歷年獎懲紀錄證明、5. 有效期限內語言能力證明影本（CEFR B1 以上：TOEIC 550 / TOEFL iBT 42 / TOEFL ITP 457 / IELTS 4.0，或日檢 N1–N4、韓檢 TOPIK 3 級）、6. 教授推薦信（中文或英文乙封）、7. 自傳（中文及英文各乙份）、8. 讀書計畫（中文及英文各乙份，含國外修習學分規劃）、9. 個人榮譽事項或特殊表現證明、10. 家長或監護人同意書、11. 有效護照影本、12. 歷屆曾參與國際處舉辦活動證明（加分用）、13. 中華民國國籍證明（身分證正反面影本；學海惜珠另附新式戶口名簿影本與低收／中低收入戶證明）。所有文件請以燕尾夾裝訂，勿使用訂書針或特殊裝訂。",
        "study-plan": "撰寫國立虎尾科技大學出國交換學生、3+1+1 雙聯學位及教育部學海飛颺／惜珠計畫必繳之《中文及英文讀書計畫》（各乙份）與《中文及英文自傳》（各乙份）。請具體說明留學動機、擬於姊妹校選修之專業課程（每學期至少須選修 9 學分或 18 ECTS 以上專業課程）、與虎科大課程之學分抵免對應規劃，以及海外生活適應與返國後學習規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程（每學期至少 9 學分或 18 ECTS 以上專業課程）或美國密西根大學迪爾伯恩分校（UM-Dearborn）、羅德島大學（URI）3+1+1 雙聯學位之選課與學分抵免預先規劃（出國期間須於國立虎尾科技大學完成註冊選課手續保留學籍，交換期間不得辦理畢業；返國後一個月內填寫「國立虎尾科技大學學生赴國外修讀學分抵免申請表」並檢附成績單正本送系所與教務處審核）。",
        "predeparture-notice": "獲國際事務處公告錄取後（面試成績須達 70 分以上），須於期限內繳交《錄取資格確認書》（無故放棄者於現就讀學制期間不得再申請本項甄選），配合國際處辦理姊妹校官方提名（Nomination）與外校入學申請；出國前須參加行前說明會、簽署切結書（及學海計畫行政契約書）、辦理簽證、役男出境緩徵並自行購買海外足額醫療及意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後一個月內，須向國際事務處繳交《國外研修心得報告》（供刊登於國際處網站及學海計畫資訊網）並配合國際處辦理國際教育宣導活動與出國研修說明會經驗分享，以完成《國立虎尾科技大學學生出國研修獎助要點》及教育部學海系列計畫獎助金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後一個月內，須填寫「國立虎尾科技大學學生赴國外修讀學分抵免申請表」並檢附境外姊妹校核發之正式成績單正本與課程大綱，向所屬系（所）及教務處申請學分抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立虎尾科技大學").replace("長庚", "虎科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "虎科大《甄選學生赴國外研修作業要點》規定：申請人前學年學業總平均成績須達 75 分以上或班排名前 50%，且操行成績平均達 80 分以上（無小過以上處分）。請同時檢附含班排名之「歷年成績單中文版及英文版各乙份」與「歷年獎懲紀錄證明」。"
        if field["id"] == "language_test":
            field["options"] = ["TOEIC 多益聽讀（CEFR B1 門檻：總分 550 分以上；CEFR B2：總分 785 分以上）", "TOEFL iBT 網路測驗（CEFR B1 門檻：42 分以上；CEFR B2：72 分以上；美國 PSU 須 59+、UNLV 須 79+）", "TOEFL ITP 紙筆測驗（CEFR B1 門檻：457 分以上；CEFR B2：527 分以上；美國堪薩斯州大 KSU 須 550+）", "IELTS 雅思國際英語測驗（CEFR B1 門檻：4.0 以上；CEFR B2：5.5 以上；歐美大學多要求 5.5–6.5）", "JLPT 日語能力試驗（日本姊妹校依各校規定須通過 N1、N2、N3 或 N4 級以上）", "TOPIK 韓國語文能力測驗（韓國姊妹校依規定須通過 TOPIK 3 級以上或英語 CEFR B1–B2）"]
            field["help_text"] = "依虎科大《CEF與各項英檢對照表》及《海外姊妹校交換學生一覽表（115.06）》填報有效期限內之外語能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.nfu.edu.tw/zh-tw/announcement/%E5%87%BA%E5%9C%8B%E4%BA%A4%E6%8F%9B-%E5%9C%8B%E7%AB%8B%E8%99%8E%E5%B0%BE%E7%A7%91%E6%8A%80%E5%A4%A7%E5%AD%B8115%E5%AD%B8%E5%B9%B4%E5%BA%A6%E7%AC%AC2%E5%AD%B8%E6%9C%9F%E9%81%B8%E9%80%81%E5%84%AA%E7%A7%80%E5%AD%B8%E7%94%9F%E5%87%BA%E5%9C%8B%E7%A0%94%E4%BF%AE-%E4%BA%A4%E6%8F%9B%E5%AD%B8%E7%94%9F-%E5%AD%B8%E6%B5%B7%E9%A3%9B%E9%A2%BA-%E7%94%84%E9%81%B8%E7%B0%A1%E7%AB%A0-30322703",
        source_checked_at=NFU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="交換學生甄選報名表（含13項應附表件自檢表与家長同意書）" if template.id == "exchange-application-data" else ("中英文自傳與讀書計畫" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.nfu.edu.tw/uploads/bulletin_file/file/684fd714298f3f4a19000909/%E4%BA%A4%E6%8F%9B%E5%AD%B8%E7%94%9F%E7%94%84%E9%81%B8%E5%A0%B1%E5%90%8D%E8%A1%A8.odt",
        default_copies=1,
        signatures=["申請人親筆簽名", "家長（或監護人）親筆簽名蓋章", "導師（或指導教授）簽章", "系（所）主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所）辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取後繳交錄取資格確認書、配合國際處辦理姊妹校提名、入學申請與切結書簽署", "return-report": "返國後一個月內繳交國外研修心得報告並配合國際處宣導活動辦理獎助金核銷", "credit-transfer": "返國後一個月內填寫赴國外修讀學分抵免申請表並持正式成績單向系所與教務處辦理學分抵免"}.get(template.id, "將13項應附表件依自檢表順序排列，以燕尾夾裝訂（勿用訂書針），送交第一校區行政大樓4樓國際事務處"),
        version="115-2準備工具-2026-10-31.1",
        destinations=["國立虎尾科技大學國際事務處（632301 雲林縣虎尾鎮文化路 64 號 第一校區行政大樓 4 樓）"],
        conditional_note="此為個人準備工具；國立虎尾科技大學每年分兩梯次辦理交換學生甄選（春季班於前一年 9 月底截止收件、10 月中旬面試；秋季班於當年 3–4 月收件），至多可填 3 所志願校。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _utaipei_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理臺北市立大學（國際事務處國際學生與海外研習組，博愛校區行政大樓 3 樓 309 室）赴境外及大陸港澳地區交換學生、雙聯學位暨教育部學海飛颺／惜珠計畫應繳申請表件：1. 校內報名表（電腦繕打、貼妥照片，經導師及系所主任簽章並加蓋系所戳章）、2. 家長同意書（申請人與家長或監護人親筆簽名蓋章）、3. 歷年成績單正本（含班／系排名或 GPA，英文交換須附英文成績單）、4. 歷年操行成績證明（操行平均達 80 分以上且無小過以上處分）、5. 語言能力檢定成績單影本（英語組 TOEFL iBT / IELTS / TOEIC、日語組 JLPT、韓語組 TOPIK；申請大陸及港澳地區姊妹校免附語檢）、6. 自傳與出國研修讀書計畫（中文或外文撰寫）、7. 教師推薦信（1–2 封）、8. 有效護照影本（大陸交換另備臺胞證）、9. 其他有利審查資料（競賽獲獎、社團幹部、國際志工或學海惜珠新式戶口名簿及低收／中低收入戶證明）。",
        "study-plan": "撰寫臺北市立大學赴境外（歐美亞紐澳）及大陸港澳姊妹校交換學生、雙聯學位及教育部學海飛颺／惜珠計畫必繳之《自傳與出國研修讀書計畫》。請具體說明申請動機、擬於姊妹校修讀之課程規劃（依規定大學部每學期至少修讀 6 學分或 2 門課、研究生至少 3 學分或 1 門課）、與北市大畢業學分抵免對應規劃，以及海外生活適應與返國後學習發展規劃。",
        "course-preapproval": "辦理赴境外姊妹校交換或 24 個系所雙聯學位計畫（美國 St. Cloud State、Indiana State、University of New Haven、Temple University、日本福岡工業大學、廣島大學、澳洲 Griffith University、法國 Audencia、奧地利維也納音樂暨表演藝術大學 MDW 等）之選課與學分抵免預先規劃（出國期間須於臺北市立大學完成註冊選課保留學籍；返國後於規定期限內依《臺北市立大學學生抵免學分要點》檢附正式成績單與課程大綱向系所及教務處申請學分抵免）。",
        "predeparture-notice": "獲國際事務處甄選錄取後，須於規定期限內繳交《錄取資格確認書》（逾期視同放棄，無故放棄者於同一學制內不得再次申請），配合國際處辦理姊妹校官方提名（Nomination）與外校入學申請；出國前須參加行前說明會、簽署切結書（及學海計畫或深耕獎助行政契約書）、辦理簽證、役男出境緩徵並投保足額海外醫療及意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後一個月內，須依規定向國際事務處繳交《赴境外研修心得報告》（約 1,500–3,000 字並附活動照片，供刊登於國際處出國交換生返國心得報告專區與教育部學海計畫資訊網），並配合國際處出席海外留學與交換生經驗分享說明會，始得完成校內深耕海外學習獎助學金或教育部學海系列計畫核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，須填具臺北市立大學學分抵免申請表，並檢附境外合作大學核發之正式成績單正本及修習課程大綱，經所屬學系（所）審核通過後送教務處註冊組登錄抵免學分。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "臺北市立大學").replace("長庚", "北市大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "北市大規定：申請人歷年學業總平均建議達 GPA 3.0（或百分制 75 分）以上、操行成績平均達 80 分以上且無小過以上處分；申請教育部《學海飛颺》獎助者須達 GPA 3.2 以上或班排名前 30%。請檢附含班／系排名之歷年中英文成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT 網路測驗（校級英語組基準：61–79 分以上；歐美頂尖校及雙聯須 79–80 分以上）", "IELTS 雅思國際英語測驗（校級英語組基準：5.5–6.0 以上；歐美名校及雙聯須 6.0–6.5 以上）", "TOEIC 多益聽讀測驗（亞洲及部分歐洲姊妹校採認：550–785 分以上；部分歐美校不採認 TOEIC）", "JLPT 日語能力試驗（日本姊妹校依各校規定須通過 N1、N2、N3 或 N4 級以上）", "TOPIK 韓國語文能力測驗（韓國姊妹校依規定須通過 TOPIK 2–4 級以上或英語組門檻）", "大陸及港澳地區姊妹校交換（免附外語能力檢定證明，以歷年學業成績、讀書計畫與面試評分）"]
            field["help_text"] = "依臺北市立大學《境外姊妹校申請門檻與名額一覽表》及當期交換生甄選簡章填報有效期限內之外語能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://intl.utaipei.edu.tw/p/412-1080-9549.php?Lang=zh-tw",
        source_checked_at=UTAIPEI_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換學生甄選申請表（含家長同意書與應繳文件檢核表）" if template.id == "exchange-application-data" else ("自傳與出國研修讀書計畫" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://intl.utaipei.edu.tw/var/file/80/1080/img/1534/247824614.docx",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長（或監護人）親筆簽名蓋章", "導師（或指導教授）簽章", "系（所）主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取後繳交錄取資格確認書、配合國際處辦理姊妹校提名、入學申請與切結書簽署", "return-report": "返國後一個月內繳交赴境外研修心得報告並配合國際處經驗分享會辦理獎助金核銷", "credit-transfer": "返國後檢附正式成績單與課程大綱向系所及教務處註冊組辦理學分抵免"}.get(template.id, "備齊校內申請表、家長同意書、歷年含排名中英文成績單、自傳讀書計畫、語檢證明與推薦信送交博愛校區行政大樓 3 樓 309 室國際事務處"),
        version="116-1準備工具-2026-10-31.1",
        destinations=["臺北市立大學國際事務處國際學生與海外研習組（100234 臺北市中正區愛國西路 1 號 博愛校區行政大樓 3 樓 309 室）"],
        conditional_note="此為個人準備工具；臺北市立大學每年分兩梯次辦理赴境外及大陸港澳交換學生甄選（第 1 學期出國於前一年 9–10 月收件、第 2 學期出國於前一年 2–3 月收件）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntcu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺中教育大學（國際及兩岸事務暨研究發展處國際交流組，民生校區行政樓 2 樓）選送學生出國研修、大陸及港澳地區交換暨教育部學海飛颺／惜珠計畫應繳申請表件：1. 申請繳交資料檢核表、2. 選送學生出國研修申請表（須經導師、系所主管及院長簽章）、3. 家長（監護人）同意書、4. 歷年中文成績單正本（含班級或系所排名）、5. 外語能力檢定證明影本（英語組 TOEFL iBT / IELTS / TOEIC、日語組 JLPT、韓語組 TOPIK；申請大陸及港澳地區免附外語檢定）、6. 出國研修計畫書與自傳、7. 有效護照影本及課外活動或競賽表現證明。",
        "study-plan": "撰寫國立臺中教育大學選送學生出國研修、雙聯學制暨教育部學海飛颺／惜珠計畫必繳之《出國研修計畫書與自傳》。請具體說明申請動機、目標姊妹校修課規劃（依中教大規定，出國研修期間每學期至少須選修相當於本校 6 學分或 2 門課程）、教育或專業領域學習目標，以及返國後學分抵免與職涯發展銜接規劃。",
        "course-preapproval": "辦理赴國外合作姊妹校交換或雙聯學制（美國得克薩斯州農工大學康莫斯分校 A&M-Commerce、印第安納波利斯大學 UIndy、英國倫敦大學金匠學院 Goldsmiths、紐西蘭奧克蘭大學等）之選課與學分抵免預先規劃（出國期間須於國立臺中教育大學完成註冊選課保留學籍；返國後依本校學生抵免學分辦法檢附正式成績單與課程大綱辦理學分抵免）。",
        "predeparture-notice": "獲國際及兩岸事務暨研究發展處甄選錄取後，須於期限內確認錄取資格、配合國研處辦理姊妹校提名（Nomination）與外校入學申請；出國前須參加行前說明會、簽署行政契約書與切結書、辦理簽證、役男出境緩徵並投保足額海外醫療及意外保險。",
        "return-report": "國外交換或雙聯研修期滿返國後規定期限內，須依《國立臺中教育大學甄選學生出國研修要點》及《補助學生赴外國大學（機構）選修課程要點》向國研處繳交《出國研修心得報告》（含研修照片，供刊登於國研處「交換生心得報告」專區與教育部學海計畫資訊網），並配合出席成果發表經驗分享會，始得完成獎助學金核銷。",
        "credit-transfer": "國外交換或雙聯研修期滿返國後，須填具國立臺中教育大學學分抵免申請表，並檢附境外姊妹校核發之正式成績單正本及修習課程大綱，經所屬學系（所）審核通過後送教務處註冊組登錄抵免學分。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺中教育大學").replace("長庚", "中教大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "中教大規定：申請人須為於本校就讀一學期以上之在學學士班（出國時大二以上）或碩博士班學生，操行成績達 80 分以上，校內甄選採書面資料審查（40%）與面試（60%）。請檢附含班級／系所排名之歷年成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT 網路測驗（校級英語基準：CEFR B1 / 42 分以上；歐美頂尖校及雙聯須 61–85 分以上）", "IELTS 雅思國際英語測驗（校級英語基準：4.0–5.5 以上；歐美名校及雙聯須 6.0–6.5 以上）", "TOEIC 多益聽讀測驗（亞洲及部分歐洲姊妹校採認：550–785 分以上）", "JLPT 日語能力試驗（日本姊妹校依規定須通過 N1、N2 或 N3 級以上）", "TOPIK 韓國語文能力測驗（韓國姊妹校依規定須通過 TOPIK 2–4 級以上或英語組門檻）", "大陸及港澳地區姊妹校交換（免附外語能力檢定證明，以歷年成績、研修計畫書與面試評分）"]
            field["help_text"] = "依國立臺中教育大學《交換學校名額表》及當期選送學生出國研修簡章填報有效期限內之外語能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ntcu.edu.tw/data/3",
        source_checked_at=NTCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="選送學生出國研修申請表（含家長同意書與申請繳交資料檢核表）" if template.id == "exchange-application-data" else ("出國研修計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.ntcu.edu.tw/storage/media/S3bTXueM4iWNsPOi1AOCvf58NFK9qzfTCyH4UzkR.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長（或監護人）親筆簽名蓋章", "導師（或指導教授）簽章", "系（所）主管及院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取後確認資格、配合國研處辦理姊妹校提名、入學申請與行政契約書簽署", "return-report": "返國後規定期限內繳交出國研修心得報告並配合國研處成果分享會辦理獎助金核銷", "credit-transfer": "返國後檢附正式成績單與課程大綱向系所及教務處註冊組辦理學分抵免"}.get(template.id, "備齊申請繳交資料檢核表、申請表、家長同意書、歷年含排名成績單、研修計畫書、語檢證明送交民生校區行政樓 2 樓國研處國際交流組"),
        version="116-1準備工具-2026-10-31.1",
        destinations=["國立臺中教育大學國際及兩岸事務暨研究發展處國際交流組（403454 臺中市西區民生路 140 號 民生校區行政樓 2 樓）"],
        conditional_note="此為個人準備工具；國立臺中教育大學每年分梯次辦理選送學生出國研修暨教育部學海系列計畫甄選（秋季班於前一年 12 月至次年 2 月收件、春季班於前一年 9–10 月收件）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _tnua_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺北藝術大學（國際事務處，學生活動中心 4 樓）赴外姊妹校交換學生甄選（每位學生每梯次至多可填報 2 間交換學校志願）應繳申請表件：1. 國立臺北藝術大學交換學生申請表（中、英文各乙份，貼妥兩吋照片並經系所核章）及學院彙整之《學院推薦交換學生資料表》、2. 歷年中文及英文成績單正本（含班級排名百分比）、3. 有效語言能力證明（校外公信力語言檢定或修習外語課程 2 學期以上且成績達 80 分以上證明；大陸地區免附）、4. 中文及外文出國研習計畫書、5. 本校教師英文推薦函 2 封以上、6. 個人藝術創作作品集（Portfolio）或展演影音紀錄。",
        "study-plan": "撰寫國立臺北藝術大學赴外姊妹校交換學生甄選暨教育部學海飛颺／惜珠計畫必繳之中文及外文《出國研習計畫書（Study Plan）》。請具體說明申請動機、目標藝術姊妹校修課與創作工坊規劃（碩、博士生交換期間最低應修 6 學分並繳納最低 6 學分學分費及學雜費基數）、作品集或展演研究目標，以及返國後學分抵免與藝術職涯發展規劃。",
        "course-preapproval": "辦理赴國外姊妹校交換或 Shared Campus 校園共享專案／UMAP 亞太大學交流會之選課通報與學分抵免規劃：交換期間須於北藝大完成註冊並繳交全額學雜費（延修生亦同），於北藝大開學第 5 週前登入藝務系統（iTNUA）填寫《選課通報表》送交系所助教，並於修課結束後 2 個月內提出《赴外交換生學分抵免申請書》。",
        "predeparture-notice": "經系所初審、學院複審及國際交流事務委員會複審錄取後，須於出國前至少 2 個月（或收到姊妹校入學許可後 1 個月內）偕同連帶保證人完成《國立臺北藝術大學選送學生赴外交換行政契約書》簽署，辦理簽證、役男出境緩徵並投保足額海外醫療及意外險；抵達姊妹校 2 週內須回傳《赴外交換生海外聯絡資訊通報表》。",
        "return-report": "依《國立臺北藝術大學選送學生出國進修與交流甄選辦法》及《選送學生赴外交換行政契約書》，交換生返國後 2 週（14 日）內須向國際事務處報到並繳交 1,000 字以內《出國交換報告》（含照片 4 張以上）；教育部學海受獎生須於姊妹校學期結束後 1 週內上傳報告至教育部平台並檢附機票單據（統編：99335422）辦理核銷。",
        "credit-transfer": "國外交換修課結束後 2 個月內，須填具《國立臺北藝術大學赴外交換生學分抵免申請書》，檢附姊妹校核發之正式成績單正本及修習課程大綱，經系（所、學位學程）初審及教務處複審辦理學分抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺北藝術大學").replace("長庚", "北藝大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "北藝大規定：學士班二年級以上（不含在職專班）及碩、博士班於本校就讀一學期以上之在學學生得申請；採「系所初審 → 學院複審 → 國際交流事務委員會複審核定」三級審查，每梯次至多填報 2 校志願。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT 網路測驗（歐美及亞洲英語授課藝術院校常要求 60–90 分以上）", "IELTS 雅思國際英語測驗（英國 UAL、瑞士 ZHdK、荷蘭 HKU、香港演藝學院等常要求 5.5–6.5 以上）", "TOEIC 多益測驗／全民英檢 GEPT／修習外語課程 2 學期達 80 分以上證明（校內基本門檻採認）", "JLPT 日語能力試驗（東京藝術大學、京都市立藝術大學等建議 N2–N3 以上）", "TOPIK 韓國語文能力測驗（韓國藝術綜合學校 K-Arts、首爾藝術大學等要求 TOPIK 2–3 級以上）", "歐洲語檢 DELF / TCF 法語 B1–B2、Goethe / TestDaF 德語 B1–B2、DELE 西語 B1–B2", "大陸地區 10 所姊妹校交換（免附外語能力證明，以歷年成績、研習計畫書與作品集審查）"]
            field["help_text"] = "依國立臺北藝術大學《116學年度姊妹校交換學生甄選簡章》及《四大洲姊妹校申請資訊表》填報有效語言能力證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.tnua.edu.tw/outgoing-application/",
        source_checked_at=TNUA_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立臺北藝術大學交換學生申請表（中、英文）暨選送學生赴外交換行政契約書" if template.id == "exchange-application-data" else ("中文及外文出國研習計畫書（Study Plan）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://drive.google.com/uc?export=download&id=1TLN66IZt01t0d-mkJ7eDsjCJqk_IPwlf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人（連帶保證人）親筆簽名蓋章", "系（所、學位學程）主管簽章", "學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所、學位學程）及學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "出國前至少 2 個月簽署選送學生赴外交換行政契約書，抵達姊妹校 2 週內回傳海外聯絡資訊通報表", "return-report": "返國後 2 週內向國際事務處報到並繳交 1,000 字以內出國交換報告（含照片 4 張以上）", "credit-transfer": "修課結束後 2 個月內提出赴外交換生學分抵免申請書及正式成績單辦理抵免"}.get(template.id, "先向所屬系所提出申請，經系所初審與學院複審後於 2027/02/23 前由學院彙整送交學生活動中心 4 樓國際事務處"),
        version="116-1準備工具-2026-11-01.1",
        destinations=["國立臺北藝術大學國際事務處（11201 臺北市北投區學園路 1 號 學生活動中心 4 樓）"],
        conditional_note="此為個人準備工具；國立臺北藝術大學 116 學年度姊妹校交換學生甄選於 2026/09/29 公告，各學院於 2027/02/23 前彙整推薦名單送交國際事務處（每位學生每梯次至多填報 2 間志願學校）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntua_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺灣藝術大學（國際事務處，行政大樓 1 樓）赴外交換學生計畫甄選（單次甄選僅可申請 1 間學校，於 e-Portal 校務行政資訊系統線上報名並列印紙本送所屬系所）應繳表件：1. 出國交換學生申請表、2. 本校中文歷年成績單正本（含歷年平均 80 分以上或班／系排名前 70% 證明、操行 85 分以上證明）、3. 讀書與研修計畫（以交換國語言及中文各撰寫 1 份，約 1,000–2,000 字）、4. 自傳及履歷表（以交換國語言及中文各撰寫 1 份，約 1,000–2,000 字）、5. 有效外語能力檢定證明、6. 個人藝術創作作品集（無則免）及其他有利審查文件（應屆畢業生須附《應屆畢業生切結書》）。",
        "study-plan": "撰寫國立臺灣藝術大學赴外交換學生甄選暨教育部學海飛颺／惜珠計畫必繳之《讀書與研修計畫》與《自傳及履歷表》（均須以交換國語言及中文各撰寫 1 份，約 1,000–2,000 字，占校內審查 20%–25%）。請具體說明申請動機、目標姊妹校修課與創作規劃（境外每學期應至少修習 2 門或相當於臺灣學制 6 學分以上課程，且至少 1 門為原屬系所專業課程）、作品集研究目標，以及返國後學分抵免與藝術職涯規劃。",
        "course-preapproval": "辦理赴國外姊妹校交換修課審核與學分抵免規劃：交換期間須於臺藝大完成註冊並繳交全額學雜費；於姊妹校開學後 30 日內須將修課清單（每學期至少修習 2 門或 6 學分以上，含至少 1 門原屬系所專業課程）送交原屬系（所）審核，並通過所選讀學分或課程 1/2 以上。",
        "predeparture-notice": "經系所初審、學院複審及國際教育委員會決審公告錄取後 30 日內，須繳交《錄取資格確認書》、《出國研修同意書》及新臺幣 5,000 元保證金收據正本（中低收入戶免繳）；出國前 14 日完成《出國研修實習學生離校手續單》、《選送學生出國健康檢查記錄表》及投保至少 100 萬元以上海外醫療及意外險，抵達國外 7 日內線上填報居住資訊。",
        "return-report": "依《國立臺灣藝術大學交換學生甄選要點》及《出國交換行前須知》，交換生返國後 30 日內（教育部學海受獎生為 2 週內）須完成《出國研修實習學生返校手續單》、填寫線上問卷並上傳 2,000 字以上《出國交換學生研修心得報告》（含照片 3–6 張），始得提交《出國交換學生保證金退費申請表》無息退還 5,000 元保證金。",
        "credit-transfer": "國外交換修課結束返國後，須檢附合作學校核發之正式成績單正本及修習課程大綱，依國立臺灣藝術大學學生抵免學分辦法向原屬系（所）及教務處註冊組辦理學分採認抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺灣藝術大學").replace("長庚", "臺藝大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "臺藝大規定：申請時已於本校就讀滿 1 學期以上（不含在職專班），歷年學業平均達 80 分以上或班（系）排名前 70%，且操行 85 分以上（無懲處紀錄）；單次甄選僅可申請 1 間學校。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT 網路測驗（歐美及亞洲英語授課藝術院校常要求 66–85 分以上）", "IELTS 雅思國際英語測驗（英國 Trinity Laban、UCA、金士頓、澳洲 ANU 等常要求 5.5–6.5 以上）", "TOEIC 多益測驗／全民英檢 GEPT（依臺藝大 CEFR 語言能力參考指標對照表採認）", "JLPT 日語能力試驗（東京藝術大學、多摩美、武藏野美、筑波大學等常要求 N2 以上）", "TOPIK 韓國語文能力測驗（韓國藝術綜合大學、首爾科技大學、中央大學等要求 TOPIK 2–4 級）", "歐洲語檢 DELF / TCF 法語 B1–B2、Goethe / TestDaF 德語 B1–B2、DELE 西語 B1–B2", "大陸及港澳地區或免語檢學校（校內審查配分：在校成績 55%、研修計畫 25%、其他 20%）"]
            field["help_text"] = "依國立臺灣藝術大學《116學年度第1學期交換學生計畫甄選簡章》及《CEFR 語言能力參考指標對照表》填報有效語言能力證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://international.ntua.edu.tw/#/Post/1079/46",
        source_checked_at=NTUA_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立臺灣藝術大學 e-Portal 出國交換學生申請表暨錄取資格確認書" if template.id == "exchange-application-data" else ("中外文讀書與研修計畫及自傳履歷表（1,000–2,000字）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://international.ntua.edu.tw/Upload/FileManager/da72286d-2290-443b-a81e-c8680504ce26.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章（出國研修同意書）", "系（所）主任簽章", "學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所）及學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取公告 30 日內繳交確認書、出國研修同意書與 5,000 元保證金；出國前 14 日完成離校手續單與健檢表", "return-report": "返國後 30 日內（學海受獎生 2 週內）完成返校手續單、2,000 字心得報告（含照片 3–6 張）及保證金退費申請表", "credit-transfer": "開學後 30 日內送修課清單審核，返國後檢附正式成績單與課綱辦理學分抵免"}.get(template.id, "2026/11/02 23:59 前於 e-Portal 完成線上申請，11/03 17:00 前將紙本資料繳交至所屬系（所）辦公室"),
        version="116-1準備工具-2026-11-01.1",
        destinations=["國立臺灣藝術大學國際事務處（220307 新北市板橋區大觀路一段 59 號 行政大樓 1 樓）"],
        conditional_note="此為個人準備工具；國立臺灣藝術大學 116 學年度第 1 學期交換學生計畫甄選線上申請至 2026/11/02 23:59 止、紙本繳交系所至 2026/11/03 17:00 止（單次甄選僅可申請 1 間學校）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntue_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺北教育大學（研發處國際事務組 OIA，行政大樓 5 樓 A511 室）赴海外姊妹校交換生甄選、雙聯學位暨教育部學海飛颺／惜珠計畫應繳申請表件：1. 報名表（附件一，貼妥 2 吋照片，填明報考組別［英文組／日文組／韓文組／越文組／法文組／德文組／中文組，每人限擇一組］及志願序，經系所主管核章）、2. 在學證明或學生證正反面影本、3. 歷年成績單正本（需有班級排名，歷年在校成績總平均須達 75 分［含］以上或 GPA 3.0 以上；申請學海惜珠須班級排名前 50%）、4. 自傳及交換學習計畫書（附件二，含自我介紹、報考動機、交換學習計畫及預期效益，建議約 1,000–2,000 字）、5. 語言能力證明影本（英文組 CEFR B1：TOEFL iBT 42–71 / IELTS 4.0–5.5 / TOEIC 550–750；日文組 JLPT N3 以上；韓文組 TOPIK 檢定證書；法文組 DELF B1–B2；德文組 TestDaF TDN3 / B1–B2；越文組 IVPT；中文組免附外語檢定）、6. 家長／監護人同意書（附件三）、7. 其他有利審查資料（如社團參與、國際接待志工證明、競賽獲獎、作品集；申請學海惜珠另附新式戶口名簿影本、低收／中低收入戶證明及 1,000–1,500 字赴國外研修計畫書），並至出納組繳交報名費 NT$500。",
        "study-plan": "撰寫國立臺北教育大學赴海外姊妹校交換生甄選（附件二）、雙聯學位及教育部學海飛颺／惜珠計畫必繳之《自傳及交換學習計畫書》（學海惜珠另須撰寫 1,000–1,500 字《赴國外研修計畫書》，含個人自傳、交換理由及目標、預計修習課程及返國後展望）。請具體說明申請動機、擬於志願姊妹校修讀之課程規劃（依《國立臺北教育大學學生出國選修課程實施要點》，交換期間每學期至少應選修 2 門課或 6 學分，且不得超過畢業學分 1/3）、與國北教大課程抵免對應規劃，以及海外生活適應與返國後學習發展規劃。",
        "course-preapproval": "辦理赴海外姊妹校交換或雙聯學位計畫（日本兵庫教育大學碩士班雙聯學位、法國社會科學高等學院 EHESS 博士雙聯學位）之選課與學分抵免預先規劃（依《國立臺北教育大學學生出國選修課程實施要點》及《學生赴境外大學修讀雙聯學位實施要點》，出國選課前應填寫選課單經系所主管核准；交換期間須於國北教大完成註冊選課並繳交全額學雜費保留學籍，每學期至少修習 2 門課或 6 學分，返國後 2 個月內檢附正式成績單與課程大綱向系所及教務處申請學分採認抵免）。",
        "predeparture-notice": "經筆試（40%）及面試（60%，總成績須達 60 分以上）錄取公告後，須於規定期限內確認交換期間（如欲更改交換期間或放棄錄取資格，須於簡章規定期限內填妥申請書向國際事務組提出，逾期不得任意放棄），配合國際事務組辦理姊妹校官方提名（Nomination）與外校入學申請；出國前須參加行前說明會、簽署切結書及獎助學金契約、辦理簽證、役男出境緩徵並投保海外全期醫療及意外保險。",
        "return-report": "海外交換或雙聯研修期滿返國後規定期限內，須依簡章及獎助要點向研發處國際事務組繳交《出國交換學生心得報告》（含交換學校研修與生活照片，供收錄於國北教大 OIA「NTUE薦外交換心得」雲端專區與教育部學海計畫資訊網），並配合國際事務組出席出國交換系列說明會分享經驗，始得辦理教育部學海飛颺／惜珠或校內國際交流獎助學金（及芝山博愛獎助學金）核銷。",
        "credit-transfer": "海外交換或雙聯研修期滿返國後 2 個月內，須依《國立臺北教育大學學生出國選修課程實施要點》及《學生抵免學分辦法》檢附境外合作大學核發之正式成績單正本及修習課程大綱（Syllabus），經所屬學系（所）審核通過後送教務處註冊與課務組登錄採認學分。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺北教育大學").replace("長庚", "國北教大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國北教大交換簡章規定：申請人歷年在校成績總平均分數須達 75 分（含）以上或 GPA 3.0 以上，且檢附之歷年成績單正本「需有班級排名」；申請教育部《學海惜珠》補助者，學業成績須為班級排名前 50% 或歷年平均達 75 分以上。"
        if field["id"] == "language_test":
            field["options"] = [
                "英文組：TOEFL iBT（CEFR B1 參考標準 42–71 分；部分歐美及新加坡姊妹校要求 79–90 分以上）",
                "英文組：IELTS 雅思（CEFR B1 參考標準 4.0–5.5；部分歐美姊妹校要求 6.0–6.5 以上）",
                "英文組：TOEIC 多益（CEFR B1 參考標準 550–750 分；部分日韓泰越姊妹校採認）",
                "日文組：JLPT 日語能力試驗（須具 N3［含］以上合格證書；部分日本姊妹校要求 N2/N1，常磐大學秋季班採認 N5）",
                "韓文組：TOPIK 韓國語文能力測驗（須具 TOPIK 檢定證書，多數韓國姊妹校要求 2–3 級以上）",
                "法文組／德文組／越文組（法檢 DELF B1–B2、德檢 TestDaF TDN3 / B1–B2、越檢 IVPT A/B 級；德瑞奧 9 校標註▲者與英文組共用名額）",
                "中文組：中國大陸姊妹校交換（免附外語檢定，參加中文組筆試 40%＋面試 60%）",
            ]
            field["help_text"] = "依國立臺北教育大學《赴海外姊妹校交換生甄選簡章》及《應具語言能力參考標準》填報有效語言能力證明；每人限擇一語組報考。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ntue.edu.tw/p/406-1066-48777,r1703.php?Lang=zh-tw",
        source_checked_at=NTUE_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="赴海外姊妹校交換生甄選報名表（含自傳及交換學習計畫書、家長同意書）" if template.id == "exchange-application-data" else ("自傳及交換學習計畫書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.ntue.edu.tw/var/file/66/1066/img/1531/501134263.docx",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長（或監護人）親筆簽名蓋章", "系（所）主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）辦公室核章", "出納組繳費收據核章（報名費 NT$500）"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取公告後依限確認交換期間、配合國際事務組辦理姊妹校提名與入學申請並簽署切結書", "return-report": "返國後依限繳交出國交換心得報告（收錄於NTUE薦外交換心得專區）並出席說明會辦理獎助學金核銷", "credit-transfer": "返國後 2 個月內檢附正式成績單與課程大綱向系所及教務處辦理學分採認抵免"}.get(template.id, "備齊報名表、在學證明、歷年含班排成績單正本、自傳及交換學習計畫書、語檢證明、家長同意書及 NT$500 報名費收據，送交行政大樓 5 樓 A511 室研發處國際事務組"),
        version="115準備工具-2026-10-31.1",
        destinations=["國立臺北教育大學研究發展處國際事務組（106320 臺北市大安區和平東路二段 134 號 行政大樓 5 樓 A511 室）"],
        conditional_note="此為個人準備工具；國立臺北教育大學每年 11 月公告交換生甄選簡章、12 月收件、隔年 1 月初辦理筆試（40%）及面試（60%）、2 月底前放榜（一次甄選同時選送隔學年第 1 學期秋季班及第 2 學期春季班交換生）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ncut_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立勤益科技大學（國際事務處國際合作組，圖書資訊館 5 樓）選送學生出國交換研修、跨國雙聯學位暨教育部學海飛颺／惜珠計畫應繳申請表件：1. 出國交換研修申請表（電腦繕打、貼妥照片，經家長、導師／指導教授、系所主任及院長簽章）、2. 家長同意書（申請人與家長或監護人親筆簽名蓋章）、3. 歷年中英文成績單正本（含班級排名百分比與歷年學業總平均，須達 70 分以上）、4. 歷年操行成績證明（操行平均達 80 分以上且無小過以上處分）、5. 語言能力檢定成績單影本（英語組 TOEIC / TOEFL iBT / IELTS / GEPT、日語組 JLPT、韓語組 TOPIK；申請大陸地區姊妹校免附語檢）、6. 出國研修讀書計畫與自傳（中、外文撰寫）、7. 教師推薦信（1–2 封）、8. 有效護照影本、9. 其他有利審查資料（競賽獲獎、證照、社團幹部或學海惜珠新式戶口名簿及低收／中低收入戶證明）。",
        "study-plan": "撰寫國立勤益科技大學選送學生出國交換研修、雙聯學位及教育部學海飛颺／惜珠計畫必繳之《出國研修讀書計畫（含自傳）》。請具體說明申請動機、擬於姊妹校修讀之課程規劃（依規定交換期間每學期至少修讀 2 門或 6 學分專業課程）、與勤益科大畢業學分抵免對應規劃，以及海外生活適應與返國後學習發展規劃。",
        "course-preapproval": "辦理赴境外姊妹校交換或跨國雙聯學位計畫（日本國立東北大學材料科學雙聯博士、國立岩手大學理工學府雙聯碩士、加拿大皇家大學 RRU 2+2 雙聯學士、越南大南大學雙聯碩士）之選課與學分抵免預先規劃（出國期間須於國立勤益科技大學完成註冊選課保留學籍；返國後依《國立勤益科技大學辦理學生抵免學分辦法》檢附正式成績單與課程大綱向系所及教務處申請學分抵免）。",
        "predeparture-notice": "獲國際事務處甄選錄取後，須於規定期限內確認錄取資格，配合國際處辦理姊妹校官方提名（Nomination）與外校入學申請；出國前須參加行前說明會、簽署切結書與行政契約書、辦理簽證、役男出境緩徵並投保足額海外醫療及意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後一個月內，須依規定向國際事務處繳交《出國交換研修心得報告》（約 1,500–3,000 字並附活動照片或影音紀錄，供刊登於國際處出國交換心得分享專區與教育部學海計畫資訊網），並配合國際處出席海外留學與交換生經驗分享說明會，始得完成校內《推動學生參與國際化多元學習補助》或教育部學海系列計畫核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，須填具國立勤益科技大學學分抵免申請表，並檢附境外合作大學核發之正式成績單正本及修習課程大綱，經所屬學系（所）審核通過後送教務處註冊組登錄抵免學分。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立勤益科技大學").replace("長庚", "勤益科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "勤益科大規定：申請人歷年學業成績總平均須達 70 分（或 GPA 2.5）以上、操行成績平均達 80 分以上且無小過以上處分；申請教育部《學海飛颺》獎助者建議班排名前 30%–50%。請檢附含班級排名百分比之歷年中英文成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEIC 多益聽讀測驗（校內英語組 CEFR B1 基準：550 分以上；歐美韓名校及雙聯建議 650–785 分以上）", "TOEFL iBT 網路測驗（校內英語組 CEFR B1 基準：42 分以上；歐美及雙聯須 61–80 分以上）", "IELTS 雅思國際英語測驗（校內英語組 CEFR B1 基準：4.0 以上；歐美及雙聯須 5.5–6.0 以上）", "JLPT 日語能力試驗（日本姊妹校依規定須通過 N1、N2、N3 或 N4–N5 級以上）", "TOPIK 韓國語文能力測驗（韓國姊妹校依規定須通過 TOPIK 2–3 級以上或英語組門檻）", "大陸地區姊妹校交換（免附外語能力檢定證明，以歷年學業成績、讀書計畫與面試評分）"]
            field["help_text"] = "依國立勤益科技大學《選送學生出國交換研修申請簡章》及各姊妹校申請門檻填報有效期限內之外語能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ncut.edu.tw/p/412-1030-6648.php?Lang=zh-tw",
        source_checked_at=NCUT_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換研修申請表（含家長同意書與應繳文件檢核表）" if template.id == "exchange-application-data" else ("出國研修讀書計畫與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.ncut.edu.tw/var/file/30/1030/img/1535/822026397.odt",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長（或監護人）親筆簽名蓋章", "導師（或指導教授）簽章", "系（所）主任簽章", "學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取後確認資格、配合國際處辦理姊妹校提名、入學申請與切結書簽署", "return-report": "返國後一個月內繳交出國交換研修心得報告並配合國際處經驗分享會辦理獎助金核銷", "credit-transfer": "返國後檢附正式成績單與課程大綱向系所及教務處註冊組辦理學分抵免"}.get(template.id, "備齊校內申請表、家長同意書、歷年含排名中英文成績單、讀書計畫、語檢證明與推薦信送交圖書資訊館 5 樓國際事務處"),
        version="115-2準備工具-2026-11-01.1",
        destinations=["國立勤益科技大學國際事務處國際合作組（411030 臺中市太平區坪林里中山路二段 57 號 圖書資訊館 5 樓）"],
        conditional_note="此為個人準備工具；國立勤益科技大學每年分兩梯次辦理赴境外及大陸地區交換學生甄選（春季班於前一年 9–10 月收件、秋季班於當年度 2–3 月收件）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _npust_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立屏東科技大學學生赴國外姊妹校交換與研習、跨國雙聯學位制暨教育部學海飛颺／惜珠與校內海外研習獎補助應繳資料：1. 交換學生出國計畫申請表及家長同意書（須經導師、系所主管及院長簽章，秋季班每年 3 月底前、春季班每年 9 月底前送交國際事務處）、2. 歷年中英文成績單正本（含歷年學業總平均與班級排名百分比，大學部須二年級以上、歷年學業平均達 70 分以上或班排名前 50%、操行成績平均達 80 分以上；學海飛颺申請者班排名須前 30%）、3. 有效外語能力檢定證明（全民英檢中級初試、TOEIC 550、TOEFL iBT 42、IELTS 4.5、JLPT N2 或 TOPIK 2 級以上，或符合志願姊妹校規定之語言能力門檻）、4. 中外文自傳、出國學習計畫書（含擬修讀課程對照）及專題研究／獲獎優秀事蹟證明（甄選採書面審查 30%＋面試 70%）。",
        "study-plan": "撰寫國立屏東科技大學學生赴國外姊妹校交換、跨國雙聯學位及教育部學海飛颺／惜珠獎補助必繳之《中、外文出國學習計畫書與自傳》（建議約 1,000–2,500 字）。請具體說明赴外研修動機、擬於志願姊妹校修讀之專業課程與學分規劃（依《學生出國期間有關學業及學籍處理辦法》維持屏科大在學學籍）、個人語言準備與專業優勢，以及返國後學分抵免與職涯發展規劃。",
        "course-preapproval": "辦理赴國外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《國立屏東科技大學學生出國期間有關學業及學籍處理辦法》及《辦理雙聯學制實施要點》規定，交換期間須辦理屏科大註冊並繳交學雜費，跨國雙聯學制學士班累計修業至少 32 個月、碩士班至少 12 個月、博士班至少 24 個月）。",
        "predeparture-notice": "經國際事務處初審與面試（書面 30%＋面試 70%）錄取推薦並獲國外姊妹校入學許可（Admission Letter）後，配合國際事務處完成出國交換確認、簽證申辦、役男出境核准、海外醫療及意外保險投保，並依《學生出國期間有關學業及學籍處理辦法》完成出國選課及註冊手續。",
        "return-report": "國外交換或跨國雙聯研修期滿返國後 1 個月內，須依《交換學生出國計畫實施要點》、《學生赴海外研習獎補助要點》及教育部學海計畫規定向國際事務處繳交 1,500–3,000 字以上之《赴外交換研習心得報告書》（含研習與生活照片，並配合參加學生赴外交換研習經驗分享會）、國外姊妹校正式成績單、護照出入境紀錄及登機證正本，辦理獎補助經費核銷。",
        "credit-transfer": "國外交換或跨國雙聯研修期滿返國後持國外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《國立屏東科技大學學生出國期間有關學業及學籍處理辦法》及《辦理雙聯學制實施要點》向所屬系（所）、學院及教務處註冊組申請境外修習科目學分採認抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立屏東科技大學").replace("長庚", "屏科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "屏科大《交換學生出國計畫實施要點》規定：歷年學業成績總平均達 70 分以上或班排名前 50%，且操行平均 80 分以上（申請教育部學海飛颺者須班排名前 30%）。請檢附歷年中英文成績單正本（含班級排名）。"
        if field["id"] == "language_test":
            field["options"] = ["TOEIC 多益測驗（校內獎助參考 550+／姊妹校基本門檻 350–785+）", "TOEFL iBT 托福測驗（42+／學海與歐美雙聯建議 61–79+）", "IELTS 雅思學術組（4.5+／雙聯與歐美姊妹校建議 5.5–6.5+）", "GEPT 全民英檢（中級初試／複試合格以上）", "JLPT 日語能力試驗（N2 以上／部分日本姊妹校 N1–N3）", "TOPIK 韓語能力測驗（2 級以上）"]
            field["help_text"] = "依屏科大《交換學生出國計畫實施要點》與《學生參與外語能力檢定獎勵辦法》：申請人須具備志願姊妹校規定之語言檢定成績（英語組建議達全民英檢中級、TOEIC 550、TOEFL iBT 42 或 IELTS 4.5 以上；日語組建議 JLPT N2 以上）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia2.npust.edu.tw/zh/cooperation/%e4%ba%a4%e6%8f%9b%e5%ad%b8%e7%94%9f-2/",
        source_checked_at=NPUST_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="交換學生出國計畫申請表與家長同意書" if template.id == "exchange-application-data" else ("出國學習計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia2.npust.edu.tw/wp-content/uploads/2025/05/04.%E5%9C%8B%E7%AB%8B%E5%B1%8F%E6%9D%B1%E7%A7%91%E6%8A%80%E5%A4%A7%E5%AD%B8%E4%BA%A4%E6%8F%9B%E5%AD%B8%E7%94%9F%E5%87%BA%E5%9C%8B%E8%A8%88%E7%95%AB%E5%AF%A6%E6%96%BD%E8%A6%81%E9%BB%9E_1140410.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師及系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲姊妹校入學許可後辦理簽證、役男出境、保險及出國選課學籍手續", "return-report": "返國後 1 個月內繳交赴外交換研習心得報告書、成績單與出入境證明辦理核銷", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱向系所及教務處辦理境外學分抵免"}.get(template.id, "備齊核章紙本申請表、家長同意書、中英文成績單（含排名）、外語檢定證明及中英自傳／學習計畫書送交國際事務處（書審 30%＋面試 70%）"),
        version="116準備工具-2026-10-31.1",
        destinations=["國立屏東科技大學國際事務處（屏東縣內埔鄉老埤村學府路 1 號行政大樓 3 樓）"],
        conditional_note="此為個人準備工具；國立屏東科技大學赴國外姊妹校交換甄選每學期辦理一次（秋季班約 3 月底截止、春季班約 9 月底截止），申請人須為大二以上或碩博在學學生（歷年平均 70 分以上或班排前 50%、操行 80 分以上），經書面審查（30%）與面試（70%）擇優推薦。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _cjcu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理長榮大學（國際處國際合作組，行政大樓 3 樓，信箱 exch@mail.cjcu.edu.tw）《115學年度校級國際交換生甄選簡章》及《赴外研修生作業要點》應繳申請表件（依序以迴紋針固定紙本，並掃描為單一彩色 PDF 檔寄至 exch@mail.cjcu.edu.tw，同時填寫 Google 表單 https://forms.gle/2kaidJJ8b4xwsPbu6）：1. 申請資料檢核表、2. 校級國際交換生甄選報名表（填明報考組別［英韓組／英語組／中文組／日語組］、第一至第三志願學校與交換學期 116-1／116-2，經申請人、導師及系主任簽名）、3. 家長或監護人同意書、4. 歷年成績單正本（中文及英文，需註明歷年總平均、名次及總人數，前一學年度學業平均須達 70 分以上）、5. 自傳（中文及外文，報名表附件一）、6. 讀書計畫（中文及外文，報名表附件二）、7. 師長推薦函（中文及外文，報名表附件三）、8. 相關語言能力證明影本（英韓組／英語組／日語組依姊妹校要求檢附）、9. 其他相關資料（優秀表現證明、獎狀及證照等影本）。",
        "study-plan": "撰寫長榮大學校級國際交換生甄選（報名表附件一《自傳》、附件二《讀書計畫》，中文及外文各一份，佔書面審查 15%）、雙聯學位及教育部學海飛颺／惜珠獎補助必繳之《中、外文自傳及讀書計畫》（建議合計約 1,000–2,500 字）。請具體說明赴外交換動機、擬於志願姊妹校修習之課程規劃（依《長榮大學赴外研修生作業要點》第九條第八款及《行政契約書》第八條規定，赴外期間每學期至少須選修相當於長榮大學 9 學分或 3 門科目［不含體育］，並至少及格 6 學分或 2 門科目）、錄取後參加語文教育中心第 1 至第 9 週交換生英語加強課程（或應日系每週口說練習）之準備，以及返國後學分抵免與職涯發展規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位（如英國諾丁漢特倫特大學 NTU 3+1、馬來西亞砂拉越科技大學 UTS 2+2、澳洲凱斯林大學 ACU 3+1 等）之選課預審與教務核備（依《長榮大學赴外研修生作業要點》、《學生赴境外大學修讀雙聯學位實施辦法》及《學生抵免學分辦法》，赴外期間須維持長榮大學在學學籍並繳交全額學雜費，每學期至少修習相當於長榮大學 9 學分或 3 門科目［不含體育］且至少及格 6 學分或 2 門科目）。",
        "predeparture-notice": "經國際處書面審查（60%）與面試（40%，2026/12/11 舉行）錄取公告後，須於規定期限內（第一階段 2026/12/21 前）繳交《錄取資格確認書》（或放棄聲明書），除日語組與中國地區外全體錄取生須修習並通過語文教育中心《交換生英語加強課程》（第 1 週至第 9 週，日語組參加應日系每週口說練習），並簽署《長榮大學赴外交換學生行政契約書》，配合國際處完成姊妹校提名、入學申請、簽證、役男出境及海外醫療與意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後一個月內，須依《長榮大學赴外研修生作業要點》第九條第九款及《行政契約書》第九條規定，向國際處國際合作組提交中文（2,000 字以上）及外文（400 字以上）之《研修心得報告》與交換期間學習／生活照片 6 張（供刊登於國際處「海外研修生心得分享」專區與教育部學海計畫資訊網），並協助填寫國際處問卷與經驗傳承，始得完成結案與教育部學海計畫／校內出國交換助學金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，持境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《長榮大學學生抵免學分辦法》及《長榮大學辦理赴外交換學生學分抵免相關規定》向所屬學系（所）、通識教育中心及教務處註冊課務組申請境外修習科目學分採認抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "長榮大學").replace("長庚", "長榮")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "長榮大學規定：修業滿一學年（含）以上，且前一學年度學業平均成績達 70 分（含）以上（書審含前一學年度操行成績 10%＋學業成績 10%；申請教育部學海飛颺須班排名前 40%）。請檢附中英文歷年成績單正本（需註明歷年總平均、名次及總人數）。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語組／英韓組：TOEIC 多益測驗（捷克赫拉德茨克拉洛韋大學、韓國韓信／韓南大學等要求 550–785+）",
                "英語組／英韓組：IELTS 雅思（德國科堡應用科技大學 5.0、法國雷恩商學院 6.0、雙聯英國 NTU 6.5 / 馬來西亞 UTS 5.0–6.0）",
                "英語組／英韓組：TOEFL iBT / ITP（韓國、捷克奧斯特拉瓦、德國巴登符騰堡、日本國際教養大學等要求 iBT 45–80+ 或 ITP 480–550+）",
                "日語組：JLPT 日語能力試驗（國際基督教大學 N1、島根／名櫻／琉球／天理／創價／桃山／青森等 N2、鎮西／明治／東北學院／大東文化等 N3–N4、東亞／北洋／聖泉／韓信／金城／清泉等 N5）",
                "英韓組（韓語授課）：TOPIK 韓國語文能力測驗（東亞／德成／韓南／白石／蔚山等要求 TOPIK 2–4 級）",
                "中文組：中國大陸、馬來西亞拉曼大學／新紀元大學學院或免語檢英語授課姊妹校（以書審 60%＋面試 40% 甄選）",
            ]
            field["help_text"] = "依長榮大學《115學年度校級國際交換生甄選簡章》四大語組（英韓組／英語組／中文組／日語組）及各姊妹校申請標準填報有效語言能力證明（佔書審 10%）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://dweb.cjcu.edu.tw/oia/article/3030",
        source_checked_at=CJCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="校級國際交換生甄選報名表（含申請資料檢核表、家長同意書、自傳、讀書計畫及師長推薦函）" if template.id == "exchange-application-data" else ("自傳及讀書計畫（中文及外文）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://dweb.cjcu.edu.tw/ShepherdFiles/B0602/File/20250915165529463.pdf",
        default_copies=1,
        signatures=["申請人親筆簽名", "家長或監護人親筆簽名蓋章", "導師簽名", "系主任簽名"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "第一階段錄取生於 2026/12/21 前繳交錄取資格確認書、簽署行政契約書，並修習通過第 1–9 週交換生英語加強課程（或應日系口說練習）", "return-report": "返國後一個月內繳交中文 2,000 字以上及外文 400 字以上之研修心得報告（含照片 6 張）辦理結案與獎助核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分抵免"}.get(template.id, "2026/10/01 至 2026/11/27 17:00 前將紙本（迴紋針固定）送交國際處，並掃描為單一彩色 PDF 寄至 exch@mail.cjcu.edu.tw 及填寫線上表單"),
        version="115準備工具-2026-11-02.1",
        destinations=["長榮大學國際處國際合作組（711010 臺南市歸仁區長大路 1 號 行政大樓 3 樓，exch@mail.cjcu.edu.tw）"],
        conditional_note="此為個人準備工具；長榮大學 115 學年度校級國際交換生甄選（選送 116-1 及 116-2 出國交換）收件期間為 2026/10/01 至 2026/11/27 17:00，面試日期為 2026/12/11（書審 60%＋面試 40%）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nqu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立金門大學（國際暨兩岸事務處 R445 及教務處註冊組）國際交換與赴大陸地區交換學生甄選應繳表件：1. 學生國際交流資料審查流程表（SOP，須先經系主任、院長、教務處註冊組及學務處生輔組核章）、2. 國際交流學生甄選報名表／赴國內及大陸地區交換學生申請表（大陸交換至多可選填 5 個志願）、3. 中文歷年成績單正本（含總平均、GPA 及班系排名百分比）與學務處獎懲紀錄證明、4. 中文自傳及讀書／學習計畫書、5. 證書日期起算 2 年內有效之語言能力檢定證明影本（國際交換必備，占書審 20%；大陸交換免附）及績優證明、6. 教師推薦信（研究生申請大陸交換須附指導教授同意函）、家長（監護人）同意書及身分證／學生證／護照影本。",
        "study-plan": "撰寫國立金門大學國際交換與赴大陸地區交換甄選暨教育部學海飛颺／惜珠計畫必繳之《中文自傳》與《讀書／學習計畫書》（占書面審查 10%，且面試 40% 重點評核學習規劃）。請具體說明申請動機、目標姊妹校修課規劃（大陸交換每學期至少修習 2 門以上課程，北交大本專業至少 1 門、北科大至少 8 學分），以及返國後依《國立金門大學科目學分抵免辦法》（大學部上限 1/2、碩士班 1/3）之學分銜接與職涯規劃。",
        "course-preapproval": "辦理赴境外姊妹校交換修課規劃與學分採認預審：交換期間須於金大完成註冊並繳交全額學雜費及學生平安保險費；大陸姊妹校每學期至少應修習 2 門以上課程（北京交通大學選擇交換之專業至少需選修 1 門課；北京科技大學學士班每學期至少需修滿 8 學分）；境外交換抵免學分總數最高不得超過應修畢業學分數之 1/2（碩士班不得超過 1/3）。",
        "predeparture-notice": "經第一階段書面審查（60%）與第二階段實體面試（40%）公告錄取後，須於規定期限內（國際交換第二階段：2026/06/12 17:00 前；大陸交換春季班：2026/10/16 12:00 前）向國際暨兩岸事務處繳交《錄取資格確認書》或《放棄聲明書》，並於出國前完成姊妹校線上入學申請、簽證／臺胞證申辦、金大註冊繳費及海外醫療意外險投保。",
        "return-report": "依國立金門大學國際交換與大陸交換甄選簡章規定，交換生於結束交換後 2 週內須回國返校報到，並於報到後 1 個月內向國際暨兩岸事務處繳交彌封正式成績單、2,000 字以上《交流心得報告》（含本人入鏡照片 5 張以上）及 3–10 分鐘心得影片（含中文字幕橫式 mp4），並參加經驗分享座談會。",
        "credit-transfer": "境外交換修課結束返國後，須持接待姊妹校核發之彌封正式成績單正本及修習課程大綱，依《國立金門大學科目學分抵免辦法》向原屬系（所）、學院及教務處註冊組辦理科目學分抵免（抵免上限為應修畢業學分數之 1/2，碩士班為 1/3）。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立金門大學").replace("長庚", "金大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "金大規定：國際交換須於出國前修滿 4 學期（大三以上）、操行平均 80 分以上並達姊妹校 GPA 2.00–3.00 門檻；赴大陸交換須日間部修滿 1 學年（大二以上），學士班歷年總平均達 70 分以上且班、系排名百分比在 60% 以內（兩項皆需符合）。"
        if field["id"] == "language_test":
            field["options"] = ["TOEIC 多益測驗（550–785+，證書須在 2 年有效期內）", "TOEFL iBT 托福測驗（61–80+，馬來亞大學／夏威夷大學／德國 THWS 等要求較高）", "IELTS 雅思國際英語測驗（5.0–6.0+，證書須在 2 年有效期內）", "JLPT 日語能力試驗（三重大學、琉球大學、新潟大學要求 N2–N3 以上）", "TOPIK 韓國語文能力測驗（建國大學、誠信女子大學、釜山外大要求 TOPIK 2–3 級或英檢）", "Duolingo English Test（東南密蘇里州立大學、夏威夷大學採認 95+）", "中國大陸 25 所姊妹校及澳門科技大學中文授課（免附外語檢定證明）"]
            field["help_text"] = "依國立金門大學《115學年度第一／二階段國際交換簡章》規定：語言測驗占書審總成績 20%，且檢附之語言證明必須為證書日期起算 2 年內有效成績。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oica.nqu.edu.tw/p/406-1003-21011,r902.php?Lang=zh-tw",
        source_checked_at=NQU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立金門大學學生國際交流資料審查流程表（SOP）暨甄選報名表" if template.id == "exchange-application-data" else ("中文自傳與讀書／學習計畫書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oica.nqu.edu.tw/var/file/3/1003/img/624805248.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "系（所）主任簽章", "學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所）與學院核章", "教務處註冊組核章", "學務處生輔組核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取公告後限期繳交錄取資格確認書，出國前完成金大註冊繳費、簽證與海外醫療保險", "return-report": "交換結束後 2 週內返校報到，1 個月內繳交正式成績單、2,000 字心得報告（含照片 5 張以上）及 3–10 分鐘心得影片", "credit-transfer": "返國後持彌封正式成績單與課程大綱依《國立金門大學科目學分抵免辦法》辦理學分抵免"}.get(template.id, "先完成《學生國際交流資料審查流程表（SOP）》四級核章，再於截止前送交國際暨兩岸事務處（R445）或教務處註冊組（綜合大樓 3 樓）"),
        version="115-2準備工具-2026-11-02.1",
        destinations=["國立金門大學國際暨兩岸事務處（892009 金門縣金寧鄉大學路 1 號 綜合教學大樓 4 樓 R445）"],
        conditional_note="此為個人準備工具；國立金門大學國際交換分兩階段辦理（第一階段 11 月收件、第二階段春季班餘額學校 2026/05/25 17:00 截止），赴大陸地區交換每學期辦理（2027 春季班為 2026/09/14–09/24 17:00 收件，至多選填 5 志願）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _isu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理義守大學（國際及兩岸事務處 OICA，校本部國際學院大樓 4 樓）學生赴境外交換研修、跨國雙聯學位暨教育部學海飛颺／惜珠與校內學海／大陸交換／學文獎助學金應繳申請表件：1. 義守大學學生赴境外交換研修申請表（須經所屬學系主任及學院院長審核簽章，第一梯次秋季班每年 2 月至 3 月中旬、第二梯次春季班每年 8 月至 9 月中旬送交國際及兩岸事務處）、2. 大學或研究所歷年中英文成績單正本（含歷年學業總平均與班級或系年級排名百分比，申請教育部學海飛颺／惜珠者須操行 80 分以上無懲處且前一學期成績達系年級前 40% 或班排前 30%；申請校內學海助學金短期交流或學文助學金大陸研修團者須成績達前 50%）、3. 有效外語能力檢定證明影本（TOEFL iBT / IELTS / TOEIC / JLPT / TOPIK，如交流學校無特別規定，除中文授課學校外以通過本校英語畢業資格檢定標準 CEFR B1 / TOEIC 550 為原則）、4. 中英文自傳與讀書計畫各一份、5. 教師推薦信、6. 交換生具結書（Declaration of Indemnity，須由學生本人及家長或法定監護人親筆簽章）、7. 學分承認表（Credit Transfer Form）。",
        "study-plan": "撰寫義守大學學生赴境外交換研修、跨國雙聯學位及教育部學海飛颺／惜珠或校內學海／學文獎助學金必繳之《中、外文讀書計畫與自傳》（建議約 1,000–2,500 字）。請具體說明申請動機、擬於目標姐妹校修習之課程與學分規劃（依《義守大學學生赴境外交換研修甄選辦法》第 7 條每學期修習課程以不低於 9 學分為原則，赴大陸結盟學校研修團每學期至少 16 學分，並維持義守大學學籍與繳交全額學雜費）、個人外語準備與專業背景優勢，以及返國後學分採認抵免與生涯發展規劃。",
        "course-preapproval": "辦理赴境外姐妹校修讀交換課程或跨國雙聯學位（英國諾丁漢特倫特大學、美國奧克拉荷馬州立大學、南伊利諾大學卡本岱爾校區、內華達大學拉斯維加斯分校、香港理工大學、日本帝京大學、韓國又松大學 SolBridge 國際商學院、大陸四川大學、吉林大學、蘭州大學等）之選課預審與《學分承認表（Credit Transfer Form）》核備（出國前填列擬修習之國外科目名稱與學分數並經系所主管核章）。",
        "predeparture-notice": "經國際及兩岸事務處書面審查與面試錄取並獲境外姐妹校核發入學許可（Admission Letter / COE / DS-2019 / 錄取通知書）後，配合國際處完成出國交換確認、簽署《行政契約書》與《獎學金具結書》、完成義守大學全額學雜費註冊、辦理簽證與役男緩徵出境，並自行購買涵蓋交換全期之海外醫療及意外保險；抵達接待校後立即回傳《國外抵達報告表（Arrival Report）》。",
        "return-report": "境外交換或雙聯學位期滿返國後二週內，須依《義守大學學生赴境外交換研修甄選辦法》及《受獎生出國前後應辦理事項》向國際及兩岸事務處繳交《返校手續單（Procedures of Returning to the University）》、1,500 字以上《成果心得報告（Exchange Program Report）》及《校內成果報告 PPT 簡報檔》（收錄於國際處學長姐經驗傳承專區），並配合出席交換生經驗分享會辦理獎助學金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後二週內，須填具義守大學《學分抵免表》並檢附出國前核准之《學分承認表》、境外合作大學核發之正式成績單正本及修習課程大綱，經所屬學系（所）及學院審核通過後送教務處註冊組登錄抵免學分。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "義守大學").replace("長庚", "義大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "義守大學規定：申請人須為大二以上或碩一以上在學學生，在校期間學業及操行成績優良（歷年平均及格 60 分以上）；申請教育部《學海飛颺／惜珠獎學金》須操行 80 分以上無懲處且前一學期學業成績於該系所該年級前 40% 或班排前 30%；申請《義守大學學海助學金（短期交流）》或《學文助學金（大陸研修團）》須成績達前 50%。"
        if field["id"] == "language_test":
            field["options"] = [
                "TOEIC 多益測驗（義守大學英語畢業門檻基準：550 分［CEFR B1］以上；歐美日韓英語授課建議 650–785 分以上）",
                "TOEFL iBT 托福測驗（校內基準 42 分以上；美國南伊利諾大學 68+、西來大學 69+、聖道大學與歐美名校 79–80+）",
                "IELTS 雅思國際英語測驗（校內基準 4.0 以上；英國諾丁漢特倫特大學、考文垂大學及歐美雙聯要求 5.5–6.5+）",
                "JLPT 日語能力試驗（日本 31 所姐妹校依規定要求 N2 或 N3 以上；埼玉大學、AIU、APU 等英語授課組可憑英檢申請）",
                "TOPIK 韓國語文能力測驗（韓國 20 所姐妹校依規定要求 TOPIK 2–4 級以上，或選修英語授課學程）",
                "中國大陸（95 校）及澳門（4 校）姐妹校交換（中文授課免附外語檢定；申請學文助學金大陸研修團者仍須通過校訂英檢與資訊能力檢測）",
            ]
            field["help_text"] = "依《義守大學學生赴境外交換研修甄選辦法》第 2 條第 3 款：外語能力應符合交流學校之規定；除赴以中文為主要授課語言之學校外，如交流學校無外語能力規定，應以符合本校英語能力畢業資格檢定標準（CEFR B1 / TOEIC 550）為原則。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oica.isu.edu.tw/page/%E5%87%BA%E5%9C%8B%E4%BA%A4%E6%8F%9B-NlHq3RuLdDcK",
        source_checked_at=ISU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="義守大學學生赴境外交換研修申請表與交換生具結書" if template.id == "exchange-application-data" else ("中英文讀書計畫與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oica.isu.edu.tw/page/%E8%A1%A8%E5%96%AE%E4%B8%8B%E8%BC%89-6s203nK125P9",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或法定監護人親筆簽章", "所屬學系（所）主任及學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）辦公室及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取後簽署行政契約書與獎學金具結書、辦理簽證與全額學雜費註冊、投保海外保險並於抵達後回傳國外抵達報告表", "return-report": "返國後二週內繳交返校手續單、1,500 字以上成果心得報告及校內成果報告 PPT 簡報檔辦理核銷", "credit-transfer": "返國後二週內持正式成績單、學分承認表與學分抵免表向系所及教務處註冊組辦理學分採認"}.get(template.id, "備齊經系所及學院核章之申請表、中英文歷年成績單、語檢證明、中英文讀書計畫与自傳、推薦信、交換生具結書及學分承認表送交國際及兩岸事務處"),
        version="115準備工具-2026-11-02.1",
        destinations=["義守大學國際及兩岸事務處（84001 高雄市大樹區學城路一段 1 號 國際學院大樓 4 樓 60405 室）"],
        conditional_note="此為個人準備工具；義守大學海外交換暨雙聯學位校內甄選每年分兩梯次辦理（第一梯次每年 2 月申請次學年第 1 學期秋季班出國、第二梯次每年 8 月申請次學年第 2 學期春季班出國），申請人須為大二以上或碩一以上在學學生，交換期間維持本校學籍並繳交全額學雜費，每學期至少修習 9 學分（大陸研修團至少 16 學分）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _fgu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理佛光大學國際暨兩岸事務處（雲起樓 104 室）辦理學生赴海外及大陸地區姊妹校交換與跨國雙學位（美西大學 UOTS、澳洲南天大學 NTI、日本龍谷大學、韓國東國大學）暨教育部學海飛颺／惜珠與校內海外學習獎學金應繳資料：1. 海外／大陸地區姊妹校交換學生申請表及家長同意書（須經導師、系所主任及院長核章；大陸及日韓姊妹校每年 3 月初／9 月初截止，美西大學及菲律賓光明大學等 4 月中／10 月中截止）、2. 歷年中英文成績單正本（含歷年學業總平均與班／所排名百分比，大學部二至三年級須歷年總平均達 75 分以上或班排前 25%，研究所以上須平均達 85 分以上或所排前 30%，且操行平均 80 分以上、無記過處分）、3. 有效外語能力檢定證明（英語組 IELTS 5.5–6.5、TOEFL iBT 70–85 或 TOEIC 750 以上；日語組 JLPT N2–N1；韓語組 TOPIK 2–3 級；赴大陸姊妹校免附語檢）、4. 自傳、讀書計畫書（含擬選修課程對照表）及教師推薦函 1–2 封。",
        "study-plan": "撰寫佛光大學學生赴海外及大陸地區姊妹校交換、跨國雙學位及教育部學海飛颺／惜珠獎助學金甄選必繳之《出國／赴陸研修讀書計畫書與自傳》（建議約 1,000–2,000 字；申請歐美、澳洲及日韓姊妹校建議同時備妥中、外文版本）。請具體說明申請動機、個人學業與語言優勢、擬於志願姊妹校修讀之課程規劃（依佛光大學規定，交換期間每學期至少須選修相當於本校 2 學分以上之課程，美西大學等部分姊妹校規定學士班至少修習 12 學分／碩士班 9 學分），以及返國後學分抵免與生涯發展規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙學位之選課預審與教務核備（依《佛光大學學生赴境外大學研修辦法》及《與境外大學校院辦理雙學位制實施辦法》規定，交換期間須辦理佛光大學註冊並繳交全額學雜費，免繳接待姊妹校學費；每學期至少應修習相當於佛光大學 2 學分以上之課程）。",
        "predeparture-notice": "經系所與院初審推薦、國際暨兩岸事務處複審及校長核定錄取並取得境外姊妹校入學許可（Admission Letter／JW202 表／COE／I-20）後，配合國際處完成確認同意書、護照與簽證（或台胞證）申辦、役男出境核准、海外醫療及意外保險投保，並出席行前說明會。",
        "return-report": "境外交換或跨國雙學位研修期滿返國後 1 個月內，須依《佛光大學海外學習獎學金辦法》、《學生赴境外大學研修辦法》及教育部學海系列計畫規定，向國際暨兩岸事務處繳交 1,500–3,000 字以上之《境外交換研修心得報告》（附研修及校園生活照片至少 4–6 張），並配合出席國際處舉辦之海外學習經驗分享會與辦理獎助學金核銷。",
        "credit-transfer": "境外交換或雙學位研修期滿返國後，持境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《佛光大學學生赴境外大學研修辦法》向所屬學系（所）、學院及教務處申請境外修習科目學分採認抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "佛光大學").replace("長庚", "佛光")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "佛光大學海外姊妹校交換規定：大學部二至三年級歷年學業總平均達 75 分以上或班排名前 25%（研究所以上平均達 85 分以上或所排名前 30%），且操行平均 80 分以上、無小過以上處分。請檢附歷年中英文成績單正本（含排名百分比）。"
        if field["id"] == "language_test":
            field["options"] = ["IELTS 雅思學術組（美西大學 5.5+／澳洲南天大學 6.0–6.5+／休士頓大學清湖分校 6.0+）", "TOEFL iBT 托福測驗（休士頓大學清湖分校 79+／美西大學 69–85+）", "TOEIC 多益測驗（韓國東國大學／金剛大學／京東大學英語授課及校內初審建議 550–750+）", "JLPT 日語能力試驗（龍谷大學／花園大學／佛教大學／淑德大學／筑波學院大學 N2–N1）", "TOPIK 韓語能力測驗（東國大學／金剛大學韓語授課 2–3 級以上）", "赴大陸地區姊妹校交換（中文授課免附外語檢定證明）"]
            field["help_text"] = "依佛光大學國際暨兩岸事務處各姊妹校交換簡章：申請英語系、日本或韓國姊妹校須檢附符合志願學校門檻之有效外語檢定成績單；申請大陸地區姊妹校免附外語檢定。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oica.fgu.edu.tw/zh_tw/StudyAbroad/op1",
        source_checked_at=FGU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="海外／大陸地區姊妹校交換學生申請表與家長同意書" if template.id == "exchange-application-data" else ("出國／赴陸研修讀書計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oica.fgu.edu.tw/zh_tw/Download",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長（或監護人）親筆簽名蓋章", "導師（或指導教授）簽章", "系（所）主任及院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所）辦公室及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取推薦並取得姊妹校入學許可後辦理簽證／台胞證、役男出境、保險及出席行前說明會", "return-report": "返國後 1 個月內繳交境外交換研修心得報告（含照片）與正式成績單並配合經驗分享會辦理核銷", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱向系所及教務處辦理境外學分採認抵免"}.get(template.id, "備齊核章紙本申請表、家長同意書、歷年含排名成績單、語檢證明、推薦信及自傳／讀書計畫送交雲起樓 104 室國際暨兩岸事務處"),
        version="116準備工具-2026-11-02.1",
        destinations=["佛光大學國際暨兩岸事務處（262307 宜蘭縣礁溪鄉林尾路 160 號 雲起樓 104 室）"],
        conditional_note="此為個人準備工具；佛光大學每學期分梯次辦理赴大陸地區、日韓及歐美澳菲姊妹校交換生甄選（秋季班約 2–4 月收件、春季班約 9–10 月收件），在學學生皆可搭配申請佛光大學海外學習獎學金、佛光山系統大學獎助或教育部學海飛颺／惜珠計畫。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nkuht_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立高雄餐旅大學（國際事務處國際教育合作組，行政大樓 5 樓）海外免學費交換生、自費交換生、1+1 雙聯碩士學位暨教育部學海飛颺／惜珠與遠航圓夢助學金應繳資料：1. 校內交換學生或雙聯學位申請表及家長同意書（須經導師、系所主任簽章）、2. 歷年中英文成績單正本（含歷年學業總平均與班級排名百分比，歷年學業平均達 75 分以上或班排名前 20%–30%）、3. 歷年獎懲紀錄證明正本（歷年操行成績無小過以上處分紀錄）、4. 有效外語能力檢定證明影本（TOEIC 500–850、TOEFL iBT 61–84、IELTS 5.0–6.5、GEPT 中級、JLPT N2–N3 或 TOPIK 2–3 級以上，依志願姊妹校規定）、5. 中英文自傳履歷表及中英文出國研修計畫書、6. 師長推薦信及有效護照影本。",
        "study-plan": "撰寫國立高雄餐旅大學學生申請海外免學費交換、自費交換、1+1 雙聯碩士學位及《教育部學海飛颺／惜珠》、《遠航圓夢助學金》必繳之《中英文出國研修計畫書與自傳》（建議約 1,000–2,500 字）。請具體說明赴外研修動機、擬於志願海外餐旅觀光姊妹校修讀之專業課程或實習規劃（依《辦理學生海外實習及留學補充規定》維持高餐大在學學籍並免修或替代校外實習）、個人語言準備與專業優勢，以及返國後學分抵免與國際餐旅職涯發展規劃。",
        "course-preapproval": "辦理赴海外姊妹校修讀交換課程或 1+1 雙聯碩士學位之選課預審與教務核備（依《國立高雄餐旅大學辦理學生海外實習及留學補充規定》規定，免學費交換生為三年級出國交換一學年、自費交換生及雙聯碩士為三年級或研究所出國一學年，出國期間須辦理高餐大註冊並繳交學雜費保留在學學籍，並可替代三年級校外實習課程）。",
        "predeparture-notice": "經國際事務處初審與面試錄取並於隔年 2–3 月獲海外姊妹校提名（Nomination）及入學許可（Offer Letter）後，配合國際事務處完成出國研修切結書與行政契約書簽署、學生簽證申辦、役男出境緩徵核准、海外全期醫療及意外保險投保，並參加行前說明會。",
        "return-report": "海外交換或雙聯學位研修期滿返國後開學一週內（獲教育部學海飛颺／惜珠或遠航圓夢助學金者為返國後兩週內），須依《辦理學生海外實習及留學補充規定》及獎助簡章規定向國際事務處繳交至少 2,000 字之《海外研修心得報告》（含海外學習與生活照片，檔案小於 10MB）、海外姊妹校正式成績單、護照出入境紀錄及登機證正本，並配合出席留學經驗分享會，始得辦理獎助學金核銷。",
        "credit-transfer": "海外交換或雙聯學位研修期滿返國後持海外合作大學核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《國立高雄餐旅大學辦理學生海外實習及留學補充規定》及學生抵免學分辦法向所屬系（所、學位學程）、學院及教務處申請境外修習科目學分採認抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立高雄餐旅大學").replace("長庚", "高餐大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "高餐大規定：歷年操行成績無小過以上處分紀錄，歷年學業總平均達 75 分以上（申請教育部學海飛颺須班排前 20% 或平均 75 分以上；遠航圓夢助學金須班排前 30% 或平均 75 分以上）。請檢附含班級排名之歷年中英文成績單正本與獎懲紀錄證明。"
        if field["id"] == "language_test":
            field["options"] = ["TOEIC 多益測驗（免學費及自費交換常見門檻 500–850+）", "IELTS 雅思學術組（瑞士 SHMS/César Ritz、英國 UCB、法國 Institut Lyfe、澳洲 ICHM 等要求 5.0–6.5+）", "TOEFL iBT 托福測驗（美國天普大學、南卡羅來納大學、休士頓大學等要求 61–84+；CEFR B2 為 72+）", "GEPT 全民英檢（中級至中高級合格以上）", "JLPT 日語能力試驗（日本名城大學、立教大學、創價大學、長崎外大要求 N2–N3 以上）", "TOPIK 韓語能力測驗（韓國世宗大學、慶熙大學等要求 TOPIK 2–3 級或英語檢定）"]
            field["help_text"] = "依國立高雄餐旅大學《海外留學交換平台簡章》及《相當於 CEFR 語言參考架構 B2 級之各項英檢對照表》填報有效期限內之外語能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://iao.nkuht.edu.tw/p/412-1005-857.php?Lang=zh-tw",
        source_checked_at=NKUHT_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="海外留學交換生／雙聯學位申請表與家長同意書" if template.id == "exchange-application-data" else ("中英文出國研修計畫書與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://iao.nkuht.edu.tw/var/file/5/1005/img/153/837557577.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師及系所主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所、學位學程）辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "隔年 2–3 月獲姊妹校提名與入學許可後辦理簽證、役男出境、保險及切結書簽署", "return-report": "返國後開學一週內（獎助生兩週內）繳交 2,000 字以上海外研修心得報告與成績單辦理核銷", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱向系所及教務處辦理境外學分抵免"}.get(template.id, "每年 10–12 月備齊校內申請表、家長同意書、歷年含班排成績單、獎懲紀錄、外語檢定證明及中英自傳／研修計畫書送交行政大樓 5 樓國際事務處"),
        version="116準備工具-2026-11-02.1",
        destinations=["國立高雄餐旅大學國際事務處國際教育合作組（812301 高雄市小港區松和路 1 號 行政大樓 5 樓）"],
        conditional_note="此為個人準備工具；國立高雄餐旅大學 2027-28 海外留學交換與雙聯學位甄選於 115-1 學期起跑（9 月留學說明會、10–12 月收件、隔年 2–3 月公告錄取名單與姊妹校提名），免學費交換限三年級出國一學年、自費交換與 1+1 雙聯碩士限三年級或研究所出國一學年。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nuu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立聯合大學（國際暨兩岸事務處國際交流組 OIA，第二［八甲］校區圖資大樓 4 樓 G3-402）赴姊妹校交換學生、跨國雙聯學位暨教育部學海飛颺／惜珠與校內《選送學生出國研修獎學金》甄選應繳資料：1. 國立聯合大學學生出國交換研修申請表（電腦繕打、貼妥照片，至多選填 5 所志願姊妹校，須經導師或指導教授、系所主管及學院院長簽章推薦）、2. 家長同意書正本（由申請人及家長或監護人親筆簽名蓋章）、3. 歷年中英文成績單正本（含歷年學業總平均、GPA 與班級排名百分比；操行成績須達 80 分以上且無小過以上處分，學海飛颺及校內獎學金申請者須達 GPA 3.0 以上或班排名前 40%）、4. 有效外語能力檢定證明影本（TOEFL iBT 57 / TOEFL ITP 457 / IELTS 4.0 / TOEIC 550 / 全民英檢中高級初試或中級複試 / JLPT N3［愛知教育大學及甲南大學須 N2］ / TOPIK 3 級 / DELF B1；赴中國大陸姊妹校免附外語檢定）、5. 中、外文讀書計畫（含預期成果）及中、外文自傳（各以不超過 A4 兩頁為原則）、6. 師長推薦信 1–2 封及其他有利審查資料（競賽獲獎、證照、社團服務；申請學海惜珠另附新式戶口名簿影本及低收／中低收入戶證明）。",
        "study-plan": "撰寫國立聯合大學赴姊妹校交換學生、跨國雙聯學位（美國 FSU 2+2、FIT 2+2、Boise State 2+2、SUU、加拿大安大略理工大學、法國南特大學綜合理工學院 Polytech Nantes）及教育部學海飛颺／惜珠計畫必繳之《中、外文讀書計畫（含預期成果）》與《中、外文自傳》（各以不超過 A4 兩頁為原則，建議合計約 1,000–2,000 字）。請具體說明申請赴外動機、擬於志願姊妹校選修之專業課程與學分規劃（交換期間須維持聯大在學註冊且至少修讀 1 門課，每學期至多採計 25 學分）、個人語言準備，以及返國後學分抵免與職涯發展展望。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《國立聯合大學選送學生出國研修辦法》及《與國外大學校院辦理跨國雙聯學制實施辦法》規定，交換期間須維持聯大在學學籍並繳交聯大全額學雜費，免繳姊妹校學費；每學期於姊妹校至少須修讀 1 門課程且每學期至多採計 25 學分，學士班修讀跨國雙聯累計修業至少 32 個月、碩士班至少 12 個月、博士班至少 24 個月）。",
        "predeparture-notice": "經國際交流審查小組書面審查及面試錄取（總成績須達 60 分以上）後，須於公告錄取後 20 日內繳交《錄取資格確認書》、《出國研修切結書》及新臺幣 3,000 元保證金（無正當理由放棄者沒收），配合國際交流組辦理姊妹校官方提名（Nomination）與外校入學申請；出國前須完成《出國手續單》、役男出境核准、購買涵蓋境外全期之海外醫療及意外保險，並簽署《教育部學海計畫行政契約書》或《校內出國研修獎學金契約書》。",
        "return-report": "境外交換或雙聯研修期滿返國後兩週（14 日）內，須依《選送學生出國研修辦法》、《出國研修切結書》及《退還保證金申請表》向國際暨兩岸事務處繳交 3,000 字以上之《出國交換研修心得報告》（含生活照與上課照 4 張以上，並授權公開於 OIA 經驗分享專區）、返國手續單、國外姊妹校正式成績單、護照出入境紀錄及登機證正本，並回校協助國際處至少 20 小時服務學習，始得申請無息退還新臺幣 3,000 元保證金及辦理獎學金尾款核銷。",
        "credit-transfer": "境外交換或跨國雙聯研修期滿返國後持國外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《國立聯合大學選送學生出國研修辦法》及《學生抵免學分辦法》向所屬系（所）、學院及教務處註冊組申請境外修習科目學分採認抵免（每學期至多採計 25 學分）。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立聯合大學").replace("長庚", "聯大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "聯大《選送學生出國研修辦法》及甄選簡章規定：在學期間操行成績達 80 分以上且無小過以上處分，各姊妹校院系與年級限制以「出國交換當時」之身分與年級為準；申請教育部學海飛颺或校內出國研修獎學金者，歷年學業 GPA 建議達 3.0（百分制 75 分）以上或班排名前 40%。請檢附歷年中英文成績單正本（含班級排名）。"
        if field["id"] == "language_test":
            field["options"] = [
                "TOEIC 多益測驗（校內英語組參考基準 550+／韓國多數姊妹校採認 550–700+）",
                "TOEFL iBT 托福網路測驗（校內參考基準 57+／美國 FSU、FIT、Boise State、SUU 等雙聯及交換要求 61–80+）",
                "TOEFL ITP 托福紙筆測驗（校內參考基準 457+／多所亞洲及美洲姊妹校採認 500–550+）",
                "IELTS 雅思學術組（校內參考基準 4.0+／歐美及雙聯姊妹校要求 5.5–6.5+）",
                "GEPT 全民英檢（中高級初試或中級複試合格以上）",
                "JLPT 日語能力試驗（日本姊妹校一般要求 N3+，愛知教育大學及甲南大學要求 N2+；日本高專 NIT 交換可搭配英語）",
                "TOPIK 韓語能力測驗（韓國姊妹校韓語授課組要求 TOPIK 2–3 級以上）",
                "DELF 法語檢定／Goethe 德語檢定（法國昂熱高等農學院、南特大學等法語授課要求 B1–B2）",
                "中國大陸地區姊妹校交換（免附外語能力檢定證明，以歷年學業成績、讀書計畫與面試評分）",
            ]
            field["help_text"] = "依國立聯合大學《115學年度赴姊妹校交換學生甄選簡章》及外語能力參考基準填報有效期限內之外語檢定成績（赴大陸姊妹校免附）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.nuu.edu.tw/p/412-1068-1242.php",
        source_checked_at=NUU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國交換研修申請表、家長同意書與切結書" if template.id == "exchange-application-data" else ("中外文讀書計畫與自傳（A4兩頁為原則）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.nuu.edu.tw/var/file/68/1068/img/1538/348573573.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師或指導教授簽章", "所屬系所主管簽章", "所屬學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取公告後 20 日內繳交確認書、切結書與 $3,000 保證金，並完成姊妹校提名、入學申請及出國手續單", "return-report": "返國後 14 日內繳交 3,000 字以上心得報告（含照片 4 張以上）、正式成績單並完成 20 小時服務學習以退還保證金", "credit-transfer": "返國後持姊妹校正式成績單與課程大綱向系所及教務處辦理境外學分採認抵免（每學期至多採計 25 學分）"}.get(template.id, "備齊核章紙本申請表（至多 5 志願）、家長同意書、中英文成績單（含排名）、外語檢定證明及中外文讀書計畫與自傳送交八甲校區圖資大樓 4 樓 G3-402 國際暨兩岸事務處"),
        version="115準備工具-2026-11-02.1",
        destinations=["國立聯合大學國際暨兩岸事務處國際交流組（360302 苗栗縣苗栗市南勢里聯大 2 號 八甲校區圖資大樓 4 樓 G3-402）"],
        conditional_note="此為個人準備工具；國立聯合大學每學期辦理赴姊妹校交換學生甄選（秋季班約 2–3 月收件、春季班約 9–10 月收件），甄選總成績未達 60 分不予錄取，錄取後 20 日內須繳交新臺幣 3,000 元保證金，返國後 14 日內須繳交 3,000 字以上心得報告並完成 20 小時服務學習始得無息退還保證金。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _tnnua_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺南藝術大學國際事務處（海外教育組分機 1902）選送學生出國研修與交流、跨國雙聯學位暨教育部學海飛颺／惜珠／築夢計畫應繳申請表件：1. 出國研修申請表及系所推薦考評表（須先經第一階段系所會議書面初審［占總成績 50%，含歷年成績與研修計畫 30%、專業作品與成就 20%，初審須達 40 分／50 分以上］，並由導師或指導教授、系所主任簽章）、2. 歷年中文及英文成績單正本（含歷年學業總平均與班級排名百分比，學海飛颺申請者歷年學業總平均須達 80 分或 GPA 3.0 以上）、3. 有效外語能力檢定證明影本（對照《外國語文能力對照表》：英語 TOEFL iBT 79 / IELTS 6.0、日檢 JLPT N2、韓檢 TOPIK 3 級、法語 DELF B1、德語 B1 / TDN3、西語 DELE B1；大陸地區姊妹校免附語檢）、4. 中文及外文出國研修計畫書與自傳、5. 個人藝術創作作品集（Portfolio）或音樂演奏（唱）影音檔及專業表現證明、6. 家長（監護人）同意書、7. 有效護照影本及在學證明。",
        "study-plan": "撰寫國立臺南藝術大學選送學生出國研修與交流、雙聯學位及教育部學海飛颺／惜珠計畫必繳之《中、外文出國研修計畫書與自傳》（建議約 1,500–3,000 字）。請具體說明赴姊妹校交換或雙聯研修動機、擬於姊妹校修讀之藝術／音樂／音像／文博專業課程與工作坊規劃（依規定交換期間每學期至少修習 1 門專業課程）、個人創作或展演實績，以及第二階段校內口試複審（含 1–2 分鐘擬赴國家語言自我介紹）與返國後畢業展演／學分抵免規劃。",
        "course-preapproval": "辦理赴國外及大陸港澳姊妹校交換或跨國雙聯學位（如美國舊金山藝術學院 SFAI 雙聯學位）之選課與學分抵免預先規劃（出國期間須於國立臺南藝術大學完成註冊繳費保留學籍，且每學期至少修習 1 門專業課程；返國後依《選送學生出國研修與交流甄選辦法》及《學生修讀國外與港澳地區雙聯學位實施辦法》檢附正式成績單、修業證明與課程大綱向系所及教務處申請學分採認抵免）。",
        "predeparture-notice": "經第一階段系所書面初審（50%）及第二階段國際事務處校內口試複審（50%，兩階段總成績達 80 分以上）錄取推薦後，須簽署《國立臺南藝術大學選送學生出國研修行政契約書》及家長同意書，配合國際事務處辦理姊妹校提名（Nomination）與作品集／入學申請；獲姊妹校入學許可後辦理簽證、役男出境緩徵並投保足額海外醫療及意外保險。",
        "return-report": "境外交換、雙聯或學海築夢海外專業實習期滿返國後，須依《選送學生出國研修與交流甄選辦法》及《辦理教育部學海飛颺、學海惜珠及學海築夢補助作業要點》於規定期限內向國際事務處繳交《出國研修／實習心得報告》（含研修成果與活動照片，供刊登於國際處經驗分享專區與教育部學海計畫資訊網）、登機證正本、護照出入境紀錄及姊妹校正式成績單，並配合出席國際處經驗分享座談會，始得完成獎助學金經費核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，須填具國立臺南藝術大學學分抵免申請表，並檢附境外姊妹校核發之正式成績單正本及修習課程大綱（Syllabus）或作品成果證明，經所屬學系（所）審核通過後送教務處登錄抵免學分。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺南藝術大學").replace("長庚", "南藝大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "南藝大規定：第一階段系所書面初審（占 50%，含歷年成績與研修計畫 30%、專業作品與成就 20%）須經系所會議通過且達 40 分以上，兩階段總成績須達 80 分以上；申請教育部《學海飛颺》或校內出國研修獎助學金者，歷年學業總平均須達 80 分（或 GPA 3.0）以上。請檢附含班級排名百分比之歷年中英文成績單正本。"
        if field["id"] == "language_test":
            field["options"] = ["TOEFL iBT 托福網路測驗（校內《外國語文能力對照表》英語基準：79 分以上 / CBT 213 / ITP 550）", "IELTS 雅思國際英語測驗（校內英語基準：6.0 以上；部分歐洲與東南亞藝術院校接受 CEFR B1 5.0–5.5 以上）", "JLPT 日語能力試驗（校內日語基準及日本廣島市立大學、女子美術大學、京都市立藝術大學、沖繩縣立藝術大學：N2 以上）", "TOPIK 韓國語文能力測驗（校內韓語基準及國立韓國傳統文化大學：TOPIK 3 級以上）", "歐洲語文檢定（法語 DELF/TCF B1、德語 Goethe B1 / TestDaF TDN3、西語 DELE B1 或 FLPT 150 口試 S-2 以上）", "大陸地區姊妹校交換（免附外語能力檢定證明，以歷年成績、研修計畫、專業作品集與口試評分）"]
            field["help_text"] = "依國立臺南藝術大學《選送學生出國研修與交流甄選辦法》附表《外國語文能力對照表》及各姊妹校申請門檻填報有效外語檢定證明；第二階段校內口試複審須進行 1–2 分鐘擬赴國家語言自我介紹。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.tnnua.edu.tw/p/412-1007-1052.php?Lang=zh-tw",
        source_checked_at=TNNUA_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="出國研修申請表暨系所初審考評表（含行政契約書與家長同意書）" if template.id == "exchange-application-data" else ("中外文出國研修計畫書與專業作品集說明" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.tnnua.edu.tw/p/412-1007-1090.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長（或監護人）親筆簽名蓋章", "導師（或指導教授）簽章", "系（所）主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）會議初審核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲錄取後簽署選送學生出國研修行政契約書、配合國際處辦理姊妹校提名與作品集送審", "return-report": "返國後依限繳交出國研修／實習心得報告並出席經驗分享會辦理獎助學金核銷", "credit-transfer": "返國後檢附正式成績單、修業證明與課程大綱向系所及教務處辦理學分抵免"}.get(template.id, "先送所屬系所完成第一階段書面初審（須經系所會議通過且達 40/50 分以上），再由系所彙送國際事務處參加第二階段校內口試複審"),
        version="115-2準備工具-2026-11-03.1",
        destinations=["國立臺南藝術大學國際事務處海外教育組（720005 臺南市官田區大崎里大崎 66 號，分機 1902）"],
        conditional_note="此為個人準備工具；國立臺南藝術大學每學期辦理赴國外及大陸地區姊妹校交換學生甄選（秋季班於前一年 9–10 月、春季班於當年度 2–4 月），採第一階段系所書面初審（50%）與第二階段校內口試複審（50%，含 1–2 分鐘擬赴國家語言自我介紹），總成績須達 80 分以上。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _tpcu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理臺北城市科技大學（國際交流中心／國際事務處）學生出國研修、跨國雙聯學制（2+2／3+1）暨教育部學海飛颺／惜珠與學海築夢海外實習應繳資料：1. 臺北城市科技大學學生出國研修申請表及家長同意書（須經導師、系所主任及院長簽章後送交國際交流中心）、2. 歷年中英文成績單正本（含前一學年學業平均與班級排名，依《學生出國研修辦法》第三條規定須就讀滿一學年以上、非應屆畢業學期、前一學年學業平均總成績達 60 分以上且操行平均總成績達 75 分以上、無小過以上處分紀錄；學海飛颺／惜珠申請者須就讀滿一學期以上且學業總平均達前 50%）、3. 有效外語能力檢定證明（日本姊妹校 JLPT N2–N4、韓國姊妹校 TOPIK 2–6 級、英美紐姊妹校 TOEFL iBT 61／IELTS 5.5／TOEFL ITP 500／TOEIC 550 以上）、4. 中外文讀書計畫與自傳及教師推薦信。",
        "study-plan": "撰寫臺北城市科技大學學生出國研修、跨國雙聯學制及教育部學海飛颺／惜珠甄選必繳之《中、外文讀書計畫與自傳》（建議約 800–2,000 字）。請具體說明出國交換或雙聯動機、擬於志願姊妹校修讀之課程規劃（依《學生出國研修辦法》規定，海外研習一學期上課總學分不得少於 10 學分；雙聯學士班累計修業至少 32 個月、碩士班至少 12 個月且兩校修習學分各佔畢業總學分 1/3 以上），以及返國後開學一週內學分抵免與職涯規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位（日本城西國際大學、神戶國際大學、鹿兒島國際大學、日本經濟大學、星槎道都大學、信韓大學、紐西蘭國際太平洋大學 IPU、英國伯明翰大學學院 UCB、美國加州峽谷大學 COC、曼徹普利敦州立大學、聖保羅學院、明州西南州立大學 SMSU）之選課預審與教務核備（依《學生出國研修辦法》規定，海外研習一學期上課總學分不得少於 10 學分，且出國期間須辦理本校註冊保留學籍）。",
        "predeparture-notice": "依《臺北城市科技大學學生出國研修辦法》第七條規定，申請人應於錄取公告次日向國際交流中心報到，並於一週內繳交《錄取確認書》，逾期未繳交者視同放棄；取得姊妹校入學許可（COE／I-20／CAS／LOA）後完成簽證申辦、役男出境核准及海外醫療與意外保險投保。",
        "return-report": "境外交換、雙聯研修或海外實習期滿返國後，須依《學生出國研修辦法》及教育部《學海飛颺／學海惜珠／學海築夢》補助要點於返國後 14 日至 1 個月內向國際交流中心繳交 1,000–2,500 字之《出國研修／海外實習心得報告書》（含研習照片）、姊妹校正式成績單、護照出入境紀錄及登機證正本，辦理獎補助經費核銷。",
        "credit-transfer": "依《臺北城市科技大學學生出國研修辦法》第九條規定，選送生於海外研習一學期上課總學分不得少於 10 學分，並須於返國後當學期開學一週內持境外姊妹校核發之正式成績單正本與課程大綱（Syllabus），向所屬系（所）及教務處註冊組辦理學分抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "臺北城市科技大學").replace("長庚", "城市科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "城市科大《學生出國研修辦法》第三條規定：須就讀滿一學年以上（不含境外碩士專班）、非應屆畢業學期、無小過以上處分紀錄，且前一學年學業平均總成績達 60 分以上、操行平均總成績達 75 分以上（申請教育部學海飛颺／惜珠者須就讀滿一學期以上且學業總平均達前 50%）。"
        if field["id"] == "language_test":
            field["options"] = ["JLPT 日語能力試驗（N1–N3 交換／雙聯；N4 神戶國際大學日本語集中課程與日本海外實習）", "TOPIK 韓國語文能力測驗（2–6 級，信韓大學／富川大學交換與雙聯）", "TOEFL iBT 托福網路測驗（61+，英美紐姊妹校交換與雙聯）", "IELTS 雅思學術組（5.5–6.0+，英國 UCB／紐西蘭 IPU／美國姊妹校）", "TOEFL ITP 托福紙筆測驗（500+）", "TOEIC 多益測驗（550+，英語授課學程及海外實習參考基準）"]
            field["help_text"] = "依臺北城市科技大學《學生出國研修辦法》及各姊妹校申請簡章填報有效外語能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://ieec.tpcu.edu.tw/files/15-1007-23082,c3974-1.php?Lang=zh-tw",
        source_checked_at=TPCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="學生出國研修申請表與家長同意書" if template.id == "exchange-application-data" else ("中外文讀書計畫與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://ieec.tpcu.edu.tw/files/archive/565_01451845.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師及系所主任簽章", "學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系所辦公室及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "錄取公告次日報到並於一週內繳交錄取確認書；獲入學許可後辦理簽證與保險", "return-report": "返國後 14 日至 1 個月內繳交出國研修／實習心得報告書與核銷單據", "credit-transfer": "返國後當學期開學一週內持姊妹校正式成績單向系所及教務處辦理學分抵免（每學期至少 10 學分）"}.get(template.id, "備齊經系（所）初審核章之申請表、家長同意書、歷年成績單、外語檢定證明與讀書計畫送交國際交流中心"),
        version="115準備工具-2026-11-01.1",
        destinations=["臺北城市科技大學國際交流中心／國際事務處（112 臺北市北投區學園路 2 號）"],
        conditional_note="此為個人準備工具；臺北城市科技大學學生出國研修與雙聯學制由各系（所）初審後送交國際交流中心複審，錄取學生須於錄取公告次日報到並於一週內繳交錄取確認書，海外研習每學期至少修習 10 學分，返國後當學期開學一週內辦理學分抵免。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _au_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理真理大學（國際事務中心 CIA，新北市淡水區真理街 32 號）學生赴國外／日本姐妹校交換、跨國雙聯學制暨教育部學海飛颺／惜珠與校內出國獎助學金應繳申請表件：1. 真理大學交換學生出國計畫申請表（須經導師及所屬學系主任簽章，報名時繳交 NT$3,000 行政處理費，依公告時程送交國際事務中心）、2. 大學或研究所歷年成績單正本（含學期排名與全班人數百分比，申請校級交換須前一學期成績全班前 50% 為原則且操行 80 分以上；申請教育部學海飛颺／惜珠須歷年平均 75 分以上或班排前 30%）、3. 有效外語能力檢定證明影本（日本交換組須三年內 JLPT N2 以上［日本多摩大學可憑 JLPT N2 或 TOEIC 600］；澳洲麥覺理大學 IELTS 6.5；英國密德薩斯與西英格蘭雙聯 IELTS 6.0–6.5；教育部學海飛颺／惜珠須兩年內通過 TOEIC 750 / TOEFL iBT 57 / IELTS 5.0 / JLPT N2 / TOPIK 2級）、4. 讀書計畫及自傳（日本交換組須以日文撰寫；歐美韓及其他地區依簡章以中／英／韓文撰寫）、5. 教師推薦信、6. 家長或監護人同意書。",
        "study-plan": "撰寫真理大學交換學生出國甄選、雙聯學制及教育部學海飛颺／惜珠必繳之《讀書計畫與自傳》（建議約 1,000–2,500 字；日本交換組須以日文撰寫）。請具體說明申請動機、擬於目標姐妹校修習之課程與學分規劃（依《國外／日本姐妹校交換學生實施計畫》每學期修習課程不得低於 9 學分，交換期間仍需繳交真理大學全額學雜費）、個人外語準備與專業背景優勢，以及返國後學分採認抵免與生涯發展規劃。",
        "course-preapproval": "辦理赴國外／日本姐妹校修讀交換課程或跨國雙聯學制（英國密德薩斯大學 3+1／1+1／4+1、英國西英格蘭大學 UWE Bristol 3+1／4+1／3+15 個月、西班牙赫羅納大學附設桑特波爾廚藝觀光學院 EUHT StPOL 1+1 碩士雙聯）之選課預審與《學生出境修習學分申請及採認規劃》：整理擬修讀之姐妹校課程名稱、學分數與課程大綱（Syllabus），依《真理大學學生出境修習學分實施辦法》與《真理大學與境外大學辦理雙聯學制實施辦法》會請所屬學系及教務處確認返國學分抵免對應。",
        "credit-transfer": "返國後持國外姐妹校核發之正式成績單正本、修習課程大綱與出境修習學分採認表，依《真理大學學生出境修習學分實施辦法》與《真理大學與境外大學辦理雙聯學制實施辦法》向所屬學系及教務處辦理境外修習學分採認與抵免。",
        "predeparture-notice": "真理大學錄取生獲國外姐妹校入學許可（Admission / CoE / 在留資格認定證明書）後之行前檢核：繳交家長同意書與行政契約書、辦理真理大學當學期註冊繳費（交換期間仍需繳交本校全額學雜費且每學期至少修習 9 學分）、辦理護照簽證與役男出境核准、投保海外醫療及意外保險，並出席國際事務中心行前說明會。",
        "return-report": "真理大學交換學生及教育部學海系列／本校出國獎學金受獎生返國後應繳之《返國交換心得報告書》與《核銷文件》：依《真理大學交換學生出國獎學金辦法（P-01-510）》及《出國交換獎學金核銷注意事項》規定，受獎生須於返國後依限繳交返國心得報告（含照片）、國外姐妹校正式成績單、護照出入境紀錄及機票登機證正本，並配合國際事務中心成果分享始得完成獎助學金核銷。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "真理大學").replace("長庚", "真理")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "真理大學規定：申請人須為就讀滿一學年以上之大學部與研究所在學學生（大二、碩二以上），前一學期學業成績全班前 50% 為原則且操行 80 分以上；申請教育部《學海飛颺／惜珠計畫》須歷年平均達 75 分以上或班排前 30%；申請英國密德薩斯大學雙聯須 CGPA 2.5 以上。"
        if field["id"] == "language_test":
            field["options"] = [
                "JLPT 日語能力試驗（日本 10 所交換姐妹校規定三年內通過 JLPT N2 以上；日本多摩大學可憑 N2 或 TOEIC 600 申請）",
                "TOEIC 多益測驗（日本多摩大學基準 600 分；教育部學海飛颺／惜珠英語組基準 New TOEIC 750 分）",
                "IELTS 雅思國際英語測驗（教育部學海飛颺／惜珠 5.0；英國密德薩斯與西英格蘭 3+1 學士雙聯 6.0、碩士雙聯 6.5；澳洲麥覺理大學 6.5［單科 6.0］）",
                "TOEFL iBT 托福測驗（教育部學海飛颺／惜珠 57 分；美國明州西南州立大學 61 分；歐美交換建議 79 分以上）",
                "TOPIK 韓國語文能力測驗（教育部學海飛颺／惜珠韓語組 TOPIK 2 級以上；韓國 11 所交換姐妹校建議 TOPIK 2–4 級或選修英語授課課程）",
                "中國大陸（4 校）及澳門（澳門城市大學中文班）姐妹校交換（中文授課免附外語檢定）",
            ]
            field["help_text"] = "依《真理大學交換學生出國甄選辦法》第 5 條與各計畫簡章：日本交換組要求三年內通過 JLPT N2 以上（多摩大學可憑 TOEIC 600）；教育部學海飛颺／惜珠要求兩年內通過英語（TOEIC 750 / iBT 57 / IELTS 5.0 / GEPT 中高級初試）、日語（JLPT N2）或韓語（TOPIK 2 級）檢定。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://cia.au.edu.tw/p/403-1022-109353.php?Lang=zh-tw",
        source_checked_at=AU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="真理大學交換學生出國計畫申請表與家長同意書" if template.id == "exchange-application-data" else ("讀書計畫與自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://cia.au.edu.tw/p/403-1022-111632.php?Lang=zh-tw",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師及學系主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "獲國外姐妹校入學許可後繳交家長同意書、辦理簽證與全額學雜費註冊、投保海外保險並出席行前說明會", "return-report": "返國後依限繳交返國交換心得報告書、正式成績單、護照出入境紀錄及登機證正本辦理獎學金核銷", "credit-transfer": "返國後持姐妹校正式成績單與課程大綱向所屬學系及教務處辦理境外修習學分採認"}.get(template.id, "備齊經導師及系主任簽章之申請表、歷年成績單（含排名）、外語檢定證明、讀書計畫與自傳、推薦信及 NT$3,000 行政處理費送交國際事務中心"),
        version="115準備工具-2026-11-03.1",
        destinations=["真理大學國際事務中心（25103 新北市淡水區真理街 32 號）"],
        conditional_note="此為個人準備工具；真理大學國外／日本姐妹校交換與雙聯學制甄選每學期辦理（申請人須就讀滿一學年以上、前一學期學業成績全班前 50% 且操行 80 分以上，報名繳交 NT$3,000 行政處理費），交換期間仍需繳交真理大學全額學雜費且每學期至少修習 9 學分。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _knu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理開南大學（國際及兩岸事務處，桃園市蘆竹區開南路 1 號 至誠樓 A106 室，電話 03-341-2500 分機 1023～1026）《出國交換留學／跨國雙聯學位／大陸交換甄選簡章》應繳申請表件：1. 出國交換留學／雙聯學位申請表、2. 歷年中文成績單正本（須註明歷年每學期平均、排名及操行成績；一般交換須平均 75 分以上、雙聯及學海獎學金須平均 80 分且操行 82 分以上）、3. 2 年內有效外語能力檢定證明影本（英語組 TOEIC 500–600 / IELTS 4.5–5.5 / TOEFL iBT 61、日語組 JLPT N3–N1、韓語組 TOPIK 3；大陸交換免附）、4. 中／外文讀書計畫（含修課規劃及出國動機）、5. 中／外文自傳、6. 教師推薦信、7. 家長（監護人）同意書、8. 專題研究計畫（研究生適用）。",
        "study-plan": "撰寫開南大學出國交換留學、跨國雙聯學位（日本國立富山大學 2+2 免繳日方學費、札幌國際大學 2+2、美國威斯康辛大學河瀑分校 2+2、密蘇里科技大學 3+1.5 學碩、義大利佛羅倫斯美國大學 AUF 2+2／3+1）及教育部學海飛颺／惜珠獎學金必繳之《中、外文讀書計畫及自傳》。請具體說明申請動機、個人學經歷背景、於志願姊妹校擬修習之專業或語言課程規劃，以及返國後之學分抵免與職涯發展目標。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《開南大學與境外大學校院辦理跨國雙學位制實施辦法》及出國交換規定，出國期間須於開南大學完成註冊並繳交全額學雜費以保留學籍；2+2 雙聯學位須先於開南修滿 4 學期及 64 學分，義大利 AUF 觀光餐旅雙聯可直抵 69 學分）。",
        "predeparture-notice": "經國際及兩岸事務處第一階段書面審查與第二階段面試錄取公告後，須於規定期限內繳交錄取確認書與家長同意書，配合國際處向姊妹校完成提名與入學申請（如日本在留資格認定證明書 COE 等），並於出國前辦妥開南大學註冊、選課、護照簽證、役男出境及海外醫療與意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後 1 個月內，須依《開南大學選派優秀學生赴國外研修獎助學金執行要點》及教育部學海計畫規定，向國際及兩岸事務處提交《出國研修心得報告》（約 2,000 字，含國外研修生活與學習照片 4～6 張）、國外成績單及護照出入境紀錄影本，始得完成結案與獎助學金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，持境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），向所屬學系（所）及教務處申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "開南大學").replace("長庚", "開南")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "開南大學規定：一般海外、日本及大陸交換歷年每學期學業平均達 75 分（GPA 2.75）以上；富山大學／札幌國際／威斯康辛河瀑雙聯學位及教育部學海系列獎學金須達 80 分（GPA 3.0）以上且操行成績達 82 分以上（佛羅倫斯美國大學 AUF 雙聯門檻為 GPA 2.5）。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語組：TOEIC 多益測驗（歐美亞太及 AUF 雙聯 500+、日本全英授課 600+、秋田國際教養大學 AIU 785+）",
                "英語組：IELTS 雅思（歐美亞太 4.5+、日本全英授課 5.0+、UW-River Falls 雙聯 5.5+、AIU 6.0+、Missouri S&T 碩士雙聯 6.5+）",
                "英語組：TOEFL iBT / ITP（iBT 61+、ITP 500+、AIU iBT 71+、Missouri S&T 碩士雙聯 iBT 80+）",
                "日語組：JLPT 日語能力試驗（御茶水女大及富山大學交換／2+2 免學費雙聯 N1；奈良女大／東京海洋／山形／香川／琉球／青山學院／法政／明治學院／札幌國際雙聯 N2；島根／德島／愛媛／弘前／山口／名櫻／神戶國際／星城 N3）",
                "韓語組：TOPIK 韓國語文能力測驗（中央／漢陽 ERICA／仁荷／明知／德成女大／韓南／釜山外大／蔚山等要求 TOPIK 3 級）",
                "大陸交換組：南京大學、北京交通大學、大連理工大學、廣州美術學院等 12 所大陸重點高校（中文授課免附外語檢定）",
            ]
            field["help_text"] = "依開南大學國際及兩岸事務處出國交換留學與跨國雙聯學位簡章填報 2 年內有效之語言能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://knuoica.knu.edu.tw/p/406-1004-59525,r30.php?Lang=zh-tw",
        source_checked_at=KNU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="開南大學出國交換留學／跨國雙聯學位申請表（含家長同意書、讀書計畫、自傳及推薦信）" if template.id == "exchange-application-data" else ("中、外文讀書計畫及自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://knuoica.knu.edu.tw/var/file/4/1004/img/307/582461487.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師及系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經兩階段甄選錄取後繳交確認書與家長同意書，配合國際處向姊妹校完成提名與簽證申請，並完成開南註冊", "return-report": "返國後 1 個月內繳交約 2,000 字出國研修心得報告（含照片）與成績單辦理結案與獎助核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分抵免"}.get(template.id, "於校內收件截止前備齊申請表、歷年成績單、語檢證明、讀書計畫、自傳、推薦信及家長同意書送交國際及兩岸事務處（至誠樓 A106）"),
        version="116準備工具-2026-11-03.1",
        destinations=["開南大學國際及兩岸事務處（33857 桃園市蘆竹區開南路 1 號 至誠樓 A106 室）"],
        conditional_note="此為個人準備工具；開南大學出國交換與雙聯學位每年分兩梯次（秋季班 9～10 月初、春季班 2～3 月中旬）收件，採第一階段書面審查與第二階段面試。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nutn_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺南大學（國際事務處國際事務組，700301 臺南市中西區樹林街二段 33 號 府城校區誠正大樓 3 樓 B302 室，電話 06-213-3111 分機 856）《116學年度出國交換學生甄選簡章》及《美國天普大學 3+2 學碩雙聯學位申請公告》應繳申請表件：1. 海外教育計畫網站（ESA）線上申請表列印紙本（須經學生本人、家長或監護人、導師及系所主任簽名或蓋章，最多填 3 個志願）、2. 歷年中文成績單正本（須註明全班人數、名次及排名百分比；碩博士班加附大學部歷年成績單正本；全班前 50% 同步審查校內與教育部學海獎學金）、3. 有效外語能力檢定證明影本（CEFR B1 基準或達各姊妹校門檻；大陸交換且不申請校內獎學金者免附；美國 UCA 音樂系可附個人演奏曲目代替）、4. 中文自傳（1,000–1,500 字）、5. 中文讀書計畫（1,000–1,500 字）、6. 課外活動及優良表現證明（選繳，最多 5 項）。",
        "study-plan": "撰寫國立臺南大學出國交換甄選必繳並上傳至海外教育計畫網站（ESA）之《中文自傳及中文讀書計畫》（各 1,000–1,500 字，或美國天普大學 3+2 雙聯英文 Statement of Goals）。請具體說明申請動機、個人學經歷背景、於志願姊妹校擬修習之領域課程與時間規劃（每學期至少修習相當於本校 2 門課／6 學分以上），以及返國後之學分採認與學職涯目標。",
        "course-preapproval": "辦理赴國外或大陸姊妹校修讀交換課程與美國天普大學 3+2 學碩雙聯學位（DBMD）之選課規劃與抵免預審（依《國立臺南大學選送學生出國研修辦法》第 10 條，出國期間須辦理本校註冊並繳交全額學雜費以保留學籍；抵達姊妹校 2 週內須將《交換學生抵達外國註冊單》及選課單寄回國際事務組）。",
        "predeparture-notice": "經選送學生出國研修甄選委員會書面審查錄取公告後，須依限繳交《交換意願確認書》與《國立臺南大學交換學生保證人同意書》，配合國際事務組完成姊妹校提名與簽證申請，並於出國前完成《交換學生出國程序單》各單位核章、本校註冊繳費、役男出國前 1 個月緩徵核准及海外全期保險。",
        "return-report": "境外交換研修期滿返國後 2 個月內，須依《國立臺南大學選送優秀學生出國研修獎學金審查作業要點》及《交換學生心得報告格式》，完成《交換學生返國程序單》並繳交 2,000 字以上（附至少 4 張含圖說照片）之《交換學生心得報告》電子檔（寄至 oia-1@pubmail.nutn.edu.tw）與《國外大學修課報告表》，始得領取獎學金尾款（20%）並完成離校結案。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，持姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），連同《國外大學修課報告表》向所屬學系（所）及教務處註冊組申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺南大學").replace("長庚", "南大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立臺南大學規定：在校學業成績平均達全班前 50%（約平均 75 分／GPA 2.75 以上）且具 CEFR B1 外語證明者，報名交換生時由甄選委員會同步審查校內交換生獎學金（亞洲每學期最高 2.5 萬／非亞洲最高 4 萬）及教育部學海飛颺／惜珠獎學金；申請美國天普大學 3+2 學碩雙聯學位（DBMD）須達 GPA 3.0/4.0 以上。"
        if field["id"] == "language_test":
            field["options"] = [
                "CEFR B1 基準與歐韓組：TOEIC 550+ / TOEFL iBT 42+ / ITP 457+ / IELTS 4.0+ / GEPT 中級 / Linguaskill 140+（適用校內獎學金及韓國東國／崇實／關東／德成女大、捷克 UHK、波蘭歐波蘭大學）",
                "歐美高階與雙聯組：TOEFL iBT 79+ / IELTS 6.0–6.5+ / Duolingo 105–120（適用美國 UCA［音樂系可附演奏曲免英檢］、Otterbein、UMKC、天普大學 3+2 雙聯、法國 ISEP、荷蘭 Aeres）",
                "日本組：JLPT N2（大阪公立大學、北海道大學、岡山大學、埼玉大學、順天堂大學、金澤星稜學分學程）或 JLPT N5（日本獨協大學、金澤星稜日語密集課程）",
                "韓國組：TOPIK 3 級以上（崇實大學、東國大學、天主教關東大學、德成女子大學、首爾市立大學、全南大學、中央大學）",
                "法西語組：法檢 DELF B2（法國波爾多蒙田大學；B2 以下僅修法語課）、西檢 DELE B2 或英語 B2（西班牙哈恩大學、武康大學 UCAM）",
                "大陸交換組：華東師範大學、安徽大學等大陸合作大學（中文授課免附外語檢定；惟申請校內交換生獎學金者仍須附 CEFR B1 以上語檢）",
            ]
            field["help_text"] = "依國立臺南大學《116學年度出國交換學生甄選簡章》及《選送優秀學生出國研修獎學金審查作業要點》填報有效語言能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.nutn.edu.tw/?page_id=971",
        source_checked_at=NUTN_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立臺南大學海外教育計畫網站（ESA）線上申請表與保證人同意書" if template.id == "exchange-application-data" else ("中文自傳與中文讀書計畫（各 1,000–1,500 字）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.nutn.edu.tw/?page_id=830",
        default_copies=1,
        signatures=["申請學生親筆簽章", "家長或監護人親筆簽章", "導師簽章", "系所主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）辦公室核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經甄選委員會書審錄取後繳交確認書與保證人同意書、完成《交換學生出國程序單》核章與南大註冊繳費，並於抵達姊妹校 2 週內寄回《抵達外國註冊單》", "return-report": "返國後 2 個月內完成《交換學生返國程序單》、繳交 2,000 字以上（附至少 4 張圖說照片）心得報告電子檔（寄至 oia-1@pubmail.nutn.edu.tw）及修課報告表辦理獎學金尾款核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分採認抵免"}.get(template.id, "先於海外教育計畫網站（ESA）完成線上填報與 PDF 上傳，再將四方簽章紙本申請表、含班排百分比之歷年成績單正本、語檢證明及 1,000–1,500 字中文自傳與讀書計畫送交誠正大樓 3 樓 B302 室國際事務組"),
        version="116準備工具-2026-11-06.1",
        destinations=["國立臺南大學國際事務處國際事務組（700301 臺南市中西區樹林街二段 33 號 府城校區誠正大樓 3 樓 B302 室）"],
        conditional_note="此為個人準備工具；國立臺南大學出國交換甄選每年分兩梯次（第1梯次 11/15–11/30、第2梯次 4/1–4/20）受理申請，採 100% 書面審查，全班前 50% 且具 CEFR B1 語檢者免另備文件同步審查校內與教育部學海獎學金。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _niu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立宜蘭大學（國際事務處國際學生事務組，宜蘭縣宜蘭市神農路一段 1 號 行政大樓 3 樓，電話 03-935-7400 分機 7180）《赴境外姊妹校交換學生／雙聯學位／大陸交換甄選簡章》應繳申請表件：1. 赴境外姊妹校交換學生申請表（雙聯學位繳交雙聯學位申請表）、2. 歷年成績單正本（含前一學期名次百分比與操行成績；學士班須全班前 60%、碩博班須平均 75 分以上，學海飛颺與赴境外研修獎補助須學士班前 40% 或碩博 80 分以上，操行皆須 75 分以上）、3. 讀書計畫與自傳（1,000～1,500 字）、4. 師長推薦信 2 封、5. 有效語言能力檢定證明影本、6. 家長或監護人同意書、7. 其他有利審查資料。",
        "study-plan": "撰寫國立宜蘭大學赴境外姊妹校交換學生、跨國雙聯學位（美國密西根大學迪爾伯恩分校 UM-Dearborn 3+2／1+1／4+1、波蘭奧爾什丁瓦爾米亞瑪祖里大學 UWM 碩士雙聯、瑞士 César Ritz 3+1／HIM 2+2、泰國農業大學 Kasetsart 等）及教育部學海飛颺／惜珠與校內赴境外研修獎補助必繳之《讀書計畫與自傳（1,000～1,500 字）》（UM-Dearborn 雙聯另須準備英文 Statement of Purpose 與英文 CV）。請具體說明申請動機、個人學經歷背景、於志願姊妹校擬修習之專業或語言課程規劃（每學期至少修讀相當於宜大 6 學分以上），以及返國後之學分抵免與職涯發展目標。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《國立宜蘭大學學生出國期間有關學業及學籍處理要點》與《國立宜蘭大學與境外大學校院辦理跨國雙學位制實施辦法》，出國期間須於宜大完成註冊並繳交全額學雜費以保留學籍，且每學期於境外姊妹校至少須修讀相當於宜大 6 學分以上之課程）。",
        "predeparture-notice": "經國際事務處初審與「學生赴境外研修暨交流獎補助審查小組」複審錄取公告後，須於規定期限內繳交《錄取確認書》與《家長同意書》，配合國際事務處向姊妹校完成提名（Nomination）與入學申請（如日本在留資格認定證明書 COE、美國 DS-2019／I-20 等），並於出國前辦妥宜大註冊、選課、護照簽證、役男出境及海外醫療與意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後 2 週（或依獎補助規定 1 個月）內，須依《國立宜蘭大學學生赴境外研修獎補助辦法》及教育部學海計畫規定，向國際事務處提交《出國研修心得報告》（約 1,500～2,000 字以上，含境外學習與生活照片，供刊登於國際事務處「學生赴外研修心得」專區）、姊妹校正式成績單、護照出入境紀錄及登機證正本，並配合成果發表會始得完成結案與獎助學金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，持境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），向所屬學系（所）及教務處申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立宜蘭大學").replace("長庚", "宜大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立宜蘭大學規定：一般海外與大陸交換學士班前一學期學業成績須全班前 60%、碩博士班歷年平均須 75 分以上（操行皆須 75 分以上）；申請教育部《學海飛颺／惜珠》或《國立宜蘭大學學生赴境外研修獎補助》須學士班全班前 40% 或碩博士班平均 80 分以上；申請美國密西根大學迪爾伯恩分校（UM-Dearborn）雙聯須 GPA 3.0 以上。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語組：TOEIC 多益測驗（CEFR B1 550+、波蘭／捷克／泰國等 B2 785+）",
                "英語組：TOEFL iBT / ITP（iBT 72+、UM-Dearborn 雙聯 80–84+、加拿大 UNBC 90+、ITP 500–543+）",
                "英語組：IELTS 雅思（瑞士 César Ritz／HIM 5.5+、澳洲 UNE／波蘭 UWM 6.0+、UM-Dearborn／UNBC 6.5+）",
                "日語組：JLPT 日語能力試驗（信州／香川／三重大學特定學院 N1；金城學院／愛媛／岡山／東京農業 N2；廣島／山口／島根／名城／北見工業 N3）",
                "韓語組：TOPIK 韓國語文能力測驗（建國／嶺南／誠信女大／忠北／江原大學等要求 TOPIK 3 級或英語 B2）",
                "大陸交換組：吉林大學、華中農業大學、西北農林科技大學、蘭州大學等 15 所大陸重點高校（中文授課免附外語檢定）",
            ]
            field["help_text"] = "依國立宜蘭大學國際事務處赴境外姊妹校交換學生與跨國雙聯學位簡章填報有效之語言能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.niu.edu.tw/p/404-1014-69635.php",
        source_checked_at=NIU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立宜蘭大學赴境外姊妹校交換學生／跨國雙聯學位申請表（含讀書計畫與自傳、師長推薦信 2 封及家長同意書）" if template.id == "exchange-application-data" else ("讀書計畫與自傳（1,000～1,500 字）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.niu.edu.tw/p/412-1014-3545.php",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師及系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經審查小組錄取後繳交錄取確認書與家長同意書，配合國際事務處向姊妹校完成提名與簽證申請，並完成宜大註冊", "return-report": "返國後 2 週（或 1 個月）內繳交出國研修心得報告（含照片）與正式成績單辦理結案與獎助核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分抵免"}.get(template.id, "於校內收件截止前備齊申請表、歷年成績單（含名次）、語檢證明、讀書計畫與自傳（1,000～1,500 字）、推薦信 2 封及家長同意書送交國際事務處（行政大樓 3 樓）"),
        version="115準備工具-2026-11-05.1",
        destinations=["國立宜蘭大學國際事務處國際學生事務組（260007 宜蘭縣宜蘭市神農路一段 1 號 行政大樓 3 樓）"],
        conditional_note="此為個人準備工具；國立宜蘭大學赴境外姊妹校交換與雙聯學位每年分兩學期（秋季班前一年 9～11 月、春季班 2～3 月）收件，由國際事務處初審並提送學生赴境外研修暨交流獎補助審查小組複審。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nptu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立屏東大學（國際事務處國際合作組，屏東市民生路 4-18 號 屏商校區行政大樓 3 樓，電話 08-766-3800 分機 17102、17103）《選送學生赴境外大學研修甄選簡章》應繳申請表件（正本 1 份，並上傳合併 PDF 電子檔至 Google 表單）：1. 表單一：赴境外大學研修申請表、2. 表單二：保證書（學生及保證人親筆簽名蓋章）、3. 表單三：中文自傳及讀書計畫（各 1,000 字以內，含預計修讀課程）、4. 表單四：推薦信 2 封（1 封須為指導教授或班導師）、5. 歷年成績單正本（含歷年總平均及系所排名百分比；大陸及韓國學校須加附英文版）、6. 2 年內有效外語能力檢定證明影本（日本學校可以《日語能力評估表》替代）、7. 優秀表現證明（非必繳）。",
        "study-plan": "撰寫國立屏東大學選送學生赴境外大學交換、跨國雙學位制（英國密德薩斯大學 3+1／1+1、美國北阿拉巴馬大學 3+1／2+2／1+1、美國西來大學 2+2／1+1、捷克赫拉德茨克拉洛韋大學／茲林托馬斯巴塔大學 1+1、泰國宋卡王子大學 2+2、泰國國王科技大學 1+1）及教育部學海飛颺／惜珠獎助學金必繳之《表單三：中文自傳及讀書計畫》（各 1,000 字以內）。請具體說明申請動機、個人學經歷背景、於志願姊妹校預計修讀之課程規劃（每學期至少修習相當於屏大 2 門課或 4 學分，學海獎助生至少 6 學分），以及返國後之學分採認與職涯發展目標。",
        "course-preapproval": "辦理赴境外合作大學修讀交換課程或跨國雙學位制之選課預審與教務核備（依《國立屏東大學學生出國期間有關學業及學籍處理要點》及《與境外大學辦理雙聯學位制實施辦法》，出國期間須於屏東大學完成註冊並繳交全額學雜費以保留學籍；每學期至少修習相當於屏大 2 門科目或 4 學分，學海飛颺／惜珠受獎生至少 6 學分）。",
        "predeparture-notice": "經系所初審與國際事務處甄審委員會複審錄取公告後，須於 1 週內繳交《錄取資格確認書》及交換保證金新臺幣 3,000 元，配合國際合作組完成姊妹校線上提名、入學申請（如日本 COE、歐美 I-20／CAS 等），並於出國前辦妥屏東大學註冊、護照簽證、役男出境及海外醫療與意外保險。",
        "return-report": "境外交換或雙學位研修期滿返國後 2 週至 1 個月內，須依《國立屏東大學選送優秀學生出國研修實施要點》及《海外研習助學金補助要點》規定，向國際事務處提交《出國研修心得報告》電子檔（約 1,500–2,000 字，含國外研修與生活照片至少 4 張）、國外姊妹校正式成績單、護照出入境紀錄及登機證正本，並配合出席出國交換學生說明會分享經驗，始得辦理保證金 3,000 元退還與獎助學金核銷。",
        "credit-transfer": "境外交換或雙學位研修期滿返國後，持境外合作大學核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《國立屏東大學學生出國期間有關學業及學籍處理要點》向所屬學系（所）及教務處申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立屏東大學").replace("長庚", "屏大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立屏東大學規定：一般境外交換與校內海外研習助學金須歷年學業總平均達 70 分（GPA 2.5）以上或班排名前 50%、操行平均 80 分以上；教育部學海飛颺須班排名前 30%（或 GPA 3.0）；跨國雙學位依姊妹校要求（GPA 2.5–3.0）。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語組：TOEIC 多益測驗（校內 CEFR B1 門檻 550+、波蘭格但斯克大學／日本東北大學／捷克托馬斯巴塔大學 B2 門檻 785+）",
                "英語組：IELTS 雅思（校內 CEFR B1 門檻 4.0+、美國北阿拉巴馬雙聯 5.5+、英國密德薩斯雙聯／澳洲西雪梨大學 6.0–6.5+）",
                "英語組：TOEFL iBT / ITP（校內 iBT 42+ / ITP 460+、美國北阿拉巴馬／西來雙聯 iBT 61–69+、密德薩斯雙聯 iBT 72–79+）",
                "日語組：JLPT 日語能力試驗（東北大學 N1；姬路獨協／兵庫教育／聖泉／神戶學院／敬愛／梅光學院 N2；愛知教育／弘前／長崎／近畿／別府 N3；札幌國際／高崎經濟 N4；名櫻 N5；或教師簽章日語能力評估表）",
                "韓語組：TOPIK 韓國語文能力測驗（東國／京畿／大邱／首爾市立／世宗／釜山外大等 TOPIK 2–3 級，英語授課可採 TOEIC 550+）",
                "大陸及華語組：北京師範、華東師範、武漢大學、廈門大學、山東大學等 48 所大陸及香港姊妹校（中文授課免附外語檢定）",
            ]
            field["help_text"] = "依國立屏東大學國際事務處選送學生赴境外大學研修簡章填報 2 年內有效之語言能力檢定證明（日本姊妹校若無 JLPT 可檢附教師評核之日語能力評估表）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://ccd.nptu.edu.tw/p/406-1091-190211,r2961.php?Lang=zh-tw",
        source_checked_at=NPTU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立屏東大學選送學生赴境外大學研修申請表件（表單一至表單四：申請表、保證書、中文自傳及讀書計畫、推薦信）" if template.id == "exchange-application-data" else ("表單三：中文自傳及讀書計畫（各 1,000 字以內）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://ccd.nptu.edu.tw/var/file/91/1091/img/1500/576898976.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "保證人（家長或監護人）親筆簽名蓋章", "指導教授或導師及系所主管簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經錄取公告後 1 週內繳交錄取資格確認書與保證金 3,000 元，配合國際合作組完成姊妹校提名與簽證申請，並完成屏大註冊", "return-report": "返國後 2 週至 1 個月內繳交出國研修心得報告（含照片）與正式成績單，並配合說明會經驗分享以辦理保證金退還與獎助核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分採認與抵免"}.get(template.id, "於校內收件截止前備齊表單一至表單四、歷年成績單（含排名）及語檢證明送交系所初審，核章後送國際事務處國際合作組（屏商校區行政大樓 3 樓）並上傳 PDF 電子檔"),
        version="115準備工具-2026-11-05.1",
        destinations=["國立屏東大學國際事務處國際合作組（900391 屏東市民生路 4-18 號 屏商校區行政大樓 3 樓）"],
        conditional_note="此為個人準備工具；國立屏東大學出國交換甄選每年分兩梯次（春季班約 9–10 月初、秋季班約 2–3 月中旬）收件，紙本須經系所及學院核章並同步填寫 Google 表單上傳合併 PDF 檔。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _npu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立澎湖科技大學（研究發展處國際事務中心，澎湖縣馬公市六合路 300 號 行政大樓，電話 06-9264115 分機 1632）《辦理選送學生赴境外大學交流甄選要點》、《辦理選送學生出國研修獎助學金要點（教育部學海飛颺／學海惜珠／學海築夢）》及《與國外大學校院辦理跨國雙學位制實施辦法》應繳申請表件：1. 選送學生赴境外大學研修申請表、2. 歷年中英文成績單正本（含歷年學業總平均、班級排名百分比及操行成績；須修業滿一學期以上且無小過以上處分，學海飛颺及校內獎助須班排名前 50% 或 GPA 2.75／75 分以上）、3. 有效外語能力檢定證明影本（英語組 TOEIC 500–650 / TOEFL iBT 61–68 / IELTS 5.0–6.0；日語組 JLPT N3–N2；大陸姊妹校免附語檢）、4. 出國研修讀書計畫與自傳（1,000–5,000 字，含擬選修課程與預期成效）、5. 家長（監護人）同意書、6. 教師推薦函及學海惜珠低收／中低收入戶證明。",
        "study-plan": "撰寫國立澎湖科技大學選送學生赴境外大學交換、跨國雙聯學位（美國匹茲堡州立大學 PSU 2+2 雙學士、越南孫德勝大學 TDTU 觀光休閒系與航運管理系雙聯學士、泰國湄州大學 MJU 雙聯學位）及教育部學海飛颺／惜珠獎助必繳之《出國研修讀書計畫與自傳》（依學海簡章規定 1,000 至 5,000 字）。請具體說明申請動機、個人學經歷背景、於志願姊妹校擬修習之專業或語言課程規劃（交換生每學期至少應選修 2 門或 6 學分以上課程），以及返國後之學分採認與職涯發展目標。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《國立澎湖科技大學學生出境期間有關學業及學籍處理要點》及《與國外大學校院辦理跨國雙學位制實施辦法》規定，出境期間須於澎科大辦理註冊並繳交全額學雜費以保留學籍；交換生於境外大學每學期至少應選修 2 門或 6 學分以上課程，雙聯學士班在兩校修業時間合計至少須滿 32 個月、碩士班至少 12 個月，且於兩校修習學分數各須達畢業應修總學分數三分之一以上）。",
        "predeparture-notice": "經所屬系（所、院）初審推薦及研究發展處國際事務中心／國際學術交流審議委員會複審錄取公告後，須於規定期限內繳交《錄取資格確認書》、《家長同意書》及《切結書／行政契約書》，配合國際事務中心向境外姊妹校完成提名與入學申請，並於出國前辦妥澎科大註冊、選課、護照簽證、役男出境及海外醫療與意外保險。",
        "return-report": "境外交換、雙聯研修或學海築夢海外實習期滿返國後，須依《辦理選送學生赴境外大學交流甄選要點》及《辦理選送學生出國研修獎助學金要點》規定，於返國後兩週（14 日）至一個月內向研究發展處國際事務中心提交《出國研修／實習心得報告》（2,000 字以上並附研修與生活照片 4 張以上，並上傳至教育部學海計畫資訊網）、境外姊妹校正式成績單、護照出入境紀錄及登機證正本，始得辦理結案與獎助學金尾款核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，持境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《國立澎湖科技大學學生出境期間有關學業及學籍處理要點》及《學生抵免學分辦法》向所屬學系（所）及教務處申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立澎湖科技大學").replace("長庚", "澎科大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立澎湖科技大學規定：申請赴境外大學交換須於本校就讀滿一學期以上且無小過以上處分；申請教育部《學海飛颺／惜珠》或校內出國研修獎助學金者，歷年學業總平均須達班排名前 50%（或 GPA 2.75／百分制 75 分以上）且操行成績達 80 分以上。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語組：TOEIC 多益測驗（馬來西亞拉曼大學／沙巴大學、越南孫德勝大學／峴港大學、泰國湄州大學、菲律賓甲米地州大等 500–550+；瑞士 BHMS 及學海計畫建議 550–650+）",
                "英語組：TOEFL iBT / ITP（美國匹茲堡州立大學 PSU 2+2 雙學士 iBT 59–68+ / ITP 520+；歐美交換 iBT 61+）",
                "英語組：IELTS 雅思（瑞士 BHMS 5.0–5.5+、美國匹茲堡州立大學 PSU 雙聯 5.5–6.0+、歐美及東南亞全英授課 5.0–6.0+）",
                "日語組：JLPT 日語能力試驗（日本國立琉球大學、公立鳥取環境大學、日本文理大學、岡山商科大學、鈴鹿醫療科學大學、沖繩大學等要求 N2 或 N3 以上）",
                "大陸交換組：上海海洋大學、大連海洋大學、中國海洋大學、廈門理工學院、泉州師範學院等 15 所大陸合作高校（中文授課免附外語檢定）",
            ]
            field["help_text"] = "依國立澎湖科技大學研究發展處國際事務中心《選送學生赴境外大學交流甄選要點》及教育部學海系列計畫簡章填報有效之語言能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://www.npu.edu.tw/content/index.aspx?Parser=1,6,174,163",
        source_checked_at=NPU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立澎湖科技大學選送學生赴境外大學交流申請表（含家長同意書、讀書計畫、自傳及推薦函）" if template.id == "exchange-application-data" else ("出國研修讀書計畫與自傳（1,000–5,000字）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://www.npu.edu.tw/content/index.aspx?Parser=1,6,184,163",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師及系（所）主任簽章", "學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經系院初審與國際事務中心複審錄取後繳交確認書、家長同意書與行政契約書，配合辦理姊妹校提名與簽證，並完成澎科大註冊", "return-report": "返國後 14 日至 1 個月內繳交 2,000 字以上出國研修心得報告（含照片）與正式成績單辦理結案與獎助核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分抵免"}.get(template.id, "於校內收件截止前備齊申請表、歷年成績單、語檢證明、讀書計畫與自傳、推薦函及家長同意書送交研究發展處國際事務中心（行政大樓）"),
        version="115準備工具-2026-11-04.1",
        destinations=["國立澎湖科技大學研究發展處國際事務中心（880011 澎湖縣馬公市六合路 300 號 行政大樓）"],
        conditional_note="此為個人準備工具；國立澎湖科技大學赴境外大學交換、跨國雙聯學位及教育部學海系列計畫由所屬系（所、院）初審推薦後送研究發展處國際事務中心複審，出境期間須辦理本校註冊保留學籍且每學期至少選修 2 門或 6 學分以上課程。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ntunhs_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺北護理健康大學（國際及兩岸教育中心 ICSED，臺北市北投區明德路 365 號 親仁樓 B118 室，電話 02-2822-7101 分機 2731～2736）《學生出國研修、跨國雙學位制與教育部學海飛颺／惜珠／築夢校內甄選簡章》應繳申請表件：1. 學生出國研修／跨國雙學位申請表（含導師與系所主管初審推薦簽章）、2. 歷年中英文成績單正本（含歷年學業總平均、GPA 與班級排名百分比；學海飛颺／惜珠須前一學期或歷年平均 75 分以上或班排前 40%，操行 80 分以上）、3. 有效外語能力檢定證明影本（澳洲 UQ／QUT／Deakin、英國 UWE Bristol、美國 Auburn 雙聯 IELTS 6.0–7.0 或 TOEFL iBT 79–100；學海飛颺／惜珠 CEFR B1：TOEIC 550 / IELTS 4.5 / TOEFL iBT 42；日本交換建議 JLPT N2–N3）、4. 中、英文出國研修／實習計畫書、5. 中、英文自傳及履歷表（CV）、6. 教師推薦信、7. 家長（監護人）同意書。",
        "study-plan": "撰寫國立臺北護理健康大學出國交換研修、跨國雙聯學位（澳洲昆士蘭大學 UQ、昆士蘭科技大學 QUT、迪肯大學 Deakin、威廉安格力斯學院 William Angliss Institute、英國西英格蘭大學 UWE Bristol、美國奧本大學 Auburn University 共 6 校 9 項學碩博雙聯學制）及教育部學海飛颺／惜珠／築夢計畫必繳之《中、英文研修／實習計畫書及自傳》。請具體說明申請動機、個人護理健康或管理專業背景、擬於海外姊妹校修習之專業課程或醫療機構臨床見實習規劃，以及返國後之學分抵免與職涯發展目標。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程、海外醫療照護專業實習或跨國雙聯學位之選課預審與《學生出境修習學分採認對照規劃》：依《國立臺北護理健康大學選送學生出國研修及實習辦法》、《與國外大學校院辦理跨國雙學位制實施辦法》及《學生抵免學分辦法》，整理擬修習之海外課程名稱、學分數與課程大綱（Syllabus），會請所屬系（所、學位學程）及教務處確認返國學分抵免對應。",
        "predeparture-notice": "經系所初審與校級國際學術合作交流委員會書面暨面試錄取公告後，須依限繳交錄取確認書、家長同意書與行政契約書，配合國際及兩岸教育中心向海外姊妹校完成提名與入學／簽證申請（如澳洲 CoE、英國 CAS、美國 I-20、日本 COE），並於出國前完成國北護當學期註冊繳費、選課、護照簽證、役男出境及海外醫療與意外保險，且出席行前說明會。",
        "return-report": "境外交換、雙聯學位或海外醫療照護實習期滿返國後 2 週至 1 個月內，須依《國立臺北護理健康大學選送學生出國研修及實習辦法》、《強化學生國際移動力補助要點》及教育部學海系列計畫規定，向國際及兩岸教育中心提交《出國研修／實習成果報告書》（約 1,500–3,000 字，含研修或臨床見實習照片）、國外姊妹校正式成績單或修業證明、護照出入境紀錄及電子機票／登機證正本，並出席國際化成果發表暨經驗分享會始得辦理結案與獎助學金核銷。",
        "credit-transfer": "境外交換、雙聯學位或海外實習期滿返國後，持國外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《國立臺北護理健康大學學生抵免學分辦法》與《與國外大學校院辦理跨國雙學位制實施辦法》向所屬系（所、學位學程）及教務處註冊組申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺北護理健康大學").replace("長庚", "國北護")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立臺北護理健康大學規定：申請人須為本校在學滿一學期以上之正式學籍學生（不含在職專班），操行成績達 80 分以上；申請教育部《學海飛颺／惜珠》須前一學期或歷年學業平均達 75 分（GPA 3.0）以上或班排前 40%；申請澳洲 UQ／QUT／Deakin、英國 UWE Bristol、美國 Auburn 雙聯學位須符合各雙聯協議之 GPA 與專業科目門檻。"
        if field["id"] == "language_test":
            field["options"] = [
                "IELTS 雅思學術組（澳洲昆士蘭大學 UQ／昆士蘭科技大學 QUT／迪肯大學 Deakin 護理雙聯 7.0［單科 7.0］；英國西英格蘭大學 UWE Bristol 雙聯 6.0–6.5；威廉安格力斯學院 5.5–6.0；學海飛颺／惜珠 4.5+）",
                "TOEFL iBT 托福網路測驗（美國奧本大學 Auburn 雙聯 79+；澳洲／英國護理雙聯 94–100；一般交換 61–79；學海飛颺／惜珠 42+）",
                "TOEIC 多益測驗（教育部學海飛颺／惜珠及強化學生國際移動力補助 CEFR B1 基準 550 分以上；亞洲姊妹校交換與海外實習 550–785 分）",
                "JLPT 日語能力試驗（日本大阪大學、東北大學、鹿兒島大學、新潟大學、聖路加國際大學、東京有明醫療大學、札幌保健醫療大學等交換與實習建議 N2–N3）",
                "TOPIK 韓國語文能力測驗（韓國首爾女子看護大學、誠信女子大學、慶熙大學、延世大學、高麗大學等交換與研修建議 TOPIK 2–3 級或英語檢定）",
                "中國大陸、港澳及華語區姊妹校交換與醫療專業見實習（北京中醫藥大學、上海中醫藥大學、南京醫科大學、香港大學、澳門理工大學等中文授課免附外語檢定）",
            ]
            field["help_text"] = "依國立臺北護理健康大學國際及兩岸教育中心《選送學生出國研修及實習辦法》、跨國雙聯學位協議及教育部學海系列計畫簡章填報有效語言能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://icsed-rnd.ntunhs.edu.tw/p/412-1035-2523.php?Lang=zh-tw",
        source_checked_at=NTUNHS_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立臺北護理健康大學學生出國研修／跨國雙學位申請表（含家長同意書、研修計畫書、自傳及推薦信）" if template.id == "exchange-application-data" else ("中、英文出國研修／實習計畫書及自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://icsed-rnd.ntunhs.edu.tw/var/file/35/1035/img/639/469092837.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽章", "導師及系（所、學位學程）主管簽章", "學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所、學位學程）辦公室及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經甄選錄取後繳交確認書、家長同意書與行政契約書，配合國際及兩岸教育中心向姊妹校完成提名與簽證申請，並完成國北護註冊與行前說明會", "return-report": "返國後 14 日至 1 個月內繳交約 1,500–3,000 字出國研修／實習成果報告書（含照片）、成績單與出入境／登機證單據並出席經驗分享會辦理核銷", "credit-transfer": "返國後持姊妹校正式成績單正本、修業證明與課程大綱向系所及教務處註冊組申請境外學分抵免"}.get(template.id, "於校內甄選收件截止前備齊申請表、歷年成績單（含排名）、外語檢定證明、中英文研修計畫書、自傳及家長同意書送交國際及兩岸教育中心（親仁樓 B118）"),
        version="115準備工具-2026-11-06.1",
        destinations=["國立臺北護理健康大學研究發展處國際及兩岸教育中心（112303 臺北市北投區明德路 365 號 親仁樓 B118 室）"],
        conditional_note="此為個人準備工具；國北護出國交換、跨國雙聯學位、海外專業實習及教育部學海系列計畫由各系所初審後送交國際及兩岸教育中心辦理複審與面試。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _nttu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理國立臺東大學（研究發展處國際事務中心 COIA，臺東市大學路二段 369 號 行政服務大樓二樓，電話 089-517492～517497）《辦理學生申請出國進修或交換作業要點》及當期交換生甄選簡章應繳資料（均一式 3 份）：1. 國立臺東大學學生申請出國進修交換申請表（須經系所主任、院長簽核）、2. 家長或監護人同意書、3. 出國進修交換計畫書（含個人自傳、讀書修課計畫、預期成果）、4. 中文歷年學業成績單正本、5. 歷年學業成績名次證明（班排名證明；同時申請《學生出國進修獎助學金》或《學海飛颺／惜珠》者，學士班各學期平均須達全班前 50% 或學海總平均 80 分以上，碩博須系所推薦）、6. 語言能力相關證明或檢定成績單（英語區 CEFR B1／B2、日本 JLPT N1–N4、韓國 TOPIK 2–3 級；大陸姊妹校免附但可列加分佐證）、7. 其他有利審查文件（社團幹部、志工、競賽或作品集）。",
        "study-plan": "撰寫國立臺東大學出國進修交換、跨國雙聯學位（日本仙台大學 2.5+2 雙學士、日本琵琶湖成蹊體育運動大學 1.5+2+1 雙學士、美國北德州大學 UNT 3+2 學碩雙聯）及《學生出國進修獎助學金》／教育部《學海飛颺／惜珠》必繳之《出國進修交換計畫書》（含一、個人自傳、二、讀書修課計畫、三、預期成果，一式 3 份）。請具體說明申請動機、擬於志願姊妹校修習之專業與語言課程規劃（依規定每學期至少修習 1 門 2 學分以上專業課程且及格），以及返國後學分抵免與生涯規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位（日本仙台大學 2.5+2、日本琵琶湖成蹊體育運動大學 1.5+2+1、美國北德州大學 UNT 3+2）之選課預審與教務核備（依《國立臺東大學與境外大學校院辦理雙聯學制實施辦法》與《學生出國期間有關學業及學籍處理要點》規定，出國交換期間仍須於臺東大學辦理註冊並繳交全額學雜費以保留學籍；申請獎助學金者每學期至少須修習 1 門 2 學分以上專業課程且成績及格）。",
        "predeparture-notice": "經研究發展處國際事務中心第一階段書面審查（50%）與第二階段面試（50%）錄取公告後，須依限完成錄取報到確認、配合國際事務中心辦理姊妹校提名與入學申請（如日本 COE、韓國標準入學許可書、捷克／奧地利／西班牙簽證文件、大陸入學通知書與台胞證）、辦妥臺東大學註冊選課、役男出境核准及海外醫療與意外保險。",
        "return-report": "境外交換、雙聯研修或學海築夢海外實習期滿返國後，須依《國立臺東大學學生出國進修獎助學金要點》第 8 點及教育部《學海計畫》規定，於返國後 1 個月內（學海計畫為結束後 2 週內）向研究發展處國際事務中心繳交 2,000 字以上之《出國進修／交換／實習心得報告》（含活動照片至少 4 張）、國外成績單、護照出入境紀錄及機票登機證正本，並參與國際事務中心舉辦之出國交換經驗分享會，始得完成結案與獎助學金尾款（30%）核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，持境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《國立臺東大學辦理學生抵免學分實施要點》及《國外大學成績轉換要點》向所屬學系（所）及教務處註冊組申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "國立臺東大學").replace("長庚", "東大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "國立臺東大學規定：報名出國交換或雙聯須檢附中文歷年學業成績單正本及歷年學業成績名次證明（班排名證明）各 3 份；甄選採書面審查 50%＋面試 50%。若同時申請校內《學生出國進修獎助學金》（最高 30 萬元）或教育部《學海飛颺／學海惜珠》，學士班各學期平均成績須達全班前 50%（含）以上（或學海總平均 80 分以上），碩博士班須由系所推薦。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語檢定 CEFR B1（出國進修獎助學金學士班基準：TOEIC 550 / TOEFL iBT 42 / TOEFL ITP 460 / IELTS 4.0 / GEPT 中級複試）",
                "英語檢定 CEFR B2（出國進修獎助學金碩博班及歐美英語授課姊妹校基準：TOEIC 785 / TOEFL iBT 72 / IELTS 5.5 / GEPT 中高級）",
                "日語檢定 JLPT（日本新潟大學人文／雙葉／志學館 N1；信州／弘前／名城／鳴門教育／新潟教育／上越教育／目白／仙台雙聯／琵琶湖雙聯 N2；金城／北洋 N3；久留米 N4）",
                "韓語檢定 TOPIK（韓國晉州教育大學、誠信女子大學、中央大學、世宗大學、江南大學、建陽大學建議 TOPIK 2–3 級或選修英語授課課程）",
                "大陸地區姊妹校交換（北京師範、東北師範、西南大學、中央民族、華中師範、華東師範、山東師範等 21 校中文授課免附外語檢定）",
            ]
            field["help_text"] = "依《國立臺東大學辦理學生申請出國進修或交換作業要點》、《學生出國進修獎助學金要點》及當期交換生甄選簡章填報有效語言能力證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://rd.nttu.edu.tw/p/412-1007-9902.php?Lang=zh-tw",
        source_checked_at=NTTU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="國立臺東大學學生申請出國進修交換申請表（含家長同意書、出國進修交換計畫書及獎助學金申請表）" if template.id == "exchange-application-data" else ("國立臺東大學學生出國進修交換計畫書（含自傳、讀書修課計畫、預期成果）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://rd.nttu.edu.tw/var/file/7/1007/img/1704/339798359.docx" if template.id != "study-plan" else "https://rd.nttu.edu.tw/var/file/7/1007/img/1704/488363506.docx",
        default_copies=3 if template.id in {"exchange-application-data", "study-plan"} else 1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師／指導教授、系（所）主任及院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經書審（50%）與面試（50%）錄取後完成確認、配合國際事務中心辦理姊妹校提名與簽證，並完成臺東大學註冊", "return-report": "返國後 1 個月內繳交 2,000 字以上出國交換／實習心得報告（含照片至少 4 張）並出席經驗分享會辦理獎助學金尾款核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分抵免"}.get(template.id, "於校內收件截止前備齊申請表、家長同意書、出國進修交換計畫書、中文歷年成績單、班排名證明及語檢證明各一式 3 份送交研究發展處國際事務中心"),
        version="115-2準備工具-2026-11-06.1",
        destinations=["國立臺東大學研究發展處國際事務中心（95092 臺東縣臺東市大學路二段 369 號 行政服務大樓二樓）"],
        conditional_note="此為個人準備工具；國立臺東大學出國交換與雙聯學位每年分兩梯次（春季班於前一年 9–10 月、秋季班於當年度 2–3 月）收件，採書面審查（50%）與面試（50%），報名表件須繳交一式 3 份。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _asia_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理亞洲大學國際事務處（OIA，臺中市霧峰區柳豐路 500 號 行政大樓 L105，電話 04-2332-3456 分機 6271～6279）《亞洲大學學生出國交換生實施辦法》及當期《出國交換學生申請簡章》應繳資料：1. 亞洲大學出國交換學生申請表（須經導師、系所主任及院長簽核）、2. 家長或監護人同意書、3. 中／英文出國讀書計畫書（含申請動機、海外修課規劃、返國學分抵免與生涯規劃）、4. 中／英文自傳（含個人學經歷與國際交流準備）、5. 歷年中英文學業成績單正本（含 GPA 與全系名次百分比證明；學業總平均須達 75 分以上或名列全系前 50%，操行 80 分以上）、6. 有效外語能力檢定證明影本（TOEFL iBT / IELTS / TOEIC / Duolingo / JLPT / TOPIK）、7. 教師推薦信與其他有利審查資料（可同時申請《亞大 318 國際交流亮點計畫》、《雙聯學位獎助學金》或教育部《學海飛颺／惜珠》）。",
        "study-plan": "撰寫亞洲大學出國交換、跨國雙聯學位（加拿大維多利亞大學 UVic 3+1+1、美國北伊利諾大學 NIU 雙聯、瑞士 BHMS 雙聯、法國蒙彼利埃商學院 MBS 雙聯、英國西蘇格蘭大學 UWS 雙聯、印尼 Airlangga 雙聯、馬來西亞拉曼大學 UTAR 等）及《亞大 318 國際交流亮點計畫》／教育部《學海飛颺／惜珠》必繳之《出國讀書計畫書與自傳》。請具體說明申請動機、擬於志願姊妹校修習之專業領域課程、語言能力準備，以及返國後學分抵免與職涯規劃。",
        "course-preapproval": "辦理赴國外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《亞洲大學學生出國期間有關學業及學籍處理要點》與《與國外大學辦理雙聯學制實施辦法》規定，出國交換及雙聯期間仍須於亞洲大學辦理註冊並保留學籍；學士班交換生每學期至少修讀 2 門或 6 學分專業課程，雙聯學位生於兩校修業時間須達學士班累計 32 個月、碩士班 12 個月、博士班 24 個月以上）。",
        "predeparture-notice": "經國際事務處書面審查與口試甄選錄取公告後，須依限繳交錄取確認書與家長同意書、配合國際事務處完成國外姊妹校線上提名與入學申請（Fact Sheet 指定文件、財力證明、健康檢查、護照影本）、辦妥亞洲大學出國選課與在學註冊、簽證、機票及海外醫療與意外保險。",
        "return-report": "國外交換、雙聯研修或學海築夢海外實習期滿返國後，須依《亞洲大學學生出國交換生實施辦法》、《亞洲大學 318 國際交流亮點計畫補助要點》及教育部《學海計畫》規定，於返國後 2 週至 1 個月內向國際事務處繳交 1,500–2,000 字以上之《出國交換／研修心得報告書》（含研修與生活照片至少 4 張）、國外姊妹校正式成績單、護照出入境章影本及電子機票登機證正本，並配合參加國際事務處舉辦之成果發表或經驗分享會，始得完成結案與獎助學金核銷。",
        "credit-transfer": "國外交換或雙聯研修期滿返國後，持國外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《亞洲大學學生抵免學分要點》及《學生出國期間有關學業及學籍處理要點》向所屬學系（所）及教務處註冊與課務組申請國外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "亞洲大學").replace("長庚", "亞大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "亞洲大學規定：申請出國交換生須在校學業成績總平均達 75 分（含）以上，或名列全系（所）前 50%，且操行成績達 80 分以上；若同時申請教育部《學海惜珠》，歷年成績須達全班前 40%。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語檢定 CEFR B2（多數歐美亞英語授課盟校與學海飛颺主流基準：TOEFL iBT 72–80 / IELTS 5.5–6.0 / TOEIC 785 / Duolingo 105）",
                "英語檢定高階（加拿大維多利亞大學 UVic 3+1+1、法國 MBS 商學院、韓國成均館大學 SKKU 等：TOEFL iBT 80–90 / IELTS 6.0–6.5）",
                "英語檢定 CEFR B1（東南亞姊妹校及亞大 318 計畫基本門檻：TOEIC 550 / TOEFL iBT 42–60 / IELTS 4.5–5.0）",
                "日語檢定 JLPT（日本近畿大學、關西國際大學、京都先端科學大學 N2；亞細亞大學、長崎外國語大學、東亞大學、穴吹學園 N3；帝京大學 N4）",
                "韓語檢定 TOPIK（韓國慶熙大學 TOPIK 3 級；成均館大學、韓國外國語大學、釜山外國語大學、大邱大學 TOPIK 2–3 級或英語檢定）",
            ]
            field["help_text"] = "依《亞洲大學學生出國交換生實施辦法》、當期《出國交換學校一覽表（Fact Sheet）》及《學海計畫助學金審查要點》填報有效外語檢定成績。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.asia.edu.tw/p/412-1008-258.php?Lang=zh-tw",
        source_checked_at=ASIA_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="亞洲大學出國交換學生申請表件（含申請表、家長同意書、讀書計畫與 318／學海獎助申請表）" if template.id == "exchange-application-data" else ("亞洲大學出國交換／318 亮點計畫讀書計畫書" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.asia.edu.tw/var/file/8/1008/img/680/351475617.zip" if template.id != "study-plan" else "https://oia.asia.edu.tw/var/file/8/1008/img/693/585720604.docx",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師／指導教授、系（所）主任及院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經國際事務處甄選錄取後完成確認、配合辦理國外姊妹校提名與簽證，並完成亞洲大學在學註冊", "return-report": "返國後 2 週至 1 個月內繳交 1,500–2,000 字以上出國交換／研修心得報告（含照片至少 4 張）並配合經驗分享辦理獎助學金核銷", "credit-transfer": "返國後持國外姊妹校正式成績單正本與課程大綱向系所及教務處註冊與課務組申請學分抵免"}.get(template.id, "於校內收件截止前備齊交換生申請表、家長同意書、讀書計畫、自傳、歷年中英文成績單（含系排名）及外語檢定證明送交國際事務處（行政大樓 L105）"),
        version="115-2準備工具-2026-11-08.1",
        destinations=["亞洲大學國際事務處（41354 臺中市霧峰區柳豐路 500 號 行政大樓 L105）"],
        conditional_note="此為個人準備工具；亞洲大學出國交換每學期定期開放申請（春季班於前一年 9–10 月、秋季班於當年度 2 月截止），申請人須修滿一學期且學業總平均達 75 分以上或全系前 50%。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _ttu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理大同大學（研究發展處國際暨兩岸事務組 OIA，104 臺北市中山區中山北路三段 40 號，電話 02-2182-2928 轉 7546／7548）《大同大學學生申請出國進修辦法》及當期《交換生申請及審查表》應繳資料（每梯次最多選填 2 所志願學校，先送系所初審後轉交國際暨兩岸事務組複審）：1. 大同大學交換生申請及審查表（含讀書計畫，須經導師／指導教授及系所主任簽核）、2. 大同大學交換生家長同意書、3. 中、英文歷年學業成績單正本（含歷年 GPA 及排名，歷年學業總平均須達 GPA 3.0／約 75 分以上，英國布魯內爾雙聯須 70 分以上）、4. 有效外語能力檢定證明影本（英語組 TOEIC 500–800／TOEFL iBT 68–80／IELTS 5.5–6.5、日語組 JLPT N1–N4、韓語組 TOPIK 2–3 級、德語組 B1–B2；大陸姊妹校免附外語檢定）、5. 其他有利審查文件（雙聯學位另檢附雙聯申請文件與作品集）。",
        "study-plan": "撰寫大同大學出國進修交換、跨國雙聯學位（美國密西根大學迪爾伯恩分校 UM-Dearborn 3+2／4+1、德國康斯坦茨應用科技大學 HTWG Konstanz 雙聯碩士、英國布魯內爾大學 Brunel 4+1／1+1 雙聯碩士、日本宇都宮大學 1+1、日本千葉大學、京都工藝纖維大學、信州大學、山形大學、韓國仁川大學 2+2）及《林挺生校長世界公民獎學金》／教育部《學海飛颺／惜珠》必繳之《中、外文讀書計畫（含修課規劃及出國動機）》（占校內量化審查總分 20%，在校成績 40%＋語文能力 40%＋讀書計畫 20%，總分達 70 分以上始得推薦）。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《大同大學學生申請出國進修辦法》與《與境外大學辦理雙聯學位制實施辦法》規定，出國進修交換期間仍須於大同大學辦理註冊並繳交全額學雜費以保留學籍；雙聯學位生須符合兩校學分規定始得分別獲頒學位）。",
        "predeparture-notice": "經系所初審及國際暨兩岸事務組量化審查（總分 70 分以上）錄取公告後，須依限完成錄取確認、配合國際暨兩岸事務組辦理姊妹校線上提名與入學申請（如日本在留資格認定證明書 COE、韓國入學許可、歐美 I-20／CAS／簽證文件、大陸入學通知書與台胞證）、辦妥大同大學註冊選課、役男出境核准及海外醫療與意外保險。",
        "return-report": "境外交換、雙聯研修或學海築夢海外實習期滿返國後，須依《大同大學學生申請出國進修辦法》及《選送優秀學生出國研修獎助學金辦法》規定，於返國後 1 個月內（教育部學海計畫為返國後 2 週內）向研究發展處國際暨兩岸事務組繳交《出國交換／雙聯研修心得報告》電子檔（含境外學習與生活照片，供刊登於《人在他鄉大同人》部落格 https://tatunguni.pixnet.net/blog）、境外姊妹校正式成績單、護照出入境紀錄及登機證正本，並配合出席經驗分享會，始得辦理結案與獎助學金核銷。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，持境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《大同大學學生申請出國進修辦法》及教務處學分抵免規定，向所屬學系（所）及教務處註冊組申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "大同大學").replace("長庚", "大同")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "大同大學規定：報名出國交換或雙聯須於本校就讀滿一學年以上（大二以上或碩博在學），歷年學業總平均須達 GPA 3.0（約 75 分）以上（英國布魯內爾大學雙聯須達 70 分以上）；校內甄選採量化書面審查：在校成績 40%＋語文能力 40%＋讀書計畫 20%，總分達 70 分以上始得推薦。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語檢定（歐美英語授課交換與雙聯：TOEIC 500–800 / TOEFL iBT 68–80 / TOEFL ITP 520 / IELTS 5.5–6.5）",
                "日語檢定 JLPT（日本千葉、信州、早稻田、岡山、同志社等 N1–N2；近畿、武藏野、京都精華等 N3；東京電機、芝浦工大、宇都宮等 N4 或英語授課）",
                "韓語檢定 TOPIK（韓國高麗、建國、慶熙、弘益、世宗、梨花女子、仁川雙聯等 TOPIK 2–3 級或英語授課）",
                "德語／歐語檢定（德國康斯坦茨 HTWG Konstanz、歐芬堡 Offenburg、科堡 Coburg 等德語 B1–B2 或英語 B2）",
                "大陸地區姊妹校交換（北科大、西安交大、蘭州大學、廈門大學、南京理工等 12 校中文授課免附外語檢定）",
            ]
            field["help_text"] = "依《大同大學學生申請出國進修辦法》及當期《交換生申請及審查表》填報有效語言能力證明（語文能力占審查總分 40%）。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oia.ttu.edu.tw/p/406-1071-44122,r568.php?Lang=zh-tw",
        source_checked_at=TTU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="大同大學交換生申請及審查表（含讀書計畫及家長同意書）" if template.id == "exchange-application-data" else ("大同大學交換生申請及審查表—讀書計畫欄" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oia.ttu.edu.tw/var/file/71/1071/img/1271/862997280.zip",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師／指導教授及系（所）主任簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經量化審查（總分 70 分以上）錄取後完成確認、配合國際暨兩岸事務組辦理姊妹校提名與簽證，並完成大同大學註冊", "return-report": "返國後 1 個月內繳交出國交換／雙聯研修心得報告（供刊登於《人在他鄉大同人》部落格）並配合經驗分享辦理獎助學金核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分抵免"}.get(template.id, "於校內收件截止（第一波或第二波下午 4:00）前備齊交換生申請及審查表、家長同意書、歷年成績單及語檢證明先送系所審查，再轉交研究發展處國際暨兩岸事務組"),
        version="115-2準備工具-2026-11-08.1",
        destinations=["大同大學研究發展處國際暨兩岸事務組（104 臺北市中山區中山北路三段 40 號）"],
        conditional_note="此為個人準備工具；大同大學出國交換每學期分第一波與第二波收件，每梯次最多選填 2 所志願，採量化審查（在校成績 40%＋語文能力 40%＋讀書計畫 20%，70 分及格）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _tcu_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "依慈濟大學全球事務處《出國交換學生甄選及補助辦法》與《與國外大學校院辦理跨國雙學位制實施辦法》整理校內出國交換與跨國雙／三聯學位（德墨三國聯授 TRIM 碩士、英國密德薩斯大學 3+1、美國安德魯大學 1+1 MBA、泰國瑪希敦／納黎萱博士雙聯）申請表、家長同意書、中英文歷年成績單、外語檢定證明及校內補助／教育部學海計畫基本資料欄位。",
        "study-plan": "慈濟大學出國交換、跨國雙／三聯學位及教育部《學海飛颺／惜珠／築夢》甄選要求繳交之讀書計畫與自傳（Study Plan & Autobiography），應敘明申請動機、外語能力準備、志願姊妹校擬修讀課程與學分規劃、研究計畫及返國後學分抵免與職涯目標。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙／三聯學位（德墨臺 TRIM 三聯碩士、英國密德薩斯大學 3+1 雙學士、美國安德魯斯大學 1+1 MBA 雙碩士、泰國瑪希敦／納黎萱博士雙聯）之選課預審與教務核備（出國期間須維持慈濟大學在學註冊）。",
        "predeparture-notice": "通過慈濟大學全球事務處書面審查與面試（並經國際學術交流審議委員會複審）錄取後，辦理姊妹校提名（Nomination）、簽署家長同意書與行政契約、出國役男兵役緩徵、海外醫療及意外保險與慈濟大學全額學雜費註冊檢核。",
        "return-report": "交換或雙聯研修結束返國後 1 個月內（教育部學海計畫依計畫規定），向慈濟大學全球事務處國際交流組繳交出國研修／交換心得報告電子檔（含國外修課與生活照片），並配合出席海外交流成果分享會以完成獎助學金核銷結案。",
        "credit-transfer": "境外交換或雙／三聯研修期滿返國後，持國外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《慈濟大學學生抵免學分辦法》及《與國外大學校院辦理跨國雙學位制實施辦法》向所屬學系（所）及教務處註冊組申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "慈濟大學").replace("長庚", "慈大")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "慈濟大學規定：申請出國交換或跨國雙／三聯學位須為本校在學學生（修滿至少一學期以上），檢附中英文歷年學業成績單正本及排名證明；若同時申請教育部《學海飛颺／學海惜珠》或校內《出國交換學生甄選及補助辦法》獎助學金，建議學業總平均達 GPA 3.0（或百分制 75–80 分、班排名前 50%）以上。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語檢定 CEFR B1（慈大校定外語基準：TOEIC 550 / TOEFL iBT 42 / TOEFL ITP 460 / IELTS 4.0 / GEPT 中級）",
                "英語檢定 CEFR B2（歐美雙／三聯學位及學海飛颺基準：IELTS 6.0 / TOEFL iBT 72–79 / TOEIC 785）",
                "日語檢定 JLPT N2–N3（日本佛教大學、天理大學、尚絅大學、愛知學院、淑德、聖隸基督教、新潟、神戶學院等交換）",
                "韓語檢定 TOPIK 2–4 級或英語授課（韓國淑明女子大學、翰林大學、大邱韓醫大學、高神大學、信韓大學等交換）",
                "大陸地區姊妹校交換（北京大學、復旦大學、上海交大、南京大學、浙江大學、蘭州大學等 24 校中文授課免附外語檢定）",
            ]
            field["help_text"] = "依《慈濟大學出國交換學生甄選及補助辦法》、《與國外大學校院辦理跨國雙學位制實施辦法》及教務處 CEFR B1 英外語能力檢定標準對照表填報有效語言能力證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://oga.tcu.edu.tw/outbound-exchange-student-program/",
        source_checked_at=TCU_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="慈濟大學出國交換學生／跨國雙聯學位甄選申請表（含家長同意書、教授推薦函及獎助學金申請表）" if template.id == "exchange-application-data" else ("慈濟大學出國交換／跨國雙聯讀書計畫與自傳（Study Plan & Autobiography）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://oga.tcu.edu.tw/downloads/",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師／指導教授、系（所）主任及院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經全球事務處書審與面試錄取後完成確認、配合辦理姊妹校提名與簽證，並完成慈濟大學在學註冊", "return-report": "返國後 1 個月內繳交出國交換／雙聯／實習心得報告（含照片）並出席海外交流成果分享會辦理獎助學金核銷", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處註冊組申請境外學分抵免"}.get(template.id, "於校內收件截止前備齊申請表、家長同意書、中英文歷年成績單、讀書計畫與自傳、推薦信及語檢證明送交全球事務處國際交流組"),
        version="115-2準備工具-2026-11-09.1",
        destinations=["慈濟大學全球事務處國際交流組（970374 花蓮市中央路三段 701 號 大愛樓 L0102）"],
        conditional_note="此為個人準備工具；慈濟大學出國交換、跨國雙／三聯學位及教育部學海系列計畫由全球事務處國際交流組辦理初審與面試，並送國際學術交流審議委員會複審。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _mcut_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理明志科技大學（國際事務處國際合作交流中心 CIAE，新北市泰山區工專路 84 號 創新大樓 1 樓，電話 02-2908-9899 分機 3008／3029）《選送學生出國進修與交流實施辦法》（表單編號 A2Q1040008）及海外姊妹校交換／雙聯學位甄選應繳資料：1. 明志科技大學學生出國進修交流申請表（表單編號 A2Q1040108，每人限申請 1 所志願學校，須經導師／指導教授、系主任及院長簽核）、2. 中英文歷年學業成績單正本（歷年學業成績總平均須達 75 分或 GPA 3.0 以上，NIU／ELISAVA／ESIEE／ALBA 雙聯專案 GPA 2.75 以上；操行成績達 80 分以上且無申誡以上處分）、3. 語言能力檢定證明（英語區 CEFR B1：TOEIC 550／TOEFL iBT 42／TOEFL ITP 460／IELTS 4.0／Duolingo 60；雙聯學位如辛辛那提大學 UC 3+2 須 TOEFL iBT 80／IELTS 6.5／Duolingo 110、北伊利諾大學 NIU 須 TOEFL iBT 79／IELTS 6.5、羅德島大學 URI 須 TOEFL iBT 79–80／IELTS 6.5；日語組 JLPT N1–N3；韓語組 TOPIK 3–4 級）、4. 中英文讀書計畫（Study Plan）、5. 中英文履歷自傳（CV／Autobiography）、6. 教授推薦信（雙聯學位必備）、7. 家長或監護人同意書及學生出國進修交流切結書（表單編號 A2Q1040208）。",
        "study-plan": "撰寫明志科技大學選送學生出國進修與交流、跨國雙聯學位（美國辛辛那提大學 UC 3+2 本碩雙聯、北伊利諾大學 NIU 3+1+1／1+1、羅德島大學 URI 3+1+1／1+1、威斯康辛大學密爾瓦基分校 UWM 1+1、澳洲墨爾本皇家理工大學 RMIT 2+2、法國 ESIEE Paris 1+1.5、西班牙 ELISAVA 1+1、奧地利上奧地利應用科技大學 FH OÖ 1+1 等 12 校）及教育部《學海飛颺／惜珠》必繳之《中英文讀書計畫（Study Plan）與履歷自傳》。請具體說明申請動機、擬於姊妹校修習之專業課程（大二升大三以「一年期交換取代全學年工讀實務實習」者須詳列上下學期各至少 6 學分、歐洲 2 ECTS 折算 1 學分之修課規劃，並配合每季繳交 1 次共 4 次工讀實習季報告）及返國後學分抵免與職涯規劃。",
        "course-preapproval": "辦理赴境外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備：依《明志科技大學選送學生出國進修與交流實施辦法》（A2Q1040008）、《與國外大學辦理雙聯學制實施辦法》（A2Q1040001）及《學生抵免學分辦法》，出國期間須於明志科技大學辦理註冊並保留學籍；大二升大三學生申請「以一年期海外交換取代大三全學年工讀實務實習（上學期 16 學分＋下學期 18 學分）」者，須事先經系上及教務處核准修課計畫（每學期至少修讀 6 學分，歐洲學分依 2 ECTS = 1 學分換算）。",
        "predeparture-notice": "經系所推薦與校級國際事務委員會書面暨面試審查錄取公告後，須於 1 週內向國際事務處繳交《明志科技大學學生出國進修交流切結書》（表單編號 A2Q1040208）及家長同意書，配合國際合作交流中心辦理姊妹校提名與入學／簽證申請（如美國 I-20、澳洲 CoE、歐洲申根學習簽證、日本 COE、韓國標準入學許可書、大陸入學通知書與台胞證），並於出國前辦妥明志註冊選課、役男出境核准及海外醫療與意外保險。",
        "return-report": "境外交換或雙聯研修期滿返國後，須依《明志科技大學選送學生出國進修與交流實施辦法》（表單編號 A2Q1040008）第 10 條規定，於返國後 1 週內向國際事務處繳交《明志科技大學學生出國進修交流心得報告》（表單編號 A2Q1040508，A4 至少 2 頁，含研修照片與授權同意）、《學分抵免暨成績轉換申請表》（表單編號 A2Q1040308）、姊妹校正式成績單、護照出入境紀錄及電子機票與登機證正本，並配合國際事務處舉辦之成果發表與經驗分享會，始得辦理校內機票／生活費獎助學金（雙聯最高 24 萬元／年＋辛辛那提大學鹿江基金會獎學金；交換最高 8 萬元／學期、16 萬元／學年）核銷結案。",
        "credit-transfer": "境外交換或雙聯研修期滿返國後，填具《明志科技大學學生出國進修交流學分抵免暨成績轉換申請表》（表單編號 A2Q1040308），檢附境外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《選送學生出國進修與交流實施辦法》及《學生抵免學分辦法》（大二升大三一年期交換取代工讀實務實習者須同時檢附 4 次工讀實習季報告，歐洲學分依 2 ECTS = 1 學分折算）向所屬系（所、學位學程）、國際事務處及教務處申請學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "明志科技大學").replace("長庚", "明志")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "明志科技大學規定：申請人須為本校具正式學籍之在學學生（大二以上或碩博班在學生），歷年學業成績總平均達 75 分（GPA 3.0）以上（NIU／ELISAVA／ESIEE／ALBA 雙聯專案 GPA 2.75 以上），操行成績達 80 分以上且無申誡以上處分；每人限填 1 所志願學校。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語檢定 CEFR B1（明志校內出國進修交流及學海飛颺基準：TOEIC 550 / TOEFL iBT 42 / TOEFL ITP 460 / IELTS 4.0 / Duolingo 60）",
                "英語檢定 CEFR B2（歐美雙聯學位基準：辛辛那提大學 UC 3+2 須 TOEFL iBT 80 / IELTS 6.5 / Duolingo 110；北伊利諾大學 NIU 及羅德島大學 URI 須 TOEFL iBT 79–80 / IELTS 6.5；RMIT 須 IELTS 6.5）",
                "日語檢定 JLPT（日本福岡工業大學、廣島大學、九州工業大學、岡山大學、近畿大學、東北大學等交換建議 JLPT N2–N3 或英語授課 B1+）",
                "韓語檢定 TOPIK（韓國檀國大學、韓밭大學、金烏工科大學、靈山大學、東명大學等交換建議 TOPIK 3 級以上或英語授課 B1+）",
                "大陸地區姊妹校交換（北京科技大學、中南大學、南京理工大學、北京化工大學、福州大學、深圳技術大學等 30 校中文授課免附外語檢定）",
            ]
            field["help_text"] = "依《明志科技大學選送學生出國進修與交流實施辦法》（A2Q1040008）第 4 條及各雙聯／交換姊妹校簡章規定填報有效語言能力檢定證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://ciae.mcut.edu.tw/p/412-1010-6306.php?Lang=zh-tw",
        source_checked_at=MCUT_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="明志科技大學學生出國進修交流申請表（表單編號 A2Q1040108）及出國進修交流切結書（表單編號 A2Q1040208）" if template.id == "exchange-application-data" else ("明志科技大學學生出國進修交流中英文讀書計畫與履歷自傳" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://ciae.mcut.edu.tw/var/file/10/1010/img/456/781020224.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或監護人親筆簽名蓋章", "導師／指導教授、系（所）主任及院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬系（所、學位學程）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經錄取公告後 1 週內繳交《學生出國進修交流切結書》（A2Q1040208）與家長同意書，配合國際事務處辦理姊妹校提名與簽證，並完成明志註冊", "return-report": "返國後 1 週內繳交《學生出國進修交流心得報告》（A2Q1040508，A4 至少 2 頁）、《學分抵免暨成績轉換申請表》（A2Q1040308）、成績單與登機證正本辦理獎助金核銷", "credit-transfer": "返國後填具《學分抵免暨成績轉換申請表》（A2Q1040308）檢附姊妹校正式成績單正本與課程大綱（大三實習替代者加附 4 次工讀季報告）向系所與教務處申請抵免"}.get(template.id, "於校內收件截止前備齊《出國進修交流申請表》（A2Q1040108，限填 1 所志願）、中英文歷年成績單、語檢證明、中英文讀書計畫與履歷自傳送交國際事務處國際合作交流中心（創新大樓 1 樓）"),
        version="115準備工具-2026-11-09.1",
        destinations=["明志科技大學國際事務處國際合作交流中心（243303 新北市泰山區工專路 84 號 創新大樓 1 樓）"],
        conditional_note="此為個人準備工具；明志科技大學出國交換與雙聯學位每人限申請 1 所志願學校，錄取後須於 1 週內繳交切結書（A2Q1040208），返國後 1 週內繳交心得報告（A2Q1040508）及學分抵免表（A2Q1040308）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _cyut_template(template: ApplicationDocumentTemplate) -> ApplicationDocumentTemplate | None:
    descriptions = {
        "exchange-application-data": "整理朝陽科技大學（國際事務處 OIA，413310 臺中市霧峰區吉峰東路 168 號 行政大樓 3 樓，電話 04-2332-3000 分機 3124／3135／3137／3138／3129／3931）《與境外大學辦理交換學生實施要點》及當期交換生與雙聯學位甄選簡章應繳資料：1. 赴國外姐妹校交換學生／跨國雙聯學位申請表（須經導師、系主任及學院院長簽章）、2. 家長同意書及切結書、3. 中英文自傳與中英文讀書計畫（Study Plan）、4. 中文及英文歷年學業成績單正本（含學業總平均 70 分以上／班排前 50% 及操行 80 分以上證明）、5. 有效外語能力檢定證明影本（歐美墨組 IELTS 5.0–5.5 / TOEFL iBT 61–72、日韓組 CEFR B2 或 JLPT N2–N3 / TOPIK 3 級、英美澳雙聯 IELTS 6.0–6.5）、6. 專任教師推薦信及優良表現佐證資料。",
        "study-plan": "撰寫朝陽科技大學出國交換、跨國雙聯學位（英國密德薩斯／德蒙福特／桑德蘭／西蘇格蘭 3+1 及 2+2、澳洲南十字星 2+2、西雪梨社工碩士 1.5+1、美國明州西南州立大學企管碩士 1+1、日本會津／岩手縣大／函館未來及德國 OTH Regensburg 資訊碩士 1+1）及教育部《學海飛颺／惜珠》必繳之中英文讀書計畫（Study Plan，約 1,000–2,000 字）。請具體說明申請動機、預計於姊妹校修習之專業科目清單（依規定每學期至少修習 2 門或 6 學分以上科目）與返國後之學涯規劃。",
        "course-preapproval": "辦理赴國外姊妹校修讀交換課程或跨國雙聯學位之選課預審與教務核備（依《朝陽科技大學與境外大學辦理交換學生實施要點》第 8 點及《辦理學生抵免學分要點》規定，交換期間仍須於朝陽科技大學辦理註冊並繳交全額學雜費以保留學籍，且在姊妹校每學期至少應修習 2 門或 6 學分以上科目）。",
        "predeparture-notice": "經國際事務處書面審查與外語口試面試錄取公告後，須依限繳交保證金新臺幣 5,000 元（返國完成心得報告無息退還）、配合國際事務處辦理姊妹校提名（Nomination）與簽證申請，並完成朝陽科技大學註冊選課、役男緩徵出境核准及海外全程醫療與意外保險。",
        "return-report": "國外交換、雙聯學位或寒暑假菲律賓拉普拉普宿霧國際大學（LCIC）英語密集研習營期滿返國後，須依《朝陽科技大學學生赴國外姐妹校交換學習補助要點》及教育部《學海計畫》規定，於返國後兩週內向國際事務處繳交《海外學習心得報告》電子檔（含活動照片，約 1,500–3,000 字）、國外正式成績單、登機證正本及電子機票收據（Ticket Receipt），始得辦理來回機票補助（亞洲上限 1.8–2 萬、歐美上限 4.5 萬、雙聯上限 5 萬）核銷並退還 NT$5,000 保證金。",
        "credit-transfer": "國外交換或雙聯研修期滿返國後，持國外姊妹校核發之正式成績單正本、修業證明與課程大綱（Syllabus），依《朝陽科技大學辦理學生抵免學分要點》向所屬學系（所）及教務處註冊組申請境外修習科目學分採認與抵免。",
    }
    if template.id not in descriptions:
        return None
    def adapt(value):
        if isinstance(value, str):
            return value.replace("長庚大學", "朝陽科技大學").replace("長庚", "朝陽")
        if isinstance(value, list):
            return [adapt(x) for x in value]
        if isinstance(value, dict):
            return {k: adapt(v) for k, v in value.items()}
        return value
    payload = adapt(template.model_dump(mode="json"))
    for field in payload["fields"]:
        if field["id"] == "class_rank_percent":
            field["help_text"] = "朝陽科技大學規定：報名出國交換或雙聯須檢附中英文歷年學業成績單正本（歷年總平均達 70 分／GPA 2.7 以上或班級排名前 50%，且操行成績達 80 分以上）；若同時申請教育部《學海飛颺／學海惜珠》或寒暑假赴菲律賓 LCIC 英語研習營，學業成績須達班級排名前 50%。"
        if field["id"] == "language_test":
            field["options"] = [
                "英語檢定 CEFR B1/B2（歐美墨交換組及日韓英語組：IELTS 5.0–5.5 / TOEFL iBT 61–80 / TOEIC 550–785＋校內英語口試）",
                "英語檢定 IELTS 6.0–6.5（英、美、澳、日、德跨國雙聯學位組：IELTS UKVI 6.0–6.5 / TOEFL iBT 80）",
                "日語檢定 JLPT（日本芝浦工業大學、岩手縣立大學日語組 N2；會津大學、長野大學、公立函館未來大學建議 N3）",
                "韓語檢定 TOPIK（韓國東義大學［免學費且免收校內宿舍費］、三育、水原、龍仁、順天、忠清大學建議 TOPIK 3 級或英語檢定）",
                "寒暑假菲律賓拉普拉普宿霧國際大學（LCIC）英語研習營（全民英檢初級或 TOEIC 350 分以上＋英語口試）",
            ]
            field["help_text"] = "依《朝陽科技大學與境外大學辦理交換學生實施要點》及當期《赴亞洲／歐美姊妹校交換生暨雙聯學位甄選簡章》填報有效語言能力證明。"
    payload.update(
        description=descriptions[template.id],
        source_url="https://icsc.cyut.edu.tw/p/412-1008-4642.php?Lang=zh-tw",
        source_checked_at=CYUT_SOURCE_CHECKED_AT,
        official_layout=False,
        official_form_number="朝陽科技大學赴國外姐妹校交換學生／雙聯學位申請表（含家長同意書、切結書及讀書計畫）" if template.id == "exchange-application-data" else ("朝陽科技大學出國交換中英文讀書計畫（Study Plan）" if template.id == "study-plan" else None),
        official_file_name=None,
        official_download_url="https://icsc.cyut.edu.tw/var/file/8/1008/img/303441068.pdf" if template.id != "study-plan" else "https://icsc.cyut.edu.tw/var/file/8/1008/img/492389236.pdf",
        default_copies=1,
        signatures=["申請學生親筆簽名", "家長或法定監護人親筆簽名蓋章", "導師／指導教授、系（所）主任及學院院長簽章"] if template.id == "exchange-application-data" else [],
        stamps=["所屬學系（所）及學院核章"] if template.id == "exchange-application-data" else [],
        stage={"predeparture-notice": "經書審與外語口試錄取後繳交 NT$5,000 保證金、配合國際事務處辦理姊妹校提名與簽證，並完成朝陽註冊選課（每學期至少 2 門或 6 學分）", "return-report": "返國後兩週內繳交海外學習心得報告、國外成績單、登機證正本及電子機票收據，辦理機票補助核銷並無息退還 NT$5,000 保證金", "credit-transfer": "返國後持姊妹校正式成績單正本與課程大綱向系所及教務處申請境外學分抵免"}.get(template.id, "於校內收件截止前備齊經系主任及院長核章之申請表、家長同意書、切結書、中英文歷年成績單、中英文自傳與讀書計畫及語檢證明送交行政大樓 3 樓國際事務處"),
        version="115-2準備工具-2026-11-10.1",
        destinations=["朝陽科技大學國際事務處學術交流組／學生服務組（413310 臺中市霧峰區吉峰東路 168 號 行政大樓 3 樓）"],
        conditional_note="此為個人準備工具；朝陽科技大學出國交換每年分兩梯次（秋季班於 3 月中旬、春季班於 10 月中旬）收件，通過甄選者享經濟艙來回機票補助（亞洲上限 NT$18,000–20,000、歐美上限 NT$45,000）。",
    )
    return ApplicationDocumentTemplate.model_validate(payload)


def _templates_for_school(school_name: str) -> list[ApplicationDocumentTemplate]:
    university_id = require_university(school_name).id
    return [
        apply_writing_guidance(university_id, template)
        for template in _school_templates(school_name)
    ]


def _school_templates(school_name: str) -> list[ApplicationDocumentTemplate]:
    university = require_university(school_name)
    from .university_registry import CATALOG_IDS
    if university.id in CATALOG_IDS:
        from .bundle_documents import bundle_templates
        return bundle_templates(university.id, APPLICATION_TEMPLATES)
    if university.id == "ccu":
        from .ccu_application_documents import ccu_application_templates

        return ccu_application_templates()
    if university.id == NCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ncu_template(template)) is not None]
    if university.id == FJU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _fju_template(template)) is not None]
    if university.id == SCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _scu_template(template)) is not None]
    if university.id == NTNU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntnu_template(template)) is not None]
    if university.id == CYCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _cycu_template(template)) is not None]
    if university.id == NTUST.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntust_template(template)) is not None]
    if university.id == YZU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _yzu_template(template)) is not None]
    if university.id == FCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _fcu_template(template)) is not None]
    if university.id == NSYSU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nsysu_template(template)) is not None]
    if university.id == NCHU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nchu_template(template)) is not None]
    if university.id == NTUT.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntut_template(template)) is not None]
    if university.id == NCCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nccu_template(template)) is not None]
    if university.id == NCKU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ncku_template(template)) is not None]
    if university.id == NYCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nycu_template(template)) is not None]
    if university.id == NTHU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nthu_template(template)) is not None]
    if university.id == PCCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _pccu_template(template)) is not None]
    if university.id == WZU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _wzu_template(template)) is not None]
    if university.id == NKUST.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nkust_template(template)) is not None]
    if university.id == YUNTECH.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _yuntech_template(template)) is not None]
    if university.id == NTOU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntou_template(template)) is not None]
    if university.id == NCUE.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ncue_template(template)) is not None]
    if university.id == NKNU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nknu_template(template)) is not None]
    if university.id == TMU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _tmu_template(template)) is not None]
    if university.id == CSMU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _csmu_template(template)) is not None]
    if university.id == CMU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _cmu_template(template)) is not None]
    if university.id == KMU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _kmu_template(template)) is not None]
    if university.id == MCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _mcu_template(template)) is not None]
    if university.id == NTUB.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntub_template(template)) is not None]
    if university.id == NCNU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ncnu_template(template)) is not None]
    if university.id == NDHU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ndhu_template(template)) is not None]
    if university.id == THU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _thu_template(template)) is not None]
    if university.id == SHU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _shu_template(template)) is not None]
    if university.id == PU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _pu_template(template)) is not None]
    if university.id == USC.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _usc_template(template)) is not None]
    if university.id == NUK.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nuk_template(template)) is not None]
    if university.id == NCYU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ncyu_template(template)) is not None]
    if university.id == NUTC.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nutc_template(template)) is not None]
    if university.id == NFU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nfu_template(template)) is not None]
    if university.id == UTAIPEI.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _utaipei_template(template)) is not None]
    if university.id == NTCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntcu_template(template)) is not None]
    if university.id == TNUA.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _tnua_template(template)) is not None]
    if university.id == NTUA.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntua_template(template)) is not None]
    if university.id == NTUE.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntue_template(template)) is not None]
    if university.id == NCUT.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ncut_template(template)) is not None]
    if university.id == NPUST.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _npust_template(template)) is not None]
    if university.id == CJCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _cjcu_template(template)) is not None]
    if university.id == NQU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nqu_template(template)) is not None]
    if university.id == ISU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _isu_template(template)) is not None]
    if university.id == FGU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _fgu_template(template)) is not None]
    if university.id == NKUHT.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nkuht_template(template)) is not None]
    if university.id == NUU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nuu_template(template)) is not None]
    if university.id == TNNUA.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _tnnua_template(template)) is not None]
    if university.id == TPCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _tpcu_template(template)) is not None]
    if university.id == AU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _au_template(template)) is not None]
    if university.id == KNU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _knu_template(template)) is not None]
    if university.id == NUTN.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nutn_template(template)) is not None]
    if university.id == NIU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _niu_template(template)) is not None]
    if university.id == NPTU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nptu_template(template)) is not None]
    if university.id == NPU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _npu_template(template)) is not None]
    if university.id == NTUNHS.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntunhs_template(template)) is not None]
    if university.id == NTTU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _nttu_template(template)) is not None]
    if university.id == ASIA.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _asia_template(template)) is not None]
    if university.id == TTU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ttu_template(template)) is not None]
    if university.id == TCU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _tcu_template(template)) is not None]
    if university.id == MCUT.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _mcut_template(template)) is not None]
    if university.id == CYUT.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _cyut_template(template)) is not None]
    if university.id == "tku":
        from .tku_documents import tku_application_templates
        return tku_application_templates()
    if university.id == NTU.id:
        return [adapted for template in APPLICATION_TEMPLATES if (adapted := _ntu_template(template)) is not None]
    if university.id != NTPU.id:
        return [template.model_copy(deep=True) for template in APPLICATION_TEMPLATES]
    return [
        adapted
        for template in APPLICATION_TEMPLATES
        if (adapted := _ntpu_template(template)) is not None
    ]


def all_application_templates(
    school_name: str = "長庚大學",
) -> list[ApplicationDocumentTemplate]:
    return _templates_for_school(school_name)


def templates_for_context(context: ApplicationCenterContext) -> list[ApplicationDocumentTemplate]:
    if require_university(context.school_name).id == "tku" and (
        str(context.academic_year or "").strip() not in ("", "2027-2028")
        or str(context.application_round or "").strip() not in ("", "日語組第二次甄選")
    ):
        return []
    flags = set(context.flags)
    return [
        template.model_copy(deep=True)
        for template in _templates_for_school(context.school_name)
        if context.program_type in template.program_types
        and set(template.condition_flags).issubset(flags)
    ]


def build_application_document_catalog(
    context: ApplicationCenterContext,
    workflows: Iterable[UniversityApplicationWorkflow],
) -> ApplicationDocumentCatalog:
    """Build a source-backed document catalog without guessing missing fields."""

    from .school_bundle import BUNDLES
    university = resolve_university(context.school_name)
    bundle = BUNDLES.get(university.id) if university else None
    contact_unit = (bundle.payload("home_rules.json")["contact"] if bundle
                    else f"{context.school_name}國際事務處／所屬系所")
    workflow = select_application_workflow(
        workflows,
        ApplicationRuleContext(
            home_university=context.school_name,
            partner_university=context.target_school,
            college=context.college,
            department=context.department,
            academic_year=context.academic_year,
            application_round=context.application_round,
        ),
    )
    if workflow is None:
        return ApplicationDocumentCatalog(
            context=context,
            contact_unit=contact_unit,
        )

    workflow_is_published = (
        workflow.review_status == ApplicationWorkflowReviewStatus.PUBLISHED
    )
    requirement_sources_only = resolve_university(context.school_name) == NCU
    items: list[ApplicationDocumentCatalogItem] = []
    sequence = 0
    stages = {
        "nomination": "合作校提名",
        "student_application": "合作校申請",
        "after_application": "合作校申請後補件（不等錄取）",
        "second_submission": "合作校第二次文件送件",
        "post_offer": "合作校錄取後",
        "after_dorm_assignment": "合作校宿舍分配後",
        "conditional_program": "合作校特定計畫文件",
    }
    for step in sorted(workflow.steps, key=lambda row: row.order):
        for requirement in document_requirements_for_step(step):
            sequence += 1
            needs_confirmation = (
                not workflow_is_published
                or step.needs_confirmation
                or requirement.needs_confirmation
            )
            official_form_url = (
                requirement.official_form_url
                if str(requirement.official_form_url or "").startswith("https://")
                else None
            )
            source_urls = list(
                dict.fromkeys(
                    [
                        *requirement.source_urls,
                        *([official_form_url] if official_form_url else []),
                        *(step.source_urls if not requirement_sources_only or not requirement.source_urls else []),
                    ]
                )
            )
            identity = "|".join(
                (
                    context.school_name,
                    workflow.school_name,
                    str(step.order),
                    requirement.name,
                    str(sequence),
                )
            )
            items.append(
                ApplicationDocumentCatalogItem(
                    id=hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20],
                    sequence=sequence,
                    phase=(
                        step.phase if workflow.home_university == "淡江大學"
                        or requirement.stage in {"after_application", "second_submission"}
                        else stages.get(requirement.stage, step.phase)
                    ),
                    step_title=step.title,
                    name=requirement.name,
                    copies=requirement.copies,
                    copy_type=requirement.copy_type,
                    signatures=requirement.signatures,
                    stamps=requirement.stamps,
                    official_form_url=official_form_url,
                    source_urls=source_urls,
                    source_checked_at=step.checked_at or workflow.last_checked,
                    support_status=(
                        ApplicationSupportStatus.NEEDS_CONFIRMATION
                        if needs_confirmation
                        else ApplicationSupportStatus.VERIFIED
                    ),
                    needs_confirmation=needs_confirmation,
                    stage=requirement.stage,
                    conditional=requirement.conditional,
                    condition=requirement.condition,
                    official_form_verified=requirement.official_form_verified,
                    applicability_status=requirement.applicability_status,
                    applicability_year=requirement.applicability_year,
                    applicability_note=requirement.applicability_note,
                    download_available=bool(
                        official_form_url and (
                            not needs_confirmation or (
                                workflow.home_university in {"國立中正大學", "淡江大學"}
                                and requirement.official_form_verified
                            )
                        )
                    ),
                    contact_unit=(
                        step.confirmation_contact
                        or step.responsible_unit
                        or contact_unit
                        if needs_confirmation
                        else None
                    ),
                    applicability=document_applicability(
                        context.school_name, workflow.school_name, requirement,
                        context.partner_document_states.get(preparation_state_key(
                            workflow.school_name, context.academic_year, context.application_round, context.semester,
                        )),
                    ),
                )
            )

    result = ApplicationDocumentCatalog(
        context=context,
        workflow_found=True,
        workflow_coverage_status=workflow.coverage_status,
        workflow_review_status=workflow.review_status,
        academic_year=workflow.academic_year,
        application_round=workflow.application_round,
        items=items,
        contact_unit=contact_unit,
    )
    if workflow.home_university == "國立中正大學":
        result.disclaimer = "官方文件直連只表示來源及保存檔案已核實可讀；部分連結是指引，並非申請表。流程仍未發布、清單不完整，適用年度、計畫、條件及簽章須依逐項來源核對。"
    return result


def _has_value(value: Any) -> bool:
    if value is None or value is False:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set)):
        return bool(value)
    return True


def _file_values(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    return [value] if value else []


def _decode_data_url(
    value: Any,
    *,
    accepted_types: tuple[str, ...] = (),
) -> tuple[str, bytes] | None:
    data_url = value.get("data_url") if isinstance(value, dict) else value
    if not isinstance(data_url, str) or not data_url.startswith("data:") or "," not in data_url:
        return None
    header, encoded = data_url.split(",", 1)
    mime_type = header[5:].split(";", 1)[0].lower()
    if ";base64" not in header.lower():
        return None
    if accepted_types and mime_type not in accepted_types:
        return None
    try:
        raw = base64.b64decode(encoded, validate=True)
    except Exception:
        return None
    if not raw or len(raw) > 8 * 1024 * 1024:
        return None
    return mime_type, raw


def _attachment_file_name(
    value: Any,
    field: ApplicationFormField,
    index: int,
    media_type: str,
) -> str:
    supplied = value.get("name") or value.get("filename") if isinstance(value, dict) else None
    name = re.split(r"[\\/]", str(supplied or ""))[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if name:
        return name[:255]
    extension = {
        "application/pdf": "pdf",
        "image/jpeg": "jpg",
        "image/png": "png",
    }[media_type]
    return f"{field.label}-{index}.{extension}"


def _inspect_attachment_payload(
    field: ApplicationFormField,
    value: Any,
    index: int,
) -> _AttachmentPayload | None:
    decoded = _decode_data_url(
        value,
        accepted_types=("application/pdf", "image/jpeg", "image/png"),
    )
    if decoded is None:
        return None
    media_type, raw = decoded
    page_count: int | None = None
    placement: Literal["after_document", "inside_document"]
    try:
        if media_type == "application/pdf":
            page_count = len(PdfReader(io.BytesIO(raw)).pages)
            if page_count < 1 or page_count > 200:
                return None
            placement = "after_document"
        else:
            width, height = ImageReader(io.BytesIO(raw)).getSize()
            if width < 1 or height < 1 or width * height > 40_000_000:
                return None
            placement = "inside_document"
    except Exception:
        return None
    return _AttachmentPayload(
        field_id=field.id,
        field_label=field.label,
        file_name=_attachment_file_name(value, field, index, media_type),
        media_type=media_type,
        raw=raw,
        page_count=page_count,
        placement=placement,
    )


def _attachment_payloads(
    field: ApplicationFormField,
    value: Any,
) -> tuple[list[_AttachmentPayload], str | None]:
    values = _file_values(value)
    payloads = [
        payload
        for index, item in enumerate(values[: field.max_files], start=1)
        if (payload := _inspect_attachment_payload(field, item, index)) is not None
    ]
    if len(values) > field.max_files:
        return payloads, f"最多只能加入 {field.max_files} 個檔案。"
    if len(payloads) != len(values):
        return payloads, "含有無法讀取或格式不符的檔案，請重新選擇 PDF、JPG 或 PNG。"
    return payloads, None


def _has_field_value(field: ApplicationFormField, value: Any) -> bool:
    if field.field_type != ApplicationFieldType.FILES:
        return _has_value(value)
    valid_files, _ = _attachment_payloads(field, value)
    minimum = max(field.min_files, 1 if field.required else 0)
    return len(valid_files) >= minimum


def answer_for_field(
    field: ApplicationFormField,
    profile: dict[str, Any],
    answers: dict[str, Any],
) -> Any:
    value = answers.get(field.id)
    if _has_value(value):
        return value
    if field.reusable_profile_key:
        return profile.get(field.reusable_profile_key)
    return value


def _attachment_fields_in_order(
    template: ApplicationDocumentTemplate,
) -> list[ApplicationFormField]:
    file_fields = {
        field.id: field
        for field in template.fields
        if field.field_type == ApplicationFieldType.FILES
    }
    ordered = [
        file_fields[field_id]
        for field_id in template.attachment_field_order
        if field_id in file_fields
    ]
    included = {field.id for field in ordered}
    ordered.extend(
        field
        for field in template.fields
        if field.field_type == ApplicationFieldType.FILES and field.id not in included
    )
    return ordered


def _canonical_review_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {
            str(key): _canonical_review_value(item)
            for key, item in sorted(value.items(), key=lambda row: str(row[0]))
            if key != "source_file"
        }
    if isinstance(value, (list, tuple)):
        return [_canonical_review_value(item) for item in value]
    return str(value)


def _field_is_blank(field: ApplicationFormField, value: Any) -> bool:
    if field.field_type != ApplicationFieldType.FILES:
        return not _has_value(value)
    payloads, _ = _attachment_payloads(field, value)
    return not payloads


def _review_content_sha256(
    request: ApplicationPacketRequest,
    template: ApplicationDocumentTemplate,
    selection: ApplicationDocumentSelection,
    review_key: bytes | None = None,
) -> str:
    answers = request.answers.get(template.id, {})
    snapshot = {
        "schema": "application-review-v1",
        "context": request.context.model_dump(mode="json"),
        "template": {
            "id": template.id,
            "version": template.version,
            "copies": selection.copies,
            "paper_size": template.paper_size,
            "print_sides": template.print_sides,
            "print_note": template.print_note,
            "destinations": template.destinations,
            "signatures": template.signatures,
            "stamps": template.stamps,
            "attachment_field_order": template.attachment_field_order,
        },
        "fields": [
            {
                "id": field.id,
                "value": _canonical_review_value(
                    answer_for_field(field, request.profile, answers)
                ),
            }
            for field in template.fields
        ],
    }
    encoded = json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    if review_key is not None:
        return hmac.new(review_key, encoded, hashlib.sha256).hexdigest()
    return hashlib.sha256(encoded).hexdigest()


def build_packet_manifest(
    request: ApplicationPacketRequest,
    *,
    review_key: bytes | None = None,
) -> ApplicationPacketManifest:
    applicable = {template.id: template for template in templates_for_context(request.context)}
    selections = request.selections or [
        ApplicationDocumentSelection(template_id=template.id, copies=template.default_copies)
        for template in applicable.values()
    ]
    items: list[ApplicationPacketManifestItem] = []
    for selection in selections:
        template = applicable.get(selection.template_id)
        if template is None:
            continue
        answers = request.answers.get(template.id, {})
        field_values = {
            field.id: answer_for_field(field, request.profile, answers)
            for field in template.fields
        }
        language_errors = {**_ntu_language_validation(template, field_values), **_ncu_language_validation(template, field_values)}
        attachment_payloads: list[_AttachmentPayload] = []
        attachment_errors: dict[str, str] = {}
        for field in _attachment_fields_in_order(template):
            payloads, error = _attachment_payloads(field, field_values.get(field.id))
            attachment_payloads.extend(payloads)
            if error:
                attachment_errors[field.id] = error
        review_content_sha256 = _review_content_sha256(
            request,
            template,
            selection,
            review_key,
        )
        preview_fields = []
        for field in template.fields:
            value = field_values[field.id]
            preview_fields.append(
                ApplicationFieldPreviewItem(
                    field_id=field.id,
                    label=field.label,
                    field_type=field.field_type,
                    required=application_field_required(field, field_values),
                    sensitive=field.sensitive,
                    display_value=_format_value(value),
                    is_blank=_field_is_blank(field, value),
                    validation_error=attachment_errors.get(field.id) or language_errors.get(field.id),
                )
            )
        missing = [
            field.label
            for field in template.fields
            if application_field_required(field, field_values) and not _has_field_value(field, field_values[field.id])
        ]
        missing.extend(f"{field.label}：{language_errors[field.id]}" for field in template.fields if field.id in language_errors)
        attachments = [
            ApplicationPacketAttachmentItem(
                order=index,
                field_id=payload.field_id,
                field_label=payload.field_label,
                file_name=payload.file_name,
                media_type=payload.media_type,
                page_count=payload.page_count,
                placement=payload.placement,
            )
            for index, payload in enumerate(attachment_payloads, start=1)
        ]
        items.append(
            ApplicationPacketManifestItem(
                template_id=template.id,
                title=template.title,
                copies=selection.copies,
                template_version=template.version,
                review_content_sha256=review_content_sha256,
                reviewed=(
                    selection.reviewed_version == template.version
                    and selection.reviewed_content_sha256 == review_content_sha256
                ),
                preview_fields=preview_fields,
                destinations=template.destinations,
                signatures=template.signatures,
                stamps=template.stamps,
                paper_size=template.paper_size,
                print_sides=template.print_sides,
                print_note=template.print_note,
                attachment_order=list(dict.fromkeys(item.field_label for item in attachments)),
                attachments=attachments,
                invalid_attachment_fields=[
                    f"{field.label}：{attachment_errors[field.id]}"
                    for field in _attachment_fields_in_order(template)
                    if field.id in attachment_errors
                ],
                source_url=template.source_url,
                official_layout=template.official_layout,
                missing_required_fields=missing,
            )
        )
    return ApplicationPacketManifest(
        school_name=request.context.school_name,
        target_school=request.context.target_school,
        items=items,
        total_printed_copies=sum(item.copies for item in items),
        ready_to_generate=bool(items)
        and all(
            not item.missing_required_fields
            and not item.invalid_attachment_fields
            and item.reviewed
            for item in items
        ),
        source_checked_at=(
            CCU_SOURCE_CHECKED_AT
            if require_university(request.context.school_name).id == "ccu"
            else NCU_CHECKED_AT
            if require_university(request.context.school_name).id == NCU.id
            else datetime(2026, 10, 8, tzinfo=timezone.utc)
            if require_university(request.context.school_name).id == "tku"
            else NTU_SOURCE_CHECKED_AT
            if require_university(request.context.school_name).id == NTU.id
            else NTPU_SOURCE_CHECKED_AT
            if require_university(request.context.school_name).id == NTPU.id
            else SOURCE_CHECKED_AT
        ),
    )


def _register_pdf_font(home_school: str | None = None) -> tuple[str, str]:
    if home_school and require_university(home_school).id == "tku":
        # Embed the school adapter's CJK font so Chinese/Japanese preparation
        # answers remain visible without a viewer's optional external CMaps.
        regular = "TKUPreparationCJK"
        if regular not in pdfmetrics.getRegisteredFontNames():
            from reportlab.pdfbase.ttfonts import TTFont
            font_path = Path(__file__).parent / "official_data/tku/fonts/NotoSansCJKtc-Regular.ttf"
            pdfmetrics.registerFont(TTFont(regular, str(font_path)))
        return regular, regular
    regular = "ApplicationCJK"
    bold = "ApplicationCJKBold"
    candidates = [
        # Prefer the standalone TTF. ReportLab can reuse it across the separate
        # cover and document PDFs; Windows TTC fonts may corrupt later subsets.
        (Path("C:/Windows/Fonts/NotoSansTC-VF.ttf"), Path("C:/Windows/Fonts/NotoSansTC-VF.ttf")),
        (Path("C:/Windows/Fonts/kaiu.ttf"), Path("C:/Windows/Fonts/kaiu.ttf")),
        (Path("C:/Windows/Fonts/msjh.ttc"), Path("C:/Windows/Fonts/msjhbd.ttc")),
    ]
    for regular_path, bold_path in candidates:
        try:
            if regular not in pdfmetrics.getRegisteredFontNames():
                from reportlab.pdfbase.ttfonts import TTFont

                pdfmetrics.registerFont(TTFont(regular, str(regular_path)))
                pdfmetrics.registerFont(TTFont(bold, str(bold_path)))
            return regular, bold
        except Exception:
            continue
    if "MSung-Light" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
    return "MSung-Light", "MSung-Light"


def _styles(home_school: str | None = None) -> dict[str, ParagraphStyle]:
    regular, bold = _register_pdf_font(home_school)
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "ApplicationTitle",
            parent=base["Title"],
            fontName=bold,
            fontSize=22,
            leading=30,
            textColor=colors.HexColor("#17212B"),
            alignment=TA_LEFT,
            spaceAfter=10,
        ),
        "subtitle": ParagraphStyle(
            "ApplicationSubtitle",
            parent=base["Heading2"],
            fontName=bold,
            fontSize=13,
            leading=20,
            textColor=colors.HexColor("#0A73C9"),
            spaceBefore=8,
            spaceAfter=8,
        ),
        "body": ParagraphStyle(
            "ApplicationBody",
            parent=base["BodyText"],
            fontName=regular,
            fontSize=10.5,
            leading=17,
            textColor=colors.HexColor("#111827"),
            spaceAfter=5,
        ),
        "small": ParagraphStyle(
            "ApplicationSmall",
            parent=base["BodyText"],
            fontName=regular,
            fontSize=8.5,
            leading=13,
            textColor=colors.HexColor("#3F4B57"),
        ),
        "label": ParagraphStyle(
            "ApplicationLabel",
            parent=base["BodyText"],
            fontName=bold,
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#263442"),
        ),
        "center": ParagraphStyle(
            "ApplicationCenter",
            parent=base["BodyText"],
            fontName=bold,
            fontSize=10,
            leading=15,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#17212B"),
        ),
    }


def _paragraph(value: Any, style: ParagraphStyle) -> Paragraph:
    text = str(value or "").strip().replace("\n", "<br/>")
    return Paragraph(html.escape(text) if "<br/>" not in text else "<br/>".join(html.escape(part) for part in str(value or "").splitlines()), style)


def _format_value(value: Any) -> str:
    if value is True:
        return "已確認"
    if value is False or value is None:
        return ""
    if isinstance(value, list):
        names = []
        for item in value:
            if isinstance(item, dict):
                names.append(str(item.get("name") or item.get("filename") or "附件"))
            elif isinstance(item, str) and item.startswith("data:"):
                names.append("已附圖片")
            else:
                names.append(str(item))
        return "、".join(names)
    if isinstance(value, dict):
        return "、".join(f"{key}: {item}" for key, item in value.items())
    return str(value)


def _pdf_document(
    story: list[Any],
    *,
    title: str,
    margins: tuple[float, float, float, float] = (18 * mm, 18 * mm, 18 * mm, 18 * mm),
) -> bytes:
    buffer = io.BytesIO()
    left, right, top, bottom = margins
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=title,
        author="台灣大學生交換指南",
        leftMargin=left,
        rightMargin=right,
        topMargin=top,
        bottomMargin=bottom,
    )
    doc.build(story)
    return buffer.getvalue()


def _manifest_cover(request: ApplicationPacketRequest, manifest: ApplicationPacketManifest) -> bytes:
    styles = _styles(request.context.school_name)
    program_labels = {
        "exchange": "學期／學年交換",
        "dual_degree": "雙聯學位",
        "internship": "海外實習",
        "short_term_credit": "境外短期學分課程",
    }
    story: list[Any] = [
        Paragraph("交換申請列印包", styles["title"]),
        Paragraph("系統只協助填表與整理送件，不會替學生向學校或外部系統送出申請。", styles["body"]),
        Spacer(1, 5 * mm),
    ]
    summary = [
        [Paragraph("目前學校", styles["label"]), Paragraph(request.context.school_name, styles["body"])],
        [Paragraph("目標學校", styles["label"]), Paragraph(request.context.target_school or "尚未指定", styles["body"])],
        [Paragraph("計畫／學期", styles["label"]), Paragraph(f"{program_labels.get(request.context.program_type, request.context.program_type)} · {request.context.academic_year or '未填'} {request.context.semester or ''}", styles["body"])],
        [Paragraph("列印總份數", styles["label"]), Paragraph(str(manifest.total_printed_copies), styles["body"])],
    ]
    summary_table = Table(summary, colWidths=[35 * mm, 125 * mm])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF7FF")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#C6D5E2")),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D8E2EA")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.extend([summary_table, Spacer(1, 8 * mm), Paragraph("列印與送件清單", styles["subtitle"])])
    print_side_labels = {
        "single_sided": "單面",
        "double_sided": "雙面",
        "confirm_official": "待確認官方單雙面規定",
    }
    rows = [[
        Paragraph("文件", styles["label"]),
        Paragraph("份數", styles["label"]),
        Paragraph("列印與附件", styles["label"]),
        Paragraph("交件與簽核", styles["label"]),
    ]]
    for item in manifest.items:
        actions = [*(f"交至：{value}" for value in item.destinations), *(f"簽名：{value}" for value in item.signatures), *(f"核章：{value}" for value in item.stamps)]
        attachment_details = [
            (
                f"{attachment.order}. {attachment.field_label}：{attachment.file_name}"
                + (
                    f"（PDF {attachment.page_count} 頁，接在文件後）"
                    if attachment.placement == "after_document"
                    else "（排入文件內）"
                )
            )
            for attachment in item.attachments
        ]
        print_details = [
            f"紙張：{item.paper_size}",
            f"單雙面：{print_side_labels[item.print_sides]}",
            "附件順序：" + ("；".join(attachment_details) if attachment_details else "無"),
        ]
        if item.print_note:
            print_details.append(item.print_note)
        rows.append([
            Paragraph(html.escape(item.title), styles["body"]),
            Paragraph(str(item.copies), styles["center"]),
            Paragraph("<br/>".join(html.escape(value) for value in print_details), styles["small"]),
            Paragraph("<br/>".join(html.escape(value) for value in actions) or "學生自存", styles["small"]),
        ])
    table = Table(rows, colWidths=[46 * mm, 14 * mm, 52 * mm, 48 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E9F4FD")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#C4D3DF")),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D6E0E8")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([
        table,
        Spacer(1, 8 * mm),
        Paragraph("列印後待辦", styles["subtitle"]),
        Paragraph("1. 依上表的份數、紙張與單雙面設定列印，每一份文件都要附上該列所列附件。", styles["small"]),
        Paragraph("2. 依編號放置附件，再完成本人、家長、教授或系所需要的簽名與核章。", styles["small"]),
        Paragraph("3. 由學生依上表交件單位與當期公告自行送件；本系統沒有代替學生送出申請。", styles["small"]),
        Paragraph("列印後請逐份確認簽名、日期、附件與核章。官方規定可能調整，送件前仍須核對來源頁及承辦人通知。", styles["small"]),
        Paragraph("這份 PDF 只在本次請求中產生並回傳，伺服器不會永久保存；若要跨裝置保存，必須在私人文件庫另外同意。", styles["small"]),
        Paragraph(f"資料來源最後檢查：{manifest.source_checked_at.astimezone().strftime('%Y/%m/%d')}", styles["small"]),
    ])
    return _pdf_document(story, title="交換申請列印包")


def _data_url_image(value: Any, max_width: float = 70 * mm, max_height: float = 50 * mm) -> Image | None:
    decoded = _decode_data_url(
        value,
        accepted_types=("image/jpeg", "image/png"),
    )
    if decoded is None:
        return None
    try:
        _, raw = decoded
        image = Image(io.BytesIO(raw))
        ratio = min(max_width / image.imageWidth, max_height / image.imageHeight, 1)
        image.drawWidth = image.imageWidth * ratio
        image.drawHeight = image.imageHeight * ratio
        return image
    except Exception:
        return None


def _uploaded_pdf_attachments(
    template: ApplicationDocumentTemplate,
    request: ApplicationPacketRequest,
) -> list[bytes]:
    answers = request.answers.get(template.id, {})
    attachments: list[bytes] = []
    for field in _attachment_fields_in_order(template):
        value = answer_for_field(field, request.profile, answers)
        payloads, _ = _attachment_payloads(field, value)
        attachments.extend(
            payload.raw
            for payload in payloads
            if payload.media_type == "application/pdf"
        )
    return attachments


def _generic_template_pdf(
    template: ApplicationDocumentTemplate,
    request: ApplicationPacketRequest,
    copy_number: int,
) -> bytes:
    styles = _styles(request.context.school_name)
    answers = request.answers.get(template.id, {})
    story: list[Any] = [
        Paragraph(html.escape(template.title), styles["title"]),
        Paragraph(
            f"第 {copy_number} 份／共 {next((item.copies for item in request.selections if item.template_id == template.id), template.default_copies)} 份",
            styles["small"],
        ),
        Spacer(1, 3 * mm),
    ]
    if not template.official_layout:
        story.append(Paragraph("資料整理列印版", styles["subtitle"]))
        story.append(Paragraph("此頁依公開要求整理填寫資料；若校方另提供正式表格，請將本頁內容轉入最新版正式表格。", styles["small"]))
        story.append(Spacer(1, 4 * mm))
    rows: list[list[Any]] = []
    photo_values: list[Any] = []
    for field in template.fields:
        value = answer_for_field(field, request.profile, answers)
        if field.field_type == ApplicationFieldType.FILES:
            values = value if isinstance(value, list) else ([value] if value else [])
            photo_values.extend(item for item in values if _data_url_image(item) is not None)
        formatted = _format_value(value)
        rows.append([
            Paragraph(html.escape(field.label), styles["label"]),
            Paragraph(html.escape(formatted).replace("\n", "<br/>") or "&nbsp;", styles["body"]),
        ])
    table = Table(rows, colWidths=[47 * mm, 113 * mm], repeatRows=0)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F7FA")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#BCCAD6")),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D7E0E7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(table)
    if photo_values:
        story.extend([PageBreak(), Paragraph("照片附件", styles["subtitle"])])
        images = []
        for value in photo_values[:8]:
            picture = _data_url_image(value)
            if picture:
                caption = value.get("name", "照片") if isinstance(value, dict) else "照片"
                images.append(KeepTogether([picture, Paragraph(html.escape(caption), styles["small"]), Spacer(1, 4 * mm)]))
        story.extend(images)
    if template.signatures or template.stamps:
        story.extend([Spacer(1, 8 * mm), Paragraph("列印後完成", styles["subtitle"])])
        action_rows = []
        for kind, labels in (("簽名", template.signatures), ("核章", template.stamps)):
            for label in labels:
                action_rows.append([
                    Paragraph(f"{kind}｜{html.escape(label)}", styles["label"]),
                    Paragraph("\u3000\u3000\u3000\u3000\u3000\u3000\u3000\u3000", styles["body"]),
                ])
        action_table = Table(action_rows, colWidths=[65 * mm, 95 * mm], rowHeights=[18 * mm] * len(action_rows))
        action_table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#9BAAB6")),
            ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C7D1D8")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(action_table)
    story.extend([
        Spacer(1, 6 * mm),
        Paragraph(f"官方來源：{html.escape(template.source_url)}", styles["small"]),
        Paragraph(f"範本版本：{html.escape(template.version)} · 最後檢查：{template.source_checked_at.astimezone().strftime('%Y/%m/%d')}", styles["small"]),
    ])
    return _pdf_document(story, title=template.title)


def _set_cell(table: Any, row: int, column: int, value: Any) -> None:
    table.cell(row, column).text = str(value or "")


def _append_cell(table: Any, row: int, column: int, value: Any) -> None:
    cell = table.cell(row, column)
    cell.add_paragraph(str(value or ""))


def _days_between(start: str, end: str) -> int | str:
    try:
        left = datetime.strptime(start, "%Y-%m-%d")
        right = datetime.strptime(end, "%Y-%m-%d")
        return (right - left).days + 1
    except Exception:
        return ""


def _fill_official_docx(
    template: ApplicationDocumentTemplate,
    request: ApplicationPacketRequest,
    source_path: Path,
    target_path: Path,
) -> None:
    shutil.copy2(source_path, target_path)
    document = Document(target_path)
    values = {
        field.id: answer_for_field(field, request.profile, request.answers.get(template.id, {}))
        for field in template.fields
    }
    if template.official_form_number == "2B0001001":
        table = document.tables[0]
        _set_cell(table, 0, 1, values.get("teacher_name"))
        _set_cell(table, 0, 7, values.get("teacher_unit"))
        _set_cell(table, 1, 1, values.get("overseas_course_name"))
        _set_cell(table, 2, 1, values.get("cgu_course_name"))
        start, end = str(values.get("course_start_date") or ""), str(values.get("course_end_date") or "")
        _set_cell(table, 3, 1, f"自 {start} 至 {end}，共計 {_days_between(start, end)} 天")
        _set_cell(table, 4, 1, f"中文：{values.get('institution_name_zh', '')}（{values.get('institution_country', '')}）")
        _set_cell(table, 5, 1, f"英文：{values.get('institution_name_en', '')}")
        _set_cell(table, 6, 1, f"聯絡人：{values.get('contact_name', '')}　電話：{values.get('contact_phone', '')}　電子信箱：{values.get('contact_email', '')}")
        _set_cell(table, 7, 1, f"地址：{values.get('institution_address', '')}")
        _set_cell(table, 8, 1, f"學生人數：{values.get('student_count', '')}")
        _set_cell(table, 9, 3, f"機票費：{values.get('airfare_per_student', '')} 元 × {values.get('student_count', '')} 人")
        _set_cell(table, 10, 3, f"{values.get('total_subsidy', '')} 元")
        roster = [line for line in str(values.get("student_roster") or "").splitlines() if line.strip()]
        for offset, line in enumerate(roster[:5], start=12):
            columns = [part.strip() for part in re.split(r"[|｜,，\t]", line)]
            for column, value in zip((1, 2, 4, 6, 8), columns):
                _set_cell(table, offset, column, value)
        for paragraph in document.paragraphs:
            if paragraph.text.strip().startswith("申請日："):
                paragraph.text = f"申請日：{values.get('application_date', '')}"
    elif template.official_form_number == "2B0001002":
        table = document.tables[0]
        for row, key in enumerate(("motivation", "implementation", "selection_criteria", "expected_outcomes", "return_obligations", "other_information")):
            _append_cell(table, row, 0, values.get(key))
    elif template.official_form_number == "2B0001003":
        college = re.sub(r"學院$", "", str(values.get("college") or ""))
        department = re.sub(r"(?:學系|研究所|系|所)$", "", str(values.get("department") or ""))
        replacement = (
            f"本人（家長或監護人姓名）{values.get('guardian_name', '')} 已充分瞭解赴境外短期學分課程之學習、生活狀況及相關條件，"
            f"同意敝子弟 {values.get('student_name_zh', '')} 現就讀貴校 {college} 院 {department} 系（所）"
            f"{values.get('year_level', '')}（學號：{values.get('student_id', '')}），參加貴校辦理之境外短期學分課程，"
            f"計畫於 {values.get('course_start_date', '')} 至 {values.get('course_end_date', '')} 赴 {values.get('overseas_institution', '')} 學習。"
        )
        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if text.startswith("本人(家長或監護人姓名)"):
                paragraph.text = replacement
            elif text.startswith("赴") and "機構" in text:
                paragraph.text = ""
            elif text.startswith("家長/監護人簽名"):
                paragraph.text = "家長／監護人簽名：_______________________"
            elif text.startswith("與學生關係"):
                paragraph.text = f"與學生關係：{values.get('guardian_relation', '')}"
            elif text.startswith("身分證字號"):
                paragraph.text = f"身分證字號：{values.get('guardian_id_number', '')}"
            elif text.startswith("日") and "期" in text:
                paragraph.text = "日　　　期：____________________________"
    elif template.official_form_number == "2B0001004":
        table = document.tables[0]
        _set_cell(table, 0, 1, values.get("student_name_zh"))
        _set_cell(table, 0, 3, values.get("student_id"))
        _set_cell(table, 1, 1, values.get("cgu_course_name"))
        _set_cell(table, 2, 1, values.get("overseas_institution"))
        _set_cell(table, 3, 1, f"{values.get('course_start_date', '')} 至 {values.get('course_end_date', '')}")
        _append_cell(table, 4, 0, values.get("activities"))
        _append_cell(table, 5, 0, values.get("outcomes"))
        _append_cell(table, 6, 0, f"{values.get('reflection', '')}\n影片：{values.get('video_url', '')}")
        _append_cell(table, 7, 0, values.get("other_information"))
        for index, item in enumerate(_file_values(values.get("activity_photos"))[:4], start=1):
            decoded = _decode_data_url(
                item,
                accepted_types=("image/jpeg", "image/png"),
            )
            if decoded is None:
                continue
            _, raw = decoded
            try:
                paragraph = table.cell(4, 0).add_paragraph()
                paragraph.add_run().add_picture(io.BytesIO(raw), width=Inches(2.35))
                name = item.get("name") if isinstance(item, dict) else None
                paragraph.add_run(f"\n照片 {index}：{name or '活動照片'}")
            except Exception:
                continue
    document.save(target_path)


def _word_docx_to_pdf(docx_path: Path, pdf_path: Path) -> bool:
    if os.name != "nt":
        return False
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        opened = word.Documents.Open(str(docx_path.resolve()), ReadOnly=False, AddToRecentFiles=False)
        try:
            opened.ExportAsFixedFormat(str(pdf_path.resolve()), 17)
        finally:
            opened.Close(False)
            word.Quit()
            pythoncom.CoUninitialize()
        return pdf_path.exists() and pdf_path.stat().st_size > 1000
    except Exception:
        try:
            word.Quit()  # type: ignore[possibly-undefined]
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()  # type: ignore[possibly-undefined]
        except Exception:
            pass
        return False


def _official_template_pdf(
    template: ApplicationDocumentTemplate,
    request: ApplicationPacketRequest,
    raw_files_dir: Path,
) -> bytes | None:
    if not template.official_file_name:
        return None
    source = raw_files_dir / template.official_file_name
    if not source.exists():
        return None
    with tempfile.TemporaryDirectory(prefix="exchange-form-") as directory:
        workdir = Path(directory)
        docx_path = workdir / "filled.docx"
        pdf_path = workdir / "filled.pdf"
        _fill_official_docx(template, request, source, docx_path)
        if not _word_docx_to_pdf(docx_path, pdf_path):
            return None
        return pdf_path.read_bytes()


def _downloadable_manifest(
    request: ApplicationPacketRequest,
    *,
    review_key: bytes | None = None,
) -> ApplicationPacketManifest:
    """Build the manifest and refuse any export the student has not finished and reviewed."""

    manifest = build_packet_manifest(request, review_key=review_key)
    if not manifest.items:
        raise ValueError("請至少選擇一份要產生的文件。")
    missing = [
        f"{item.title}：{', '.join(item.missing_required_fields)}"
        for item in manifest.items
        if item.missing_required_fields
    ]
    if missing:
        raise ValueError("仍有必填欄位未完成。" + "；".join(missing))
    invalid_attachments = [
        f"{item.title}：{', '.join(item.invalid_attachment_fields)}"
        for item in manifest.items
        if item.invalid_attachment_fields
    ]
    if invalid_attachments:
        raise ValueError("仍有附件無法加入列印包。" + "；".join(invalid_attachments))
    unreviewed = [item.title for item in manifest.items if not item.reviewed]
    if unreviewed:
        raise ValueError(
            "仍有文件尚未完成目前內容的「我已核對」，或核對後資料已變更："
            + "、".join(unreviewed)
        )
    return manifest


def generate_application_packet_pdf(
    request: ApplicationPacketRequest,
    *,
    raw_files_dir: Path,
    review_key: bytes | None = None,
) -> tuple[bytes, ApplicationPacketManifest]:
    manifest = _downloadable_manifest(request, review_key=review_key)
    applicable = {template.id: template for template in templates_for_context(request.context)}
    writer = PdfWriter()
    # Keep every reader alive until write(). PdfWriter tracks cloned objects by
    # reader identity; temporary readers can be garbage-collected and have their
    # ids reused, which can attach the cover's font resources to later pages.
    source_readers: list[PdfReader] = []

    def append_pdf(pdf_bytes: bytes) -> None:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        source_readers.append(reader)
        for page in reader.pages:
            writer.add_page(page)

    append_pdf(_manifest_cover(request, manifest))
    for item in manifest.items:
        template = applicable[item.template_id]
        official = _official_template_pdf(template, request, raw_files_dir) if template.official_layout else None
        attachments = _uploaded_pdf_attachments(template, request)
        for copy_number in range(1, item.copies + 1):
            rendered = official or _generic_template_pdf(template, request, copy_number)
            append_pdf(rendered)
            for attachment in attachments:
                append_pdf(attachment)
    writer.add_metadata(
        {
            "/Title": "交換申請列印包",
            "/Author": "台灣大學生交換指南",
            "/Subject": "待學生核對、列印、簽名與送件的申請文件套件",
        }
    )
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue(), manifest


_DOCX_CJK_FONT = "Microsoft JhengHei"
_DOCX_LATIN_FONT = "Calibri"
_DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass(frozen=True)
class ApplicationWordPacket:
    """Editable export: one .docx for a single document, a .zip of .docx files otherwise."""

    content: bytes
    extension: Literal["docx", "zip"]
    media_type: str
    manifest: ApplicationPacketManifest
    file_names: list[str]


def _docx_run(
    paragraph: Any,
    text: str,
    *,
    bold: bool = False,
    size: float = 10.5,
    color: str | None = None,
) -> Any:
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.size = Pt(size)
    run.font.name = _DOCX_LATIN_FONT
    run._element.rPr.rFonts.set(qn("w:eastAsia"), _DOCX_CJK_FONT)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    return run


def _docx_text(paragraph: Any, text: str, **style: Any) -> None:
    lines = str(text).splitlines() or [""]
    for index, line in enumerate(lines):
        run = _docx_run(paragraph, line, **style)
        if index < len(lines) - 1:
            run.add_break()


def _docx_paragraph(document: Any, text: str, *, space_after: float = 4, **style: Any) -> Any:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(space_after)
    _docx_text(paragraph, text, **style)
    return paragraph


def _docx_cell(cell: Any, text: str, **style: Any) -> None:
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(3)
    _docx_text(paragraph, text, **style)


def _docx_two_column_table(document: Any, left: float, right: float) -> Any:
    table = document.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    table.autofit = False
    table.columns[0].width, table.columns[1].width = Mm(left), Mm(right)
    return table


def _docx_shade(cell: Any, fill: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)


def _new_docx(title: str) -> Any:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin = section.right_margin = Mm(18)
    section.top_margin = section.bottom_margin = Mm(18)
    normal = document.styles["Normal"]
    normal.font.name = _DOCX_LATIN_FONT
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), _DOCX_CJK_FONT)
    document.core_properties.title = title
    document.core_properties.author = "台灣大學生交換指南"
    document.core_properties.subject = "待學生核對、列印、簽名與送件的申請文件草稿"
    return document


def _generic_template_docx(
    template: ApplicationDocumentTemplate,
    request: ApplicationPacketRequest,
    copies: int,
) -> bytes:
    answers = request.answers.get(template.id, {})
    document = _new_docx(template.title)
    _docx_paragraph(document, template.title, bold=True, size=20, color="17212B", space_after=2)
    _docx_paragraph(
        document,
        f"預計列印 {copies} 份 · {template.paper_size}",
        size=8.5,
        color="3F4B57",
        space_after=8,
    )
    if not template.official_layout:
        _docx_paragraph(document, "資料整理版", bold=True, size=13, color="0A73C9", space_after=2)
        _docx_paragraph(
            document,
            "此頁依公開要求整理填寫資料；若校方另提供正式表格，請將本頁內容轉入最新版正式表格。",
            size=8.5,
            color="3F4B57",
            space_after=8,
        )
    table = _docx_two_column_table(document, 45, 125)
    for field in template.fields:
        value = answer_for_field(field, request.profile, answers)
        label_cell, value_cell = table.add_row().cells
        label_cell.width, value_cell.width = Mm(45), Mm(125)
        _docx_shade(label_cell, "F3F7FA")
        _docx_cell(label_cell, field.label, bold=True, size=9.5, color="263442")
        _docx_cell(value_cell, _format_value(value))

    pictures: list[tuple[str, bytes]] = []
    pdf_attachments: list[_AttachmentPayload] = []
    for field in _attachment_fields_in_order(template):
        payloads, _ = _attachment_payloads(field, answer_for_field(field, request.profile, answers))
        for payload in payloads:
            if payload.media_type == "application/pdf":
                pdf_attachments.append(payload)
            else:
                pictures.append((payload.file_name, payload.raw))
    if pictures:
        _docx_paragraph(document, "照片附件", bold=True, size=13, color="0A73C9", space_after=4)
        for name, raw in pictures[:8]:
            try:
                document.add_picture(io.BytesIO(raw), width=Mm(70))
            except Exception:
                continue
            _docx_paragraph(document, name, size=8.5, color="3F4B57", space_after=6)
    if pdf_attachments:
        _docx_paragraph(document, "請另行附上的 PDF 附件", bold=True, size=13, color="0A73C9", space_after=2)
        _docx_paragraph(
            document,
            "Word 檔無法內嵌 PDF，列印時請依下列順序把這些檔案接在本文件後面。",
            size=8.5,
            color="3F4B57",
        )
        for index, payload in enumerate(pdf_attachments, start=1):
            _docx_paragraph(
                document,
                f"{index}. {payload.field_label}：{payload.file_name}（{payload.page_count} 頁）",
                size=9.5,
                space_after=2,
            )
    if template.signatures or template.stamps:
        _docx_paragraph(document, "列印後完成", bold=True, size=13, color="0A73C9", space_after=4)
        actions = _docx_two_column_table(document, 65, 105)
        for kind, labels in (("簽名", template.signatures), ("核章", template.stamps)):
            for label in labels:
                row = actions.add_row()
                row.height, row.height_rule = Mm(18), WD_ROW_HEIGHT_RULE.AT_LEAST
                row.cells[0].width, row.cells[1].width = Mm(65), Mm(105)
                _docx_cell(row.cells[0], f"{kind}｜{label}", bold=True, size=9.5, color="263442")
    _docx_paragraph(document, "", space_after=2)
    _docx_paragraph(document, f"官方來源：{template.source_url}", size=8.5, color="3F4B57", space_after=2)
    _docx_paragraph(
        document,
        f"範本版本：{template.version} · 最後檢查：{template.source_checked_at.astimezone().strftime('%Y/%m/%d')}",
        size=8.5,
        color="3F4B57",
        space_after=2,
    )
    _docx_paragraph(
        document,
        "下載、列印或修改這份文件不代表已送件、校方受理或錄取；送件前請再核對官方來源。",
        size=8.5,
        color="3F4B57",
    )
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _official_template_docx(
    template: ApplicationDocumentTemplate,
    request: ApplicationPacketRequest,
    raw_files_dir: Path,
) -> bytes | None:
    if not template.official_file_name:
        return None
    source = raw_files_dir / template.official_file_name
    if not source.exists():
        return None
    with tempfile.TemporaryDirectory(prefix="exchange-form-") as directory:
        filled = Path(directory) / "filled.docx"
        _fill_official_docx(template, request, source, filled)
        return filled.read_bytes()


def _word_file_stem(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z一-鿿_-]+", "-", value).strip("-") or "文件"


def generate_application_packet_docx(
    request: ApplicationPacketRequest,
    *,
    raw_files_dir: Path,
    review_key: bytes | None = None,
) -> ApplicationWordPacket:
    """Editable Word export with the same completeness and review gates as the PDF packet."""

    manifest = _downloadable_manifest(request, review_key=review_key)
    applicable = {template.id: template for template in templates_for_context(request.context)}
    documents: list[tuple[str, bytes]] = []
    for index, item in enumerate(manifest.items, start=1):
        template = applicable[item.template_id]
        content = (
            _official_template_docx(template, request, raw_files_dir)
            if template.official_layout
            else None
        ) or _generic_template_docx(template, request, item.copies)
        documents.append((f"{index:02d}-{_word_file_stem(item.title)}-列印{item.copies}份.docx", content))
    if len(documents) == 1:
        name, content = documents[0]
        return ApplicationWordPacket(content, "docx", _DOCX_MEDIA_TYPE, manifest, [name])
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, content in documents:
            bundle.writestr(name, content)
    return ApplicationWordPacket(
        archive.getvalue(),
        "zip",
        "application/zip",
        manifest,
        [name for name, _ in documents],
    )
