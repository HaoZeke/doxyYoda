"""Contract tests for doxyYoda shipped templates, docs, and theme preference logic.

These tests drive real repo files (not reimplemented fixtures). Run from repo root:
  python -m pytest tests/ -q
  # or: python tests/test_theme_contracts.py
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "src" / "html" / "header.html"
FOOTER = ROOT / "src" / "html" / "footer.html"
VERSION = (ROOT / "version.txt").read_text(encoding="utf-8").strip()
THEME_PREF_JS = ROOT / "src" / "js" / "theme_pref.js"
SEARCH_KEYS_JS = ROOT / "src" / "js" / "search_keys.js"
WEBMCP_JS = ROOT / "src" / "js" / "webmcp.js"
VARIABLES_SCSS = ROOT / "src" / "styles" / "scss" / "_variables.scss"
SCSS_ROOT = ROOT / "src" / "styles" / "scss"
FONTS_DIR = ROOT / "src" / "styles" / "fonts"

_VAR_REF = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)\s*\)")
_HEX_VALUE = re.compile(r"#[0-9a-fA-F]{3,8}")
_PNG_URL = re.compile(r"url\([^)]*\.png", re.IGNORECASE)
_SPAN_TT = re.compile(r"span\s*\.\s*tt\b")
_KBD = re.compile(r"(?<![\w-])kbd(?![\w-])")
_MENU_OPEN = re.compile(
    r"#top\s*:\s*has\(\s*#main-menu-state\s*:\s*checked\s*\)\s+#main-menu"
)

_TEXT_INKS = (
    "--text-primary",
    "--text-secondary",
    "--text-muted",
    "--accent-blue",
    "--accent-violet",
    "--accent-cyan",
    "--accent-ember-ink",
)
_LIGHT_SURFACES = (
    "--bg-primary",
    "--bg-secondary",
    "--bg-surface",
    "--menu-hover-bg",
)
_DARK_SURFACES = (
    "--bg-primary",
    "--bg-secondary",
    "--bg-surface",
)
_LIGHT_CODE = (
    "--code-text",
    "--code-comment",
    "--code-keyword",
    "--code-keywordtype",
    "--code-keywordflow",
    "--code-stringliteral",
    "--code-charliteral",
    "--code-link",
    "--code-preprocessor",
)
_DARK_CODE = (
    "--code-text",
    "--code-comment",
    "--code-keyword",
    "--code-link",
)


def _strip_scss_comments(text):
    """Drop // and /* */ comments. Quoted strings, including data URIs, stay."""
    out = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            out.append(" ")
            continue
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
            out.append(" ")
            continue
        if text[i] in "\"'":
            quote = text[i]
            out.append(text[i])
            i += 1
            while i < n:
                out.append(text[i])
                if text[i] == "\\":
                    i += 1
                    if i < n:
                        out.append(text[i])
                    i += 1
                    continue
                if text[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def _mask_strings(text):
    """Blank quoted interiors so braces inside urls are not blocks."""
    chars = list(text)
    i = 0
    n = len(text)
    while i < n:
        if text[i] not in "\"'":
            i += 1
            continue
        quote = text[i]
        i += 1
        while i < n:
            if text[i] == "\\":
                if text[i] != "\n":
                    chars[i] = " "
                i += 1
                if i < n and text[i] != "\n":
                    chars[i] = " "
                if i < n:
                    i += 1
                continue
            if text[i] == quote:
                i += 1
                break
            if text[i] != "\n":
                chars[i] = " "
            i += 1
    return "".join(chars)


def _scss_blocks(text):
    """Return (selector, body, open_index, close_index) for each `{...}` block."""
    source = _strip_scss_comments(text)
    masked = _mask_strings(source)
    blocks = []
    stack = []
    i = 0
    n = len(source)
    while i < n:
        if masked.startswith("#{", i):
            nest = 1
            i += 2
            while i < n and nest:
                if masked.startswith("#{", i):
                    nest += 1
                    i += 2
                    continue
                if masked[i] == "{":
                    nest += 1
                elif masked[i] == "}":
                    nest -= 1
                i += 1
            continue
        if masked[i] == "{":
            stack.append(i)
            i += 1
            continue
        if masked[i] == "}":
            if not stack:
                raise AssertionError("unbalanced } in SCSS")
            open_i = stack.pop()
            j = open_i - 1
            while j >= 0 and masked[j] not in "{};":
                j -= 1
            selector = source[j + 1:open_i].strip()
            body = source[open_i + 1:i]
            blocks.append((selector, body, open_i, i))
            i += 1
            continue
        i += 1
    if stack:
        raise AssertionError("unbalanced { in SCSS")
    return blocks


def _top_level_parts(body):
    """Declaration texts at brace depth 0. Nested rules and #{ } stay intact."""
    source = _strip_scss_comments(body)
    masked = _mask_strings(source)
    parts = []
    buf = []
    depth = 0
    i = 0
    n = len(source)
    while i < n:
        if depth == 0 and masked.startswith("#{", i):
            nest = 1
            buf.append(source[i:i + 2])
            i += 2
            while i < n and nest:
                if masked.startswith("#{", i):
                    buf.append(source[i:i + 2])
                    nest += 1
                    i += 2
                    continue
                buf.append(source[i])
                if masked[i] == "{":
                    nest += 1
                elif masked[i] == "}":
                    nest -= 1
                i += 1
            continue
        ch = masked[i]
        if ch == "{":
            depth += 1
            i += 1
            continue
        if ch == "}":
            if depth:
                depth -= 1
            i += 1
            continue
        if ch == ";" and depth == 0:
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        if depth == 0:
            buf.append(source[i])
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _declarations(body):
    decls = {}
    for part in _top_level_parts(body):
        if ":" not in part:
            continue
        name, value = part.split(":", 1)
        name = "".join(name.split())
        if name == "color-scheme" or re.fullmatch(r"--[A-Za-z0-9_-]+", name):
            decls[name] = " ".join(value.split())
    return decls


def _depth0_text(body):
    return ";".join(_top_level_parts(body))


def _compact_selector(selector):
    return re.sub(r"\s+", "", selector)


def _parse_variable_scopes(text):
    """Light :root, dark media :root:not(.light), and html.dark / html.dark-mode."""
    blocks = _scss_blocks(text)
    media = []
    roots = []
    inners = []
    classed = []
    for selector, body, open_i, close_i in blocks:
        compact = _compact_selector(selector)
        if compact == "@media(prefers-color-scheme:dark)":
            media.append((open_i, close_i))
        elif compact == ":root":
            roots.append((body, open_i))
        elif compact == ":root:not(.light)":
            inners.append((body, open_i))
        elif compact in {"html.dark,html.dark-mode", "html.dark-mode,html.dark"}:
            classed.append(body)
    assert len(media) == 1, "expected one prefers-color-scheme: dark block"
    assert len(roots) == 1, "expected one light :root block"
    assert len(inners) == 1, "expected one :root:not(.light) block"
    assert len(classed) == 1, "expected one html.dark, html.dark-mode block"
    media_open, media_close = media[0]
    inner_body, inner_open = inners[0]
    assert media_open < inner_open < media_close, (
        ":root:not(.light) must sit inside @media (prefers-color-scheme: dark)"
    )
    light_body, light_open = roots[0]
    assert not media_open < light_open < media_close
    return (
        _declarations(light_body),
        _declarations(inner_body),
        _declarations(classed[0]),
    )


def _norm_decl(value):
    text = " ".join(value.split())
    text = re.sub(r"\s*,\s*", ",", text)

    def lower_hex(match):
        return "#" + match.group(1).lower()

    return re.sub(r"#([0-9a-fA-F]{3,8})(?![0-9a-fA-F])", lower_hex, text)


def _hex_color(value):
    text = " ".join(value.split()).lower()
    match = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", text)
    assert match, f"expected a hex color, got {value!r}"
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    return "#" + digits


def _resolve_color(scope, name, base=None):
    merged = {}
    if base:
        merged.update(base)
    merged.update(scope)
    seen = []
    current = name
    while True:
        if current not in merged:
            chain = " -> ".join(seen + [current])
            raise AssertionError(f"missing token {chain}")
        value = merged[current].strip()
        match = _VAR_REF.fullmatch(value)
        if match is None:
            return value
        assert current not in seen, f"cycle in {current}"
        seen.append(current)
        current = match.group(1)


def _relative_luminance(hex_color):
    """WCAG 2.1 sRGB relative luminance. hex_color is #rrggbb."""
    digits = hex_color[1:]
    channels = (
        int(digits[0:2], 16),
        int(digits[2:4], 16),
        int(digits[4:6], 16),
    )

    def linear(value):
        unit = value / 255.0
        if unit <= 0.04045:
            return unit / 12.92
        return math.pow((unit + 0.055) / 1.055, 2.4)

    red, green, blue = (linear(channel) for channel in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast_ratio(foreground, background):
    lighter = _relative_luminance(foreground)
    darker = _relative_luminance(background)
    if lighter < darker:
        lighter, darker = darker, lighter
    return (lighter + 0.05) / (darker + 0.05)


def _assert_contrast(scope, base, fg_names, bg_names, minimum, label):
    for fg_name in fg_names:
        for bg_name in bg_names:
            fg = _hex_color(_resolve_color(scope, fg_name, base))
            bg = _hex_color(_resolve_color(scope, bg_name, base))
            ratio = _contrast_ratio(fg, bg)
            assert ratio >= minimum, (
                f"{label}: {fg_name} {fg} on {bg_name} {bg} "
                f"is {ratio:.3f}:1, need {minimum:.1f}:1"
            )


def _active_scss_paths():
    main = (SCSS_ROOT / "main.scss").read_text(encoding="utf-8")
    paths = []
    for name in re.findall(r'@use\s+"([^"]+)"', main):
        partial = SCSS_ROOT / f"_{name}.scss"
        plain = SCSS_ROOT / f"{name}.scss"
        if partial.is_file():
            paths.append(partial)
        elif plain.is_file():
            paths.append(plain)
        else:
            raise AssertionError(f"active partial missing for @use {name}")
    return paths


def _rule_sets_font_mono(text, token):
    for selector, body, _open, _close in _scss_blocks(text):
        if token.search(selector) and "var(--font-mono)" in _depth0_text(body):
            return True
    return False


def test_version_txt_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION), VERSION


def test_header_is_html5_not_xhtml_transitional():
    text = HEADER.read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in text
    assert "xhtml1-transitional" not in text.lower()
    assert 'http-equiv="X-UA-Compatible"' not in text
    assert "charset=" in text or 'charset="' in text or "charset=" in text.replace(" ", "")


def test_header_has_theme_behaviors():
    text = HEADER.read_text(encoding="utf-8")
    assert "doxyYoda-theme" in text
    assert "localStorage" in text
    assert "prefers-color-scheme" in text
    assert ".fragment" in text
    assert "code-details" in text
    assert "copy-btn" in text
    assert "darkModeToggle" in text
    assert "$extrastylesheet" in text
    assert "$projectname" in text
    assert "$mermaidjs" in text
    assert "HTML_DYNAMIC_SECTIONS" in text
    assert "HTML_CODE_FOLDING" in text
    assert "codefolding.js" in text
    assert 'name="doxygen-page-layout"' in text
    assert "<!--END TITLEAREA-->" in text
    assert "<!--BEGIN PROJECT_BRIEF-->" in text
    assert "clipboard.js" not in text


def test_header_code_folding_does_not_force_close_fragments():
    """Contract: do not wrap every .fragment in a forced-closed details.

    Page-sized *_source.html listings and INLINE_SOURCES use .fragment; a
    closed <details> hides them after first paint. Folding stays optional.
    """
    text = HEADER.read_text(encoding="utf-8")
    fold_idx = text.find('querySelectorAll(".fragment")')
    copy_idx = text.find('querySelectorAll("div.fragment")')
    assert fold_idx != -1, "folding querySelectorAll(.fragment) missing"
    assert copy_idx != -1, "copy querySelectorAll(div.fragment) missing"
    assert fold_idx < copy_idx, "folding loop must precede copy-button loop"
    block = text[fold_idx:copy_idx]

    # Skip a fragment already inside details.code-details
    assert "details.code-details" in block
    assert "closest" in block

    # Skip native Doxygen listings: .foldopen sits inside the fragment
    assert ".foldopen" in block

    # Wrapped details start open so listings stay visible; user can collapse
    assert re.search(r"details\.open\s*=\s*true", block), block
    assert not re.search(r"details\.open\s*=\s*false", block)
    assert 'createElement("details")' in block
    assert "summary" in block
    assert "Code" in block


def test_header_drops_doxygen_clipboard_js():
    """Stock clipboard.js injects an unstyled div.clipboard beside .copy-btn.

    The theme owns one copy control. Copied text is source only: clone the
    fragment and drop .copy-btn so the button label is not included.
    """
    text = HEADER.read_text(encoding="utf-8")
    assert "COPY_CLIPBOARD" not in text
    assert "clipboard.js" not in text
    assert "copy-btn" in text

    copy_idx = text.find('querySelectorAll("div.fragment")')
    assert copy_idx != -1, "copy querySelectorAll(div.fragment) missing"
    block = text[copy_idx:]
    assert re.search(r"cloneNode\s*\(\s*true\s*\)", block), block
    assert re.search(r'querySelector\(\s*["\']\.copy-btn["\']\s*\)', block)
    assert re.search(r"\.remove\s*\(", block)


def test_footer_closes_grid_and_has_attrib_class():
    text = FOOTER.read_text(encoding="utf-8")
    assert "grid-contents" in text
    assert "doxyyoda-attrib" in text
    assert "Doxygen $doxygenversion" in text
    # Doxygen 1.17+ already closed #doc-content / #container before the footer.
    assert "close #doc-content" not in text
    assert re.search(r'id="doc-content"', text) is None
    assert "doxyYoda theme" in text or "doxyYoda" in text


def test_action_default_version_matches_version_txt():
    action = (ROOT / "action.yml").read_text(encoding="utf-8")
    m = re.search(r'default:\s*"([^"]+)"', action)
    assert m, "action.yml version default missing"
    assert m.group(1) == VERSION, f"action default {m.group(1)} != version.txt {VERSION}"


def test_docs_pin_current_version():
    for rel in ("readme.org", "MIGRATION.org"):
        body = (ROOT / rel).read_text(encoding="utf-8")
        # release/action examples should mention current version, not only ancient 0.1.0
        assert f"v{VERSION}" in body or f"@{VERSION}" in body or f"={VERSION}=" in body, rel
        # outdated exclusive pin of 0.1.0 in action uses line should be gone when version != 0.1.0
        if VERSION != "0.1.0":
            assert f"HaoZeke/doxyYoda@v0.1.0" not in body, f"{rel} still pins @v0.1.0"
            assert f"doxyYoda_0.1.0.tar.gz" not in body, f"{rel} still ships 0.1.0 tarball path"


def test_theme_pref_js_resolve_and_toggle():
    """Execute shipped theme_pref.js via node (the real module, not a reimplementation)."""
    assert THEME_PREF_JS.is_file(), THEME_PREF_JS
    script = f"""
const m = require({THEME_PREF_JS.as_posix()!r});
const assert = (c, msg) => {{ if (!c) {{ console.error(msg); process.exit(1); }} }};
assert(m.resolveThemePreference('dark', false) === 'dark', 'stored dark');
assert(m.resolveThemePreference('light', true) === 'light', 'stored light wins');
assert(m.resolveThemePreference(null, true) === 'dark', 'OS dark');
assert(m.resolveThemePreference(undefined, false) === 'light', 'OS light');
assert(m.nextThemeAfterToggle(true) === 'light', 'toggle to light');
assert(m.nextThemeAfterToggle(false) === 'dark', 'toggle to dark');
console.log('theme_pref ok');
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "theme_pref ok" in r.stdout


def test_scss_dark_tokens_key_html_dark_and_dark_mode():
    """Doxygen TOGGLE JS sets html.dark-mode; theme toggle sets html.dark.

    Both class names must apply the same dark token block. Keep the
    prefers-color-scheme path so AUTO / OS preference still works.
    """
    variables = (ROOT / "src" / "styles" / "scss" / "_variables.scss").read_text(
        encoding="utf-8"
    )
    assert re.search(r"@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)", variables)
    assert re.search(r":root:not\(\s*\.light\s*\)", variables)
    assert re.search(
        r"html\.dark\s*,\s*html\.dark-mode\s*\{|html\.dark-mode\s*,\s*html\.dark\s*\{",
        variables,
    ), "dark tokens must key both html.dark and html.dark-mode in one rule"
    # Bare html.dark without -mode still present as a class key, not only a comment
    assert re.search(r"html\.dark(?!-mode)", variables)
    assert "html.dark-mode" in variables


def test_header_toggle_keeps_html_dark_and_dark_mode_in_sync():
    """Header boot and toggle keep html.dark and html.dark-mode together."""
    text = HEADER.read_text(encoding="utf-8")
    assert "$darkmode" in text
    assert re.search(r'classList\.contains\(\s*["\']dark-mode["\']\s*\)', text)
    assert re.search(
        r'classList\.(?:add|toggle)\(\s*["\']dark-mode["\']',
        text,
    ), "boot or toggle must apply html.dark-mode"
    assert re.search(
        r'classList\.(?:add|toggle)\(\s*["\']dark["\']',
        text,
    ), "boot or toggle must apply html.dark"
    # Toggle click sets both class names from the same nextDark flag
    toggle_idx = text.find('getElementById("darkModeToggle")')
    assert toggle_idx != -1
    toggle_block = text[toggle_idx:]
    assert re.search(
        r'classList\.toggle\(\s*["\']dark["\']\s*,\s*nextDark\s*\)',
        toggle_block,
    )
    assert re.search(
        r'classList\.toggle\(\s*["\']dark-mode["\']\s*,\s*nextDark\s*\)',
        toggle_block,
    )


def test_scss_covers_modern_doxygen_selectors():
    scss_root = ROOT / "src" / "styles" / "scss"
    blob = "\n".join(p.read_text(encoding="utf-8") for p in scss_root.rglob("*.scss"))
    for sel in (
        ".memitem",
        ".fragment",
        ".code-details",
        ".copy-btn",
        ".dark-mode-toggle",
        ".textblock",
        ".compoundTemplParams",
        "table.doxtable",
        ".doxyyoda-attrib",
        "div.dynheader",
        "#MSearchSelect",
        "div.mermaid",
        ".project_brief",
    ):
        assert sel in blob, f"missing SCSS coverage for {sel}"
    # Doxygen 1.13-1.18 tabs/navtree/search sheets; doxygen.css is not linked
    for token in (
        "--nav-text-active-color",
        "--search-magnification-select-image",
        "--search-background-color",
        "--font-family-nav",
        "--nav-border-color",
        "--nav-menu-active-bg",
        "--sync-icon-color",
        "--scrollbar-thumb-color",
        "--search-box-border-color",
    ):
        assert token in blob, f"missing Doxygen 1.18 token {token}"
        assert blob.count(token) >= 3, (
            f"{token} must be defined in light and both dark token blocks"
        )


def test_scss_attrib_strip_has_named_full_width_grid_area():
    """footer.html emits .doxyyoda-attrib as a sibling of .footer; it needs its own row."""
    scss_root = ROOT / "src" / "styles" / "scss"
    blob = "\n".join(p.read_text(encoding="utf-8") for p in scss_root.rglob("*.scss"))
    assert "grid-area: attrib" in blob
    assert '"attrib attrib attrib"' in blob
    assert re.search(r'^\s*"attrib"\s*;?\s*$', blob, re.M)


def test_scss_names_sidebar_grid_area_for_treeview():
    """GENERATE_TREEVIEW #side-nav must land on an explicit sidebar track."""
    layout = (ROOT / "src" / "styles" / "scss" / "_layout.scss").read_text(encoding="utf-8")
    variables = (ROOT / "src" / "styles" / "scss" / "_variables.scss").read_text(
        encoding="utf-8"
    )
    areas = re.findall(
        r"grid-template-areas\s*:\s*([^;]+);",
        layout,
        flags=re.DOTALL,
    )
    assert areas, "grid-template-areas missing in _layout.scss"
    assert any("sidebar" in block for block in areas), (
        "desktop grid-template-areas must name a sidebar track"
    )
    assert re.search(
        r"#side-nav\s*\{[^}]*grid-area\s*:\s*sidebar\s*;",
        layout,
        flags=re.DOTALL,
    ), "#side-nav { grid-area: sidebar } must remain"
    # Left 1fr gutter collapses at <=75rem; treeview needs a length column.
    assert re.search(
        r"--sidebar-width\s*:\s*\d+(?:\.\d+)?rem\s*;",
        variables,
    ), "--sidebar-width must be a rem length, not 1fr"
    assert ":has(> #side-nav)" in layout or ":has(>#side-nav)" in layout
    assert "var(--sidebar-width)" in layout


def test_header_treeview_sidenav_is_grid_child():
    """FULL_SIDEBAR must open #side-nav inside .grid-contents, not before it."""
    text = HEADER.read_text(encoding="utf-8")
    grid = text.find('class="grid-contents"')
    side = text.find('id="side-nav"')
    assert grid != -1 and side != -1
    assert grid < side, "open #side-nav inside .grid-contents so grid-area: sidebar applies"


def test_demo_enables_generate_treeview():
    dox = (ROOT / "demo" / "Doxyfile").read_text(encoding="utf-8")
    assert re.search(r"^GENERATE_TREEVIEW\s*=\s*YES\s*$", dox, re.M)
    assert re.search(r"^HTML_DYNAMIC_SECTIONS\s*=\s*YES\s*$", dox, re.M)


def test_logo_png_is_the_shipped_mark():
    """Demo PROJECT_LOGO is the 2021 turtle raster, not a generated substitute."""
    png = ROOT / "src" / "images" / "doxyYoda_logo.png"
    dox = (ROOT / "demo" / "Doxyfile").read_text(encoding="utf-8")
    assert png.is_file()
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert re.search(
        r"^PROJECT_LOGO\s*=\s*src/images/doxyYoda_logo\.png\s*$",
        dox,
        re.M,
    )


def test_header_uses_antics_not_umami():
    header = HEADER.read_text(encoding="utf-8")
    footer = (ROOT / "src" / "html" / "footer.html").read_text(encoding="utf-8")
    pages = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert 'src="https://antics-api.turtletech.us/antics.js"' in header
    assert "antics.event" in header
    assert "umami" not in header.lower()
    assert "analytics.turtletech.us" not in header
    assert "antics.turtletech.us" in footer
    assert "umami.is" not in footer
    assert "umami" not in pages.lower()
    assert "antics" not in pages.lower()


def test_tablet_grid_overrides_treeview_has_selector():
    """Phone/tablet must collapse the sidebar track; :has is more specific."""
    nav = (ROOT / "src" / "styles" / "scss" / "_doxynav.scss").read_text(
        encoding="utf-8"
    )
    assert ".grid-contents:has(> #side-nav)" in nav
    assert re.search(
        r"@media\s+#\{\$media-size-tablet\}.*?\.grid-contents:has\(>\s*#side-nav\).*?grid-template-columns:\s*1fr",
        nav,
        flags=re.DOTALL,
    )


def test_layout_unwraps_doxygen_container():
    """Doxygen 1.18 wraps #doc-content in #container; unwrap for the grid."""
    layout = (ROOT / "src" / "styles" / "scss" / "_layout.scss").read_text(
        encoding="utf-8"
    )
    assert re.search(
        r"#container\s*\{\s*display:\s*contents\s*!important\s*;",
        layout,
    )
    assert re.search(
        r"#page-nav,\s*#page-nav-resize-handle\s*\{[^}]*display\s*:\s*none\s*!important",
        layout,
        flags=re.DOTALL,
    )


def test_fonts_are_fog_over_fen():
    fonts = (ROOT / "src" / "styles" / "scss" / "_fonts.scss").read_text(encoding="utf-8")
    assert "@font-face" in fonts
    assert "Atkinson Hyperlegible Next" in fonts
    assert "JetBrains Mono" in fonts
    all_scss = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(SCSS_ROOT.rglob("*.scss"))
    )
    assert "fonts.googleapis.com" not in all_scss
    assert "fonts.gstatic.com" not in all_scss
    assert "cdn.jsdelivr.net" not in all_scss
    expected_fonts = (
        "atkinson-hyperlegible-next-latin-wght-normal.woff2",
        "atkinson-hyperlegible-next-latin-ext-wght-normal.woff2",
        "atkinson-hyperlegible-next-latin-wght-italic.woff2",
        "atkinson-hyperlegible-next-latin-ext-wght-italic.woff2",
        "jetbrains-mono-latin-wght-normal.woff2",
        "jetbrains-mono-latin-ext-wght-normal.woff2",
        "OFL-atkinson-hyperlegible-next.txt",
        "OFL-jetbrains-mono.txt",
    )
    for fname in expected_fonts:
        assert (FONTS_DIR / fname).is_file(), f"missing self-hosted font asset: {fname}"
    vars_scss = (ROOT / "src" / "styles" / "scss" / "_variables.scss").read_text(encoding="utf-8")
    assert "Atkinson Hyperlegible Next" in vars_scss
    assert "JetBrains Mono" in vars_scss
    assert "--accent-ember" in vars_scss


