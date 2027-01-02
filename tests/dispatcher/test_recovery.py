from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.dispatcher.cli import main
from tools.dispatcher.issues import Issue
from tools.dispatcher.observability import build_local_status, format_log_event, render_status_text
from tools.dispatcher.pull_requests import PullRequestRef
from tools.dispatcher.state import (
    DispatcherStateError,
    DispatcherStateStore,
    RetryPolicy,
    STATE_FILENAME,
    classify_failure,
    evaluate_retry,
)


REPO = "creativemyntra/AI-Growth-OS"
CANARY = "ghp_RecoveryCanarySecret1234567890"
CLAIM_TOKEN = "claim_secret_token_9876543210"
MERGE_SHA = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
HEAD_SHA = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"

VALID_ISSUE_BODY = """## User outcome
Recover cleanly.

## Traceability
Epic #16.

## Acceptance criteria
- Stop works cleanly.

## Ordered task plan
1. Checkpoint state.

## Test and validation plan
- `make test`

## Dependencies
None.

## Allowed files and scope
Dispatcher state only.

## Acceptance evidence map
| Criterion | Evidence |
|---|---|
| Stop works cleanly | Unit test |
"""


def _make_issue(
    number: int,
    *,
    state: str = "open",
    state_reason: str | None = None,
    labels: tuple[str, ...] = ("agent-ready",),
    has_merged_pr: bool = False,
) -> Issue:
    return Issue(number, f"Task {number}", VALID_ISSUE_BODY, state, frozenset(labels), (), state_reason, has_merged_pr)


class FakeIssueSource:
    def __init__(self, issues: list[Issue]) -> None:
        self.issues = issues

    def fetch_ready_issues(self) -> list[Issue]:
        return list(self.issues)


class FakePrClient:
    def __init__(self, prs: dict[int, PullRequestRef]) -> None:
        self.prs = prs

    def find_existing_pr(self, head_branch: str, issue_number: int) -> PullRequestRef | None:
        return None

    def create_draft_pr(self, request: object) -> PullRequestRef:
        raise AssertionError("CLI --reconcile must never create PRs")

    def get_pr_state(self, pr_number: int) -> PullRequestRef:
        return self.prs[pr_number]


class RetryPolicyTests(unittest.TestCase):
    def test_classifies_transient_vs_permanent_and_exhausts_budget(self) -> None:
        self.assertEqual("transient", classify_failure("timed_out"))
        self.assertEqual("transient", classify_failure("interrupted"))
        self.assertEqual("transient", classify_failure("failed", "HTTP 429 rate limit"))
        self.assertEqual("permanent", classify_failure("launch_error", "unavailable: executable not found"))
        self.assertEqual("permanent", classify_failure("failed", "permission denied"))
        self.assertEqual("permanent", classify_failure("failed", "unknown fatal bug"))

        policy = RetryPolicy(max_retries=2, base_backoff_seconds=5.0, max_backoff_seconds=12.0)
        d1 = evaluate_retry(1, "timed_out", policy=policy)
        self.assertTrue(d1.should_retry)
        self.assertEqual(2, d1.next_attempt)
        self.assertEqual(5.0, d1.backoff_seconds)

        d2 = evaluate_retry(2, "timed_out", policy=policy)
        self.assertTrue(d2.should_retry)
        self.assertEqual(3, d2.next_attempt)
        self.assertEqual(10.0, d2.backoff_seconds)

        d3 = evaluate_retry(3, "timed_out", policy=policy)
        self.assertFalse(d3.should_retry)
        self.assertIn("exhausted", d3.reason)

        # Permanent failure never retries even on attempt 1.
        dp = evaluate_retry(1, "launch_error", error="executable not found", policy=policy)
        self.assertFalse(dp.should_retry)
        self.assertEqual("permanent", dp.failure_class)


