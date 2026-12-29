"""Comprehensive unit tests for Backend Core B (Modules 4, 5, 6, 7 + store_b)."""

from __future__ import annotations

import json
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from exchange_info.cgu_demo_content import (
    CGU_NAVIGATOR_REGULATION_URL,
    CGU_REQUIRED_DOCUMENTS,
    CGU_SHORT_TERM_REGULATION_URL,
)
from exchange_info.platform_services.comeback_plan import (
    PARTNER_REFERRAL_DISCLOSURE_LABEL,
    SEASON_PASS_RENEWAL_PRICE_NTD,
    SECOND_ROUND_UNCONFIRMED_QUOTA_LABEL,
    ComebackPlanRequest,
    ExistingDocumentInput,
    LanguageScoreInput,
    generate_comeback_plan,
)
from exchange_info.platform_services.mentor_booking import (
    DEFAULT_COMMISSION_RATE,
    MentorBookingCreate,
    MentorProfileCreate,
    compute_mentor_fee_breakdown,
    create_mentor_booking,
    get_mentor,
    list_mentor_bookings,
    list_mentors,
    post_booking_message,
    register_mentor,
    transition_mentor_booking_status,
)
from exchange_info.platform_services.oia_portal import (
    MIN_ANONYMITY_COUNT,
    OiaBrochureUpdateCreate,
    get_oia_dashboard,
    record_anonymous_oia_signal,
    upsert_oia_brochure_update,
)
from exchange_info.platform_services.store_b import (
    CORE_B_STATE_FILENAME,
    assert_no_public_contact_or_bank_scam,
    is_verified_school_email,
    load_core_b_state,
    mutate_core_b_state,
)
from exchange_info.platform_services.survival_pack import (
    AFFILIATE_DISCLOSURE_BADGE,
    AFFILIATE_DISCLOSURE_TEXT,
    PARTNER_OFFERS_PRIVACY_URL,
    SUPPORTED_COUNTRY_SLUGS,
    SurvivalPackRequest,
    build_survival_pack,
    normalize_country_slug,
    toggle_survival_task,
)
from exchange_info.student_survival import (
    FRANCE_VISA_URL,
    JAPAN_IMMIGRATION_URL,
    KOREA_RESIDENCE_URL,
    POLAND_VISA_URL,
    THAILAND_ED_VISA_URL,
    VIETNAM_EVISA_URL,
)
from exchange_info.university_registry import SUPPORTED_UNIVERSITIES


# ---------------------------------------------------------------------------
# store_b.py tests
# ---------------------------------------------------------------------------


def test_is_verified_school_email_rules() -> None:
    assert is_verified_school_email("b1129001@cgu.edu.tw") is True
    assert is_verified_school_email("  Alice@NTU.EDU.TW ") is True
    assert is_verified_school_email("s109@gs.ncku.edu.tw") is True
    assert is_verified_school_email("student@cycu.org.tw") is True
    assert is_verified_school_email("t112@ntut.org.tw") is True

    assert is_verified_school_email("student@gmail.com") is False
    assert is_verified_school_email("foo@yahoo.com.tw") is False
    assert is_verified_school_email("user@edu.tw") is False
    assert is_verified_school_email("not-an-email") is False
    assert is_verified_school_email("") is False
    assert is_verified_school_email(None) is False


def test_public_contact_and_bank_scam_guard() -> None:
    # Safe academic messages & English identifiers pass (no false positives on ig/line/tg)
    assert_no_public_contact_or_bank_scam(
        "長庚管院 A 同學",
        "預計 2027-01-15 出發，想詢問選課與生活費（約 NT$490 交通卡）經驗。",
        "signature_missing",
        "online_form",
        "deadline",
        "postgraduate",
        "Check the syllabus on the line below.",
    )

    # Personal email rejected
    with pytest.raises(ValueError, match="Email"):
        assert_no_public_contact_or_bank_scam("請寄到 test.user@gmail.com 聯絡")

    # Taiwan phone rejected
    with pytest.raises(ValueError, match="手機"):
        assert_no_public_contact_or_bank_scam("可以打 0912-345-678 找我")

    # LINE / IG / Telegram handles rejected
    with pytest.raises(ValueError, match="LINE"):
        assert_no_public_contact_or_bank_scam("加我 LINE ID: exchange_buddy99")
    with pytest.raises(ValueError, match="LINE"):
        assert_no_public_contact_or_bank_scam("IG: @study_abroad_tw")
    with pytest.raises(ValueError, match="LINE"):
        assert_no_public_contact_or_bank_scam("Telegram @alice_exchange")

    # Taiwan national ID rejected
    with pytest.raises(ValueError, match="身分證"):
        assert_no_public_contact_or_bank_scam("我的證件是 A123456789")

    # Bank account number rejected
    with pytest.raises(ValueError, match="匯款帳號"):
        assert_no_public_contact_or_bank_scam("請先轉帳到 012-3456-7890-12")

    with pytest.raises(ValueError, match="匯款帳號"):
        assert_no_public_contact_or_bank_scam("帳號 70001234567890")


