"""Attach reader tools, SEO metadata, single-H1 outlines, and sitemap to the demo."""

import html
import json
import os
import re
import shutil
from pathlib import Path

DEMO = Path(__file__).resolve().parent
ROOT = DEMO.parent
SITE = DEMO / "build" / "html"
BASE_URL = "https://doxyyoda.rgoswami.me/"
SITE_NAME = "doxyYoda"
OG_IMAGE = BASE_URL + "og-card.png"
OG_IMAGE_ALT = "doxyYoda modern CSS Grid Doxygen theme"
HOME_DESC = (
    "Modern CSS Grid and Sass theme for Doxygen 1.17+ with a fog-over-fen "
    "palette, dark mode, foldable code blocks, and MathJax 3."
)
TRACKER = '<script defer src="https://antics-api.turtletech.us/antics.js"></script>'
READER = '<script defer src="https://snapper.turtletech.us/sembr.js"></script>'
ATTRIBUTION = '<div class="doxyyoda-attrib"'
CONTENT_END = "</div><!-- doc-content -->"
REDIRECT = re.compile(r"""http-equiv=["']?refresh\b""", re.I)
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.I | re.S)
HEADER_TITLE_RE = re.compile(
    r'(<div class="headertitle">)\s*<div class="title">(.*?)</div>\s*(</div>)',
    re.S,
)
DOXSECTION_H1_RE = re.compile(
    r'<h1(\s+class="doxsection"[^>]*)>(.*?)</h1>',
    re.S | re.I,
)
FIRST_PARA_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S | re.I)
TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: str) -> str:
    return " ".join(html.unescape(TAG_RE.sub(" ", raw)).split())


def _canonical_for(rel: str) -> str:
    if rel == "index.html":
        return BASE_URL
    return BASE_URL + rel


def _description_for(rel: str, title: str, text: str) -> str:
    if rel == "index.html":
        return HOME_DESC
    contents_idx = text.find('<div class="contents">')
    body = text[contents_idx:] if contents_idx != -1 else text
    for match in FIRST_PARA_RE.finditer(body):
        candidate = _clean_text(match.group(1))
        if len(candidate) >= 45:
            if len(candidate) > 158:
                candidate = candidate[:155].rsplit(" ", 1)[0] + "..."
            return candidate
    fallback = f"{title} in the doxyYoda Doxygen theme demo."
    return fallback[:158]


def _seo_head(rel: str, title: str, desc: str) -> str:
    canonical = _canonical_for(rel)
    e_title = html.escape(title, quote=True)
    e_desc = html.escape(desc, quote=True)
    e_url = html.escape(canonical, quote=True)
    e_img = html.escape(OG_IMAGE, quote=True)
    e_alt = html.escape(OG_IMAGE_ALT, quote=True)
    lines = [
        f'<meta name="description" content="{e_desc}">',
        f'<link rel="canonical" href="{e_url}">',
        '<link rel="alternate" type="text/markdown" href="/llms.txt">',
        '<link rel="service-doc" type="application/json" href="/.well-known/agent-skills/index.json">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:site_name" content="{SITE_NAME}">',
        f'<meta property="og:title" content="{e_title}">',
        f'<meta property="og:description" content="{e_desc}">',
        f'<meta property="og:url" content="{e_url}">',
        f'<meta property="og:image" content="{e_img}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{e_alt}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e_title}">',
        f'<meta name="twitter:description" content="{e_desc}">',
        f'<meta name="twitter:image" content="{e_img}">',
        f'<meta name="twitter:image:alt" content="{e_alt}">',
    ]
    if rel == "index.html":
        ld = {
            "@context": "https://schema.org",
            "@type": "SoftwareSourceCode",
            "name": SITE_NAME,
            "description": HOME_DESC,
            "url": BASE_URL,
            "codeRepository": "https://github.com/HaoZeke/doxyYoda",
            "programmingLanguage": ["SCSS", "CSS", "JavaScript"],
            "image": OG_IMAGE,
            "license": "https://www.apache.org/licenses/LICENSE-2.0",
        }
        lines.append(
            '<script type="application/ld+json">'
            + json.dumps(ld, ensure_ascii=True)
            + "</script>"
        )
    return "\n".join(lines) + "\n"


def _normalize_headings(text: str) -> str:
    text = DOXSECTION_H1_RE.sub(r"<h2\1>\2</h2>", text)
    if "<h1" not in text.lower():
        text = HEADER_TITLE_RE.sub(r'\1<h1 class="title">\2</h1>\3', text, count=1)
    return text


def _write_sitemap(urls: list[str]) -> None:
    entries = "\n".join(
        f"  <url><loc>{html.escape(u, quote=True)}</loc></url>"
        for u in sorted(set(urls))
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}\n"
        "</urlset>\n"
    )
    (SITE / "sitemap.xml").write_text(xml, encoding="utf-8")


def main() -> None:
    head = (DEMO / "reader-head.html").read_text(encoding="utf-8")
    footer = (DEMO / "reader-controls.html").read_text(encoding="utf-8")
    assets = SITE / "badges"
    shutil.copytree(DEMO / "badges", assets, dirs_exist_ok=True)
    fonts_src = ROOT / "src" / "styles" / "fonts"
    if fonts_src.is_dir():
        shutil.copytree(fonts_src, SITE / "fonts", dirs_exist_ok=True)
    well_known_src = DEMO / ".well-known"
    if well_known_src.is_dir():
        shutil.copytree(well_known_src, SITE / ".well-known", dirs_exist_ok=True)
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    og_src = DEMO / "og-card.png"
    if og_src.is_file():
        shutil.copy2(og_src, SITE / "og-card.png")
    pages = 0
    sitemap_urls: list[str] = []
    for page in sorted(SITE.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        if REDIRECT.search(text) or TRACKER not in text:
            continue
        for marker in (TRACKER, READER, ATTRIBUTION, CONTENT_END):
            if text.count(marker) != 1:
                raise ValueError(f"unexpected theme structure in {page}")
        rel = page.relative_to(SITE).as_posix()
        title_match = TITLE_RE.search(text)
        title = _clean_text(title_match.group(1)) if title_match else SITE_NAME
        desc = _description_for(rel, title, text)
        seo = _seo_head(rel, title, desc)
        base = Path(os.path.relpath(assets, page.parent)).as_posix()
        controls = footer.replace("@badges@", base)
        text = text.replace(TRACKER, seo + head).replace(READER, "")
        text = _normalize_headings(text)
        text = text.replace(CONTENT_END, controls + CONTENT_END)
        page.write_text(text, encoding="utf-8")
        if not rel.startswith("search/"):
            sitemap_urls.append(_canonical_for(rel))
        pages += 1
    if not pages:
        raise ValueError("no demo pages found")
    _write_sitemap(sitemap_urls)
    print(f"Published reader controls and SEO metadata on {pages} demo pages")


if __name__ == "__main__":
    main()
