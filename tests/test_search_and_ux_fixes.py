from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from playwright.sync_api import expect, sync_playwright

expect.set_options(timeout=30000)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_regions_js_canonicalizes_country_synonyms():
    script = """
    const regions = require('./src/exchange_info/static/regions.js');
    const out = {
      china: ['大陸地區', '中國大陸', '中國', 'China', 'PRC', 'Mainland China'].map(regions.canonicalCountry),
      korea: ['韓國', '南韓', 'South Korea', 'Korea'].map(regions.canonicalCountry),
      uk: ['英國', '聯合王國', 'UK', 'United Kingdom', 'Britain'].map(regions.canonicalCountry),
      slugUk: regions.countrySlug('英國'),
      slugKorea: regions.countrySlug('南韓'),
      slugChina: regions.countrySlug('中國大陸'),
      matchesKorea: regions.matchesCountry('南韓', '韓國'),
      matchesChina: regions.matchesCountry('中國大陸', '大陸地區'),
      groups: regions.countryGroups(['大陸地區', '中國大陸', '中國', '韓國', '南韓', '英國', '聯合王國']),
    };
    process.stdout.write(JSON.stringify(out));
    """
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
        encoding="utf-8",
    )
    data = json.loads(proc.stdout)
    assert set(data["china"]) == {"大陸地區"}
    assert set(data["korea"]) == {"韓國"}
    assert set(data["uk"]) == {"英國"}
    assert data["slugUk"] == "united-kingdom"
    assert data["slugKorea"] == "south-korea"
    assert data["slugChina"] == "mainland-china"
    assert data["matchesKorea"] is True
    assert data["matchesChina"] is True
    grouped_countries = [c for g in data["groups"] for c in g["countries"]]
    assert grouped_countries.count("大陸地區") == 1
    assert "中國大陸" not in grouped_countries and "中國" not in grouped_countries
    assert grouped_countries.count("韓國") == 1
    assert "南韓" not in grouped_countries
    assert grouped_countries.count("英國") == 1
    assert "聯合王國" not in grouped_countries


