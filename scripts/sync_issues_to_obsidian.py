#!/usr/bin/env python3
"""Sync GitHub issues created from Teams into Obsidian student profile notes."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable


DEFAULT_REPO = "Zephyr-U/Teams"
DEFAULT_VAULT = Path(
    "/Users/zephyr.u/Library/Mobile Documents/iCloud~md~obsidian/Documents/ASIC"
)
GROUP_DIR = "Research Group"
EXCLUDED_PROFILES = {"Group Updates.md", "0-Group Updates.md", "Zephyr.md"}
ISSUE_FIELDS = (
    "number,title,state,stateReason,createdAt,closedAt,author,assignees,url,body"
)
TEAMS_LINK_RE = re.compile(r"https://teams\.microsoft\.com/[^\s)>\]]+")


@dataclass(frozen=True)
class Issue:
    repo: str
    number: int
    title: str
    state: str
    state_reason: str | None
    created_at: str
    url: str
    body: str
    assignees: list[str]

    @property
    def marker(self) -> str:
        return f"<!-- github-issue: {self.repo}#{self.number} -->"

    @property
    def normalized_status(self) -> str | None:
        if self.state == "OPEN":
            return "Open"
        if self.state == "CLOSED" and self.state_reason == "COMPLETED":
            return "Completed"
        if self.state == "CLOSED" and self.state_reason == "NOT_PLANNED":
            return None
        return self.state.title()


def run_gh(repo: str, limit: int) -> list[Issue]:
    cmd = [
        "gh",
        "issue",
        "list",
        "--repo",
        repo,
        "--state",
        "all",
        "--limit",
        str(limit),
        "--json",
        ISSUE_FIELDS,
    ]
    try:
        completed = subprocess.run(cmd, check=True, text=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        print(exc.stderr.strip() or str(exc), file=sys.stderr)
        raise SystemExit(exc.returncode) from exc
    raw_issues = json.loads(completed.stdout)
    return [
        Issue(
            repo=repo,
            number=item["number"],
            title=item["title"],
            state=item["state"],
            state_reason=item.get("stateReason"),
            created_at=item["createdAt"],
            url=item["url"],
            body=item.get("body") or "",
            assignees=[a.get("login", "") for a in item.get("assignees", [])],
        )
        for item in raw_issues
    ]


def profile_paths(vault: Path) -> list[Path]:
    group_path = vault / GROUP_DIR
    return sorted(
        path
        for path in group_path.glob("*.md")
        if path.name not in EXCLUDED_PROFILES
    )


def issue_text(issue: Issue) -> str:
    return f"{issue.title}\n{issue.body}".casefold()


def content_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9-]{2,}", text.casefold())
    stop = {
        "and",
        "the",
        "for",
        "with",
        "review",
        "working",
        "literature",
        "requested",
        "deadline",
        "extension",
        "updated",
        "upcoming",
        "tapeout",
    }
    return {word for word in words if word not in stop}


def infer_profile(issue: Issue, profiles: Iterable[Path]) -> tuple[Path | None, str]:
    text = issue_text(issue)
    if issue.assignees:
        assignee_blob = " ".join(issue.assignees).casefold()
        for path in profiles:
            if path.stem.casefold() in assignee_blob:
                return path, f"matched assignee {', '.join(issue.assignees)}"

    best: tuple[int, Path | None, str] = (0, None, "")
    issue_tokens = content_tokens(text)
    for path in profiles:
        profile_text = path.read_text(encoding="utf-8")
        score = 0
        reasons: list[str] = []
        if path.stem.casefold() in text:
            score += 10
            reasons.append(f"name matched {path.stem}")
        overlap = issue_tokens & content_tokens(profile_text)
        if overlap:
            score += len(overlap) * 2
            reasons.append("keyword overlap " + ", ".join(sorted(overlap)[:4]))
        if "ppg" in text and "ppg" in profile_text.casefold():
            score += 6
            reasons.append("PPG context")
        if score > best[0]:
            best = (score, path, "; ".join(reasons))

    if best[0] >= 4:
        return best[1], best[2]
    return None, "no confident student match"


def remove_entry(text: str, marker: str) -> tuple[str, bool]:
    lines = text.splitlines()
    changed = False
    while marker in "\n".join(lines):
        marker_index = next(i for i, line in enumerate(lines) if marker in line)
        start = marker_index
        while start > 0:
            previous = lines[start - 1]
            if previous.startswith("- **") or previous.startswith("## "):
                break
            start -= 1
        if start > 0 and lines[start - 1].startswith("- **"):
            start -= 1
        end = marker_index + 1
        while end < len(lines) and (lines[end].startswith("  ") or not lines[end]):
            end += 1
        del lines[start:end]
        changed = True
    return "\n".join(lines).rstrip() + ("\n" if text.endswith("\n") else ""), changed


def teams_link(issue: Issue) -> str | None:
    match = TEAMS_LINK_RE.search(issue.body)
    return match.group(0) if match else None


def issue_date(iso_date: str) -> str:
    return datetime.fromisoformat(iso_date.replace("Z", "+00:00")).strftime("%-d %b %Y")


def today_label() -> str:
    return datetime.now().strftime("%-d %b %Y")


def touch_updated(text: str, updated_date: str) -> str:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("**Updated**:"):
            lines[index] = f"**Updated**: {updated_date}"
            return "\n".join(lines).rstrip() + "\n"
    return text


def render_entry(issue: Issue, status: str) -> str:
    lines = [
        f"- **{status}** - {issue.title}",
        f"  - Created: {issue_date(issue.created_at)}",
        f"  - GitHub: {issue.url}",
    ]
    link = teams_link(issue)
    if link:
        lines.append(f"  - Teams: {link}")
    lines.append(f"  {issue.marker}")
    return "\n".join(lines)


def upsert_entry(text: str, issue: Issue, status: str) -> str:
    text, _ = remove_entry(text, issue.marker)
    entry = render_entry(issue, status)
    lines = text.rstrip().splitlines()
    try:
        heading = lines.index("## Tasks")
    except ValueError:
        return text.rstrip() + "\n\n## Tasks\n" + entry + "\n"

    insert_at = heading + 1
    while insert_at < len(lines) and not lines[insert_at].startswith("## "):
        insert_at += 1
    if insert_at > heading + 1 and lines[insert_at - 1]:
        lines.insert(insert_at, "")
        insert_at += 1
    lines.insert(insert_at, entry)
    return "\n".join(lines).rstrip() + "\n"


def write_if_changed(path: Path, new_text: str, dry_run: bool) -> bool:
    old_text = path.read_text(encoding="utf-8")
    if old_text == new_text:
        return False
    if not dry_run:
        path.write_text(new_text, encoding="utf-8")
    return True


def sync(repo: str, vault: Path, limit: int, dry_run: bool, strict: bool) -> int:
    profiles = profile_paths(vault)
    issues = run_gh(repo, limit)
    changed_files: set[Path] = set()
    needs_assignment: list[Issue] = []
    sync_date = today_label()

    for issue in issues:
        status = issue.normalized_status
        if status is None:
            removed_any = False
            for path in profiles:
                text = path.read_text(encoding="utf-8")
                new_text, removed = remove_entry(text, issue.marker)
                if removed:
                    new_text = touch_updated(new_text, sync_date)
                if removed and write_if_changed(path, new_text, dry_run):
                    changed_files.add(path)
                    removed_any = True
            print(
                f"SKIP {repo}#{issue.number}: NOT_PLANNED"
                + ("; removed existing entry" if removed_any else "")
            )
            continue

        target, reason = infer_profile(issue, profiles)
        if target is None:
            needs_assignment.append(issue)
            print(f"NEEDS_ASSIGNMENT {repo}#{issue.number}: {issue.title}")
            continue

        for path in profiles:
            text = path.read_text(encoding="utf-8")
            if path == target:
                new_text = upsert_entry(text, issue, status)
            else:
                new_text, _ = remove_entry(text, issue.marker)
            if new_text != text:
                new_text = touch_updated(new_text, sync_date)
            if write_if_changed(path, new_text, dry_run):
                changed_files.add(path)
        print(f"SYNC {repo}#{issue.number} -> {target.name}: {status} ({reason})")

    if needs_assignment:
        print("\nIssues needing assignment:")
        for issue in needs_assignment:
            print(f"- {repo}#{issue.number}: {issue.title} ({issue.url})")

    if dry_run:
        print("\nDry run only; no files changed.")
    elif changed_files:
        print("\nChanged files:")
        for path in sorted(changed_files):
            print(f"- {path}")
    else:
        print("\nNo Obsidian changes needed.")
    return 1 if strict and needs_assignment else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero when any issue needs manual assignment.",
    )
    args = parser.parse_args()
    return sync(args.repo, args.vault, args.limit, args.dry_run, args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
