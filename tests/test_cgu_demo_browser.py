from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright, expect

from cgu_demo_fixture import demo_url

expect.set_options(timeout=30000)

EVIDENCE = Path(os.environ.get('CGU_DEMO_EVIDENCE_DIR', str(Path(tempfile.gettempdir()) / 'uniway-cgu-platform-evidence')))


@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    context = browser.new_context(viewport={'width':1440, 'height':1000}, reduced_motion='reduce')
    page = context.new_page()
    page.set_default_timeout(90000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    yield page
    screenshot(page, 'last-browser-state.png')
    assert errors == []
    context.close()


def ready(page, url, suffix=''):
    page.goto(url + '/' + suffix, wait_until='domcontentloaded')
    page.locator('#boot-splash').wait_for(state='hidden')
    page.evaluate('appReady')
    expect(page.locator('#school-switcher-label')).to_have_text('長庚大學')


def open_demo_tools(page):
    panel = page.locator('#cgu-demo-tools-panel')
    if not panel.is_visible():
        page.locator('#cgu-demo-tools-toggle').click()
        expect(panel).to_be_visible()


def close_demo_tools(page):
    panel = page.locator('#cgu-demo-tools-panel')
    if panel.is_visible():
        page.locator('#cgu-demo-tools-toggle').click()
        expect(panel).not_to_be_visible()


def seed(page):
    open_demo_tools(page)
    page.locator('#cgu-demo-seed').click()
    page.locator('.today-primary').wait_for(state='visible')
    page.locator('#boot-splash').wait_for(state='hidden')


def screenshot(page, name):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(EVIDENCE / name))


def test_shared_home_search_favorite_compare_and_sources(page, demo_url):
    ready(page, demo_url, '?home=國立臺灣大學')
    # First screen matches app.uniway cleanly (no CGU reminder hero text or scholarships on #home)
    expect(page.locator('#home-landing-title')).to_contain_text('你能去哪些交換學校，')
    expect(page.locator('#home-landing-title')).to_contain_text('一次看清楚。')
    expect(page.locator('#home-landing-title')).not_to_contain_text('長庚 116-1')
    expect(page.locator('.pr-supported')).to_have_count(0)
    expect(page.locator('[data-home-discover]')).to_be_visible()
    expect(page.locator('#cgu-navigator-card')).to_have_count(0)
    expect(page.locator('#cgu-dept-finder')).to_have_count(0)
    assert '領航者補助' not in page.locator('#home-landing').inner_text()

    collage_opacity = page.locator('#home-landing .pr-collage').evaluate('el => parseFloat(getComputedStyle(el).opacity)')
    assert collage_opacity >= 0.9, f'expected unobscured globe/mascot opacity on first screen, got {collage_opacity}'

    # Reminders live below the fold until user scrolls or clicks discover cue
    reminders = page.locator('#cgu-home-reminders')
    expect(reminders).to_be_attached()
    rem_box = reminders.bounding_box()
    assert rem_box and rem_box['y'] >= 560, f'expected #cgu-home-reminders below fold, got y={rem_box}'

    # Desktop 1440px top bar check on #home before taking desktop-home.png: #account-button fully inside viewport
    acct_home_box = page.locator('#account-button').bounding_box()
    assert acct_home_box and acct_home_box['x'] >= 0 and (acct_home_box['x'] + acct_home_box['width']) <= 1440 - 8
    assert page.locator('#account-button-label').evaluate('el => el.scrollWidth <= el.clientWidth + 1')

    screenshot(page, 'desktop-home.png')

    # Clicking discover cue scrolls cleanly to the CGU 116-1 reminder section
    page.locator('#home-landing [data-home-discover]').click()
    page.wait_for_timeout(450)
    onepager = page.locator('#cgu-hero-onepager')
    expect(onepager).to_be_visible()
    for phrase in (
        '11/02–12/21 17:00',
        '學業平均 70 分、多益 700',
        '線上申請表',
        '家長同意書',
        '語文證明',
        '含班級排名的中文成績單',
        '1 頁讀書計畫',
        '最多 2 個志願',
        '校內甄選',
        '學校提名',
        '合作校申請',
    ):
        expect(onepager).to_contain_text(phrase)
    expect(page.locator('#cgu-home-deadline-banner')).to_contain_text('12/21 17:00')
    expect(onepager.locator('[data-cgu-scroll="#cgu-dept-finder"]')).to_have_count(0)
    expect(onepager.locator('a.cgu-hero-cta.is-primary[href="#partners"]')).to_be_visible()
    screenshot(page, 'desktop-home-scrolled.png')

    expect(page.locator('#home-tile-calendar .pr-mini-dates li').first).to_contain_text('12 月')
    expect(page.locator('#home-tile-calendar .pr-mini-dates li').first).to_contain_text('21')
    expect(page.locator('#home-tile-calendar')).to_contain_text('適用已獲提名者')
    page.locator('#home-search-input').fill('Lincoln')
    page.locator('#home-search-form button[type=submit]').click()
    expect(page.locator('#partner-table')).to_contain_text('林肯')
    page.locator('#partner-search').fill('')
    expect(page.locator('#partner-result-count')).to_contain_text('78')

    # Prominent relocated「我的條件」(#discovery-criteria) near the top of #partners
    criteria = page.locator('#partners #discovery-criteria')
    expect(criteria).to_be_visible()
    expect(page.locator('#partners .pr-explore-head .discovery-open-workspace')).to_be_visible()
    head_box = page.locator('#partners .pr-explore-head').bounding_box()
    criteria_box = criteria.bounding_box()
    strip_box = page.locator('#cgu-partner-filter-strip').bounding_box()
    search_box = page.locator('#partners .pr-search').bounding_box()
    results_box = page.locator('#partners .journey-search-layout').bounding_box()
    assert head_box and criteria_box and strip_box and search_box and results_box
    assert criteria_box['height'] >= 52
    assert head_box['y'] < criteria_box['y'] < strip_box['y'] < search_box['y'] < results_box['y']

    # Single-row Program + College + Department strip with zero grey boxes or small grey text
    prog_tabs = page.locator('#cgu-program-tabs')
    college_bar = page.locator('#cgu-college-quick-bar')
    expect(prog_tabs).to_be_visible()
    expect(college_bar).to_be_visible()
    prog_box = prog_tabs.bounding_box()
    college_box = college_bar.bounding_box()
    assert prog_box and college_box
    assert abs(prog_box['y'] - college_box['y']) < 8
    assert prog_box['x'] + prog_box['width'] <= college_box['x'] + 4

    expect(page.locator('#cgu-program-tabs .cgu-program-tabs-note')).not_to_be_visible()
    expect(page.locator('#cgu-college-live-count')).not_to_be_visible()
    expect(page.locator('#cgu-college-quick-bar .cgu-college-bar-label')).not_to_be_visible()
    expect(prog_tabs.locator('.cgu-program-tab > span').first).not_to_be_visible()
    expect(college_bar.locator('.cgu-college-btn > span').first).not_to_be_visible()
    inactive_tab_bg = prog_tabs.locator('[data-cgu-program="exchange"]').evaluate('el => getComputedStyle(el).backgroundColor')
    assert inactive_tab_bg in ('rgba(0, 0, 0, 0)', 'transparent')

    # Hovering「我的條件」summary must keep royal-blue gradient + crisp white text (never white-on-white)
    criteria_summary = criteria.locator('summary')
    criteria_summary.hover()
    hover_styles = criteria_summary.evaluate(
        """el => ({
            sumBg: getComputedStyle(el).backgroundColor,
            headingColor: getComputedStyle(el.querySelector('.cgu-criteria-heading')).color,
        })"""
    )
    assert hover_styles['sumBg'] in ('rgba(0, 0, 0, 0)', 'transparent')
    assert hover_styles['headingColor'] == 'rgb(255, 255, 255)'

    screenshot(page, 'desktop-partners.png')

    # Test「我的條件」filtering, grading scale placeholder/max sync & reset
    criteria_summary.click()
    expect(page.locator('#discovery-criteria-form')).to_be_visible()
    screenshot(page, 'desktop-partners-criteria-open.png')
    grade_input = page.locator('#discovery-criteria-form [name="grade"]')
    scale_select = page.locator('#discovery-criteria-form [name="scale"]')
    scale_select.evaluate("el => { el.value = '4.3'; el.dispatchEvent(new Event('change', { bubbles: true })); }")
    expect(grade_input).to_have_attribute('max', '4.3')
    expect(grade_input).to_have_attribute('placeholder', '例如 3.6')
    scale_select.evaluate("el => { el.value = '100'; el.dispatchEvent(new Event('change', { bubbles: true })); }")
    expect(grade_input).to_have_attribute('max', '100')
    expect(grade_input).to_have_attribute('placeholder', '例如 78')
    page.locator('#discovery-test').evaluate("el => { el.value = 'toeic'; el.dispatchEvent(new Event('change', { bubbles: true })); }")
    page.locator('#discovery-score').fill('750')
    grade_input.fill('78')
    page.locator('#discovery-criteria-form [name="degree"]').evaluate("el => { el.value = 'undergraduate'; el.dispatchEvent(new Event('change', { bubbles: true })); }")
    page.locator('#discovery-criteria-form button[type="submit"]').click()
    expect(page.locator('#cgu-criteria-summary')).to_contain_text('TOEIC 750')
    expect(page.locator('#cgu-criteria-summary')).to_contain_text('平均 78')
    expect(page.locator('#cgu-criteria-summary')).to_contain_text('大學部')
    expect(page.locator('#discovery-criteria-count')).to_have_text('已套用')
    expect(page.locator('#cgu-criteria-cta-label')).to_have_text('修改條件')
    criteria_summary.click()
    scale_select.evaluate("el => { el.value = '4'; el.dispatchEvent(new Event('change', { bubbles: true })); }")
    page.locator('#discovery-clear-criteria').click()
    expect(grade_input).to_have_attribute('max', '100')
    expect(grade_input).to_have_attribute('placeholder', '例如 78')
    criteria_summary.click()
    expect(page.locator('#discovery-criteria-count')).to_have_text('')
    expect(page.locator('#cgu-criteria-cta-label')).to_have_text('設定條件')
    expect(page.locator('#partner-result-count')).to_contain_text('78')

    # Item 4: 雙學位跟交換分開呈現 (#cgu-program-tabs) on the same row
    dual_tab = prog_tabs.locator('[data-cgu-program="dual_degree"]')
    exch_tab = prog_tabs.locator('[data-cgu-program="exchange"]')
    all_tab = prog_tabs.locator('[data-cgu-program=""]')
    dual_tab.click()
    expect(dual_tab).to_have_attribute('aria-selected', 'true')
    expect(page.locator('#partner-result-count')).to_contain_text('共 14 所')
    expect(page.locator('#partner-table')).to_contain_text('瑞典皇家理工學院')
    exch_tab.click()
    expect(exch_tab).to_have_attribute('aria-selected', 'true')
    expect(page.locator('#partner-result-count')).to_contain_text('共 66 所')
    all_tab.click()
    expect(page.locator('#partner-result-count')).to_contain_text('78')

    for label in ['全部學院', '醫學院', '工學院', '管理學院', '智慧運算學院']:
        expect(college_bar.locator('[data-cgu-college]', has_text=label)).to_be_visible()
    med_btn = college_bar.locator('[data-cgu-college="醫學院"]')
    med_btn.click()
    expect(med_btn).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#partner-result-count')).to_contain_text('共 45 所')
    ai_btn = college_bar.locator('[data-cgu-college="智慧運算學院"]')
    ai_btn.click()
    expect(ai_btn).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#partner-result-count')).to_contain_text('共 43 所')

    # Department filter inline on the same row (select 工學院 -> 生物醫學工程學系 vs 電機工程學系)
    college_bar.locator('[data-cgu-college="工學院"]').click()
    page.locator('#cgu-partner-dept-select').evaluate(
        "el => { el.value = '生物醫學工程學系'; el.dispatchEvent(new Event('change', { bubbles: true })); }"
    )
    page.locator('#partner-search').fill('香港中文')
    expect(page.locator('#partner-table')).to_contain_text('香港中文大學')
    page.locator('#cgu-partner-dept-select').evaluate(
        "el => { el.value = '電機工程學系'; el.dispatchEvent(new Event('change', { bubbles: true })); }"
    )
    expect(page.locator('#partner-table')).not_to_contain_text('香港中文大學')
    page.locator('#partner-search').fill('')
    assert abs(prog_tabs.bounding_box()['y'] - college_bar.bounding_box()['y']) < 8

    # Item 5: 管理學院的「院級管道」提示
    mgmt_btn = college_bar.locator('[data-cgu-college="管理學院"]')
    mgmt_btn.click()
    expect(page.locator('#cgu-mgmt-channel-notice')).to_be_visible()
    expect(page.locator('#cgu-mgmt-channel-notice')).to_contain_text('管理學院另有院級交換，請洽院國際辦公室')
    expect(page.locator('#cgu-mgmt-channel-notice')).to_contain_text('IAE 艾克斯馬賽')
    expect(page.locator('#cgu-mgmt-channel-notice')).to_contain_text('雷恩商學院')

    college_bar.locator('[data-cgu-college=""]').click()
    expect(page.locator('#cgu-mgmt-channel-notice')).not_to_be_visible()
    expect(page.locator('#partner-result-count')).to_contain_text('78')

    # Verify Map View & Dark Mode keep「我的條件」and single-row strip clean with zero overflow
    page.locator('[data-partner-view="map"]').click()
    expect(page.locator('#partner-map-panel')).to_be_visible()
    expect(criteria).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    screenshot(page, 'desktop-partners-map.png')
    page.locator('[data-partner-view="list"]').click()
    expect(page.locator('#partner-table')).to_be_visible()

    page.evaluate("document.documentElement.dataset.theme = 'dark'")
    screenshot(page, 'desktop-partners-dark.png')
    page.evaluate("delete document.documentElement.dataset.theme")
    expect(page.get_by_role('group', name='交換名額')).to_contain_text('2 名以上')
    deadline_tab = page.locator('[data-partner-sort="deadline"]')
    quota_tab = page.locator('[data-partner-sort="quota"]')
    expect(deadline_tab).to_contain_text('有時程')
    expect(quota_tab).to_contain_text('最多')
    deadline_tab.click()
    expect(deadline_tab).to_have_attribute('aria-selected', 'true')
    first_by_deadline = page.locator('#partner-table .pr-school-card').first.inner_text()
    quota_tab.click()
    expect(quota_tab).to_have_attribute('aria-selected', 'true')
    first_by_quota = page.locator('#partner-table .pr-school-card').first.inner_text()
    assert first_by_deadline != first_by_quota

    # Item 6: 從「多益 700」出發看語言門檻（有列多益 vs 此校未列多益）
    page.locator('#partner-search').fill('嘉泉')
    expect(page.locator('#partner-table .pr-school-card').first).to_contain_text('有列多益')
    expect(page.locator('#partner-table .pr-school-card').first).not_to_contain_text('此校未列多益')

    page.locator('#partner-search').fill('Lincoln')
    expect(page.locator('#partner-table')).to_contain_text('林肯')
    expect(page.locator('#partner-table .pr-school-card').first).to_contain_text('此校未列多益')
    page.locator('#partner-table .school-detail-trigger').first.click()
    page.locator('#detail-favorite-button').wait_for(state='visible')
    expect(page.locator('#booking-home-deadline')).to_contain_text('2026/12/21')
    expect(page.locator('#booking-home-deadline')).to_contain_text('17:00')
    expect(page.get_by_role('complementary', name='申請摘要')).to_contain_text('此校未列多益')
    page.locator('#detail-favorite-button').click()
    expect(page.locator('#detail-favorite-button')).to_contain_text('已收藏')
    expect(page.locator('#detail-compare-button')).to_have_attribute('aria-pressed', 'true')
    page.locator('#detail-compare-button').click()
    expect(page.locator('#detail-compare-button')).to_contain_text('加入比較')
    page.locator('#detail-compare-button').click()
    expect(page.locator('#detail-compare-button')).to_contain_text('移出比較')
    screenshot(page, 'desktop-school.png')
    page.reload(wait_until='domcontentloaded')
    page.locator('#boot-splash').wait_for(state='hidden')
    expect(page.locator('#detail-favorite-button')).to_contain_text('已收藏')

    # Verify relocated「最近看過」popover in #partners header stays inline, inside viewport, and closes on outside click
    page.evaluate("window.location.hash = '#partners'")
    recents = page.locator('#partners .cgu-explore-head-actions [data-discovery-recents]')
    expect(recents).to_be_visible()
    ws_before = page.locator('#partners .cgu-explore-head-actions .discovery-open-workspace').bounding_box()
    recents.locator('summary').click()
    ws_after = page.locator('#partners .cgu-explore-head-actions .discovery-open-workspace').bounding_box()
    recents_list_box = recents.locator('.discovery-recent-list').bounding_box()
    assert ws_before and ws_after and recents_list_box
    assert abs(ws_after['y'] - ws_before['y']) < 4
    assert recents_list_box['x'] >= 12 and (recents_list_box['x'] + recents_list_box['width']) <= 1440 - 12
    page.locator('#partners-title').click()
    assert not recents.evaluate('el => el.open')

    open_demo_tools(page)
    page.locator('#cgu-demo-info').click()
    expect(page.locator('#cgu-demo-dialog')).to_contain_text('這是 UniWay 為長庚大學製作的展示環境')
    expect(page.locator('#cgu-demo-dialog')).to_contain_text('第一階段')
    expect(page.locator('#cgu-demo-dialog a')).to_have_count(7)
    page.keyboard.press('Escape')
    expect(page.locator('#cgu-demo-dialog')).not_to_be_visible()
    close_demo_tools(page)


