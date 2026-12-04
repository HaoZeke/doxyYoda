"""Contract tests for doxyYoda shipped templates, docs, and theme preference logic.

These tests drive real repo files (not reimplemented fixtures). Run from repo root:
  python -m pytest tests/ -q
  # or: python tests/test_theme_contracts.py
"""
from __future__ import annotations

import json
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
    assert "Fraunces" in fonts
    assert "Source+Serif+4" in fonts
    assert "Source+Sans+3" in fonts
    vars_scss = (ROOT / "src" / "styles" / "scss" / "_variables.scss").read_text(encoding="utf-8")
    assert "Fraunces" in vars_scss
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