def test_atomic_store_persistence_and_thread_safety(tmp_path: Path) -> None:
    errors: list[Exception] = []

    def _worker(idx: int) -> None:
        try:
            def _bump(state: dict) -> None:
                state["oia_signals"].setdefault("cgu", {}).setdefault("faq", {})
                bucket = state["oia_signals"]["cgu"]["faq"]
                bucket["deadline"] = int(bucket.get("deadline", 0)) + 1
            mutate_core_b_state(tmp_path, _bump)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    state = load_core_b_state(tmp_path)
    assert state["oia_signals"]["cgu"]["faq"]["deadline"] == 12
    # Ensure atomic replace left no lingering temp files
    leftover_tmps = list(tmp_path.glob("*.tmp"))
    assert leftover_tmps == []

    # Corrupt JSON recovers cleanly instead of crashing
    (tmp_path / CORE_B_STATE_FILENAME).write_text("{corrupt json", encoding="utf-8")
    recovered = load_core_b_state(tmp_path)
    assert recovered["mentors"] == {}


# ---------------------------------------------------------------------------
# Module 4: comeback_plan.py tests
# ---------------------------------------------------------------------------


def test_comeback_plan_language_validity_rules() -> None:
    ref = date(2026, 12, 28)
    req = ComebackPlanRequest(
        home_school="cgu",
        rejected_partners=["早稻田大學"],
        preferred_regions=["日本", "歐洲"],
        reference_date=ref,
        language_tests=[
            # Expired (> 2 years ago)
            LanguageScoreInput(test_type="toefl_ibt", score="96", test_date=date(2024, 10, 1)),
            # Valid now & for 2nd round (+45d = 2027-02-11), but expires before next cycle (+180d = 2027-06-26)
            LanguageScoreInput(test_type="ielts", score="6.5", test_date=date(2025, 4, 15)),
            # Fresh TOEIC valid across both 2nd round and next cycle
            LanguageScoreInput(test_type="toeic", score="865", test_date=date(2026, 8, 20)),
            # Leap-year TOPIK test date (2024-02-29 -> expires 2026-02-28)
            LanguageScoreInput(test_type="topik", score="4級", test_date=date(2024, 2, 29)),
            # Permanent tests from 5 years ago remain valid & reusable
            LanguageScoreInput(test_type="jlpt", score="N1", test_date=date(2021, 7, 4)),
            LanguageScoreInput(test_type="delf", score="B2", test_date=date(2020, 11, 10)),
            LanguageScoreInput(test_type="goethe", score="B1", test_date=date(2022, 5, 1)),
        ],
    )

    plan = generate_comeback_plan(req)
    by_type = {item.test_type: item for item in plan.language_validity}

    assert by_type["toefl_ibt"].expires_on == "2026-10-01"
    assert by_type["toefl_ibt"].still_valid is False
    assert by_type["toefl_ibt"].reusable_for_next_cycle is False

    assert by_type["ielts"].expires_on == "2027-04-15"
    assert by_type["ielts"].still_valid is True
    assert by_type["ielts"].valid_for_second_round is True
    assert by_type["ielts"].reusable_for_next_cycle is False

    assert by_type["toeic"].expires_on == "2028-08-20"
    assert by_type["toeic"].still_valid is True
    assert by_type["toeic"].reusable_for_next_cycle is True

    assert by_type["topik"].expires_on == "2026-02-28"
    assert by_type["topik"].still_valid is False

    for perm in ("jlpt", "delf", "goethe"):
        assert by_type[perm].is_permanent is True
        assert by_type[perm].expires_on is None
        assert by_type[perm].still_valid is True
        assert by_type[perm].reusable_for_next_cycle is True


