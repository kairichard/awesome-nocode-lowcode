"""Close PRs that have waited too long for human review."""

import argparse
import os
from datetime import datetime, timedelta, timezone

from auto_merge import LABEL, api

HOLD_LABEL = "do-not-merge"
MAX_HELD = timedelta(days=14)
COMMENT = """This PR did not pass the automatic merge checks and has waited {days} days for review, so I am closing it.

Last check result:

> {reason}

To try again, fix this and open a new PR. The rules are in [AUTO_MERGE.md](https://github.com/kairichard/awesome-nocode-lowcode/blob/master/.github/AUTO_MERGE.md)."""


def held_since(number):
    # A PR that passed and failed again starts a new waiting period.
    times = [event["created_at"] for event in api(f"issues/{number}/events", paginate=True)
             if event["event"] == "labeled" and event["label"]["name"] == LABEL]
    if not times:
        raise ValueError(f"PR #{number} has the {LABEL} label but no labeled event")
    return datetime.fromisoformat(max(times).replace("Z", "+00:00"))


def hold_reason(pr):
    # Match by PR number: two PRs can share a head commit.
    checks = api(f"commits/{pr['head']['sha']}/check-runs?check_name=Auto-merge%20eligibility&per_page=100")["check_runs"]
    expected = f"list-policy:{pr['number']}"
    reason = next((item["output"]["summary"] for item in checks if item.get("external_id") == expected), None)
    if not reason:
        raise ValueError(f"PR #{pr['number']} has no {expected} check result")
    return reason


def process(pr, now, close):
    labels = [item["name"] for item in pr["labels"]]
    if LABEL not in labels:
        return "Not held."
    if HOLD_LABEL in labels:
        return f"Kept open by {HOLD_LABEL}."

    held = now - held_since(pr["number"])
    if held < MAX_HELD:
        return f"Held for {held.days} days."

    reason = hold_reason(pr)
    if not close:
        return f"WOULD CLOSE after {held.days} days: {reason}"
    api(f"issues/{pr['number']}/comments", "POST", {"body": COMMENT.format(days=held.days, reason=reason)})
    api(f"pulls/{pr['number']}", "PATCH", {"state": "closed"})
    return f"CLOSED after {held.days} days: {reason}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--close", action="store_true", help="Comment on and close overdue PRs; default is read-only.")
    args = parser.parse_args()
    if args.close and os.environ.get("GITHUB_ACTIONS") != "true":
        parser.error("Closing is only enabled inside the trusted GitHub Actions workflow.")

    now = datetime.now(timezone.utc)
    for pr in api("pulls?state=open&sort=created&direction=asc&per_page=100", paginate=True):
        print(f"PR #{pr['number']}: {process(pr, now, args.close)}", flush=True)


if __name__ == "__main__":
    main()
