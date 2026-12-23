import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from auto_merge import LABEL
from close_held import HOLD_LABEL, MAX_HELD, process

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
REASON = "The PR has merge conflicts."


class CloseHeldTests(unittest.TestCase):
    def execute(self, held=(MAX_HELD,), labels=(LABEL,), close=True, check_for=7):
        pr = {"number": 7, "head": {"sha": "head"}, "labels": [{"name": name} for name in labels]}
        events = [{"event": "labeled", "label": {"name": LABEL}, "created_at": (NOW - age).strftime("%Y-%m-%dT%H:%M:%SZ")} for age in held]
        checks = [{"external_id": f"list-policy:{check_for}", "output": {"summary": REASON}}]
        writes = []

        def fake_api(path, method="GET", data=None, **kwargs):
            if method != "GET":
                writes.append((path, method, data))
                return {}
            return events if path == "issues/7/events" else {"check_runs": checks}

        with patch("close_held.api", side_effect=fake_api):
            return process(pr, NOW, close), writes

    def test_closes_overdue_pr_with_reason(self):
        _, writes = self.execute()
        self.assertEqual([write[0] for write in writes], ["issues/7/comments", "pulls/7"])
        self.assertIn(REASON, writes[0][2]["body"])
        self.assertEqual(writes[1][1:], ("PATCH", {"state": "closed"}))

    def test_keeps_other_prs_open(self):
        for case in [{"held": [MAX_HELD - timedelta(seconds=1)]}, {"labels": []}, {"labels": [LABEL, HOLD_LABEL]}]:
            with self.subTest(case=case):
                self.assertEqual(self.execute(**case)[1], [])

    def test_relabeling_restarts_the_wait(self):
        self.assertEqual(self.execute(held=[timedelta(days=60), timedelta(days=1)])[1], [])

    def test_dry_run_does_not_write(self):
        result, writes = self.execute(close=False)
        self.assertIn("WOULD CLOSE", result)
        self.assertEqual(writes, [])

    def test_missing_evidence_fails_without_closing(self):
        for case in [{"held": []}, {"check_for": 8}]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.execute(**case)


if __name__ == "__main__":
    unittest.main()