def test_comeback_plan_reusable_docs_and_four_honest_tracks() -> None:
    req = ComebackPlanRequest(
        home_school="長庚大學",
        rejected_partners=["明尼蘇達大學"],
        preferred_regions=["紐澳", "歐洲"],
        reference_date=date(2026, 12, 28),
        existing_documents=[
            ExistingDocumentInput(doc_type="study_plan", title="116-1 一頁讀書計畫初稿", status="submitted"),
            ExistingDocumentInput(doc_type="cv", title="英文履歷 v2", status="ready"),
            ExistingDocumentInput(doc_type="autobiography", title="中文自傳", status="draft"),
            ExistingDocumentInput(doc_type="recommendation", title="指導教授推薦函", status="ready"),
        ],
    )

    plan = generate_comeback_plan(req)
    assert plan.home_school_id == "cgu"
    assert plan.home_school_name == "長庚大學"
    assert len(plan.reusable_documents) == 4
    study_plan_item = next(d for d in plan.reusable_documents if d.doc_type == "study_plan")
    assert study_plan_item.original_title == "116-1 一頁讀書計畫初稿"
    assert any("讀書計畫" in upd for upd in study_plan_item.recommended_updates)

    track_ids = [t.track_id for t in plan.recovery_tracks]
    assert track_ids == [
        "second_round_remaining",
        "visiting_student",
        "next_cycle",
        "summer_and_language_referral",
    ]

    t1, t2, t3, t4 = plan.recovery_tracks
    # Honest second-round quota label — zero fake seat counts
    assert t1.quota_status_label == SECOND_ROUND_UNCONFIRMED_QUOTA_LABEL
    assert t1.is_partner_referral is False
    assert t1.official_source_url.startswith("https://www.cgu.edu.tw/")

    # Visiting student track links real CGU navigator regulation
    assert t2.official_source_url == CGU_NAVIGATOR_REGULATION_URL
    assert t2.is_partner_referral is False

    # Next cycle track exposes Season Pass NT$490 renewal option
    assert t3.season_pass_renewal is not None
    assert t3.season_pass_renewal.price_ntd == SEASON_PASS_RENEWAL_PRICE_NTD
    assert t3.season_pass_renewal.duration_days == 120
    assert t3.is_partner_referral is False

    # Summer & language referral explicitly discloses affiliate/referral
    assert t4.is_partner_referral is True
    assert t4.disclosure_label == PARTNER_REFERRAL_DISCLOSURE_LABEL
    assert t4.disclosure_note is not None
    assert t4.official_source_url == CGU_SHORT_TERM_REGULATION_URL


def test_comeback_plan_honest_empty_documents() -> None:
    plan = generate_comeback_plan(
        ComebackPlanRequest(home_school="ntu", reference_date=date(2026, 12, 28))
    )
    assert plan.home_school_id == "ntu"
    assert plan.reusable_documents == []
    assert plan.language_validity == []
    assert len(plan.recovery_tracks) == 4


# ---------------------------------------------------------------------------
# Module 5: mentor_booking.py tests
# ---------------------------------------------------------------------------


def _sample_mentor_payload(**overrides) -> MentorProfileCreate:
    base = {
        "display_name": "臺大管院 K 學姐",
        "home_school": "ntu",
        "partner_country": "日本",
        "partner_school": "Waseda University 早稻田大學",
        "exchange_term": "114-1",
        "department": "管理學院國際企業學系",
        "topics": ["選課與學分抵免", "早大宿舍比較", "讀書計畫審查重點"],
        "bio": "曾在早大商學部交換一學期，熟悉英語授課選課抽籤與東京租屋。",
        "session_fee_ntd": 600,
        "available_slots": [
            "2027-01-10 20:00-20:30",
            "2027-01-12 21:00-21:30",
        ],
    }
    base.update(overrides)
    return MentorProfileCreate(**base)