def test_native_preparation_workspace_personal_date_and_notice_preview(page, demo_url):
    ready(page, demo_url)
    seed(page)
    page.locator('.hub-tabs [data-tab=workspace]').click()
    page.locator('[data-ex-new]').click()
    form = page.locator('#exchange-task-form')
    form.locator('[name=title]').fill('確認海外宿舍用品')
    form.locator('[name=notes]').fill('先整理用品清單，再向住宿單位確認。')
    form.locator('[name=date_kind]').select_option('personal')
    form.locator('[name=due_date]').fill('2027-06-01')
    form.get_by_role('button', name='保存任務', exact=True).click()
    expect(page.locator('#exchange-task-dialog')).not_to_be_visible()
    expect(page.locator('.ex-task')).to_contain_text('個人目標 2027-06-01')
    page.reload(wait_until='domcontentloaded')
    page.evaluate('appReady')
    expect(page.locator('.ex-task')).to_contain_text('確認海外宿舍用品')
    screenshot(page, 'desktop-workspace.png')
    page.locator('[data-ex-tab=notice]').click()
    notice = page.locator('#exchange-notice-form')
    notice.locator('[name=source_label]').fill('住宿單位通知')
    notice.locator('[name=text]').fill('請於 2027/1/10 前回傳申請書。')
    notice.get_by_role('button', name='整理待辦草稿').click()
    expect(page.locator('[data-ex-preview]')).to_have_count(1)
    expect(page.locator('[data-ex-preview] [name=due_date]')).to_have_value('2027-01-10')
    expect(page.locator('#exchange-notice-file')).to_be_disabled()
    expect(page.locator('[data-ex-extract]')).to_be_disabled()


def test_native_six_stages_keyboard_save_refresh_reset(page, demo_url):
    ready(page, demo_url)
    seed(page)
    expect(page.locator('#today-focus-title')).to_have_text('閱讀長庚校內申請須知')
    expect(page.locator('#plan-meta')).to_contain_text('116-1（2027 秋季出國）')
    expect(page.locator('#plan-meta')).not_to_contain_text('梯次待確認')
    expect(page.locator('#plan-select')).to_contain_text('2027 秋季（116-1）')
    expect(page.locator('#plan-select')).not_to_contain_text('上學期')
    expect(page.locator('#today-view .today-panel[aria-label="期限"]')).to_contain_text('12/21')
    expect(page.locator('#today-view .today-panel[aria-label="期限"]')).to_contain_text('17:00')
    expect(page.locator('#today-view .today-panel[aria-label="期限"]')).to_contain_text('校內截止')
    page.locator('.hub-tabs [data-tab="schedule"]').click()
    expect(page.locator('#schedule-dynamic')).to_contain_text('12/21')
    expect(page.locator('#schedule-dynamic')).to_contain_text('17:00')
    expect(page.locator('#schedule-dynamic')).to_contain_text('送出校內申請（12/21 17:00 截止）')
    expect(page.locator('#schedule-dynamic')).to_contain_text('2027 秋季（116-1）')
    page.goto(demo_url + '/#calendar', wait_until='domcontentloaded')
    page.locator('#calendar-verified-window-hook .verified-hook-pill').wait_for(state='visible')
    expect(page.locator('#calendar-verified-window-hook .verified-hook-pill')).to_have_text('期限提醒')
    expect(page.locator('#calendar-verified-window-hook')).not_to_contain_text('零失誤')
    expect(page.locator('#calendar-verified-window-hook .is-line')).to_have_count(0)
    expect(page.locator('#calendar-verified-window-hook a[href*="/calendar/school-window.ics"]')).to_be_visible()
    page.goto(demo_url + '/#eligibility', wait_until='domcontentloaded')
    expect(page.locator('.application-preference-fields legend')).to_contain_text('最多兩所')
    expect(page.locator('.application-preference-fields legend')).not_to_contain_text('最多五所')
    # Item 3: 示範學生林小程預設帶入工學院・生物醫學工程學系・大三・多益 750
    expect(page.locator('#advisor-college')).to_have_value('工學院')
    expect(page.locator('#advisor-department')).to_have_value('生物醫學工程學系')
    expect(page.locator('#advisor-current-year')).to_have_value('大三')
    expect(page.locator('#advisor-language-test')).to_have_value('toeic')
    expect(page.locator('#advisor-language-score')).to_have_value('750')
    # Structured Scholarships page (#scholarships): topbar active highlight + all 4 CGU structured cards + filters
    page.goto(demo_url + '/#scholarships', wait_until='domcontentloaded')
    page.locator('#boot-splash').wait_for(state='hidden')
    expect(page.locator('#glass-navigation a[data-public-route="scholarships"]')).to_have_class(re.compile(r'\bactive\b'))
    expect(page.locator('#glass-navigation a[data-public-route="my-application"]')).not_to_have_class(re.compile(r'\bactive\b'))
    expect(page.locator('#scholarships #scholarship-list')).to_be_hidden()
    deck = page.locator('#cgu-scholarships-deck')
    expect(deck).to_be_visible()
    expect(deck.locator('.cgu-scholarship-card')).to_have_count(4)
    for reg_text in ('2B00004', '2B00005', '2B00010', '2B00006', 'NT$75,000', 'NT$30,000', 'NT$40,000', '學海惜珠', '學海築夢'):
        expect(deck).to_contain_text(reg_text)
    screenshot(page, 'desktop-scholarships.png')

    # Filter pills filter cleanly
    deck.locator('[data-cgu-sch-filter="aid"]').click()
    expect(deck.locator('.cgu-scholarship-card:visible')).to_have_count(1)
    expect(deck.locator('#cgu-scholarship-xizhu')).to_be_visible()
    deck.locator('[data-cgu-sch-filter="all"]').click()
    expect(deck.locator('.cgu-scholarship-card:visible')).to_have_count(4)

    page.goto(demo_url + '/#my-application?view=today', wait_until='domcontentloaded')
    page.locator('#today-focus-title').wait_for(state='visible')
    expect(page.locator('#progress-view details.task-stage')).to_have_count(6)
    screenshot(page, 'desktop-journey.png')
    page.locator('.today-primary').focus()
    page.keyboard.press('Enter')
    page.locator('#level-form button[type=submit]').focus()
    page.keyboard.press('Enter')
    expect(page.locator('#today-view')).to_be_visible()
    expect(page.locator('#today-focus-title')).to_have_text('申請資格')
    page.locator('#progress-view a.task-row[href*="cgu-read-guide"]').click()
    expect(page.locator('#level-view .level-progress')).to_contain_text('已完成')
    page.reload(wait_until='domcontentloaded')
    page.locator('#boot-splash').wait_for(state='hidden')
    expect(page.locator('#level-view .level-progress')).to_contain_text('已完成')
    page.locator('a.back-link').click()
    expect(page.locator('#today-focus-title')).to_have_text('申請資格')
    open_demo_tools(page)
    page.locator('#cgu-demo-reset').click()
    page.keyboard.press('Escape')
    expect(page.locator('#today-focus-title')).to_have_text('申請資格')
    open_demo_tools(page)
    page.locator('#cgu-demo-reset').click()
    with page.expect_navigation(wait_until='domcontentloaded'):
        page.locator('#cgu-demo-confirm').click()
    page.locator('#boot-splash').wait_for(state='hidden')
    expect(page.locator('#home-landing-title')).to_be_visible()
    assert page.request.get(demo_url + '/account/application-paths').json()['items'] == []


