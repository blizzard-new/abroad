from datetime import date
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

from exchange_info import indexnow as indexnow_mod
from exchange_info.seo import SeoSettings, create_seo_router

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "submit_indexnow.py"
_SPEC = spec_from_file_location("submit_indexnow", _SCRIPT)
assert _SPEC and _SPEC.loader
submit_indexnow = module_from_spec(_SPEC)
_SPEC.loader.exec_module(submit_indexnow)

_EXAMPLE_KEY = "test-indexnow-key"
_PAGE = "https://app.uniway-tw.com/guides/exchange-budget"

_SAMPLE_SITEMAP_INDEX = """<?xml version="1.0" encoding="utf-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://app.uniway-tw.com/sitemaps/pages.xml</loc><lastmod>2026-12-30</lastmod></sitemap>
  <sitemap><loc>https://app.uniway-tw.com/sitemaps/partners.xml</loc><lastmod>2026-12-17</lastmod></sitemap>
</sitemapindex>
""".encode("utf-8")

_SAMPLE_PAGES_XML = """<?xml version="1.0" encoding="utf-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://app.uniway-tw.com/</loc><lastmod>2026-12-13</lastmod></url>
  <url><loc>https://app.uniway-tw.com/guides</loc><lastmod>2026-12-30</lastmod></url>
  <url><loc>https://app.uniway-tw.com/tools</loc><lastmod>2026-12-09</lastmod></url>
  <url><loc>https://app.uniway-tw.com/guides/ndhu-exchange-application-pioneer-grants</loc><lastmod>2026-12-30</lastmod></url>
  <url><loc>https://app.uniway-tw.com/guides/charles-university-exchange-courses-visa-budget</loc><lastmod>2026-12-29</lastmod></url>
  <url><loc>https://app.uniway-tw.com/guides/old-guide-outside-window</loc><lastmod>2026-11-15</lastmod></url>
  <url><loc>https://evil.example/phishing</loc><lastmod>2026-12-30</lastmod></url>
</urlset>
""".encode("utf-8")

_SAMPLE_PARTNERS_XML = """<?xml version="1.0" encoding="utf-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://app.uniway-tw.com/partners/japan/waseda-university</loc><lastmod>2026-12-28</lastmod></url>
  <url><loc>https://app.uniway-tw.com/partners/germany/technical-university-of-munich</loc><lastmod>2026-10-21</lastmod></url>
</urlset>
""".encode("utf-8")


@pytest.mark.parametrize("key,indexable,status", [
    (_EXAMPLE_KEY, "true", 200),
    (_EXAMPLE_KEY, "false", 404),
    ("", "true", 404),
    ("invalid/key", "true", 404),
])
def test_verification_file_only_enabled_for_valid_key_on_indexable_site(key, indexable, status):
    settings = SeoSettings.from_environment({"INDEXNOW_KEY": key, "EXCHANGE_SEO_INDEXABLE": indexable})
    app = FastAPI()
    app.include_router(create_seo_router(settings, lambda university: ([], None)))
    with TestClient(app) as client:
        response = client.get(f"/{_EXAMPLE_KEY}.txt")
        assert response.status_code == status
        assert client.head(f"/{_EXAMPLE_KEY}.txt").status_code == status
        assert client.get("/other-key.txt").status_code == 404
        if status == 200:
            assert response.text == _EXAMPLE_KEY
            assert response.headers["content-type"].startswith("text/plain")


def test_push_tool_skips_unset_and_previews_until_explicit_submit(monkeypatch, capsys):
    sent = []

    def post(*args, **kwargs):
        sent.append((args, kwargs))
        return SimpleNamespace(status_code=202)

    monkeypatch.setattr(submit_indexnow.requests, "post", post)
    monkeypatch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
    monkeypatch.delenv("INDEXNOW_KEY", raising=False)
    assert submit_indexnow.main(["--submit", _PAGE]) == 0
    monkeypatch.setenv("INDEXNOW_KEY", _EXAMPLE_KEY)
    assert submit_indexnow.main([_PAGE]) == 0
    assert sent == []
    with pytest.raises(SystemExit, match="2"):
        submit_indexnow.main(["--submit", "https://other.example/guides/exchange-budget"])
    assert sent == []
    assert submit_indexnow.main(["--submit", _PAGE]) == 0
    [(args, kwargs)] = sent
    assert args == (submit_indexnow.INDEXNOW_ENDPOINT,)
    assert kwargs["json"]["urlList"] == [_PAGE]
    assert kwargs["json"]["keyLocation"] == f"https://app.uniway-tw.com/{_EXAMPLE_KEY}.txt"
    assert kwargs["allow_redirects"] is False
    assert _EXAMPLE_KEY not in capsys.readouterr().out


