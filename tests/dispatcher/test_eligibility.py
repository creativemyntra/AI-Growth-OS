from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Callable
from unittest import mock

from tools.dispatcher.claims import ClaimConflict, ClaimOwnershipError, ClaimRegistry
from tools.dispatcher.cli import main
from tools.dispatcher.eligibility import assess_issue, select_eligible_issues, validate_packet
from tools.dispatcher.issues import GitHubCliIssueSource, Issue


VALID_BODY = """## User outcome
Choose one approved task.

## Traceability
Workflow and ADR references.

## Acceptance criteria
- Ready issue is selected.
- Dry-run does not mutate state.

## Ordered task plan
1. Parse the packet.
2. Validate blockers.

## Test and validation plan
- `python -m unittest discover -s tests/dispatcher -p 'test_eligibility.py' -v`

## Reviews
Independent QA.

## Dependencies
None.

## Allowed files and scope
Only dispatcher files and tests.

## Acceptance evidence map
| Criterion | Evidence |
|---|---|
| Ready issue is selected | Unit test |
| Dry-run does not mutate state | Fake client test |
"""


def issue(
    number: int,
    *,
    labels: tuple[str, ...] = ("agent-ready",),
    state: str = "open",
    body: str = VALID_BODY,
    dependencies: tuple[int, ...] = (),
    state_reason: str | None = None,
    has_merged_pr: bool = False,
) -> Issue:
    return Issue(number, f"Task {number}", body, state, frozenset(labels), dependencies, state_reason, has_merged_pr)


class FakeSource:
    def __init__(self, issues: list[Issue]) -> None:
        self.issues = issues
        self.calls = 0

    def fetch_ready_issues(self) -> list[Issue]:
        self.calls += 1
        return self.issues


class EligibilityTests(unittest.TestCase):
    def test_ready_complete_issue_is_eligible(self) -> None:
        eligible, blocked = select_eligible_issues([issue(17)])
        self.assertEqual([17], [item.number for item in eligible])
        self.assertEqual({}, blocked)

    def test_repository_issue_template_headings_are_accepted(self) -> None:
        template_body = """## User outcome
Choose one approved task.

## Requirement and ADR IDs
ORCH-001.

## Acceptance criteria
- Ready issue is selected.
- Dry-run does not mutate state.

## Dependencies and decisions
None.

## Ordered task plan
1. Parse the packet.
2. Validate blockers.

## Allowed files and scope
Only dispatcher files and tests.

## Test and validation plan
- `python -m unittest discover -s tests/dispatcher -p 'test_eligibility.py' -v`
| Criterion | Evidence |
|---|---|
| Ready issue is selected | Unit test |
| Dry-run does not mutate state | Fake client test |
"""
        self.assertEqual((), validate_packet(issue(23, body=template_body)))

    def test_only_open_agent_ready_issue_is_considered(self) -> None:
        eligible, blocked = select_eligible_issues(
            [issue(1, labels=("agent-draft",)), issue(2, state="closed"), issue(3)]
        )
        self.assertEqual([3], [item.number for item in eligible])
        self.assertEqual({}, blocked)

    def test_incomplete_packet_reports_missing_sections(self) -> None:
        candidate = issue(4, body="## User outcome\nA task.")
        reasons = validate_packet(candidate)
        self.assertIn("missing or empty section: Acceptance criteria", reasons)
        self.assertIn("missing or empty section: Allowed files and scope", reasons)

    def test_every_acceptance_criterion_requires_evidence_row(self) -> None:
        body = VALID_BODY.replace("| Dry-run does not mutate state | Fake client test |", "")
        candidate = issue(5, body=body)
        self.assertTrue(any("evidence map has" in reason for reason in validate_packet(candidate)))

    def test_dependency_must_be_loaded_and_closed(self) -> None:
        candidate = issue(6, dependencies=(7,))
        missing = assess_issue(candidate, {6: candidate})
        self.assertIn("dependency #7 could not be loaded", missing.reasons)
        open_dependency = issue(7, state="open", labels=("agent-draft",))
        open_result = assess_issue(candidate, {6: candidate, 7: open_dependency})
        self.assertIn("dependency #7 is still open", open_result.reasons)
        closed_dependency = issue(7, state="closed", labels=("agent-draft",), state_reason="completed", has_merged_pr=True)
        self.assertTrue(assess_issue(candidate, {6: candidate, 7: closed_dependency}).eligible)

    def test_closed_completed_dependency_without_merged_pr_is_blocked(self) -> None:
        candidate = issue(12, dependencies=(13,))
        closed_unmerged = issue(13, state="closed", state_reason="completed")
        result = assess_issue(candidate, {12: candidate, 13: closed_unmerged})
        self.assertIn("dependency #13 is closed without a merged pull request", result.reasons)

    def test_closed_unplanned_dependency_is_blocked(self) -> None:
        candidate = issue(10, dependencies=(11,))
        closed_unplanned = issue(11, state="closed", state_reason="not_planned")
        result = assess_issue(candidate, {10: candidate, 11: closed_unplanned})
        self.assertIn("dependency #11 is closed without completed state", result.reasons)

    def test_dependency_cycle_blocks_ready_issues(self) -> None:
        first = issue(8, dependencies=(9,))
        second = issue(9, dependencies=(8,))
        eligible, blocked = select_eligible_issues([first, second])
        self.assertEqual([], eligible)
        self.assertTrue(all(any("cycle" in item for item in reasons) for reasons in blocked.values()))

    def test_gh_source_uses_read_only_ready_issue_commands(self) -> None:
        ready_json = json.dumps(
            [{"number": 17, "title": "ready", "body": VALID_BODY, "state": "OPEN", "stateReason": None, "labels": [{"name": "agent-ready"}]}]
        )
        calls: list[list[str]] = []

        def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, ready_json, "")

        records = GitHubCliIssueSource("owner/repo", run=fake_run).fetch_ready_issues()
        self.assertEqual([17], [record.number for record in records])
        self.assertIn("--label", calls[0])
        self.assertIn("agent-ready", calls[0])
        self.assertNotIn("--state", calls[0][calls[0].index("--json") + 1 :])
        self.assertTrue(all("create" not in command and "close" not in command for command in calls))

    def test_gh_source_loads_explicit_dependency_state(self) -> None:
        ready_payload = [{"number": 18, "title": "ready", "body": "Depends on: #17\n" + VALID_BODY, "state": "OPEN", "labels": [{"name": "agent-ready"}]}]
        dependency_payload = {"number": 17, "title": "dep", "body": "", "state": "CLOSED", "stateReason": "COMPLETED", "labels": []}

        def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            if "issue" in command and "list" in command:
                payload = ready_payload
            elif "issue" in command:
                payload = dependency_payload
            else:
                self.assertIn("number,mergedAt", command[command.index("--json") + 1 :])
                self.assertNotIn("stateReason", command[command.index("--json") + 1 :])
                payload = [{"number": 16, "mergedAt": "2027-01-01T00:00:00Z"}]
            return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

        records = GitHubCliIssueSource("owner/repo", run=fake_run).fetch_ready_issues()
        by_number = {record.number: record for record in records}
        eligible, _ = select_eligible_issues(records)
        self.assertEqual([17, 18], sorted(by_number))
        self.assertEqual([18], [item.number for item in eligible])

    def test_dry_run_reports_candidates_and_never_claims(self) -> None:
        source = FakeSource([issue(21), issue(22, body="incomplete")])
        output: list[str] = []
        with mock.patch("builtins.print", side_effect=lambda value, **_: output.append(value)):
            code = main(["--dry-run"], source=source)  # type: ignore[arg-type]
        report = json.loads(output[0])
        self.assertEqual(0, code)
        self.assertEqual([21], [item["number"] for item in report["eligible_issues"]])
        self.assertEqual(21, report["selected_issue"])
        self.assertEqual([], report["mutations"])
        self.assertEqual(1, source.calls)