@pytest.mark.parametrize('size', [(390,844), (820,1180)])
def test_responsive_native_journey(page, demo_url, size):
    page.set_viewport_size({'width':size[0], 'height':size[1]})
    ready(page, demo_url)
    expect(page.locator('#home-landing-title')).to_be_visible()
    expect(page.locator('#cgu-home-reminders')).to_be_attached()
    expect(page.locator('#cgu-dept-finder')).to_have_count(0)
    expect(page.locator('#cgu-navigator-card')).to_have_count(0)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    page.evaluate("window.location.hash = '#scholarships'")
    expect(page.locator('#cgu-scholarships-deck')).to_be_visible()
    expect(page.locator('#cgu-scholarships-deck .cgu-scholarship-card:visible')).to_have_count(4)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    page.evaluate("window.location.hash = '#partners'")
    expect(page.locator('#partners #discovery-criteria')).to_be_visible()
    expect(page.locator('#cgu-partner-filter-strip')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    # Every college & program button must wrap cleanly inside viewport (no right-edge clipping)
    ai_college_box = page.locator('#cgu-college-quick-bar [data-cgu-college="智慧運算學院"]').bounding_box()
    dual_prog_box = page.locator('#cgu-program-tabs [data-cgu-program="dual_degree"]').bounding_box()
    assert ai_college_box and dual_prog_box
    assert 0 <= ai_college_box['x'] and (ai_college_box['x'] + ai_college_box['width']) <= size[0]
    assert 0 <= dual_prog_box['x'] and (dual_prog_box['x'] + dual_prog_box['width']) <= size[0]
    page.locator('#partners #discovery-criteria summary').click()
    expect(page.locator('#discovery-criteria-form')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    # Ensure zero field value truncation inside #discovery-criteria-form (including 7th field「可考慮，含待確認」)
    criteria_clipped = page.evaluate(
        """() => [...document.querySelectorAll('#discovery-criteria-form > label')].some(l => {
            const lbl = l.querySelector('.glide-select__label, input');
            return lbl ? lbl.scrollWidth > lbl.clientWidth + 1 : false;
        })"""
    )
    assert not criteria_clipped
    page.locator('#partners #discovery-criteria summary').click()
    page.locator('[data-partner-view="list"]').click()
    expect(page.locator('#partner-table .pr-school-card').first).to_be_visible()
    if size[0] == 390:
        collapsed_metrics = page.evaluate(
            """() => {
                const strip = document.querySelector('#cgu-demo-strip');
                const toggle = document.querySelector('#cgu-demo-tools-toggle');
                const panel = document.querySelector('#cgu-demo-tools-panel');
                const r = strip.getBoundingClientRect();
                const tr = toggle.getBoundingClientRect();
                return {
                    stripHeight: r.height,
                    panelHidden: panel.hidden,
                    bodyPadBottom: parseFloat(getComputedStyle(document.body).paddingBottom),
                    toggleX: tr.x,
                    toggleRight: tr.right,
                };
            }"""
        )
        assert collapsed_metrics['panelHidden'] is True
        assert collapsed_metrics['stripHeight'] <= 60, f"collapsed tools toggle too tall: {collapsed_metrics['stripHeight']}"
        assert collapsed_metrics['bodyPadBottom'] >= collapsed_metrics['stripHeight'] + 16
        assert 0 <= collapsed_metrics['toggleX'] and collapsed_metrics['toggleRight'] <= size[0]

        open_demo_tools(page)
        expanded_metrics = page.evaluate(
            """() => {
                const strip = document.querySelector('#cgu-demo-strip');
                const btns = [...strip.querySelectorAll('.cgu-demo-tools-actions button')]
                    .filter(b => b.offsetParent !== null)
                    .map(b => {
                        const br = b.getBoundingClientRect();
                        return { x: br.x, y: br.y, right: br.right };
                    });
                return { docScrollW: document.documentElement.scrollWidth, btns };
            }"""
        )
        assert expanded_metrics['docScrollW'] <= size[0] + 1
        assert len(expanded_metrics['btns']) == 7
        for b in expanded_metrics['btns']:
            assert 0 <= b['x'] and b['right'] <= size[0]
        close_demo_tools(page)
        screenshot(page, 'mobile-partners.png')
        # Verify mobile compare tray with 3 schools + floating #page-status both clear #cgu-demo-strip and remain clickable
        mobile_tray_check = page.evaluate(
            """async () => {
                const picks = [...document.querySelectorAll('#partner-table input[data-compare-pick]')].slice(0, 3);
                for (const cb of picks) {
                    cb.checked = true;
                    cb.dispatchEvent(new Event('change', { bubbles: true }));
                }
                await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
                document.querySelector('#page-status').innerHTML = '<div class="status-message">已加入選校清單</div>';
                window.scrollTo(0, 500);
                const tray = document.querySelector('#partner-compare-tray');
                const tr = tray.getBoundingClientRect();
                const btn = tray.querySelector('[data-open-compare]').getBoundingClientRect();
                const strip = document.querySelector('#cgu-demo-strip').getBoundingClientRect();
                const st = document.querySelector('#page-status').getBoundingClientRect();
                const hitEl = document.elementFromPoint(btn.left + btn.width / 2, btn.top + btn.height / 2);
                const res = {
                    hidden: tray.hidden,
                    trayTop: tr.top,
                    trayBottom: tr.bottom,
                    trayH: tr.height,
                    stripTop: strip.top,
                    stBottom: st.bottom,
                    hitTray: Boolean(hitEl && hitEl.closest('#partner-compare-tray')),
                    inViewport: tr.left >= 4 && tr.right <= window.innerWidth - 4,
                };
                for (const cb of picks) {
                    cb.checked = false;
                    cb.dispatchEvent(new Event('change', { bubbles: true }));
                }
                await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
                document.querySelector('#page-status').innerHTML = '';
                return res;
            }"""
        )
        assert not mobile_tray_check['hidden']
        assert mobile_tray_check['hitTray'], f'mobile compare tray obscured by strip: {mobile_tray_check}'
        assert mobile_tray_check['inViewport'] and mobile_tray_check['trayH'] <= 64
        assert mobile_tray_check['trayBottom'] <= mobile_tray_check['stripTop'] - 8
        assert mobile_tray_check['stBottom'] <= mobile_tray_check['trayTop'] + 2
        # Scroll to the very bottom of #partners List View and ensure the last visible card clears #cgu-demo-strip
        bottom_partner_clear = page.evaluate(
            """() => {
                window.scrollTo(0, document.documentElement.scrollHeight);
                const cards = [...document.querySelectorAll('#partner-table .pr-school-card')];
                const last = cards[cards.length - 1].getBoundingClientRect();
                const strip = document.querySelector('#cgu-demo-strip').getBoundingClientRect();
                return last.height > 40 && last.bottom <= strip.top;
            }"""
        )
        assert bottom_partner_clear
        page.evaluate('window.scrollTo(0, 0)')
    seed(page)
    expect(page.locator('.today-primary')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    if size[0] == 390:
        screenshot(page, 'mobile-journey.png')
        # Scroll to bottom of #my-application (with simulated submission hub) and verify bottom controls clear strip
        bottom_my_app_clear = page.evaluate(
            """() => {
                window.scrollTo(0, document.documentElement.scrollHeight);
                const hub = document.querySelector('#cgu-my-application-sim');
                const strip = document.querySelector('#cgu-demo-strip');
                return hub.getBoundingClientRect().bottom <= strip.getBoundingClientRect().top;
            }"""
        )
        assert bottom_my_app_clear
        page.evaluate('window.scrollTo(0, 0)')
    page.locator('.today-primary').click()
    if size[0] == 390:
        # Verify stage submit button clears #cgu-demo-strip when scrolled to block:'end', and page bottom clears strip
        stage_submit_clear = page.evaluate(
            """() => {
                const submitBtn = document.querySelector('#level-form button[type=submit]');
                const strip = document.querySelector('#cgu-demo-strip');
                submitBtn.scrollIntoView({ behavior: 'instant', block: 'end' });
                const sr = submitBtn.getBoundingClientRect();
                const tr = strip.getBoundingClientRect();
                const btnClear = sr.bottom <= tr.top + 1 && sr.top >= 0;
                window.scrollTo(0, document.documentElement.scrollHeight);
                const hub = document.querySelector('#cgu-my-application-sim');
                const hubClear = hub.getBoundingClientRect().bottom <= strip.getBoundingClientRect().top + 1;
                submitBtn.scrollIntoView({ behavior: 'instant', block: 'center' });
                return { btnClear, hubClear, srBottom: sr.bottom, trTop: tr.top, srTop: sr.top };
            }"""
        )
        assert stage_submit_clear['btnClear'] and stage_submit_clear['hubClear'], f'stage clearance failed: {stage_submit_clear}'
    page.locator('#level-form button[type=submit]').click()
    expect(page.locator('#today-view')).to_be_visible()


def test_desktop_laptop_topbar_and_single_row_filter_strip_across_viewports(page, demo_url):
    """Verifies:
    1) Desktop/laptop #glass-navigation fits cleanly at 960, 1060, 1100, 1150, 1280, 1366, 1440, 1920
       on both #home and #partners (at rest AND when hovering/focusing nav items) without clipping #account-button.
    2) #cgu-partner-filter-strip stays on a single clean row across 1042, 1060, 1100, 1150, 1280, 1366, 1440, 1920
       inside #partners without squeezing, overlapping, or overflowing (including long department names).
    3) Narrow mobile (360x740) keeps #cgu-demo-strip compact and bottom controls unobscured when scrolled to bottom.
    """
    ready(page, demo_url)

    def assert_topbar_clean(vw: int, route_label: str):
        metrics = page.evaluate(
            """() => {
                const nav = document.querySelector('#glass-navigation');
                const acct = document.querySelector('#account-button');
                const label = document.querySelector('#account-button-label');
                const actions = document.querySelector('#glass-navigation .topbar-actions');
                const retry = document.querySelector('#account-workspace-sync-retry');
                const links = [...document.querySelectorAll('#glass-navigation .nav-pill > a[data-public-route]')]
                    .filter(a => !a.hidden && getComputedStyle(a).display !== 'none');
                const mine = document.querySelector('#glass-navigation .nav-cta').getBoundingClientRect();
                const brand = document.querySelector('.uniway-header-brand').getBoundingClientRect();
                const ar = acct.getBoundingClientRect();
                const actR = actions.getBoundingClientRect();
                const spanWidths = links.map(a => a.querySelector('span').getBoundingClientRect().width);
                return {
                    docScrollW: document.documentElement.scrollWidth,
                    innerW: window.innerWidth,
                    navScrollW: nav.scrollWidth,
                    navClientW: nav.clientWidth,
                    linkCount: links.length,
                    menusShown: [...document.querySelectorAll('#glass-navigation .nav-menu')].filter(m => m.getClientRects().length).length,
                    brandRight: brand.right,
                    mineLeft: mine.left,
                    mineRight: mine.right,
                    linksRight: Math.max(...links.map(a => a.getBoundingClientRect().right)),
                    linksLeft: Math.min(...links.map(a => a.getBoundingClientRect().left)),
                    actionsLeft: actR.left,
                    acctLeft: ar.left,
                    acctRight: ar.right,
                    acctWidth: ar.width,
                    labelText: label ? label.textContent.trim() : '',
                    labelClipped: label ? (label.scrollWidth > label.clientWidth + 1) : true,
                    minSpanWidth: Math.min(...spanWidths),
                    allTitled: links.every(a => Boolean(a.getAttribute('title'))),
                    retryWidth: retry && !retry.hidden ? retry.getBoundingClientRect().width : 0,
                };
            }"""
        )
        ctx = f'{route_label}@{vw}px'
        assert metrics['docScrollW'] <= metrics['innerW'] + 1, f'doc overflow at {ctx}: {metrics}'
        assert metrics['navScrollW'] <= metrics['navClientW'] + 1, f'topbar overflow at {ctx}: {metrics}'
        # Six public entries in the capsule, 我的申請 on its own at the right end; the formal site's two menus lead to
        # pages this demo does not serve.
        assert metrics['linkCount'] == 6 and metrics['menusShown'] == 0, f'expected 6 public CGU links and no menus at {ctx}: {metrics}'
        assert metrics['linksLeft'] >= metrics['brandRight'] and metrics['linksRight'] <= metrics['actionsLeft'] + 1, f'nav/actions overlap at {ctx}: {metrics}'
        assert metrics['acctRight'] <= metrics['mineLeft'] and metrics['mineRight'] <= vw - 6, f'我的申請 clipped or covered at {ctx}: {metrics}'
        assert metrics['acctLeft'] >= 0 and metrics['acctRight'] <= vw - 6, f'#account-button clipped at {ctx}: {metrics}'
        assert metrics['labelText'] == '林小程', f'unexpected label at {ctx}: {metrics}'
        assert not metrics['labelClipped'], f'#account-button-label truncated at {ctx}: {metrics}'
        assert metrics['allTitled'], f'missing title tooltip on topbar links at {ctx}: {metrics}'
        if vw >= 960:
            assert metrics['minSpanWidth'] >= 20, f'expected visible nav text labels at {ctx}: {metrics}'

    for vw in (930, 960, 1024, 1040, 1060, 1100, 1150, 1200, 1280, 1366, 1440, 1920):
        page.set_viewport_size({'width': vw, 'height': 900})
        page.evaluate("window.location.hash = '#home'")
        expect(page.locator('#home-landing-title')).to_be_visible()
        assert_topbar_clean(vw, '#home-rest')
        page.locator('#glass-navigation .uniway-public-nav a[data-public-route="partners"]').hover()
        page.locator('#glass-navigation .uniway-public-nav a[data-public-route="return-report"]').focus()
        assert_topbar_clean(vw, '#home-hover-focus')

        page.evaluate("window.location.hash = '#partners'")
        expect(page.locator('#cgu-partner-filter-strip')).to_be_visible()
        assert_topbar_clean(vw, '#partners-rest')
        page.locator('#glass-navigation .uniway-public-nav a[data-public-route="ask-oia"]').hover()
        assert_topbar_clean(vw, '#partners-hover')

    # Adversarial check: simulated sync failure (#account-workspace-sync-retry un-hidden + unread badge) at band lower edges
    page.evaluate(
        """() => {
            const ctrl = document.querySelector('#account-workspace-sync-control');
            const retry = document.querySelector('#account-workspace-sync-retry');
            const badge = document.querySelector('#notification-badge');
            if (ctrl) ctrl.hidden = false;
            if (retry) retry.hidden = false;
            if (badge) { badge.hidden = false; badge.textContent = '9'; }
        }"""
    )
    for vw in (930, 960, 1040, 1041, 1200, 1400):
        page.set_viewport_size({'width': vw, 'height': 900})
        page.mouse.move(10, 500)
        page.evaluate("document.activeElement?.blur?.()")
        assert_topbar_clean(vw, '#partners-retry-rest')
        page.locator('#glass-navigation .uniway-public-nav a[data-public-route="return-report"]').hover()
        page.locator('#glass-navigation .uniway-public-nav a[data-public-route="ask-oia"]').focus()
        assert_topbar_clean(vw, '#partners-retry-hover')
        assert page.locator('#account-workspace-sync-retry').bounding_box()['width'] <= 40
    page.evaluate(
        """() => {
            const retry = document.querySelector('#account-workspace-sync-retry');
            const badge = document.querySelector('#notification-badge');
            if (retry) retry.hidden = true;
            if (badge) badge.hidden = true;
        }"""
    )

    page.locator('[data-partner-view="list"]').click()
    expect(page.locator('#partner-table .pr-school-card').first).to_be_visible()

    # Verify single-row #cgu-partner-filter-strip right above 1040px wrap threshold through 1920px
    for vw in (1042, 1060, 1100, 1150, 1280, 1366, 1440, 1920):
        page.set_viewport_size({'width': vw, 'height': 900})
        # Reset college/dept & also test with longest CGU department name selected
        for college_val, dept_val in (('', ''), ('工學院', '奈米工程及設計碩士學位學程')):
            page.locator(f'#cgu-college-quick-bar [data-cgu-college="{college_val}"]').click()
            page.locator('#cgu-partner-dept-select').evaluate(
                f"el => {{ el.value = {dept_val!r}; el.dispatchEvent(new Event('change', {{ bubbles: true }})); }}"
            )
            strip_check = page.evaluate(
                """() => {
                    const partners = document.querySelector('#partners').getBoundingClientRect();
                    const strip = document.querySelector('#cgu-partner-filter-strip').getBoundingClientRect();
                    const progTabs = [...document.querySelectorAll('#cgu-program-tabs .cgu-program-tab')];
                    const colBtns = [...document.querySelectorAll('#cgu-college-quick-bar .cgu-college-btn')];
                    const deptWrap = document.querySelector('#cgu-college-quick-bar .cgu-dept-inline-select');
                    const dr = deptWrap.getBoundingClientRect();
                    const progRects = progTabs.map(el => {
                        const r = el.getBoundingClientRect();
                        return { left: r.left, right: r.right, midY: r.top + r.height / 2, w: r.width, h: r.height, clipped: el.scrollWidth > el.clientWidth + 1 };
                    });
                    const colRects = colBtns.map(el => {
                        const r = el.getBoundingClientRect();
                        return { left: r.left, right: r.right, midY: r.top + r.height / 2, w: r.width, h: r.height, clipped: el.scrollWidth > el.clientWidth + 1 };
                    });
                    const allMids = [...progRects.map(r => r.midY), ...colRects.map(r => r.midY), dr.top + dr.height / 2];
                    return {
                        partnersLeft: partners.left,
                        partnersRight: partners.right,
                        stripLeft: strip.left,
                        stripRight: strip.right,
                        progCount: progRects.length,
                        colCount: colRects.length,
                        progRight: Math.max(...progRects.map(r => r.right)),
                        colLeft: Math.min(...colRects.map(r => r.left)),
                        colRight: Math.max(...colRects.map(r => r.right)),
                        deptLeft: dr.left,
                        deptRight: dr.right,
                        deptWidth: dr.width,
                        ySpread: Math.max(...allMids) - Math.min(...allMids),
                        anyClipped: [...progRects, ...colRects].some(r => r.clipped),
                        minBtnWidth: Math.min(...[...progRects, ...colRects].map(r => r.w)),
                    };
                }"""
            )
            ctx = f'filter-strip@{vw}px({college_val or "all"}/{dept_val or "all"})'
            assert strip_check['progCount'] == 3 and strip_check['colCount'] == 5, ctx
            assert strip_check['ySpread'] < 8, f'wrapped to multiple rows at {ctx}: {strip_check}'
            assert not strip_check['anyClipped'], f'pill text clipped at {ctx}: {strip_check}'
            assert strip_check['minBtnWidth'] >= 52, f'pill squeezed at {ctx}: {strip_check}'
            assert strip_check['progRight'] <= strip_check['colLeft'] + 2, f'program/college overlap at {ctx}: {strip_check}'
            assert strip_check['colRight'] <= strip_check['deptLeft'] + 2, f'college/dept overlap at {ctx}: {strip_check}'
            assert strip_check['deptWidth'] >= 130, f'dept selector squeezed at {ctx}: {strip_check}'
            assert strip_check['stripLeft'] >= strip_check['partnersLeft'] - 1, ctx
            assert strip_check['deptRight'] <= strip_check['partnersRight'] + 1, f'dept overflowed #partners at {ctx}: {strip_check}'
            assert strip_check['deptRight'] <= vw - 12, f'dept too close to viewport edge at {ctx}: {strip_check}'
            if vw in (1060, 1280) and college_val == '':
                screenshot(page, f'laptop-{vw}-partners.png')

    # Narrow mobile 360x740 edge case: #partners compare tray + criteria non-truncation + school detail .pr-booking bar clears strip
    page.set_viewport_size({'width': 360, 'height': 740})
    page.locator('#cgu-college-quick-bar [data-cgu-college=""]').click()
    narrow_partners = page.evaluate(
        """async () => {
            document.querySelector('#discovery-criteria').open = true;
            const criteriaClipped = [...document.querySelectorAll('#discovery-criteria-form > label')].some(l => {
                const lbl = l.querySelector('.glide-select__label, input');
                return lbl ? lbl.scrollWidth > lbl.clientWidth + 1 : false;
            });
            document.querySelector('#discovery-criteria').open = false;
            const picks = [...document.querySelectorAll('#partner-table input[data-compare-pick]')].slice(0, 3);
            for (const cb of picks) {
                cb.checked = true;
                cb.dispatchEvent(new Event('change', { bubbles: true }));
            }
            await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
            window.scrollTo(0, 500);
            const tray = document.querySelector('#partner-compare-tray');
            const tr = tray.getBoundingClientRect();
            const btn = tray.querySelector('[data-open-compare]').getBoundingClientRect();
            const strip = document.querySelector('#cgu-demo-strip').getBoundingClientRect();
            const hitEl = document.elementFromPoint(btn.left + btn.width / 2, btn.top + btn.height / 2);
            const res = {
                criteriaClipped,
                trayH: tr.height,
                trayBottom: tr.bottom,
                stripTop: strip.top,
                hitTray: Boolean(hitEl && hitEl.closest('#partner-compare-tray')),
            };
            for (const cb of picks) {
                cb.checked = false;
                cb.dispatchEvent(new Event('change', { bubbles: true }));
            }
            await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
            return res;
        }"""
    )
    assert not narrow_partners['criteriaClipped'], f'criteria truncated at 360px: {narrow_partners}'
    assert narrow_partners['hitTray'] and narrow_partners['trayH'] <= 64 and narrow_partners['trayBottom'] <= narrow_partners['stripTop'] - 8
    page.goto(demo_url + '/#school=' + '林肯大學%20Lincoln%20University', wait_until='domcontentloaded')
    page.locator('#detail-favorite-button').wait_for(state='visible')
    narrow_check = page.evaluate(
        """() => {
            window.scrollTo(0, document.documentElement.scrollHeight);
            const strip = document.querySelector('#cgu-demo-strip').getBoundingClientRect();
            const booking = document.querySelector('.pr-booking').getBoundingClientRect();
            const detail = document.querySelector('.school-detail-view.pr-detail').getBoundingClientRect();
            const sources = document.querySelector('#sources');
            const bottomContent = (sources && !sources.hidden && getComputedStyle(sources).display !== 'none')
                ? sources.getBoundingClientRect().bottom
                : detail.bottom;
            return {
                docScrollW: document.documentElement.scrollWidth,
                innerW: window.innerWidth,
                stripH: strip.height,
                stripTop: strip.top,
                bookingTop: booking.top,
                bookingBottom: booking.bottom,
                bottomContent,
                bodyPadBottom: parseFloat(getComputedStyle(document.body).paddingBottom),
            };
        }"""
    )
    screenshot(page, 'mobile-360-school-bottom.png')
    assert narrow_check['docScrollW'] <= narrow_check['innerW'] + 1
    assert narrow_check['stripH'] <= 148
    assert narrow_check['bodyPadBottom'] >= narrow_check['stripH'] + 16
    assert narrow_check['bookingBottom'] <= narrow_check['stripTop'] + 1
    assert narrow_check['bottomContent'] <= narrow_check['bookingTop'] + 2, f'school detail content obscured by .pr-booking: {narrow_check}'


def test_source_service_failure_and_storage_namespace(page, demo_url):
    page.add_init_script("""if (!sessionStorage.getItem('formal-sentinel')) {
      localStorage.setItem('formal-sentinel','keep'); sessionStorage.setItem('formal-sentinel','keep');
      localStorage.setItem('exchange-guide-home-school','國立臺灣大學');
    }""")
    ready(page, demo_url)
    page.route('**/demo/content', lambda route: route.fulfill(status=503, body='unavailable'))
    open_demo_tools(page)
    page.locator('#cgu-demo-info').click()
    expect(page.locator('#cgu-demo-dialog')).to_contain_text('暫時無法載入')
    page.keyboard.press('Escape')
    page.unroute('**/demo/content')
    open_demo_tools(page)
    page.locator('#cgu-demo-info').click()
    expect(page.locator('#cgu-demo-dialog')).to_contain_text('校內申請選送須知')
    page.keyboard.press('Escape')
    open_demo_tools(page)
    page.locator('#cgu-demo-reset').click()
    with page.expect_navigation(wait_until='domcontentloaded'):
        page.locator('#cgu-demo-confirm').click()
    page.locator('#boot-splash').wait_for(state='hidden')
    stored = page.context.storage_state()['origins'][0]['localStorage']
    original = {row['name']:row['value'] for row in stored}
    assert original['formal-sentinel'] == 'keep'
    assert original['exchange-guide-home-school'] == '國立臺灣大學'


def test_storage_denial_keeps_original_ui_usable(page, demo_url):
    page.add_init_script("Object.defineProperty(window,'localStorage',{configurable:true,get(){throw new DOMException('blocked','SecurityError')}})")
    page.set_viewport_size({'width': 390, 'height': 844})
    ready(page, demo_url)
    denial_clearance = page.evaluate(
        """() => {
            const h = document.querySelector('#cgu-demo-strip').getBoundingClientRect().height;
            const pad = parseFloat(getComputedStyle(document.body).paddingBottom);
            return { h, pad };
        }"""
    )
    assert denial_clearance['pad'] >= denial_clearance['h'] + 16
    open_demo_tools(page)
    expect(page.locator('#cgu-demo-strip')).to_contain_text('瀏覽器儲存受限')
    close_demo_tools(page)
    seed(page)
    expect(page.locator('.today-primary')).to_be_visible()


def test_demo_script_end_to_end_student_and_oia_workflow(page, demo_url):
    """Covers the full required demo script route:
    學生預檢缺件 → 補齊後送出取得編號 → 切到國際處視角要求補件 → 切回學生端看到通知 → 提問未命中轉承辦 → 承辦回覆
    plus hidden Forum/Reviews, fixed CGU school switcher, 116-1 deadline source, and Spec page.
    """
    ready(page, demo_url)

    # Item 7 fixes: Forum visible with pre-seeded CGU posts, Reviews hidden, school switcher fixedly displays 長庚大學
    expect(page.locator('.uniway-public-nav a[data-public-route="forum"]')).to_be_visible()
    expect(page.locator('.uniway-public-nav a[data-public-route="feedback"]')).not_to_be_visible()
    page.locator('.uniway-public-nav a[data-public-route="forum"]').click()
    expect(page.locator('#community-hub')).to_be_visible()
    expect(page.locator('#global-community-feed')).to_contain_text('慕尼黑工業大學')
    expect(page.locator('#global-community-feed')).to_contain_text('東北大學')
    for blocked_hash in ('#feedback', '#board=%E5%9C%8B%E7%AB%8B%E8%87%BA%E7%81%A3%E5%A4%A7%E5%AD%B8'):
        page.goto(f'{demo_url}/{blocked_hash}', wait_until='domcontentloaded')
        expect(page.locator('#community-hub')).not_to_be_visible()
        expect(page.locator('#school-switcher')).to_be_disabled()
        expect(page.locator('#school-switcher-label')).to_have_text('長庚大學')
    expect(page.locator('#school-switcher')).to_contain_text('長庚大學')
    expect(page.locator('#school-switcher')).not_to_contain_text('切換就讀學校')
    expect(page.locator('input[name="home_university"]')).to_have_attribute('readonly', '')

    # Feature 2: 校方介接規格頁（從學生導覽列移除，改由底部展示工具進入）
    expect(page.locator('.uniway-public-nav a[data-public-route="school-connector"]')).to_have_count(0)
    open_demo_tools(page)
    page.locator('#cgu-demo-connector').click()
    spec_page = page.locator('#cgu-connector-spec-page')
    expect(spec_page).to_be_visible()
    expect(spec_page).not_to_contain_text('模擬')
    for method_name in ('submit_application', 'send_inquiry', 'submit_return_report', 'get_status'):
        expect(spec_page.locator('#cgu-connector-spec-table')).to_contain_text(method_name)
    for phase_title in ('不需校方配合', '小型試辦', '需校方資訊單位'):
        expect(spec_page).to_contain_text(phase_title)
    screenshot(page, 'desktop-connector-spec.png')

    # Requirement A: empty #my-application without any active plan hides #cgu-my-application-sim
    page.goto(f'{demo_url}/#my-application', wait_until='domcontentloaded')
    expect(page.locator('#path-message')).to_contain_text('我已有目標')
    sim_hub = page.locator('#cgu-my-application-sim')
    expect(sim_hub).to_be_hidden()

    # Seed plan & verify 116-1 official deadline + announcement source in 我的申請
    seed(page)
    deadline_panel = page.locator('#today-view .today-panel[aria-label="期限"]')
    expect(deadline_panel).to_contain_text('116-1 校內申請截止')
    expect(deadline_panel).to_contain_text('2026/12/21 17:00')
    expect(deadline_panel.locator('a[href*="85785"]')).to_be_visible()
    expect(page.locator('#overall-caption')).to_contain_text('0 / 16')

    # Requirement B: 總覽與時程分頁僅顯示單行校內送件摘要列，不展開完整表單
    for tab_key in ('today', 'schedule'):
        if tab_key != 'today':
            page.locator(f'.hub-tabs [data-tab="{tab_key}"]').click()
        compact_bar = sim_hub.locator('.cgu-sim-compact-bar')
        expect(compact_bar).to_be_visible()
        expect(compact_bar).to_contain_text('校內送件：尚未送出')
        expect(page.locator('#cgu-sim-submit-btn')).to_have_count(0)

    sim_hub.locator('.cgu-compact-link').click()
    expect(page.locator('#level-view')).to_be_visible()
    expect(page.locator('#level-view')).to_contain_text('送出校內申請（12/21 17:00 截止）')
    expect(page.locator('#cgu-level-submit-bridge')).to_be_visible()

    # Requirement G: header actions keep only 問國際處
    head_actions = sim_hub.locator('.cgu-sim-head-actions a, .cgu-sim-head-actions button')
    expect(head_actions).to_have_count(1)
    expect(head_actions.first).to_have_text('問國際處')
    expect(sim_hub.locator('.cgu-sim-head-actions')).not_to_contain_text('返國心得')
    expect(sim_hub.locator('.cgu-sim-head-actions')).not_to_contain_text('校方介接規格')

    # Step 1: 學生預檢缺件（不可送出）
    expect(sim_hub).to_be_visible()
    expect(sim_hub).not_to_contain_text('模擬')
    expect(sim_hub).not_to_contain_text('SIM-')
    expect(sim_hub).not_to_contain_text('SHA-256')
    expect(sim_hub).to_contain_text('檔案僅用於完整性檢查，不會保存內容。')
    expect(sim_hub).to_contain_text('文件繳交表')
    expect(page.locator('#cgu-sim-submit-btn')).to_be_disabled()
    expect(sim_hub.locator('[data-cgu-sim-sample]')).to_have_count(0)
    expect(sim_hub.locator('#cgu-sim-fill-all')).to_have_count(0)

    # Upload 1 synthetic file via file input -> still missing 5 docs; SHA-256 stays hidden from student UI
    page.locator('input[data-cgu-sim-upload="online_form"]').set_input_files({
        'name': 'demo_online_form.pdf',
        'mimeType': 'application/pdf',
        'buffer': b'SYNTHETIC-ONLINE-FORM-ONLY-HASHED-IN-RAM',
    })
    expect(sim_hub.locator('[data-doc-row="online_form"]')).to_contain_text('demo_online_form.pdf')
    expect(sim_hub).not_to_contain_text('SHA-256')

    page.locator('#cgu-sim-precheck-btn').click()
    precheck_box = page.locator('#cgu-sim-precheck-box')
    expect(precheck_box).to_contain_text('缺件不可送出')
    expect(precheck_box).to_contain_text('家長同意書')
    expect(precheck_box).to_contain_text('語文證明')
    expect(precheck_box).to_contain_text('含排名的中文歷年成績單')
    expect(precheck_box).to_contain_text('一頁讀書計畫')
    expect(precheck_box).to_contain_text('本校在學證明')
    expect(page.locator('#cgu-sim-submit-btn')).to_be_disabled()

    # Step 2: 透過展示工具補齊後送出取得 CGU-116-1-A 收件編號
    open_demo_tools(page)
    page.locator('#cgu-demo-fill-files').click()
    expect(precheck_box).to_contain_text('文件預檢通過')
    expect(page.locator('#cgu-sim-submit-btn')).to_be_enabled()
    page.locator('#cgu-sim-submit-btn').click()
    expect(page.locator('#cgu-sim-submit-feedback')).to_contain_text('正式申請請依國際處當期公告辦理')
    expect(page.locator('#cgu-sim-submit-feedback a[href*="85785"]')).to_be_visible()
    expect(page.locator('#overall-caption')).to_contain_text('6 / 16')
    records = page.locator('#cgu-sim-app-records')
    expect(records).to_contain_text('CGU-116-1-A')
    expect(records).to_contain_text('已送出')
    expect(records).to_contain_text('已收件')
    expect(records).to_contain_text('要求補件／初審通過')

    receipt_text = records.locator('.cgu-submitted-card').first.get_attribute('data-receipt-id')
    assert receipt_text and receipt_text.startswith('CGU-116-1-A')

    # Step 3: 切到國際處工作台要求補件
    open_demo_tools(page)
    oia_toggle = page.locator('#cgu-demo-oia-toggle')
    expect(oia_toggle).to_have_text('切換國際處視角')
    oia_toggle.click()
    oia_page = page.locator('#cgu-oia-console-page')
    expect(oia_page).to_be_visible()
    expect(oia_page.locator('#cgu-oia-console-title')).to_have_text('國際處工作台')
    expect(oia_page).not_to_contain_text('模擬')
    expect(oia_page).not_to_contain_text('SIM-')
    expect(oia_page).not_to_contain_text('虛構')
    open_demo_tools(page)
    expect(oia_toggle).to_have_text('切換學生視角')
    close_demo_tools(page)
    expect(oia_page.locator('#cgu-oia-stats-row')).to_contain_text('各校志願數')
    expect(oia_page.locator('#cgu-oia-stats-row')).to_contain_text('缺件／要求補件數')
    expect(oia_page.locator('#cgu-oia-stats-row')).to_contain_text('最常被問的問題')

    # Verify OIA inbox filter tabs keep distinct active/inactive styling and dark-mode contrast
    oia_tab_styles = oia_page.evaluate(
        """el => {
            const active = el.querySelector('.cgu-oia-tabs [data-oia-filter="all"]');
            const inactive = el.querySelector('.cgu-oia-tabs [data-oia-filter="applications"]');
            const light = {
                activeBg: getComputedStyle(active).backgroundColor,
                activeColor: getComputedStyle(active).color,
                inactiveBg: getComputedStyle(inactive).backgroundColor,
            };
            document.documentElement.dataset.theme = 'dark';
            const dark = {
                activeBg: getComputedStyle(active).backgroundColor,
                activeColor: getComputedStyle(active).color,
                inactiveBg: getComputedStyle(inactive).backgroundColor,
                inactiveColor: getComputedStyle(inactive).color,
            };
            delete document.documentElement.dataset.theme;
            return { light, dark };
        }"""
    )
    assert oia_tab_styles['light']['activeBg'] != oia_tab_styles['light']['inactiveBg']
    assert oia_tab_styles['light']['activeColor'] == 'rgb(255, 255, 255)'
    assert oia_tab_styles['dark']['activeBg'] != oia_tab_styles['dark']['inactiveBg']
    assert oia_tab_styles['dark']['activeColor'] == 'rgb(255, 255, 255)'
    assert oia_tab_styles['dark']['inactiveColor'] != 'rgb(0, 0, 0)'

    app_oia_card = oia_page.locator(f'[data-oia-card="{receipt_text}"]')
    expect(app_oia_card).to_be_visible()
    app_oia_card.locator(f'[data-oia-reason-for="{receipt_text}"]').fill('中文歷年成績單未附班級排名百分比，請補交教務處核章版。')
    app_oia_card.locator('[data-oia-act="request_supplement"]').click()
    expect(app_oia_card).to_contain_text('要求補件')
    screenshot(page, 'desktop-oia-console.png')

    # Step 4: 切回學生端看到通知與狀態更新（重新整理後保留）
    open_demo_tools(page)
    oia_toggle.click()
    expect(sim_hub).to_be_visible()
    expect(records.locator(f'[data-receipt-id="{receipt_text}"]')).to_contain_text('要求補件')
    expect(records.locator(f'[data-receipt-id="{receipt_text}"]')).to_contain_text('中文歷年成績單未附班級排名百分比')
    expect(page.locator('#notification-badge')).to_be_visible()
    expect(page.locator('#notification-badge')).to_have_text('1')

    page.locator('#notification-button').click()
    expect(page.locator('#notification-dialog')).to_be_visible()
    expect(page.locator('#notification-center-list')).to_contain_text(receipt_text)
    expect(page.locator('#notification-center-list')).not_to_contain_text('模擬')
    expect(page.locator('#notification-center-list')).to_contain_text('國際處通知')
    page.locator('#notification-dialog .dialog-close').click()

    # Reload page -> application supplement status & notification persist
    page.reload(wait_until='domcontentloaded')
    page.locator('#boot-splash').wait_for(state='hidden')
    page.evaluate('appReady')
    expect(page.locator(f'#cgu-sim-app-records [data-receipt-id="{receipt_text}"]')).to_contain_text('要求補件')
    expect(page.locator('#notification-badge')).to_be_visible()

    # Requirement E: returning to 今日 view surfaces 要求補件 reason & links back to cgu-internal-submit
    page.locator('.uniway-public-nav a[data-public-route="my-application"]').click()
    expect(page.locator('#today-view')).to_be_visible()
    expect(page.locator('#cgu-today-oia-status')).to_contain_text('要求補件')
    expect(page.locator('#today-focus-title')).to_contain_text(receipt_text)
    expect(page.locator('#today-view .today-focus')).to_contain_text('中文歷年成績單未附班級排名百分比')
    expect(page.locator('#today-view .today-focus a.today-primary')).to_have_attribute('href', re.compile(r'level=cgu-internal-submit'))

    # Step 5: 學生端「問國際處」— 常見問題比對命中 + 提問轉承辦 → 承辦回覆
    page.locator('.uniway-public-nav a[data-public-route="ask-oia"]').click()
    ask_page = page.locator('#cgu-ask-oia-page')
    expect(ask_page).to_be_visible()
    expect(ask_page).to_contain_text('依國際處公告與常見問題回覆')
    expect(ask_page).not_to_contain_text('模擬')
    expect(ask_page).not_to_contain_text('規則式比對，非 AI')

    # First test keyword hit, plus escalating via「仍要詢問承辦」
    page.locator('#cgu-ask-input').fill('請問 116-1 校內申請什麼時候截止？需要紙本嗎？')
    page.locator('#cgu-ask-submit-btn').click()
    hit_box = page.locator('#cgu-ask-result-box')
    expect(hit_box).to_contain_text('依國際處公告與常見問題回覆')
    expect(hit_box).to_contain_text('2026/12/21')
    expect(hit_box.locator('a[href*="cgu.edu.tw"]').first).to_be_visible()
    page.locator('#cgu-ask-escalate-btn').click()
    expect(page.locator('#cgu-ask-result-box')).to_contain_text('已轉送國際處承辦')

    # Next test unmatched question -> creates CGU-116-1-Q inquiry
    page.locator('#cgu-ask-input').fill('請問基督城冬季無障礙接駁專車要向哪個窗口預約？')
    page.locator('#cgu-ask-submit-btn').click()
    expect(page.locator('#cgu-ask-result-box')).to_contain_text('已建立詢問單並轉送國際處承辦')
    expect(page.locator('#cgu-ask-result-box')).to_contain_text('CGU-116-1-Q')
    inq_card = page.locator('#cgu-ask-inquiries-list .cgu-inquiry-card').first
    expect(inq_card).to_contain_text('無障礙接駁專車')
    inq_id = inq_card.get_attribute('data-receipt-id')
    assert inq_id and inq_id.startswith('CGU-116-1-Q')
    expect(inq_card).to_contain_text('待承辦回覆')

    # Step 6: 承辦回覆並加入 FAQ → 學生端看到回覆與通知
    open_demo_tools(page)
    oia_toggle.click()
    inq_oia_card = page.locator(f'#cgu-oia-console-page [data-oia-card="{inq_id}"]')
    expect(inq_oia_card).to_be_visible()
    inq_oia_card.locator(f'[data-oia-reply-for="{inq_id}"]').fill('獲得長庚校內提名後，林肯大學國際學生服務中心會寄發無障礙接機申請連結。')
    inq_oia_card.locator('[data-oia-act="reply_inquiry"]').click()
    expect(inq_oia_card).to_contain_text('已回覆')
    inq_oia_card.locator('[data-oia-act="add_to_faq"]').click()
    expect(inq_oia_card).to_contain_text('已入 FAQ')

    open_demo_tools(page)
    oia_toggle.click()
    expect(ask_page).to_be_visible()
    expect(page.locator(f'#cgu-ask-inquiries-list [data-receipt-id="{inq_id}"]')).to_contain_text('已回覆')
    expect(page.locator(f'#cgu-ask-inquiries-list [data-receipt-id="{inq_id}"]')).to_contain_text('無障礙接機申請連結')
    expect(page.locator('#notification-badge')).to_have_text('3')

    # Verify add_to_faq immediately makes natural Chinese follow-up questions hit the FAQ lookup!
    page.locator('#cgu-ask-input').fill('請問無障礙接駁專車要找誰？')
    page.locator('#cgu-ask-submit-btn').click()
    expect(page.locator('#cgu-ask-result-box')).to_contain_text('依國際處公告與常見問題回覆')
    expect(page.locator('#cgu-ask-result-box')).to_contain_text('無障礙接機申請連結')


def test_return_report_validation_print_approval_mobile_overflow_and_reset(page, demo_url):
    ready(page, demo_url)

    # Navigate to 返國心得
    page.locator('.uniway-public-nav a[data-public-route="return-report"]').click()
    rpt_page = page.locator('#cgu-return-report-page')
    expect(rpt_page).to_be_visible()
    expect(rpt_page.locator('#cgu-return-report-title')).to_have_text('返國心得')
    expect(rpt_page).not_to_contain_text('模擬')
    expect(rpt_page.locator('#cgu-report-fill-sample')).to_have_count(0)

    # Under 300 chars blocked on submit
    page.locator('[data-cgu-report-sec="preparation"]').fill('太短的草稿內容')
    page.locator('#cgu-report-submit-btn').click()
    expect(page.locator('#cgu-report-feedback')).to_contain_text('300 字')

    # Fill 300+ char draft via 展示工具, add video URL, keep consent checked, submit
    open_demo_tools(page)
    page.locator('#cgu-demo-fill-report').click()
    expect(page.locator('[data-cgu-report-count="preparation"]')).to_contain_text('已達標')
    page.locator('#cgu-report-video').fill('https://example.com/lincoln-demo-video')
    page.locator('#cgu-report-submit-btn').click()

    rpt_records = page.locator('#cgu-report-records')
    expect(rpt_records).to_contain_text('CGU-116-1-R')
    rpt_id = rpt_records.locator('.cgu-submitted-card').first.get_attribute('data-receipt-id')
    assert rpt_id and rpt_id.startswith('CGU-116-1-R')

    # Verify printable page renders in real Chromium page with CSP & zero JS errors
    print_page = page.context.new_page()
    print_errors = []
    print_page.on('pageerror', lambda error: print_errors.append(str(error)))
    print_page.goto(f'{demo_url}/demo/connector/return-reports/{rpt_id}/print', wait_until='domcontentloaded')
    expect(print_page.locator('h1')).to_contain_text('長庚大學出國研修返國學期報告表')
    expect(print_page.locator('h1')).not_to_contain_text('展示列印版')
    expect(print_page.locator('.cgu-sim-badge')).to_have_count(0)
    assert '模擬' not in print_page.inner_text('body')
    assert 'SIM-' not in print_page.inner_text('body')
    expect(print_page.locator('#cgu-print-trigger')).to_be_visible()
    assert print_errors == []
    print_page.close()

    # Approve in OIA Console -> verify appears on Lincoln University detail page under 學長姐心得
    open_demo_tools(page)
    page.locator('#cgu-demo-oia-toggle').click()
    rpt_oia_card = page.locator(f'#cgu-oia-console-page [data-oia-card="{rpt_id}"]')
    expect(rpt_oia_card).to_be_visible()
    rpt_oia_card.locator('[data-oia-act="approve_report"]').click()
    expect(rpt_oia_card).to_contain_text('已核可公開')

    page.goto(demo_url + '/#school=' + '林肯大學%20Lincoln%20University', wait_until='domcontentloaded')
    public_block = page.locator('#cgu-approved-return-reports')
    expect(public_block).to_be_visible()
    expect(public_block).to_contain_text('學長姐心得')
    expect(public_block).not_to_contain_text('示範資料')
    expect(public_block).not_to_contain_text('模擬')
    expect(public_block).to_contain_text(rpt_id)
    expect(public_block.locator('a[href="https://example.com/lincoln-demo-video"]')).to_be_visible()
    page.locator('#detail-tab-experiences').click()
    expect(page.locator('#cgu-approved-return-reports-experiences')).to_be_visible()

    # Navigating to another school in-SPA cleanly removes Lincoln's approved report blocks (zero DOM bleed)
    page.evaluate("location.hash = '#school=' + encodeURIComponent('韓國嘉泉大學 Gachon University')")
    expect(page.locator('#school-detail-view')).to_contain_text('韓國嘉泉大學')
    expect(page.locator('.cgu-public-reports-block')).to_have_count(0)

    # Verify mobile (390x844) has no horizontal overflow across all new routes
    page.set_viewport_size({'width': 390, 'height': 844})
    for route_hash in ('#school-connector', '#ask-oia', '#return-report', '#oia-view'):
        page.goto(f'{demo_url}/{route_hash}', wait_until='domcontentloaded')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), f'overflow on {route_hash}'

    # Reset wipes all newly added data (return reports, public display, notifications)
    page.set_viewport_size({'width': 1440, 'height': 1000})
    open_demo_tools(page)
    page.locator('#cgu-demo-reset').click()
    with page.expect_navigation(wait_until='domcontentloaded'):
        page.locator('#cgu-demo-confirm').click()
    page.locator('#boot-splash').wait_for(state='hidden')
    page.evaluate('appReady')

    status_after = page.request.get(demo_url + '/demo/connector/status').json()
    assert status_after['applications'] == []
    assert status_after['inquiries'] == []
    assert status_after['return_reports'] == []
    assert page.request.get(demo_url + '/account/notifications').json()['items'] == []


# Records every page section that is on screen without the loading screen in front of it.
RECORD_UNCOVERED_PAGES = """
window.uncoveredPages = [];
const record = () => {
  const splash = document.querySelector('#boot-splash');
  if (document.body && !(splash && splash.getClientRects().length)) {
    for (const node of document.querySelectorAll('[data-university-page]')) {
      const name = node.dataset.universityPage;
      if (node.getClientRects().length && !window.uncoveredPages.includes(name)) window.uncoveredPages.push(name);
    }
  }
  requestAnimationFrame(record);
};
requestAnimationFrame(record);
"""


@pytest.mark.parametrize(('route', 'title', 'next_route', 'next_title'), [
    ('school-connector', '#cgu-connector-spec-title', 'ask-oia', '#cgu-ask-oia-title'),
    ('ask-oia', '#cgu-ask-oia-title', 'return-report', '#cgu-return-report-title'),
    ('return-report', '#cgu-return-report-title', 'oia-view', '#cgu-oia-console-title'),
    ('oia-view', '#cgu-oia-console-title', 'school-connector', '#cgu-connector-spec-title'),
])
def test_demo_only_pages_open_directly_by_address(page, demo_url, route, title, next_route, next_title):
    # The `page` fixture also fails this test on any page error.
    page.add_init_script(RECORD_UNCOVERED_PAGES)
    ready(page, demo_url, f'#{route}')
    expect(page.locator(title)).to_be_visible()
    assert page.evaluate('uncoveredPages') == [route]

    # Only the demo's own hashchange listener fills in the next page.
    page.evaluate('route => { location.hash = route; }', next_route)
    expect(page.locator(next_title)).to_be_visible()
    expect(page.locator(title)).not_to_be_visible()


@pytest.mark.parametrize('hidden_hash', ['#feedback', '#board=%E5%9C%8B%E7%AB%8B%E8%87%BA%E7%81%A3%E5%A4%A7%E5%AD%B8'])
def test_hidden_community_addresses_open_home_without_page_errors(page, demo_url, hidden_hash):
    ready(page, demo_url, hidden_hash)
    expect(page.locator('#home-landing')).to_be_visible()
    assert page.evaluate('location.hash') == '#home'


def test_formal_product_presentation_hides_demo_jargon_and_supports_present_mode(page, demo_url):
    ready(page, demo_url)
    expect(page.locator('#cgu-demo-tools-panel')).not_to_be_visible()
    expect(page.locator('.uniway-public-nav a[data-public-route="school-connector"]')).to_have_count(0)

    # Seed application + fill 6 files + submit so populated records also appear in visible UI checks
    seed(page)
    open_demo_tools(page)
    page.locator('#cgu-demo-fill-files').click()
    expect(page.locator('#cgu-sim-precheck-box')).to_contain_text('文件預檢通過')
    page.locator('#cgu-sim-submit-btn').click()
    expect(page.locator('#cgu-sim-app-records')).to_contain_text('CGU-116-1-A')

    def assert_visible_text_clean(label: str):
        visible_text = page.evaluate(
            """() => {
                const strip = document.querySelector('#cgu-demo-strip');
                const origDisplay = strip ? strip.style.display : '';
                if (strip) strip.style.display = 'none';
                const txt = document.body.innerText || '';
                if (strip) strip.style.display = origDisplay;
                return txt;
            }"""
        )
        for forbidden in ('模擬', 'SIM-', '示範', '展示版', '虛構'):
            assert forbidden not in visible_text, f'found {forbidden!r} on {label}: {visible_text[:400]}'

    for label, target_hash in (
        ('#home', '#home'),
        ('#partners', '#partners'),
        ('#scholarships', '#scholarships'),
        ('#my-application', '#my-application'),
        ('#ask-oia', '#ask-oia'),
        ('#return-report', '#return-report'),
        ('#oia-view', '#oia-view'),
    ):
        page.evaluate(f"window.location.hash = {target_hash!r}")
        page.wait_for_timeout(120)
        assert_visible_text_clean(label)
    if page.locator('#cgu-my-application-sim .cgu-compact-link').count():
        page.evaluate("window.location.hash = '#my-application'")
        page.locator('#cgu-my-application-sim .cgu-compact-link').click()
        expect(page.locator('#cgu-sim-app-records')).to_be_visible()
        assert_visible_text_clean('#my-application-submit-level')

    # Verify ?present=1 completely hides the bottom showcase toolbar at desktop & mobile
    for vw in (1440, 390):
        page.set_viewport_size({'width': vw, 'height': 900})
        ready(page, demo_url, '?home=%E9%95%B7%E5%BA%9A%E5%A4%A7%E5%AD%B8&present=1#my-application')
        expect(page.locator('#cgu-my-application-sim')).to_be_visible()
        expect(page.locator('#cgu-demo-strip')).to_be_hidden()
        assert page.evaluate('getComputedStyle(document.documentElement).getPropertyValue("--cgu-strip-height").trim()') == '0px'
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')


def test_retained_single_about_disclaimer_and_post_submission_official_notice(page, demo_url):
    ready(page, demo_url)
    expected_disclaimer = '這是 UniWay 為長庚大學製作的展示環境，資料不會送達長庚大學國際事務處。正式申請請依國際處公告辦理。'

    # Must NOT appear on regular visible UI outside "關於此展示"
    assert expected_disclaimer not in page.inner_text('body')

    # Open 展示工具 -> 關於此展示 and verify exact disclaimer + official link
    open_demo_tools(page)
    page.locator('#cgu-demo-info').click()
    dialog = page.locator('#cgu-demo-dialog')
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text(expected_disclaimer)
    expect(dialog.locator('a[href*="cgu.edu.tw/oia-ch/Subject/Detail/85785"]').first).to_be_visible()
    page.keyboard.press('Escape')

    # Seed plan, fill files via 展示工具 & submit -> verify confirmation screen keeps official process notice & link
    seed(page)
    open_demo_tools(page)
    page.locator('#cgu-demo-fill-files').click()
    page.locator('#cgu-sim-submit-btn').click()
    confirm_box = page.locator('#cgu-sim-submit-feedback')
    expect(confirm_box).to_contain_text('正式申請請依國際處當期公告辦理')
    expect(confirm_box.locator('a[href*="cgu.edu.tw/oia-ch/Subject/Detail/85785"]')).to_be_visible()
    assert expected_disclaimer not in page.locator('#cgu-my-application-sim').inner_text()
    assert expected_disclaimer not in page.inner_text('body')


def test_my_application_phase1_plan_target_pref_and_oia_approve_today_sync(page, demo_url):
    ready(page, demo_url)
    target_school = '瑞典皇家理工學院 KTH Royal Institute of Technology'
    current_paths = page.request.get(f'{demo_url}/account/application-paths?home_school=長庚大學').json()
    created = page.request.post(
        f'{demo_url}/account/application-paths?home_school=長庚大學',
        data={
            'revision': current_paths['revision'],
            'home_school': '長庚大學',
            'target_school': target_school,
            'academic_year': '116',
            'departure_year': '2027',
            'semester': 'fall',
        },
        headers={'Origin': demo_url},
    )
    assert created.status in (200, 201), created.text()
    plan_id = created.json()['plan']['id']

    # Direct URL to cgu-internal-submit renders full form & defaults preference_1 to plan target_school
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-internal-submit')
    expect(page.locator('#cgu-sim-submit-btn')).to_be_visible()
    expect(page.locator('#cgu-sim-pref1')).to_have_value(target_school)

    open_demo_tools(page)
    page.locator('#cgu-demo-fill-files').click()
    expect(page.locator('#cgu-sim-precheck-box')).to_contain_text('文件預檢通過')
    page.locator('#cgu-sim-submit-btn').click()
    records = page.locator('#cgu-sim-app-records')
    expect(records).to_contain_text(target_school)
    expect(page.locator('#overall-caption')).to_contain_text('6 / 16')
    receipt_id = records.locator('.cgu-submitted-card').first.get_attribute('data-receipt-id')
    assert receipt_id and receipt_id.startswith('CGU-116-1-A')

    # OIA confirm_receipt -> 今天 view shows 已收件; approve_initial -> 今天 view shows 初審通過
    for action_name, expected_label in (('confirm_receipt', '已收件'), ('approve_initial', '初審通過')):
        act = page.request.post(
            f'{demo_url}/demo/connector/oia/actions',
            data={'action': action_name, 'receipt_id': receipt_id},
            headers={'Origin': demo_url},
        )
        assert act.status == 200, act.text()
        ready(page, demo_url, f'#my-application?plan={plan_id}&view=today')
        expect(page.locator('#today-view')).to_be_visible()
        expect(page.locator('#cgu-today-oia-status')).to_contain_text(receipt_id)
        expect(page.locator('#cgu-today-oia-status')).to_contain_text(expected_label)


def test_my_application_phase2_tabs_gates_docs_schedule_and_shared_preferences(page, demo_url, tmp_path):
    ready(page, demo_url)
    seed(page)

    # H: 3 visible .hub-tabs on single plan (總覽 / 時程 / 我的待辦; 計畫比較 hidden) and unified #progress-view on 總覽
    visible_tabs = page.locator('#application-path .hub-tabs [data-tab]:visible')
    expect(visible_tabs).to_have_count(3)
    assert visible_tabs.all_inner_texts() == ['總覽', '時程', '我的待辦']
    expect(page.locator('#application-path .hub-tabs [data-tab="plans"]')).to_be_hidden()
    expect(page.locator('#today-view')).to_be_visible()
    expect(page.locator('#progress-view')).to_be_visible()
    expect(page.locator('#subview-back')).to_be_hidden()
    page.locator('#application-path .hub-tabs [data-tab="schedule"]').click()
    expect(page.locator('#schedule-view')).to_be_visible()
    expect(page.locator('#progress-view')).to_be_hidden()
    page.locator('#overall-progress-link').click()
    expect(page.locator('#today-view')).to_be_visible()
    expect(page.locator('#progress-view')).to_be_visible()
    expect(page.locator('#subview-back')).to_be_hidden()

    # I & J: Stage 1 order on Checklist (no home/term/target setup rows, single 申請資格 before cgu-shortlist)
    overview_text = page.locator('#progress-view').inner_text()
    assert '計畫設定' not in overview_text
    assert '確認你的母校' not in overview_text
    assert 'academic_year' not in overview_text
    assert 'application_round' not in overview_text
    stage1_panel = page.locator('#progress-view details.task-stage').first
    stage1_hrefs = stage1_panel.locator('a.task-row').evaluate_all('els => els.map(e => e.getAttribute("href") || "")')
    assert [h.split('level=')[1].split('&')[0] for h in stage1_hrefs] == ['cgu-read-guide', 'checks', 'cgu-shortlist']

    # Map keeps home/term/target at start of Stage 1, collapses checks into 申請資格, and has no bottom 計畫設定 group
    plan_id = page.evaluate('() => new URLSearchParams(location.hash.split("?")[1] || "").get("plan")')
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=map')
    expect(page.locator('#map-view')).to_be_visible()
    expect(page.locator('#subview-back')).to_be_visible()
    assert '計畫設定' not in page.locator('#map-view').inner_text()
    map_stage1_hrefs = page.locator('#map-view section.path-stage').first.locator('a.node').evaluate_all('els => els.map(e => e.getAttribute("href") || "")')
    assert [h.split('level=')[1].split('&')[0] for h in map_stage1_hrefs] == ['home', 'term', 'target', 'cgu-read-guide', 'checks', 'cgu-shortlist']

    # Mobile (390px) check on Checklist (via legacy view=progress alias)
    page.set_viewport_size({'width': 390, 'height': 844})
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=progress')
    assert page.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth + 1')
    page.set_viewport_size({'width': 1440, 'height': 1000})

    # K: Uploading & removing PDF on cgu-doc-online_form syncs with #overall-caption and cgu-internal-submit
    sample_pdf = tmp_path / 'online_form.pdf'
    sample_pdf.write_bytes(b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n')
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-doc-online_form')
    bridge = page.locator('#cgu-doc-level-bridge')
    expect(bridge).to_be_visible()
    bridge.locator('input[data-cgu-sim-upload="online_form"]').set_input_files(str(sample_pdf))
    expect(page.locator('#overall-caption')).to_contain_text('1 / 16')
    expect(bridge).to_contain_text('online_form.pdf')

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-internal-submit')
    expect(page.locator('[data-doc-row="online_form"]')).to_contain_text('已備齊')
    expect(page.locator('[data-doc-row="online_form"]')).to_contain_text('online_form.pdf')

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-doc-online_form')
    page.locator('#cgu-doc-level-bridge button[data-cgu-sim-remove="online_form"]').click()
    expect(page.locator('#overall-caption')).to_contain_text('0 / 16')

    # L: Slimmed view=schedule hides redundant disclosures while keeping deadlines, tracker, and buffer-day form (one click away)
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=schedule')
    expect(page.locator('#sched-deadlines-title')).to_be_visible()
    expect(page.locator('#my-applications')).to_be_visible()
    expect(page.locator('#planning-schedule-form')).to_be_hidden()
    page.locator('#planning-deadline-settings > summary').click()
    expect(page.locator('#planning-schedule-form')).to_be_visible()
    expect(page.locator('#planning-preparation-days')).to_be_visible()
    expect(page.locator('#application-plan-details')).to_be_hidden()
    expect(page.locator('#application-schedule-details')).to_be_hidden()
    expect(page.locator('#schedule-legacy .planning-documents')).to_be_hidden()

    # M: Shared preference ordering across cgu-shortlist, 時程, and cgu-internal-submit
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-shortlist')
    expect(page.locator('#cgu-shortlist-bridge')).to_be_visible()
    pref1_school = '林肯大學 Lincoln University'
    pref2_school = '韓國嘉泉大學 Gachon University'
    page.locator('#cgu-shortlist-pref1').select_option(pref1_school)
    page.locator('#cgu-shortlist-pref2').select_option(pref2_school)
    page.locator('#cgu-shortlist-save-btn').click()
    expect(page.locator('#cgu-shortlist-feedback')).to_contain_text('已保存')
    expect(page.locator('#level-view .level-progress strong')).to_have_text('已完成')
    expect(page.locator('#overall-caption')).to_contain_text('1 / 16')

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=schedule')
    expect(page.locator('#tracker-side')).to_contain_text('林肯大學')
    expect(page.locator('#tracker-side')).to_contain_text('韓國嘉泉大學')

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-internal-submit')
    expect(page.locator('#cgu-sim-pref1')).to_have_value(pref1_school)
    expect(page.locator('#cgu-sim-pref2')).to_have_value(pref2_school)

    # Updating #cgu-sim-pref2 in submit form updates 時程 ("我的志願")
    alt_pref2 = '瑞典皇家理工學院 KTH Royal Institute of Technology'
    page.locator('#cgu-sim-pref2').select_option(alt_pref2)
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=schedule')
    expect(page.locator('#tracker-side')).to_contain_text('瑞典皇家理工學院')


def test_my_application_phase3_back_links_stages_return_report_and_unified_todos(page, demo_url):
    ready(page, demo_url)
    seed(page)
    page.locator('#today-focus-title').wait_for(state='visible')
    plan_id = page.locator('#today-view .today-actions a.today-primary').evaluate(
        'el => new URLSearchParams((el.getAttribute("href") || "").split("?")[1] || "").get("plan")'
    )
    assert plan_id

    # N: Source-aware back links from 總覽, 時程, 路徑地圖, and direct URL fallback
    page.locator('#today-view .today-actions a.today-primary').click()
    expect(page.locator('#level-view .back-link')).to_contain_text('回到總覽')
    page.locator('#level-view .back-link').click()
    expect(page.locator('#today-view')).to_be_visible()

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=schedule')
    page.locator('#tracker-side a[href*="cgu-shortlist"]').click()
    expect(page.locator('#level-view')).to_be_visible()
    expect(page.locator('#level-view .back-link')).to_contain_text('回到時程')
    page.locator('#level-view .back-link').click()
    expect(page.locator('#schedule-view')).to_be_visible()

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=map')
    expect(page.locator('#map-view')).to_be_visible()
    expect(page.locator('#subview-back')).to_contain_text('回到總覽')
    page.locator('#map-view a.node[href*="cgu-read-guide"]').click()
    expect(page.locator('#level-view .back-link')).to_contain_text('回到路徑地圖')
    page.locator('#level-view .back-link').click()
    expect(page.locator('#map-view')).to_be_visible()

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-read-guide')
    expect(page.locator('#level-view .back-link')).to_contain_text('回到總覽')

    # O: 我的待辦 unified 6 stages matching the checklist stages (and empty state hides filters until a task exists)
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=workspace')
    expect(page.locator('#exchange-workspace-view h2')).to_have_text('我的待辦')
    expect(page.locator('#exchange-content .ex-filters')).to_be_hidden()
    stage_options = page.locator('#exchange-stage option').evaluate_all('els => els.map(e => e.textContent.trim())')
    expected_six = ['探索與選校', '校內申請', '面試與放榜', '姊妹校申請', '出發準備', '抵達與返國']
    assert stage_options == ['全部階段', *expected_six]

    page.locator('#exchange-workspace-view button[data-ex-new]').click()
    modal_stages = page.locator('#exchange-task-form select[name="stage"] option').evaluate_all('els => els.map(e => e.textContent.trim())')
    assert modal_stages == expected_six
    page.locator('#exchange-task-dialog button[data-ex-close]').click()

    # P: cgu-return-credit links directly to #return-report and returns cleanly
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-return-credit')
    expect(page.locator('#cgu-return-report-bridge')).to_be_visible()
    page.locator('#cgu-open-return-report-btn').click()
    expect(page.locator('#cgu-return-report-title')).to_be_visible()
    expect(page.locator('#cgu-report-school')).to_have_value('林肯大學 Lincoln University')
    page.locator('#cgu-return-back-link').click()
    expect(page.locator('#cgu-return-report-bridge')).to_be_visible()

    # Q: Single personal to-do store across 時程 and 我的待辦 (總覽 stays focused on the checklist)
    ready(page, demo_url, f'#my-application?plan={plan_id}&view=today')
    expect(page.locator('#today-view .ex-summary, #today-view [data-today-quick]')).to_have_count(0)

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=workspace')
    page.locator('#exchange-workspace-view button[data-ex-new]').click()
    page.locator('#exchange-task-form input[name="title"]').fill('請指導教授寫推薦信')
    page.locator('#exchange-task-form button[type="submit"]').click()
    expect(page.locator('#exchange-content')).to_contain_text('請指導教授寫推薦信')
    expect(page.locator('#exchange-content .ex-filters')).to_be_visible()

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=schedule')
    expect(page.locator('#schedule-dynamic .ex-summary')).to_have_count(0)
    expect(page.locator('#tracker-body')).to_contain_text('請指導教授寫推薦信')

    page.locator('#tracker-add').click()
    page.locator('#my-applications [data-tracker-quick] input[name="title"]').fill('預約英文檢定成績加發')
    page.locator('#my-applications [data-tracker-quick] button[type="submit"]').click()
    expect(page.locator('#tracker-body')).to_contain_text('預約英文檢定成績加發')

    # Toggle workspace to-do done from 時程 and verify 我的待辦 reflects completion
    todo_row = page.locator('#tracker-body li.pr-task', has_text='請指導教授寫推薦信')
    todo_row.locator('button[data-tracker-ws-toggle]').click()
    expect(page.locator('#tracker-body section.pr-group.ready')).to_contain_text('請指導教授寫推薦信')

    ready(page, demo_url, f'#my-application?plan={plan_id}&view=workspace')
    done_card = page.locator('#exchange-content article.ex-task', has_text='請指導教授寫推薦信')
    expect(done_card).to_contain_text('已完成')
    expect(page.locator('#exchange-content')).to_contain_text('預約英文檢定成績加發')


def test_deadlines_render_taiwan_time_in_non_taiwan_timezone(browser, demo_url):
    context = browser.new_context(viewport={'width': 1440, 'height': 1000}, timezone_id='UTC', reduced_motion='reduce')
    try:
        utc_page = context.new_page()
        utc_page.set_default_timeout(90000)
        errors = []
        utc_page.on('pageerror', lambda err: errors.append(str(err)))
        ready(utc_page, demo_url, '#deadlines')
        expect(utc_page.locator('#period-list')).to_contain_text('2026/12/21 17:00（臺灣時間）')
        period_text = utc_page.locator('#period-list').inner_text()
        assert '09:00' not in period_text
        assert errors == []
    finally:
        context.close()


def test_cgu_in_page_level_types_and_contextual_tools(browser, demo_url):
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    try:
        page = context.new_page()
        page.set_default_timeout(90000)
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))

        ready(page, demo_url, '#my-application')
        seed(page)
        plan_id = page.locator('#plan-select').input_value()
        assert plan_id

        # 1. Reading level (cgu-read-guide): summary visible directly in-page (no collapsed <details>), no draft buttons
        ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-read-guide')
        lvl_view = page.locator('#level-view')
        guide = lvl_view.locator('.cgu-guide-summary')
        expect(guide).to_be_visible()
        expect(guide).to_contain_text('2026/11/02')
        expect(guide).to_contain_text('2026/12/21')
        expect(guide).to_contain_text('校內應備 6 份文件')
        expect(guide.locator('a[href*="85785"]')).to_be_visible()
        expect(lvl_view.locator('.source-details')).to_have_count(0)
        expect(lvl_view.locator('#save-draft')).to_have_count(0)
        expect(lvl_view.locator('#level-input')).to_have_count(0)
        expect(lvl_view).not_to_contain_text('輸入後自動儲存')
        tools = lvl_view.locator('.path-level-tools')
        expect(tools).to_contain_text('查看出國補助')
        expect(tools).to_contain_text('問國際處')
        expect(tools).not_to_contain_text('文件庫')
        expect(tools).not_to_contain_text('家長同意書')
        lvl_view.locator('#level-form button[type=submit]').click()
        expect(page.locator('#today-view')).to_be_visible()

        # 2. Select level (cgu-shortlist): hides generic #level-form, saves to shared preference store
        ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-shortlist')
        expect(lvl_view.locator('#cgu-shortlist-bridge')).to_be_visible()
        expect(lvl_view.locator('#level-form')).to_be_hidden()
        expect(lvl_view).not_to_contain_text('輸入後自動儲存')
        expect(lvl_view.locator('.path-level-tools')).to_contain_text('條件與推薦')
        expect(lvl_view.locator('.path-level-tools')).not_to_contain_text('文件庫')
        page.locator('#cgu-shortlist-pref1').select_option('林肯大學 Lincoln University')
        page.locator('#cgu-shortlist-pref2').select_option('韓國嘉泉大學 Gachon University')
        page.locator('#cgu-shortlist-save-btn').click()
        expect(page.locator('#cgu-shortlist-feedback')).to_contain_text('已保存')

        # 3. Document levels: hides disabled vault form; transcript vs study_plan in-page writer
        ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-doc-transcript')
        expect(lvl_view.locator('#cgu-doc-level-bridge')).to_be_visible()
        expect(lvl_view.locator('#level-form')).to_be_hidden()
        expect(lvl_view.locator('#cgu-study-plan-writer')).to_have_count(0)
        expect(lvl_view.locator('.path-level-tools')).to_contain_text('問國際處')
        expect(lvl_view.locator('.path-level-tools')).not_to_contain_text('文件庫')

        ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-doc-study_plan')
        expect(lvl_view.locator('#level-form')).to_be_hidden()
        expect(lvl_view.locator('#cgu-study-plan-writer')).to_be_visible()
        expect(lvl_view.locator('.path-level-tools')).to_contain_text('分段欄位輔助產出列印版')
        expect(lvl_view.locator('.path-level-tools')).not_to_contain_text('文件庫')
        draft_text = '赴外修課計畫：修習生物醫學工程英文授課課程並返國採認學分。'
        page.locator('#cgu-study-plan-draft-input').fill(draft_text)
        expect(page.locator('#cgu-study-plan-char-count')).to_contain_text(f'目前 {len(draft_text)} 字')
        page.locator('#cgu-study-plan-sync-btn').click()
        expect(page.locator('#cgu-study-plan-writer-feedback')).to_contain_text('已保存草稿並同步至「送交國際處」預檢清單')
        expect(page.locator('#cgu-doc-level-bridge')).to_contain_text('目前 1 / 6 項已備齊')
        expect(page.locator('#cgu-doc-level-bridge')).to_contain_text('cgu-study-plan.txt')

        # 4. Submit & Notice level (cgu-internal-result): no student checkoff button; syncs live OIA action
        ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-internal-submit')
        open_demo_tools(page)
        page.locator('#cgu-demo-fill-files').click()
        page.locator('#cgu-sim-submit-btn').click()
        expect(page.locator('#cgu-sim-submit-feedback')).to_contain_text('CGU-116-1-A')
        receipt_id = page.locator('#cgu-sim-app-records .cgu-submitted-card').first.get_attribute('data-receipt-id')
        assert receipt_id

        open_demo_tools(page)
        page.locator('#cgu-demo-oia-toggle').click()
        oia_page = page.locator('#cgu-oia-console-page')
        expect(oia_page).to_be_visible()
        oia_page.locator(f'[data-oia-reason-for="{receipt_id}"]').fill('請補含班級排名百分比成績單。')
        oia_page.locator(f'[data-oia-act="request_supplement"][data-receipt="{receipt_id}"]').click()
        expect(page.locator('#cgu-oia-feedback')).to_contain_text(receipt_id)
        page.locator('[data-cgu-back-student]').first.click()

        ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-internal-result')
        expect(lvl_view.locator('#level-form')).to_be_hidden()
        expect(lvl_view).not_to_contain_text('輸入後自動儲存')
        notice_panel = lvl_view.locator('#cgu-notice-level-panel')
        expect(notice_panel).to_be_visible()
        expect(notice_panel).to_contain_text(receipt_id)
        expect(notice_panel).to_contain_text('要求補件')
        expect(notice_panel).to_contain_text('請補含班級排名百分比成績單')
        assert errors == []
    finally:
        context.close()


def test_cgu_plan_dialog_round_sync_and_non_116_1_deadlines(browser, demo_url):
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    try:
        page = context.new_page()
        page.set_default_timeout(90000)
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))

        ready(page, demo_url, '#my-application')
        expect(page.locator('#path-message')).to_contain_text('我已有目標')
        page.locator('#path-message [data-path-new]').click()
        dialog = page.locator('#plan-dialog')
        expect(dialog).to_be_visible()
        dialog.locator('details.ap-academic-fields summary').click()

        # Default CGU choice prefers 2027 fall (116-1) rather than 115-2
        expect(page.locator('#create-round')).to_have_value('116-1（2027 秋季出國）')

        # Switching 115-2 -> 117-1 -> undecided updates #create-round cleanly (never 117 + 115-2)
        page.locator('#create-semesters input[value="spring:2027"]').check()
        expect(page.locator('#create-year')).to_have_value('115')
        expect(page.locator('#create-round')).to_have_value('115-2（2027 春季出國）')

        page.locator('#create-semesters input[value="fall:2028"]').check()
        expect(page.locator('#create-year')).to_have_value('117')
        expect(page.locator('#create-round')).to_have_value('117-1（2028 秋季出國）')
        assert '115-2' not in page.locator('#create-round').input_value()

        page.locator('#create-semesters input[value^="undecided:"]').check()
        assert '115-2' not in page.locator('#create-round').input_value()
        expect(page.locator('#create-round')).to_have_value('')

        # Create the 117-1 plan and verify zero 116-1 / 2026/12/21 leakage
        page.locator('#create-semesters input[value="fall:2028"]').check()
        page.locator('#create-target').select_option('林肯大學 Lincoln University')
        page.locator('#plan-form button[type=submit]').click()
        expect(dialog).to_be_hidden()

        expect(page.locator('#today-view')).to_be_visible()
        expect(page.locator('#plan-meta')).to_contain_text('117 學年度')
        expect(page.locator('#plan-meta')).to_contain_text('117-1')
        expect(page.locator('#plan-meta')).not_to_contain_text('115-2')

        deadline_panel = page.locator('#today-view .today-panel[aria-label="期限"]')
        expect(deadline_panel).to_contain_text('依國際處公告')
        expect(deadline_panel).to_contain_text('117-1')
        expect(deadline_panel).not_to_contain_text('116-1')
        expect(deadline_panel).not_to_contain_text('2026/12/21')

        plan_id = page.locator('#plan-select').input_value()
        ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-read-guide')
        expect(page.locator('#level-view .cgu-guide-summary')).to_contain_text('依國際處公告')
        expect(page.locator('#level-view')).not_to_contain_text('116-1')
        expect(page.locator('#level-view')).not_to_contain_text('2026/12/21')

        ready(page, demo_url, f'#my-application?plan={plan_id}&view=level&level=cgu-internal-submit')
        expect(page.locator('#level-view')).not_to_contain_text('116-1')
        expect(page.locator('#level-view')).not_to_contain_text('2026/12/21')
        expect(page.locator('.cgu-my-app-deadline-bar')).to_contain_text('依國際處公告')
        expect(page.locator('.cgu-my-app-deadline-bar')).not_to_contain_text('116-1')
        expect(page.locator('.cgu-my-app-deadline-bar')).not_to_contain_text('2026/12/21')
        assert errors == []
    finally:
        context.close()