def test_mentor_fresh_state_is_empty(tmp_path: Path) -> None:
    # ZERO fake or seeded mentors
    assert list_mentors(data_dir=tmp_path) == []
    assert list_mentor_bookings(data_dir=tmp_path) == []


def test_mentor_registration_requires_verified_school_email(tmp_path: Path) -> None:
    payload = _sample_mentor_payload()

    with pytest.raises(PermissionError):
        register_mentor(
            payload,
            account_email="alumni@gmail.com",
            account_email_verified=True,
            data_dir=tmp_path,
        )

    with pytest.raises(PermissionError):
        register_mentor(
            payload,
            account_email="b10701001@ntu.edu.tw",
            account_email_verified=False,
            data_dir=tmp_path,
        )

    with pytest.raises(PermissionError):
        register_mentor(
            _sample_mentor_payload(verified_school_email=True, account_email=None),
            data_dir=tmp_path,
        )

    # PII / bank scam in mentor profile is rejected
    with pytest.raises(ValueError):
        register_mentor(
            _sample_mentor_payload(bio="歡迎私訊我的 LINE ID: waseda_mentor99"),
            account_email="b10701001@ntu.edu.tw",
            account_email_verified=True,
            data_dir=tmp_path,
        )

    # Valid school email succeeds and never leaks raw personal email
    mentor = register_mentor(
        payload,
        account_email="b10701001@ntu.edu.tw",
        account_email_verified=True,
        data_dir=tmp_path,
    )
    assert mentor.verified_school_email is True
    assert mentor.verified_school_domain == "ntu.edu.tw"
    assert "b10701001" not in json.dumps(mentor.model_dump(mode="json"), ensure_ascii=False)


