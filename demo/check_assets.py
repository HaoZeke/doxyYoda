#!/usr/bin/env python3
"""Doxygen input filter: pass source through, and note a missing theme sheet.

pixi run demo depends on compile, which writes src/styles/doxyYoda.css.
A bare `doxygen demo/Doxyfile` does not. Self-hosted WOFF2 fonts live in
src/styles/fonts/ and are referenced by @font-face rules inside that compiled
sheet. Doxygen runs this filter once per input file, each time under a new
shell. The note is printed once per doxygen process and the demo/build output
directory.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "src" / "styles" / "doxyYoda.css"
OUT = (ROOT / "demo" / "build").resolve()
SHELLS = {"sh", "bash", "dash", "zsh", "ksh", "ash"}
NOTE = """\
doxyYoda: missing src/styles/doxyYoda.css
The theme stylesheet must be compiled from SCSS before Doxygen runs.
src/styles/scss/_fonts.scss declares self-hosted @font-face rules for
Atkinson Hyperlegible Next and JetBrains Mono from src/styles/fonts/.
Doxygen 1.9.1 is unsupported. Use Doxygen 1.17 or newer, then:
  sass src/styles/scss/main.scss src/styles/doxyYoda.css
  doxygen demo/Doxyfile
pixi run demo runs the sass command because demo depends on compile.
pixi run serve depends on demo and only starts http.server.
"""


def _proc_identity(pid: int) -> tuple[int, str, str]:
    text = Path(f"/proc/{pid}/status").read_text(encoding="utf-8", errors="replace")
    ppid = 0
    name = ""
    for line in text.splitlines():
        if line.startswith("PPid:"):
            ppid = int(line.split()[1])
        elif line.startswith("Name:"):
            name = line.split()[-1]
    raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    fields = raw[raw.rfind(")") + 2 :].split()
    start = fields[19] if len(fields) > 19 else ""
    return ppid, name, start


def _ps_identity(pid: int) -> tuple[int, str, str] | None:
    try:
        out = subprocess.check_output(
            ["ps", "-p", str(pid), "-o", "ppid=,comm=,lstart="],
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    parts = out.strip().split(None, 2)
    if len(parts) < 2:
        return None
    try:
        ppid = int(parts[0])
    except ValueError:
        return None
    start = parts[2].strip() if len(parts) > 2 else ""
    return ppid, parts[1], start


def _identity(pid: int) -> tuple[int, str, str] | None:
    if Path(f"/proc/{pid}/status").is_file():
        try:
            return _proc_identity(pid)
        except (OSError, ValueError, IndexError):
            return None
    return _ps_identity(pid)


def _build_token() -> str:
    """Doxygen's pid and start time, plus the demo/build directory.

    Doxygen popen(3)s this filter under a new shell for every input file.
    The shell's parent is doxygen, so every file in one run shares a stamp.
    """
    pid = os.getppid()
    start = ""
    info = _identity(pid)
    if info is not None:
        ppid, name, start = info
        # ppid 0 is the kernel's swapper/idle task, never a real parent to
        # walk to; ppid 1 is a legitimate doxygen pid inside a container.
        if os.path.basename(name) in SHELLS and ppid > 0:
            parent = _identity(ppid)
            if parent is not None:
                pid = ppid
                start = parent[2]
    raw = f"{pid}-{start}-{OUT}"
    return hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:16]


def _write_note() -> None:
    sys.stderr.write(NOTE)
    sys.stderr.flush()


def note_missing() -> None:
    if CSS.is_file():
        return
    try:
        stamp = Path(tempfile.gettempdir()) / f"doxyYoda-css-note-{_build_token()}"
        fd = os.open(stamp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        os.close(fd)
    except FileExistsError:
        return
    except OSError:
        _write_note()
        return
    _write_note()


def main() -> int:
    note_missing()
    if len(sys.argv) > 1:
        data = Path(sys.argv[1]).read_bytes()
    else:
        data = sys.stdin.buffer.read()
    sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
