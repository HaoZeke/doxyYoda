#!/usr/bin/env python3
"""Fail if any external GitHub Actions uses: reference is not pinned to a 40-char commit SHA."""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGETS = sorted(
    list((ROOT / ".github" / "workflows").glob("*.y*ml"))
    + list((ROOT / ".github" / "actions").glob("**/action.y*ml"))
)
USES_RE = re.compile(r"^\s*(?:-\s*)?uses:\s*([^\s#]+)\s*(?:#.*)?$")
USES_ONLY_RE = re.compile(r"^\s*(?:-\s*)?uses:\s*$")
SHA_RE = re.compile(r"@[0-9a-f]{40}$")


def main() -> int:
    errors: list[str] = []
    for path in TARGETS:
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, start=1):
            m = USES_RE.match(line)
            if m:
                ref = m.group(1).strip("'\"")
            elif USES_ONLY_RE.match(line) and idx < len(lines):
                ref = lines[idx].strip().split()[0].strip("'\"")
            else:
                continue
            if ref.startswith("./") or ref.startswith("docker://"):
                continue
            if not SHA_RE.search(ref):
                errors.append(f"{path.relative_to(ROOT)}:{idx}: unpinned uses: {ref}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"All external workflow/action refs pinned to 40-char SHAs across {len(TARGETS)} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
