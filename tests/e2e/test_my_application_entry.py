"""我的申請 is the signed-in student's own space; everything outside it opens without an account."""
from io import BytesIO
from uuid import uuid4

import pytest
import requests
from PIL import Image
from playwright.sync_api import expect

from .conftest import enter_public_site, open_navigation, pass_over_conditions, sign_in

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
                        ("放榜之後", "#survival-pack"), ("總覽", "#application-path")):
        rail.get_by_role("link", name=name, exact=True).click()
        expect(page.locator(shown)).to_be_visible()
        expect(rail.get_by_role("link", name=name, exact=True)).to_have_attribute("aria-current", "page")
        expect(page.locator(ENTRY)).to_have_attribute("aria-current", "page")
    # Both outcomes are under one entry: the page for students who got in, and a tab for those who did not.
    rail.get_by_role("link", name="放榜之後", exact=True).click()
    page.locator('.application-tools-heading a[href="#comeback-plan"]').click()
    expect(page.locator("#comeback-plan")).to_be_visible()
    expect(rail.get_by_role("link", name="放榜之後", exact=True)).to_have_attribute("aria-current", "page")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_chosen_entry_runs_into_the_panel_without_a_seam(page, live_server, theme):
    page.set_viewport_size({"width": 1440, "height": 900})
    use_school(page)
    page.add_init_script(f"localStorage.setItem('exchange-guide-theme', '{theme}')")
    sign_in(page, live_server)
    enter_public_site(page, live_server, "my-application")
    expect(page.locator("#application-path")).to_be_visible()
    # The chosen entry is painted in a transition; the picture is read once it has settled.
    page.wait_for_function("() => !document.getAnimations().some(item => item.playState === 'running' && item.effect?.target?.closest?.('#member-rail'))")
    chosen = page.locator("#member-rail a[aria-current=page]").bounding_box()
    panel = page.locator("#dashboard-view").bounding_box()
    assert chosen["y"] - panel["y"] >= 46, "the curve above the entry meets the panel's rounded corner"
    row = Image.open(BytesIO(page.screenshot())).convert("RGB")
    middle, edge = round(chosen["y"] + chosen["height"] / 2), round(chosen["x"] + chosen["width"])
    colours = {row.getpixel((x, middle)) for x in range(edge - 12, edge + 12)}
    assert len(colours) == 1, colours
    # The paint around them is one picture that stands still while the page moves; nothing covers it with a flat colour.
    paint = page.evaluate("() => [getComputedStyle(document.documentElement).backgroundAttachment, getComputedStyle(document.body).backgroundColor, getComputedStyle(document.body).backgroundImage]")
    assert set(paint[0].split(", ")) == {"fixed"} and paint[1:] == ["rgba(0, 0, 0, 0)", "none"], paint


def test_the_side_menu_folds_to_its_icons_and_stays_folded(page, live_server):
    page.set_viewport_size({"width": 1440, "height": 900})
    use_school(page)
    sign_in(page, live_server)
    enter_public_site(page, live_server, "my-application")
    fold, rail = page.get_by_role("button", name="側邊選單"), page.locator("#member-rail")
    documents = rail.get_by_role("link", name="申請文件")
    expect(fold).to_have_attribute("aria-expanded", "true")
    settled = "() => !document.getAnimations().some(item => item.playState === 'running' && item.effect?.target?.id === 'dashboard-view')"
    panel, icon = (lambda: page.locator("#application-path").bounding_box()), (lambda: documents.locator("svg").bounding_box())
    open_panel, open_icon = panel(), icon()
    fold.click()
    page.wait_for_function(settled)
    expect(fold).to_have_attribute("aria-expanded", "false")
    assert panel()["width"] == pytest.approx(open_panel["width"] + 150, abs=1)
    assert icon() == open_icon, "only the width moves"
    # The names are gone from sight and still name the links; one shows beside its icon under the pointer.
    name = documents.locator("span")
    expect(name).to_have_css("opacity", "0")
    documents.hover()
    expect(name).to_have_css("opacity", "1")
    documents.click()
    expect(page.locator("#application-center")).to_be_visible()
    page.reload()
    expect(rail).to_be_visible(timeout=30_000)
    expect(fold).to_have_attribute("aria-expanded", "false")
    assert rail.bounding_box()["width"] == pytest.approx(62, abs=1)
    # A narrow window has the drop-down, with its names, and nothing to fold.
    page.set_viewport_size({"width": 800, "height": 900})
    expect(fold).to_be_hidden()
    rail.locator(".member-rail-toggle").click()
    expect(name).to_have_css("opacity", "1")
    page.set_viewport_size({"width": 1440, "height": 900})
    fold.click()
    page.wait_for_function(settled)
    assert panel_width(page) == pytest.approx(open_panel["width"], abs=1)


def panel_width(page):
    return page.locator("#application-workspace").bounding_box()["width"]


