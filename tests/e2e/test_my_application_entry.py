"""我的申請 is the signed-in student's own space; everything outside it opens without an account."""
from uuid import uuid4

import pytest
import requests
from playwright.sync_api import expect

from .conftest import enter_public_site, open_navigation, sign_in

NTPU = "國立臺北大學"
ENTRY = '.uniway-public-nav a[data-public-route="my-application"]'
MEMBER_PAGES = ("my-application", "calendar", "favorites", "advisor", "eligibility", "application-center", "document-check",
                "writing-assistant", "documents", "doc-review", "survival-pack", "comeback-plan")
PUBLIC_PAGES = ("home", "partners", "forum", "mentors", "shell-market", "credit-map", "deadlines", "scholarships", "budget", "feedback")


def use_school(page, school=NTPU):
    page.add_init_script(f"localStorage.setItem('exchange-guide-home-school', '{school}')")


def go(page, route):
    page.evaluate("route => { location.hash = route; }", route)


def test_a_visitor_is_told_what_the_space_is_and_lands_in_it_after_signing_in(page, live_server):
    email = f"entry-{uuid4().hex[:10]}@example.com"
    live_server.register(email)
    use_school(page)
    enter_public_site(page, live_server)
    page.locator(ENTRY).click()
    gate = page.locator("#member-gate")
    expect(gate.get_by_role("heading", level=1)).to_have_text("登入後開啟我的申請")
    expect(page.locator("#application-path")).to_be_hidden()
    expect(page.locator("#member-rail")).to_be_hidden()
    gate.get_by_role("button", name="登入", exact=True).click()
    page.locator("#login-form input[name=email]").fill(email)
    page.locator("#login-form input[name=password]").fill("CodexE2E!2026")
    page.locator("#login-form button[type=submit]").click()
    # The address stayed the same, so signing in leads straight to the page that was asked for.
    expect(page.locator("#application-path")).to_be_visible(timeout=30_000)
    expect(gate).to_be_hidden()
    expect(page.locator("#member-rail")).to_be_visible()
    assert page.evaluate("location.hash") == "#my-application"


def test_every_personal_page_asks_for_an_account_and_no_public_page_does(page, live_server):
    use_school(page)
    enter_public_site(page, live_server)
    gate = page.locator("#member-gate")
    for route in MEMBER_PAGES:
        go(page, route)
        expect(gate).to_be_visible()
        expect(page.locator(f'[data-university-page="{route}"]:visible')).to_have_count(0)
    for route in PUBLIC_PAGES:
        go(page, route)
        expect(gate).to_be_hidden()
        expect(page.locator(".uniway-public-nav")).to_be_visible()
    assert set(MEMBER_PAGES) <= set(page.evaluate("[...MEMBER_PAGES]"))


def test_schools_picked_before_signing_in_join_the_account(page, live_server):
    email = f"picks-{uuid4().hex[:10]}@example.com"
    session = live_server.register(email)
    use_school(page, "長庚大學")
    enter_public_site(page, live_server, "partners")
    page.wait_for_function("() => state.dashboard && !state.partnerDataLoading")
    picked = page.evaluate("state.dashboard.partner_universities.slice(0, 2).map(item => item.school_name)")
    page.evaluate("names => names.forEach(toggleFavorite)", picked)
    go(page, "favorites")
    expect(page.locator(".member-gate-picks")).to_contain_text("2 所學校")
    page.locator("#member-gate").get_by_role("button", name="登入", exact=True).click()
    page.locator("#login-form input[name=email]").fill(email)
    page.locator("#login-form input[name=password]").fill("CodexE2E!2026")
    page.locator("#login-form button[type=submit]").click()
    expect(page.locator("#favorites .discovery-candidate")).to_have_count(2, timeout=30_000)
    # They are in the account, not only on this screen, and no longer kept on the device for the next visitor.
    page.wait_for_function("() => state.accountWorkspaceHasSynced && !Object.keys(state.accountWorkspacePending).length", timeout=15_000)
    cloud = requests.get(f"{live_server.base_url}/account/workspace", params={"home_school": "長庚大學"},
                         headers={"Authorization": f"Bearer {session['access_token']}"}, timeout=10).json()
    assert sorted(cloud["workspace"]["favorite_schools"]) == sorted(picked)
    assert page.evaluate("localStorage.getItem('uniway-discovery-v1:guest:長庚大學')") is None


def test_signing_out_closes_the_space(page, live_server):
    use_school(page)
    sign_in(page, live_server)
    enter_public_site(page, live_server, "favorites")
    expect(page.locator("#favorites")).to_be_visible()
    page.evaluate("logoutAccount()")
    expect(page.locator("#member-gate")).to_be_visible(timeout=15_000)
    expect(page.locator("#favorites")).to_be_hidden()
    expect(page.locator("#member-rail")).to_be_hidden()


def test_the_side_menu_leads_to_every_part_of_the_application(page, live_server):
    use_school(page)
    sign_in(page, live_server)
    enter_public_site(page, live_server, "my-application")
    rail = page.locator("#member-rail")
    for name, shown in (("日曆與費用", "#calendar"), ("收藏與選校", "#favorites"), ("申請文件", "#application-center"),
                        ("落地生存包", "#survival-pack"), ("落選復活計畫", "#comeback-plan"), ("總覽", "#application-path")):
        rail.get_by_role("link", name=name, exact=True).click()
        expect(page.locator(shown)).to_be_visible()
        expect(rail.get_by_role("link", name=name, exact=True)).to_have_attribute("aria-current", "page")
        expect(page.locator(ENTRY)).to_have_attribute("aria-current", "page")


def test_a_new_account_sees_zeros_and_no_sample_data(page, live_server):
    use_school(page)
    sign_in(page, live_server)
    enter_public_site(page, live_server, "my-application")
    figures = page.locator(".member-figure")
    expect(figures).to_have_count(4)
    values = {f.locator(".member-figure-label").inner_text(): f.locator("strong").inner_text() for f in figures.all()}
    assert values["收藏學校"].startswith("0") and values["接下來的日程"].startswith("0") and values["文件庫"].startswith("0"), values
    assert "示意" not in page.locator("#application-path").inner_text()


def test_the_old_schedule_address_still_opens_dates_and_tasks(page, live_server):
    use_school(page)
    sign_in(page, live_server)
    enter_public_site(page, live_server, "partners")
    go(page, "overview")
    expect(page.locator("#overview")).to_be_visible()
    assert page.evaluate("location.hash") == "#my-application?view=schedule"
    expect(page.locator('.uniway-public-nav [data-public-route="overview"]')).to_have_count(0)
    page.locator(ENTRY).click()
    expect(page.locator("#application-path")).to_be_visible()
    expect(page.locator("#overview")).to_be_hidden()


@pytest.mark.parametrize("width", [320, 390, 1280])
def test_the_sign_in_page_and_the_dashboard_fit_every_screen(page, live_server, width):
    page.set_viewport_size({"width": width, "height": 800})
    use_school(page)
    enter_public_site(page, live_server, "my-application")
    expect(page.locator("#member-gate")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    sign_in(page, live_server)
    page.reload()
    expect(page.locator("#application-path")).to_be_visible(timeout=30_000)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    open_navigation(page)
    expect(page.locator(ENTRY)).to_be_visible()
