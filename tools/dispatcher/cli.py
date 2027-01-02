"""Local/Codespaces dispatcher CLI for eligibility preview, stop, recovery, and status."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Mapping, Sequence

from .eligibility import select_eligible_issues
from .issues import GitHubCliIssueSource, Issue
from .observability import build_local_status, render_status_text
from .process_env import (
    extract_sensitive_env_values,
    redact_text,
    sanitize_control_chars,
    truncate_text,
)
from .pull_requests import GitHubCliPullRequestClient, PullRequestClient, PullRequestRef
from .state import DispatcherStateError, DispatcherStateStore


DEFAULT_REPO = "creativemyntra/AI-Growth-OS"
DEFAULT_STATE_DIR = ".dispatcher-state"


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


def _clean_output(text: str) -> str:
    return truncate_text(sanitize_control_chars(redact_text(text, extract_sensitive_env_values(os.environ))), 512)


def _safe_error(exc: Exception) -> str:
    return _clean_output(str(exc))


def main(
    argv: Sequence[str] | None = None,
    *,
    source: GitHubCliIssueSource | None = None,
    pr_client: PullRequestClient | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        description="Local/Codespaces AI Growth OS dispatcher (read-only GitHub operations only)."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="read and report eligible issues; never mutate")
    mode.add_argument("--stop", action="store_true", help="persist stop marker and checkpoint active task")
    mode.add_argument("--clear-stop", action="store_true", help="clear persisted stop marker")
    mode.add_argument("--status", action="store_true", help="show local redacted dispatcher status")
    mode.add_argument(
        "--reconcile",
        action="store_true",
        help="reconcile local durable state against authoritative read-only GitHub state",
    )
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub owner/name")
    parser.add_argument("--state-dir", default=DEFAULT_STATE_DIR, help="local durable state directory")
    parser.add_argument("--reason", default="operator requested stop", help="reason recorded for --stop")
    parser.add_argument(
        "--format",
        choices=("json", "text"),
        default="json",
        dest="output_format",
        help="output format for --status",
    )
    args = parser.parse_args(argv)

    if args.dry_run:
        try:
            issues = (source or GitHubCliIssueSource(args.repo)).fetch_ready_issues()
        except (RuntimeError, ValueError) as exc:
            print(json.dumps({"mode": "dry-run", "error": _safe_error(exc), "mutations": []}), file=sys.stderr)
            return 2
        print(json.dumps(build_report(issues), indent=2, sort_keys=True))
        return 0

    try:
        store = DispatcherStateStore(Path(args.state_dir))
    except DispatcherStateError as exc:
        print(json.dumps({"mode": "error", "error": _safe_error(exc), "mutations": []}), file=sys.stderr)
        return 2

    if args.stop:
        try:
            state = store.request_stop(args.reason)
            payload = build_local_status(state, repository=args.repo)
            payload["mode"] = "stop"
        except (DispatcherStateError, ValueError) as exc:
            print(json.dumps({"mode": "stop", "error": _safe_error(exc), "mutations": []}), file=sys.stderr)
            return 2
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    if args.clear_stop:
        try:
            state = store.clear_stop()
            payload = build_local_status(state, repository=args.repo)
            payload["mode"] = "clear-stop"
        except (DispatcherStateError, ValueError) as exc:
            print(json.dumps({"mode": "clear-stop", "error": _safe_error(exc), "mutations": []}), file=sys.stderr)
            return 2
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    if args.status:
        try:
            state = store.load_state()
            payload = build_local_status(state, repository=args.repo)
        except (DispatcherStateError, ValueError) as exc:
            print(json.dumps({"mode": "status", "error": _safe_error(exc), "mutations": []}), file=sys.stderr)
            return 2
        if args.output_format == "text":
            print(render_status_text(payload))
        else:
            print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    # --reconcile
    try:
        issues = (source or GitHubCliIssueSource(args.repo)).fetch_ready_issues()
        issues_by_number: Mapping[int, Issue] = {issue.number: issue for issue in issues}
        prs_by_number: dict[int, PullRequestRef] = {}
        try:
            existing_state = store.load_state()
            pr_numbers = sorted(
                {entry.pr_number for entry in existing_state.runs.values() if entry.pr_number is not None}
            )
            if pr_numbers:
                client = pr_client or GitHubCliPullRequestClient(args.repo)
                for pr_num in pr_numbers:
                    prs_by_number[pr_num] = client.get_pr_state(pr_num)
        except DispatcherStateError:
            pass
        report = store.reconcile_on_startup(issues_by_number, prs_by_number)
    except (RuntimeError, ValueError) as exc:
        print(json.dumps({"mode": "reconcile", "error": _safe_error(exc), "mutations": []}), file=sys.stderr)
        return 2

    payload = {
        "mode": "reconcile",
        "corrupt_state": report.corrupt_state,
        "safe_to_dispatch": report.safe_to_dispatch,
        "warnings": [_clean_output(w) for w in report.warnings],
        "actions": [
            {"issue_number": a.issue_number, "action": a.action, "detail": _clean_output(a.detail)}
            for a in report.actions
        ],
        "status": build_local_status(report.state, repository=args.repo, warnings=report.warnings),
        "mutations": [],
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if not report.corrupt_state else 2


if __name__ == "__main__":
    raise SystemExit(main())
