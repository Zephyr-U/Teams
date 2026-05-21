# Teams Issue Sync

This repo is used as the GitHub issue inbox for Microsoft Teams-created student tasks.

The local sync script reads `Zephyr-U/Teams` issues with `gh` and writes task records into the ASIC Obsidian vault:

```bash
python3 scripts/sync_issues_to_obsidian.py --dry-run
python3 scripts/sync_issues_to_obsidian.py
```

Sync rules:

- `OPEN` issues become `Open` task entries.
- `CLOSED` issues with `COMPLETED` remain as `Completed` task entries.
- `CLOSED` issues with `NOT_PLANNED` are skipped and any previously synced entry is removed.
- Explicit assignees are preferred; otherwise the script infers the student from the issue title/body and existing profile context.
- Low-confidence matches are reported as `NEEDS_ASSIGNMENT` and are not written.

The script maintains a `## Tasks` section in `Research Group/<student>.md` profile notes and leaves `Research Group/Group Updates.md` as the current-status summary.
