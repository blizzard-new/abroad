"""The same destination must open under its own home school on both layouts."""
import json
from urllib.parse import quote

from playwright.sync_api import expect
import pytest

from exchange_info.school_bundle import BUNDLES


def open_destination(page, live_server, width, home, partner):
    page.set_viewport_size({"width": width, "height": 920})
    page.emulate_media(reduced_motion="reduce")
    page.add_init_script(
        "localStorage.setItem('exchange-guide-home-school'," + json.dumps(home) + ");"
        "sessionStorage.setItem('exchange-guide-browse-first', '1');"
    )
    page.goto(live_server.base_url + "/?school=" + quote(home)
              + "#school=" + quote(partner.school_name), wait_until="domcontentloaded")
    overview = page.locator("#detail-overview")
    expect(overview).to_be_visible(timeout=60000)
    return overview


@pytest.mark.parametrize("width", [390, 1366])
@pytest.mark.parametrize("key", ["ntus", "ntsu", "nhu", "stust", "hk", "tut", "ksu", "cgust", "fy"])
def test_public_school_destination(page, live_server, key, width):
    bundle = BUNDLES[key]
    home = bundle.home.school_name
    partner = next((x for x in bundle.partners() if x.reference_data["safety_level"] == "4"),
                   bundle.partners()[0])
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    overview = open_destination(page, live_server, width, home, partner)
    expect(overview).to_contain_text(partner.application_info)
    assert page.evaluate("activeHomeSchool()") == home
    links = overview.locator(".detail-source-links a").evaluate_all("(links) => links.map(a => a.getAttribute('href'))")
    assert partner.source_url in links
    assert partner.reference_data["safety_source_url"] in links
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#detail-tab-application").click()
    expect(page.locator("#detail-application")).to_contain_text("資格確認", timeout=20000)
    page.locator("#detail-tab-life").click()
    page.locator("#detail-life .life-official-guide > summary").click()
    guide = page.locator("#destination-official-content")
    expect(guide).to_contain_text(partner.reference_data["safety_note"], timeout=20000)
    if int(partner.reference_data["safety_level"]) >= 3:
        assert not guide.locator(".student-guide-arrival").count()
    page.locator("#detail-tab-prep").click()
    expect(page.locator("#prep-content")).to_contain_text(partner.reference_data["safety_note"], timeout=10000)
    if partner.reference_data["safety_level"] == "4":
        expect(page.locator("#prep-content")).to_contain_text("替代方案")
        assert not page.locator("#prep-content .tips-topic").count()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors


@pytest.mark.parametrize("width", [390, 1366])
@pytest.mark.parametrize("key, name, housing, other_detail", [
    ("cgust", "VinUniversity", "領鑰匙後 1 天內", "residentiallife@vinuni.edu.vn"),
    ("tut", "Malaysian Institute of Art", "一年租約", "800 至 2,000 馬幣"),
    ("nhu", "卡米洛何賽賽拉大學", "兩至三週", "學生諮詢服務"),
    ("nhu", "LIUC", "Carlo Pomini", "120 ECTS"),
    ("ntus", "北京體育大學", "2017 年國際教育學院", "wsc@bsu.edu.cn"),
])
def test_housing_guide_shows_lease_and_check_in_terms(page, live_server, width, key, name, housing, other_detail):
    bundle = BUNDLES[key]
    partner = next(row for row in bundle.partners() if name in row.school_name)
    open_destination(page, live_server, width, bundle.home.school_name, partner)
    page.locator("#detail-tab-life").click()
    page.locator("#detail-life .life-official-guide > summary").click()
    guide = page.locator("#destination-official-content")
    expect(guide).to_contain_text(housing, timeout=20000)
    expect(guide).to_contain_text(other_detail)
    article = guide.locator(".student-guide-section-card").filter(has_text=housing)
    urls = article.locator("a").evaluate_all("(links) => links.map(a => a.getAttribute('href'))")
    assert partner.reference_data["housing_url"] in urls
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("width", [390, 1366])
def test_picker_finds_each_new_home_and_switches_to_the_right_one(page, live_server, width):
    from .conftest import enter_public_site

    page.set_viewport_size({"width": width, "height": 900})
    enter_public_site(page, live_server)
    page.locator("#school-switcher").click()
    search = page.get_by_role("searchbox", name="搜尋台灣的大學")
    expect(search).to_be_visible()
    expect(page.locator('#school-options [role="option"]')).to_have_count(80)
    for key, alias in (
        ("ntus", "台體大"), ("ntsu", "國體大"), ("nhu", "Nanhua"), ("stust", "南台科大"),
        ("hk", "弘光"), ("tut", "南應大"), ("ksu", "崑山"), ("fy", "輔英"), ("cgust", "長庚科大"),
    ):
        school = BUNDLES[key].home.school_name
        search.fill(alias)
        pick = page.locator(f'#school-options [data-home-school="{school}"]')
        expect(pick).to_be_visible()
    pick.click()
    expect(page.locator("#school-switcher-label")).to_have_text("長庚科技大學", timeout=20000)
    assert page.evaluate("activeHomeSchool()") == "長庚科技大學"
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")


@pytest.mark.parametrize("width", [390, 1366])
@pytest.mark.parametrize("key, name, fees", [
    ("nhu", "Middlesex", ["16,600 英鎊", "14,800 英鎊"]),
    ("cgust", "Queensland University of Technology", ["13,200 澳幣", "1,350 澳幣"]),
])
def test_distinct_programmes_show_their_own_fees_and_sources(page, live_server, width, key, name, fees):
    bundle = BUNDLES[key]
    partner = next(row for row in bundle.partners() if name in row.school_name)
    overview = open_destination(page, live_server, width, bundle.home.school_name, partner)
    cards = overview.locator(".program-option")
    expect(cards).to_have_count(2)
    for i, (option, fee) in enumerate(zip(partner.program_options, fees, strict=True)):
        card = cards.nth(i)
        expect(card).to_contain_text(fee)
        expect(card).not_to_contain_text(fees[1 - i])
        expect(card).to_contain_text("此方案名額待確認")
        expect(card).to_contain_text(option.application_deadline)
        expect(card.locator("a")).to_have_attribute("href", option.source_url)
        card.locator("summary").click()
        expect(card).to_contain_text(option.student_summary_zh.eligibility_points[0])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("width", [390, 1366])
def test_year_and_sequence_locate_reports_without_disclosing_filenames(page, live_server, width):
    bundle = BUNDLES["hk"]
    partner = next(row for row in bundle.partners() if "Troy University" in row.school_name)
    reports = [
        row for line in (bundle.directory / "student_experiences.jsonl").read_text(encoding="utf-8").splitlines()
        if (row := json.loads(line))["school_name"] == partner.school_name
    ]
    assert len(reports) == 14
    open_destination(page, live_server, width, bundle.home.school_name, partner)
    page.locator("#detail-tab-experiences").click()
    section = page.locator("#experience-content")
    expect(section).to_have_attribute("aria-busy", "false", timeout=30000)
    for row in reports:
        expect(section.get_by_role("button", name=row["title"], exact=True)).to_have_count(1)
    for row in reports[:2]:
        section.get_by_role("button", name=row["title"], exact=True).click()
        reader = page.locator("#discovery-reader")
        expect(reader).to_be_visible()
        expect(reader.locator(".discovery-reader-summary")).to_contain_text(row["summary"])
        original = reader.locator("[data-experience-original]")
        expect(original).to_contain_text("在校方清單找原文")
        expect(original).to_have_attribute("href", row["source_url"])
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        reader.locator("[data-close-reader]").click()