def test_pixi_doxygen_floor_is_1_17():
    pixi = (ROOT / "pixi.toml").read_text(encoding="utf-8")
    assert re.search(r'^doxygen\s*=\s*">=1\.17"', pixi, re.M), pixi


def test_ci_runs_theme_contract_suite():
    """Push/PR CI must invoke this file so a broken header fails the job."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.search(r"(?m)^\s+push:", ci)
    assert re.search(r"(?m)^\s+pull_request:", ci)
    assert re.search(
        r"(?m)^\s+run:\s+python(?:3)?\s+tests/test_theme_contracts\.py\s*$",
        ci,
    ), "ci.yml must run python tests/test_theme_contracts.py"


def test_pixi_has_test_task():
    """pixi run test must execute the same contract suite as CI."""
    pixi = (ROOT / "pixi.toml").read_text(encoding="utf-8")
    assert re.search(
        r'(?m)^test\s*=\s*\{[^}\n]*cmd\s*=\s*"python(?:3)? tests/test_theme_contracts\.py"',
        pixi,
    ), "pixi.toml must define a test task that runs the contract suite"


def test_release_fails_closed_without_version_matched_tarball():
    """A tag that does not match version.txt must fail; unmatched files too.

    pixi run release names the archive from version.txt. The upload path
    uses GITHUB_REF_NAME#v. Without an equality check and
    fail_on_unmatched_files, a mismatch still publishes a green release
    with no asset.
    """
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert re.search(r"fail_on_unmatched_files:\s*true", text), (
        "softprops/action-gh-release must set fail_on_unmatched_files: true"
    )
    assert re.search(
        r"doxyYoda_\$\{\{\s*steps\.version\.outputs\.version\s*\}\}\.tar\.gz",
        text,
    ), "release must upload doxyYoda_<tag-version>.tar.gz"
    assert "version.txt" in text
    assert "GITHUB_REF_NAME" in text
    assert re.search(
        r"(?:cat\s+version\.txt|<\s*version\.txt)",
        text,
    ), "release job must read version.txt to compare against the tag"


def test_action_curl_fails_closed_on_http_errors():
    """Missing release assets must fail the action, not extract an error page."""
    action = (ROOT / "action.yml").read_text(encoding="utf-8")
    curl = re.search(r"curl\s+(\S+)\s+\"\$\{url\}\"", action)
    assert curl, "tarball download must curl ${url}"
    flags = curl.group(1)
    assert "f" in flags, f"curl must fail on HTTP errors (-f): {flags}"
    assert "S" in flags, f"curl must show errors (-S): {flags}"
    assert "L" in flags, f"curl must follow redirects (-L): {flags}"


def test_grid_cancels_doxygen_resize_offsets():
    """CSS Grid owns the sidebar column; navtree.js inline offsets must lose."""
    layout = (ROOT / "src" / "styles" / "scss" / "_layout.scss").read_text(
        encoding="utf-8"
    )
    nav = (ROOT / "src" / "styles" / "scss" / "_doxynav.scss").read_text(
        encoding="utf-8"
    )
    assert re.search(
        r"#doc-content\s*\{[^}]*margin-left\s*:\s*0\s*!important",
        layout,
        flags=re.DOTALL,
    )
    assert re.search(
        r"#container\s*\{[^}]*display\s*:\s*contents\s*!important",
        layout,
        flags=re.DOTALL,
    )
    assert re.search(
        r"#side-nav\s*\{[^}]*width\s*:\s*auto\s*!important",
        nav,
        flags=re.DOTALL,
    )
    assert re.search(
        r"#splitbar,\s*\.ui-resizable-handle,\s*#nav-sync\s*\{[^}]*display\s*:\s*none\s*!important",
        nav,
        flags=re.DOTALL,
    )


def test_file_url_theme_carry_and_first_click():
    """file:// ignores per-file localStorage and the first click reads the paint.

    Issue #2: opening the HTML from disk needed light-dark-light to reach
    light, then the next page came back dark. localStorage is blocked or a
    different origin on every file. The painted mode with no class follows
    prefers-color-scheme, so the first click must leave dark rather than add it.
    """
    assert THEME_PREF_JS.is_file(), THEME_PREF_JS
    header = HEADER.read_text(encoding="utf-8")
    js = THEME_PREF_JS.read_text(encoding="utf-8").strip("\n")
    assert js in header, "header.html must embed src/js/theme_pref.js unchanged"
    readme = (ROOT / "readme.org").read_text(encoding="utf-8")
    assert "doxyYoda-theme" in readme
    assert "demo/check_assets.py" in readme
    dox = (ROOT / "demo" / "Doxyfile").read_text(encoding="utf-8")
    assert "python3 demo/check_assets.py" in dox
    script = f"""