class ClaimRegistryTests(unittest.TestCase):
    def test_claim_is_exclusive_until_owner_releases(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            registry = ClaimRegistry(Path(directory) / "active-claim.json")
            token = registry.claim(17)
            with self.assertRaises(ClaimConflict):
                registry.claim(18)
            registry.release(17, token)
            next_token = registry.claim(18)
            registry.release(18, next_token)

    def test_only_matching_issue_and_token_can_release(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            registry = ClaimRegistry(Path(directory) / "active-claim.json")
            token = registry.claim(19)
            with self.assertRaises(ClaimOwnershipError):
                registry.release(20, token)
            with self.assertRaises(ClaimOwnershipError):
                registry.release(19, "wrong-token")
            registry.release(19, token)

    def test_concurrent_claims_have_exactly_one_winner(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "active-claim.json"
            barrier = threading.Barrier(8)
            successes: list[int] = []
            conflicts: list[int] = []

            def attempt(number: int) -> None:
                registry = ClaimRegistry(path)
                barrier.wait()
                try:
                    registry.claim(number)
                    successes.append(number)
                except ClaimConflict:
                    conflicts.append(number)

            threads = [threading.Thread(target=attempt, args=(n,)) for n in range(1, 9)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            self.assertEqual(1, len(successes))
            self.assertEqual(7, len(conflicts))

    def test_waiting_old_release_cannot_delete_a_new_claim(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            registry = ClaimRegistry(Path(directory) / "active-claim.json")
            old_token = registry.claim(24)
            release_started = threading.Event()
            release_errors: list[Exception] = []

            def stale_release() -> None:
                release_started.set()
                try:
                    registry.release(24, old_token)
                except Exception as exc:
                    release_errors.append(exc)

            with registry._transaction_lock():
                thread = threading.Thread(target=stale_release)
                thread.start()
                self.assertTrue(release_started.wait(timeout=2))
                registry._release_locked(24, old_token)
                new_token = registry._claim_locked(25)

            thread.join(timeout=2)
            self.assertFalse(thread.is_alive())
            self.assertEqual(1, len(release_errors))
            self.assertIsInstance(release_errors[0], ClaimOwnershipError)
            stored = json.loads(registry.path.read_text(encoding="utf-8"))
            self.assertEqual({"issue_number": 25, "token": new_token}, stored)


if __name__ == "__main__":
    unittest.main()

