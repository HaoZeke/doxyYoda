"""Attach this site's reader tools only to the generated demo."""

import os
import re
import shutil
from pathlib import Path

DEMO = Path(__file__).resolve().parent
SITE = DEMO / "build" / "html"
TRACKER = '<script defer src="https://antics-api.turtletech.us/antics.js"></script>'
READER = '<script defer src="https://snapper.turtletech.us/sembr.js"></script>'
ATTRIBUTION = '<div class="doxyyoda-attrib"'
CONTENT_END = "</div><!-- doc-content -->"
REDIRECT = re.compile(r"""http-equiv=["']?refresh\b""", re.I)


def main() -> None:
    head = (DEMO / "reader-head.html").read_text(encoding="utf-8")
    footer = (DEMO / "reader-controls.html").read_text(encoding="utf-8")
    assets = SITE / "badges"
    shutil.copytree(DEMO / "badges", assets, dirs_exist_ok=True)
    pages = 0
    for page in SITE.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        if REDIRECT.search(text) or TRACKER not in text:
            continue
        for marker in (TRACKER, READER, ATTRIBUTION, CONTENT_END):
            if text.count(marker) != 1:
                raise ValueError(f"unexpected theme structure in {page}")
        base = Path(os.path.relpath(assets, page.parent)).as_posix()
        controls = footer.replace("@badges@", base)
        text = text.replace(TRACKER, head).replace(READER, "")
        # A direct child of the outer grid can land behind the sticky tree.
        text = text.replace(CONTENT_END, controls + CONTENT_END)
        page.write_text(text, encoding="utf-8")
        pages += 1
    if not pages:
        raise ValueError("no demo pages found")
    print(f"Published reader controls on {pages} demo pages")


if __name__ == "__main__":
    main()