const m = require({THEME_PREF_JS.as_posix()!r});
const assert = (c, msg) => {{ if (!c) {{ console.error(msg); process.exit(1); }} }};
assert(m.paintedIsDark(false, false, false, true) === true, 'OS dark with no class is painted dark');
assert(m.nextThemeAfterToggle(m.paintedIsDark(false, false, false, true)) === 'light', 'first click from that paint is light');
assert(m.nextThemeAfterToggle(m.paintedIsDark(false, false, false, false)) === 'dark', 'first click from a light paint is dark');
assert(m.paintedIsDark(true, true, true, false) === true, 'dark class wins over a leftover light class');
assert(m.paintedIsDark(false, false, true, true) === false, 'light class opts out of the dark media query');
const light = m.classesForTheme('light');
assert(light.dark === false && light.darkMode === false && light.light === true, 'light classes');
const dark = m.classesForTheme('dark');
assert(dark.dark === true && dark.darkMode === true && dark.light === false, 'dark classes');
assert(m.themeForPage('file:', '', 'light', false, true) === 'dark', 'file:// ignores per-file storage');
assert(m.themeForPage('file:', '?doxyYoda-theme=light', 'dark', false, true) === 'light', 'query wins on file://');
assert(m.themeForPage('http:', '', 'light', false, true) === 'light', 'http keeps localStorage');
assert(m.themeForPage('http:', '', 'light', true, true) === 'dark', 'a thrown getItem falls through to the OS');
assert(m.themeForPage('https:', '?x=1&doxyYoda-theme=dark', null, false, false) === 'dark', 'query wins on https');
assert(m.themeFromSearch('?doxyYoda-theme=nope') === null, 'ignore a bad query value');
assert(m.needsThemeCarry('file:', false) === true, 'file:// carries on links');
assert(m.needsThemeCarry('http:', false) === false, 'http does not rewrite links');
assert(m.needsThemeCarry('http:', true) === true, 'private mode carries on links');
const base = 'file:///tmp/demo/index.html';
assert(m.hrefWithTheme('#sec', 'light', base) === null, 'hash links stay');
assert(m.hrefWithTheme('https://example.com/a', 'light', base) === null, 'other protocols stay');
assert(m.hrefWithTheme('../foo.html', 'light', base) === '../foo.html?doxyYoda-theme=light', 'relative link gains the query');
const stamped = m.hrefWithTheme('foo.html?x=1#h', 'dark', base);
assert(stamped.indexOf('x=1') !== -1 && stamped.indexOf('doxyYoda-theme=dark') !== -1 && stamped.endsWith('#h'), 'keeps query and hash: ' + stamped);
assert(m.hrefWithTheme('../foo.html?doxyYoda-theme=dark', 'light', base) === '../foo.html?doxyYoda-theme=light', 'replaces a stale theme query');
console.log('file theme carry ok');
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "file theme carry ok" in r.stdout

    checker = ROOT / "demo" / "check_assets.py"
    sample = ROOT / "demo" / "src" / "mainpage.dox"
    css = ROOT / "src" / "styles" / "doxyYoda.css"
    cmd = [sys.executable, str(checker), str(sample)]
    first = subprocess.run(cmd, capture_output=True)
    second = subprocess.run(cmd, capture_output=True)
    assert first.returncode == 0 and second.returncode == 0
    assert first.stdout == sample.read_bytes()
    assert second.stdout == sample.read_bytes()
    if css.is_file():
        assert first.stderr == b"" and second.stderr == b""
    else:
        assert b"src/styles/doxyYoda.css" in first.stderr
        assert b"sass src/styles/scss/main.scss src/styles/doxyYoda.css" in first.stderr
        assert b"Doxygen 1.9.1 is unsupported" in first.stderr
        assert first.stderr.count(b"doxyYoda: missing src/styles/doxyYoda.css") == 1
        assert second.stderr == b"", second.stderr


