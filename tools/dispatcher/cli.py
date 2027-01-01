"""Read-only dispatcher eligibility preview."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from .eligibility import select_eligible_issues
from .issues import GitHubCliIssueSource, Issue


def build_report(issues: Sequence[Issue]) -> dict[str, object]:
    eligible, blocked = select_eligible_issues(issues)
    selected = eligible[0] if eligible else None
    return {
        "mode": "dry-run",
        "selected_issue": selected.number if selected else None,
        "eligible_issues": [
            {"number": issue.number, "title": issue.title} for issue in eligible
        ],
        "blocked": [
            {"number": number, "reasons": list(reasons)}
            for number, reasons in sorted(blocked.items())
        ],
        "mutations": [],
    }


def main(argv: Sequence[str] | None = None, *, source: GitHubCliIssueSource | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preview eligible AI Growth OS task issues.")
    parser.add_argument("--dry-run", action="store_true", help="read and report only; never claim or update issues")
    parser.add_argument("--repo", default="creativemyntra/AI-Growth-OS", help="GitHub owner/name")
    args = parser.parse_args(argv)
    if not args.dry_run:
        parser.error("only --dry-run is implemented by issue #17")

    try:
        issues = (source or GitHubCliIssueSource(args.repo)).fetch_ready_issues()
    except (RuntimeError, ValueError) as exc:
        print(json.dumps({"mode": "dry-run", "error": str(exc), "mutations": []}), file=sys.stderr)
        return 2

    print(json.dumps(build_report(issues), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

