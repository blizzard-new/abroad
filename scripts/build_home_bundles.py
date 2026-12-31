"""Build versioned first-party homepage CSS and JS bundles from index.html.

Preserves all original individual CSS/JS files in src/exchange_info/static/
for backwards compatibility and unit/contract tests while reducing GET /
render-blocking stylesheets from 47 (+3 @import) to 4 and initial scripts from
10 (1 blocking) to 5 (0 blocking), with lossless comment/whitespace minification.

Usage:
    python scripts/build_home_bundles.py          # build & verify syntax
    python scripts/build_home_bundles.py --check  # verify bundles match sources & index.html
"""
from __future__ import annotations

import gzip
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "src" / "exchange_info" / "static"

# ---------------------------------------------------------------------------
# CSS bundle manifests — strictly preserve index.html cascade order.
# Render-blocking in <head>:
#   1. home-base.bundle.css   (#uniway-css-base)
#      <- deferred home-views-1.bundle.css inserts before #uniway-css-core
#   2. home-core.bundle.css   (#uniway-css-core)
#      <- deferred home-views-2.bundle.css inserts before #uniway-css-tail
#   3. home-tail.bundle.css   (#uniway-css-tail)
#      <- deferred home-views-3.bundle.css inserts before #uniway-css-nav
#   4. site-nav.css           (#uniway-css-nav, shared/cached across reading pages)
#   + deferred home-fonts.bundle.css (non-blocking GenJyuuGothic @font-face rules)
# ---------------------------------------------------------------------------

CSS_BASE_SHEETS: tuple[str, ...] = (
    "styles.css",
    "design-system.css",
    "platform.css",
    "product-v2.css",
    "icon-motion.css",
    "mascot.css",
    "uniway.css",
    "navigation.css",
    "travel.css",
    "motion.css",
    "journey.css",
    "journey-canvas.css",
    "typography.css",
)

CSS_VIEWS_1_SHEETS: tuple[str, ...] = (
    "react-aria-school-picker.css",
    "advisor-mascot.css",
    "partner-map.css",
    "school-detail.css",
    "discovery.css",
    "tku-campus-assets.css",
    "community-reader.css",
    "community-feed.css",
)

CSS_CORE_SHEETS: tuple[str, ...] = (
    "glass-theme.css",
    "platform-redesign.css",
    "brand.css",
    "mobile-reading.css",
    "editorial-entry.css",
    "home-motion.css",
)

CSS_VIEWS_2_SHEETS: tuple[str, ...] = (
    "planning-ux.css",
    "application-journey.css",
    "application-workspace.css",
    "document-workbench.css",
    "destination-tips.css",
    "feedback.css",
    "application-path.css",
)

CSS_TAIL_SHEETS: tuple[str, ...] = (
    "midnight-theme.css",
    "glide-select.css",
    "application-level-tools.css",
    "partner-space.css",
    "ux-task-first.css",
    "application-today.css",
    "metro.css",
    "partner-search-template.css",
    "responsive.css",
    "midone-ui.css",
)

CSS_VIEWS_3_SHEETS: tuple[str, ...] = (
    "login-aerie.css",
    "member-space.css",
)

CSS_STANDALONE_SHEETS: tuple[str, ...] = (
    "site-nav.css",
)

CSS_FONT_SHEETS: tuple[str, ...] = (
    "assets/fonts/genjyuu/GenJyuuGothic-Regular.css",
    "assets/fonts/genjyuu/GenJyuuGothic-Bold.css",
)

CSS_BUNDLES: dict[str, tuple[str, ...]] = {
    "home-base.bundle.css": CSS_BASE_SHEETS,
    "home-views-1.bundle.css": CSS_VIEWS_1_SHEETS,
    "home-core.bundle.css": CSS_CORE_SHEETS,
    "home-views-2.bundle.css": CSS_VIEWS_2_SHEETS,
    "home-tail.bundle.css": CSS_TAIL_SHEETS,
    "home-views-3.bundle.css": CSS_VIEWS_3_SHEETS,
    "home-fonts.bundle.css": CSS_FONT_SHEETS,
}

# ---------------------------------------------------------------------------
# JS bundle manifests
# ---------------------------------------------------------------------------

PRE_APP_SCRIPTS: tuple[str, ...] = (
    "icon-motion.js",
    "public-content-zh.js",
    "regions.js",
    "discovery-core.js",
    "discovery-ui.js",
    "navigation.js",
    "site-nav.js",
    "motion.js",
    "community-reader.js",
    "community-moderation.js",
    "academic-units.js",
    "ccu-academic-units.js",
    "ccu-language-conditions.js",
    "ccu-partner-details.js",
    "tku-academic-units.js",
    "multi-plan.js",
    "application-workspace.js",
    "application-journey.js",
    "document-workbench.js",
    "destination-tips.js",
    "analytics.js",
    "feedback.js",
    "tku-eligibility.js",
    "tku-partner-details.js",
    "application-plan-index.js",
    "application-path-select.js",
    "application-path-template.js",
    "exchange-workspace.js",
    "member-space.js",
    "first-steps.js",
    "application-path.js",
)

