from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

from tools.dispatcher.handoff import HandoffPolicyError, build_pr_handoff, validate_github_pr_url
from tools.dispatcher.pull_requests import (
    DraftPrRequest,
    GitHubCliPullRequestClient,
    PullRequestClient,
    PullRequestClientError,
    PullRequestPolicyError,
    PullRequestRef,
    create_or_reuse_draft_pr,
    reconcile_pr_state,
    validate_repository,
)
from tools.dispatcher.reviews import ReviewVerdict, evaluate_review_gates
from tools.dispatcher.status import create_task_state, transition_task_state
from tools.dispatcher.validation import CommandOutput, run_validation_plan


REPO = "creativemyntra/AI-Growth-OS"
COMMIT_A = "abcdef1234567890abcdef1234567890abcdef12"
COMMIT_B = "1234567890abcdef1234567890abcdef12345678"
MERGE_COMMIT = "9999999999999999999999999999999999999999"
CANARY = "ghp_PullRequestCanarySecret1234567890"
HEAD_BRANCH = "feat/issue-20-draft-pr-handoff"
BASE_BRANCH = "main"

ISSUE_BODY = """## Acceptance criteria
- Draft PR requires passing gates.
- PR handoff emits direct URL.

## Test and validation plan
- `make test`
"""

FULL_EVIDENCE = {
    "Draft PR requires passing gates.": "verified by unit tests",
    "PR handoff emits direct URL.": "verified by handoff tests",
}

FULL_QA_COVERAGE = {
    "Draft PR requires passing gates.": "PASS — inspected tests",
    "PR handoff emits direct URL.": "PASS — inspected URL check",
}


class FakeCommandRunner:
    def __init__(self, output: CommandOutput | None = None) -> None:
        self.output = output or CommandOutput(exit_code=0, stdout=f"ok {CANARY}", stderr="", duration_seconds=0.5)

    def run(self, argv: list[str], *, cwd: Path, timeout_seconds: float) -> CommandOutput:
        return self.output


class FakePrClient:
    def __init__(
        self,
        *,
        existing: PullRequestRef | None = None,
        state_override: PullRequestRef | None = None,
        created_draft: bool = True,
    ) -> None:
        self.existing = existing
        self.state_override = state_override
        self.created_draft = created_draft
        self.calls: list[tuple[str, object]] = []
        self.created_requests: list[DraftPrRequest] = []

    def find_existing_pr(self, head_branch: str, issue_number: int) -> PullRequestRef | None:
        self.calls.append(("find_existing_pr", (head_branch, issue_number)))
        return self.existing

    def create_draft_pr(self, request: DraftPrRequest) -> PullRequestRef:
        self.calls.append(("create_draft_pr", request))
        self.created_requests.append(request)
        ref = PullRequestRef(
            number=34,
            url=f"https://github.com/{REPO}/pull/34",
            state="open",
            is_draft=self.created_draft,
            head_branch=request.head_branch,
            head_sha=request.candidate_commit,
            base_branch=request.base_branch,
        )
        self.existing = ref
        return ref

    def get_pr_state(self, pr_number: int) -> PullRequestRef:
        self.calls.append(("get_pr_state", pr_number))
        if self.state_override is not None:
            return self.state_override
        assert self.existing is not None
        return self.existing


class FakeBrowserOpener:
    def __init__(self, *, result: bool = True, raise_exc: Exception | None = None) -> None:
        self.result = result
        self.raise_exc = raise_exc
        self.urls: list[str] = []

    def open(self, url: str) -> bool:
        self.urls.append(url)
        if self.raise_exc is not None:
            raise self.raise_exc
        return self.result