def test_check_assets_note_once_under_shell_popen():
    """Exercise the shell-parent walk, the way Doxygen's popen(3) actually
    invokes the filter: under a fresh `sh -c "..."` for every input file.

    A single child process loops `sh -c "python3 check_assets.py FILE"` a
    few times. Each sh is a new, short-lived process, but they all share
    one parent (that child), so the stamp token stays the same across every
    call and the note must still appear exactly once overall.
    """
    if not Path("/proc").is_dir() and shutil.which("ps") is None:
        # No process-identity source to walk with; see the Windows note.
        return

    checker = ROOT / "demo" / "check_assets.py"
    sample = ROOT / "demo" / "src" / "mainpage.dox"
    css = ROOT / "src" / "styles" / "doxyYoda.css"
    runs = 4

    harness = f"""
import json, shlex, subprocess, sys
cmd = " ".join(
    shlex.quote(p) for p in ({sys.executable!r}, {str(checker)!r}, {str(sample)!r})
)
results = []
for _ in range({runs}):
    r = subprocess.run(["sh", "-c", cmd], capture_output=True)
    results.append(
        [r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")]
    )
print(json.dumps(results))
"""
    proc = subprocess.run([sys.executable, "-c", harness], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    results = json.loads(proc.stdout)
    assert len(results) == runs

    sample_text = sample.read_text(encoding="utf-8")
    for returncode, stdout, _stderr in results:
        assert returncode == 0
        assert stdout == sample_text

    if css.is_file():
        assert all(stderr == "" for _, _, stderr in results), results
    else:
        notes = sum(
            stderr.count("doxyYoda: missing src/styles/doxyYoda.css") for _, _, stderr in results
        )
        assert notes == 1, results


def test_malformed_theme_query_keeps_a_valid_theme():
    """A bad percent-escape must not throw, and a later valid theme still wins."""
    script = f"""
const m = require({THEME_PREF_JS.as_posix()!r});
const assert = (c, msg) => {{ if (!c) {{ console.error(msg); process.exit(1); }} }};
const queries = [
  '?q=%',
  '?a=b%',
  '?x=%ZZ&doxyYoda-theme=dark',
  '?doxyYoda-theme=dark%2',
  '?q=%&doxyYoda-theme=light&a=b%',
];
for (const q of queries) {{
  let got;
  try {{ got = m.themeFromSearch(q); }}
  catch (e) {{ console.error('threw on ' + q + ': ' + e); process.exit(1); }}
  if (q.indexOf('doxyYoda-theme=dark') !== -1 && q.indexOf('dark%2') === -1) {{
    assert(got === 'dark', q + ' -> ' + got);
  }} else if (q.indexOf('doxyYoda-theme=light') !== -1) {{
    assert(got === 'light', q + ' -> ' + got);
  }} else {{
    assert(got === null, q + ' -> ' + got);
  }}
}}
assert(m.themeForPage('https:', '?x=%ZZ&doxyYoda-theme=dark', 'light', false, false) === 'dark', 'boot keeps the valid pair');
console.log('malformed query ok');
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "malformed query ok" in r.stdout


def test_scheme_relative_links_stay_unchanged():
    """A scheme-relative link is cross-origin and gains no theme query.

    A backslash counts as a slash. Leading and trailing C0 controls and
    spaces are stripped, as the URL parser does, then tab, LF and CR are
    removed. A relative path, including one wrapped in spaces, and a
    root-relative path still gain the query.
    """
    script = f"""
const m = require({THEME_PREF_JS.as_posix()!r});
const assert = (c, msg) => {{ if (!c) {{ console.error(msg); process.exit(1); }} }};
const base = 'https://example.com/docs/index.html';
assert(m.hrefWithTheme('//cdn.example/a.js', 'dark', base) === null, '//host stays unchanged');
assert(m.hrefWithTheme('//cdn.example/a.js?x=1#h', 'light', base) === null, '//host with query stays');
const forms = [
  '/\\\\cdn.example/a.js',
  '\\\\/cdn.example/a.js',
  '\\\\\\\\cdn.example/a.js',
  '/\\t/cdn.example/a.js',
  '/\\n/cdn.example/a.js',
  '/\\r/cdn.example/a.js',
  '\\t//cdn.example/a.js',
  '\\r//cdn.example/a.js',
  '\\u0001//evil.example/a',
  '\\u0000//cdn.example/a.js',
  '\\u0001/\\\\evil.example/a',
  '\\u0001\\u0002 \\t/\\\\evil.example/a',
  '\\u0001https://evil.example/a',
];
for (const theme of ['dark', 'light']) {{
  for (const href of forms) {{
    const got = m.hrefWithTheme(href, theme, base);
    assert(got === null, JSON.stringify(href) + ' ' + theme + ' -> ' + got);
  }}
  assert(m.hrefWithTheme('a/b.html', theme, base) === 'a/b.html?doxyYoda-theme=' + theme, 'relative gains the query');
  assert(m.hrefWithTheme('/docs/b.html', theme, base) === '/docs/b.html?doxyYoda-theme=' + theme, 'root-relative gains the query');
  assert(m.hrefWithTheme(' a/b.html ', theme, base) === 'a/b.html?doxyYoda-theme=' + theme, 'spaces still gain the query');
}}
assert(m.hrefWithTheme('\\u0001javascript:alert(1)', 'dark', base) === null, 'c0 javascript stays');
assert(m.hrefWithTheme('\\u0001javascript:alert(1)', 'light', base) === null, 'c0 javascript stays for light');
assert(m.hrefWithTheme('https://example.com/a', 'dark', base) !== null, 'same-origin https still gains the query');
console.log('scheme relative ok');
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "scheme relative ok" in r.stdout


def test_toggle_click_rewrites_theme_query():
    """On click, a doxyYoda-theme query is updated so reload follows the choice."""
    header = HEADER.read_text(encoding="utf-8")
    click = header.split('getElementById("darkModeToggle")', 1)[1]
    click = click.split('addEventListener("click"', 1)[1]
    before_carry = click.partition("needsThemeCarry")[0]
    assert "searchAfterToggle" in before_carry, "click must rewrite the query on http too"
    assert "history.replaceState" in before_carry
    script = f"""
const m = require({THEME_PREF_JS.as_posix()!r});
const assert = (c, msg) => {{ if (!c) {{ console.error(msg); process.exit(1); }} }};
assert(m.searchAfterToggle('?doxyYoda-theme=dark', 'light') === '?doxyYoda-theme=light', 'rewrites the theme');
assert(m.searchAfterToggle('?x=1&doxyYoda-theme=light', 'dark') === '?x=1&doxyYoda-theme=dark', 'keeps the other pairs');
assert(m.searchAfterToggle('?x=1', 'dark') === '?x=1', 'leaves a search with no theme pair');
assert(m.searchAfterToggle('?doxyYoda-theme=dark', 'dark') === '?doxyYoda-theme=dark', 'same theme stays');
console.log('click query ok');
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "click query ok" in r.stdout


def test_theme_query_beats_conflicting_stored_value():
    """A rewritten query outranks a conflicting localStorage value at boot.

    themeForPage checks the query before storage on every protocol, so the
    query the toggle click left behind wins over a stale stored theme on
    http and https too, not only on file://.
    """
    assert THEME_PREF_JS.is_file(), THEME_PREF_JS
    script = f"""
const m = require({THEME_PREF_JS.as_posix()!r});
const assert = (c, msg) => {{ if (!c) {{ console.error(msg); process.exit(1); }} }};
assert(m.themeForPage('http:', '?doxyYoda-theme=dark', 'light', false, false) === 'dark', 'query beats stored on http');
assert(m.themeForPage('https:', '?doxyYoda-theme=dark', 'light', false, false) === 'dark', 'query beats stored on https');
assert(m.themeForPage('http:', '?doxyYoda-theme=light', 'dark', false, true) === 'light', 'query beats stored the other way on http');
assert(m.themeForPage('https:', '?doxyYoda-theme=light', 'dark', false, true) === 'light', 'query beats stored the other way on https');
console.log('query beats stored ok');
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "query beats stored ok" in r.stdout


def test_toggle_click_writes_the_theme_query_onto_the_page_url():
    """A toggle click writes doxyYoda-theme onto the current page URL.

    file:// writes the query even when getItem works. http and https write it
    when getItem throws. When getItem works on http or https, the page URL is
    left alone unless a doxyYoda-theme pair is already there, and then that
    pair is rewritten.
    """
    script = r"""
const fs = require('fs');
const vm = require('vm');
const header = fs.readFileSync(@HEADER@, 'utf8');
const marker = 'document.addEventListener("DOMContentLoaded"';
const start = header.indexOf(marker);
const end = header.indexOf('</script>', start);
const fails = [];
const assert = (c, msg) => { if (!c) fails.push(msg); };
if (start < 0 || end < 0) { console.error('click script missing'); process.exit(1); }
const script = header.slice(start, end);
const clicks = [];
const ready = [];
function makeClassList() {
  const set = new Set();
  return {
    contains(name) { return set.has(name); },
    toggle(name, on) {
      if (on) set.add(name);
      else set.delete(name);
    },
  };
}
const root = { classList: makeClassList() };
const toggle = {
  innerHTML: '',
  setAttribute() {},
  addEventListener(type, fn) {
    if (type === 'click') clicks.push(fn);
  },
};
global.window = global;
global.matchMedia = () => ({ matches: false });
global.document = {
  documentElement: root,
  addEventListener(type, fn) {
    if (type === 'DOMContentLoaded') ready.push(fn);
  },
  getElementById(id) { return id === 'darkModeToggle' ? toggle : null; },
  querySelectorAll() { return []; },
};
const page = { protocol: 'https:', href: 'https://example.com/index.html', search: '', hash: '' };
global.location = page;
global.history = {
  replaceState(_state, _title, next) {
    const i = next.indexOf('#');
    const search = i >= 0 ? next.slice(0, i) : next;
    const hash = i >= 0 ? next.slice(i) : '';
    const u = new URL(page.href);
    u.search = search;
    u.hash = hash;
    page.href = u.href;
    page.protocol = u.protocol;
    page.search = u.search;
    page.hash = u.hash;
  },
};
require(@THEME@);
if (!global.doxyYodaThemePref) { console.error('theme api missing'); process.exit(1); }
vm.runInThisContext(script);
if (ready.length !== 1) { console.error('ready ' + ready.length); process.exit(1); }
ready[0]();
if (clicks.length !== 1) { console.error('clicks ' + clicks.length); process.exit(1); }
function useStorage(threw) {
  global.localStorage = {
    getItem() {
      if (threw) throw new Error('getItem blocked');
      return null;
    },
    setItem() {},
  };
}
function openPage(href) {
  const u = new URL(href);
  page.href = u.href;
  page.protocol = u.protocol;
  page.search = u.search;
  page.hash = u.hash;
}
function setPaint(dark) {
  root.classList.toggle('dark', dark);
  root.classList.toggle('dark-mode', dark);
  root.classList.toggle('light', !dark);
}
function click() { clicks[0](); }
useStorage(false);
setPaint(false);
openPage('file:///tmp/demo/index.html');
click();
assert(page.search === '?doxyYoda-theme=dark', 'file:// writes the query: ' + page.search);
useStorage(false);
setPaint(false);
openPage('file:///tmp/demo/index.html?x=1#sec');
click();
assert(page.search === '?x=1&doxyYoda-theme=dark' && page.hash === '#sec', 'file:// keeps the rest: ' + page.href);
useStorage(true);
setPaint(false);
openPage('https://example.com/docs/index.html');
click();
assert(page.search === '?doxyYoda-theme=dark', 'https getItem throw writes the query: ' + page.search);
useStorage(true);
setPaint(false);
openPage('http://example.com/docs/index.html?x=1#h');
click();
assert(page.search === '?x=1&doxyYoda-theme=dark' && page.hash === '#h', 'http getItem throw writes the query: ' + page.href);
for (const href of [
  'http://example.com/docs/index.html?x=1#h',
  'https://example.com/docs/index.html?x=1#h',
  'https://example.com/docs/index.html',
  'http://example.com/docs/index.html#only',
]) {
  useStorage(false);
  setPaint(false);
  openPage(href);
  const before = page.href;
  click();
  assert(page.href === before, 'getItem works and no theme pair, url stays: ' + before + ' -> ' + page.href);
}
useStorage(false);
setPaint(false);
openPage('http://example.com/docs/index.html?doxyYoda-theme=light');
click();
assert(page.search === '?doxyYoda-theme=dark', 'http rewrites an existing pair: ' + page.search);
useStorage(false);
setPaint(true);
openPage('https://example.com/docs/index.html?x=1&doxyYoda-theme=dark#z');
click();
assert(
  page.search === '?x=1&doxyYoda-theme=light' && page.hash === '#z',
  'https rewrites an existing pair: ' + page.href
);
if (fails.length) { console.error(fails.join('\n')); process.exit(1); }
console.log('page url ok');
"""
    script = script.replace("@HEADER@", repr(HEADER.as_posix())).replace(
        "@THEME@", repr(THEME_PREF_JS.as_posix())
    )
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "page url ok" in r.stdout


def test_toggle_click_survives_a_throwing_replace_state():
    """A throwing history.replaceState must not break the click.

    header.html wraps each of its two page-url writes (lines 436 and
    447) in its own try/catch. A page whose history API always throws
    must still flip the paint and must not leave the click handler
    raising.
    """
    script = r"""
const fs = require('fs');
const vm = require('vm');
const header = fs.readFileSync(@HEADER@, 'utf8');
const marker = 'document.addEventListener("DOMContentLoaded"';
const start = header.indexOf(marker);
const end = header.indexOf('</script>', start);
if (start < 0 || end < 0) { console.error('click script missing'); process.exit(1); }
const script = header.slice(start, end);
const clicks = [];
const ready = [];
function makeClassList() {
  const set = new Set();
  return {
    contains(name) { return set.has(name); },
    toggle(name, on) {
      if (on) set.add(name);
      else set.delete(name);
    },
  };
}
const root = { classList: makeClassList() };
const toggle = {
  innerHTML: '',
  setAttribute() {},
  addEventListener(type, fn) {
    if (type === 'click') clicks.push(fn);
  },
};
global.window = global;
global.matchMedia = () => ({ matches: false });
global.document = {
  documentElement: root,
  addEventListener(type, fn) {
    if (type === 'DOMContentLoaded') ready.push(fn);
  },
  getElementById(id) { return id === 'darkModeToggle' ? toggle : null; },
  querySelectorAll() { return []; },
};
const page = {
  protocol: 'file:',
  href: 'file:///tmp/demo/index.html?doxyYoda-theme=light',
  search: '?doxyYoda-theme=light',
  hash: '',
};
global.location = page;
global.history = {
  replaceState() { throw new Error('history is blocked'); },
};
global.localStorage = {
  getItem() { return null; },
  setItem() {},
};
require(@THEME@);
if (!global.doxyYodaThemePref) { console.error('theme api missing'); process.exit(1); }
vm.runInThisContext(script);
if (ready.length !== 1) { console.error('ready ' + ready.length); process.exit(1); }
ready[0]();
if (clicks.length !== 1) { console.error('clicks ' + clicks.length); process.exit(1); }
let threw = null;
try {
  clicks[0]();
} catch (e) {
  threw = e;
}
if (threw) { console.error('click threw: ' + threw); process.exit(1); }
if (page.search !== '?doxyYoda-theme=light') {
  console.error('url changed despite a throwing replaceState: ' + page.search);
  process.exit(1);
}
if (!root.classList.contains('dark')) {
  console.error('click did not flip the paint');
  process.exit(1);
}
console.log('throwing replaceState ok');
"""
    script = script.replace("@HEADER@", repr(HEADER.as_posix())).replace(
        "@THEME@", repr(THEME_PREF_JS.as_posix())
    )
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "throwing replaceState ok" in r.stdout


def test_toggle_click_rewrites_an_existing_file_url_theme_pair():
    """A click on file:// rewrites an existing doxyYoda-theme pair too.

    The other file:// click cases start from a page with no theme pair
    yet. This covers the case where the page was already opened with
    one, so the rewrite (not only the first-time write) must land.
    """
    script = r"""
const fs = require('fs');
const vm = require('vm');
const header = fs.readFileSync(@HEADER@, 'utf8');
const marker = 'document.addEventListener("DOMContentLoaded"';
const start = header.indexOf(marker);
const end = header.indexOf('</script>', start);
if (start < 0 || end < 0) { console.error('click script missing'); process.exit(1); }
const script = header.slice(start, end);
const clicks = [];
const ready = [];
function makeClassList() {
  const set = new Set();
  return {
    contains(name) { return set.has(name); },
    toggle(name, on) {
      if (on) set.add(name);
      else set.delete(name);
    },
  };
}
const root = { classList: makeClassList() };
const toggle = {
  innerHTML: '',
  setAttribute() {},
  addEventListener(type, fn) {
    if (type === 'click') clicks.push(fn);
  },
};
global.window = global;
global.matchMedia = () => ({ matches: false });
global.document = {
  documentElement: root,
  addEventListener(type, fn) {
    if (type === 'DOMContentLoaded') ready.push(fn);
  },
  getElementById(id) { return id === 'darkModeToggle' ? toggle : null; },
  querySelectorAll() { return []; },
};
const page = {
  protocol: 'file:',
  href: 'file:///tmp/demo/index.html?x=1&doxyYoda-theme=light#sec',
  search: '?x=1&doxyYoda-theme=light',
  hash: '#sec',
};
global.location = page;
global.history = {
  replaceState(_state, _title, next) {
    const i = next.indexOf('#');
    const search = i >= 0 ? next.slice(0, i) : next;
    const hash = i >= 0 ? next.slice(i) : '';
    const u = new URL(page.href);
    u.search = search;
    u.hash = hash;
    page.href = u.href;
    page.protocol = u.protocol;
    page.search = u.search;
    page.hash = u.hash;
  },
};
global.localStorage = {
  getItem() { return null; },
  setItem() {},
};
require(@THEME@);
if (!global.doxyYodaThemePref) { console.error('theme api missing'); process.exit(1); }
vm.runInThisContext(script);
if (ready.length !== 1) { console.error('ready ' + ready.length); process.exit(1); }
ready[0]();
if (clicks.length !== 1) { console.error('clicks ' + clicks.length); process.exit(1); }
clicks[0]();
if (page.search !== '?x=1&doxyYoda-theme=dark' || page.hash !== '#sec') {
  console.error('existing file:// pair was not rewritten: ' + page.href);
  process.exit(1);
}
console.log('file url rewrite ok');
"""
    script = script.replace("@HEADER@", repr(HEADER.as_posix())).replace(
        "@THEME@", repr(THEME_PREF_JS.as_posix())
    )
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "file url rewrite ok" in r.stdout


def test_readme_and_doxyfile_reject_doxygen_1_9_1_and_file_urls():
    """Issue #2: Doxygen 1.9.1 is unsupported. file:// is documented.

    The theme CSS is produced by sass. http preview uses localStorage.
    file:// carries doxyYoda-theme on links instead.
    """
    readme = (ROOT / "readme.org").read_text(encoding="utf-8")
    assert "Doxygen 1.9.1 is unsupported" in readme, "readme missing 1.9.1 note"
    assert "file://" in readme, "readme missing file:// note"
    assert "python -m http.server 8000 -d demo/build/html" in readme, "readme missing http preview"
    doxy = (ROOT / "demo" / "Doxyfile").read_text(encoding="utf-8")
    assert "Doxygen 1.9.1 is unsupported" in doxy, "Doxyfile missing 1.9.1 note"
    assert "1.17" in doxy, "Doxyfile missing 1.17 floor"


def test_wcag_aa_tokens_from_variables_scss():
    """Light :root and both dark scopes meet WCAG 2.1 contrast and identity locks.

    Contrast is the WCAG 2.1 sRGB relative-luminance ratio. The two dark
    blocks must carry the same custom properties.
    """
    light, media, classed = _parse_variable_scopes(
        VARIABLES_SCSS.read_text(encoding="utf-8")
    )
    assert light.get("color-scheme") == "light", light.get("color-scheme")
    assert media.get("color-scheme") == "dark", media.get("color-scheme")
    assert classed.get("color-scheme") == "dark", classed.get("color-scheme")

    media_keys = {key for key in media if key.startswith("--")}
    class_keys = {key for key in classed if key.startswith("--")}
    only_media = sorted(media_keys - class_keys)
    only_class = sorted(class_keys - media_keys)
    assert media_keys == class_keys, (
        f"dark token sets differ; media only {only_media}; class only {only_class}"
    )
    for name in sorted(media_keys):
        left = _norm_decl(media[name])
        right = _norm_decl(classed[name])
        assert left == right, f"{name}: {left!r} != {right!r}"
        if _HEX_VALUE.search(left) or _HEX_VALUE.search(right):
            assert _HEX_VALUE.findall(left) == _HEX_VALUE.findall(right), name

    assert "--bg-primary" in light and _hex_color(light["--bg-primary"]) == "#e4ebe0"
    assert "--accent-ember" in light and _hex_color(light["--accent-ember"]) == "#d4782a"
    assert "--accent-moss" in light and _hex_color(light["--accent-moss"]) == "#3f6d52"
    for label, scope in (("prefers-color-scheme", media), ("html.dark", classed)):
        assert "--bg-primary" in scope, label
        assert _hex_color(scope["--bg-primary"]) == "#121a16", label
        assert _hex_color(_resolve_color(scope, "--accent-ember", light)) == "#d4782a", label
        assert _hex_color(_resolve_color(scope, "--accent-moss", light)) == "#3f6d52", label
        _assert_contrast(scope, light, _TEXT_INKS, _DARK_SURFACES, 4.5, label)
        _assert_contrast(scope, light, ("--toc-active",), ("--toc-bg",), 4.5, label)
        _assert_contrast(scope, light, _DARK_CODE, ("--code-bg",), 4.5, label)
        _assert_contrast(
            scope, light, ("--search-focus-border",), ("--search-bg",), 3.0, label
        )

    _assert_contrast(light, None, _TEXT_INKS, _LIGHT_SURFACES, 4.5, "light")
    _assert_contrast(light, None, ("--toc-active",), ("--toc-bg",), 4.5, "light")
    _assert_contrast(light, None, _LIGHT_CODE, ("--code-bg",), 4.5, "light")
    _assert_contrast(
        light, None, ("--search-focus-border",), ("--search-bg",), 3.0, "light"
    )


def test_span_tt_and_kbd_styled():
    """Active partials (main.scss @use targets) style span.tt and kbd in mono."""
    paths = _active_scss_paths()
    blob = "\n".join(path.read_text(encoding="utf-8") for path in paths)
    assert _SPAN_TT.search(blob), "span.tt missing from active SCSS partials"
    assert _KBD.search(blob), "kbd missing from active SCSS partials"
    assert any(_rule_sets_font_mono(path.read_text(encoding="utf-8"), _SPAN_TT) for path in paths), (
        "span.tt must set var(--font-mono)"
    )
    assert any(_rule_sets_font_mono(path.read_text(encoding="utf-8"), _KBD) for path in paths), (
        "kbd must set var(--font-mono)"
    )


def test_scss_has_no_png_urls():
    """Directory icons are inline SVG. No SCSS url() may still point at a png."""
    offenders = []
    for path in sorted(SCSS_ROOT.rglob("*.scss")):
        if _PNG_URL.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path.relative_to(ROOT)))
    assert not offenders, "png url() references remain: " + ", ".join(offenders)
    typo = (SCSS_ROOT / "_typography.scss").read_text(encoding="utf-8")
    assert "data:image/svg+xml" in typo and "background-image: url(" in typo, (
        "_typography.scss directory icons must use data:image/svg+xml"
    )
    for selector in (".iconfopen", ".iconfclosed", ".icondoc"):
        assert selector in typo, selector