APP_BUNDLE_SCRIPTS: tuple[str, ...] = (
    "app.js",
)

POST_APP_HOME_SCRIPTS: tuple[str, ...] = (
    "platform-globe.js",
    "platform-home.js",
    "tku-campus-assets.js",
)

POST_APP_VIEWS_SCRIPTS: tuple[str, ...] = (
    "platform-explore.js",
    "platform-detail.js",
    "platform-guide.js",
    "platform-tracker.js",
    "platform-forum.js",
    "platform-profile.js",
)

STANDALONE_OR_LAZY_SCRIPTS: tuple[str, ...] = (
    "mascot.js",
    "vendor/lucide/0.468.0/lucide.min.js",
    "react-aria-school-picker.js",
    "vendor/cobe/0.6.4/cobe.min.js",
    "home-motion.js",
    "login-aerie.js",
)

JS_BUNDLES: dict[str, tuple[str, ...]] = {
    "home-pre-app.bundle.js": PRE_APP_SCRIPTS,
    "bundles/app.js": APP_BUNDLE_SCRIPTS,
    "home-post-home.bundle.js": POST_APP_HOME_SCRIPTS,
    "home-post-views.bundle.js": POST_APP_VIEWS_SCRIPTS,
}

# Preserve existing symbol name for any caller importing BUNDLES.
BUNDLES = JS_BUNDLES

_REGEX_PREV_KEYWORDS = frozenset({
    "return", "case", "throw", "else", "do", "in", "of",
    "typeof", "void", "delete", "new", "yield", "await",
})
_REGEX_PREV_NON_REGEX_PUNCT = frozenset({")", "]", "}"})