def test_cross_school_mentor_search_booking_fees_lifecycle_and_messages(tmp_path: Path) -> None:
    ntu_mentor = register_mentor(
        _sample_mentor_payload(session_fee_ntd=800),
        account_email="b10701001@ntu.edu.tw",
        account_email_verified=True,
        data_dir=tmp_path,
    )
    register_mentor(
        _sample_mentor_payload(
            display_name="政大外語 M 學長",
            home_school="nccu",
            partner_country="德國",
            partner_school="Technical University of Munich",
            session_fee_ntd=500,
        ),
        account_email="110501002@nccu.edu.tw",
        account_email_verified=True,
        data_dir=tmp_path,
    )

    # Cross-school search by partner_school or country alias works regardless of student's home school
    waseda_matches = list_mentors(partner_school="Waseda", data_dir=tmp_path)
    assert len(waseda_matches) == 1
    assert waseda_matches[0].mentor_id == ntu_mentor.mentor_id

    japan_matches = list_mentors(partner_country="japan", data_dir=tmp_path)
    assert len(japan_matches) == 1
    assert japan_matches[0].mentor_id == ntu_mentor.mentor_id

    # Fee breakdown checks (default 18%, allowed 15%–20%)
    default_fee = compute_mentor_fee_breakdown(600, DEFAULT_COMMISSION_RATE)
    assert default_fee == {
        "session_fee_ntd": 600,
        "platform_fee_rate": 0.18,
        "platform_fee_ntd": 108,
        "mentor_payout_ntd": 492,
    }
    min_fee = compute_mentor_fee_breakdown(1000, 0.15)
    assert min_fee["platform_fee_ntd"] == 150
    assert min_fee["mentor_payout_ntd"] == 850
    max_fee = compute_mentor_fee_breakdown(1000, 0.20)
    assert max_fee["platform_fee_ntd"] == 200
    assert max_fee["mentor_payout_ntd"] == 800

    with pytest.raises(ValueError):
        compute_mentor_fee_breakdown(600, 0.10)
    with pytest.raises(ValueError):
        compute_mentor_fee_breakdown(600, 0.25)

    # A CGU student books the NTU alumnus (cross-school match!)
    booking = create_mentor_booking(
        ntu_mentor.mentor_id,
        MentorBookingCreate(
            student_alias="長庚管院 L 同學",
            student_home_school="cgu",
            selected_slot="2027-01-10 20:00-20:30",
            consultation_topics=["早大宿舍比較"],
            note="想請教英語組選課與宿舍抽籤順序。",
        ),
        student_user_id="user-cgu-01",
        data_dir=tmp_path,
    )
    assert booking.is_cross_school_match is True
    assert booking.student_home_school_id == "cgu"
    assert booking.mentor_home_school_id == "ntu"
    assert booking.duration_minutes == 30
    assert booking.session_fee_ntd == 800
    assert booking.platform_fee_rate == 0.18
    assert booking.platform_fee_ntd == 144
    assert booking.mentor_payout_ntd == 656
    assert booking.status == "requested"
    assert booking.contact_sharing_unlocked is False

    # Slot is now reserved (double-booking rejected)
    refreshed_mentor = get_mentor(ntu_mentor.mentor_id, data_dir=tmp_path)
    assert refreshed_mentor is not None
    assert "2027-01-10 20:00-20:30" not in refreshed_mentor.remaining_slots
    with pytest.raises(ValueError, match="已被預約"):
        create_mentor_booking(
            ntu_mentor.mentor_id,
            MentorBookingCreate(
                student_alias="成大資工 C 同學",
                student_home_school="ncku",
                selected_slot="2027-01-10 20:00-20:30",
            ),
            student_user_id="user-ncku-02",
            data_dir=tmp_path,
        )

    # Pre-confirmation message blocks PII / contact info / bank scams
    with pytest.raises(ValueError):
        post_booking_message(
            booking.booking_id,
            sender_role="student",
            sender_alias="長庚管院 L 同學",
            body="先加我 LINE ID: secret_line_123 聊細節",
            data_dir=tmp_path,
        )
    with pytest.raises(ValueError):
        post_booking_message(
            booking.booking_id,
            sender_role="mentor",
            sender_alias="臺大管院 K 學姐",
            body="先轉到我的帳號 012-3456-7890-12",
            data_dir=tmp_path,
        )

    # Clean pre-confirmation message succeeds
    updated = post_booking_message(
        booking.booking_id,
        sender_role="student",
        sender_alias="長庚管院 L 同學",
        body="請問諮詢前需要先準備我的選課清單嗎？",
        data_dir=tmp_path,
    )
    assert len(updated.messages) == 1

    # Cannot jump directly requested -> completed
    with pytest.raises(ValueError):
        transition_mentor_booking_status(booking.booking_id, "completed", data_dir=tmp_path)

    # Confirm booking -> unlocks contact coordination for the 30-min call
    confirmed = transition_mentor_booking_status(booking.booking_id, "confirmed", data_dir=tmp_path)
    assert confirmed.status == "confirmed"
    assert confirmed.confirmed_at is not None
    assert confirmed.contact_sharing_unlocked is True

    # Post-confirmation message allows sharing meeting contact / email (still blocks national ID)
    after_confirm = post_booking_message(
        booking.booking_id,
        sender_role="mentor",
        sender_alias="臺大管院 K 學姐",
        body="已確認時段，會議邀請已寄至 meet-invite@ntu.edu.tw 備用。",
        data_dir=tmp_path,
    )
    assert len(after_confirm.messages) == 2

    with pytest.raises(ValueError, match="身分證"):
        post_booking_message(
            booking.booking_id,
            sender_role="student",
            sender_alias="長庚管院 L 同學",
            body="我身分證是 A123456789",
            data_dir=tmp_path,
        )

    # Complete booking -> terminal
    completed = transition_mentor_booking_status(booking.booking_id, "completed", data_dir=tmp_path)
    assert completed.status == "completed"
    assert completed.completed_at is not None
    with pytest.raises(ValueError):
        transition_mentor_booking_status(booking.booking_id, "cancelled", data_dir=tmp_path)

    # Cancellation on a separate booking releases the slot cleanly
    booking2 = create_mentor_booking(
        ntu_mentor.mentor_id,
        MentorBookingCreate(
            student_alias="北大企管 W 同學",
            student_home_school="ntpu",
            selected_slot="2027-01-12 21:00-21:30",
        ),
        student_user_id="user-ntpu-03",
        data_dir=tmp_path,
    )
    cancelled = transition_mentor_booking_status(
        booking2.booking_id,
        "cancelled",
        reason="時段衝突改期",
        data_dir=tmp_path,
    )
    assert cancelled.status == "cancelled"
    assert cancelled.cancellation_reason == "時段衝突改期"
    mentor_after_cancel = get_mentor(ntu_mentor.mentor_id, data_dir=tmp_path)
    assert mentor_after_cancel is not None
    assert "2027-01-12 21:00-21:30" in mentor_after_cancel.remaining_slots
    with pytest.raises(ValueError, match="已取消"):
        post_booking_message(
            booking2.booking_id,
            sender_role="student",
            sender_alias="北大企管 W 同學",
            body="已取消測試",
            data_dir=tmp_path,
        )


