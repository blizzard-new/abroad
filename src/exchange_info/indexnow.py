"""IndexNow key validation and safe batch URL submission CLI.

Supports:
- Single or multiple explicit canonical HTTPS URLs.
- Automatic discovery from a sitemap index or urlset (--from-sitemap), selecting
  core public entry pages plus URLs modified within --recent-days (default: 7).
- Dry-run preview (--dry-run or omitting --submit) without contacting IndexNow.
- Deployment-safe --soft-fail mode: skips cleanly when INDEXNOW_KEY is unset and
  never fails a deployment or leaks key material on network/API errors.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
import os
import re
from typing import Any
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import requests

INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
INDEXNOW_API_MAX_URLS_PER_BATCH = 10_000
DEFAULT_MAX_URLS = 100
DEFAULT_BATCH_SIZE = 100
DEFAULT_RECENT_DAYS = 7
TAIPEI_TZ = ZoneInfo("Asia/Taipei")

CORE_ENTRY_PATHS: tuple[str, ...] = (
    "/",
    "/schools",
    "/partners",
    "/destinations",
    "/guides",
    "/tools",
    "/data",
)


def valid_indexnow_key(key: str) -> str | None:
    return key if re.fullmatch(r"[A-Za-z0-9-]{8,128}", key) else None


def _redact_secret(text: str, secret: str) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


def is_valid_public_url(url: str, public_origin: str) -> bool:
    if not url or any(c.isspace() or c in "\\?#" for c in url):
        return False
    origin = urlsplit(public_origin)
    try:
        target = urlsplit(url)
    except ValueError:
        return False
    return (
        target.scheme == "https"
        and target.hostname == origin.hostname
        and (target.port or 443) == (origin.port or 443)
        and not target.username
        and target.password is None
    )


def _is_loopback_host(hostname: str | None) -> bool:
    return (hostname or "").lower() in {"127.0.0.1", "localhost", "::1"}


def _is_allowed_sitemap_url(url: str, public_origin: str) -> bool:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.username or parsed.password is not None or not parsed.hostname:
        return False
    if parsed.scheme == "http" and _is_loopback_host(parsed.hostname):
        return True
    origin = urlsplit(public_origin)
    return (
        parsed.scheme == "https"
        and parsed.hostname == origin.hostname
        and (parsed.port or 443) == (origin.port or 443)
    )


def _rewrite_child_sitemap_url(child_loc: str, parent_source: str, public_origin: str) -> str:
    """When reading a sitemapindex over loopback (e.g. inside Docker), fetch child sitemaps over the same loopback."""
    parent = urlsplit(parent_source)
    if parent.scheme == "http" and _is_loopback_host(parent.hostname):
        child = urlsplit(child_loc)
        origin = urlsplit(public_origin)
        if child.hostname == origin.hostname and child.path.startswith("/"):
            netloc = f"{parent.hostname}:{parent.port}" if parent.port else parent.hostname
            return f"http://{netloc}{child.path}"
    return child_loc


def _parse_lastmod_date(value: str | None) -> date | None:
    raw = (value or "").strip()
    if not raw:
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", raw)
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(1))
    except ValueError:
        return None


def _read_sitemap_bytes(
    source: str,
    public_origin: str,
    *,
    http_get: Callable[..., Any],
    timeout: int = 15,
) -> bytes:
    if source.startswith(("http://", "https://")):
        if not _is_allowed_sitemap_url(source, public_origin):
            raise ValueError("Sitemap URL must use EXCHANGE_PUBLIC_BASE_URL (HTTPS) or local loopback HTTP.")
        resp = http_get(source, timeout=timeout, allow_redirects=False)
        status = getattr(resp, "status_code", 0)
        if status != 200:
            raise RuntimeError(f"Sitemap fetch returned HTTP {status}.")
        content = getattr(resp, "content", None)
        if isinstance(content, (bytes, bytearray)):
            return bytes(content)
        return str(getattr(resp, "text", "")).encode("utf-8")
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Sitemap file not found: {source}")
    return path.read_bytes()


def collect_urls_from_sitemap(
    source: str,
    public_origin: str,
    *,
    recent_days: int | None = DEFAULT_RECENT_DAYS,
    include_core: bool = True,
    max_urls: int = DEFAULT_MAX_URLS,
    today: date | None = None,
    http_get: Callable[..., Any] | None = None,
) -> list[str]:
    """Read a sitemap index or urlset and return prioritized canonical HTTPS URLs for IndexNow."""
    getter = http_get or requests.get
    cutoff = (
        (today or datetime.now(TAIPEI_TZ).date()) - timedelta(days=recent_days)
        if recent_days is not None and recent_days >= 0
        else None
    )

    discovered: dict[str, date | None] = {}
    visited_sources: set[str] = set()

    def _visit(current: str, depth: int) -> None:
        if depth > 2 or current in visited_sources:
            return
        visited_sources.add(current)
        raw_bytes = _read_sitemap_bytes(current, public_origin, http_get=getter)
        root = ET.fromstring(raw_bytes)
        tag = root.tag.rsplit("}", 1)[-1].lower()
        if tag == "sitemapindex":
            for node in root.findall(".//{*}sitemap"):
                loc_el = node.find("{*}loc")
                if loc_el is None or not (loc_el.text or "").strip():
                    continue
                child_loc = loc_el.text.strip()
                fetch_target = _rewrite_child_sitemap_url(child_loc, current, public_origin)
                _visit(fetch_target, depth + 1)
        elif tag == "urlset":
            for node in root.findall(".//{*}url"):
                loc_el = node.find("{*}loc")
                if loc_el is None or not (loc_el.text or "").strip():
                    continue
                loc = loc_el.text.strip()
                if not is_valid_public_url(loc, public_origin):
                    continue
                mod_el = node.find("{*}lastmod")
                mod_date = _parse_lastmod_date(mod_el.text if mod_el is not None else None)
                prev = discovered.get(loc)
                if loc not in discovered or (mod_date is not None and (prev is None or mod_date > prev)):
                    discovered[loc] = mod_date
        else:
            raise ValueError(f"Unsupported sitemap XML root element: {tag}")

    _visit(source, 0)

    core_urls = [public_origin.rstrip("/") + path for path in CORE_ENTRY_PATHS]
    core_set = set(core_urls)

    selected: list[str] = []
    seen: set[str] = set()
    if include_core:
        for url in core_urls:
            if url in discovered and url not in seen:
                selected.append(url)
                seen.add(url)

    recent_candidates: list[tuple[date, str]] = []
    undated_candidates: list[str] = []
    for url, mod_date in discovered.items():
        if url in seen:
            continue
        if cutoff is not None:
            if mod_date is not None and mod_date >= cutoff:
                recent_candidates.append((mod_date, url))
        else:
            if mod_date is not None:
                recent_candidates.append((mod_date, url))
            else:
                undated_candidates.append(url)

    # Newest modifications first, deterministic tie-break by URL.
    recent_candidates.sort(key=lambda item: (-item[0].toordinal(), item[1]))
    for _, url in recent_candidates:
        if url not in seen:
            selected.append(url)
            seen.add(url)
    for url in sorted(undated_candidates):
        if url not in seen:
            selected.append(url)
            seen.add(url)

    limit = max(1, min(max_urls, INDEXNOW_API_MAX_URLS_PER_BATCH))
    return selected[:limit]


def submit_indexnow_batches(
    urls: Sequence[str],
    *,
    public_origin: str,
    key: str,
    batch_size: int = DEFAULT_BATCH_SIZE,
    http_post: Callable[..., Any] | None = None,
    endpoint: str = INDEXNOW_ENDPOINT,
    timeout: int = 15,
) -> tuple[bool, int, str]:
    """Submit URLs to IndexNow in bounded JSON batches; returns (ok, batches_sent, message)."""
    poster = http_post or requests.post
    origin = urlsplit(public_origin)
    size = max(1, min(batch_size, INDEXNOW_API_MAX_URLS_PER_BATCH))
    url_list = list(urls)
    if not url_list:
        return True, 0, "IndexNow skipped: 0 eligible URLs selected."

    batches = [url_list[i : i + size] for i in range(0, len(url_list), size)]
    last_status = 200
    for idx, batch in enumerate(batches, start=1):
        payload = {
            "host": origin.hostname,
            "key": key,
            "keyLocation": f"{public_origin.rstrip('/')}/{key}.txt",
            "urlList": batch,
        }
        try:
            response = poster(
                endpoint,
                json=payload,
                timeout=timeout,
                allow_redirects=False,
            )
        except requests.RequestException:
            return (
                False,
                idx - 1,
                f"IndexNow request failed before a response was received (batch {idx}/{len(batches)}).",
            )
        except Exception as exc:
            safe_err = _redact_secret(type(exc).__name__, key)
            return (
                False,
                idx - 1,
                f"IndexNow request failed ({safe_err}, batch {idx}/{len(batches)}).",
            )
        status = getattr(response, "status_code", 0)
        if status not in (200, 202):
            return (
                False,
                idx - 1,
                f"IndexNow rejected the request (HTTP {status}, batch {idx}/{len(batches)}).",
            )
        last_status = status

    if len(url_list) == 1 and len(batches) == 1:
        return True, 1, f"IndexNow accepted the notification (HTTP {last_status})."
    return (
        True,
        len(batches),
        f"IndexNow accepted {len(url_list)} URLs in {len(batches)} batch(es) (HTTP {last_status}).",
    )


def main(
    argv: list[str] | None = None,
    *,
    requests_module: Any = None,
    today: date | None = None,
) -> int:
    from .seo import SeoSettings

    http = requests_module or requests
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "urls",
        nargs="*",
        help="One or more absolute HTTPS URLs of changed public pages",
    )
    parser.add_argument(
        "--from-sitemap",
        default="",
        help="Sitemap index or urlset (HTTPS on EXCHANGE_PUBLIC_BASE_URL, loopback HTTP, or local XML path)",
    )
    parser.add_argument(
        "--recent-days",
        type=int,
        default=DEFAULT_RECENT_DAYS,
        help="With --from-sitemap, include URLs modified within the last N days (negative = all dates)",
    )
    parser.add_argument(
        "--no-include-core",
        action="store_true",
        help="With --from-sitemap, do not automatically include core entry pages (/, /guides, /tools, /data, ...)",
    )
    parser.add_argument(
        "--max-urls",
        type=int,
        default=DEFAULT_MAX_URLS,
        help=f"Maximum total URLs to include in one run (1..{INDEXNOW_API_MAX_URLS_PER_BATCH}, default {DEFAULT_MAX_URLS})",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"URLs per IndexNow POST request (1..{INDEXNOW_API_MAX_URLS_PER_BATCH}, default {DEFAULT_BATCH_SIZE})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview selected URLs without contacting IndexNow (overrides --submit).",
    )
    parser.add_argument(
        "--submit",
        action="store_true",
        help="Send the request(s) to IndexNow. The default only previews.",
    )
    parser.add_argument(
        "--soft-fail",
        action="store_true",
        help="Log a warning and exit 0 instead of failing on config, sitemap, network, or API errors.",
    )
    args = parser.parse_args(argv)

    raw_key = os.environ.get("INDEXNOW_KEY", "").strip()
    if not raw_key:
        print("IndexNow skipped: INDEXNOW_KEY is unset.")
        return 0
    key = valid_indexnow_key(raw_key)
    if not key:
        if args.soft_fail:
            print("IndexNow warning: INDEXNOW_KEY format is invalid; skipped.")
            return 0
        parser.error("INDEXNOW_KEY must contain 8 to 128 ASCII letters, digits or hyphens.")

    if not args.urls and not args.from_sitemap:
        if args.soft_fail:
            print("IndexNow warning: no URLs or --from-sitemap provided; skipped.")
            return 0
        parser.error("Provide at least one URL or --from-sitemap.")

    try:
        settings = SeoSettings.from_environment()
    except ValueError as exc:
        if args.soft_fail:
            print(f"IndexNow warning: {_redact_secret(str(exc), raw_key)}")
            return 0
        parser.error(str(exc))

    selected_urls: list[str] = []
    seen: set[str] = set()
    for url in args.urls:
        if not is_valid_public_url(url, settings.origin):
            if args.soft_fail:
                print("IndexNow warning: ignored invalid or cross-origin URL argument.")
                continue
            parser.error("Use a canonical HTTPS page URL on EXCHANGE_PUBLIC_BASE_URL, without a query or fragment.")
        if url not in seen:
            selected_urls.append(url)
            seen.add(url)

    if args.from_sitemap:
        try:
            sitemap_urls = collect_urls_from_sitemap(
                args.from_sitemap,
                settings.origin,
                recent_days=args.recent_days if args.recent_days >= 0 else None,
                include_core=not args.no_include_core,
                max_urls=args.max_urls,
                today=today,
                http_get=http.get,
            )
        except Exception as exc:
            safe_msg = _redact_secret(str(exc), key)
            print(f"IndexNow warning: failed to read sitemap ({type(exc).__name__}: {safe_msg}).")
            return 0 if args.soft_fail else 1
        for url in sitemap_urls:
            if url not in seen:
                selected_urls.append(url)
                seen.add(url)

    max_urls = max(1, min(args.max_urls, INDEXNOW_API_MAX_URLS_PER_BATCH))
    selected_urls = selected_urls[:max_urls]

    if not selected_urls:
        print("IndexNow skipped: 0 eligible URLs selected.")
        return 0

    if args.dry_run or not args.submit:
        noun = "URL" if len(selected_urls) == 1 else "URLs"
        print(f"IndexNow preview: {len(selected_urls)} {noun}. Use --submit to send it.")
        if len(selected_urls) > 1 or args.dry_run:
            for sample in selected_urls[:10]:
                print(f"  - {sample}")
            if len(selected_urls) > 10:
                print(f"  ... and {len(selected_urls) - 10} more")
        return 0

    if not settings.indexable:
        if args.soft_fail:
            print("IndexNow skipped: EXCHANGE_SEO_INDEXABLE is not enabled.")
            return 0
        parser.error("Submission requires an indexable site environment.")

    ok, _batches, message = submit_indexnow_batches(
        selected_urls,
        public_origin=settings.origin,
        key=key,
        batch_size=args.batch_size,
        http_post=http.post,
        endpoint=INDEXNOW_ENDPOINT,
    )
    print(_redact_secret(message, key))
    if ok:
        return 0
    return 0 if args.soft_fail else 1


if __name__ == "__main__":
    raise SystemExit(main())