def test_doxygen_home_link_is_canonical():
    """Footer and readme cite https://www.doxygen.nl/index.html only."""
    canonical = "https://www.doxygen.nl/index.html"
    banned = ("https://www.doxygen.org/index.html", "http://doxygen.nl/")
    for rel in ("src/html/footer.html", "readme.org"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert canonical in text, f"{rel} missing {canonical}"
        for bad in banned:
            assert bad not in text, f"{rel} contains {bad}"


def test_attrib_has_no_nested_div_and_antics_single():
    """One Antics script, consumer slots, and a footer attrib with no nested div."""
    header = HEADER.read_text(encoding="utf-8")
    script = '<script defer src="https://antics-api.turtletech.us/antics.js"></script>'
    assert header.count(script) == 1, header.count(script)
    assert "<!-- doxyyoda:head-extra -->" in header, "missing doxyyoda:head-extra"
    assert "<!-- doxyyoda:title-links -->" in header, "missing doxyyoda:title-links"
    footer = FOOTER.read_text(encoding="utf-8")
    start = footer.find('<div class="doxyyoda-attrib"')
    assert start != -1, "doxyyoda-attrib missing"
    end = footer.find("</div>", start)
    assert end != -1, "doxyyoda-attrib never closes"
    chunk = footer[start:end + len("</div>")]
    assert chunk.count("<div") == 1, chunk.count("<div")


def test_v030_interactive_dom_and_css_contracts():
    """On-this-page TOC, drawer, table scroll, and heading anchors are wired."""
    header = HEADER.read_text(encoding="utf-8")
    scss = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(SCSS_ROOT.rglob("*.scss"))
    )
    wires = (
        ("doxyyoda-toc", "#doxyyoda-toc"),
        ("sidebarToggle", "#sidebarToggle"),
        ("doxyyoda-sidebar-backdrop", "#doxyyoda-sidebar-backdrop"),
        ("table-scroll", ".table-scroll"),
        ("heading-anchor", ".heading-anchor"),
        ("is-drawer-open", ".is-drawer-open"),
    )
    for html_token, css_token in wires:
        assert html_token in header, html_token
        assert css_token in scss, css_token
    nav = (SCSS_ROOT / "_doxynav.scss").read_text(encoding="utf-8")
    assert _MENU_OPEN.search(nav), (
        "missing #top:has(#main-menu-state:checked) #main-menu"
    )