def test_a_new_account_sees_one_first_step_and_no_sample_data(page, live_server):
    use_school(page)
    sign_in(page, live_server)
    enter_public_site(page, live_server, "my-application")
    path = page.locator("#application-path")
    expect(path.get_by_role("heading", name="你念哪個系所？")).to_be_visible()
    # Counters, charts and cards that repeat other pages do not come back.
    expect(page.locator(".member-figure, #member-figures, #member-charts, #member-aside")).to_have_count(0)
    assert "示意" not in path.inner_text()


def open_a_plan(page, live_server):
    pass_over_conditions(page)
    session = sign_in(page, live_server, school="長庚大學")
    made = requests.post(f"{live_server.base_url}/account/application-paths", timeout=20,
                         json={"home_school": "長庚大學", "target_school": "林肯大學 Lincoln University", "academic_year": "116",
                               "departure_year": "2027", "semester": "fall", "revision": 0},
                         headers={"Authorization": f"Bearer {session['access_token']}"})
    assert made.ok, made.text
    enter_public_site(page, live_server, "my-application")


def test_the_dashboard_lists_the_next_three_dates_of_the_students_calendar(page, live_server):
    use_school(page, "長庚大學")
    open_a_plan(page, live_server)
    dates = page.locator("#member-dates")
    expect(page.locator(".today-panel")).to_be_visible(timeout=30_000)
    expect(dates).to_be_hidden()
    page.evaluate("""() => {
      const day = n => localDateKey(new Date(Date.now() + n * 86400000));
      state.calendarEvents = [["過去的事", -3], ["第三件", 30], ["第一件", 5], ["第四件", 60], ["第二件", 9]].map(([title, n], i) =>
        ({ id: `own-${i}`, title, date: day(n), category: "other", origin: "personal", status: "todo", reminderDays: 0 }));
      renderApplicationCalendar();
    }""")
    expect(dates).to_be_visible()
    text = dates.inner_text()
    assert text.index("第一件") < text.index("第二件") < text.index("第三件")
    assert "第四件" not in text and "過去的事" not in text


def test_the_task_list_names_each_step_once_and_keeps_what_the_student_touched(page, live_server):
    use_school(page, "長庚大學")
    open_a_plan(page, live_server)
    expect(page.locator(".today-panel")).to_be_visible(timeout=30_000)
    go(page, "my-application?view=schedule")
    page.wait_for_function("() => UniWayMultiPlan.workRows().length && document.querySelector('#schedule-legacy .pr-task-title')", timeout=30_000)
    page.evaluate("UniWayTracker.render()")
    titles = page.locator("#schedule-legacy .pr-task-title")
    names = titles.all_inner_texts()
    assert len(names) == len(set(names)), names
    page.evaluate("() => { state.preparationTasks[UniWayMultiPlan.workRows()[0].id] = { status: 'preparing' }; UniWayTracker.render(); }")
    expect(titles).to_have_count(len(names) + 1)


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


# The page turns down WebGL that the processor draws, which is all a test machine has. The first script hides that, so the
# picture is drawn; the other two stand for the visitors who do not get it.
HIDE_RENDERER = """const find = WebGL2RenderingContext.prototype.getExtension;
WebGL2RenderingContext.prototype.getExtension = function (name) { return name === "WEBGL_debug_renderer_info" ? null : find.call(this, name); };"""
NO_WEBGL = """const get = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function (type, ...rest) { return type === "webgl2" ? null : get.call(this, type, ...rest); };"""
NO_GRAPHICS_CARD = """const read = WebGL2RenderingContext.prototype.getParameter;
WebGL2RenderingContext.prototype.getParameter = function (name) { return name === 37446 ? "Google SwiftShader" : read.call(this, name); };"""


def test_sign_in_in_the_bar_leads_to_this_page_and_stands_alone_there(page, live_server):
    """登入 opens the same page as 我的申請, also for a visitor who has not chosen a school, who is not asked for one here."""
    enter_public_site(page, live_server)
    open_navigation(page)
    account = page.locator("#account-button")
    account.click()
    gate = page.locator("#member-gate")
    expect(gate).to_be_visible()
    assert page.evaluate("location.hash") == "#my-application"
    expect(page.locator("#auth-dialog")).to_be_hidden()
    expect(page.locator("#school-onboarding")).to_be_hidden()
    expect(page.locator("#page-back")).to_be_hidden()
    expect(page.locator("#school-switcher")).to_be_hidden()
    # already here: it opens the form
    open_navigation(page)
    account.click()
    expect(page.locator("#auth-dialog")).to_be_visible()
    page.locator("#auth-dialog [data-close-auth]:not(.dialog-backdrop):visible").first.click()
    page.goto(f"{live_server.base_url}/#partners")
    expect(page.locator("#school-switcher")).to_have_count(1)
    expect(gate).to_be_hidden()


