#!/usr/bin/env python3
"""Doxygen input filter: pass source through, and note a missing theme sheet.

pixi run demo depends on compile, which writes src/styles/doxyYoda.css.
A bare `doxygen demo/Doxyfile` does not. Fonts are @import rules inside that
sheet, not files pixi downloads. Print the note once per doxygen process.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "src" / "styles" / "doxyYoda.css"
NOTE = """\
doxyYoda: missing src/styles/doxyYoda.css
The theme layout and fonts are not a pixi copy or download step.
src/styles/scss/_fonts.scss only @imports Fraunces, Source Sans 3,
Source Serif 4, and Hack, and those rules exist only after Sass runs.
Doxygen 1.9.1 is unsupported. Use Doxygen 1.17 or newer, then:
  sass src/styles/scss/main.scss src/styles/doxyYoda.css
  doxygen demo/Doxyfile
pixi run demo runs the sass command because demo depends on compile.
pixi run serve depends on demo and only starts http.server.
"""


def note_once() -> None:
    if CSS.is_file():
        return
    stamp_dir = ROOT / "demo" / "build"
    stamp_dir.mkdir(parents=True, exist_ok=True)
    stamp = stamp_dir / f".asset-note-{os.getppid()}"
    try:
        fd = os.open(stamp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return
    try:
        os.write(fd, b"noted\n")
    finally:
        os.close(fd)
    sys.stderr.write(NOTE)
    sys.stderr.flush()


def main() -> int:
    note_once()
    if len(sys.argv) > 1:
        data = Path(sys.argv[1]).read_bytes()
    else:
        data = sys.stdin.buffer.read()
    sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
