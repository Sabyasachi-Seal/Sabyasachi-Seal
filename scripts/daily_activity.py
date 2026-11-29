#!/usr/bin/env python3
"""Generate useful, auditable daily profile updates from live GitHub data.

A deterministic daily plan creates 2–4 real commits, always including the
follower card. Re-running a completed day produces no additional commits.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
STATE_RELATIVE_PATH = Path("automation/daily-activity.json")
TASKS = ("community-stats", "project-spotlight", "repository-digest")
API_ROOT = "https://api.github.com"
USER_AGENT = "Sabyasachi-Seal daily profile activity"


def api(path: str, token: str) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(
        urllib.request.Request(API_ROOT + path, headers=headers), timeout=45
    ) as response:
        return json.load(response)


def repositories(user: str, token: str) -> list[dict]:
    repos: list[dict] = []
    for page in range(1, 11):
        batch = api(
            f"/users/{user}/repos?per_page=100&page={page}&type=owner&sort=full_name",
            token,
        )
        assert isinstance(batch, list)
        repos.extend(batch)
        if len(batch) < 100:
            return repos
    raise ValueError("Repository pagination exceeded ten pages")


def utc_date(value: str | None = None) -> str:
    if value:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).strftime("%Y-%m-%d")
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def load_state(path: Path, user: str, day: str) -> dict:
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("date") == day and state.get("user") == user:
            validate_state(state)
            return state

    seed = f"{user}:{day}:daily-profile-activity-v1"
    digest = hashlib.sha256(seed.encode()).digest()
    target = 2 + digest[0] % 3
    tasks = list(TASKS)
    random.Random(seed).shuffle(tasks)
    return {
        "version": 1,
        "user": user,
        "date": day,
        "targetCommits": target,
        "plannedTasks": ["followers", *tasks[: target - 1]],
        "completedTasks": [],
        "commits": [],
    }


def validate_state(state: dict) -> None:
    required = {"user", "date", "targetCommits", "plannedTasks", "completedTasks", "commits"}
    if not required.issubset(state):
        raise ValueError("Daily activity state is missing required fields")
    target = state["targetCommits"]
    planned = state["plannedTasks"]
    completed = state["completedTasks"]
    if not isinstance(target, int) or not 2 <= target <= 4:
        raise ValueError("Daily target must be between two and four commits")
    if len(planned) != target or planned[0] != "followers":
        raise ValueError("Daily plan must include followers and match its target")
    if len(set(planned)) != len(planned) or any(task not in {"followers", *TASKS} for task in planned):
        raise ValueError("Daily plan contains duplicate or unknown tasks")
    if any(task not in planned for task in completed):
        raise ValueError("Completed task is not part of the daily plan")
    if len(completed) > target or len(completed) != len(state["commits"]):
        raise ValueError("Daily completion state is inconsistent")


def save_state(path: Path, state: dict) -> None:
    validate_state(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_report(root: Path, name: str, content: str) -> str:
    path = root / "automation" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return str(path.relative_to(root))


def render_stats(user: dict, repos: list[dict], day: str) -> str:
    top = sorted(
        repos,
        key=lambda repo: (repo["stargazers_count"], repo["forks_count"]),
        reverse=True,
    )[:5]
    rows = "\n".join(
        f"| [{repo['name']}]({repo['html_url']}) | {repo['stargazers_count']} | {repo['forks_count']} |"
        for repo in top
    )
    return f"""# Community snapshot

> Automated public-data snapshot for **{day} (UTC)**.

| Public metric | Current value |
| --- | ---: |
| Followers | {user['followers']:,} |
| Public repositories | {user['public_repos']:,} |
| Original repositories | {sum(not repo['fork'] for repo in repos):,} |
| Combined repository stars | {sum(repo['stargazers_count'] for repo in repos):,} |
| Repository forks | {sum(repo['forks_count'] for repo in repos):,} |

## Most-starred repositories

| Repository | Stars | Forks |
| --- | ---: | ---: |
{rows}

_Data from GitHub's public REST API; counts change naturally as the community grows._
"""


def render_spotlight(repos: list[dict], user: str, day: str) -> str:
    candidates = sorted(
        (repo for repo in repos if not repo["fork"] and not repo["archived"]),
        key=lambda repo: repo["name"].lower(),
    )
    if not candidates:
        raise ValueError("No original public repositories available for a spotlight")
    index = int(hashlib.sha256(f"{user}:{day}:spotlight".encode()).hexdigest(), 16) % len(candidates)
    repo = candidates[index]
    description = repo.get("description") or "An open-source project by Sabyasachi Seal."
    topics = " ".join(f"`{topic}`" for topic in repo.get("topics", [])) or "Open source"
    return f"""# Project spotlight · {day}

