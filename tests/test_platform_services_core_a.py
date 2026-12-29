"""Unit tests for UniWay Platform Services Core A (Store + Modules 1, 2, 3)."""

from __future__ import annotations

import csv
import io
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from docx import Document as DocxDocument
from reportlab.pdfgen import canvas as pdf_canvas

from exchange_info.platform_services import (
    ESCROW_POLICY,
    PARTNER_HOUSING_DISCLOSURE_LABEL,
    REVIEW_PLANS,
    SEASON_PASS_DURATION_DAYS,
    SEASON_PASS_PRICE_NTD,
    STATE_FILENAME,
    CreditTransferCaseCreate,
    DocumentReviewOrderCreate,
    ReviewAnnotation,
    ShellInquiryCreate,
    ShellListingCreate,
    assert_no_public_contact_or_bank_scam,
    confirm_order_payment,
    create_or_activate_season_pass,
    create_review_order,
    create_shell_inquiry,
    create_shell_listing,
    deliver_order_review,
    export_credit_map_csv,
    get_credit_transfer_case,
    get_review_order,
    get_school_brochure_constraints,
    get_season_pass_status,
    get_shell_listing,
    is_verified_school_email,
    list_review_orders,
    list_review_plans,
    list_shell_inquiries,
    list_shell_listings,
    load_state,
    mutate_state,
    query_credit_transfer_cases,
    request_order_revision,
    run_document_precheck,
    start_order_review,
    state_file_path,
    submit_credit_transfer_case,
    update_shell_listing_status,
)


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    doc = DocxDocument()
    for text in paragraphs:
        doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf)
    for text in page_texts:
        c.drawString(72, 720, text)
        c.showPage()
    c.save()
    return buf.getvalue()


# ── Shared Store, Email Verification, Anti-Scam & Season Pass ────────────────


