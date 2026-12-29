"""What a student types in 選校規劃 is a draft: nothing is saved before it is submitted, and it ends with the session."""
from uuid import uuid4

import pytest
import requests
from playwright.sync_api import expect

from .conftest import enter_public_site, expand_details, sign_in


def fields(page):
    return page.evaluate("""() => ['advisor-academic-score', 'advisor-jlpt-level', 'advisor-question']
        .map(id => document.getElementById(id).value)""")


def type_draft(page, home):
    expand_details(page, "#advisor-qualification-fields")
    page.locator("#advisor-academic-score").fill("93")
    if home == "淡江大學":
        page.locator("#advisor-jlpt-level").select_option("N1")
    expand_details(page, "#advisor-form > .advisor-more-fields:not(#advisor-qualification-fields)")
    page.locator("#advisor-question").fill("合成未保存草稿，請核對當期文件。")


@pytest.mark.parametrize("home", ["長庚大學", "淡江大學"])
def test_a_typed_draft_is_not_saved_and_is_gone_after_signing_out(page, live_server, home):
    calls = []
    page.on("request", lambda r: calls.append(r.url) if r.method == "POST" and r.url.endswith("/advisor/plan") else None)
    session = sign_in(page, live_server)
    live_server.verify_student(session["profile"]["id"], university=home)
    page.add_init_script(f"localStorage.setItem('exchange-guide-home-school', '{home}')")
    enter_public_site(page, live_server, "advisor")
    page.wait_for_function("() => state.account && !state.homeSchoolLoading && state.accountWorkspaceLoadingCount === 0")
    page.evaluate("() => state.periodOptionsReady")
    type_draft(page, home)
    cloud = requests.get(f"{live_server.base_url}/account/workspace", params={"home_school": home},
        headers={"Authorization": f"Bearer {session['access_token']}"}, timeout=10)
    cloud.raise_for_status()
    assert not (cloud.json()["workspace"].get("selection_conditions") or {}).get("profile")
    assert page.evaluate("state.eligibilityProfile") is None
    assert page.evaluate("localStorage.getItem('exchange-guide-eligibility-profile')") is None
    assert calls == []
    page.evaluate("logoutAccount()")
    expect(page.locator("#member-gate")).to_be_visible(timeout=15_000)
    assert fields(page) == ["", "", ""]


def test_a_visitor_sees_no_form_and_the_account_brings_its_own_school(page, live_server):
    email = f"draft-other-home-{uuid4().hex[:10]}@example.com"
    session = live_server.register(email)
    live_server.verify_student(session["profile"]["id"], university="淡江大學")
    page.add_init_script("localStorage.setItem('exchange-guide-home-school', localStorage.getItem('exchange-guide-home-school') || '長庚大學')")
    enter_public_site(page, live_server, "advisor")
    expect(page.locator("#member-gate-title")).to_have_text("登入後使用選校規劃")
    expect(page.locator("#advisor-form")).to_be_hidden()
    page.locator("#member-gate").get_by_role("button", name="登入", exact=True).click()
    page.locator("#login-form input[name=email]").fill(email)
    page.locator("#login-form input[name=password]").fill("CodexE2E!2026")
    page.locator("#login-form button[type=submit]").click()
    expect(page.locator("#advisor-form")).to_be_visible(timeout=30_000)
    expect(page.locator("#school-switcher-label")).to_have_text("淡江大學")
    assert fields(page) == ["", "", ""]
