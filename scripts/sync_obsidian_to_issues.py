#!/usr/bin/env python3
"""Create GitHub issues from explicit Open tasks in Obsidian profile notes."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


DEFAULT_REPO = "Zephyr-U/Teams"
DEFAULT_VAULT = Path(
    "/Users/zephyr.u/Library/Mobile Documents/iCloud~md~obsidian/Documents/ASIC"
)
GROUP_DIR = "Research Group"
EXCLUDED_PROFILES = {"Group Updates.md", "0-Group Updates.md", "Zephyr.md"}
OPEN_TASK_RE = re.compile(r"^- \*\*Open\*\* - (?P<title>.+?)\s*$")
MARKER_RE = re.compile(r"<!-- github-issue: [^#]+#\d+ -->")
ISSUE_URL_RE = re.compile(r"https://github\.com/[^\s)>\]]+/issues/\d+")


@dataclass(frozen=True)
class Task:
    profile_path: Path
    student: str
    start: int
    end: int
    title: str
    lines: list[str]

    @property
    def display_student(self) -> str:
        return self.student.rstrip("_")

    @property
    def issue_title(self) -> str:
        return f"{self.display_student}: {self.title}"


def profile_paths(vault: Path) -> list[Path]:
    group_path = vault / GROUP_DIR
    return sorted(
        path
        for path in group_path.glob("*.md")
        if path.name not in EXCLUDED_PROFILES
    )


def section_bounds(lines: list[str], heading: str) -> tuple[int, int] | None:
    try:
        start = lines.index(heading) + 1
    except ValueError:
        return None
    end = start
    while end < len(lines) and not lines[end].startswith("## "):
        end += 1
    return start, end


def find_open_tasks(path: Path) -> list[Task]:
    lines = path.read_text(encoding="utf-8").splitlines()
    bounds = section_bounds(lines, "## Tasks")
    if bounds is None:
        return []

    tasks: list[Task] = []
    start, end = bounds
    index = start
    while index < end:
        match = OPEN_TASK_RE.match(lines[index])
        if match is None:
            index += 1
            continue
        task_end = index + 1
        while task_end < end and not lines[task_end].startswith("- **"):
            task_end += 1
        task_lines = lines[index:task_end]
        has_marker = any(MARKER_RE.search(line) for line in task_lines)
        has_issue_url = any(ISSUE_URL_RE.search(line) for line in task_lines)
        if not has_marker and not has_issue_url:
            tasks.append(
                Task(
                    profile_path=path,
                    student=path.stem,
                    start=index,
                    end=task_end,
                    title=match.group("title").strip(),
                    lines=task_lines,
                )
            )
        index = task_end
    return tasks


def issue_body(task: Task, vault: Path) -> str:
    rel_path = task.profile_path.relative_to(vault)
    original = "\n".join(task.lines)
    return "\n".join(
        [
            f"Student: {task.display_student}",
            f"Source: {rel_path}",
            "",
            "Original Obsidian task:",
            "",
            "```md",
            original,
            "```",
            "",
            "Created from Obsidian sync.",
        ]
    )


def run_issue_create(repo: str, task: Task, vault: Path, label: str | None) -> str:
    body = issue_body(task, vault)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as handle:
        handle.write(body)
        body_file = handle.name
    cmd = [
        "gh",
        "issue",
        "create",
        "--repo",
        repo,
        "--title",
        task.issue_title,
        "--body-file",
        body_file,
    ]
    if label:
        cmd.extend(["--label", label])
    completed = subprocess.run(cmd, text=True, capture_output=True)
    Path(body_file).unlink(missing_ok=True)
    if completed.returncode == 0:
        return completed.stdout.strip()
    if label:
        print(
            f"Label create failed for {task.student}: {completed.stderr.strip()}",
            file=sys.stderr,
        )
        print("Retrying issue creation without label.", file=sys.stderr)
        return run_issue_create(repo, task, vault, None)
    print(completed.stderr.strip() or completed.stdout.strip(), file=sys.stderr)
    raise SystemExit(completed.returncode)


def add_issue_backlink(path: Path, task: Task, repo: str, issue_url: str, dry_run: bool) -> None:
    issue_number = issue_url.rstrip("/").rsplit("/", 1)[-1]
    marker = f"  <!-- github-issue: {repo}#{issue_number} -->"
    lines = path.read_text(encoding="utf-8").splitlines()
    insertion = [f"  - GitHub: {issue_url}", marker]
    lines[task.end:task.end] = insertion
    if not dry_run:
        path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def sync(repo: str, vault: Path, label: str | None, dry_run: bool) -> int:
    tasks = [task for path in profile_paths(vault) for task in find_open_tasks(path)]
    if not tasks:
        print("No unlinked Open Obsidian tasks found.")
        if dry_run:
            print("Dry run only; no issues created.")
        return 0

    for task in tasks:
        if dry_run:
            print(f"WOULD_CREATE {repo}: {task.issue_title}")
            continue
        issue_url = run_issue_create(repo, task, vault, label)
        add_issue_backlink(task.profile_path, task, repo, issue_url, dry_run)
        print(f"CREATED {repo}: {task.issue_title} -> {issue_url}")

    if dry_run:
        print("Dry run only; no issues created.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    parser.add_argument("--label", default="obsidian-sync")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return sync(args.repo, args.vault, args.label, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