# ---------------------------------------------------------------------------
# Module 6: oia_portal.py tests
# ---------------------------------------------------------------------------


def test_oia_dashboard_cgu_pilot_and_all_supported_universities(tmp_path: Path) -> None:
    cgu_dash = get_oia_dashboard("cgu", data_dir=tmp_path)
    assert cgu_dash.school_id == "cgu"
    assert cgu_dash.school_name == "長庚大學"
    assert cgu_dash.is_pilot_school is True
    assert cgu_dash.partner_count_hint == 78
    assert cgu_dash.subscription.annual_plan_tier == "pilot_partner"
    assert cgu_dash.subscription.license_status == "pilot_active"
    assert len(cgu_dash.base_brochure["required_documents"]) == len(CGU_REQUIRED_DOCUMENTS)
    assert cgu_dash.effective_brochure["verified_by_oia"] is False
    # Fresh state: zero fabricated analytics
    assert cgu_dash.total_faq_signals == 0
    assert cgu_dash.total_document_gap_signals == 0
    assert cgu_dash.anonymous_faq_clusters == []
    assert cgu_dash.anonymous_document_gap_stats == []

    # Every single university in SUPPORTED_UNIVERSITIES works cleanly
    assert cgu_dash.supported_school_count == len(SUPPORTED_UNIVERSITIES)
    for uni in SUPPORTED_UNIVERSITIES:
        dash = get_oia_dashboard(uni.id, data_dir=tmp_path)
        assert dash.school_id == uni.id
        assert dash.school_name == uni.school_name
        assert dash.official_url == uni.official_url


def test_oia_brochure_upsert_and_append_only_revisions(tmp_path: Path) -> None:
    entry1, rev1 = upsert_oia_brochure_update(
        "cgu",
        OiaBrochureUpdateCreate(
            application_deadline="2027-03-20 17:00",
            study_plan_limit="116-2 起讀書計畫中文或英文以 A4 2 頁為上限。",
            official_notice_note="配合春季學期行事曆調整線上送件截止日。",
            official_notice_url="https://www.cgu.edu.tw/oia-ch/Subject/Detail/85785?nodeId=15817",
        ),
        officer_id="oia-cgu-chen",
        data_dir=tmp_path,
    )
    assert entry1.verified_by_oia is True
    assert entry1.updated_by_officer == "oia-cgu-chen"
    assert entry1.revision_number == 1
    assert rev1.revision_number == 1

    # Second update on partner school quota
    entry2, rev2 = upsert_oia_brochure_update(
        "cgu",
        OiaBrochureUpdateCreate(
            partner_school="Lincoln University",
            partner_quota_status="waitlist",
            official_notice_note="本梯次正取已滿，現改列候補名單。",
        ),
        officer_id="oia-cgu-lin",
        data_dir=tmp_path,
    )
    assert entry2.entry_key.startswith("partner:")
    assert entry2.partner_quota_status == "waitlist"
    assert entry2.verified_by_oia is True
    assert rev2.revision_number == 2

    # Third update amends home brochure deadline (even when UI sends partner_school='全校簡章')
    entry3, rev3 = upsert_oia_brochure_update(
        "cgu",
        OiaBrochureUpdateCreate(
            entry_key="home_brochure",
            partner_school="全校簡章",
            application_deadline="2027-03-27 17:00",
            official_notice_note="延長補件至 3/27 17:00。",
        ),
        officer_id="oia-cgu-chen",
        data_dir=tmp_path,
    )
    assert entry3.entry_key == "home_brochure"
    assert entry3.revision_number == 3
    assert entry3.study_plan_limit == "116-2 起讀書計畫中文或英文以 A4 2 頁為上限。"
    assert rev3.revision_number == 3

    dash = get_oia_dashboard("cgu", data_dir=tmp_path)
    assert dash.effective_brochure["verified_by_oia"] is True
    assert dash.effective_brochure["updated_by_officer"] == "oia-cgu-chen"
    assert dash.effective_brochure["application_deadline"] == "2027-03-27 17:00"
    assert len(dash.brochure_entries) == 2  # home_brochure + Lincoln partner entry
    # Append-only revision history preserves all 3 immutable revisions
    assert [r.revision_number for r in dash.revision_history] == [1, 2, 3]
    assert dash.revision_history[0].changes["application_deadline"] == "2027-03-20 17:00"
    assert dash.revision_history[2].changes["application_deadline"] == "2027-03-27 17:00"

    # Rejects non-HTTPS notice URL
    with pytest.raises(ValidationError):
        OiaBrochureUpdateCreate(official_notice_url="http://insecure.example.com")