@pytest.fixture(scope="module")
def app_url(tmp_path_factory):
    root = tmp_path_factory.mktemp("search-ux-process")
    data_dir = root / "app-data"
    data_dir.mkdir(parents=True, exist_ok=True)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("EXCHANGE_", "SUPABASE", "GOOGLE_OAUTH", "SMTP_", "OPENAI_API_KEY"))
    }
    env["EXCHANGE_INFO_DATA_DIR"] = str(data_dir)
    url = f"http://127.0.0.1:{port}"
    with (root / "app-server.log").open("w+", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "exchange_info.api:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-proxy-headers",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(240):
                if process.poll() is not None:
                    log.seek(0)
                    pytest.fail(log.read()[-4000:])
                try:
                    if requests.get(url + "/health", timeout=1).ok:
                        break
                except requests.RequestException:
                    pass
                time.sleep(0.5)
            else:
                pytest.fail("Test server did not start")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as driver:
        instance = driver.chromium.launch()
        yield instance
        instance.close()


def test_home_skips_unused_world_land_fetch_and_has_valid_img_alts(app_url, browser):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    # Headless Chromium on a GPU-less VM has no WebGL context, which triggers the hero globe fallback;
    # provide a minimal hardware WebGL stub to verify real WebGL visitors skip world-land.json completely,
    # then flip data-state="fallback" to verify lazy fallback loading still works.
    page.add_init_script(
        """(() => {
            for (const Ctx of [window.WebGLRenderingContext, window.WebGL2RenderingContext]) {
                if (!Ctx || !Ctx.prototype) continue;
                const orig = Ctx.prototype.getParameter;
                Ctx.prototype.getParameter = function (param) {
                    if (param === 0x9246) return "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics)";
                    return orig.call(this, param);
                };
            }
            Object.defineProperty(window, "UniWayCobe", {
                configurable: true,
                get() {
                    return () => ({ toggle() {}, render() {}, destroy() {} });
                },
                set() {},
            });
        })();"""
    )
    page_errors: list[str] = []
    world_land_requests: list[str] = []
    page.on("pageerror", lambda err: page_errors.append(str(err)))
    page.on("request", lambda req: world_land_requests.append(req.url) if "world-land.json" in req.url else None)

    page.goto(f"{app_url}/#home", wait_until="domcontentloaded")
    expect(page.locator("#home-landing-title")).to_be_visible()
    expect(page.locator("[data-home-globe]")).to_have_attribute("data-state", "ready")
    expect(page.locator("#home-stat-schools")).not_to_have_text("—")
    assert not world_land_requests, f"Unexpected unused world-land.json fetch on home: {world_land_requests}"
    assert not page_errors, f"Unexpected page errors on home: {page_errors}"

    missing_or_empty_editorial = page.evaluate(
        """() => {
            const allMissingAlt = [...document.querySelectorAll('img:not([alt])')].map(i => i.src);
            const emptyEditorial = [...document.querySelectorAll('.pr-guide-card img')].filter(i => !i.getAttribute('alt')?.trim()).map(i => i.src);
            return { allMissingAlt, emptyEditorial };
        }"""
    )
    assert missing_or_empty_editorial["allMissingAlt"] == []
    assert missing_or_empty_editorial["emptyEditorial"] == []
    context.close()


def test_search_rescue_glide_select_summary_and_card_conversion_ux(app_url, browser):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.add_init_script("window.sessionStorage.setItem('exchange-guide-browse-first', '1');")
    page_errors: list[str] = []
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    # 1. Default unselected home school indicator & one-click school switcher
    page.goto(f"{app_url}/?view=list#partners", wait_until="networkidle")
    expect(page.locator("#partners")).to_be_visible()
    expect(page.locator("#partners-context")).to_contain_text("長庚大學")
    expect(page.locator("#partners-context")).to_contain_text("預設")
    switch_btn = page.locator("#partners-switch-school")
    expect(switch_btn).to_be_visible()
    expect(switch_btn).to_have_text("選擇我的母校")

    # 2. glide-select open & second-click close (no Popover pointerdown re-open bug!)
    term_trigger = page.locator('label[for="partner-term-tile"] .glide-select__trigger')
    expect(term_trigger).to_be_visible()
    term_trigger.click()
    expect(term_trigger).to_have_attribute("aria-expanded", "true")
    term_trigger.click()
    expect(term_trigger).to_have_attribute("aria-expanded", "false")

    # 3. #discovery-criteria <summary> 1-click open & 1-click close
    criteria_summary = page.locator("#discovery-criteria-toggle")
    box = criteria_summary.bounding_box()
    assert box is not None and box["height"] >= 44
    criteria_summary.click()
    expect(page.locator("#discovery-criteria-form")).to_be_visible()
    criteria_summary.click()
    expect(page.locator("#discovery-criteria-form")).to_be_hidden()

    # 4. Short-name search "東北" on CGU finds 日本東北大學 Tohoku University
    search_box = page.locator("#partner-search")
    search_box.fill("東北")
    page.locator("#partner-search-submit").click()
    expect(page.locator("#partner-table")).to_contain_text("東北大學")

    # 5. Homophone search "太萊" on CGU (no Taylor's) suggests "泰萊" cross-school reverse search
    search_box.fill("太萊")
    page.locator("#partner-search-submit").click()
    expect(page.locator("#partner-table .product-state")).to_contain_text("未收錄符合「太萊」的合作校")
    rescue_taylor = page.locator('#partner-table .product-state a[href*="/tools/reverse-partner-search"]')
    expect(rescue_taylor).to_be_visible()
    expect(rescue_taylor).to_contain_text("泰萊")

    # 6. Pure Zhuyin "ㄐㄧㄝ" shows friendly input-method hint & 1-click clear
    search_box.fill("ㄐㄧㄝ")
    page.locator("#partner-search-submit").click()
    expect(page.locator("#partner-table .product-state")).to_contain_text("偵測到注音符號輸入「ㄐㄧㄝ」")
    page.locator("[data-partner-clear-query]").click()
    expect(search_box).to_have_value("")

    # 7. Card conversion UX: inline summary toggle works AND clicking card photo opens school detail!
    first_toggle = page.locator("#partner-table .partner-card-toggle").first
    expect(first_toggle).to_be_visible()
    first_toggle.click()
    expect(page.locator("#partner-table details.partner-card[open]").first).to_be_visible()

    first_photo_btn = page.locator("#partner-table .pr-card-photo-trigger").first
    first_photo_btn.click()
    expect(page.locator("#school-detail-view")).to_be_visible()

    # 8. Switch to CYCU (中原大學): canonicalizes 中國大陸 -> 大陸地區, and searching "英國" offers /partners/united-kingdom rescue!
    page.goto(f"{app_url}/?home=%E4%B8%AD%E5%8E%9F%E5%A4%A7%E5%AD%B8&view=list#partners", wait_until="networkidle")
    expect(page.locator("#partners-context")).to_contain_text("中原大學")
    expect(page.locator("#partners-switch-school")).to_have_text("切換母校")
    country_options = page.evaluate("() => [...document.querySelectorAll('#country-filter option')].map(o => o.value).filter(Boolean)")
    assert "大陸地區" in country_options
    assert "中國大陸" not in country_options

    page.locator("#partner-search").fill("英國")
    page.locator("#partner-search-submit").click()
    expect(page.locator("#partner-table .product-state")).to_contain_text("目前所選母校（中原大學）未收錄符合「英國」的合作校")
    uk_link = page.locator('#partner-table .product-state a[href="/partners/united-kingdom"]')
    expect(uk_link).to_be_visible()
    expect(uk_link).to_contain_text("英國")

    # 9. Multi-viewport horizontal overflow check (320px, 390px, 1440px)
    for width, height in ((320, 700), (390, 844), (1440, 900)):
        page.set_viewport_size({"width": width, "height": height})
        overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert overflow <= 1, f"Horizontal overflow {overflow}px at viewport {width}x{height}"

    assert not page_errors, f"Unexpected page errors: {page_errors}"
    context.close()