def test_search_keys_js_unit_and_embedded():
    """search_keys.js is embedded verbatim and focuses search from the right keys."""
    assert SEARCH_KEYS_JS.is_file(), SEARCH_KEYS_JS
    js = SEARCH_KEYS_JS.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    header = HEADER.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert js in header, "header.html must embed src/js/search_keys.js verbatim"
    script = f"""
const m = require({SEARCH_KEYS_JS.as_posix()!r});
const assert = (c, msg) => {{ if (!c) {{ console.error(msg); process.exit(1); }} }};
const fn = m.searchKeyAction;
assert(typeof fn === "function", "searchKeyAction export missing");
assert(fn("/", false, "BODY", false) === "focus", "slash focuses");
assert(fn("k", true, "DIV", false) === "focus", "modified k focuses");
assert(fn("/", false, "INPUT", false) === null, "input ignores slash");
assert(fn("/", false, "TEXTAREA", false) === null, "textarea ignores slash");
assert(fn("/", false, "DIV", true) === null, "editable ignores slash");
assert(fn("a", false, "BODY", false) === null, "other keys ignore");
console.log("search keys ok");
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "search keys ok" in r.stdout


def _rem_font_size(body):
    """Last top-level rem font-size in a SCSS block, or None."""
    found = None
    for part in _top_level_parts(body):
        match = re.search(r"font-size\s*:\s*([0-9]*\.?[0-9]+)rem\b", part)
        if match:
            found = float(match.group(1))
    return found


def _parent_selectors(blocks, open_i, close_i):
    return [sel for sel, _body, start, end in blocks if start < open_i and close_i < end]


def test_v031_site_services_share_attrib_grid_area():
    """A consumer site-services nav is a grid child and must use the attrib row."""
    layout = (SCSS_ROOT / "_layout.scss").read_text(encoding="utf-8")
    found = False
    for sel, body, _open, _close in _scss_blocks(layout):
        if "doxyyoda-attrib" not in sel or 'aria-label="Site services"' not in sel:
            continue
        if re.search(r"grid-area\s*:\s*attrib\b", _depth0_text(body)):
            found = True
    assert found, 'nav[aria-label="Site services"] must share grid-area: attrib'


def test_v031_body_code_and_table_type_scale():
    """Body stays at least 1.1rem. Code and table text stay at least 0.9rem."""
    typo = (SCSS_ROOT / "_typography.scss").read_text(encoding="utf-8")
    code = (SCSS_ROOT / "_code.scss").read_text(encoding="utf-8")
    typo_blocks = _scss_blocks(typo)
    body_size = None
    prose = {}
    for sel, body, _open, _close in typo_blocks:
        name = sel.strip()
        if name == "body":
            body_size = _rem_font_size(body)
        if name in {".textblock", ".contents"}:
            prose[name] = _rem_font_size(body)
    assert body_size is not None and body_size >= 1.1, body_size
    assert prose.get(".textblock", 0) >= 1.1, prose
    assert prose.get(".contents", 0) >= 1.1, prose

    code_blocks = _scss_blocks(code)
    seen = {}
    for sel, body, _open, _close in code_blocks:
        name = sel.strip()
        if name not in {"pre.fragment", "&.line", "summary"}:
            continue
        size = _rem_font_size(body)
        if size is None:
            continue
        assert size >= 0.9, f"{name} is {size}rem"
        seen[name] = size
    assert set(seen) >= {"pre.fragment", "&.line", "summary"}, seen

    table_size = None
    td_sizes = []
    for sel, body, open_i, close_i in typo_blocks:
        if _compact_selector(sel) == "table.markdownTable,table.doxtable,table.fieldtable":
            table_size = _rem_font_size(body)
        parents = " ".join(_parent_selectors(typo_blocks, open_i, close_i))
        if not any(token in parents for token in ("markdownTable", "doxtable", "fieldtable")):
            continue
        bits = [re.sub(r"\s+", " ", bit).strip() for bit in sel.split(",")]
        size = _rem_font_size(body)
        if size is None or "td" not in bits:
            continue
        td_sizes.append(size)
        assert size >= 0.9, f"{sel.strip()} is {size}rem"
    assert table_size is not None and table_size >= 0.9, table_size
    assert td_sizes, "table td font-size missing"


def test_v031_heading_anchor_has_no_hash_pseudo():
    """header.html already paints ICON_LINK inside .heading-anchor."""
    typo = (SCSS_ROOT / "_typography.scss").read_text(encoding="utf-8")
    header = HEADER.read_text(encoding="utf-8")
    assert "ICON_LINK" in header
    assert "heading-anchor" in header
    stripped = _strip_scss_comments(typo)
    assert not re.search(r"content\s*:\s*[\"']#", stripped), stripped
    blocks = _scss_blocks(typo)
    for sel, body, open_i, close_i in blocks:
        chain = " ".join(_parent_selectors(blocks, open_i, close_i) + [sel])
        if "heading-anchor" in chain and "before" in chain:
            assert not re.search(r"content\s*:\s*[\"']#", _depth0_text(body)), chain


def test_v031_code_details_summary_list_style_none():
    """Hide the native disclosure marker so the custom triangle is the only one."""
    code = (SCSS_ROOT / "_code.scss").read_text(encoding="utf-8")
    blocks = _scss_blocks(code)
    found = False
    for sel, body, open_i, close_i in blocks:
        parents = " ".join(_parent_selectors(blocks, open_i, close_i))
        if "code-details" not in parents or sel.strip() != "summary":
            continue
        assert re.search(r"list-style\s*:\s*none\b", _depth0_text(body)), body
        found = True
    assert found, ".code-details summary must set list-style: none"


def test_v031_inline_badge_images_are_not_forced_block():
    """Shields inside links, headings, and badge rows stay inline-block."""
    base = (SCSS_ROOT / "_base.scss").read_text(encoding="utf-8")
    inline = False
    for sel, body, _open, _close in _scss_blocks(base):
        if "img" not in sel and "svg" not in sel:
            continue
        if not re.search(r"display\s*:\s*inline-block", _depth0_text(body)):
            continue
        if any(
            token in sel
            for token in (" a", "a,", "h1", ".title", "doxyyoda-badges", "headertitle", "aria-label")
        ):
            inline = True
    assert inline, "inline badge images must set display: inline-block"


def test_v031_hero_and_metrics_are_active():
    """Hero and metric rules ship through main.scss, not an unused partial."""
    main = (SCSS_ROOT / "main.scss").read_text(encoding="utf-8")
    assert re.search(r'@use\s+"hero"\s*;', main)
    paths = _active_scss_paths()
    hero_paths = [path for path in paths if path.name == "_hero.scss"]
    assert hero_paths, "main.scss must @use hero"
    hero = hero_paths[0].read_text(encoding="utf-8")
    for token in (
        ".doxyyoda-hero",
        ".doxyyoda-hero__media",
        ".doxyyoda-metrics",
        ".doxyyoda-metric__value",
        ".doxyyoda-metric__label",
    ):
        assert token in hero, token
    blob = "\n".join(path.read_text(encoding="utf-8") for path in paths)
    assert ".doxyyoda-hero" in blob
    assert ".doxyyoda-metrics" in blob


def test_v031_header_loads_snapper_sembr():
    """Snapper sembr.js is deferred in header.html so footer .sembr-toggle works."""
    header = HEADER.read_text(encoding="utf-8")
    assert '<script defer src="https://snapper.turtletech.us/sembr.js"></script>' in header


def test_header_declares_color_scheme_and_embeds_webmcp():
    """header.html declares color-scheme and embeds src/js/webmcp.js verbatim."""
    header = HEADER.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert '<meta name="color-scheme" content="light dark"/>' in header
    assert WEBMCP_JS.is_file(), WEBMCP_JS
    js = WEBMCP_JS.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    assert js in header, "header.html must embed src/js/webmcp.js verbatim"
    script = f"""
