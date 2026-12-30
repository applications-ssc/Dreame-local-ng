#!/usr/bin/env python3
"""Versionsnummer in config.yaml und main.py gemeinsam erhoehen.

    python tools/bump_version.py [patch|minor|major]
    python tools/bump_version.py --since <commit>   # Patch, aber nur wenn die Version seither gleich blieb

Die zweite Form nutzt .github/workflows/version.yml nach jedem Merge auf main.
"""
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "dreame_local/config.yaml"
FILES = {
    CONFIG: re.compile(r'^(version: ")(\d+)\.(\d+)\.(\d+)(")', re.M),
    "dreame_local/app/main.py": re.compile(r'^(VERSION = ")(\d+)\.(\d+)\.(\d+)(")', re.M),
}
PARTS = ("major", "minor", "patch")
Version = tuple[int, ...]


def parse(text: str, pattern: re.Pattern[str]) -> Version:
    found = pattern.search(text)
    if not found:
        raise SystemExit("Versionsnummer nicht gefunden")
    return tuple(int(x) for x in found.group(2, 3, 4))


def bumped(version: Version, part: str) -> Version:
    i = PARTS.index(part)
    return (*version[:i], version[i] + 1, *(0 for _ in version[i + 1:]))


def current(root: Path = ROOT) -> Version:
    """Hoechste der beiden Angaben, falls sie nach einem Merge auseinanderliegen."""
    return max(parse((root / name).read_text(encoding="utf-8"), pattern) for name, pattern in FILES.items())


def write(version: Version, root: Path = ROOT) -> None:
    text = ".".join(map(str, version))
    for name, pattern in FILES.items():
        path = root / name
        path.write_text(pattern.sub(rf"\g<1>{text}\g<5>", path.read_text(encoding="utf-8"), count=1), encoding="utf-8")


def version_at(commit: str, root: Path = ROOT) -> Version:
    shown = subprocess.run(["git", "show", f"{commit}:{CONFIG}"], cwd=root, check=True, capture_output=True, text=True)
    return parse(shown.stdout, FILES[CONFIG])


def main() -> None:
    args = argparse.ArgumentParser(description="Versionsnummer erhöhen")
    args.add_argument("part", nargs="?", choices=PARTS, default="patch")
    args.add_argument("--since", metavar="COMMIT", help="nur erhöhen, wenn die Version seit diesem Commit gleich blieb")
    opts = args.parse_args()
    version = current()
    if opts.since is None or version_at(opts.since) >= version:
        version = bumped(version, opts.part)
        write(version)
    print(".".join(map(str, version)))


if __name__ == "__main__":
    main()
