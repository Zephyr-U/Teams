# Teams Issue Sync

This repo is used as the GitHub issue inbox for Microsoft Teams-created student tasks.

The local sync script reads `Zephyr-U/Teams` issues with `gh` and writes task records into the ASIC Obsidian vault:

```bash
python3 scripts/normalize_obsidian_profiles.py --dry-run
python3 scripts/normalize_obsidian_profiles.py
python3 scripts/sync_issues_to_obsidian.py --dry-run
python3 scripts/sync_issues_to_obsidian.py
python3 scripts/sync_obsidian_to_issues.py --dry-run
python3 scripts/sync_obsidian_to_issues.py
```

Sync rules:

- `OPEN` issues become `Open` task entries.
- `CLOSED` issues with `COMPLETED` remain as `Completed` task entries.
- `CLOSED` issues with `NOT_PLANNED` are skipped and any previously synced entry is removed.
- Explicit assignees are preferred; otherwise the script infers the student from the issue title/body and existing profile context.
- Low-confidence matches are reported as `NEEDS_ASSIGNMENT` and are not written.

The script maintains a `## Tasks` section in `Research Group/<student>.md` profile notes and leaves `Research Group/Group Updates.md` as the current-status summary.
When GitHub-to-Obsidian sync changes a student profile task, the profile's top `**Updated**` date is refreshed to the sync date.

Reverse sync rules:

- Student profile notes use `## Info`, `## Current Status`, and `## Tasks`.
- Only `## Tasks` entries written as `- **Open** - ...` are eligible for GitHub issue creation.
- Tasks that already have a GitHub URL or `github-issue` marker are not recreated.
- `## Current Status` bullets are never converted into issues.
- GitHub remains the source of truth for completion and cancellation.
