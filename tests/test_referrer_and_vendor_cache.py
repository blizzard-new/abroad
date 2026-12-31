"""Tests for differentiated Referrer-Policy (public HTML vs sensitive routes) and SemVer vendor caching."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from exchange_info.api import AUTH_COOKIE_NAME, _static_cache_control, create_app
from exchange_info.cgu_catalogue import CguCatalogue


@pytest.fixture(scope="module")
def indexable_client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", "https://app.uniway-tw.com")
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("referrer-vendor-cache"))
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def test_public_indexable_html_pages_emit_strict_origin_when_cross_origin(indexable_client):
    public_paths = (
        "/",
        "/guides",
        "/guides/exchange-budget",
        "/schools",
        "/schools/ntu",
        "/partners",
        "/partners/belgium",
        "/partners/japan/waseda-university",
        "/destinations",
        "/destinations/japan",
        "/tools",
        "/tools/gpa-converter",
        "/data",
        "/data/deadlines",
        "/editorial-policy",
        "/privacy",
        "/terms",
    )
    for path in public_paths:
        resp = indexable_client.get(path)
        assert resp.status_code == 200, path
        assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin", (
            f"{path}: expected strict-origin-when-cross-origin, got {resp.headers.get('referrer-policy')!r}"
        )
        if path not in {"/privacy", "/terms"}:
            head_resp = indexable_client.head(path)
            assert head_resp.status_code == 200, f"HEAD {path}"
            assert head_resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"


def test_sensitive_routes_params_auth_non_html_and_preview_keep_no_referrer(
    indexable_client, tmp_path, monkeypatch
):
    # API, auth, account, health, docs, static assets, XML/text feeds, JSON sub-routes, and 404s stay no-referrer.
    for path in (
        "/api/public/stats/overview",
        "/api/public/openapi.json",
        "/auth/session",
        "/auth/me",
        "/account/workspace",
        "/health",
        "/docs",
        "/openapi.json",
        "/static/app.js",
        "/static/index.html",
        "/static/vendor/lucide/0.468.0/lucide.min.js",
        "/robots.txt",
        "/llms.txt",
        "/sitemaps/pages.xml",
        "/partners/japan/waseda-university/home-selection?home=ntu",
        "/guides/does-not-exist",
    ):
        resp = indexable_client.get(path)
        assert resp.headers.get("referrer-policy") == "no-referrer", (
            f"{path}: expected no-referrer, got {resp.headers.get('referrer-policy')!r}"
        )

    # Sensitive query params (OAuth / magic link / reset / tokens) force no-referrer even on public HTML paths.
    for sensitive_query in (
        "/?code=oauth-auth-code",
        "/?token=verify-secret",
        "/?state=csrf-state-123",
        "/guides/exchange-budget?token=abc",
        "/tools/gpa-converter?access_token=xyz",
    ):
        resp = indexable_client.get(sensitive_query)
        assert resp.status_code == 200, sensitive_query
        assert resp.headers.get("referrer-policy") == "no-referrer", sensitive_query

    # Authenticated visitors (session cookie or Authorization header) keep strict no-referrer.
    for path in ("/", "/guides/exchange-budget", "/schools/ntu"):
        cookie_resp = indexable_client.get(path, headers={"Cookie": f"{AUTH_COOKIE_NAME}=test-session"})
        assert cookie_resp.headers.get("referrer-policy") == "no-referrer", f"cookie {path}"
        bearer_resp = indexable_client.get(path, headers={"Authorization": "Bearer fake-token"})
        assert bearer_resp.headers.get("referrer-policy") == "no-referrer", f"bearer {path}"

    # Non-indexable preview / dev deployments stay fail-closed no-referrer on all routes.
    monkeypatch.setenv("EXCHANGE_SEO_INDEXABLE", "false")
    monkeypatch.setenv("EXCHANGE_ENVIRONMENT", "development")
    original_view = CguCatalogue.view
    monkeypatch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
    with TestClient(create_app(tmp_path / "preview-referrer")) as preview:
        for path in ("/", "/guides/exchange-budget", "/schools/ntu"):
            r = preview.get(path)
            assert r.status_code == 200
            assert r.headers.get("referrer-policy") == "no-referrer"


def test_semver_versioned_vendor_assets_are_immutably_cached_while_unversioned_files_stay_no_cache(
    indexable_client,
):
    versioned_vendor_paths = (
        "/static/vendor/lucide/0.468.0/lucide.min.js",
        "/static/vendor/cobe/0.6.4/cobe.min.js",
        "/static/vendor/maplibre/5.24.0/maplibre-gl-csp.js",
        "/static/vendor/maplibre/5.24.0/maplibre-gl.css",
        "/static/vendor/web-vitals/4.2.4/web-vitals.js",
        "/static/vendor/morphicons/1.7.0/dist/index.js",
    )
    for path in versioned_vendor_paths:
        resp = indexable_client.get(path)
        assert resp.status_code == 200, path
        assert resp.headers.get("cache-control") == "public, max-age=31536000, immutable", (
            f"{path}: unexpected cache-control={resp.headers.get('cache-control')!r}"
        )

    # Unversioned vendor manifest and unversioned first-party scripts/styles remain no-cache.
    for unversioned_path in (
        "/static/vendor/manifest.json",
        "/static/app.js",
        "/static/product-v2.css",
    ):
        resp = indexable_client.get(unversioned_path)
        assert resp.status_code == 200, unversioned_path
        assert resp.headers.get("cache-control") == "no-cache", unversioned_path

    # ?v= versioned first-party script keeps 1-day public cache; 404 vendor path gets no max-age.
    assert (
        indexable_client.get("/static/app.js", params={"v": "20261231-test-1"}).headers.get("cache-control")
        == "public, max-age=86400"
    )
    missing = indexable_client.get("/static/vendor/lucide/0.468.0/does-not-exist.js")
    assert missing.status_code == 404
    assert "max-age" not in missing.headers.get("cache-control", "")

    # Direct unit checks on _static_cache_control helper including traversal guard.
    assert _static_cache_control("/static/vendor/lucide/0.468.0/lucide.min.js", False) == "public, max-age=31536000, immutable"
    assert _static_cache_control("/static/vendor/pkg/v2.1.0-beta.1/bundle.js", False) == "public, max-age=31536000, immutable"
    assert _static_cache_control("/static/vendor/manifest.json", False) == "no-cache"
    assert _static_cache_control("/static/vendor/lucide/0.468.0/../../app.js", False) == "no-cache"