const m = require({WEBMCP_JS.as_posix()!r});
const assert = (c, msg) => {{ if (!c) {{ console.error(msg); process.exit(1); }} }};
const registered = [];
const unregistered = [];
let pagehideHandler = null;
const doc = {{
  title: "doxyYoda: Geometry",
  querySelector(sel) {{
    if (sel.indexOf('meta[name="description"]') !== -1) {{
      return {{ getAttribute: () => "Modern CSS Grid theme" }};
    }}
    if (sel.indexOf('link[rel="canonical"]') !== -1) {{
      return {{ href: "https://doxyyoda.rgoswami.me/topics.html" }};
    }}
    if (sel.indexOf('link[rel="alternate"]') !== -1) {{
      return {{ href: "https://doxyyoda.rgoswami.me/llms.txt" }};
    }}
    if (sel.indexOf('link[rel="service-doc"]') !== -1) {{
      return {{ href: "https://doxyyoda.rgoswami.me/.well-known/agent-skills/index.json" }};
    }}
    return {{ textContent: "Topics" }};
  }},
  querySelectorAll(sel) {{
    if (sel.indexOf("#nav-tree") !== -1) {{
      return [
        {{ getAttribute: () => "topics.html", textContent: "Topics" }},
        {{ getAttribute: () => "https://external.example/", textContent: "External" }},
        {{ getAttribute: () => "#local", textContent: "Hash" }},
      ];
    }}
    return [
      {{ id: "sec1", tagName: "H2", textContent: "Overview" }},
    ];
  }},
}};
const loc = {{ href: "https://doxyyoda.rgoswami.me/topics.html", origin: "https://doxyyoda.rgoswami.me" }};
const nav = {{
  modelContext: {{
    registerTool(tool, opts) {{
      registered.push({{ tool, opts }});
      return () => unregistered.push(tool.name);
    }},
  }},
}};
const win = {{
  addEventListener(type, fn) {{
    if (type === "pagehide") pagehideHandler = fn;
  }},
}};
const teardown = m.registerDoxyYodaWebMcp(nav, doc, win, loc);
assert(typeof teardown === "function", "teardown returned");
assert(registered.length === 3, "three read-only tools registered");
const names = registered.map((r) => r.tool.name);
assert(names.includes("get_documentation_overview"), "overview tool");
assert(names.includes("list_documentation_pages"), "list pages tool");
assert(names.includes("get_current_page_sections"), "sections tool");
assert(registered.every((r) => r.tool.annotations && r.tool.annotations.readOnlyHint === true), "read-only hints");
const overview = registered[0].tool.execute();
assert(overview.title === "doxyYoda: Geometry", "overview title");
assert(overview.agent_skills.endsWith("/.well-known/agent-skills/index.json"), "agent skills url");
const pages = registered[1].tool.execute({{ limit: 10 }});
assert(pages.total === 1 && pages.pages[0].url === "https://doxyyoda.rgoswami.me/topics.html", "same-origin filter");
const sections = registered[2].tool.execute();
assert(sections.sections.length === 1 && sections.sections[0].id === "sec1", "section outline");
assert(typeof pagehideHandler === "function", "pagehide wired");
pagehideHandler();
assert(unregistered.length === 3, "teardown unregisters all tools");
console.log("webmcp ok");
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "webmcp ok" in r.stdout


