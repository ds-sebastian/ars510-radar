#!/usr/bin/env python3
"""Fail when a relative markdown link (or heading anchor) anywhere in the repo does not resolve."""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", ".ruff_cache", ".pytest_cache", "__pycache__", "ars510.egg-info"}


def github_slug(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"`+", "", s)
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r" ", "-", s)
    return s


def heading_anchors(md: Path) -> set[str]:
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    in_fence = False
    for line in md.read_text().splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^#{1,6}\s+(.*)$", line)
        if not m:
            continue
        slug = github_slug(m.group(1))
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        anchors.add(slug if n == 0 else f"{slug}-{n}")
    return anchors


def all_markdown_files() -> list[Path]:
    return sorted(
        p for p in REPO.rglob("*.md")
        if not any(part in SKIP_DIRS for part in p.relative_to(REPO).parts)
    )


def main() -> int:
    bad = []
    anchor_cache: dict[Path, set[str]] = {}
    for md in all_markdown_files():
        text = md.read_text()
        for raw_target in re.findall(r"\]\(([^)\s]+)\)", text):
            if raw_target.startswith(("http://", "https://", "mailto:")):
                continue
            file_part, _, anchor = raw_target.partition("#")
            target = (md.parent / file_part).resolve() if file_part else md.resolve()
            if not target.exists():
                bad.append(f"{md.relative_to(REPO)}: missing target {raw_target}")
                continue
            if anchor and target.is_file() and target.suffix.lower() == ".md":
                if target not in anchor_cache:
                    anchor_cache[target] = heading_anchors(target)
                if anchor not in anchor_cache[target]:
                    bad.append(f"{md.relative_to(REPO)}: missing anchor #{anchor} in {target.relative_to(REPO)}")
    print("\n".join(bad) or "all links resolve")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
