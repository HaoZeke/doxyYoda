---
name: doxyyoda-theme
description: Integrate, customize, and verify the doxyYoda CSS Grid Doxygen 1.17+ theme with self-hosted Atkinson Hyperlegible Next and JetBrains Mono fonts, fog-over-fen light/dark tokens, and read-only WebMCP tools.
---

# doxyYoda Doxygen Theme

Use this skill when integrating or customizing `doxyYoda` on a C, C++, or Fortran Doxygen 1.17+ documentation site.

## Entry points

- Demo site: https://doxyyoda.rgoswami.me/
- Source repository: https://github.com/HaoZeke/doxyYoda
- Summary index: https://doxyyoda.rgoswami.me/llms.txt
- Full reference: https://doxyyoda.rgoswami.me/llms-full.txt
- Security policy: https://doxyyoda.rgoswami.me/.well-known/security.txt

## Required Doxyfile settings

- Require Doxygen 1.17 or newer (Doxygen 1.9.1 is unsupported).
- Leave `HTML_STYLESHEET` unset; set `HTML_HEADER`, `HTML_FOOTER`, `HTML_EXTRA_STYLESHEET`, and `LAYOUT_FILE` from the release tarball or `HaoZeke/doxyYoda` GitHub Action outputs.
- Keep `GENERATE_TREEVIEW = YES` and `FULL_SIDEBAR = NO` so `#side-nav` occupies the CSS Grid sidebar track.
- Copy the bundled `fonts/` directory (Atkinson Hyperlegible Next + JetBrains Mono WOFF2, OFL-1.1) into the generated HTML output root (`html/fonts/`) or pass its `.woff2` files via `HTML_EXTRA_FILES`.

## Built-in capabilities

- Fog-over-fen WCAG 2.2 AA light and dark palettes with `<meta name="color-scheme" content="light dark">`.
- Self-hosted variable WOFF2 typography with zero third-party font CDN requests.
- Consumer slots `<!-- doxyyoda:head-extra -->` and `<!-- doxyyoda:title-links -->`.
- Embedded read-only W3C WebMCP tools (`get_documentation_overview`, `list_documentation_pages`, `get_current_page_sections`) with `pagehide` teardown.
