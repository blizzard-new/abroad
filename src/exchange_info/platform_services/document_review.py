"""Module 2: 文件健檢站 (Document Health Check & Human Annotation Service).

Combines:
- Step 1: Automated brochure compliance pre-check integrating
  `document_checker.check_document` with real Taiwan home-university writing rules
  from `study_plan_workbench` and `application_writing_guidance`.
- Step 2: Human annotation orders, checkout / bank-transfer confirmation,
  48-hour SLA tracking, structured paragraph annotations delivery, and optional
  post-delivery revision (for `full_package`).

Pricing (aligned with docs/user-interview-and-pricing-guide.md):
- `single_study_plan`: 單份讀書計畫深度健檢 — NT$399 (早鳥價), 48h SLA, no revision
- `full_package`: 中英文讀書計畫＋自傳全套健檢 — NT$699 (早鳥價), 48h SLA, includes 1 revision

Strict anti-fabrication contract (PRODUCT.md):
- Fresh store returns `[]` orders; never fabricates orders or brochure limits.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from ..application_writing_guidance import WRITING_RULES
from ..document_checker import check_document
from ..models import DocumentCheckIssue, DocumentCheckResult, utc_now
from ..redaction import redact_pii
from ..study_plan_workbench import (
    SIX_STEP_STUDY_PLAN_GUIDE,
    build_study_plan_workbench_payload,
)
from ..university_registry import UniversityProfile, resolve_university
from .store import load_state, mutate_state, normalize_user_key

ReviewPlanId = Literal["single_study_plan", "full_package"]
ReviewOrderStatus = Literal[
    "pending_payment",
    "paid_queued",
    "in_review",
    "delivered",
    "revision_requested",
]


class DocumentReviewPlan(BaseModel):
    plan_id: ReviewPlanId
    name: str
    price_ntd: int = Field(ge=0)
    pricing_badge: str = "早鳥價"
    sla_hours: int = Field(default=48, ge=1)
    includes_revision: bool = False
    max_revisions: int = Field(default=0, ge=0)
    description: str
    deliverables: list[str] = Field(default_factory=list)


REVIEW_PLANS: dict[ReviewPlanId, DocumentReviewPlan] = {
    "single_study_plan": DocumentReviewPlan(
        plan_id="single_study_plan",
        name="單份讀書計畫深度健檢",
        price_ntd=399,
        pricing_badge="早鳥價",
        sla_hours=48,
        includes_revision=False,
        max_revisions=0,
        description="針對單份讀書計畫進行母校簡章合規核對、第一志願選課真實性查核與逐段批註。",
        deliverables=[
            "母校簡章字數／頁數／評分權重合規檢查",
            "第一志願姊妹校擬修課程與資源真實性對照",
            "逐段批註與具體改寫建議書（48 小時內交件）",
        ],
    ),
    "full_package": DocumentReviewPlan(
        plan_id="full_package",
        name="中英文讀書計畫＋自傳全套健檢",
        price_ntd=699,
        pricing_badge="早鳥價",
        sla_hours=48,
        includes_revision=True,
        max_revisions=1,
        description="涵蓋中英文讀書計畫與自傳完整雙語邏輯潤飾，並附 1 次修改後複檢。",
        deliverables=[
            "母校簡章字數／頁數／評分權重合規檢查",
            "第一志願姊妹校擬修課程與資源真實性對照",
            "中英文讀書計畫＋自傳逐段批註與改寫示範",
            "附 1 次修改後 48 小時複檢服務",
        ],
    ),
}


def list_review_plans() -> list[DocumentReviewPlan]:
    return [REVIEW_PLANS["single_study_plan"], REVIEW_PLANS["full_package"]]


class BrochureConstraintSnapshot(BaseModel):
    school_id: str
    school_name: str
    document_type: str
    official_limit_summary: str
    rules: list[str] = Field(default_factory=list)
    min_chars: int | None = None
    max_chars: int | None = None
    max_a4_pages_hint: float | None = None
    estimated_chars_per_a4_page: int = 900
    scoring_weight_headline: str | None = None
    required_headings: list[str] = Field(default_factory=list)
    pitfall_alerts: list[str] = Field(default_factory=list)
    evidence: str | None = None
    source_url: str | None = None
    last_checked_at: str | None = None
    rules_verified: bool = True


class DocumentPrecheckResult(BaseModel):
    home_school_id: str
    home_school_name: str
    document_type: str
    source_kind: Literal["file_upload", "workbench_draft"]
    file_name: str
    base_check: DocumentCheckResult
    brochure_constraints: BrochureConstraintSnapshot
    estimated_a4_pages: float = Field(ge=0.0)
    brochure_compliance_score: int = Field(ge=0, le=100)
    brochure_passed: list[str] = Field(default_factory=list)
    brochure_issues: list[DocumentCheckIssue] = Field(default_factory=list)
    heading_coverage: dict[str, bool] = Field(default_factory=dict)
    missing_headings: list[str] = Field(default_factory=list)
    summary: str
    checked_at: datetime = Field(default_factory=utc_now)


class ReviewAnnotation(BaseModel):
    annotation_id: str = Field(default_factory=lambda: f"ann-{uuid4().hex[:8]}")
    section: str = Field(min_length=1, max_length=120)
    severity: Literal["critical", "suggestion", "praise"] = "suggestion"
    original_excerpt: str = Field(default="", max_length=600)
    comment: str = Field(min_length=1, max_length=1500)
    suggested_rewrite: str | None = Field(default=None, max_length=1500)


class DocumentReviewOrderCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    plan_id: ReviewPlanId
    home_school: str = Field(
        min_length=1,
        max_length=120,
        validation_alias=AliasChoices("home_school", "home_school_id"),
    )
    target_partners: list[str] = Field(default_factory=list, max_length=5)
    document_type: str = Field(default="study_plan", max_length=40)
    file_name: str | None = Field(default=None, max_length=255)
    draft_text: str | None = Field(default=None, max_length=80_000)
    draft_sections: dict[str, str] | None = None
    student_note: str = Field(default="", max_length=1000)
    payment_method: Literal["bank_transfer", "checkout_link"] = "bank_transfer"
    payment_reference: str | None = Field(default=None, max_length=120)

    @field_validator("home_school", "document_type", "student_note", mode="before")
    @classmethod
    def _clean_text(cls, value: Any) -> str:
        return "" if value is None else str(value).strip()

    @field_validator("target_partners", mode="before")
    @classmethod
    def _clean_partners(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return [str(item).strip() for item in value if str(item).strip()]


class DocumentReviewOrder(BaseModel):
    order_id: str
    user_key: str
    plan_id: ReviewPlanId
    plan_name: str
    price_ntd: int
    sla_hours: int = 48
    includes_revision: bool
    max_revisions: int
    revision_count: int = 0
    home_school_id: str
    home_school_name: str
    target_partners: list[str] = Field(default_factory=list)
    document_type: str
    source_kind: Literal["file_upload", "workbench_draft"]
    file_name: str
    draft_sha256: str
    draft_excerpt: str = ""
    student_note: str = ""
    precheck_snapshot: DocumentPrecheckResult
    status: ReviewOrderStatus
    payment_method: str = "bank_transfer"
    payment_reference: str | None = None
    created_at: datetime
    paid_at: datetime | None = None
    due_at: datetime | None = None
    review_started_at: datetime | None = None
    delivered_at: datetime | None = None
    reviewer_alias: str | None = None
    annotations: list[ReviewAnnotation] = Field(default_factory=list)
    summary_feedback: str | None = None
    brochure_compliance_score: int = Field(ge=0, le=100)
    revision_note: str | None = None
    revision_requested_at: datetime | None = None
    updated_at: datetime


# Heading label -> regex patterns used to detect section coverage in a draft
_STUDY_PLAN_HEADING_PATTERNS: tuple[tuple[str, str], ...] = (
    ("申請動機", r"動機|申請原因|為何想交換|學習背景|motivation|purpose|why\s+exchange"),
    ("選校理由", r"選校|選擇(?:該校|貴校|這間)|姊妹校|研究中心|實驗室|why\s+[a-z\s]{2,40}university|host\s+(?:school|university)"),
    ("研修目標", r"研修目標|學習目標|語言目標|專業目標|goal|objective"),
    ("修課與抵免規劃", r"修課|選課|預計修|課程|學分|抵免|ects|course|curriculum|syllabus"),
    ("預期成果", r"預期成果|具體產出|成果|產出|outcome|deliverable|expected\s+result"),
    ("返國後規劃", r"返國|回國|未來規劃|生涯|畢業專題|分享會|return|future|career"),
)

_AUTOBIOGRAPHY_HEADING_PATTERN = (
    "自傳／個人學經歷",
    r"自傳|成長背景|個人特質|學經歷|學習歷程|autobiography|personal\s+background",
)

_RETURN_REPORT_HEADING_PATTERNS: tuple[tuple[str, str], ...] = (
    ("修課與學習心得", r"修課|課程|學習心得|學分|course|academic"),
    ("當地生活與適應", r"生活|住宿|交通|文化|適應|life|housing|culture"),
    ("整體反思與給學弟妹建議", r"反思|心得|建議|學弟妹|reflection|advice"),
)

_CLICHE_PATTERNS = re.compile(
    r"開拓國際視野|拓展國際視野|體驗當地文化|增進獨立生活能力|從小嚮往出國|broaden\s+my\s+horizons",
    re.IGNORECASE,
)

_WORKBENCH_SECTION_TITLES: dict[str, str] = {
    section.field_id: section.heading for section in SIX_STEP_STUDY_PLAN_GUIDE
}


def _normalize_dt(value: datetime | None) -> datetime:
    current = value or utc_now()
    if current.tzinfo is None:
        return current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def _resolve_home_university(home_school: str | UniversityProfile | None) -> UniversityProfile:
    if isinstance(home_school, UniversityProfile):
        return home_school
    if home_school is None or not str(home_school).strip():
        resolved = resolve_university(None)
        assert resolved is not None
        return resolved
    uni = resolve_university(str(home_school).strip())
    if uni is None:
        raise ValueError(f"查無支援的臺灣母校：{home_school}")
    return uni


def _has_heading_match(text: str, pattern: str) -> bool:
    for match in re.finditer(pattern, text, re.IGNORECASE):
        prefix = text[max(0, match.start() - 20) : match.start()]
        if re.search(r"尚未(?:加入|填寫|撰寫|提供)?|未(?:加入|填寫|提供|包含)|缺少|沒有|待補", prefix):
            continue
        return True
    return False


def get_school_brochure_constraints(
    home_school: str | UniversityProfile | None,
    *,
    document_type: str = "study_plan",
) -> BrochureConstraintSnapshot:
    """Pull real home-university brochure constraints from workbench & writing guidance."""
    uni = _resolve_home_university(home_school)
    doc_type = (document_type or "study_plan").strip().lower()
    template_key = "return-report" if doc_type == "return_report" else "study-plan"

    workbench = build_study_plan_workbench_payload(uni)
    writing_rule = WRITING_RULES.get((uni.id, template_key))

    rules: list[str] = []
    if writing_rule is not None:
        rules = list(writing_rule.rules)
    elif workbench.pitfalls:
        rules = [
            p.format_and_limit
            for p in workbench.pitfalls
            if p.format_and_limit and p.format_and_limit.strip()
        ]
    if not rules and workbench.official_study_plan_limit_text:
        rules = [workbench.official_study_plan_limit_text]

    min_chars = (
        writing_rule.min_chars
        if writing_rule is not None and writing_rule.min_chars is not None
        else (workbench.min_chars if template_key == "study-plan" else None)
    )
    max_chars = (
        writing_rule.max_chars
        if writing_rule is not None and writing_rule.max_chars is not None
        else (workbench.max_chars if template_key == "study-plan" else None)
    )
    max_a4_pages_hint = (
        workbench.max_a4_pages_hint if template_key == "study-plan" else None
    )

    combined_rule_text = " ".join([workbench.official_study_plan_limit_text, *rules])
    if doc_type == "return_report":
        required_headings = [label for label, _ in _RETURN_REPORT_HEADING_PATTERNS]
    elif doc_type in {"study_plan", "full_package", "autobiography", "auto"}:
        required_headings = [label for label, _ in _STUDY_PLAN_HEADING_PATTERNS]
        if doc_type in {"full_package", "autobiography"} or "自傳" in combined_rule_text:
            required_headings.append(_AUTOBIOGRAPHY_HEADING_PATTERN[0])
    else:
        required_headings = []

    pitfall_alerts = [
        f"{p.badge_label}：{p.pitfall_title}"
        for p in workbench.pitfalls
        if p.pitfall_title
    ]

    rules_verified = bool(
        (writing_rule is not None and writing_rule.verified)
        or (
            template_key == "study-plan"
            and workbench.pitfalls
            and workbench.pitfalls[0].rule_id != f"{uni.id}-study-plan-guidelines"
        )
    )

    return BrochureConstraintSnapshot(
        school_id=uni.id,
        school_name=uni.school_name,
        document_type=doc_type,
        official_limit_summary=workbench.official_study_plan_limit_text,
        rules=rules,
        min_chars=min_chars,
        max_chars=max_chars,
        max_a4_pages_hint=max_a4_pages_hint,
        estimated_chars_per_a4_page=workbench.estimated_chars_per_a4_page,
        scoring_weight_headline=workbench.scoring_weight_headline,
        required_headings=required_headings,
        pitfall_alerts=pitfall_alerts,
        evidence=writing_rule.evidence if writing_rule else None,
        source_url=(
            (writing_rule.source_url if writing_rule and writing_rule.source_url else None)
            or workbench.source_url
        ),
        last_checked_at=(
            (writing_rule.last_checked_at if writing_rule and writing_rule.last_checked_at else None)
            or workbench.last_checked_at
        ),
        rules_verified=rules_verified,
    )


def _compose_workbench_draft(
    draft_text: str | None,
    draft_sections: dict[str, str] | None,
) -> str:
    parts: list[str] = []
    if draft_sections:
        for field_id, body in draft_sections.items():
            cleaned = (body or "").strip()
            if not cleaned:
                continue
            heading = _WORKBENCH_SECTION_TITLES.get(field_id, field_id)
            parts.append(f"【{heading}】\n{cleaned}")
    if draft_text and draft_text.strip():
        parts.append(draft_text.strip())
    return "\n\n".join(parts).strip()


def _checker_document_type(document_type: str) -> str:
    doc_type = (document_type or "auto").strip().lower()
    if doc_type in {"auto", "study_plan", "recommendation", "resume", "application_form", "other"}:
        return doc_type
    if doc_type in {"full_package", "autobiography"}:
        return "study_plan"
    return "other"


def run_document_precheck(
    *,
    home_school: str | UniversityProfile | None = None,
    document_type: str = "study_plan",
    file_name: str | None = None,
    content: bytes | None = None,
    draft_text: str | None = None,
    draft_sections: dict[str, str] | None = None,
    require_signature: bool = False,
    now: datetime | None = None,
) -> DocumentPrecheckResult:
    """Step 1: Automated document check combining `document_checker` + home-school rules."""
    uni = _resolve_home_university(home_school)
    requested_type = (document_type or "study_plan").strip().lower()
    constraints = get_school_brochure_constraints(uni, document_type=requested_type)

    if content is not None:
        source_kind: Literal["file_upload", "workbench_draft"] = "file_upload"
        resolved_file_name = (file_name or "uploaded-document.txt").strip() or "uploaded-document.txt"
        raw_bytes = content
    else:
        composed = _compose_workbench_draft(draft_text, draft_sections)
        if not composed:
            raise ValueError("請上傳文件檔案（PDF／DOCX／TXT）或貼上讀書計畫草稿文字。")
        source_kind = "workbench_draft"
        candidate_name = (file_name or f"{uni.id}-{requested_type}-draft.txt").strip()
        candidate_path = Path(candidate_name or f"{uni.id}-{requested_type}-draft.txt")
        resolved_file_name = (
            candidate_path.name
            if candidate_path.suffix.lower() == ".txt"
            else candidate_path.with_suffix(".txt").name
        )
        raw_bytes = composed.encode("utf-8")

    base_check = check_document(
        file_name=resolved_file_name,
        content=raw_bytes,
        document_type=_checker_document_type(requested_type),
        expected_word_limit=constraints.max_chars,
        require_signature=require_signature,
        use_ai=False,
    )

    # Extract full normalized text for brochure heading & cliché verification.
    if source_kind == "workbench_draft":
        full_text = raw_bytes.decode("utf-8", errors="ignore")
    else:
        ext = Path(resolved_file_name).suffix.lower()
        if ext == ".txt":
            full_text = raw_bytes.decode("utf-8-sig", errors="ignore")
        else:
            from ..document_checker import _extract_text

            full_text, _ = _extract_text(ext, raw_bytes)
    normalized_text = re.sub(r"\s+", " ", full_text).strip()

    brochure_passed: list[str] = []
    brochure_issues: list[DocumentCheckIssue] = []

    # 1. Minimum length check from home-school official rules
    if constraints.min_chars is not None:
        if base_check.word_count < constraints.min_chars:
            brochure_issues.append(
                DocumentCheckIssue(
                    severity="error",
                    code="brochure_min_chars",
                    title=f"未達{uni.short_name}簡章最低字數門檻",
                    detail=(
                        f"{uni.school_name}規定至少 {constraints.min_chars} 字，"
                        f"目前約 {base_check.word_count} 字，尚缺 {constraints.min_chars - base_check.word_count} 字。"
                    ),
                )
            )
        else:
            brochure_passed.append(
                f"已達{uni.short_name}簡章最低字數門檻（{base_check.word_count} / ≥{constraints.min_chars} 字）"
            )

    # 2. Maximum length check from home-school official rules
    if constraints.max_chars is not None:
        if base_check.word_count > constraints.max_chars:
            brochure_issues.append(
                DocumentCheckIssue(
                    severity="error",
                    code="brochure_max_chars",
                    title=f"超過{uni.short_name}簡章字數上限",
                    detail=(
                        f"{uni.school_name}規定上限 {constraints.max_chars} 字，"
                        f"目前約 {base_check.word_count} 字，請精簡 {base_check.word_count - constraints.max_chars} 字。"
                    ),
                )
            )
        else:
            brochure_passed.append(
                f"符合{uni.short_name}簡章字數上限（{base_check.word_count} / ≤{constraints.max_chars} 字）"
            )

    # 3. Page limit check (exact PDF page count or estimated A4 pages)
    chars_per_page = max(1, constraints.estimated_chars_per_a4_page)
    estimated_from_chars = round(base_check.character_count / float(chars_per_page), 2)
    is_pdf = Path(resolved_file_name).suffix.lower() == ".pdf"
    estimated_a4_pages = (
        float(base_check.page_count)
        if is_pdf and base_check.page_count > 0
        else max(0.1 if base_check.character_count else 0.0, estimated_from_chars)
    )

    if constraints.max_a4_pages_hint is not None:
        if is_pdf and base_check.page_count > constraints.max_a4_pages_hint:
            brochure_issues.append(
                DocumentCheckIssue(
                    severity="error",
                    code="brochure_page_limit",
                    title=f"超過{uni.short_name}簡章 A4 頁數上限",
                    detail=(
                        f"PDF 實測為 {base_check.page_count} 頁，超過{uni.short_name}簡章上限 "
                        f"{constraints.max_a4_pages_hint:g} 頁 A4（部分學校超頁內容將不予計分）。"
                    ),
                )
            )
        elif not is_pdf and estimated_from_chars > constraints.max_a4_pages_hint * 1.08:
            brochure_issues.append(
                DocumentCheckIssue(
                    severity="warning",
                    code="brochure_estimated_page_limit",
                    title=f"預估篇幅可能超過{uni.short_name} A4 頁數上限",
                    detail=(
                        f"依每頁約 {chars_per_page} 字估算目前約 {estimated_from_chars:.1f} 頁，"
                        f"{uni.short_name}建議／規定上限為 {constraints.max_a4_pages_hint:g} 頁 A4，匯出 PDF 前請留意排版。"
                    ),
                )
            )
        else:
            brochure_passed.append(
                f"篇幅落於{uni.short_name} A4 頁數參考範圍內（約 {estimated_a4_pages:g} / ≤{constraints.max_a4_pages_hint:g} 頁）"
            )

    # 4. Required / recommended headings coverage
    pattern_map: dict[str, str] = dict(_STUDY_PLAN_HEADING_PATTERNS)
    pattern_map[_AUTOBIOGRAPHY_HEADING_PATTERN[0]] = _AUTOBIOGRAPHY_HEADING_PATTERN[1]
    pattern_map.update(_RETURN_REPORT_HEADING_PATTERNS)

    heading_coverage: dict[str, bool] = {}
    missing_headings: list[str] = []
    for heading in constraints.required_headings:
        pattern = pattern_map.get(heading)
        covered = bool(pattern and _has_heading_match(normalized_text, pattern))
        heading_coverage[heading] = covered
        if covered:
            brochure_passed.append(f"已涵蓋必要段落：{heading}")
        else:
            missing_headings.append(heading)
            brochure_issues.append(
                DocumentCheckIssue(
                    severity="warning",
                    code="brochure_missing_heading",
                    title=f"缺少建議／必要段落：{heading}",
                    detail=f"建議補齊「{heading}」內容，使結構完整對齊{uni.short_name}審查重點。",
                )
            )

    # 5. Anti-cliché check (for study plans)
    if requested_type in {"study_plan", "full_package", "auto"} and _CLICHE_PATTERNS.search(normalized_text):
        brochure_issues.append(
            DocumentCheckIssue(
                severity="info",
                code="cliche_warning",
                title="偵測到常見罐頭語句",
                detail="建議將「開拓國際視野／體驗當地文化」等泛用語句，改為點名姊妹校具體課程、實驗室或可量化目標。",
            )
        )

    # 6. Bilingual check for full_package
    if requested_type == "full_package":
        has_chinese = bool(re.search(r"[\u4e00-\u9fff]", normalized_text))
        has_english = len(re.findall(r"[A-Za-z]{3,}", normalized_text)) >= 15
        if has_chinese and has_english:
            brochure_passed.append("已同時包含中文與英文內容（符合全套雙語檢查範圍）")
        else:
            brochure_issues.append(
                DocumentCheckIssue(
                    severity="warning",
                    code="bilingual_incomplete",
                    title="尚未完整包含中英文雙語內容",
                    detail="全套健檢涵蓋中英文讀書計畫與自傳；送交人工健檢前請確認雙語草稿皆已附上。",
                )
            )

    brochure_errors = sum(1 for item in brochure_issues if item.severity == "error")
    brochure_warnings = sum(1 for item in brochure_issues if item.severity == "warning")
    brochure_infos = sum(1 for item in brochure_issues if item.severity == "info")

    # Combine base completeness with brochure compliance without double-penalizing word_limit
    base_non_word_errors = sum(
        1 for item in base_check.issues if item.severity == "error" and item.code != "word_limit"
    )
    score = 100 - (base_non_word_errors + brochure_errors) * 20 - brochure_warnings * 8 - brochure_infos * 3
    brochure_compliance_score = max(0, min(100, min(score, base_check.completeness_score + 10)))

    if brochure_errors:
        summary = (
            f"{uni.short_name}規則快篩找到 {brochure_errors} 項簡章硬規定風險、"
            f"{brochure_warnings} 項內容建議補強。"
        )
    elif brochure_warnings:
        summary = f"{uni.short_name}格式門檻基本符合，另有 {brochure_warnings} 項段落或內容可再強化。"
    else:
        summary = f"已通過{uni.short_name}規則快篩，未發現明顯字數、頁數或段落缺漏。"

    return DocumentPrecheckResult(
        home_school_id=uni.id,
        home_school_name=uni.school_name,
        document_type=requested_type,
        source_kind=source_kind,
        file_name=base_check.file_name,
        base_check=base_check,
        brochure_constraints=constraints,
        estimated_a4_pages=round(estimated_a4_pages, 2),
        brochure_compliance_score=brochure_compliance_score,
        brochure_passed=brochure_passed,
        brochure_issues=brochure_issues,
        heading_coverage=heading_coverage,
        missing_headings=missing_headings,
        summary=summary,
        checked_at=_normalize_dt(now),
    )


# ── Step 2: Human Annotation Orders & 48h SLA Workflow ───────────────────────


def _record_to_order(record: dict[str, Any]) -> DocumentReviewOrder:
    return DocumentReviewOrder.model_validate(record)


def create_review_order(
    payload: DocumentReviewOrderCreate,
    *,
    user_key: str,
    file_content: bytes | None = None,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> DocumentReviewOrder:
    """Create a Step 2 human-annotation order with embedded Step 1 pre-check snapshot."""
    owner_key = normalize_user_key(user_key)
    if not owner_key:
        raise ValueError("建立文件健檢訂單需提供有效的使用者識別碼（user_key）。")

    plan = REVIEW_PLANS.get(payload.plan_id)
    if plan is None:
        raise ValueError(f"不支援的文件健檢方案：{payload.plan_id}")

    current = _normalize_dt(now)
    precheck = run_document_precheck(
        home_school=payload.home_school,
        document_type=payload.document_type,
        file_name=payload.file_name,
        content=file_content,
        draft_text=payload.draft_text,
        draft_sections=payload.draft_sections,
        now=current,
    )

    if file_content is not None:
        digest_bytes = file_content
    else:
        digest_bytes = _compose_workbench_draft(
            payload.draft_text, payload.draft_sections
        ).encode("utf-8")
    draft_sha256 = hashlib.sha256(digest_bytes).hexdigest()

    safe_excerpt = redact_pii(precheck.base_check.extracted_preview)
    order = DocumentReviewOrder(
        order_id=f"dr-{uuid4().hex[:12]}",
        user_key=owner_key,
        plan_id=plan.plan_id,
        plan_name=plan.name,
        price_ntd=plan.price_ntd,
        sla_hours=plan.sla_hours,
        includes_revision=plan.includes_revision,
        max_revisions=plan.max_revisions,
        revision_count=0,
        home_school_id=precheck.home_school_id,
        home_school_name=precheck.home_school_name,
        target_partners=list(payload.target_partners),
        document_type=precheck.document_type,
        source_kind=precheck.source_kind,
        file_name=precheck.file_name,
        draft_sha256=draft_sha256,
        draft_excerpt=safe_excerpt,
        student_note=payload.student_note,
        precheck_snapshot=precheck,
        status="pending_payment",
        payment_method=payload.payment_method,
        payment_reference=(payload.payment_reference or "").strip() or None,
        created_at=current,
        paid_at=None,
        due_at=None,
        review_started_at=None,
        delivered_at=None,
        reviewer_alias=None,
        annotations=[],
        summary_feedback=None,
        brochure_compliance_score=precheck.brochure_compliance_score,
        revision_note=None,
        revision_requested_at=None,
        updated_at=current,
    )

    def _append(state: dict[str, Any]) -> None:
        state["document_review_orders"].append(order.model_dump(mode="json"))

    mutate_state(data_dir, _append)
    return order


def confirm_order_payment(
    order_id: str,
    *,
    payment_reference: str,
    user_key: str | None = None,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> DocumentReviewOrder:
    """Confirm bank transfer / checkout reference and start the 48h delivery SLA."""
    cleaned_ref = (payment_reference or "").strip()
    if len(cleaned_ref) < 3:
        raise ValueError("請填寫有效的匯款帳號後五碼或結帳參考編號（至少 3 字元）。")

    current = _normalize_dt(now)
    requester = normalize_user_key(user_key) if user_key else ""

    def _mutate(state: dict[str, Any]) -> DocumentReviewOrder:
        orders: list[dict[str, Any]] = state["document_review_orders"]
        for idx, raw in enumerate(orders):
            if str(raw.get("order_id")) != order_id:
                continue
            if requester and normalize_user_key(raw.get("user_key")) != requester:
                raise PermissionError("無權操作其他使用者的文件健檢訂單。")
            if raw.get("status") != "pending_payment":
                raise ValueError(f"訂單目前狀態為 {raw.get('status')}，無法重複確認付款。")
            sla_hours = int(raw.get("sla_hours") or 48)
            due_at = current + timedelta(hours=sla_hours)
            updated = dict(raw)
            updated["status"] = "paid_queued"
            updated["payment_reference"] = cleaned_ref
            updated["paid_at"] = current.isoformat()
            updated["due_at"] = due_at.isoformat()
            updated["updated_at"] = current.isoformat()
            order = _record_to_order(updated)
            orders[idx] = order.model_dump(mode="json")
            return order
        raise KeyError(f"找不到文件健檢訂單：{order_id}")

    return mutate_state(data_dir, _mutate)


def start_order_review(
    order_id: str,
    *,
    reviewer_alias: str = "UniWay 資深文件健檢師",
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> DocumentReviewOrder:
    """Transition a paid or revision-requested order to `in_review`."""
    current = _normalize_dt(now)
    alias = (reviewer_alias or "").strip() or "UniWay 資深文件健檢師"

    def _mutate(state: dict[str, Any]) -> DocumentReviewOrder:
        orders: list[dict[str, Any]] = state["document_review_orders"]
        for idx, raw in enumerate(orders):
            if str(raw.get("order_id")) != order_id:
                continue
            if raw.get("status") not in {"paid_queued", "revision_requested"}:
                raise ValueError(f"訂單目前狀態為 {raw.get('status')}，尚未完成付款或已結案。")
            updated = dict(raw)
            updated["status"] = "in_review"
            updated["reviewer_alias"] = alias
            updated["review_started_at"] = current.isoformat()
            updated["updated_at"] = current.isoformat()
            order = _record_to_order(updated)
            orders[idx] = order.model_dump(mode="json")
            return order
        raise KeyError(f"找不到文件健檢訂單：{order_id}")

    return mutate_state(data_dir, _mutate)


def deliver_order_review(
    order_id: str,
    *,
    annotations: Sequence[ReviewAnnotation | dict[str, Any]],
    summary_feedback: str,
    brochure_compliance_score: int,
    reviewer_alias: str | None = None,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> DocumentReviewOrder:
    """Deliver human reviewer annotations and mark the order `delivered`."""
    cleaned_summary = (summary_feedback or "").strip()
    if not cleaned_summary:
        raise ValueError("交件時必須填寫總評建議（summary_feedback）。")
    if not (0 <= int(brochure_compliance_score) <= 100):
        raise ValueError("brochure_compliance_score 必須介於 0 到 100 之間。")
    validated_annotations = [
        ann if isinstance(ann, ReviewAnnotation) else ReviewAnnotation.model_validate(ann)
        for ann in annotations
    ]
    if not validated_annotations:
        raise ValueError("交件時至少須附帶 1 筆逐段批註（annotations）。")

    current = _normalize_dt(now)

    def _mutate(state: dict[str, Any]) -> DocumentReviewOrder:
        orders: list[dict[str, Any]] = state["document_review_orders"]
        for idx, raw in enumerate(orders):
            if str(raw.get("order_id")) != order_id:
                continue
            if raw.get("status") not in {"paid_queued", "in_review", "revision_requested"}:
                raise ValueError(f"訂單目前狀態為 {raw.get('status')}，無法進行審閱交件。")
            updated = dict(raw)
            updated["status"] = "delivered"
            updated["annotations"] = [a.model_dump(mode="json") for a in validated_annotations]
            updated["summary_feedback"] = cleaned_summary
            updated["brochure_compliance_score"] = int(brochure_compliance_score)
            updated["delivered_at"] = current.isoformat()
            if reviewer_alias and reviewer_alias.strip():
                updated["reviewer_alias"] = reviewer_alias.strip()
            elif not updated.get("reviewer_alias"):
                updated["reviewer_alias"] = "UniWay 資深文件健檢師"
            updated["updated_at"] = current.isoformat()
            order = _record_to_order(updated)
            orders[idx] = order.model_dump(mode="json")
            return order
        raise KeyError(f"找不到文件健檢訂單：{order_id}")

    return mutate_state(data_dir, _mutate)


def request_order_revision(
    order_id: str,
    *,
    user_key: str,
    revision_note: str,
    revised_draft_text: str | None = None,
    revised_file_name: str | None = None,
    revised_file_content: bytes | None = None,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
) -> DocumentReviewOrder:
    """Request post-delivery revision (only available on `full_package`)."""
    requester = normalize_user_key(user_key)
    cleaned_note = (revision_note or "").strip()
    if not cleaned_note:
        raise ValueError("申請複檢時請說明本次修改重點（revision_note）。")
    current = _normalize_dt(now)

    def _mutate(state: dict[str, Any]) -> DocumentReviewOrder:
        orders: list[dict[str, Any]] = state["document_review_orders"]
        for idx, raw in enumerate(orders):
            if str(raw.get("order_id")) != order_id:
                continue
            if normalize_user_key(raw.get("user_key")) != requester:
                raise PermissionError("無權對其他使用者的訂單提出複檢申請。")
            if raw.get("status") != "delivered":
                raise ValueError("僅有已交件（delivered）的訂單可提出複檢申請。")
            if not raw.get("includes_revision"):
                raise ValueError("單份讀書計畫健檢方案不含修改後複檢，全套健檢方案始含 1 次複檢。")
            rev_count = int(raw.get("revision_count") or 0)
            max_rev = int(raw.get("max_revisions") or 0)
            if rev_count >= max_rev:
                raise ValueError("本訂單的複檢次數已使用完畢。")

            updated = dict(raw)
            if revised_file_content is not None or (revised_draft_text and revised_draft_text.strip()):
                new_precheck = run_document_precheck(
                    home_school=str(raw.get("home_school_id")),
                    document_type=str(raw.get("document_type") or "study_plan"),
                    file_name=revised_file_name or str(raw.get("file_name") or "revised-draft.txt"),
                    content=revised_file_content,
                    draft_text=revised_draft_text,
                    now=current,
                )
                updated["precheck_snapshot"] = new_precheck.model_dump(mode="json")
                updated["file_name"] = new_precheck.file_name
                updated["source_kind"] = new_precheck.source_kind
                digest_src = (
                    revised_file_content
                    if revised_file_content is not None
                    else revised_draft_text.strip().encode("utf-8")
                )
                updated["draft_sha256"] = hashlib.sha256(digest_src).hexdigest()
                updated["draft_excerpt"] = redact_pii(new_precheck.base_check.extracted_preview)

            sla_hours = int(raw.get("sla_hours") or 48)
            updated["status"] = "revision_requested"
            updated["revision_count"] = rev_count + 1
            updated["revision_note"] = cleaned_note
            updated["revision_requested_at"] = current.isoformat()
            updated["due_at"] = (current + timedelta(hours=sla_hours)).isoformat()
            updated["updated_at"] = current.isoformat()
            order = _record_to_order(updated)
            orders[idx] = order.model_dump(mode="json")
            return order
        raise KeyError(f"找不到文件健檢訂單：{order_id}")

    return mutate_state(data_dir, _mutate)


def list_review_orders(
    *,
    user_key: str | None = None,
    status: str | None = None,
    data_dir: Path | str | None = None,
) -> list[DocumentReviewOrder]:
    """List persisted document review orders (strictly `[]` when empty)."""
    state = load_state(data_dir)
    target_user = normalize_user_key(user_key) if user_key else ""
    target_status = (status or "").strip().casefold()

    results: list[DocumentReviewOrder] = []
    for raw in state["document_review_orders"]:
        if target_user and normalize_user_key(raw.get("user_key")) != target_user:
            continue
        if target_status and str(raw.get("status") or "").casefold() != target_status:
            continue
        results.append(_record_to_order(raw))
    results.sort(key=lambda item: item.created_at, reverse=True)
    return results


def get_review_order(
    order_id: str,
    *,
    user_key: str | None = None,
    data_dir: Path | str | None = None,
) -> DocumentReviewOrder | None:
    requester = normalize_user_key(user_key) if user_key else ""
    state = load_state(data_dir)
    for raw in state["document_review_orders"]:
        if str(raw.get("order_id")) != order_id:
            continue
        if requester and normalize_user_key(raw.get("user_key")) != requester:
            raise PermissionError("無權查看其他使用者的文件健檢訂單。")
        return _record_to_order(raw)
    return None


__all__ = [
    "REVIEW_PLANS",
    "BrochureConstraintSnapshot",
    "DocumentPrecheckResult",
    "DocumentReviewOrder",
    "DocumentReviewOrderCreate",
    "DocumentReviewPlan",
    "ReviewAnnotation",
    "ReviewOrderStatus",
    "ReviewPlanId",
    "confirm_order_payment",
    "create_review_order",
    "deliver_order_review",
    "get_review_order",
    "get_school_brochure_constraints",
    "list_review_orders",
    "list_review_plans",
    "request_order_revision",
    "run_document_precheck",
    "start_order_review",
]