def test_oia_anonymous_signals_k_anonymity_and_zero_pii(tmp_path: Path) -> None:
    # Reject PII or free-text categories
    with pytest.raises(ValueError):
        record_anonymous_oia_signal("cgu", "faq", "student@cgu.edu.tw", data_dir=tmp_path)
    with pytest.raises(ValueError):
        record_anonymous_oia_signal("cgu", "document_gap", "王小明忘記簽名", data_dir=tmp_path)
    with pytest.raises(ValueError):
        record_anonymous_oia_signal("cgu", "invalid_kind", "word_limit", data_dir=tmp_path)

    # Below MIN_ANONYMITY_COUNT (e.g. 3 signals): category count is masked (None)
    for _ in range(MIN_ANONYMITY_COUNT - 2):
        receipt = record_anonymous_oia_signal("cgu", "faq", "deadline", data_dir=tmp_path)
        assert receipt.meets_anonymity_threshold is False

    dash_below = get_oia_dashboard("cgu", data_dir=tmp_path)
    assert dash_below.total_faq_signals == MIN_ANONYMITY_COUNT - 2
    assert len(dash_below.anonymous_faq_clusters) == 1
    assert dash_below.anonymous_faq_clusters[0].category == "deadline"
    assert dash_below.anonymous_faq_clusters[0].suppressed is True
    assert dash_below.anonymous_faq_clusters[0].count is None

    # Reach MIN_ANONYMITY_COUNT for both FAQ and document gap categories
    for _ in range(2):
        receipt = record_anonymous_oia_signal("cgu", "faq", "deadline", data_dir=tmp_path)
    assert receipt.meets_anonymity_threshold is True

    for _ in range(MIN_ANONYMITY_COUNT + 1):
        record_anonymous_oia_signal("cgu", "document_gap", "signature_missing", data_dir=tmp_path)
    for _ in range(2):
        record_anonymous_oia_signal("cgu", "document_gap", "word_limit", data_dir=tmp_path)

    dash_above = get_oia_dashboard("cgu", data_dir=tmp_path)
    assert dash_above.anonymous_faq_clusters[0].suppressed is False
    assert dash_above.anonymous_faq_clusters[0].count == MIN_ANONYMITY_COUNT

    gaps = {g.category: g for g in dash_above.anonymous_document_gap_stats}
    assert gaps["signature_missing"].suppressed is False
    assert gaps["signature_missing"].count == MIN_ANONYMITY_COUNT + 1
    assert gaps["word_limit"].suppressed is True
    assert gaps["word_limit"].count is None

    # Verify raw persisted state contains ONLY aggregate integers under oia_signals
    raw_file = json.loads((tmp_path / CORE_B_STATE_FILENAME).read_text(encoding="utf-8"))
    assert raw_file["oia_signals"]["cgu"] == {
        "faq": {"deadline": MIN_ANONYMITY_COUNT},
        "document_gap": {
            "signature_missing": MIN_ANONYMITY_COUNT + 1,
            "word_limit": 2,
        },
    }


# ---------------------------------------------------------------------------
# Module 7: survival_pack.py tests
# ---------------------------------------------------------------------------


