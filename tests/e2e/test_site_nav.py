"""The navigation bar as a visitor uses it: with a mouse, with the keyboard, on a phone, on the app and on reading pages."""
from __future__ import annotations

import io
import re

import pytest
from PIL import Image
from playwright.sync_api import expect

from .conftest import enter_public_site, open_navigation, sign_in

SCHOOL = "localStorage.setItem('exchange-guide-home-school', '長庚大學')"


def edge_step(page, bar: str, height: float) -> int:
    """The largest colour step across the bar's lower edge, near both sides of the window, on a 0-255 scale."""
    shot = Image.open(io.BytesIO(page.screenshot(animations="disabled"))).convert("RGB")
    bottom = int(page.locator(bar).bounding_box()["height"]) if not height else int(height)
    return max(abs(a - b) for x in (3, 6, shot.width - 7, shot.width - 4)
               for a, b in zip(shot.getpixel((x, bottom - 3)), shot.getpixel((x, bottom + 1))))


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1440])
def test_the_bar_has_the_same_background_as_the_page_under_it(page, live_server, width, theme):
    page.set_viewport_size({"width": width, "height": 800})
    page.add_init_script(SCHOOL + f";localStorage.setItem('exchange-guide-theme', '{theme}')")
    enter_public_site(page, live_server)
    bar = "#glass-navigation" if width > 900 else ".glass-mobile-header"
    for route in ("home", "partners", "forum"):
        page.evaluate("route => { location.hash = route; scrollTo(0, 0); }", route)
        page.wait_for_function("() => !document.getAnimations().some(a => a.id.startsWith('uniway:')) && scrollY === 0")
        assert edge_step(page, bar, 0) <= 3, (route, theme, width)
    page.goto(live_server.base_url + "/guides")
    assert edge_step(page, ".site-bar", 0) <= 3, ("/guides", theme, width)


def test_what_scrolls_under_the_bar_does_not_show_through(page, live_server):
    page.add_init_script(SCHOOL)
    enter_public_site(page, live_server)
    clip = {"x": 200, "y": 0, "width": 150, "height": 60}
    before = page.screenshot(clip=clip, animations="disabled")
    page.evaluate("scrollTo(0, 700)")
    expect(page.locator("html")).to_have_class(re.compile("is-scrolled"))
    assert page.screenshot(clip=clip, animations="disabled") == before


def test_menus_open_with_a_mouse_a_click_and_the_keyboard(page, live_server):
    page.add_init_script(SCHOOL)
    enter_public_site(page, live_server)
    tools, guides = page.locator("#nav-tools"), page.locator("#nav-guides")
    tools.locator("summary").hover()
    expect(tools.locator(".nav-panel")).to_be_visible()
    guides.locator("summary").hover()
    expect(guides.locator(".nav-panel")).to_be_visible()
    expect(tools.locator(".nav-panel")).to_be_hidden()
    page.mouse.move(640, 860)
    expect(guides.locator(".nav-panel")).to_be_hidden()
    # A click keeps the menu open after the pointer leaves.
    tools.locator("summary").click()
    page.mouse.move(640, 860)
    page.wait_for_timeout(500)
    expect(tools.locator(".nav-panel")).to_be_visible()
    page.keyboard.press("Escape")
    expect(tools.locator(".nav-panel")).to_be_hidden()
    expect(tools.locator("summary")).to_be_focused()
    page.keyboard.press("Enter")
    expect(tools.locator(".nav-panel")).to_be_visible()
    page.keyboard.press("Tab")
    expect(tools.get_by_role("link", name="學分抵免地圖")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#credit-map")).to_be_visible(timeout=20_000)
    expect(tools.locator(".nav-panel")).to_be_hidden()
    expect(tools.locator("summary")).to_have_attribute("aria-current", "true")


@pytest.mark.parametrize("width", [901, 1024, 1100, 1279, 1280, 1920])
def test_the_bar_fits_with_an_open_menu_at_every_width(page, live_server, width):
    page.set_viewport_size({"width": width, "height": 800})
    page.add_init_script(SCHOOL)
    enter_public_site(page, live_server)
    for name in ("nav-tools", "nav-guides"):
        page.locator(f"#{name} > summary").click()
        panel = page.locator(f"#{name} .nav-panel").bounding_box()
        assert panel["x"] >= 0 and panel["x"] + panel["width"] <= width, (name, panel)
    boxes = [page.locator(s).bounding_box() for s in (".uniway-header-brand", ".nav-pill", "#glass-navigation .topbar-actions", ".nav-cta")]
    for left, right in zip(boxes, boxes[1:]):
        assert left["x"] + left["width"] <= right["x"] + 1, boxes
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_a_long_name_does_not_push_the_buttons_under_the_menu(page, live_server):
    sign_in(page, live_server, name="Christopher Alexander Mont")
    enter_public_site(page, live_server)
    expect(page.locator("#notification-button")).to_be_visible()
    for width in (901, 1100, 1180, 1280, 1366, 1440):
        page.set_viewport_size({"width": width, "height": 800})
        pill, account, personal = (page.locator(s).bounding_box() for s in (".nav-pill", "#account-button", ".nav-cta"))
        for button in ("#theme-toggle", "#notification-button"):
            assert page.locator(button).bounding_box()["x"] >= pill["x"] + pill["width"], (width, button)
        assert account["x"] + account["width"] <= personal["x"], width
    page.locator("#notification-button").click()
    expect(page.locator("#notification-dialog")).to_be_visible()


def test_the_phone_drawer_lists_every_entry_and_a_large_personal_button(page, live_server):
    page.set_viewport_size({"width": 390, "height": 844})
    page.add_init_script(SCHOOL)
    enter_public_site(page, live_server)
    open_navigation(page)
    nav = page.locator(".uniway-public-nav")
    for name in ("首頁", "學校搜尋", "論壇", "學分抵免地圖", "免費工具", "公開數據", "各校交換專頁", "用戶評價", "國家專區", "跨校大學", "交換指南"):
        link = nav.get_by_role("link", name=name, exact=True)
        expect(link).to_be_visible()
        assert link.bounding_box()["height"] >= 44, name
    expect(nav.locator(".nav-cta")).to_be_in_viewport()


def test_an_old_services_link_opens_the_page_it_pointed_to(page, live_server):
    page.add_init_script(SCHOOL + ";sessionStorage.setItem('exchange-guide-browse-first', '1')")
    page.goto(live_server.base_url + "/services#credit-map")
    expect(page.locator("#credit-map")).to_be_visible(timeout=60_000)
    assert page.url.endswith("#credit-map") and "/services" not in page.url


def test_the_reading_pages_open_and_close_their_menus_too(page, live_server):
    page.goto(live_server.base_url + "/schools")
    page.locator("#nav-guides > summary").click()
    expect(page.locator("#nav-guides .nav-panel")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#nav-guides .nav-panel")).to_be_hidden()
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator("#site-menu")).to_be_hidden()
    page.locator(".reading-menu-toggle").click()
    expect(page.locator("#site-menu").get_by_role("link", name="國家專區", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