def test_sitemap_batch_collects_core_plus_recent_urls_rewrites_loopback_and_respects_dry_run(monkeypatch, capsys):
    fetched = []
    sent = []

    routes = {
        "http://127.0.0.1:8000/sitemap.xml": _SAMPLE_SITEMAP_INDEX,
        "http://127.0.0.1:8000/sitemaps/pages.xml": _SAMPLE_PAGES_XML,
        "http://127.0.0.1:8000/sitemaps/partners.xml": _SAMPLE_PARTNERS_XML,
    }

    def fake_get(url, **kwargs):
        fetched.append(url)
        assert kwargs.get("allow_redirects") is False
        assert url in routes, f"Unexpected sitemap GET: {url}"
        return SimpleNamespace(status_code=200, content=routes[url])

    def fake_post(*args, **kwargs):
        sent.append((args, kwargs))
        return SimpleNamespace(status_code=200)

    monkeypatch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
    monkeypatch.setenv("INDEXNOW_KEY", _EXAMPLE_KEY)
    fake_http = SimpleNamespace(get=fake_get, post=fake_post)

    # --dry-run overrides even when --submit is passed
    rc = indexnow_mod.main(
        ["--from-sitemap", "http://127.0.0.1:8000/sitemap.xml", "--recent-days", "7", "--submit", "--dry-run"],
        requests_module=fake_http,
        today=date(2026, 12, 30),
    )
    assert rc == 0
    assert sent == []
    assert fetched == [
        "http://127.0.0.1:8000/sitemap.xml",
        "http://127.0.0.1:8000/sitemaps/pages.xml",
        "http://127.0.0.1:8000/sitemaps/partners.xml",
    ]
    preview_out = capsys.readouterr().out
    assert "IndexNow preview: 6 URLs" in preview_out
    assert _EXAMPLE_KEY not in preview_out

    # Real batch submission splits cleanly according to --batch-size
    rc = indexnow_mod.main(
        [
            "--from-sitemap", "http://127.0.0.1:8000/sitemap.xml",
            "--recent-days", "7",
            "--batch-size", "4",
            "--submit",
        ],
        requests_module=fake_http,
        today=date(2026, 12, 30),
    )
    assert rc == 0
    assert len(sent) == 2
    expected_urls = [
        "https://app.uniway-tw.com/",
        "https://app.uniway-tw.com/guides",
        "https://app.uniway-tw.com/tools",
        "https://app.uniway-tw.com/guides/ndhu-exchange-application-pioneer-grants",
        "https://app.uniway-tw.com/guides/charles-university-exchange-courses-visa-budget",
        "https://app.uniway-tw.com/partners/japan/waseda-university",
    ]
    assert sent[0][1]["json"]["urlList"] == expected_urls[:4]
    assert sent[1][1]["json"]["urlList"] == expected_urls[4:]
    for args, kwargs in sent:
        assert args == (indexnow_mod.INDEXNOW_ENDPOINT,)
        assert kwargs["json"]["host"] == "app.uniway-tw.com"
        assert kwargs["json"]["key"] == _EXAMPLE_KEY
        assert kwargs["json"]["keyLocation"] == f"https://app.uniway-tw.com/{_EXAMPLE_KEY}.txt"
        assert kwargs["allow_redirects"] is False
    out = capsys.readouterr().out
    assert "6 URLs in 2 batch(es)" in out
    assert _EXAMPLE_KEY not in out


def test_sitemap_batch_skips_safely_when_key_is_unset_without_touching_network(monkeypatch, capsys):
    def fail_if_called(*_a, **_kw):
        pytest.fail("HTTP must not be called when INDEXNOW_KEY is unset")

    monkeypatch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
    monkeypatch.delenv("INDEXNOW_KEY", raising=False)
    fake_http = SimpleNamespace(get=fail_if_called, post=fail_if_called)

    rc = indexnow_mod.main(
        ["--from-sitemap", "http://127.0.0.1:8000/sitemap.xml", "--recent-days", "7", "--submit", "--soft-fail"],
        requests_module=fake_http,
    )
    assert rc == 0
    assert "INDEXNOW_KEY is unset" in capsys.readouterr().out


