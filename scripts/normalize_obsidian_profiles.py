#!/usr/bin/env python3
"""Normalize Research Group profile notes before issue sync."""

from __future__ import annotations

import argparse
from pathlib import Path


DEFAULT_VAULT = Path(
    "/Users/zephyr.u/Library/Mobile Documents/iCloud~md~obsidian/Documents/ASIC"
)
GROUP_DIR = "Research Group"
EXCLUDED_PROFILES = {"Group Updates.md", "0-Group Updates.md", "Zephyr.md"}
INFO_PREFIXES = (
    "- **Email**:",
    "- **Past Tapeout**:",
    "- **Upcoming Tapeout**:",
)
SECTION_HEADINGS = {"## Info", "## Current Status", "## Tasks"}


def profile_paths(vault: Path) -> list[Path]:
    group_path = vault / GROUP_DIR
    return sorted(
        path
        for path in group_path.glob("*.md")
        if path.name not in EXCLUDED_PROFILES
    )


def split_legacy(lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    info: list[str] = []
    status: list[str] = []
    tasks: list[str] = []
    current_section: str | None = None

    for raw_line in lines:
        line = raw_line.rstrip()
        if not line:
            continue
        if line in SECTION_HEADINGS:
            current_section = line
            continue
        if line.startswith("## "):
            current_section = None
            continue
        if current_section == "## Info":
            info.append(line)
        elif current_section == "## Current Status":
            status.append(line)
        elif current_section == "## Tasks":
            tasks.append(line)
        elif line.startswith(INFO_PREFIXES):
            info.append(line)
        elif line.startswith("- "):
            status.append(line)

    return dedupe(info), dedupe(status), dedupe(tasks)


def dedupe(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for line in lines:
        if line not in seen:
            result.append(line)
            seen.add(line)
    return result


def normalize_text(text: str) -> str:
    lines = text.splitlines()
    title = next((line for line in lines if line.startswith("# ")), None)
    updated = next((line for line in lines if line.startswith("**Updated**:")), None)
    if title is None:
        raise ValueError("profile note is missing a level-1 title")
    if updated is None:
        raise ValueError(f"{title} is missing an Updated line")

    title_index = lines.index(title)
    updated_index = lines.index(updated)
    body_lines = lines[max(title_index, updated_index) + 1 :]
    info, status, tasks = split_legacy(body_lines)

    output = [title, "", updated, "", "## Info"]
    output.extend(info or ["- **Email**: N.A.", "- **Past Tapeout**: N.A.", "- **Upcoming Tapeout**: N.A."])
    output.extend(["", "## Current Status"])
    output.extend(status or ["- N.A."])
    output.extend(["", "## Tasks"])
    output.extend(tasks)
    return "\n".join(output).rstrip() + "\n"


def normalize(vault: Path, dry_run: bool) -> int:
    changed: list[Path] = []
    for path in profile_paths(vault):
        old_text = path.read_text(encoding="utf-8")
        new_text = normalize_text(old_text)
        if old_text != new_text:
            changed.append(path)
            if not dry_run:
                path.write_text(new_text, encoding="utf-8")

    if changed:
        verb = "Would normalize" if dry_run else "Normalized"
        print(f"{verb} {len(changed)} profile notes:")
        for path in changed:
            print(f"- {path}")
    else:
        print("No profile normalization changes needed.")
    if dry_run:
        print("Dry run only; no files changed.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return normalize(args.vault, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
