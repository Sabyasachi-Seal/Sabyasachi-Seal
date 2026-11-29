#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "Usage: $0 <commit-message> <path> [path ...]" >&2
  exit 2
fi

message=$1
shift

git config user.name "${GIT_COMMITTER_NAME:-github-actions[bot]}"
git config user.email "${GIT_COMMITTER_EMAIL:-41898282+github-actions[bot]@users.noreply.github.com}"
git config pull.rebase true
git add -- "$@"

if git diff --cached --quiet --exit-code HEAD --; then
  echo "No staged changes to commit."
  exit 0
fi

if [[ -n "${GIT_AUTHOR_NAME:-}" && -n "${GIT_AUTHOR_EMAIL:-}" ]]; then
  git commit --author="$GIT_AUTHOR_NAME <$GIT_AUTHOR_EMAIL>" -m "$message"
else
  git commit -m "$message"
fi

# Rebase before pushing in case another scheduled job committed meanwhile.
# With fixed cron times, workflow-level concurrency, and disjoint paths,
# conflicts should not occur. If one does, abort safely instead of forcing it.
for attempt in 1 2 3; do
  if git pull --rebase --autostash origin main; then
    if git push origin HEAD:main; then
      exit 0
    fi
  else
    git rebase --abort || true
    git stash pop || true
    echo "Unable to rebase safely; manual review is required." >&2
    exit 1
  fi

  if [[ $attempt -lt 3 ]]; then
    echo "Push was not accepted; refreshing and retrying ($attempt/3)." >&2
  fi
done

echo "Unable to push after 3 attempts." >&2
exit 1