def test_demo_discovery_and_security_artifacts():
    """Demo ships robots Content-Signal, Agent Skills v0.2.0 with SHA-256, and signed security.txt."""
    robots = (ROOT / "demo" / "robots.txt").read_text(encoding="utf-8")
    assert "Content-Signal:" in robots
    assert "Sitemap: https://doxyyoda.rgoswami.me/sitemap.xml" in robots

    idx_path = ROOT / "demo" / ".well-known" / "agent-skills" / "index.json"
    assert idx_path.is_file(), idx_path
    idx = json.loads(idx_path.read_text(encoding="utf-8"))
    assert idx["$schema"] == "https://schemas.agentskills.io/discovery/0.2.0/schema.json"
    assert idx["skills"], "skills list empty"
    skill = idx["skills"][0]
    assert skill["type"] == "skill-md"
    skill_md = ROOT / "demo" / skill["url"].lstrip("/")
    assert skill_md.is_file(), skill_md
    digest = "sha256:" + hashlib.sha256(skill_md.read_bytes()).hexdigest()
    assert skill["digest"] == digest, f"digest mismatch: {skill['digest']} != {digest}"

    sec_path = ROOT / "demo" / ".well-known" / "security.txt"
    assert sec_path.is_file(), sec_path
    sec = sec_path.read_text(encoding="utf-8")
    assert "-----BEGIN PGP SIGNED MESSAGE-----" in sec
    assert "Hash: SHA512" in sec
    assert "-----BEGIN PGP SIGNATURE-----" in sec
    assert "Canonical: https://doxyyoda.rgoswami.me/.well-known/security.txt" in sec
    assert "Expires:" in sec


def test_release_and_action_expose_self_hosted_fonts():
    """Release tarball and GitHub Action expose bundled WOFF2 fonts."""
    pixi = (ROOT / "pixi.toml").read_text(encoding="utf-8")
    assert "cp -r src/styles/fonts doxyYoda/fonts" in pixi
    action = (ROOT / "action.yml").read_text(encoding="utf-8")
    assert "fonts=${dest}/fonts" in action


if __name__ == "__main__":
    # Minimal runner without pytest dependency
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as exc:
                failed += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failed else 0)