@pytest.mark.parametrize("size", [(1366, 768), (1789, 870), (1920, 1080)])
def test_the_words_of_the_sign_in_page_stand_in_the_middle_of_the_screen(page, live_server, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    use_school(page)
    enter_public_site(page, live_server, "my-application")
    words, links = page.locator(".member-gate-main"), page.locator(".member-gate-open")
    expect(words).to_be_visible(timeout=30_000)
    box = words.bounding_box()
    middle = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    assert abs(middle[0] - page.evaluate("document.documentElement.clientWidth / 2")) <= 2
    assert abs(middle[1] - size[1] / 2) <= 6, middle
    assert links.bounding_box()["y"] >= box["y"] + box["height"] + 24
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")


def test_the_sky_behind_the_sign_in_page_comes_and_goes_with_it(page, live_server):
    use_school(page)
    page.add_init_script(HIDE_RENDERER)
    loaded = []
    page.on("request", lambda request: loaded.append(request.url) if "gradient-ascii" in request.url else None)
    enter_public_site(page, live_server)
    sky, body = page.locator(".gate-sky"), page.locator("body")
    expect(sky).to_have_count(0)
    assert not loaded
    go(page, "my-application")
    # A gradient at once, then the picture over it where WebGL 2 works: never the white page. The browser prepares the
    # picture beside the page, which takes a while on a machine without a graphics card.
    expect(sky).to_have_count(1)
    assert "radial-gradient" in sky.evaluate("el => getComputedStyle(el, '::before').backgroundImage")
    expect(page.locator(".gate-sky canvas, .gate-sky.is-plain")).to_have_count(1, timeout=30_000)
    assert len(loaded) == 1
    box, height = sky.bounding_box(), page.evaluate("document.documentElement.scrollHeight")
    assert box["y"] == 0 and box["height"] >= height - 1 and box["width"] == page.viewport_size["width"]
    go(page, "partners")
    expect(sky).to_have_count(0)
    assert "gate-sky-on" not in body.get_attribute("class")
    go(page, "favorites")
    expect(sky).to_have_count(1)
    sign_in(page, live_server)
    page.reload()
    expect(page.locator("#member-rail")).to_be_visible(timeout=30_000)
    expect(sky).to_have_count(0)
    assert len(loaded) == 1  # a signed-in student never fetches it


@pytest.mark.parametrize("machine", [NO_WEBGL, NO_GRAPHICS_CARD], ids=["no-webgl", "no-graphics-card"])
def test_the_sign_in_page_stays_readable_without_the_picture(page, live_server, machine):
    use_school(page)
    page.add_init_script(machine)
    enter_public_site(page, live_server)
    go(page, "my-application")
    expect(page.locator(".gate-sky.is-plain")).to_have_count(1)
    expect(page.locator(".gate-sky canvas")).to_have_count(0)
    expect(page.locator("#member-gate").get_by_role("button", name="登入", exact=True)).to_be_visible()


def test_the_sky_is_still_for_someone_who_asked_for_less_motion(page, live_server):
    use_school(page)
    page.add_init_script(HIDE_RENDERER)
    page.emulate_media(reduced_motion="reduce")
    enter_public_site(page, live_server)
    go(page, "my-application")
    expect(page.locator(".gate-sky.is-open, .gate-sky.is-plain")).to_have_count(1, timeout=30_000)
    page.wait_for_timeout(500)
    # the light covers the page down to its bottom edge, not only the part above the words
    foot = Image.open(BytesIO(page.screenshot(clip={"x": 0, "y": page.viewport_size["height"] - 60, "width": 60, "height": 60}))).convert("RGB")
    assert foot.resize((1, 1)).getpixel((0, 0))[2] > 90
    clip = {"x": 0, "y": 150, "width": 300, "height": 200}
    first = page.screenshot(clip=clip)
    page.mouse.move(150, 250)
    page.wait_for_timeout(600)
    assert page.screenshot(clip=clip) == first


def test_my_application_has_no_school_button_and_stays_with_the_accounts_own_school(page, live_server):
    sign_in(page, live_server, school="長庚大學")
    enter_public_site(page, live_server, "partners")
    expect(page.locator("#school-switcher-label")).to_have_text("長庚大學")
    page.evaluate("setHomeSchool('國立中央大學')")  # what picking a school in 學校搜尋 does
    expect(page.locator("#school-switcher-label")).to_have_text("國立中央大學")
    for route in ("my-application", "favorites"):
        page.evaluate("(route) => { location.hash = route; }", route)
        expect(page.locator("#member-rail")).to_be_visible()
        expect(page.locator("#school-switcher")).to_be_hidden()
        assert page.evaluate("activeHomeSchool()") == "長庚大學"
    # a shared link to another school does not change whose application this is
    page.goto(f"{live_server.base_url}/?home=國立中央大學#my-application")
    expect(page.locator("#member-rail")).to_be_visible(timeout=20_000)
    page.wait_for_function("() => state.dashboard && activeHomeSchool() === '長庚大學'")
