"""FastAPI route registration for the 7 UniWay platform service modules + HTML surfaces (/services, /oia, /login)."""
from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .comeback_plan import ComebackPlanRequest, ComebackPlanResponse, generate_comeback_plan
from .credit_map import (
    CreditMapQueryResult,
    CreditTransferCase,
    CreditTransferCaseCreate,
    CreditTransferDecision,
    export_credit_map_csv,
    get_credit_transfer_case,
    query_credit_transfer_cases,
    submit_credit_transfer_case,
)
from .document_review import (
    DocumentPrecheckResult,
    DocumentReviewOrder,
    DocumentReviewOrderCreate,
    DocumentReviewPlan,
    ReviewAnnotation,
    confirm_order_payment,
    create_review_order,
    deliver_order_review,
    get_review_order,
    list_review_orders,
    list_review_plans,
    request_order_revision,
    run_document_precheck,
    start_order_review,
)
from .mentor_booking import (
    BookingStatus,
    MentorBooking,
    MentorBookingCreate,
    MentorProfile,
    MentorProfileCreate,
    create_mentor_booking,
    get_mentor_booking,
    list_mentor_bookings,
    list_mentors,
    post_booking_message,
    register_mentor,
    transition_mentor_booking_status,
)
from .oia_portal import (
    AnonymousSignalReceipt,
    OiaBrochureEntry,
    OiaBrochureUpdateCreate,
    OiaDashboardResponse,
    OiaRevisionRecord,
    get_oia_dashboard,
    record_anonymous_oia_signal,
    upsert_oia_brochure_update,
)
from .shell_market import (
    ShellCategory,
    ShellInquiry,
    ShellInquiryCreate,
    ShellListing,
    ShellListingCreate,
    ShellListingKind,
    ShellMarketQueryResult,
    create_shell_inquiry,
    create_shell_listing,
    get_shell_listing,
    list_shell_inquiries,
    list_shell_listings,
)
from .store import (
    SeasonPassEntitlement,
    create_or_activate_season_pass,
    get_season_pass_status,
    has_active_season_pass,
    infer_school_from_email,
    is_verified_school_email,
)
from .survival_pack import (
    SurvivalPackRequest,
    SurvivalPackResponse,
    SurvivalTaskToggleResult,
    build_survival_pack,
    toggle_survival_task,
)
from ..university_registry import resolve_university

SURVIVAL_GUEST_COOKIE = "uniway_survival_sid"


class SeasonPassCheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    payment_method: str = Field(default="bank_transfer", max_length=40)
    payment_reference: str | None = Field(default=None, max_length=80)
    activate_immediately: bool = True


class DocumentPrecheckJsonRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    home_school: str = Field(default="cgu", max_length=80)
    document_type: str = Field(default="study_plan", max_length=40)
    file_name: str = Field(default="draft.txt", max_length=160)
    draft_text: str | None = Field(default=None, max_length=100_000)
    draft_sections: dict[str, str] | None = None
    require_signature: bool = False


class OrderPaymentConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    payment_reference: str = Field(min_length=2, max_length=80)


class OrderReviewDeliverRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    annotations: list[ReviewAnnotation] = Field(default_factory=list)
    summary_feedback: str = Field(min_length=4, max_length=4000)
    brochure_compliance_score: int = Field(ge=0, le=100)
    reviewer_alias: str | None = Field(default=None, max_length=80)