class StateStopAndRecoveryTests(unittest.TestCase):
    def test_stop_checkpoints_active_task_and_clear_stop_resumes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            store = DispatcherStateStore(state_dir)

            # Stop before any task is active.
            stopped_empty = store.request_stop("maintenance window")
            self.assertTrue(stopped_empty.stop.requested)  # type: ignore[union-attr]
            self.assertTrue(store.is_stopped())

            # Clear stop and record an active in-flight run.
            store.clear_stop()
            self.assertFalse(store.is_stopped())
            store.record_run(
                issue_number=21,
                stage="in_progress",
                attempt=1,
                last_status="running",
                branch="feat/issue-21-stop-recovery-status",
                set_active=True,
                last_error=f"leak={CANARY}",
                redact_secrets=(CANARY,),
            )
            if os.name != "nt":
                self.assertEqual(0o600, stat.S_IMODE(os.stat(state_dir / STATE_FILENAME).st_mode))
            self.assertNotIn(CANARY, (state_dir / STATE_FILENAME).read_text(encoding="utf-8"))

            # Stop during active run moves it cleanly to stopped_checkpoint.
            stopped_active = store.request_stop(f"pause {CANARY}", redact_secrets=(CANARY,))
            entry = stopped_active.runs[21]
            self.assertEqual("stopped_checkpoint", entry.stage)
            self.assertEqual("stopped", entry.last_status)
            self.assertNotIn(CANARY, json.dumps(stopped_active.to_dict()))

    def test_reconcile_clean_missing_corrupt_and_github_states(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # Clean missing state.
            empty_store = DispatcherStateStore(base / "empty")
            clean = empty_store.reconcile_on_startup({})
            self.assertFalse(clean.corrupt_state)
            self.assertTrue(clean.safe_to_dispatch)
            self.assertEqual("clean_start", clean.actions[0].action)

            # Corrupt JSON state fails closed.
            corrupt_dir = base / "corrupt"
            corrupt_dir.mkdir()
            (corrupt_dir / STATE_FILENAME).write_text("{not-valid-json", encoding="utf-8")
            corrupt_report = DispatcherStateStore(corrupt_dir).reconcile_on_startup({})
            self.assertTrue(corrupt_report.corrupt_state)
            self.assertFalse(corrupt_report.safe_to_dispatch)
            self.assertEqual("blocked_corrupt_state", corrupt_report.actions[0].action)

            # Mixed GitHub states reconcile cleanly without duplicate launches.
            store = DispatcherStateStore(base / "mixed")
            store.record_run(issue_number=10, stage="in_progress", pr_number=101, branch="b1", set_active=True)
            store.record_run(issue_number=11, stage="in_progress", pr_number=102, branch="b2")
            store.record_run(issue_number=12, stage="in_progress", pr_number=103, branch="b3")
            store.record_run(issue_number=13, stage="in_progress")
            store.record_run(issue_number=14, stage="in_progress")
            store.record_run(issue_number=15, stage="in_progress")
            store.record_run(issue_number=16, stage="in_progress", pr_number=106, branch="b6")
            store.record_run(issue_number=17, stage="in_progress", pr_number=107, branch="expected-b7")

            issues = {
                10: _make_issue(10, state="open"),
                11: _make_issue(11, state="open"),
                12: _make_issue(12, state="open"),
                13: _make_issue(13, state="closed", state_reason="completed", has_merged_pr=True),
                14: _make_issue(14, state="open", labels=("agent-draft",)),  # agent-ready removed
                15: _make_issue(15, state="closed", state_reason="completed", has_merged_pr=False),
                16: _make_issue(16, state="open"),
                17: _make_issue(17, state="open"),
            }
            prs = {
                101: PullRequestRef(101, f"https://github.com/{REPO}/pull/101", "merged", False, "b1", HEAD_SHA, "main", MERGE_SHA),
                102: PullRequestRef(102, f"https://github.com/{REPO}/pull/102", "open", True, "b2", HEAD_SHA, "main"),
                103: PullRequestRef(103, f"https://github.com/{REPO}/pull/103", "closed", True, "b3", HEAD_SHA, "main"),
                106: PullRequestRef(106, f"https://github.com/{REPO}/pull/106", "merged", False, "b6", HEAD_SHA, "main", MERGE_SHA, is_cross_repository=True),
                107: PullRequestRef(107, f"https://github.com/{REPO}/pull/107", "merged", False, "wrong-b7", HEAD_SHA, "main", MERGE_SHA),
            }
            report = store.reconcile_on_startup(issues, prs)
            self.assertFalse(report.corrupt_state)
            self.assertTrue(report.safe_to_dispatch)
            self.assertIsNone(report.state.active_issue)
            self.assertEqual("done", report.state.runs[10].stage)
            self.assertEqual("awaiting_human_merge", report.state.runs[11].stage)
            self.assertEqual("rework", report.state.runs[12].stage)
            self.assertEqual("done", report.state.runs[13].stage)
            self.assertEqual("blocked", report.state.runs[14].stage)
            self.assertEqual("blocked", report.state.runs[15].stage)
            self.assertEqual("blocked", report.state.runs[16].stage)
            self.assertEqual("blocked", report.state.runs[17].stage)

            # Corrupt UTF-8 and invalid issue_number fail closed with corrupt_state=True.
            utf8_dir = base / "bad_utf8"
            utf8_dir.mkdir()
            (utf8_dir / STATE_FILENAME).write_bytes(b"\xff\xfe{bad")
            utf8_report = DispatcherStateStore(utf8_dir).reconcile_on_startup({})
            self.assertTrue(utf8_report.corrupt_state)
            self.assertFalse(utf8_report.safe_to_dispatch)

            bad_num_dir = base / "bad_num"
            bad_num_dir.mkdir()
            (bad_num_dir / STATE_FILENAME).write_text(
                json.dumps(
                    {
                        "version": 1,
                        "stop": None,
                        "active_issue": -1,
                        "runs": {},
                        "updated_at": "2027-01-02T00:00:00+00:00",
                    }
                ),
                encoding="utf-8",
            )
            bad_num_report = DispatcherStateStore(bad_num_dir).reconcile_on_startup({})
            self.assertTrue(bad_num_report.corrupt_state)
            self.assertFalse(bad_num_report.safe_to_dispatch)

    def test_pr_url_validation_and_safe_error_redaction(self) -> None:
        from tools.dispatcher.cli import _safe_error

        with tempfile.TemporaryDirectory() as tmp:
            store = DispatcherStateStore(Path(tmp) / "state")
            for bad_url in (
                "javascript:alert(1)",
                "https://user:pass@github.com/owner/repo/pull/5",
                "https://github.com/owner/repo/pull/999",
            ):
                with self.subTest(bad_url=bad_url):
                    with self.assertRaises(ValueError):
                        store.record_run(issue_number=21, stage="awaiting_human_merge", pr_number=5, pr_url=bad_url)

        with mock.patch.dict(os.environ, {"CUSTOM_APP_TOKEN": "very-secret-env-value-999"}):
            redacted = _safe_error(RuntimeError("boom very-secret-env-value-999\x1b[31m!"))
            self.assertNotIn("very-secret-env-value-999", redacted)
            self.assertNotIn("\x1b[", redacted)

    def test_symlink_state_dir_and_state_file_rejected(self) -> None:
        if os.name == "nt":
            self.skipTest("POSIX symlink test")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            real = base / "real"
            real.mkdir()
            link_dir = base / "link_dir"
            link_dir.symlink_to(real)
            with self.assertRaises(DispatcherStateError):
                DispatcherStateStore(link_dir)

            target_dir = base / "state"
            target_dir.mkdir()
            victim = real / "victim.json"
            victim.write_text("{}", encoding="utf-8")
            (target_dir / STATE_FILENAME).symlink_to(victim)
            with self.assertRaises(DispatcherStateError):
                DispatcherStateStore(target_dir).load_state()


class ObservabilityAndCliTests(unittest.TestCase):
    def test_status_and_log_events_redact_secrets_and_include_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = DispatcherStateStore(Path(tmp) / "state")
            state = store.record_run(
                issue_number=21,
                stage="awaiting_human_merge",
                attempt=2,
                max_retries=2,
                last_status="pr_open",
                last_check_summary=f"67/67 OK {CANARY}",
                pr_number=35,
                pr_url=f"https://github.com/{REPO}/pull/35",
                branch="feat/issue-21-stop-recovery-status",
                blockers=(f"check token={CLAIM_TOKEN}",),
                redact_secrets=(CANARY, CLAIM_TOKEN),
            )
            ci_env = {
                "GITHUB_SERVER_URL": "https://github.com",
                "GITHUB_REPOSITORY_OWNER": "creativemyntra",
                "GITHUB_REF_NAME": "feat/issue-21-stop-recovery-status",
            }
            with mock.patch.dict(os.environ, ci_env):
                status = build_local_status(state, repository=REPO, redact_secrets=(CANARY, CLAIM_TOKEN))
            serialized = json.dumps(status)
            self.assertIn(f"https://github.com/{REPO}/issues/21", serialized)
            self.assertIn(f"https://github.com/{REPO}/pull/35", serialized)
            self.assertIn("feat/issue-21-stop-recovery-status", serialized)
            self.assertIn("awaiting_human_merge", serialized)
            self.assertNotIn(CANARY, serialized)
            self.assertNotIn(CLAIM_TOKEN, serialized)

            rendered = render_status_text(status)
            self.assertIn("#21 [awaiting_human_merge]", rendered)
            self.assertNotIn(CANARY, rendered)

            event = format_log_event(
                "run_checkpoint",
                issue_number=21,
                stage="stopped_checkpoint",
                details={"claim_token": CLAIM_TOKEN, "prompt": "secret prompt", "note": f"ok {CANARY}"},
                redact_secrets=(CANARY, CLAIM_TOKEN),
            )
            self.assertEqual("[REDACTED]", event["details"]["claim_token"])  # type: ignore[index]
            self.assertEqual("[REDACTED]", event["details"]["prompt"])  # type: ignore[index]
            self.assertNotIn(CANARY, json.dumps(event))

    def test_cli_dry_run_stop_clear_status_and_reconcile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = str(Path(tmp) / "state")
            source = FakeIssueSource([_make_issue(21)])

            def run_cli(args: list[str], *, pr_client: FakePrClient | None = None) -> tuple[int, str]:
                out: list[str] = []
                with mock.patch("builtins.print", side_effect=lambda value, **_: out.append(str(value))):
                    code = main(args, source=source, pr_client=pr_client)  # type: ignore[arg-type]
                return code, "\n".join(out)

            # Existing --dry-run behavior preserved exactly.
            code, raw = run_cli(["--dry-run"])
            self.assertEqual(0, code)
            dry = json.loads(raw)
            self.assertEqual("dry-run", dry["mode"])
            self.assertEqual(21, dry["selected_issue"])
            self.assertEqual([], dry["mutations"])

            # --stop / --status (json + text) / --clear-stop
            code, raw = run_cli(["--stop", "--state-dir", state_dir, "--reason", "manual pause"])
            self.assertEqual(0, code)
            self.assertTrue(json.loads(raw)["stopped"])

            code, raw = run_cli(["--status", "--state-dir", state_dir])
            self.assertEqual(0, code)
            self.assertTrue(json.loads(raw)["stopped"])

            code, text_out = run_cli(["--status", "--state-dir", state_dir, "--format", "text"])
            self.assertEqual(0, code)
            self.assertIn("Dispatcher Status", text_out)

            code, raw = run_cli(["--clear-stop", "--state-dir", state_dir])
            self.assertEqual(0, code)
            self.assertFalse(json.loads(raw)["stopped"])

            # --reconcile resolves open PR cleanly without creating duplicates.
            store = DispatcherStateStore(Path(state_dir))
            store.record_run(issue_number=21, stage="in_progress", pr_number=35, set_active=True)
            pr_client = FakePrClient(
                {35: PullRequestRef(35, f"https://github.com/{REPO}/pull/35", "open", True, "b21", HEAD_SHA, "main")}
            )
            code, raw = run_cli(["--reconcile", "--state-dir", state_dir], pr_client=pr_client)
            self.assertEqual(0, code)
            reconciled = json.loads(raw)
            self.assertEqual("reconcile", reconciled["mode"])
            self.assertEqual([], reconciled["mutations"])
            self.assertTrue(reconciled["safe_to_dispatch"])
            self.assertEqual("awaiting_human_merge", reconciled["status"]["tasks"][0]["stage"])


if __name__ == "__main__":
    unittest.main()
