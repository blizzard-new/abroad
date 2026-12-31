"""End-to-end HTTP integration tests for all 7 UniWay platform services, /services, /oia, /login, and anti-fabrication."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from exchange_info.api import create_app


def _register_and_login(
    client: TestClient,
    *,
    email: str,
    display_name: str,
    password: str = "ExchangePass2026!",
) -> dict:
    req_resp = client.post("/auth/email-verification/request", json={"email": email})
    assert req_resp.status_code == 202, req_resp.text
    code = req_resp.json()["development_code"]
    conf_resp = client.post(
        "/auth/email-verification/confirm",
        json={"email": email, "code": code},
    )
    assert conf_resp.status_code == 200, conf_resp.text
    token = conf_resp.json()["verification_token"]

    reg_resp = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": display_name,
            "email_verification_token": token,
            "accept_terms": True,
        },
    )
    assert reg_resp.status_code == 201, reg_resp.text
    return reg_resp.json()


@pytest.fixture()
def app_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("EXCHANGE_AUTH_METHODS", "google,email")
    monkeypatch.setenv("EXCHANGE_EMAIL_VERIFICATION_MODE", "development")
    monkeypatch.setenv("EXCHANGE_CONTENT_ADMIN_EMAILS", "admin@cgu.edu.tw")
    app = create_app(data_dir=tmp_path)
    return TestClient(app)


def test_services_have_no_page_of_their_own(app_client: TestClient) -> None:
    old = app_client.get("/services", params={"partner_offer": "esim"}, follow_redirects=False)
    assert old.status_code == 308
    assert old.headers["location"] == "/?partner_offer=esim", "links already sent out keep what they carry"
    home = app_client.get("/").text + app_client.get("/static/app-shell-panels.html").text
    assert "/services" not in home
    # Each service is a page of the app, next to the task it helps with.
    for page in ("credit-map", "doc-review", "mentors", "shell-market", "comeback-plan", "survival-pack"):
        assert f'data-university-page="{page}"' in home, page


def test_html_surfaces_render_oia_and_login(app_client: TestClient) -> None:

    oia_resp = app_client.get("/oia")
    assert oia_resp.status_code == 200
    assert "國際處後台" in oia_resp.text

    login_resp = app_client.get("/login")
    assert login_resp.status_code == 200
    assert "login-aerie.css" in login_resp.text
    assert "登入 UniWay" in login_resp.text

    home_resp = app_client.get("/")
    assert home_resp.status_code == 200
    assert "home-tail.bundle.css" in home_resp.text
    assert "home-views-3.bundle.css" in home_resp.text
    assert "login-aerie.js" in home_resp.text
    assert "midone" in app_client.get("/static/home-tail.bundle.css").text or "--fade-start" in app_client.get("/static/home-tail.bundle.css").text
    assert "aerie-" in app_client.get("/static/home-views-3.bundle.css").text

    panels_resp = app_client.get("/static/app-shell-panels.html")
    assert panels_resp.status_code == 200
    assert 'id="auth-dialog"' in panels_resp.text


def test_waseda_and_ntu_have_zero_fabricated_students_and_counts(app_client: TestClient) -> None:
    ntu = app_client.get("/network-effects/status", params={"school": "ntu"}).json()
    assert ntu["active_plan_count"] == 0
    assert ntu["preference_heat_unlocked"] is False

    waseda_json = app_client.get(
        "/cross-school-partners/japan/waseda-university",
        params={"home": "ntu"},
    ).json()
    assert waseda_json["admitted_student_connect"]["admitted_count"] == 0
    assert waseda_json["admitted_student_connect"]["connections"] == []

    waseda_html = app_client.get("/partners/japan/waseda-university").text
    assert 'id="cs-admitted-empty"' in waseda_html
    assert "目前尚無本屆錄取生報到" in waseda_html
    assert "目前已報到 3 位" not in waseda_html
    assert "政大傳播 Y 同學" not in waseda_html
    assert "交換生 A 同學" not in waseda_html
    assert 'id="cs-btn-copy-dcard-admitted-post"' not in waseda_html


def test_credit_map_and_season_pass_flow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXCHANGE_AUTH_METHODS", "google,email")
    monkeypatch.setenv("EXCHANGE_EMAIL_VERIFICATION_MODE", "development")
    app = create_app(data_dir=tmp_path)
    submitter = TestClient(app)
    viewer = TestClient(app)

    # Empty state starts strictly at 0
    empty = viewer.get("/api/services/credit-map").json()
    assert empty["total_count"] == 0
    assert empty["items"] == []

    # Returnee logs a real credit transfer case
    _register_and_login(submitter, email="returnee@ntu.edu.tw", display_name="返國學長")
    created = submitter.post(
        "/api/services/credit-map",
        json={
            "home_school": "ntu",
            "home_department": "資訊工程學系",
            "partner_country": "日本",
            "partner_school": "早稻田大學",
            "foreign_course_code": "CS301",
            "foreign_course_name": "Machine Learning",
            "foreign_credits": 2,
            "home_course_code": "CSIE5043",
            "home_course_name": "機器學習",
            "home_credits": 3,
            "decision": "approved",
            "exchange_term": "114-2",
            "syllabus_note": "附上完整英文課綱與作業比例即可由系辦核准。",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["verified_school_email"] is True

    # Free viewer sees mapping but notes are locked
    _register_and_login(viewer, email="junior@ntu.edu.tw", display_name="大三學弟")
    free_view = viewer.get("/api/services/credit-map", params={"department": "資訊工程"}).json()
    assert free_view["total_count"] == 1
    assert free_view["items"][0]["notes_locked"] is True
    assert free_view["items"][0]["syllabus_note"] is None
    assert viewer.get("/api/services/credit-map/export.csv").status_code == 403

    # Activate Season Pass (NT$490 / 120d)
    pass_resp = viewer.post(
        "/api/services/season-pass/checkout",
        json={"payment_method": "bank_transfer", "payment_reference": "PASS-12345", "activate_immediately": True},
    )
    assert pass_resp.status_code == 200
    assert pass_resp.json()["is_active"] is True
    assert pass_resp.json()["price_ntd"] == 490

    unlocked = viewer.get("/api/services/credit-map", params={"department": "資訊工程"}).json()
    assert unlocked["items"][0]["notes_locked"] is False
    assert "完整英文課綱" in unlocked["items"][0]["syllabus_note"]

    csv_resp = viewer.get("/api/services/credit-map/export.csv")
    assert csv_resp.status_code == 200
    assert "Machine Learning" in csv_resp.text


def test_document_review_precheck_order_payment_and_48h_delivery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXCHANGE_AUTH_METHODS", "google,email")
    monkeypatch.setenv("EXCHANGE_EMAIL_VERIFICATION_MODE", "development")
    monkeypatch.setenv("EXCHANGE_CONTENT_ADMIN_EMAILS", "reviewer@cgu.edu.tw")
    app = create_app(data_dir=tmp_path)
    student = TestClient(app)
    admin = TestClient(app)

    _register_and_login(student, email="applicant@cgu.edu.tw", display_name="長庚申請生")
    _register_and_login(admin, email="reviewer@cgu.edu.tw", display_name="UniWay 健檢師")

    draft = (
        "申請動機與背景：就讀長庚大學資訊工程學系，對人工智慧與醫療影像分析深感興趣。\n"
        "選校理由：目標申請慕尼黑工業大學，修習英語授課之 Computer Vision 與 Biomedical AI 課程。\n"
        "研修與修課規劃：預計修習 15 ECTS 並參與專題實驗室討論。\n"
        "返國後銜接與職涯目標：將跨領域研究經驗帶回畢業專題與研究所申請。\n"
    ) * 2

    # Step 1: Automated rule precheck (both JSON and multipart file upload)
    pre_json = student.post(
        "/api/services/document-review/precheck",
        json={"home_school": "cgu", "document_type": "study_plan", "draft_text": draft},
    )
    assert pre_json.status_code == 200, pre_json.text
    assert pre_json.json()["home_school_id"] == "cgu"

    pre_file = student.post(
        "/api/services/document-review/precheck",
        data={"home_school": "cgu", "document_type": "study_plan"},
        files={"file": ("study_plan.txt", draft.encode("utf-8"), "text/plain")},
    )
    assert pre_file.status_code == 200, pre_file.text

    # Step 2: Order NT$699 full package + payment confirmation -> 48h SLA
    order_resp = student.post(
        "/api/services/document-review/orders",
        json={
            "plan_id": "full_package",
            "home_school": "cgu",
            "target_partners": ["慕尼黑工業大學"],
            "document_type": "study_plan",
            "draft_text": draft,
        },
    )
    assert order_resp.status_code == 201, order_resp.text
    order = order_resp.json()
    assert order["price_ntd"] == 699
    assert order["sla_hours"] == 48
    assert order["status"] == "pending_payment"

    paid = student.post(
        f"/api/services/document-review/orders/{order['order_id']}/confirm-payment",
        json={"payment_reference": "TRF-88210"},
    )
    assert paid.status_code == 200
    assert paid.json()["status"] == "paid_queued"
    assert paid.json()["due_at"] is not None

    # Reviewer starts and delivers annotations
    assert admin.post(f"/api/services/document-review/orders/{order['order_id']}/start").status_code == 200
    delivered = admin.post(
        f"/api/services/document-review/orders/{order['order_id']}/deliver",
        json={
            "summary_feedback": "結構完整，建議第二段補上具體 TUM 課程編號。",
            "brochure_compliance_score": 91,
            "annotations": [
                {
                    "section": "選校理由",
                    "severity": "suggestion",
                    "comment": "可具體列出 IN2354 課程名稱增加說服力。",
                    "suggested_rewrite": "預計修習 TUM IN2354 課程以銜接醫學影像研究。",
                }
            ],
        },
    )
    assert delivered.status_code == 200, delivered.text
    assert delivered.json()["status"] == "delivered"
    assert len(delivered.json()["annotations"]) == 1

    # Student can request included 1 revision on full_package
    rev = student.post(
        f"/api/services/document-review/orders/{order['order_id']}/revision",
        json={"revision_note": "已補上課程編號，請協助複檢。"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "revision_requested"


def test_shell_market_enforces_school_email_and_no_escrow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXCHANGE_AUTH_METHODS", "google,email")
    monkeypatch.setenv("EXCHANGE_EMAIL_VERIFICATION_MODE", "development")
    app = create_app(data_dir=tmp_path)
    gmail_user = TestClient(app)
    ntu_user = TestClient(app)
    cgu_user = TestClient(app)

    _register_and_login(gmail_user, email="random@gmail.com", display_name="一般信箱")
    _register_and_login(ntu_user, email="seller@ntu.edu.tw", display_name="臺大返國生")
    _register_and_login(cgu_user, email="buyer@cgu.edu.tw", display_name="長庚新生")

    # Non-school email blocked (403)
    blocked = gmail_user.post(
        "/api/services/shell-market",
        json={
            "listing_kind": "student_handover",
            "category": "bike",
            "partner_country": "日本",
            "partner_school": "早稻田大學",
            "home_school": "ntu",
            "title": "高田馬場通勤腳踏車轉讓",
            "description": "狀況良好含車鎖，九月初早稻田校門口面交。",
            "price_amount": 8000,
            "currency": "JPY",
        },
    )
    assert blocked.status_code == 403

    # Verified school email succeeds, no escrow enforced
    created = ntu_user.post(
        "/api/services/shell-market",
        json={
            "listing_kind": "student_handover",
            "category": "bike",
            "partner_country": "日本",
            "partner_school": "早稻田大學",
            "home_school": "ntu",
            "title": "高田馬場通勤腳踏車轉讓",
            "description": "狀況良好含車鎖，九月初早稻田校門口面交。",
            "price_amount": 8000,
            "currency": "JPY",
            "handover_window": "2026/09 上旬",
        },
    )
    assert created.status_code == 201, created.text
    listing = created.json()
    assert listing["platform_escrow"] is False
    assert listing["verified_school_email"] is True

    # Cross-school inquiry from CGU verified student succeeds
    inq = cgu_user.post(
        f"/api/services/shell-market/{listing['listing_id']}/inquire",
        json={"inquirer_school": "cgu", "inquirer_alias": "長庚新生", "message": "請問九月五日可以在西早稻田站面交看車嗎？"},
    )
    assert inq.status_code == 201
    assert inq.json()["platform_escrow"] is False

    # Scam bank transfer note rejected (422)
    scam = cgu_user.post(
        f"/api/services/shell-market/{listing['listing_id']}/inquire",
        json={"inquirer_school": "cgu", "inquirer_alias": "長庚新生", "message": "請先匯款到銀行帳號 01234567890123"},
    )
    assert scam.status_code == 422


def test_comeback_mentors_oia_and_survival_pack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXCHANGE_AUTH_METHODS", "google,email")
    monkeypatch.setenv("EXCHANGE_EMAIL_VERIFICATION_MODE", "development")
    monkeypatch.setenv("EXCHANGE_CONTENT_ADMIN_EMAILS", "oia@cgu.edu.tw")
    app = create_app(data_dir=tmp_path)
    mentor_client = TestClient(app)
    student_client = TestClient(app)
    oia_client = TestClient(app)

    # 4. Comeback plan
    comeback = student_client.post(
        "/api/services/comeback-plan/generate",
        json={
            "home_school": "cgu",
            "rejected_partners": ["早稻田大學"],
            "language_tests": [
                {"test_type": "toefl_ibt", "score": "95", "test_date": (date.today() - timedelta(days=120)).isoformat()},
                {"test_type": "jlpt", "score": "N1", "test_date": "2023-07-02"},
            ],
            "existing_documents": [
                {"doc_type": "study_plan", "title": "讀書計畫初稿", "status": "draft"},
            ],
            "preferred_regions": ["日本", "德國"],
        },
    )
    assert comeback.status_code == 200, comeback.text
    cb_data = comeback.json()
    assert len(cb_data["recovery_tracks"]) == 4
    assert len(cb_data["language_validity"]) == 2
    assert any(t["is_partner_referral"] and "合作轉介" in (t["disclosure_label"] or "") for t in cb_data["recovery_tracks"])

    # 5. Cross-school Mentors (18% commission)
    _register_and_login(mentor_client, email="alumni@nccu.edu.tw", display_name="政大早大學姐")
    _register_and_login(student_client, email="mentee@cgu.edu.tw", display_name="長庚同學")

    m_resp = mentor_client.post(
        "/api/services/mentors",
        json={
            "display_name": "政大早大學姐",
            "home_school": "nccu",
            "department": "傳播學院",
            "partner_country": "日本",
            "partner_school": "早稻田大學",
            "exchange_term": "114-1",
            "session_fee_ntd": 600,
            "topics": ["選課攻略", "宿舍申請"],
            "available_slots": ["2027-01-10 20:00", "2027-01-12 21:00"],
        },
    )
    assert m_resp.status_code == 201, m_resp.text
    mentor_id = m_resp.json()["mentor_id"]

    booking_resp = student_client.post(
        f"/api/services/mentors/{mentor_id}/book",
        json={
            "student_alias": "長庚同學",
            "student_home_school": "cgu",
            "selected_slot": "2027-01-10 20:00",
            "note": "想請教早稻田 SILS 選課抽籤經驗",
            "commission_rate": 0.18,
        },
    )
    assert booking_resp.status_code == 201, booking_resp.text
    booking = booking_resp.json()
    assert booking["is_cross_school_match"] is True
    assert booking["platform_fee_ntd"] == 108
    assert booking["mentor_payout_ntd"] == 492

    # 6. OIA Portal (CGU pilot + self-service update + anonymous stats)
    _register_and_login(oia_client, email="oia@cgu.edu.tw", display_name="長庚國際處承辦人")
    upd = oia_client.post(
        "/api/services/oia/cgu/updates",
        json={
            "entry_key": "早稻田大學",
            "partner_school": "早稻田大學",
            "partner_quota_status": "open",
            "application_deadline": "2027-03-15",
            "study_plan_limit": "中文或英文 2 頁 A4 以內",
            "official_notice_note": "116-1 梯次新增英語組 2 名。",
        },
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["entry"]["verified_by_oia"] is True

    for _ in range(5):
        sig = student_client.post("/api/services/oia/cgu/signals", json={"kind": "faq", "category": "language_requirement"})
        assert sig.status_code == 202

    dash = oia_client.get("/api/services/oia/cgu/dashboard").json()
    assert dash["is_pilot_school"] is True
    assert any(e["partner_school"] == "早稻田大學" and e["verified_by_oia"] for e in dash["brochure_entries"])
    faq_lang = next(item for item in dash["anonymous_faq_clusters"] if item["category"] == "language_requirement")
    assert faq_lang["count"] == 5 and faq_lang["suppressed"] is False

    # 7. Arrival Survival Pack + task toggle + disclosed affiliate offers
    dep = (date.today() + timedelta(days=120)).isoformat()
    pack_resp = student_client.post(
        "/api/services/survival-pack/plan",
        json={"country_slug": "japan", "departure_date": dep, "partner_school": "早稻田大學"},
    )
    assert pack_resp.status_code == 200, pack_resp.text
    pack = pack_resp.json()
    assert len(pack["tasks"]) >= 6
    assert all(offer["is_affiliate"] and "合作優惠" in offer["disclosure_badge"] for offer in pack["partner_offers"])
    assert all(offer["privacy_policy_url"] == "/privacy#partner-offers" for offer in pack["partner_offers"])

    first_task_id = pack["tasks"][0]["task_id"]
    toggled = student_client.post(
        f"/api/services/survival-pack/tasks/{first_task_id}/toggle",
        json={"completed": True},
    )
    assert toggled.status_code == 200
    assert toggled.json()["completed"] is True