class OrderRevisionRequestBody(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    revision_note: str = Field(min_length=4, max_length=2000)
    revised_draft_text: str | None = Field(default=None, max_length=100_000)
    revised_file_name: str | None = Field(default=None, max_length=160)


class MentorBookingStatusRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    status: BookingStatus
    reason: str | None = Field(default=None, max_length=300)


class MentorBookingMessageRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    sender_role: Literal["student", "mentor"] = "student"
    sender_alias: str | None = Field(default=None, max_length=60)
    body: str = Field(min_length=1, max_length=1000)


class OiaSignalCreateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    kind: Literal["faq", "document_gap"]
    category: str = Field(min_length=2, max_length=64)


class OiaUpdateResponse(BaseModel):
    entry: OiaBrochureEntry
    revision: OiaRevisionRecord


class SurvivalTaskToggleRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    completed: bool | None = None


def _account_has_verified_school_email(account: Any) -> bool:
    if account is None:
        return False
    email = getattr(account, "email", None)
    if not email or not is_verified_school_email(email):
        return False
    return bool(getattr(account, "school_email_verified", False) or getattr(account, "email_verified", False))


def _survival_user_key(request: Request, response: Response, account: Any) -> str:
    if account is not None and getattr(account, "id", None):
        return str(account.id)
    existing = request.cookies.get(SURVIVAL_GUEST_COOKIE, "").strip()
    if existing and len(existing) <= 64 and existing.replace("-", "").replace("_", "").isalnum():
        return f"guest:{existing}"
    token = secrets.token_urlsafe(18)
    response.set_cookie(
        SURVIVAL_GUEST_COOKIE,
        token,
        max_age=60 * 60 * 24 * 90,
        httponly=True,
        samesite="lax",
    )
    return f"guest:{token}"


def _record_precheck_document_gaps(home_school_id: str, result: DocumentPrecheckResult, data_dir: Path) -> None:
    """Feed strictly anonymous issue-category counts into the school's OIA dashboard (zero PII)."""
    seen_codes: set[str] = set()
    for issue in (*result.brochure_issues, *result.base_check.issues):
        code = str(getattr(issue, "code", "") or "").strip()
        if code and code not in seen_codes:
            seen_codes.add(code)
            try:
                record_anonymous_oia_signal(home_school_id, "document_gap", code, data_dir=data_dir)
            except ValueError:
                continue


def register_platform_services_routes(
    app: FastAPI,
    *,
    data_dir: Path,
    static_dir: Path,
    authenticated_account: Callable[[Request], tuple[Any, Any]],
    authenticated_content_admin: Callable[[Request], tuple[Any, Any]],
    optional_account: Callable[[Request], Any],
) -> None:
    """Mount HTML surfaces (/services, /oia, /login) and REST endpoints (/api/services/*)."""

    def _is_admin(request: Request) -> bool:
        try:
            authenticated_content_admin(request)
            return True
        except HTTPException:
            return False

    # ------------------------------------------------------------------
    # HTML pages of their own (OIA portal, login) and the old services address
    # ------------------------------------------------------------------
    @app.get("/services", include_in_schema=False)
    def services_page(request: Request) -> RedirectResponse:
        """The services moved into the app. Browsers carry the fragment over, so /services#credit-map opens that page."""
        query = f"?{request.url.query}" if request.url.query else ""
        return RedirectResponse(f"/{query}", status_code=308)

    @app.get("/oia", include_in_schema=False)
    def oia_portal_page() -> FileResponse:
        return FileResponse(static_dir / "oia.html", headers={"Cache-Control": "no-cache"})

    @app.get("/login", include_in_schema=False)
    def aerie_login_page() -> FileResponse:
        return FileResponse(static_dir / "login.html", headers={"Cache-Control": "no-cache"})

    # ------------------------------------------------------------------
    # Season Pass (申請季通行證 NT$490 / 120 天)
    # ------------------------------------------------------------------
    @app.get("/api/services/season-pass", response_model=SeasonPassEntitlement)
    def api_get_season_pass(request: Request) -> SeasonPassEntitlement:
        account = optional_account(request)
        user_key = account.id if account else None
        return get_season_pass_status(user_key, data_dir=data_dir)

    @app.post("/api/services/season-pass/checkout", response_model=SeasonPassEntitlement)
    def api_checkout_season_pass(
        payload: SeasonPassCheckoutRequest,
        request: Request,
    ) -> SeasonPassEntitlement:
        account, _ = authenticated_account(request)
        try:
            return create_or_activate_season_pass(
                account.id,
                payment_reference=payload.payment_reference,
                payment_method=payload.payment_method,
                activate_immediately=payload.activate_immediately,
                data_dir=data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # 1. 學分抵免地圖 (Credit Transfer Map)
    # ------------------------------------------------------------------
    @app.get("/api/services/credit-map", response_model=CreditMapQueryResult)
    def api_list_credit_map(
        request: Request,
        home_school: str | None = Query(default=None),
        department: str | None = Query(default=None),
        partner_school: str | None = Query(default=None),
        partner_country: str | None = Query(default=None),
        decision: CreditTransferDecision | None = Query(default=None),
        q: str | None = Query(default=None),
    ) -> CreditMapQueryResult:
        account = optional_account(request)
        user_key = account.id if account else None
        is_pass = has_active_season_pass(user_key, data_dir=data_dir) or _is_admin(request)
        return query_credit_transfer_cases(
            home_school=home_school,
            department=department,
            partner_school=partner_school,
            partner_country=partner_country,
            decision=decision,
            q=q,
            has_season_pass=is_pass,
            viewer_user_key=user_key,
            data_dir=data_dir,
        )

    @app.get("/api/services/credit-map/export.csv", response_class=PlainTextResponse)
    def api_export_credit_map_csv(
        request: Request,
        home_school: str | None = Query(default=None),
        department: str | None = Query(default=None),
        partner_school: str | None = Query(default=None),
        partner_country: str | None = Query(default=None),
        decision: CreditTransferDecision | None = Query(default=None),
        q: str | None = Query(default=None),
    ) -> PlainTextResponse:
        account, _ = authenticated_account(request)
        is_pass = has_active_season_pass(account.id, data_dir=data_dir) or _is_admin(request)
        try:
            csv_body = export_credit_map_csv(
                has_season_pass=is_pass,
                viewer_user_key=account.id,
                home_school=home_school,
                department=department,
                partner_school=partner_school,
                partner_country=partner_country,
                decision=decision,
                q=q,
                data_dir=data_dir,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return PlainTextResponse(
            content="\ufeff" + csv_body,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="uniway-credit-transfer-map.csv"'},
        )

    @app.get("/api/services/credit-map/{case_id}", response_model=CreditTransferCase)
    def api_get_credit_case(case_id: str, request: Request) -> CreditTransferCase:
        account = optional_account(request)
        user_key = account.id if account else None
        is_pass = has_active_season_pass(user_key, data_dir=data_dir) or _is_admin(request)
        case = get_credit_transfer_case(
            case_id,
            has_season_pass=is_pass,
            viewer_user_key=user_key,
            data_dir=data_dir,
        )
        if case is None:
            raise HTTPException(status_code=404, detail="找不到這筆學分抵免案例。")
        return case

    @app.post("/api/services/credit-map", response_model=CreditTransferCase, status_code=201)
    def api_create_credit_case(
        payload: CreditTransferCaseCreate,
        request: Request,
    ) -> CreditTransferCase:
        account, _ = authenticated_account(request)
        try:
            return submit_credit_transfer_case(
                payload,
                account_email=account.email,
                account_email_verified=bool(account.email_verified or account.school_email_verified),
                user_key=account.id,
                data_dir=data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # 2. 文件健檢站 (Document Review Station — Rules + Human 48h SLA)
    # ------------------------------------------------------------------
    @app.get("/api/services/document-review/plans", response_model=list[DocumentReviewPlan])
    def api_list_document_review_plans() -> list[DocumentReviewPlan]:
        return list_review_plans()

    @app.post("/api/services/document-review/precheck", response_model=DocumentPrecheckResult)
    async def api_document_review_precheck(request: Request) -> DocumentPrecheckResult:
        content_type = (request.headers.get("content-type") or "").lower()
        try:
            if "multipart/form-data" in content_type:
                form = await request.form()
                upload = form.get("file")
                home_school = str(form.get("home_school") or "cgu")
                document_type = str(form.get("document_type") or "study_plan")
                require_sig = str(form.get("require_signature") or "").lower() in {"1", "true", "yes"}
                if upload is not None and hasattr(upload, "read"):
                    raw_bytes = await upload.read()
                    file_name = getattr(upload, "filename", None) or "upload.txt"
                    result = run_document_precheck(
                        home_school=home_school,
                        document_type=document_type,
                        file_name=file_name,
                        content=raw_bytes,
                        require_signature=require_sig,
                    )
                else:
                    draft_text = str(form.get("draft_text") or "")
                    result = run_document_precheck(
                        home_school=home_school,
                        document_type=document_type,
                        file_name="draft.txt",
                        draft_text=draft_text,
                        require_signature=require_sig,
                    )
            else:
                body = await request.body()
                parsed = DocumentPrecheckJsonRequest.model_validate(json.loads(body or b"{}"))
                result = run_document_precheck(
                    home_school=parsed.home_school,
                    document_type=parsed.document_type,
                    file_name=parsed.file_name,
                    draft_text=parsed.draft_text,
                    draft_sections=parsed.draft_sections,
                    require_signature=parsed.require_signature,
                )
        except (ValueError, ValidationError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        _record_precheck_document_gaps(result.home_school_id, result, data_dir)
        return result

    @app.get("/api/services/document-review/orders", response_model=list[DocumentReviewOrder])
    def api_list_document_review_orders(
        request: Request,
        status: str | None = Query(default=None),
    ) -> list[DocumentReviewOrder]:
        account, _ = authenticated_account(request)
        if _is_admin(request):
            return list_review_orders(status=status, data_dir=data_dir)
        return list_review_orders(user_key=account.id, status=status, data_dir=data_dir)

    @app.post("/api/services/document-review/orders", response_model=DocumentReviewOrder, status_code=201)
    def api_create_document_review_order(
        payload: DocumentReviewOrderCreate,
        request: Request,
    ) -> DocumentReviewOrder:
        account, _ = authenticated_account(request)
        try:
            order = create_review_order(payload, user_key=account.id, data_dir=data_dir)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if order.precheck_snapshot is not None:
            _record_precheck_document_gaps(order.home_school_id, order.precheck_snapshot, data_dir)
        return order

    @app.post("/api/services/document-review/orders/{order_id}/confirm-payment", response_model=DocumentReviewOrder)
    def api_confirm_document_review_payment(
        order_id: str,
        payload: OrderPaymentConfirmRequest,
        request: Request,
    ) -> DocumentReviewOrder:
        account, _ = authenticated_account(request)
        owner_filter = None if _is_admin(request) else account.id
        try:
            return confirm_order_payment(
                order_id,
                payment_reference=payload.payment_reference,
                user_key=owner_filter,
                data_dir=data_dir,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/services/document-review/orders/{order_id}/start", response_model=DocumentReviewOrder)
    def api_start_document_review(
        order_id: str,
        request: Request,
    ) -> DocumentReviewOrder:
        admin_account, _ = authenticated_content_admin(request)
        try:
            return start_order_review(
                order_id,
                reviewer_alias=admin_account.display_name or "UniWay 資深文件健檢師",
                data_dir=data_dir,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/services/document-review/orders/{order_id}/deliver", response_model=DocumentReviewOrder)
    def api_deliver_document_review(
        order_id: str,
        payload: OrderReviewDeliverRequest,
        request: Request,
    ) -> DocumentReviewOrder:
        admin_account, _ = authenticated_content_admin(request)
        try:
            return deliver_order_review(
                order_id,
                annotations=payload.annotations,
                summary_feedback=payload.summary_feedback,
                brochure_compliance_score=payload.brochure_compliance_score,
                reviewer_alias=payload.reviewer_alias or admin_account.display_name or "UniWay 資深文件健檢師",
                data_dir=data_dir,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/services/document-review/orders/{order_id}/revision", response_model=DocumentReviewOrder)
    def api_request_document_review_revision(
        order_id: str,
        payload: OrderRevisionRequestBody,
        request: Request,
    ) -> DocumentReviewOrder:
        account, _ = authenticated_account(request)
        try:
            return request_order_revision(
                order_id,
                user_key=account.id,
                revision_note=payload.revision_note,
                revised_draft_text=payload.revised_draft_text,
                revised_file_name=payload.revised_file_name,
                data_dir=data_dir,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/services/document-review/orders/{order_id}", response_model=DocumentReviewOrder)
    def api_get_document_review_order(order_id: str, request: Request) -> DocumentReviewOrder:
        account, _ = authenticated_account(request)
        owner_filter = None if _is_admin(request) else account.id
        order = get_review_order(order_id, user_key=owner_filter, data_dir=data_dir)
        if order is None:
            raise HTTPException(status_code=404, detail="找不到這筆文件健檢訂單。")
        return order

    # ------------------------------------------------------------------
    # 3. 換殼市集 (Shell Swap Marketplace — Verified School Email Only, No Escrow)
    # ------------------------------------------------------------------
    @app.get("/api/services/shell-market", response_model=ShellMarketQueryResult)
    def api_list_shell_market(
        partner_country: str | None = Query(default=None),
        partner_school: str | None = Query(default=None),
        category: ShellCategory | None = Query(default=None),
        listing_kind: ShellListingKind | None = Query(default=None),
        home_school: str | None = Query(default=None),
        q: str | None = Query(default=None),
    ) -> ShellMarketQueryResult:
        return list_shell_listings(
            partner_country=partner_country,
            partner_school=partner_school,
            category=category,
            listing_kind=listing_kind,
            home_school=home_school,
            q=q,
            data_dir=data_dir,
        )

    @app.post("/api/services/shell-market", response_model=ShellListing, status_code=201)
    def api_create_shell_listing(
        payload: ShellListingCreate,
        request: Request,
    ) -> ShellListing:
        account, _ = authenticated_account(request)
        try:
            return create_shell_listing(
                payload,
                account_email=account.email,
                account_email_verified=bool(account.email_verified or account.school_email_verified),
                user_key=account.id,
                is_partner_admin=_is_admin(request),
                data_dir=data_dir,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/services/shell-market/{listing_id}/inquire", response_model=ShellInquiry, status_code=201)
    def api_inquire_shell_listing(
        listing_id: str,
        payload: ShellInquiryCreate,
        request: Request,
    ) -> ShellInquiry:
        account, _ = authenticated_account(request)
        try:
            return create_shell_inquiry(
                listing_id,
                payload,
                account_email=account.email,
                account_email_verified=bool(account.email_verified or account.school_email_verified),
                user_key=account.id,
                data_dir=data_dir,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/services/shell-market/{listing_id}/inquiries", response_model=list[ShellInquiry])
    def api_list_shell_inquiries(listing_id: str, request: Request) -> list[ShellInquiry]:
        authenticated_account(request)
        listing = get_shell_listing(listing_id, data_dir=data_dir)
        if listing is None:
            raise HTTPException(status_code=404, detail="找不到這筆換殼市集刊登。")
        return list_shell_inquiries(listing_id, data_dir=data_dir)

    # ------------------------------------------------------------------
    # 4. 落選復活計畫 (Comeback Plan)
    # ------------------------------------------------------------------
    @app.post("/api/services/comeback-plan/generate", response_model=ComebackPlanResponse)
    def api_generate_comeback_plan(payload: ComebackPlanRequest) -> ComebackPlanResponse:
        try:
            return generate_comeback_plan(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # 5. 學長姐領航 (Cross-School Alumni Mentor Booking — 15–20% Commission)
    # ------------------------------------------------------------------
    @app.get("/api/services/mentors", response_model=list[MentorProfile])
    def api_list_mentors(
        partner_school: str | None = Query(default=None),
        partner_country: str | None = Query(default=None),
        home_school: str | None = Query(default=None),
        topic: str | None = Query(default=None),
        q: str | None = Query(default=None),
        only_available: bool = Query(default=False),
    ) -> list[MentorProfile]:
        return list_mentors(
            partner_school=partner_school,
            partner_country=partner_country,
            home_school=home_school,
            topic=topic,
            q=q,
            only_available=only_available,
            data_dir=data_dir,
        )

    @app.post("/api/services/mentors", response_model=MentorProfile, status_code=201)
    def api_register_mentor(
        payload: MentorProfileCreate,
        request: Request,
    ) -> MentorProfile:
        account, _ = authenticated_account(request)
        try:
            return register_mentor(
                payload,
                account_email=account.email,
                account_email_verified=bool(account.email_verified or account.school_email_verified),
                data_dir=data_dir,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/services/mentors/bookings", response_model=list[MentorBooking])
    def api_list_mentor_bookings(
        request: Request,
        status: BookingStatus | None = Query(default=None),
    ) -> list[MentorBooking]:
        account, _ = authenticated_account(request)
        if _is_admin(request):
            return list_mentor_bookings(status=status, data_dir=data_dir)
        return list_mentor_bookings(student_user_id=account.id, status=status, data_dir=data_dir)

    @app.post("/api/services/mentors/{mentor_id}/book", response_model=MentorBooking, status_code=201)
    def api_book_mentor(
        mentor_id: str,
        payload: MentorBookingCreate,
        request: Request,
    ) -> MentorBooking:
        account, _ = authenticated_account(request)
        try:
            return create_mentor_booking(
                mentor_id,
                payload,
                student_user_id=account.id,
                data_dir=data_dir,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/services/mentors/bookings/{booking_id}/status", response_model=MentorBooking)
    def api_update_mentor_booking_status(
        booking_id: str,
        payload: MentorBookingStatusRequest,
        request: Request,
    ) -> MentorBooking:
        account, _ = authenticated_account(request)
        existing = get_mentor_booking(booking_id, data_dir=data_dir)
        if existing is None:
            raise HTTPException(status_code=404, detail="找不到這筆學長姐諮詢預約。")
        if existing.student_user_id != account.id and not _is_admin(request):
            raise HTTPException(status_code=403, detail="僅預約本人或平台管理員可變更此預約狀態。")
        try:
            return transition_mentor_booking_status(
                booking_id,
                payload.status,
                reason=payload.reason,
                data_dir=data_dir,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/services/mentors/bookings/{booking_id}/messages", response_model=MentorBooking)
    def api_post_mentor_booking_message(
        booking_id: str,
        payload: MentorBookingMessageRequest,
        request: Request,
    ) -> MentorBooking:
        account, _ = authenticated_account(request)
        existing = get_mentor_booking(booking_id, data_dir=data_dir)
        if existing is None:
            raise HTTPException(status_code=404, detail="找不到這筆學長姐諮詢預約。")
        if existing.student_user_id != account.id and not _is_admin(request):
            raise HTTPException(status_code=403, detail="僅參與該預約的帳號可傳送站內訊息。")
        try:
            return post_booking_message(
                booking_id,
                sender_role=payload.sender_role,
                sender_alias=payload.sender_alias or account.display_name or "預約同學",
                body=payload.body,
                data_dir=data_dir,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # 6. 國際處後台 (OIA Institutional Portal — CGU Pilot + All 66+ Schools)
    # ------------------------------------------------------------------
    @app.get("/api/services/oia/{school_id}/dashboard", response_model=OiaDashboardResponse)
    def api_get_oia_dashboard(school_id: str) -> OiaDashboardResponse:
        try:
            return get_oia_dashboard(school_id, data_dir=data_dir)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/services/oia/{school_id}/updates", response_model=OiaUpdateResponse)
    def api_upsert_oia_update(
        school_id: str,
        payload: OiaBrochureUpdateCreate,
        request: Request,
    ) -> OiaUpdateResponse:
        account, _ = authenticated_account(request)
        target_uni = resolve_university(school_id)
        if target_uni is None:
            raise HTTPException(status_code=404, detail="找不到指定大學。")
        is_admin = _is_admin(request)
        inferred = infer_school_from_email(account.email) if _account_has_verified_school_email(account) else None
        is_matching_school_officer = inferred is not None and inferred.id == target_uni.id
        if not (is_admin or is_matching_school_officer):
            raise HTTPException(
                status_code=403,
                detail="更新簡章與名額需要平台管理員或該校已驗證之校方信箱權限。",
            )
        officer_label = f"{account.display_name or '校方承辦人'} ({account.email})"
        try:
            entry, revision = upsert_oia_brochure_update(
                target_uni.id,
                payload,
                officer_id=officer_label,
                data_dir=data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return OiaUpdateResponse(entry=entry, revision=revision)

    @app.post("/api/services/oia/{school_id}/signals", response_model=AnonymousSignalReceipt, status_code=202)
    def api_record_oia_signal(
        school_id: str,
        payload: OiaSignalCreateRequest,
    ) -> AnonymousSignalReceipt:
        try:
            return record_anonymous_oia_signal(
                school_id,
                payload.kind,
                payload.category,
                data_dir=data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # 7. 落地生存包 (Arrival Survival Pack — Date Timeline + Disclosed Offers)
    # ------------------------------------------------------------------
    @app.post("/api/services/survival-pack/plan", response_model=SurvivalPackResponse)
    def api_build_survival_pack(
        payload: SurvivalPackRequest,
        request: Request,
        response: Response,
    ) -> SurvivalPackResponse:
        account = optional_account(request)
        user_key = _survival_user_key(request, response, account)
        try:
            return build_survival_pack(payload, user_id=user_key, data_dir=data_dir)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/services/survival-pack/tasks/{task_id}/toggle", response_model=SurvivalTaskToggleResult)
    def api_toggle_survival_task(
        task_id: str,
        payload: SurvivalTaskToggleRequest,
        request: Request,
        response: Response,
    ) -> SurvivalTaskToggleResult:
        account = optional_account(request)
        user_key = _survival_user_key(request, response, account)
        try:
            return toggle_survival_task(
                user_key,
                task_id,
                completed=payload.completed,
                data_dir=data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