> Today's deterministic project highlight, refreshed from the public GitHub API.

## [{repo['name']}]({repo['html_url']})

{description}

| Project detail | Value |
| --- | --- |
| Primary language | {repo.get('language') or 'Multiple technologies'} |
| Stars | {repo['stargazers_count']} |
| Forks | {repo['forks_count']} |
| Open issues | {repo['open_issues_count']} |
| Last repository update | {repo['pushed_at'][:10]} |

**Topics:** {topics}

[Explore the repository →]({repo['html_url']})
"""


def render_digest(repos: list[dict], day: str) -> str:
    recent = sorted(repos, key=lambda repo: repo["pushed_at"], reverse=True)[:8]
    rows = "\n".join(
        f"| [{repo['name']}]({repo['html_url']}) | {repo.get('language') or 'Other'} | {repo['pushed_at'][:10]} | {'Yes' if repo['fork'] else 'No'} |"
        for repo in recent
    )
    return f"""# Repository activity digest

> Public repository activity snapshot for **{day} (UTC)**.

| Recently updated repository | Language | Last push | Fork |
| --- | --- | --- | --- |
{rows}

_Generated from live repository metadata; no contribution timestamps are modified._
"""


def git(root: Path, args: list[str], dry_run: bool = False) -> str:
    if dry_run:
        print("DRY RUN: git", " ".join(args))
        return ""
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def commit_task(root: Path, task: str, files: list[str], state: dict, dry_run: bool) -> str:
    position = len(state["completedTasks"]) + 1
    message = f"chore: automated {task} refresh [{position}/{state['targetCommits']}]"
    git(root, ["add", "--", *files], dry_run)
    if not dry_run:
        unchanged = subprocess.run(
            ["git", "diff", "--cached", "--quiet"], cwd=root, check=False
        )
        if unchanged.returncode == 0:
            raise RuntimeError(f"{task} produced no file changes")
    git(root, ["commit", "-m", message], dry_run)
    return message


def run_task(root: Path, task: str, user: dict, repos: list[dict], day: str) -> list[str]:
    if task == "followers":
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "followers.py"),
                "--date",
                day,
                "--shuffle",
                "--output",
                str(root / "followers.svg"),
            ],
            cwd=root,
            check=True,
        )
        return ["followers.svg"]
    if task == "community-stats":
        return [write_report(root, "community-stats.md", render_stats(user, repos, day))]
    if task == "project-spotlight":
        return [write_report(root, "project-spotlight.md", render_spotlight(repos, user["login"], day))]
    if task == "repository-digest":
        return [write_report(root, "repository-digest.md", render_digest(repos, day))]
    raise ValueError(f"Unknown task: {task}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root for output and commits")
    parser.add_argument("--user", default="Sabyasachi-Seal")
    parser.add_argument("--date", help="UTC date or ISO timestamp; defaults to today")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing state, committing, or pushing")
    parser.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""))
    args = parser.parse_args()

    root = args.root.resolve()
    state_path = root / STATE_RELATIVE_PATH
    day = utc_date(args.date)
    if not args.dry_run:
        for git_args in (["diff", "--quiet"], ["diff", "--cached", "--quiet"]):
            clean = subprocess.run(["git", *git_args], cwd=root, check=False)
            if clean.returncode:
                raise RuntimeError("Commit or stash existing changes before running the daily planner")

    state = load_state(state_path, args.user, day)
    if len(state["completedTasks"]) >= state["targetCommits"]:
        print(f"Daily plan for {day} is already complete; no commits needed.")
        return

    user = api(f"/users/{args.user}", args.token)
    repos = repositories(args.user, args.token)
    if not repos:
        raise ValueError("No public repositories returned; keeping existing artifacts")

    for task in state["plannedTasks"]:
        if task in state["completedTasks"]:
            continue
        files = run_task(root, task, user, repos, day)
        message = commit_task(root, task, files, state, args.dry_run)
        state["completedTasks"].append(task)
        state["commits"].append({"task": task, "message": message, "files": files})
        if not args.dry_run:
            save_state(state_path, state)
            # Include the updated plan in the same commit for crash-safe reruns.
            subprocess.run(["git", "add", "--", str(STATE_RELATIVE_PATH)], cwd=root, check=True)
            subprocess.run(["git", "commit", "--amend", "--no-edit"], cwd=root, check=True)
        else:
            print("DRY RUN: state would record", task)

    if not args.dry_run:
        save_state(state_path, state)
    print(f"Completed {len(state['completedTasks'])}/{state['targetCommits']} tasks for {day}.")


if __name__ == "__main__":
    main()
