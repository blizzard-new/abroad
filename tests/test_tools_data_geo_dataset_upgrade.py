"""Regression tests for 29-page SEO meta descriptions (115-155 chars), Google Dataset Search & WebApplication GEO JSON-LD."""
from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from exchange_info.api import create_app
from exchange_info.cgu_catalogue import CguCatalogue
from exchange_info.tools_and_data_core import (
    DATASET_TEMPORAL_COVERAGE,
    FORBIDDEN_TERMS,
    ORGANIZATION_SOCIAL_PROFILES,
    WAVE1_PATHS,
)

ORIGIN = "https://app.uniway-tw.com"
DATA_PATHS = tuple(p for p in WAVE1_PATHS if p.startswith("/data"))
TOOL_PATHS = tuple(p for p in WAVE1_PATHS if p.startswith("/tools"))


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("EXCHANGE_SEO_INDEXABLE", "true")
        patch.setenv("EXCHANGE_PUBLIC_BASE_URL", ORIGIN)
        original_view = CguCatalogue.view
        patch.setattr(CguCatalogue, "view", lambda self, **_: original_view(self, refresh=False))
        app = create_app(tmp_path_factory.mktemp("tools-data-geo-upgrade"))
        with TestClient(app, base_url="http://internal.invalid") as browser:
            yield browser


def _assert_complete_org(org: dict) -> None:
    assert org.get("@type") == "Organization"
    assert org.get("@id") == f"{ORIGIN}/#organization"
    assert org.get("name") == "UniWay"
    assert org.get("url") == f"{ORIGIN}/"
    logo = org.get("logo")
    assert isinstance(logo, dict) and logo.get("@type") == "ImageObject"
    assert logo.get("url") == f"{ORIGIN}/static/assets/brand/apple-touch-icon.png"
    assert set(ORGANIZATION_SOCIAL_PROFILES) <= set(org.get("sameAs") or [])


@pytest.mark.parametrize("path", WAVE1_PATHS)
def test_all_29_pages_have_115_to_155_meta_description_short_title_and_answer_capsule(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")

    title_text = (soup.title.string or "").strip()
    assert 15 <= len(title_text) <= 65, f"{path}: title len {len(title_text)} > 65"

    meta_desc = soup.select_one('meta[name="description"]')
    assert meta_desc is not None
    desc = (meta_desc.get("content") or "").strip()
    assert 115 <= len(desc) <= 155, f"{path}: meta description len {len(desc)} not in 115..155"
    assert "免登入" in desc, f"{path}: meta description missing 免登入"
    for forbidden in FORBIDDEN_TERMS:
        assert forbidden not in desc, f"{path}: forbidden term {forbidden!r} in meta description"

    capsule = soup.select_one("section.uw-tldr-bar[data-answer-capsule]")
    assert capsule is not None, f"{path}: missing top [data-answer-capsule]"
    conclusion = capsule.select_one("[data-core-conclusion]")
    assert conclusion is not None
    c_text = conclusion.get_text(strip=True)
    assert 40 <= len(c_text) <= 60, f"{path}: answer capsule conclusion len {len(c_text)} not in 40..60"


@pytest.mark.parametrize("path", DATA_PATHS)
def test_all_9_data_pages_meet_google_dataset_search_and_live_answer_capsule_standard(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")

    # Answer capsule on /data* pages includes concrete live numbers from the database
    c_text = soup.select_one("[data-answer-capsule] [data-core-conclusion]").get_text(strip=True)
    assert re.search(r"\d+", c_text), f"{path}: data answer capsule should contain live numeric facts: {c_text!r}"

    ld_nodes = [json.loads(n.string) for n in soup.select('script[type="application/ld+json"]')]
    ds = next((n for n in ld_nodes if n.get("@type") == "Dataset"), None)
    assert ds is not None, f"{path}: missing Dataset JSON-LD"

    assert ds.get("spatialCoverage") == {"@type": "Place", "name": "Taiwan"}
    assert ds.get("temporalCoverage") == DATASET_TEMPORAL_COVERAGE
    _assert_complete_org(ds["creator"])
    _assert_complete_org(ds["publisher"])

    dists = ds.get("distribution")
    assert isinstance(dists, list) and len(dists) >= 1, f"{path}: missing Dataset.distribution"
    for item in dists:
        assert item.get("@type") == "DataDownload"
        assert item.get("encodingFormat") == "application/json"
        curl = item.get("contentUrl", "")
        assert curl.startswith(f"{ORIGIN}/api/public/"), f"{path}: unexpected contentUrl {curl!r}"
        assert "home=" not in curl.lower()


def test_every_dataset_distribution_content_url_returns_http_200_valid_json_and_matches_openapi(client):
    openapi = client.get("/api/public/openapi.json")
    assert openapi.status_code == 200
    openapi_paths = set(openapi.json()["paths"].keys()) | {"/api/public/openapi.json"}

    seen_urls: set[str] = set()
    for path in DATA_PATHS:
        soup = BeautifulSoup(client.get(path).text, "html.parser")
        ds = next(
            json.loads(n.string)
            for n in soup.select('script[type="application/ld+json"]')
            if json.loads(n.string).get("@type") == "Dataset"
        )
        for item in ds["distribution"]:
            seen_urls.add(item["contentUrl"])

    assert len(seen_urls) >= 5
    for full_url in sorted(seen_urls):
        parsed = urlsplit(full_url)
        assert parsed.path in openapi_paths, f"contentUrl path {parsed.path} not declared in /api/public/openapi.json"
        rel = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        r = client.get(rel)
        assert r.status_code == 200, f"Dataset distribution {rel} returned {r.status_code}"
        assert "application/json" in r.headers.get("content-type", "")
        payload = r.json()
        assert isinstance(payload, dict) and len(payload) > 0


@pytest.mark.parametrize("path", TOOL_PATHS)
def test_all_20_tool_pages_have_complete_webapp_publisher_and_feature_list(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")

    ld_nodes = [json.loads(n.string) for n in soup.select('script[type="application/ld+json"]')]
    wa = next((n for n in ld_nodes if n.get("@type") == "WebApplication"), None)
    assert wa is not None, f"{path}: missing WebApplication JSON-LD"

    _assert_complete_org(wa["publisher"])
    features = wa.get("featureList")
    assert isinstance(features, list) and len(features) >= 3, f"{path}: missing WebApplication.featureList"
    for feat in features:
        assert isinstance(feat, str) and len(feat.strip()) >= 8
        for forbidden in FORBIDDEN_TERMS:
            assert forbidden not in feat, f"{path}: forbidden term {forbidden!r} in featureList"
