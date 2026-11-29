from __future__ import annotations

from datetime import date, timedelta
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


daily = load_script("daily_activity")
followers = load_script("followers")


class DailyPlanTests(unittest.TestCase):
    def test_year_of_plans_is_deterministic_and_bounded(self):
        targets = set()
        used_tasks = set()
        for offset in range(365):
            day = (date(2027, 1, 1) + timedelta(days=offset)).isoformat()
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "state.json"
                first = daily.load_state(path, "Sabyasachi-Seal", day)
                second = daily.load_state(path, "Sabyasachi-Seal", day)
            self.assertEqual(first, second)
            daily.validate_state(first)
            self.assertGreaterEqual(first["targetCommits"], 2)
            self.assertLessEqual(first["targetCommits"], 4)
            self.assertEqual(first["plannedTasks"][0], "followers")
            targets.add(first["targetCommits"])
            used_tasks.update(first["plannedTasks"])
        self.assertEqual(targets, {2, 3, 4})
        self.assertEqual(used_tasks, {"followers", *daily.TASKS})

    def test_state_survives_an_interrupted_run(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            state = daily.load_state(path, "Sabyasachi-Seal", "2027-01-05")
            task = state["plannedTasks"][0]
            state["completedTasks"].append(task)
            state["commits"].append({"task": task, "message": "test", "files": []})
            daily.save_state(path, state)
            resumed = daily.load_state(path, "Sabyasachi-Seal", "2027-01-05")
            self.assertEqual(resumed["completedTasks"], [task])
            self.assertEqual(resumed["targetCommits"], state["targetCommits"])
            self.assertEqual(resumed["plannedTasks"], state["plannedTasks"])

    def test_invalid_state_is_rejected(self):
        state = daily.load_state(Path("/does/not/exist"), "Sabyasachi-Seal", "2027-01-05")
        state["targetCommits"] = 100
        with self.assertRaises(ValueError):
            daily.validate_state(state)

    def test_reports_contain_live_values(self):
        repos = [{
            "name": "Example",
            "html_url": "https://github.com/example/example",
            "stargazers_count": 42,
            "forks_count": 7,
            "fork": False,
            "archived": False,
            "topics": ["cloud"],
            "language": "Python",
            "open_issues_count": 1,
            "pushed_at": "2027-01-05T00:00:00Z",
        }]
        user = {"login": "Sabyasachi-Seal", "followers": 1234, "public_repos": 1}
        stats = daily.render_stats(user, repos, "2027-01-05")
        spotlight = daily.render_spotlight(repos, "Sabyasachi-Seal", "2027-01-05")
        digest = daily.render_digest(repos, "2027-01-05")
        self.assertIn("1,234", stats)
        self.assertIn("42", stats)
        self.assertIn("Example", spotlight)
        self.assertIn("2027-01-05", spotlight)
        self.assertIn("Python", digest)


class FollowerCardTests(unittest.TestCase):
    def test_daily_card_changes_and_contains_valid_svg(self):
        people = [
            {"login": f"user-{index}", "avatar_url": "https://example.com/avatar"}
            for index in range(12)
        ]
        original = daily.json.loads(daily.json.dumps(people))
        with mock.patch.object(followers, "avatar", return_value="<g/>") as avatar:
            first = followers.render("Sabyasachi-Seal", people, 1234, "2027-01-05")
            self.assertIn("Updated 2027-01-05 (UTC)", first)
            self.assertEqual(len(avatar.call_args_list), 12)
        self.assertEqual(people, original)
        root = ET.fromstring(first)
        self.assertTrue(root.tag.endswith("svg"))


if __name__ == "__main__":
    unittest.main()