def minify_css(css: str) -> str:
    """Lossless CSS minifier preserving strings, unquoted url(), calc(), and selector spacing."""
    out: list[str] = []
    i = 0
    n = len(css)
    while i < n:
        c = css[i]
        if c in ('"', "'"):
            q = c
            j = i + 1
            while j < n:
                if css[j] == "\\":
                    j += 2
                    continue
                if css[j] == q:
                    j += 1
                    break
                j += 1
            out.append(css[i:j])
            i = j
            continue
        if css[i:i + 4].lower() == "url(" and (i == 0 or not (css[i - 1].isalnum() or css[i - 1] in "_-")):
            j = i + 4
            while j < n and css[j].isspace():
                j += 1
            if j < n and css[j] not in ('"', "'"):
                k = css.find(")", j)
                if k != -1:
                    out.append("url(" + css[j:k].strip() + ")")
                    i = k + 1
                    continue
        if css[i:i + 2] == "/*":
            k = css.find("*/", i + 2)
            i = n if k == -1 else k + 2
            out.append(" ")
            continue
        out.append(c)
        i += 1
    stripped = "".join(out)
    # Collapse whitespace ONLY outside quoted strings and unquoted url(...) values.
    parts = re.split(r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|url\([^"')]+\))""", stripped)
    for idx in range(0, len(parts), 2):
        seg = parts[idx]
        seg = re.sub(r"\s+", " ", seg)
        # Never strip space before `:` (descendant `:is()`/`::before`) or around `+`/`-` (`calc()`) or `(`.
        seg = re.sub(r"\s*([{};,])\s*", r"\1", seg)
        seg = seg.replace(";}", "}")
        parts[idx] = seg
    return "".join(parts).strip() + "\n"


def _can_start_regex(prev_kind: str, prev_val: str) -> bool:
    if prev_kind == "start":
        return True
    if prev_kind == "ident":
        return prev_val in _REGEX_PREV_KEYWORDS
    if prev_kind == "punct":
        if prev_val in ("++", "--"):
            return False
        return prev_val not in _REGEX_PREV_NON_REGEX_PUNCT
    return False


def minify_js(source: str) -> str:
    """Lossless newline-preserving JS comment & indentation stripper (zero ASI risk)."""
    out: list[str] = []
    i = 0
    n = len(source)
    prev_kind = "start"
    prev_val = ""
    # Track template literal nesting: each entry is remaining brace depth inside ${ ... }.
    template_brace_stack: list[int] = []

    while i < n:
        c = source[i]

        # Resume template literal after closing `}` of `${ ... }`
        if c == "}" and template_brace_stack and template_brace_stack[-1] == 0:
            template_brace_stack.pop()
            out.append("}")
            i += 1
            while i < n:
                ch = source[i]
                if ch == "\\":
                    out.append(source[i:i + 2])
                    i += 2
                    continue
                if ch == "`":
                    out.append("`")
                    i += 1
                    prev_kind, prev_val = "literal", "`"
                    break
                if ch == "$" and i + 1 < n and source[i + 1] == "{":
                    out.append("${")
                    i += 2
                    template_brace_stack.append(0)
                    prev_kind, prev_val = "punct", "{"
                    break
                out.append(ch)
                i += 1
            continue

        # Single or double quoted string
        if c in ('"', "'"):
            q = c
            j = i + 1
            while j < n:
                if source[j] == "\\":
                    j += 2
                    continue
                if source[j] == q:
                    j += 1
                    break
                j += 1
            out.append(source[i:j])
            i = j
            prev_kind, prev_val = "literal", q
            continue

        # Template literal start
        if c == "`":
            out.append("`")
            i += 1
            while i < n:
                ch = source[i]
                if ch == "\\":
                    out.append(source[i:i + 2])
                    i += 2
                    continue
                if ch == "`":
                    out.append("`")
                    i += 1
                    prev_kind, prev_val = "literal", "`"
                    break
                if ch == "$" and i + 1 < n and source[i + 1] == "{":
                    out.append("${")
                    i += 2
                    template_brace_stack.append(0)
                    prev_kind, prev_val = "punct", "{"
                    break
                out.append(ch)
                i += 1
            continue

        # Line comment `// ...`
        if c == "/" and i + 1 < n and source[i + 1] == "/":
            nl = source.find("\n", i + 2)
            i = n if nl == -1 else nl
            continue

        # Block comment `/* ... */`
        if c == "/" and i + 1 < n and source[i + 1] == "*":
            end = source.find("*/", i + 2)
            chunk = source[i:] if end == -1 else source[i:end + 2]
            out.append("\n" if "\n" in chunk else " ")
            i = n if end == -1 else end + 2
            continue

        # Regex literal `/.../flags`
        if c == "/" and _can_start_regex(prev_kind, prev_val):
            j = i + 1
            in_class = False
            while j < n:
                ch = source[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == "[":
                    in_class = True
                elif ch == "]":
                    in_class = False
                elif ch == "/" and not in_class:
                    j += 1
                    while j < n and source[j].isalpha():
                        j += 1
                    break
                elif ch == "\n":
                    break
                j += 1
            out.append(source[i:j])
            i = j
            prev_kind, prev_val = "literal", "/"
            continue

        # Identifier or keyword
        if c.isalpha() or c in ("_", "$"):
            j = i + 1
            while j < n and (source[j].isalnum() or source[j] in ("_", "$")):
                j += 1
            word = source[i:j]
            out.append(word)
            i = j
            prev_kind, prev_val = "ident", word
            continue

        # Number literal
        if c.isdigit():
            j = i + 1
            while j < n and (source[j].isalnum() or source[j] in (".", "_")):
                j += 1
            out.append(source[i:j])
            i = j
            prev_kind, prev_val = "literal", "0"
            continue

        # Whitespace
        if c.isspace():
            out.append(c)
            i += 1
            continue

        # Track brace nesting inside template expressions
        if template_brace_stack:
            if c == "{":
                template_brace_stack[-1] += 1
            elif c == "}":
                template_brace_stack[-1] -= 1

        # Punctuators (check ++ / --)
        if source[i:i + 2] in ("++", "--"):
            tok = source[i:i + 2]
            out.append(tok)
            i += 2
            prev_kind, prev_val = "punct", tok
            continue

        out.append(c)
        i += 1
        prev_kind, prev_val = "punct", c

    # Strip leading/trailing whitespace per line and drop blank lines,
    # keeping newlines intact so Automatic Semicolon Insertion is never altered.
    lines = []
    for line in "".join(out).splitlines():
        trimmed = line.strip()
        if trimmed:
            lines.append(trimmed)
    return "\n".join(lines) + "\n"


def _transform_css_member(member: str, raw: str) -> str:
    if member == "glass-theme.css":
        brand_tokens = (STATIC_DIR / "brand-tokens.css").read_text(encoding="utf-8")
        raw = re.sub(
            r'@import\s+url\(["\']?\./brand-tokens\.css[^)]*\);\s*',
            brand_tokens.rstrip() + "\n",
            raw,
        )
    elif member == "typography.css":
        # Non-blocking GenJyuuGothic @font-face declarations live in home-fonts.bundle.css.
        raw = re.sub(r'@import\s+url\(["\']?\./assets/fonts/genjyuu/[^)]*\);\s*', "", raw)
    elif member == "mascot.css":
        # Align suitcase.webp cache tag with index.html so the hero mascot is never fetched twice.
        raw = raw.replace(
            "assets/mascot/suitcase.webp?v=20261007-solid-1",
            "/static/assets/mascot/suitcase.webp?v=20261213-wave1a-1",
        )
    elif member == "mobile-reading.css":
        # Preserve index.html media="(max-width: 700px)" boundary even if rules are added outside @media.
        if not raw.lstrip().startswith("@media (max-width: 700px)"):
            raw = f"@media (max-width: 700px) {{\n{raw.rstrip()}\n}}\n"
    elif member.startswith("assets/fonts/genjyuu/"):
        raw = raw.replace('@charset "UTF-8";', "")
        raw = raw.replace("url(./", "url(/static/assets/fonts/genjyuu/")
    return raw


def verify_index_manifest_coverage() -> None:
    """Fail loudly if index.html adds/removes a CSS or JS asset not covered by this bundler."""
    index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    index_css = set(re.findall(r'<link rel="stylesheet" href="/static/([^"?]+\.css)', index_html))
    manifest_css = set(CSS_STANDALONE_SHEETS)
    for bundle_name, members in CSS_BUNDLES.items():
        if bundle_name == "home-fonts.bundle.css":
            continue
        manifest_css.update(members)
    if index_css != manifest_css:
        missing = sorted(index_css - manifest_css)
        extra = sorted(manifest_css - index_css)
        raise SystemExit(
            f"CSS manifest mismatch with index.html! missing={missing}, extra={extra}"
        )

    index_js = set(re.findall(r'<script src="/static/([^"?]+\.js)', index_html))
    manifest_js = set(STANDALONE_OR_LAZY_SCRIPTS)
    for members in JS_BUNDLES.values():
        manifest_js.update(members)
    if index_js != manifest_js:
        missing = sorted(index_js - manifest_js)
        extra = sorted(manifest_js - index_js)
        raise SystemExit(
            f"JS manifest mismatch with index.html! missing={missing}, extra={extra}"
        )


def _render_css_bundle(bundle_name: str, members: tuple[str, ...]) -> str:
    header = f"/* Generated by scripts/build_home_bundles.py from {len(members)} stylesheets. Do not edit directly. */\n"
    chunks = []
    for member in members:
        source = (STATIC_DIR / member).read_text(encoding="utf-8")
        chunks.append(_transform_css_member(member, source))
    return header + minify_css("\n".join(chunks))


def _render_js_bundle(bundle_name: str, members: tuple[str, ...]) -> str:
    parts = [
        f"/* Generated by scripts/build_home_bundles.py from {len(members)} first-party scripts. Do not edit directly. */\n"
    ]
    for member in members:
        source = (STATIC_DIR / member).read_text(encoding="utf-8")
        parts.append(minify_js(source).rstrip())
        parts.append("\n;\n")
    return "".join(parts)


def build_bundles(*, check_only: bool = False) -> dict[str, str]:
    verify_index_manifest_coverage()
    hashes: dict[str, str] = {}

    for bundle_name, members in CSS_BUNDLES.items():
        content = _render_css_bundle(bundle_name, members)
        raw_bytes = content.encode("utf-8")
        digest = hashlib.sha256(raw_bytes).hexdigest()[:12]
        hashes[bundle_name] = digest
        target = STATIC_DIR / bundle_name
        if check_only:
            if not target.exists() or target.read_text(encoding="utf-8").replace("\r\n", "\n") != content:
                raise SystemExit(f"CSS bundle out of date: {target}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
            gz_size = len(gzip.compress(raw_bytes))
            print(f"Built {bundle_name:28s}: {len(raw_bytes):9,d} B raw | {gz_size:7,d} B gz (sha256:{digest})")

    for bundle_name, members in JS_BUNDLES.items():
        content = _render_js_bundle(bundle_name, members)
        raw_bytes = content.encode("utf-8")
        digest = hashlib.sha256(raw_bytes).hexdigest()[:12]
        hashes[bundle_name] = digest
        target = STATIC_DIR / bundle_name
        if check_only:
            if not target.exists() or target.read_text(encoding="utf-8").replace("\r\n", "\n") != content:
                raise SystemExit(f"JS bundle out of date: {target}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
            check = subprocess.run(["node", "--check", str(target)], capture_output=True, text=True)
            if check.returncode != 0:
                raise SystemExit(f"Syntax error in {bundle_name}:\n{check.stderr}")
            gz_size = len(gzip.compress(raw_bytes))
            print(f"Built {bundle_name:28s}: {len(raw_bytes):9,d} B raw | {gz_size:7,d} B gz (sha256:{digest})")

    return hashes


if __name__ == "__main__":
    build_bundles(check_only="--check" in sys.argv[1:])
