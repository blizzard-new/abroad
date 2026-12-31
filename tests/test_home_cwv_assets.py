"""Regression tests for PR B: Homepage Core Web Vitals (CSS/JS bundling, lazy loading, CSP, INP & images)."""
from __future__ import annotations

import glob
import importlib.util
import re
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = REPO_ROOT / "src" / "exchange_info" / "static"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("home-cwv-assets"))
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def test_home_css_and_js_bundles_are_in_sync_with_sources() -> None:
    spec = importlib.util.spec_from_file_location("build_home_bundles", REPO_ROOT / "scripts" / "build_home_bundles.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    hashes = module.build_bundles(check_only=True)
    assert len(hashes) >= 11


def test_homepage_css_bundle_cap_cascade_anchors_and_no_import_waterfall(client: TestClient) -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")

    stylesheets = soup.find_all("link", rel=lambda v: v and "stylesheet" in v)
    assert len(stylesheets) <= 4, f"Expected <=4 render-blocking CSS links on /, got {len(stylesheets)}"
    ids = [link.get("id") for link in stylesheets]
    assert ids == ["uniway-css-base", "uniway-css-core", "uniway-css-tail", "uniway-css-nav"]

    # Every render-blocking stylesheet loads cleanly with zero @import waterfalls.
    for link in stylesheets:
        href = link["href"]
        asset = client.get(href)
        assert asset.status_code == 200, href
        assert "@import" not in asset.text, f"Blocking @import left in {href}"

    # brand-tokens inlined, mobile-reading guarded by @media (max-width: 700px), suitcase deduplicated,
    # and CSS pseudo-classes like :not(...) preserved without injecting invalid whitespace.
    base_css = client.get(stylesheets[0]["href"]).text
    core_css = client.get(stylesheets[1]["href"]).text
    assert "suitcase.webp?v=20261007-solid-1" not in base_css
    assert ":not (" not in base_css and ":not (" not in core_css
    assert ".skip-link:not(:focus)" in base_css
    assert "--uw-page:" in core_css
    assert "@media (max-width:700px)" in core_css or "@media (max-width: 700px)" in core_css

    # Deferred CSS bundles declared via CSP-safe <meta> tags all resolve with HTTP 200.
    for meta_name in ("uniway-css-views-1", "uniway-css-views-2", "uniway-css-views-3", "uniway-css-fonts"):
        meta = soup.find("meta", attrs={"name": meta_name})
        assert meta is not None and meta.get("content", "").startswith("/static/"), f"Missing {meta_name}"
        asset = client.get(meta["content"])
        assert asset.status_code == 200, meta["content"]


def test_homepage_zero_blocking_scripts_lazy_js_metas_and_strict_csp(client: TestClient) -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    csp = resp.headers.get("content-security-policy", "")
    assert "script-src 'self'" in csp
    assert "script-src-attr 'none'" in csp

    soup = BeautifulSoup(resp.text, "html.parser")
    scripts = soup.find_all("script")
    exec_scripts = [s for s in scripts if s.get("type") != "application/ld+json"]
    assert 1 <= len(exec_scripts) <= 5, f"Expected <=5 initial scripts on /, got {len(exec_scripts)}"

    for script in exec_scripts:
        src = script.get("src")
        assert src and src.startswith("/static/"), f"Disallowed inline or external script: {script}"
        assert script.has_attr("defer"), f"Parser-blocking script without defer: {src}"
        assert client.get(src).status_code == 200, src

    # Zero inline event handler attributes (strict script-src-attr 'none' compliance).
    inline_handler_re = re.compile(r"\son[a-z]+\s*=", re.I)
    for tag in soup.find_all(True):
        for attr in tag.attrs:
            assert not attr.lower().startswith("on"), f"Inline event handler attribute {attr} on <{tag.name}>"
    assert not inline_handler_re.search(resp.text)

    # Secondary-view / modal / decorative JS scripts are lazy-loaded via <meta> descriptors.
    for meta_name in (
        "uniway-lazy-js-picker",
        "uniway-lazy-js-views",
        "uniway-lazy-js-aerie",
        "uniway-lazy-js-motion",
        "uniway-lazy-js-cobe",
    ):
        meta = soup.find("meta", attrs={"name": meta_name})
        assert meta is not None and meta.get("content", "").startswith("/static/"), f"Missing {meta_name}"
        assert client.get(meta["content"]).status_code == 200, meta["content"]


def test_homepage_images_have_dimensions_fetchpriority_and_below_fold_lazy_loading(client: TestClient) -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")

    all_imgs = soup.find_all("img")
    assert len(all_imgs) >= 10
    for img in all_imgs:
        assert img.get("width") and img.get("height"), f"Missing explicit dimensions on {img}"
        assert img.get("decoding") == "async", f"Missing decoding=async on {img}"

    # Above-the-fold hero mascots prioritize LCP.
    splash_mascot = soup.select_one("#boot-splash img.uw-mascot-picture")
    hero_mascot = soup.select_one("#home-landing .pr-collage img.uw-mascot-picture")
    assert splash_mascot is not None and splash_mascot.get("fetchpriority") == "high"
    assert hero_mascot is not None and hero_mascot.get("fetchpriority") == "high"
    assert not hero_mascot.has_attr("loading")

    # All 7 editorial WebP images (4 in #nav-guides + 3 in .pr-guide-cards) are lazy + low priority.
    editorial_imgs = [img for img in all_imgs if "/assets/editorial/" in img.get("src", "")]
    assert len(editorial_imgs) == 7, f"Expected 7 editorial images on /, found {len(editorial_imgs)}"
    for img in editorial_imgs:
        assert img.get("loading") == "lazy", f"Editorial image missing loading=lazy: {img}"
        assert img.get("decoding") == "async", f"Editorial image missing decoding=async: {img}"
        assert img.get("fetchpriority") == "low", f"Editorial image missing fetchpriority=low: {img}"

    # Below-the-fold school mini-rows use lazy <img> instead of eager background-image.
    home_js = (STATIC_DIR / "platform-home.js").read_text(encoding="utf-8")
    assert 'loading="lazy" decoding="async" fetchpriority="low"' in home_js
    assert "background-image:url(" not in home_js


def test_inp_ime_and_array_defensive_safeguards_present() -> None:
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    select_js = (STATIC_DIR / "application-path-select.js").read_text(encoding="utf-8")
    home_js = (STATIC_DIR / "platform-home.js").read_text(encoding="utf-8")

    # Main-thread yielding & chunked icon hydration in app.js
    assert "function yieldToMain()" in app_js
    assert "function flushDeferredIcons()" in app_js
    assert 'initIcons($("#partner-table"))' in app_js

    # IME composition guards on search inputs
    assert app_js.count("compositionstart") >= 3
    assert app_js.count("compositionend") >= 3

    # Array.isArray defensive guards
    assert "Array.isArray(state.supportedUniversities)" in home_js
    assert "Array.isArray(state.dashboard?.partner_universities)" in home_js
    assert "Array.isArray(state.dashboard?.partner_universities)" in app_js

    # Paint-first yield in glide-select pick() + chunked hidden <select> enhancement
    assert "this._pendingDispatchTimer=setTimeout(" in select_js
    assert "flushDeferred" in select_js


def test_pyproject_package_data_includes_static_bundles_and_all_referenced_assets(client: TestClient) -> None:
    """Guard against container/wheel 404s (e.g. static/bundles/app.js) caused by missing setuptools package-data globs."""
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = pyproject["tool"]["setuptools"]["package-data"]["exchange_info"]
    pkg_dir = REPO_ROOT / "src" / "exchange_info"

    # Mirror setuptools.command.build_py.find_data_files(): glob(..., recursive=True) relative to package dir.
    packaged: set[str] = set()
    for pattern in patterns:
        for hit in glob.glob(str(pkg_dir / pattern), recursive=True):
            hit_path = Path(hit)
            if hit_path.is_file():
                packaged.add(hit_path.relative_to(pkg_dir).as_posix())

    assert "static/bundles/app.js" in packaged, "pyproject.toml package-data must package static/bundles/app.js"

    # Every file under src/exchange_info/static/ (all subdirectories included) must be covered.
    all_static_files = {
        p.relative_to(pkg_dir).as_posix()
        for p in STATIC_DIR.rglob("*")
        if p.is_file()
    }
    missing_static = sorted(all_static_files - packaged)
    assert not missing_static, f"Static files missing from pyproject.toml package-data: {missing_static[:10]}"

    # Every /static/... asset referenced by / and standalone public SEO pages must be packaged.
    referenced: set[str] = set()
    for route in (
        "/",
        "/tools/ects-credit-converter",
        "/data/taiwan-exchange-overview",
        "/guides/exchange-application",
        "/schools/ntu",
        "/destinations/japan",
    ):
        resp = client.get(route)
        assert resp.status_code == 200, route
        soup = BeautifulSoup(resp.text, "html.parser")
        candidates: list[str] = []
        for tag in soup.find_all(["link", "script", "img"]):
            for attr in ("href", "src"):
                val = tag.get(attr)
                if isinstance(val, str):
                    candidates.append(val)
        for meta in soup.find_all("meta"):
            name = (meta.get("name") or "").lower()
            content = meta.get("content") or ""
            if name.startswith("uniway-") and content.startswith("/static/"):
                candidates.append(content)
        for raw in candidates:
            path = urlsplit(raw).path
            if path.startswith("/static/"):
                referenced.add(path.lstrip("/"))

    # Dynamic virtual routes served by FastAPI from memory rather than static files on disk.
    dynamic_static_routes = frozenset({"static/app-shell-panels.html"})
    for dyn in dynamic_static_routes:
        assert client.get(f"/{dyn}").status_code == 200, dyn

    assert "static/bundles/app.js" in referenced, "Homepage must reference /static/bundles/app.js"
    assert "static/public-page-telemetry.js" in referenced, "Public SEO pages must reference /static/public-page-telemetry.js"
    missing_refs = sorted((referenced - dynamic_static_routes) - packaged)
    assert not missing_refs, f"Referenced /static assets missing from pyproject.toml package-data: {missing_refs}"
