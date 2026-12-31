"""The first visit to 我的申請 asks for the student's conditions once, then shows the schools that fit them."""
import requests
from playwright.sync_api import expect

from .conftest import enter_public_site, sign_in

SCHOOL = "長庚大學"
QUESTION = "#application-path .setup-form"


def open_first_visit(page, live_server):
    page.add_init_script(f"localStorage.setItem('exchange-guide-home-school', '{SCHOOL}')")
    session = sign_in(page, live_server, school=SCHOOL)
    enter_public_site(page, live_server, "my-application")
    expect(page.locator(QUESTION)).to_be_visible(timeout=20_000)
    return session


def answer_who_you_are(page):
    page.locator("#setup-college").select_option("工學院")
    page.locator("#setup-department").select_option("資訊工程學系")
    page.locator(".setup-pills label", has_text="大學部").click()


def saved_conditions(live_server, session):
    answer = requests.get(f"{live_server.base_url}/account/workspace", params={"home_school": SCHOOL}, timeout=20,
                          headers={"Authorization": f"Bearer {session['access_token']}"}).json()
    return ((answer["workspace"].get("selection_conditions") or {}).get("profile") or {})


def test_the_conditions_are_asked_first_and_only_once(page, live_server):
    session = open_first_visit(page, live_server)
    form = page.locator(QUESTION)
    expect(page.locator(".first-steps-journey [aria-current=step]")).to_contain_text("我的條件")

    # Without a college and a level nothing can be compared; the page says which one is missing.
    form.get_by_role("button", name="下一步").click()
    expect(page.locator(".setup-error")).to_have_text("請選擇你的學院。")
    answer_who_you_are(page)
    expect(page.locator(".setup-error")).to_be_hidden()
    expect(page.locator(".setup-count")).to_contain_text("可以考慮")
    form.get_by_role("button", name="下一步").click()
    page.locator(".setup-pills label", has_text="2027 春季").click()
    form.get_by_role("button", name="下一步").click()
    page.locator("#setup-academic-score").fill("120")
    form.get_by_role("button", name="看適合我的學校").click()
    expect(page.locator(".setup-error")).to_contain_text("介於 0 到 100 之間")
    page.locator("#setup-academic-score").fill("85")
    page.locator("#setup-language-test").select_option("toeic")
    page.locator("#setup-language-score").fill("800")
    form.get_by_role("button", name="看適合我的學校").click()

    line = page.locator("#application-path .condition-line")
    for fact in ("資訊工程學系", "大學部", "2027 春季", "平均 85", "TOEIC 800"):
        expect(line).to_contain_text(fact)
    expect(page.locator(".fit-list [data-path-target]").first).to_be_visible()
    expect(page.locator(".fit-card h2")).to_be_focused()
    page.wait_for_function("() => document.querySelector('#account-workspace-sync-label')?.textContent === '已同步'")
    saved = saved_conditions(live_server, session)
    assert (saved["college"], saved["department"], saved["degree_level"]) == ("工學院", "資訊工程學系", "大學部")
    assert (saved["academic_score"], saved["language_test"], saved["language_score"], saved["target_term"]) == (85, "toeic", 800, "2027-spring")

    # Next visit: the schools, not the questions.
    page.reload()
    expect(line).to_contain_text("TOEIC 800", timeout=20_000)
    expect(page.locator(QUESTION)).to_have_count(0)

    # 推薦學校 reads the same conditions: one line, results at once, and the full form behind 修改.
    page.evaluate("location.hash = '#advisor'")
    expect(page.locator("#advisor .condition-line")).to_contain_text("資訊工程學系")
    expect(page.locator("#advisor-form")).to_be_hidden()
    expect(page.locator("#advisor-result-content .advisor-school-card").first).to_be_visible(timeout=20_000)
    page.locator("#advisor [data-conditions-open]").click()
    expect(page.locator("#advisor-form")).to_be_visible()
    expect(page.locator("#advisor-college")).to_have_value("工學院")

    # The chosen school opens a plan that already holds the conditions.
    page.evaluate("location.hash = '#my-application'")
    page.locator(".fit-list [data-path-target]").first.click()
    expect(page.locator("#plan-dialog")).to_be_visible()
    expect(page.locator("#create-college")).to_have_value("工學院")