def _passing_gates(*, issue_number: int = 20, commit: str = COMMIT_A):
    val = run_validation_plan(
        issue_number=issue_number,
        issue_body=ISSUE_BODY,
        candidate_commit=commit,
        workspace_path=Path("/tmp/ws/issue-20"),
        command_runner=FakeCommandRunner(),
        evidence_map=FULL_EVIDENCE,
        redact_secrets=(CANARY,),
    )
    qa = ReviewVerdict(
        role="qa",
        issue_number=issue_number,
        candidate_commit=commit,
        reviewer_id="qa-1",
        implementer_id="impl-1",
        disposition="APPROVE",
        criterion_coverage=FULL_QA_COVERAGE,
    )
    sec = ReviewVerdict(
        role="security",
        issue_number=issue_number,
        candidate_commit=commit,
        reviewer_id="sec-1",
        implementer_id="impl-1",
        disposition="APPROVE",
    )
    gate = evaluate_review_gates(
        issue_number=issue_number,
        candidate_commit=commit,
        implementer_id="impl-1",
        changed_files=["tools/dispatcher/pull_requests.py"],
        validation_report=val,
        qa_verdict=qa,
        security_verdict=sec,
        redact_secrets=(CANARY,),
    )
    return val, gate


class HandoffTests(unittest.TestCase):
    def test_validates_strict_github_pr_url(self) -> None:
        url = f"https://github.com/{REPO}/pull/34"
        self.assertEqual(url, validate_github_pr_url(url, expected_repository=REPO, expected_number=34))

        for bad_url in (
            "",
            f"http://github.com/{REPO}/pull/34",
            "javascript:alert(1)",
            f"https://github.com.evil.com/{REPO}/pull/34",
            f"https://user:pass@github.com/{REPO}/pull/34",
            f"https://github.com:8443/{REPO}/pull/34",
            f"https://github.com/{REPO}/pull/34?x=1",
            f"https://github.com/{REPO}/pull/34#frag",
            f"https://github.com/{REPO}/issues/34",
            f"https://github.com/{REPO}/pull/0",
            f"https://github.com/{REPO}/pull/34\\extra",
            "https://github.com/other/repo/pull/34",
        ):
            with self.subTest(bad_url=bad_url):
                with self.assertRaises(HandoffPolicyError):
                    validate_github_pr_url(bad_url, expected_repository=REPO, expected_number=34)

    def test_headless_interactive_and_fallback_handoff(self) -> None:
        url = f"https://github.com/{REPO}/pull/34"

        headless = build_pr_handoff(34, url, repository=REPO)
        self.assertFalse(headless.browser_opened)
        self.assertEqual("headless", headless.mode)
        self.assertIn(url, headless.message)

        opener = FakeBrowserOpener(result=True)
        interactive = build_pr_handoff(34, url, repository=REPO, browser_opener=opener)
        self.assertTrue(interactive.browser_opened)
        self.assertEqual("interactive", interactive.mode)
        self.assertEqual([url], opener.urls)

        failing_opener = FakeBrowserOpener(raise_exc=RuntimeError(f"no display {CANARY}"))
        fallback = build_pr_handoff(34, url, repository=REPO, browser_opener=failing_opener, redact_secrets=(CANARY,))
        self.assertFalse(fallback.browser_opened)
        self.assertEqual("fallback", fallback.mode)
        self.assertIn(url, fallback.message)
        self.assertNotIn(CANARY, fallback.message)


