# Daily profile activity

The **Daily follower and profile activity** workflow creates **2–4 useful commits per UTC day**. It does not create empty commits or modify timestamps.

## Daily plan

A SHA-256 seed derived from the GitHub username and UTC date selects the plan. It always includes:

1. **Follower showcase** — a fresh date, the latest followers, and a deterministic daily shuffle.
2. **Community statistics** — current repository, star, fork, and follower counts.
3. **Project spotlight** — a rotating original public repository with live metadata.
4. **Repository digest** — the most recently updated public repositories.

Only the first 1–3 additional tasks are used, for a maximum of four commits. The exact plan and completed tasks are stored in `daily-activity.json`.

## Attribution and transparency

- Author: `Sabyasachi-Seal <36451386+Sabyasachi-Seal@users.noreply.github.com>`
- Committer: `github-actions[bot]`
- Messages are prefixed with `chore: automated` and include the task number.

GitHub determines contribution eligibility and graph colors. This automation only creates genuine file changes and does not backdate activity.

## Safety

- Identical reruns on a completed day produce no commits.
- The plan cannot exceed four daily commits.
- GitHub API failures stop the workflow before committing incomplete data.
- The working tree must be clean before committing.
- Shared workflow concurrency and safe rebase/retry logic prevent racing pushes.
- Manual workflow runs default to `--dry-run`, which makes no state changes or commits.

## Commands

```bash
# Run the local tests
python -m unittest discover -s tests -v

# Preview the complete daily plan without changing state
python scripts/daily_activity.py --dry-run --root /path/to/temporary-directory

# Generate and commit a day locally (requires a clean Git repository)
GIT_AUTHOR_NAME=Sabyasachi-Seal \
GIT_AUTHOR_EMAIL=36451386+Sabyasachi-Seal@users.noreply.github.com \
python scripts/daily_activity.py
```

The workflow pushes generated commits; the local planner does not push by itself.