def test_what_is_being_answered_survives_an_account_refresh_and_each_answer_is_kept(page, live_server):
    session = open_first_visit(page, live_server)
    answer_who_you_are(page)
    page.evaluate("loadAccountWorkspace()")
    page.wait_for_function("() => document.querySelector('#account-workspace-sync-label')?.textContent === '已同步'")
    expect(page.locator("#setup-department")).to_have_value("資訊工程學系")
    page.locator(QUESTION).get_by_role("button", name="下一步").click()
    expect(page.get_by_role("heading", name="想去哪裡、什麼時候出發？")).to_be_visible()

    # The first answer is saved already: the later questions are optional and never asked again on their own.
    page.wait_for_function("() => document.querySelector('#account-workspace-sync-label')?.textContent === '已同步'")
    assert saved_conditions(live_server, session)["college"] == "工學院"
    page.reload()
    expect(page.locator("#application-path .condition-line")).to_contain_text("語言待補", timeout=20_000)
    page.locator("#application-path [data-setup-edit]").click()
    expect(page.locator("#setup-college")).to_have_value("工學院")


def test_the_questions_can_be_passed_over(page, live_server):
    open_first_visit(page, live_server)
    page.locator("#empty-create").click()
    expect(page.locator("#plan-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("link", name="先逛全部學校", exact=True).click()
    expect(page.locator("#partners")).to_be_visible()


def test_an_account_that_already_has_a_plan_can_fill_in_and_change_its_conditions(page, live_server):
    page.add_init_script(f"localStorage.setItem('exchange-guide-home-school', '{SCHOOL}')")
    session = sign_in(page, live_server, school=SCHOOL)
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    partners = requests.get(f"{live_server.base_url}/student-dashboard", params={"school": SCHOOL}, timeout=20).json()["partner_universities"]
    requests.post(f"{live_server.base_url}/account/application-paths", headers=headers, timeout=20, json={
        "revision": 0, "home_school": SCHOOL, "target_school": partners[0]["school_name"], "academic_year": "116",
        "departure_year": "2027", "semester": "fall", "college": "工學院", "department": "資訊工程學系", "degree_level": "大學部",
    }).raise_for_status()
    enter_public_site(page, live_server, "my-application")
    form, plan, line = page.locator(QUESTION), page.locator("#today-view"), page.locator("#plan-conditions .condition-line")

    # What the plan knows is filled in already; the plan waits behind the questions.
    expect(form).to_be_visible(timeout=20_000)
    expect(page.locator("#setup-department")).to_have_value("資訊工程學系")
    expect(plan).to_be_hidden()
    page.get_by_role("button", name="之後再填，先看計畫").click()
    expect(plan).to_be_visible()
    expect(line).to_contain_text("還沒填")
    line.get_by_role("button", name="填寫").click()
    form.get_by_role("button", name="下一步").click()
    expect(page.locator("input[name=setup-term]:checked")).to_have_value("2027-fall")
    form.get_by_role("button", name="下一步").click()
    page.locator("#setup-academic-score").fill("88")
    form.get_by_role("button", name="儲存我的條件").click()
    expect(line).to_contain_text("平均 88")
    expect(plan).to_be_visible()
    page.wait_for_function("() => document.querySelector('#account-workspace-sync-label')?.textContent === '已同步'")
    assert saved_conditions(live_server, session)["academic_score"] == 88

    # Next visit: the plan, with the conditions as one line that can be changed.
    page.reload()
    expect(line).to_contain_text("平均 88", timeout=20_000)
    expect(plan).to_be_visible()
    line.get_by_role("button", name="修改").click()
    expect(page.locator("#setup-college")).to_have_value("工學院")
    page.get_by_role("button", name="先不改，回到計畫").click()
    expect(plan).to_be_visible()
