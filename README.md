# doxyYoda

A CSS Grid and Sass theme for Doxygen 1.17+ with a fog-over-fen palette, dark mode, foldable inline code, and MathJax 3 support.

Live demo: [doxyyoda.rgoswami.me](https://doxyyoda.rgoswami.me/)

## Features

- CSS Grid layout compiled with Dart Sass.
- Automatic and manual dark mode with `prefers-color-scheme` and `localStorage` persistence.
- Foldable inline code blocks with one-click copy buttons.
- MathJax 3 and Doxygen 1.17+ Mermaid diagram support.
- Sticky translucent header bar, section table of contents sidebar, and mobile navigation drawer.
- Web Content Accessibility Guidelines (WCAG) 2.2 AA contrast on fog-over-fen surfaces.

## Quick start

```bash
git clone https://github.com/HaoZeke/doxyYoda
cd doxyYoda
pixi run demo
pixi run serve
```

Doxygen 1.17 or newer works with this theme; Doxygen 1.9.1 does not.

## Configuration

```conf
HTML_HEADER            = "doxyYoda/src/html/header.html"
HTML_FOOTER            = "doxyYoda/src/html/footer.html"
HTML_EXTRA_STYLESHEET  = "doxyYoda/src/styles/doxyYoda.css"
LAYOUT_FILE            = "doxyYoda/src/xml/doxyYoda.xml"
```

See [readme.org](readme.org) for full architecture notes, consumer header slots, and GitHub Action options.

## License

Apache License 2.0. See [LICENSE](LICENSE).