def test_api_errors_timeouts_and_sitemap_failures_never_crash_in_soft_fail_or_leak_key(monkeypatch, capsys):
    secret_key = "super-secret-indexnow-key-999"
    monkeypatch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
    monkeypatch.setenv("INDEXNOW_KEY", secret_key)

    # 1. Network timeout
    def timeout_post(*_a, **_kw):
        raise requests.Timeout(f"timeout while using {secret_key}")

    fake_timeout = SimpleNamespace(get=lambda *_a, **_kw: None, post=timeout_post)
    assert indexnow_mod.main(["--submit", _PAGE], requests_module=fake_timeout) == 1
    out1 = capsys.readouterr().out
    assert secret_key not in out1

    assert indexnow_mod.main(["--submit", "--soft-fail", _PAGE], requests_module=fake_timeout) == 0
    out2 = capsys.readouterr().out
    assert secret_key not in out2

    # 2. HTTP 429 / 500 rejection
    fake_err = SimpleNamespace(get=lambda *_a, **_kw: None, post=lambda *_a, **_kw: SimpleNamespace(status_code=503))
    assert indexnow_mod.main(["--submit", _PAGE], requests_module=fake_err) == 1
    assert indexnow_mod.main(["--submit", "--soft-fail", _PAGE], requests_module=fake_err) == 0
    assert secret_key not in capsys.readouterr().out

    # 3. Cross-origin sitemap rejected and --soft-fail exits 0 without leaking key
    rc = indexnow_mod.main(
        ["--from-sitemap", "https://evil.example/sitemap.xml", "--submit", "--soft-fail"],
        requests_module=fake_err,
    )
    assert rc == 0
    out3 = capsys.readouterr().out
    assert "failed to read sitemap" in out3
    assert secret_key not in out3

    # 4. Non-indexable environment skips cleanly under --soft-fail
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "false")
    assert indexnow_mod.main(["--submit", "--soft-fail", _PAGE], requests_module=fake_err) == 0
    assert secret_key not in capsys.readouterr().out


def test_local_sitemap_file_and_no_include_core_flag(tmp_path, monkeypatch):
    xml_file = tmp_path / "pages.xml"
    xml_file.write_bytes(_SAMPLE_PAGES_XML)
    sent = []

    monkeypatch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
    monkeypatch.setenv("INDEXNOW_KEY", _EXAMPLE_KEY)

    fake_http = SimpleNamespace(
        get=lambda *_a, **_kw: pytest.fail("Should read local file directly"),
        post=lambda *a, **kw: (sent.append((a, kw)), SimpleNamespace(status_code=202))[1],
    )
    rc = indexnow_mod.main(
        ["--from-sitemap", str(xml_file), "--recent-days", "3", "--no-include-core", "--submit"],
        requests_module=fake_http,
        today=date(2026, 12, 30),
    )
    assert rc == 0
    assert sent[0][1]["json"]["urlList"] == [
        "https://app.uniway-tw.com/guides",
        "https://app.uniway-tw.com/guides/ndhu-exchange-application-pioneer-grants",
        "https://app.uniway-tw.com/guides/charles-university-exchange-courses-visa-budget",
    ]


def test_update_ps1_invokes_non_blocking_indexnow_after_verify_without_reading_secrets():
    script_path = _ROOT / "deploy" / "selfhost" / "scripts" / "update.ps1"
    raw = script_path.read_bytes()
    assert all(b < 128 for b in raw), "update.ps1 must stay plain ASCII for Windows PowerShell 5.1"
    text = raw.decode("ascii")
    assert "[switch]$SkipIndexNow" in text
    assert text.index('verify.ps1"') < text.index("exchange_info.indexnow")
    assert "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }" in text
    assert "--from-sitemap http://127.0.0.1:8000/sitemap.xml" in text
    assert "--soft-fail" in text
    # Must never read host .env directly or print INDEXNOW_KEY in update.ps1
    assert "Read-EnvFile" not in text
    assert "INDEXNOW_KEY" not in text