class TestSharedStoreAndGuards:
    def test_fresh_store_is_strictly_empty_no_fabricated_data(self, tmp_path: Path) -> None:
        state = load_state(tmp_path)
        assert state["season_passes"] == {}
        assert state["credit_transfer_cases"] == []
        assert state["document_review_orders"] == []
        assert state["shell_listings"] == []
        assert state["shell_inquiries"] == []
        assert state_file_path(tmp_path) == tmp_path / STATE_FILENAME
        assert not state_file_path(tmp_path).exists()

    def test_concurrent_atomic_mutations_preserve_all_writes(self, tmp_path: Path) -> None:
        errors: list[Exception] = []
        worker_count = 16

        def _worker(idx: int) -> None:
            try:
                def _append(state: dict) -> None:
                    state["credit_transfer_cases"].append({"case_id": f"ct-{idx}"})

                mutate_state(tmp_path, _append)
            except Exception as exc:  # pragma: no cover - test diagnostic
                errors.append(exc)

        threads = [threading.Thread(target=_worker, args=(i,)) for i in range(worker_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        persisted = load_state(tmp_path)
        ids = {row["case_id"] for row in persisted["credit_transfer_cases"]}
        assert len(ids) == worker_count
        assert state_file_path(tmp_path).exists()

    @pytest.mark.parametrize(
        "email",
        [
            "b10901001@ntu.edu.tw",
            "student@g.nccu.edu.tw",
            "  B1120001@MAIL.CGU.EDU.TW ",
            "s1102233@cycu.org.tw",
            "sub@mail.cycu.org.tw",
            "t112345@ntut.org.tw",
            "user@gapp.nthu.edu.tw",
            "alum@ym.edu.tw",
            "student@nctu.edu.tw",
        ],
    )
    def test_is_verified_school_email_accepts_valid_campus_domains(self, email: str) -> None:
        assert is_verified_school_email(email) is True

    @pytest.mark.parametrize(
        "email",
        [
            None,
            "",
            "   ",
            "not-an-email",
            "student@gmail.com",
            "student@hotmail.com",
            "user@edu.tw",
            "user@fakeedu.tw",
            "user@ntu.edu.tw.evil.com",
            "bad user@ntu.edu.tw",
            "@ntu.edu.tw",
            "user@cycu.org.tw.scam.net",
        ],
    )
    def test_is_verified_school_email_rejects_non_school_or_malformed(self, email: str | None) -> None:
        assert is_verified_school_email(email) is False

    def test_anti_scam_guard_allows_clean_academic_and_housing_copy(self) -> None:
        assert_no_public_contact_or_bank_scam(
            "早稻田大學 2027 春季班近高田馬場單人套房轉讓",
            "月租 JPY 68,000，距離早稻田車站步行 8 分鐘，押金依房東合約辦理。",
            "課程代碼 ECON302（6 ECTS）對應系定選修 3 學分，學期 115-2（2026-09-01 至 2027-02-15）。",
            "Online course outline and syllabus guidelines for EUR 650 monthly budget.",
            "請以站內訊息聯絡確認租約細節，勿提前支付任何訂金。",
        )

    @pytest.mark.parametrize(
        "scam_text",
        [
            "歡迎加我手機 0912-345-678 詳談",
            "聯絡方式：０９８７６５４３２１",
            "日本手機 +81 90-1234-5678",
            "請寄信到 mypersonal99@gmail.com",
            "全形信箱 test＠yahoo.com.tw",
            "加我 LINE ID: exchange_rent99",
            "私訊 IG: @tokyo_room_2027",
            "Telegram: @fastroombot",
            "直接點 https://line.me/ti/p/abc12345",
            "身分證字號 A123456789 供查核",
            "護照號碼：301234567",
            "請先轉帳到 DE89 3704 0044 0532 0130 00",
            "郵局帳號 700-0012345-0678901",
            "銀行帳號 822 1234 5678 9012",
            "匯款帳號：00012345678901",
            "請先匯款訂金保留房間",
            "只收 USDT TRC20 付款",
            "SWIFT CODE: BKTWTWTP",
        ],
    )
    def test_anti_scam_guard_rejects_contacts_ids_and_bank_scams(self, scam_text: str) -> None:
        with pytest.raises(ValueError):
            assert_no_public_contact_or_bank_scam(scam_text)

    def test_season_pass_pending_activate_renew_and_expire(self, tmp_path: Path) -> None:
        t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        user = "acct_student_01"

        # 1. Fresh user is inactive
        initial = get_season_pass_status(user, data_dir=tmp_path, now=t0)
        assert initial.status == "inactive"
        assert initial.is_active is False
        assert initial.price_ntd == SEASON_PASS_PRICE_NTD == 490
        assert initial.duration_days == SEASON_PASS_DURATION_DAYS == 120
        assert initial.days_remaining == 0

        # 2. Pending transfer checkout
        pending = create_or_activate_season_pass(
            user,
            payment_reference="TRANSFER-12345",
            activate_immediately=False,
            data_dir=tmp_path,
            now=t0,
        )
        assert pending.status == "pending_payment"
        assert pending.is_active is False
        assert pending.payment_reference == "TRANSFER-12345"

        # 3. Activate pass (4 months = 120 days)
        t1 = t0 + timedelta(hours=2)
        active = create_or_activate_season_pass(
            user,
            payment_reference="TRANSFER-12345",
            activate_immediately=True,
            data_dir=tmp_path,
            now=t1,
        )
        assert active.status == "active"
        assert active.is_active is True
        assert active.activated_at == t1
        assert active.expires_at == t1 + timedelta(days=120)
        assert active.days_remaining == 120
        assert active.renewal_count == 0

        # 4. Renew while still active -> extends by +120 days from existing expiry
        t2 = t1 + timedelta(days=30)
        renewed = create_or_activate_season_pass(
            user,
            payment_reference="RENEW-67890",
            activate_immediately=True,
            data_dir=tmp_path,
            now=t2,
        )
        assert renewed.status == "active"
        assert renewed.is_active is True
        assert renewed.expires_at == t1 + timedelta(days=240)
        assert renewed.renewal_count == 1
        assert renewed.days_remaining == 210

        # 5. After expiry -> reported expired
        t_expired = t1 + timedelta(days=241)
        expired = get_season_pass_status(user, data_dir=tmp_path, now=t_expired)
        assert expired.status == "expired"
        assert expired.is_active is False
        assert expired.days_remaining == 0

        # 6. Renew after expiry -> starts fresh 120-day window
        reactivated = create_or_activate_season_pass(
            user,
            payment_reference="RENEW-AFTER-EXP",
            activate_immediately=True,
            data_dir=tmp_path,
            now=t_expired,
        )
        assert reactivated.status == "active"
        assert reactivated.is_active is True
        assert reactivated.expires_at == t_expired + timedelta(days=120)
        assert reactivated.renewal_count == 2


# ── Module 1: 學分抵免地圖 (credit_map.py) ───────────────────────────────────


class TestCreditMap:
    def test_empty_credit_map_returns_zero_and_honest_empty_state(self, tmp_path: Path) -> None:
        result = query_credit_transfer_cases(data_dir=tmp_path)
        assert result.items == []
        assert result.total_count == 0
        assert result.approved_count == 0
        assert result.rejected_count == 0
        assert result.partial_count == 0
        assert result.empty_state_message is not None

    def test_submit_filter_gating_owner_access_and_csv_export(self, tmp_path: Path) -> None:
        t0 = datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc)
        case_ntu = submit_credit_transfer_case(
            CreditTransferCaseCreate(
                home_school="ntu",
                home_department="資訊工程學系",
                partner_country="德國",
                partner_school="慕尼黑工業大學 (Technical University of Munich)",
                foreign_course_code="IN2064",
                foreign_course_name="Machine Learning",
                foreign_credits=8.0,
                home_course_code="CSIE5043",
                home_course_name="機器學習",
                home_credits=3.0,
                decision="approved",
                exchange_term="114-2（2026 春季班）",
                syllabus_note="需檢附英文課程大綱與每週課時表，系主任核章約一週。",
                rejection_reason="",
                submitted_by_alias="臺大資工 L 同學",
            ),
            account_email="b10902001@ntu.edu.tw",
            account_email_verified=True,
            user_key="user-ntu",
            data_dir=tmp_path,
            now=t0,
        )
        assert case_ntu.home_school_id == "ntu"
        assert case_ntu.home_school_name == "國立臺灣大學"
        assert case_ntu.verified_school_email is True
        assert case_ntu.decision_label == "核准"
        assert case_ntu.is_owner is True
        assert case_ntu.notes_locked is False

        case_cgu = submit_credit_transfer_case(
            CreditTransferCaseCreate(
                home_school="長庚大學",
                home_department="企業管理學系",
                partner_country="南韓",
                partner_school="高麗大學 (Korea University)",
                foreign_course_code="BUSS205",
                foreign_course_name="International Marketing",
                foreign_credits=3.0,
                home_course_code="BM3012",
                home_course_name="國際行銷管理",
                home_credits=3.0,
                decision="rejected",
                exchange_term="114-1（2025 秋季班）",
                syllabus_note="對方課程僅涵蓋區域個案，未包含定量研究章節。",
                rejection_reason="系辦認為實作時數與必修大綱重疊度未達 70%。",
                submitted_by_alias="長庚企管 C 同學",
            ),
            account_email="cgu_student@gmail.com",
            account_email_verified=True,
            user_key="user-cgu",
            data_dir=tmp_path,
            now=t0 + timedelta(hours=1),
        )
        assert case_cgu.home_school_id == "cgu"
        assert case_cgu.partner_country == "韓國"  # normalized via visual_country_key
        assert case_cgu.verified_school_email is False

        submit_credit_transfer_case(
            CreditTransferCaseCreate(
                home_school="nccu",
                home_department="經濟學系",
                partner_country="日本",
                partner_school="早稻田大學 (Waseda University)",
                foreign_course_code="ECN210",
                foreign_course_name="East Asian Economy",
                foreign_credits=2.0,
                home_course_code="ECON204",
                home_course_name="東亞經濟專題",
                home_credits=2.0,
                decision="partial",
                exchange_term="114-2（2026 春季班）",
                syllabus_note="僅採認為自由選修 2 學分，無法抵免系必選。",
                submitted_by_alias="政大經濟 K 同學",
            ),
            account_email="111208001@g.nccu.edu.tw",
            account_email_verified=True,
            user_key="user-nccu",
            data_dir=tmp_path,
            now=t0 + timedelta(hours=2),
        )

        # Free tier non-owner viewer: sees mappings, locked notes
        free_view = query_credit_transfer_cases(
            has_season_pass=False,
            viewer_user_key="user-guest",
            data_dir=tmp_path,
        )
        assert free_view.total_count == 3
        assert free_view.approved_count == 1
        assert free_view.rejected_count == 1
        assert free_view.partial_count == 1
        assert free_view.csv_export_unlocked is False
        for item in free_view.items:
            assert item.foreign_course_name
            assert item.home_course_name
            assert item.notes_locked is True
            assert item.syllabus_note is None
            assert item.rejection_reason is None
            assert "490" in (item.lock_message or "")

        # Free tier search cannot use locked rejection_reason as a search oracle
        oracle_attempt = query_credit_transfer_cases(
            q="重疊度未達 70%",
            has_season_pass=False,
            viewer_user_key="user-guest",
            data_dir=tmp_path,
        )
        assert oracle_attempt.total_count == 0

        # Owner sees their own notes without Season Pass, while others stay locked
        owner_view = query_credit_transfer_cases(
            has_season_pass=False,
            viewer_user_key="user-cgu",
            data_dir=tmp_path,
        )
        by_id = {item.case_id: item for item in owner_view.items}
        assert by_id[case_cgu.case_id].is_owner is True
        assert by_id[case_cgu.case_id].notes_locked is False
        assert "重疊度未達 70%" in (by_id[case_cgu.case_id].rejection_reason or "")
        assert by_id[case_ntu.case_id].is_owner is False
        assert by_id[case_ntu.case_id].notes_locked is True
        assert by_id[case_ntu.case_id].syllabus_note is None

        # Filters: home_school, department, partner_country, partner_school, decision, q
        ntu_only = query_credit_transfer_cases(home_school="臺大", data_dir=tmp_path)
        assert ntu_only.total_count == 1
        assert ntu_only.items[0].case_id == case_ntu.case_id

        korea_rejected = query_credit_transfer_cases(
            partner_country="韓國",
            department="企業管理",
            decision="rejected",
            data_dir=tmp_path,
        )
        assert korea_rejected.total_count == 1
        assert korea_rejected.items[0].case_id == case_cgu.case_id

        # CSV export blocked without Season Pass
        with pytest.raises(PermissionError):
            export_credit_map_csv(has_season_pass=False, data_dir=tmp_path)

        # Activate Season Pass for user-guest and verify automatic unlock + CSV export
        create_or_activate_season_pass(
            "user-guest",
            payment_reference="PASS-490",
            activate_immediately=True,
            data_dir=tmp_path,
        )
        unlocked_view = query_credit_transfer_cases(
            viewer_user_key="user-guest",
            data_dir=tmp_path,
        )
        assert unlocked_view.has_season_pass is True
        assert unlocked_view.csv_export_unlocked is True
        assert all(not item.notes_locked for item in unlocked_view.items)

        fetched = get_credit_transfer_case(
            case_cgu.case_id,
            viewer_user_key="user-guest",
            data_dir=tmp_path,
        )
        assert fetched is not None
        assert fetched.notes_locked is False
        assert "重疊度未達 70%" in (fetched.rejection_reason or "")

        csv_text = export_credit_map_csv(
            viewer_user_key="user-guest",
            data_dir=tmp_path,
        )
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        assert len(rows) == 3
        cgu_row = next(r for r in rows if r["case_id"] == case_cgu.case_id)
        assert "重疊度未達 70%" in cgu_row["rejection_reason"]

    def test_credit_map_rejects_public_contact_in_notes(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            submit_credit_transfer_case(
                CreditTransferCaseCreate(
                    home_school="ntu",
                    home_department="財金系",
                    partner_country="日本",
                    partner_school="早稻田大學",
                    foreign_course_name="Corporate Finance",
                    foreign_credits=2.0,
                    home_course_name="公司理財",
                    home_credits=3.0,
                    decision="approved",
                    exchange_term="114-2",
                    syllabus_note="想要課綱檔案請加我 LINE ID: finance_helper99",
                ),
                data_dir=tmp_path,
            )


# ── Module 2: 文件健檢站 (document_review.py) ────────────────────────────────


class TestDocumentReview:
    def test_plans_and_empty_orders(self, tmp_path: Path) -> None:
        plans = list_review_plans()
        assert len(plans) == 2
        assert REVIEW_PLANS["single_study_plan"].price_ntd == 399
        assert REVIEW_PLANS["single_study_plan"].sla_hours == 48
        assert REVIEW_PLANS["single_study_plan"].includes_revision is False
        assert REVIEW_PLANS["full_package"].price_ntd == 699
        assert REVIEW_PLANS["full_package"].sla_hours == 48
        assert REVIEW_PLANS["full_package"].includes_revision is True
        assert list_review_orders(data_dir=tmp_path) == []

    def test_school_brochure_constraints_reflect_real_official_rules(self) -> None:
        ntu = get_school_brochure_constraints("ntu")
        assert ntu.school_id == "ntu"
        assert ntu.min_chars == 500
        assert ntu.max_a4_pages_hint == 2.0
        assert ntu.rules_verified is True

        ntpu = get_school_brochure_constraints("ntpu")
        assert ntpu.max_chars == 5000

        nccu = get_school_brochure_constraints("nccu")
        assert nccu.max_a4_pages_hint == 2.0
        assert any("2 頁" in rule for rule in nccu.rules)

        cgu = get_school_brochure_constraints("cgu")
        assert cgu.max_a4_pages_hint == 1.0

    def test_step1_precheck_flags_short_ntu_draft_and_nccu_pdf_over_page_limit(self) -> None:
        # Short draft against NTU (min 500 chars)
        short_res = run_document_precheck(
            home_school="ntu",
            document_type="study_plan",
            draft_text="我想去交換開拓國際視野並體驗當地文化。",
        )
        issue_codes = {item.code for item in short_res.brochure_issues}
        assert "brochure_min_chars" in issue_codes
        assert "cliche_warning" in issue_codes
        assert "brochure_missing_heading" in issue_codes
        assert short_res.source_kind == "workbench_draft"

        # Structured 6-section workbench draft meeting NTU 500-char floor
        full_sections = {
            "motivation": "我就讀資訊工程學系，修習機器學習與分散式系統後，希望透過一學期交換補強歐洲跨領域工程實證視角。" * 4,
            "school_reason": "選擇慕尼黑工業大學（TUM）是因為貴校資訊學院開設 Machine Learning 與 Autonomous Systems 等前沿實驗室課程。" * 4,
            "learning_goals": "語言目標為全英文完成十五分鐘專題簡報；專業目標為修畢至少三門核心研究所課程並取得及格成績。" * 4,
            "course_plan": "擬修課程與學分抵免規劃：IN2064 Machine Learning（8 ECTS）預計抵免系定選修三學分；另規劃兩門備案課程。" * 4,
            "expected_outcomes": "預期成果包含取得十二學分以上正式成績單，並完成跨國系統效能比較報告作為畢業專題章節。" * 4,
            "return_plan": "返國後將於一個月內完成學分抵免申請與交換心得繳交，並參與校內國際處分享會協助學弟妹規劃。" * 4,
        }
        good_res = run_document_precheck(
            home_school="ntu",
            document_type="study_plan",
            draft_sections=full_sections,
        )
        good_codes = {item.code for item in good_res.brochure_issues}
        assert "brochure_min_chars" not in good_codes
        assert good_res.missing_headings == []
        assert good_res.brochure_compliance_score >= 85

        # 3-page PDF uploaded against NCCU (hard cap 2 A4 pages)
        pdf_bytes = _make_pdf_bytes(
            [
                "Page 1 Study Plan motivation and background.",
                "Page 2 Course selection and host university goals.",
                "Page 3 Return plan and future career reflection.",
            ]
        )
        nccu_pdf_res = run_document_precheck(
            home_school="nccu",
            document_type="study_plan",
            file_name="nccu-study-plan.pdf",
            content=pdf_bytes,
        )
        assert nccu_pdf_res.source_kind == "file_upload"
        assert nccu_pdf_res.base_check.page_count == 3
        assert any(i.code == "brochure_page_limit" for i in nccu_pdf_res.brochure_issues)

        # Exceeding NTPU's 5,000-word study plan cap triggers brochure_max_chars
        long_ntpu = run_document_precheck(
            home_school="ntpu",
            document_type="study_plan",
            draft_text="申請動機與選校理由修課抵免規劃預期成果返國規劃。" * 250,
        )
        assert long_ntpu.base_check.word_count > 5000
        assert any(i.code == "brochure_max_chars" for i in long_ntpu.brochure_issues)

    def test_step2_full_order_checkout_48h_sla_delivery_and_revision_workflow(
        self, tmp_path: Path
    ) -> None:
        t0 = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
        docx_bytes = _make_docx_bytes(
            [
                "【申請動機】我就讀長庚大學資訊工程學系，聯絡測試 0912-345-678。",
                "【選校理由】鎖定第一志願日本早稻田大學理工學術院。",
                "【研修目標與修課規劃】預計修習 3 門英語授課 AI 課程並規劃學分抵免。",
                "【預期成果與返國規劃】返國後於校內分享並銜接畢業專題。",
                "【自傳與英文版】Personal background and English Study Plan for Waseda University computer science research and coursework.",
            ]
        )

        # Create full_package order from DOCX upload
        order = create_review_order(
            DocumentReviewOrderCreate(
                plan_id="full_package",
                home_school="cgu",
                target_partners=["早稻田大學 (Waseda University)"],
                document_type="full_package",
                file_name="cgu-study-plan.docx",
                student_note="希望重點檢查選校理由是否夠具體。",
            ),
            user_key="student-cgu-1",
            file_content=docx_bytes,
            data_dir=tmp_path,
            now=t0,
        )
        assert order.status == "pending_payment"
        assert order.price_ntd == 699
        assert order.sla_hours == 48
        assert order.includes_revision is True
        assert order.source_kind == "file_upload"
        assert order.precheck_snapshot.home_school_id == "cgu"
        assert "0912-345-678" not in order.draft_excerpt  # PII redacted!

        # Cannot deliver before payment confirmation
        with pytest.raises(ValueError):
            deliver_order_review(
                order.order_id,
                annotations=[
                    ReviewAnnotation(section="申請動機", comment="動機清楚。")
                ],
                summary_feedback="整體良好。",
                brochure_compliance_score=90,
                data_dir=tmp_path,
            )

        # Wrong user cannot confirm payment
        with pytest.raises(PermissionError):
            confirm_order_payment(
                order.order_id,
                payment_reference="99887",
                user_key="someone-else",
                data_dir=tmp_path,
            )

        # Confirm payment -> paid_queued + 48h SLA deadline
        t_paid = t0 + timedelta(minutes=30)
        paid = confirm_order_payment(
            order.order_id,
            payment_reference="99887",
            user_key="student-cgu-1",
            data_dir=tmp_path,
            now=t_paid,
        )
        assert paid.status == "paid_queued"
        assert paid.paid_at == t_paid
        assert paid.due_at == t_paid + timedelta(hours=48)
        assert paid.payment_reference == "99887"

        # Start review -> in_review
        t_review = t_paid + timedelta(hours=4)
        reviewing = start_order_review(
            order.order_id,
            reviewer_alias="林學姊（前早稻田交換生）",
            data_dir=tmp_path,
            now=t_review,
        )
        assert reviewing.status == "in_review"
        assert reviewing.reviewer_alias == "林學姊（前早稻田交換生）"

        # Deliver review -> delivered
        t_delivered = t_paid + timedelta(hours=20)
        delivered = deliver_order_review(
            order.order_id,
            annotations=[
                ReviewAnnotation(
                    section="第 2 段｜選校理由",
                    severity="critical",
                    original_excerpt="鎖定第一志願日本早稻田大學理工學術院。",
                    comment="建議點名 2 門早稻田基幹理工具體英文課名與實驗室。",
                    suggested_rewrite="鎖定早稻田大學基幹理工學部開設之《Pattern Recognition》與《Deep Learning Seminar》。",
                )
            ],
            summary_feedback="整體結構完整，補上具體課號與實驗室後即可定稿送件。",
            brochure_compliance_score=92,
            data_dir=tmp_path,
            now=t_delivered,
        )
        assert delivered.status == "delivered"
        assert delivered.delivered_at == t_delivered
        assert delivered.brochure_compliance_score == 92
        assert len(delivered.annotations) == 1

        # Request 1 revision (allowed on full_package)
        t_rev = t_delivered + timedelta(hours=12)
        rev = request_order_revision(
            order.order_id,
            user_key="student-cgu-1",
            revision_note="已補上兩門早稻田基幹理工具體課名，請協助複檢英文段落。",
            revised_draft_text="【申請動機】長庚資工背景【選校理由】早稻田 Pattern Recognition【研修目標】修畢 3 門課【修課規劃】抵免選修【預期成果】專題報告【返國規劃】分享會【自傳】English study plan updated with concrete course titles and lab goals.",
            data_dir=tmp_path,
            now=t_rev,
        )
        assert rev.status == "revision_requested"
        assert rev.revision_count == 1
        assert rev.due_at == t_rev + timedelta(hours=48)

        # Deliver revision and ensure 2nd revision request is blocked
        re_delivered = deliver_order_review(
            order.order_id,
            annotations=[
                ReviewAnnotation(
                    section="全文複檢",
                    severity="praise",
                    comment="修改後課程對齊明確，符合長庚簡章規範。",
                )
            ],
            summary_feedback="複檢通過，建議轉出 PDF 確認頁數後上傳。",
            brochure_compliance_score=96,
            data_dir=tmp_path,
            now=t_rev + timedelta(hours=10),
        )
        assert re_delivered.status == "delivered"
        assert re_delivered.brochure_compliance_score == 96

        with pytest.raises(ValueError):
            request_order_revision(
                order.order_id,
                user_key="student-cgu-1",
                revision_note="想再申請第二次複檢",
                data_dir=tmp_path,
            )

        # Single study plan (NT$399) does NOT include revision
        single = create_review_order(
            DocumentReviewOrderCreate(
                plan_id="single_study_plan",
                home_school="ntu",
                draft_text="申請動機與選校理由、修課規劃、返國後規劃完整草稿。" * 25,
            ),
            user_key="student-ntu-2",
            data_dir=tmp_path,
            now=t0,
        )
        assert single.price_ntd == 399
        assert single.includes_revision is False
        confirm_order_payment(
            single.order_id, payment_reference="55443", user_key="student-ntu-2", data_dir=tmp_path
        )
        deliver_order_review(
            single.order_id,
            annotations=[ReviewAnnotation(section="全文", comment="結構清晰。")],
            summary_feedback="可準備送件。",
            brochure_compliance_score=88,
            data_dir=tmp_path,
        )
        with pytest.raises(ValueError):
            request_order_revision(
                single.order_id,
                user_key="student-ntu-2",
                revision_note="嘗試申請複檢",
                data_dir=tmp_path,
            )

        # Listing & permission checks
        assert len(list_review_orders(user_key="student-cgu-1", data_dir=tmp_path)) == 1
        assert len(list_review_orders(data_dir=tmp_path)) == 2
        with pytest.raises(PermissionError):
            get_review_order(order.order_id, user_key="student-ntu-2", data_dir=tmp_path)


# ── Module 3: 換殼市集 (shell_market.py) ─────────────────────────────────────


class TestShellMarket:
    def test_empty_shell_market_honest_empty_state_and_no_escrow(self, tmp_path: Path) -> None:
        res = list_shell_listings(data_dir=tmp_path)
        assert res.items == []
        assert res.groups == []
        assert res.total_count == 0
        assert res.student_handover_count == 0
        assert res.partner_housing_count == 0
        assert res.platform_escrow is False
        assert res.escrow_policy == ESCROW_POLICY
        assert res.empty_state_message is not None

    def test_strict_verified_school_email_enforcement_for_listings_and_inquiries(
        self, tmp_path: Path
    ) -> None:
        listing_payload = ShellListingCreate(
            category="housing",
            partner_country="日本",
            partner_school="早稻田大學 (Waseda University)",
            title="近高田馬場單人房租約交接",
            description="2027 年 2 月底離日，房東同意銜接下一任交換生，不含仲介費。",
            price_amount=65000,
            currency="JPY",
        )

        # Personal Gmail rejected even if email_verified=True
        with pytest.raises(PermissionError):
            create_shell_listing(
                listing_payload,
                account_email="someone@gmail.com",
                account_email_verified=True,
                data_dir=tmp_path,
            )

        # Unverified school email rejected
        with pytest.raises(PermissionError):
            create_shell_listing(
                listing_payload,
                account_email="b10901001@ntu.edu.tw",
                account_email_verified=False,
                data_dir=tmp_path,
            )

        # Verified .edu.tw succeeds
        created = create_shell_listing(
            listing_payload,
            account_email="b10901001@ntu.edu.tw",
            account_email_verified=True,
            user_key="ntu-seller",
            data_dir=tmp_path,
        )
        assert created.verified_school_email is True
        assert created.home_school_id == "ntu"
        assert created.home_school_name == "國立臺灣大學"
        assert created.platform_escrow is False
        assert created.escrow_policy == ESCROW_POLICY
        assert created.is_sponsored is False

        # Inquiry requires verified school email too
        with pytest.raises(PermissionError):
            create_shell_inquiry(
                created.listing_id,
                ShellInquiryCreate(message="請問租期可以從三月開始銜接嗎？"),
                account_email="buyer@gmail.com",
                account_email_verified=True,
                data_dir=tmp_path,
            )

        with pytest.raises(PermissionError):
            create_shell_inquiry(
                created.listing_id,
                ShellInquiryCreate(message="請問租期可以從三月開始銜接嗎？"),
                account_email="s1102233@cycu.org.tw",
                account_email_verified=False,
                data_dir=tmp_path,
            )

        # Verified cycu.org.tw student sends safe in-app inquiry
        inquiry = create_shell_inquiry(
            created.listing_id,
            ShellInquiryCreate(
                inquirer_alias="中原電機 W 同學",
                message="您好！我也是春季赴早稻田交換，請問可以約時間確認租約條款嗎？",
            ),
            account_email="s1102233@cycu.org.tw",
            account_email_verified=True,
            user_key="cycu-buyer",
            data_dir=tmp_path,
        )
        assert inquiry.listing_id == created.listing_id
        assert inquiry.inquirer_school == "中原大學"
        assert inquiry.verified_school_email is True
        assert inquiry.platform_escrow is False

        inquiries = list_shell_inquiries(created.listing_id, data_dir=tmp_path)
        assert len(inquiries) == 1
        assert inquiries[0].inquiry_id == inquiry.inquiry_id

        refreshed = get_shell_listing(created.listing_id, data_dir=tmp_path)
        assert refreshed is not None
        assert refreshed.inquiry_count == 1

    def test_cross_school_grouping_partner_housing_and_anti_scam(self, tmp_path: Path) -> None:
        # Three Taiwan universities all posting for Waseda University
        create_shell_listing(
            ShellListingCreate(
                category="housing",
                partner_country="日本",
                partner_school="早稻田大學 (Waseda University)",
                title="早稻田西門附近套房承接",
                description="家具齊全，簽約時與房東當面點交，無代收款。",
                price_amount=72000,
                currency="JPY",
            ),
            account_email="b10901001@ntu.edu.tw",
            account_email_verified=True,
            user_key="u-ntu",
            data_dir=tmp_path,
        )
        bike = create_shell_listing(
            ShellListingCreate(
                category="bike",
                partner_country="日本",
                partner_school="Waseda University",
                title="九成新通勤腳踏車含防盜登錄交接",
                description="附車燈與車鎖，早稻田校區面交驗車付款。",
                price_amount=5000,
                currency="JPY",
            ),
            account_email="s1102233@cycu.org.tw",
            account_email_verified=True,
            user_key="u-cycu",
            data_dir=tmp_path,
        )
        create_shell_listing(
            ShellListingCreate(
                category="bedding",
                partner_country="日本",
                partner_school="早稻田大學 (Waseda University)",
                title="宜得利冬季棉被與廚具免費送學弟妹",
                description="乾淨已送洗，二月底高田馬場站外自取免費。",
                price_amount=0,
                currency="JPY",
            ),
            account_email="t112345@ntut.org.tw",
            account_email_verified=True,
            user_key="u-ntut",
            data_dir=tmp_path,
        )

        # Partner housing requires partner admin authorization
        partner_payload = ShellListingCreate(
            listing_kind="partner_housing",
            category="housing",
            partner_country="日本",
            partner_school="早稻田大學 (Waseda University)",
            title="東京留學生共享公寓（早稻田徒步圈）",
            description="提供繁體中文客服與學期短租方案，詳情以業者正式合約為準。",
            price_amount=85000,
            currency="JPY",
            partner_organization_name="Sakura Student Residence",
            partner_official_url="https://example.com/waseda-residence",
        )
        with pytest.raises(PermissionError):
            create_shell_listing(
                partner_payload,
                account_email="b10901001@ntu.edu.tw",
                account_email_verified=True,
                is_partner_admin=False,
                data_dir=tmp_path,
            )

        sponsored = create_shell_listing(
            partner_payload,
            is_partner_admin=True,
            user_key="admin-1",
            data_dir=tmp_path,
        )
        assert sponsored.is_sponsored is True
        assert sponsored.disclosure_label == PARTNER_HOUSING_DISCLOSURE_LABEL
        assert sponsored.monetization_model == "listing_or_referral_fee"
        assert sponsored.platform_escrow is False

        # All 4 listings collapse into 1 cross-school partner group for Waseda!
        market = list_shell_listings(partner_country="日本", data_dir=tmp_path)
        assert market.total_count == 4
        assert market.student_handover_count == 3
        assert market.partner_housing_count == 1
        assert len(market.groups) == 1
        waseda_group = market.groups[0]
        assert waseda_group.listing_count == 4
        assert set(waseda_group.home_schools_represented) == {
            "國立臺灣大學",
            "中原大學",
            "國立臺北科技大學",
        }

        # Anti-scam guard blocks bank accounts / LINE in listing & inquiry
        with pytest.raises(ValueError):
            create_shell_listing(
                ShellListingCreate(
                    category="housing",
                    partner_country="德國",
                    partner_school="TUM",
                    title="慕尼黑套房急轉",
                    description="請先匯款訂金到 DE89 3704 0044 0532 0130 00 保留名額",
                ),
                account_email="b10901001@ntu.edu.tw",
                account_email_verified=True,
                data_dir=tmp_path,
            )

        with pytest.raises(ValueError):
            create_shell_inquiry(
                bike.listing_id,
                ShellInquiryCreate(message="請加我 LINE ID: quick_bike_88 聯絡！"),
                account_email="b10901001@ntu.edu.tw",
                account_email_verified=True,
                data_dir=tmp_path,
            )

        # Closing listing blocks further inquiries & excludes from open list
        closed = update_shell_listing_status(
            bike.listing_id,
            status="closed",
            user_key="u-cycu",
            data_dir=tmp_path,
        )
        assert closed.status == "closed"
        with pytest.raises(ValueError):
            create_shell_inquiry(
                bike.listing_id,
                ShellInquiryCreate(message="請問腳踏車還在嗎？"),
                account_email="b10901001@ntu.edu.tw",
                account_email_verified=True,
                data_dir=tmp_path,
            )
        open_only = list_shell_listings(partner_country="日本", status="open", data_dir=tmp_path)
        assert open_only.total_count == 3