def test_survival_pack_all_countries_timeline_official_links_and_affiliate_disclosure() -> None:
    departure = date(2027, 9, 1)
    expected_offsets = {
        "T-90": -90,
        "T-60": -60,
        "T-30": -30,
        "T-14": -14,
        "T-7": -7,
        "D+1": 1,
        "D+14": 14,
    }

    for slug in SUPPORTED_COUNTRY_SLUGS:
        pack = build_survival_pack(
            SurvivalPackRequest(
                country_slug=slug,
                departure_date=departure,
                partner_school="Sample Host University",
                duration_months=10,
            )
        )
        assert pack.country_slug == slug
        assert pack.departure_date == "2027-09-01"
        assert len(pack.tasks) == 7
        assert [t.milestone for t in pack.tasks] == [
            "T-90",
            "T-60",
            "T-30",
            "T-14",
            "T-7",
            "D+1",
            "D+14",
        ]
        # Verify exact computed due dates and chronological order
        for task in pack.tasks:
            expected_due = (departure + timedelta(days=expected_offsets[task.milestone])).isoformat()
            assert task.due_date == expected_due
            assert task.official_links  # Every task links real official authority

        # All 4 categories represented
        assert {t.category for t in pack.tasks} == {"visa", "insurance", "esim", "banking"}
        # All 3 commercial partner offer categories present with mandatory disclosure
        assert {o.category for o in pack.partner_offers} == {"insurance", "esim", "remittance"}
        for offer in pack.partner_offers:
            assert offer.is_affiliate is True
            assert offer.disclosure_badge == AFFILIATE_DISCLOSURE_BADGE
            assert offer.disclosure_text == AFFILIATE_DISCLOSURE_TEXT
            assert offer.privacy_policy_url == PARTNER_OFFERS_PRIVACY_URL

    # Verify reuse of student_survival.py official URLs for covered countries
    expected_official_urls = {
        "japan": JAPAN_IMMIGRATION_URL,
        "korea": KOREA_RESIDENCE_URL,
        "france": FRANCE_VISA_URL,
        "poland": POLAND_VISA_URL,
        "vietnam": VIETNAM_EVISA_URL,
        "thailand": THAILAND_ED_VISA_URL,
    }
    for slug, expected_url in expected_official_urls.items():
        pack = build_survival_pack(SurvivalPackRequest(country_slug=slug, departure_date=departure))
        all_urls = {src.url for src in pack.official_sources}
        assert expected_url in all_urls

    # Verify alias normalization
    assert normalize_country_slug("south-korea") == "korea"
    assert normalize_country_slug("日本") == "japan"
    assert normalize_country_slug("United Kingdom") == "uk"
    assert normalize_country_slug("美國") == "usa"
    assert normalize_country_slug("unknown-country") == "other"


def test_survival_pack_task_toggle_persistence_per_user(tmp_path: Path) -> None:
    req = SurvivalPackRequest(country_slug="japan", departure_date=date(2027, 4, 1))
    initial = build_survival_pack(req, user_id="student-a", data_dir=tmp_path)
    assert initial.completed_count == 0
    assert initial.completion_percent == 0

    first_task_id = initial.tasks[0].task_id
    toggled_on = toggle_survival_task("student-a", first_task_id, data_dir=tmp_path)
    assert toggled_on.completed is True
    assert toggled_on.completed_at is not None
    assert first_task_id in toggled_on.completed_task_ids

    # User A sees saved completion; User B remains isolated at 0
    hydrated_a = build_survival_pack(req, user_id="student-a", data_dir=tmp_path)
    hydrated_b = build_survival_pack(req, user_id="student-b", data_dir=tmp_path)
    assert hydrated_a.completed_count == 1
    assert hydrated_a.tasks[0].completed is True
    assert hydrated_a.completion_percent == round(1 / 7 * 100)
    assert hydrated_b.completed_count == 0
    assert hydrated_b.tasks[0].completed is False

    # Toggling again unchecks cleanly
    toggled_off = toggle_survival_task("student-a", first_task_id, data_dir=tmp_path)
    assert toggled_off.completed is False
    assert toggled_off.completed_at is None
    hydrated_a2 = build_survival_pack(req, user_id="student-a", data_dir=tmp_path)
    assert hydrated_a2.completed_count == 0