class PullRequestGateAndReconcileTests(unittest.TestCase):
    def test_protocol_exposes_no_human_decision_methods(self) -> None:
        for forbidden in ("mark_ready", "ready_for_review", "approve", "approve_pr", "merge", "merge_pr"):
            self.assertFalse(hasattr(PullRequestClient, forbidden))
            self.assertFalse(hasattr(GitHubCliPullRequestClient, forbidden))

    def test_refuses_pr_creation_when_gates_fail_or_mismatch(self) -> None:
        client = FakePrClient()
        failing_val = run_validation_plan(
            issue_number=20,
            issue_body=ISSUE_BODY,
            candidate_commit=COMMIT_A,
            workspace_path=Path("/tmp/ws/issue-20"),
            command_runner=FakeCommandRunner(CommandOutput(exit_code=1, stderr="boom")),
            evidence_map=FULL_EVIDENCE,
        )
        _, passing_gate = _passing_gates()

        with self.assertRaises(PullRequestPolicyError):
            create_or_reuse_draft_pr(
                client=client,
                repository=REPO,
                issue_number=20,
                title="feat: draft pr",
                summary="summary",
                head_branch=HEAD_BRANCH,
                base_branch=BASE_BRANCH,
                candidate_commit=COMMIT_A,
                validation_report=failing_val,
                review_gate=passing_gate,
            )
        self.assertEqual([], client.calls)

        passing_val, _ = _passing_gates()
        rejected_qa = ReviewVerdict(
            role="qa",
            issue_number=20,
            candidate_commit=COMMIT_A,
            reviewer_id="qa-1",
            implementer_id="impl-1",
            disposition="REQUEST_CHANGES",
            findings=("blocker",),
        )
        failing_gate = evaluate_review_gates(
            issue_number=20,
            candidate_commit=COMMIT_A,
            implementer_id="impl-1",
            changed_files=["tools/dispatcher/pull_requests.py"],
            validation_report=passing_val,
            qa_verdict=rejected_qa,
        )
        with self.assertRaises(PullRequestPolicyError):
            create_or_reuse_draft_pr(
                client=client,
                repository=REPO,
                issue_number=20,
                title="feat: draft pr",
                summary="summary",
                head_branch=HEAD_BRANCH,
                base_branch=BASE_BRANCH,
                candidate_commit=COMMIT_A,
                validation_report=passing_val,
                review_gate=failing_gate,
            )
        self.assertEqual([], client.calls)

    def test_creates_draft_pr_with_redacted_body_and_reuses_on_retry(self) -> None:
        val, gate = _passing_gates()
        client = FakePrClient()
        opener = FakeBrowserOpener(result=True)

        first = create_or_reuse_draft_pr(
            client=client,
            repository=REPO,
            issue_number=20,
            title=f"feat: draft PR handoff {CANARY}",
            summary=f"Implements #20 without leaking {CANARY}",
            head_branch=HEAD_BRANCH,
            base_branch=BASE_BRANCH,
            candidate_commit=COMMIT_A,
            validation_report=val,
            review_gate=gate,
            browser_opener=opener,
            risks=(f"residual {CANARY}",),
            unrun_checks=("live browser sign-in",),
            redact_secrets=(CANARY,),
        )
        self.assertTrue(first.created)
        self.assertTrue(first.pr.is_draft)
        self.assertTrue(first.handoff.browser_opened)
        req = client.created_requests[0]
        self.assertIn("Closes #20", req.body)
        self.assertIn("make test", req.body)
        self.assertIn("APPROVE", req.body)
        self.assertIn("UNRUN: live browser sign-in", req.body)
        self.assertNotIn(CANARY, req.title)
        self.assertNotIn(CANARY, req.body)

        # Retry/restart reuses the existing PR instead of creating a duplicate.
        second = create_or_reuse_draft_pr(
            client=client,
            repository=REPO,
            issue_number=20,
            title="feat: draft PR handoff",
            summary="retry",
            head_branch=HEAD_BRANCH,
            base_branch=BASE_BRANCH,
            candidate_commit=COMMIT_A,
            validation_report=val,
            review_gate=gate,
        )
        self.assertFalse(second.created)
        self.assertEqual(first.pr.number, second.pr.number)
        self.assertEqual(1, len(client.created_requests))
        self.assertFalse(second.handoff.browser_opened)
        self.assertEqual("headless", second.handoff.mode)

        # Rejects non-draft return from client.
        bad_client = FakePrClient(created_draft=False)
        with self.assertRaises(PullRequestPolicyError):
            create_or_reuse_draft_pr(
                client=bad_client,
                repository=REPO,
                issue_number=20,
                title="feat: draft",
                summary="bad",
                head_branch=HEAD_BRANCH,
                base_branch=BASE_BRANCH,
                candidate_commit=COMMIT_A,
                validation_report=val,
                review_gate=gate,
            )

    def test_reconciles_open_merged_missing_sha_closed_and_stale_head(self) -> None:
        val, gate = _passing_gates()
        rec = create_task_state(20, COMMIT_A)
        rec = transition_task_state(rec, "validation", actor="dispatcher", reason="validate")
        rec = transition_task_state(rec, "qa_review", actor="dispatcher", reason="ok", validation_report=val)
        rec = transition_task_state(
            rec, "security_review", actor="dispatcher", reason="ok", validation_report=val, review_gate=gate
        )
        rec = transition_task_state(
            rec, "ready_for_pr", actor="dispatcher", reason="ok", validation_report=val, review_gate=gate
        )

        # Open PR moves ready_for_pr -> awaiting_human_merge.
        open_pr = PullRequestRef(34, f"https://github.com/{REPO}/pull/34", "open", True, HEAD_BRANCH, COMMIT_A, "main")
        res_open = reconcile_pr_state(
            client=FakePrClient(state_override=open_pr),
            repository=REPO,
            pr_number=34,
            task_state=rec,
            validation_report=val,
            review_gate=gate,
        )
        self.assertEqual("awaiting_human_merge", res_open.outcome)
        self.assertEqual("awaiting_human_merge", res_open.task_state.state)

        # Merged PR with valid merge_commit -> done.
        merged_pr = PullRequestRef(
            34, f"https://github.com/{REPO}/pull/34", "merged", False, HEAD_BRANCH, COMMIT_A, "main", MERGE_COMMIT
        )
        res_merged = reconcile_pr_state(
            client=FakePrClient(state_override=merged_pr),
            repository=REPO,
            pr_number=34,
            task_state=res_open.task_state,
            validation_report=val,
            review_gate=gate,
        )
        self.assertEqual("merged_done", res_merged.outcome)
        self.assertEqual("done", res_merged.task_state.state)

        # Merged PR without merge_commit -> blocked.
        merged_no_sha = PullRequestRef(
            34, f"https://github.com/{REPO}/pull/34", "merged", False, HEAD_BRANCH, COMMIT_A, "main", None
        )
        res_no_sha = reconcile_pr_state(
            client=FakePrClient(state_override=merged_no_sha),
            repository=REPO,
            pr_number=34,
            task_state=res_open.task_state,
            validation_report=val,
            review_gate=gate,
        )
        self.assertEqual("blocked", res_no_sha.outcome)
        self.assertEqual("blocked", res_no_sha.task_state.state)

        # Closed unmerged -> rework.
        closed_pr = PullRequestRef(
            34, f"https://github.com/{REPO}/pull/34", "closed", True, HEAD_BRANCH, COMMIT_A, "main"
        )
        res_closed = reconcile_pr_state(
            client=FakePrClient(state_override=closed_pr),
            repository=REPO,
            pr_number=34,
            task_state=res_open.task_state,
            validation_report=val,
            review_gate=gate,
        )
        self.assertEqual("closed_unmerged", res_closed.outcome)
        self.assertEqual("rework", res_closed.task_state.state)

        # Stale head SHA -> stale_head (blocked, never done).
        stale_pr = PullRequestRef(
            34, f"https://github.com/{REPO}/pull/34", "merged", False, HEAD_BRANCH, COMMIT_B, "main", MERGE_COMMIT
        )
        res_stale = reconcile_pr_state(
            client=FakePrClient(state_override=stale_pr),
            repository=REPO,
            pr_number=34,
            task_state=res_open.task_state,
            validation_report=val,
            review_gate=gate,
        )
        self.assertEqual("stale_head", res_stale.outcome)
        self.assertEqual("blocked", res_stale.task_state.state)

    def test_gh_cli_client_uses_draft_only_argv_and_no_shell(self) -> None:
        calls: list[tuple[list[str], dict[str, object]]] = []
        pr_json = {
            "number": 34,
            "url": f"https://github.com/{REPO}/pull/34",
            "state": "OPEN",
            "isDraft": True,
            "headRefName": HEAD_BRANCH,
            "headRefOid": COMMIT_A,
            "baseRefName": "main",
            "mergeCommit": None,
        }

        def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            calls.append((cmd, kwargs))
            if "list" in cmd:
                return subprocess.CompletedProcess(cmd, 0, json.dumps([]), "")
            if "create" in cmd:
                return subprocess.CompletedProcess(cmd, 0, f"https://github.com/{REPO}/pull/34\n", "")
            return subprocess.CompletedProcess(cmd, 0, json.dumps(pr_json), "")

        client = GitHubCliPullRequestClient(REPO, run=fake_run)
        self.assertIsNone(client.find_existing_pr(HEAD_BRANCH, 20))
        created = client.create_draft_pr(
            DraftPrRequest(20, "feat: test", HEAD_BRANCH, "main", COMMIT_A, "body text")
        )
        self.assertEqual(34, created.number)
        self.assertTrue(created.is_draft)
        for cmd, kwargs in calls:
            self.assertFalse(kwargs.get("shell"))
            self.assertNotIn("merge", cmd)
            self.assertNotIn("ready", cmd)
            self.assertNotIn("review", cmd)
        self.assertIn("--draft", calls[1][0])
        self.assertIn("--body-file", calls[1][0])
        self.assertEqual("body text", calls[1][1]["input"])

        with self.assertRaises(PullRequestPolicyError):
            validate_repository("../evil")
        with self.assertRaises(PullRequestClientError):
            bad_client = GitHubCliPullRequestClient(
                REPO, run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "err")
            )
            bad_client.get_pr_state(34)

    def test_security_hardening_created_pr_fork_branch_and_idempotency(self) -> None:
        # Single-dot owner/repo rejected in PR URL.
        with self.assertRaises(HandoffPolicyError):
            validate_github_pr_url("https://github.com/./repo/pull/34")

        val, gate = _passing_gates()

        # Newly created PR with mismatched head_sha must fail closed.
        class MismatchedCreateClient(FakePrClient):
            def create_draft_pr(self, request: DraftPrRequest) -> PullRequestRef:
                return PullRequestRef(
                    35,
                    f"https://github.com/{REPO}/pull/35",
                    "open",
                    True,
                    request.head_branch,
                    COMMIT_B,
                    request.base_branch,
                )

        with self.assertRaises(PullRequestPolicyError):
            create_or_reuse_draft_pr(
                client=MismatchedCreateClient(),
                repository=REPO,
                issue_number=20,
                title="feat: test",
                summary="sum",
                head_branch=HEAD_BRANCH,
                base_branch="main",
                candidate_commit=COMMIT_A,
                validation_report=val,
                review_gate=gate,
            )

        # Cross-repository fork PR refused on reuse.
        fork_pr = PullRequestRef(
            36,
            f"https://github.com/{REPO}/pull/36",
            "open",
            True,
            HEAD_BRANCH,
            COMMIT_A,
            "main",
            is_cross_repository=True,
        )
        with self.assertRaises(PullRequestPolicyError):
            create_or_reuse_draft_pr(
                client=FakePrClient(existing=fork_pr),
                repository=REPO,
                issue_number=20,
                title="feat: test",
                summary="sum",
                head_branch=HEAD_BRANCH,
                base_branch="main",
                candidate_commit=COMMIT_A,
                validation_report=val,
                review_gate=gate,
            )

        # gh CLI find_existing_pr excludes cross-repository fork PRs and checks --title= form.
        fork_json = [
            {
                "number": 36,
                "url": f"https://github.com/{REPO}/pull/36",
                "state": "OPEN",
                "isDraft": True,
                "isCrossRepository": True,
                "headRefName": HEAD_BRANCH,
                "headRefOid": COMMIT_A,
                "baseRefName": "main",
                "mergeCommit": None,
            }
        ]
        seen_cmds: list[list[str]] = []

        def fake_gh(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            seen_cmds.append(cmd)
            if "list" in cmd:
                return subprocess.CompletedProcess(cmd, 0, json.dumps(fork_json), "")
            if "create" in cmd:
                return subprocess.CompletedProcess(cmd, 0, f"https://github.com/{REPO}/pull/37\n", "")
            return subprocess.CompletedProcess(
                cmd,
                0,
                json.dumps({**fork_json[0], "number": 37, "url": f"https://github.com/{REPO}/pull/37", "isCrossRepository": False}),
                "",
            )

        gh_client = GitHubCliPullRequestClient(REPO, run=fake_gh)
        self.assertIsNone(gh_client.find_existing_pr(HEAD_BRANCH, 20))
        self.assertIn("--state", seen_cmds[0])
        self.assertIn("open", seen_cmds[0])
        self.assertIn("isCrossRepository", seen_cmds[0][seen_cmds[0].index("--json") + 1])

        gh_client.create_draft_pr(DraftPrRequest(20, "--flag-like title", HEAD_BRANCH, "main", COMMIT_A, "body"))
        self.assertIn("--title=--flag-like title", seen_cmds[1])
        self.assertIn(f"--head={HEAD_BRANCH}", seen_cmds[1])
        self.assertIn("--base=main", seen_cmds[1])

        with self.assertRaises(PullRequestPolicyError):
            gh_client.create_draft_pr(DraftPrRequest(20, "bad\ntitle", HEAD_BRANCH, "main", COMMIT_A, "body"))

        # Reconcile blocks wrong expected_base_branch and cross-fork PR; idempotent on done & rework.
        rec = create_task_state(20, COMMIT_A)
        rec = transition_task_state(rec, "validation", actor="dispatcher", reason="validate")
        rec = transition_task_state(rec, "qa_review", actor="dispatcher", reason="ok", validation_report=val)
        rec = transition_task_state(
            rec, "security_review", actor="dispatcher", reason="ok", validation_report=val, review_gate=gate
        )
        rec = transition_task_state(
            rec, "ready_for_pr", actor="dispatcher", reason="ok", validation_report=val, review_gate=gate
        )
        rec = transition_task_state(rec, "awaiting_human_merge", actor="dispatcher", reason="opened")

        wrong_base_pr = PullRequestRef(
            37, f"https://github.com/{REPO}/pull/37", "merged", False, HEAD_BRANCH, COMMIT_A, "dev", MERGE_COMMIT
        )
        res_wrong_base = reconcile_pr_state(
            client=FakePrClient(state_override=wrong_base_pr),
            repository=REPO,
            pr_number=37,
            task_state=rec,
            validation_report=val,
            review_gate=gate,
            expected_head_branch=HEAD_BRANCH,
            expected_base_branch="main",
        )
        self.assertEqual("blocked", res_wrong_base.outcome)
        self.assertEqual("blocked", res_wrong_base.task_state.state)

        res_fork = reconcile_pr_state(
            client=FakePrClient(state_override=fork_pr),
            repository=REPO,
            pr_number=36,
            task_state=rec,
            validation_report=val,
            review_gate=gate,
        )
        self.assertEqual("blocked", res_fork.outcome)

        merged_pr = PullRequestRef(
            37, f"https://github.com/{REPO}/pull/37", "merged", False, HEAD_BRANCH, COMMIT_A, "main", MERGE_COMMIT
        )
        done_once = reconcile_pr_state(
            client=FakePrClient(state_override=merged_pr),
            repository=REPO,
            pr_number=37,
            task_state=rec,
            validation_report=val,
            review_gate=gate,
            expected_head_branch=HEAD_BRANCH,
            expected_base_branch="main",
        )
        done_twice = reconcile_pr_state(
            client=FakePrClient(state_override=merged_pr),
            repository=REPO,
            pr_number=37,
            task_state=done_once.task_state,
            validation_report=val,
            review_gate=gate,
            expected_head_branch=HEAD_BRANCH,
            expected_base_branch="main",
        )
        self.assertEqual("done", done_twice.task_state.state)
        self.assertEqual("merged_done", done_twice.outcome)

        closed_pr = PullRequestRef(
            37, f"https://github.com/{REPO}/pull/37", "closed", True, HEAD_BRANCH, COMMIT_A, "main"
        )
        rework_once = reconcile_pr_state(
            client=FakePrClient(state_override=closed_pr),
            repository=REPO,
            pr_number=37,
            task_state=rec,
            validation_report=val,
            review_gate=gate,
        )
        rework_twice = reconcile_pr_state(
            client=FakePrClient(state_override=closed_pr),
            repository=REPO,
            pr_number=37,
            task_state=rework_once.task_state,
            validation_report=val,
            review_gate=gate,
        )
        self.assertEqual("rework", rework_twice.task_state.state)
        self.assertEqual("closed_unmerged", rework_twice.outcome)


if __name__ == "__main__":
    unittest.main()
