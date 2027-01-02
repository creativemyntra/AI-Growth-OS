from __future__ import annotations

import json
import unittest
from pathlib import Path

from tools.dispatcher.reviews import (
    ReviewRequest,
    ReviewVerdict,
    evaluate_review_gates,
    requires_security_review,
    run_review_gates,
)
from tools.dispatcher.status import (
    TaskTransitionError,
    create_task_state,
    format_status_summary,
    transition_task_state,
)
from tools.dispatcher.validation import (
    CommandOutput,
    ValidationPolicyError,
    extract_acceptance_criteria,
    extract_approved_commands,
    parse_approved_command,
    run_validation_plan,
)


CANARY_SECRET = "ghp_ValidationCanarySecret1234567890"
COMMIT_A = "abcdef1234567890abcdef1234567890abcdef12"
COMMIT_B = "1234567890abcdef1234567890abcdef12345678"

ISSUE_BODY = """## Acceptance criteria
- Commands execute cleanly.
- Evidence maps every criterion.

## Test and validation plan
- `python3 -m unittest discover -s tests/dispatcher -v`
- `make verify-foundation`
"""

FULL_EVIDENCE = {
    "Commands execute cleanly.": "unittest 50/50 OK and verify-foundation PASS",
    "Evidence maps every criterion.": "Mapped in ValidationReport and inspected by QA",
}

FULL_QA_COVERAGE = {
    "Commands execute cleanly.": "PASS — observed unittest output",
    "Evidence maps every criterion.": "PASS — both criteria present",
}


class FakeCommandRunner:
    def __init__(self, outputs: dict[str, CommandOutput] | None = None) -> None:
        self.outputs = outputs or {}
        self.calls: list[list[str]] = []

    def run(self, argv: list[str], *, cwd: Path, timeout_seconds: float) -> CommandOutput:
        self.calls.append(list(argv))
        key = " ".join(argv)
        return self.outputs.get(
            key,
            CommandOutput(exit_code=0, stdout=f"ok leak={CANARY_SECRET}", stderr="", duration_seconds=0.12),
        )


class FakeReviewer:
    def __init__(self, verdict: ReviewVerdict) -> None:
        self.verdict = verdict
        self.requests: list[ReviewRequest] = []

    def review(self, request: ReviewRequest, *, diff_summary: str, validation_report: object) -> ReviewVerdict:
        self.requests.append(request)
        return self.verdict


class ValidationPlanTests(unittest.TestCase):
    def test_extracts_and_runs_only_approved_commands_with_redaction(self) -> None:
        commands = extract_approved_commands(ISSUE_BODY)
        self.assertEqual(
            ("python3 -m unittest discover -s tests/dispatcher -v", "make verify-foundation"),
            commands,
        )
        self.assertEqual(
            ("Commands execute cleanly.", "Evidence maps every criterion."),
            extract_acceptance_criteria(ISSUE_BODY),
        )

        runner = FakeCommandRunner()
        report = run_validation_plan(
            issue_number=19,
            issue_body=ISSUE_BODY,
            candidate_commit=COMMIT_A,
            workspace_path=Path("/tmp/ws/issue-19"),
            command_runner=runner,
            evidence_map=FULL_EVIDENCE,
            redact_secrets=(CANARY_SECRET,),
        )
        self.assertTrue(report.passed)
        self.assertEqual((), report.blocking_reasons)
        self.assertEqual(2, len(report.checks))
        self.assertEqual(2, len(runner.calls))
        for check in report.checks:
            self.assertTrue(check.passed)
            self.assertEqual(0, check.exit_code)
            self.assertIn("os", check.environment)
            self.assertIn("python_version", check.environment)
            self.assertNotIn(CANARY_SECRET, check.stdout)
            self.assertIsNotNone(check.log_ref)

    def test_rejects_unapproved_commands_shell_meta_and_inline_code(self) -> None:
        runner = FakeCommandRunner()
        with self.assertRaises(ValidationPolicyError):
            run_validation_plan(
                issue_number=19,
                issue_body=ISSUE_BODY,
                candidate_commit=COMMIT_A,
                workspace_path=Path("/tmp/ws/issue-19"),
                command_runner=runner,
                requested_commands=("make evil-target",),
            )
        self.assertEqual([], runner.calls)

        for bad_cmd in (
            "make",
            "make -f evil.mk test",
            "make SHELL=/bin/sh test",
            "make test; rm -rf /",
            "python3 -m unittest && cat /etc/passwd",
            "python3 -c 'import os'",
            "python3 -c'print(1)'",
            "python3 -uc 'import os'",
            "python3 -m http.server",
            "python3 -",
            "bash -c 'echo hi'",
            "bash -c'echo hi'",
            "bash -lc 'echo hi'",
            "bash -xc 'id'",
            "bash -s",
            "bash --rcfile evil.sh scripts/a.sh",
            "node -e 'process.exit(0)'",
            "node -e'1'",
            "node -pe '1'",
            "node -r evil.js a.js",
            "npm exec evil",
            "npm install evil",
            "pytest -p evil",
            "pytest -o addopts=--evil",
            "/bin/bash scripts/verify-foundation.sh",
            "bash ../../etc/passwd.sh",
            "curl https://evil.example",
        ):
            with self.subTest(bad_cmd=bad_cmd):
                with self.assertRaises(ValidationPolicyError):
                    parse_approved_command(bad_cmd)

        # Subset of approved commands must not pass.
        subset_report = run_validation_plan(
            issue_number=19,
            issue_body=ISSUE_BODY,
            candidate_commit=COMMIT_A,
            workspace_path=Path("/tmp/ws/issue-19"),
            command_runner=runner,
            evidence_map=FULL_EVIDENCE,
            requested_commands=("make verify-foundation",),
        )
        self.assertFalse(subset_report.passed)
        self.assertTrue(any("omitted" in r for r in subset_report.blocking_reasons))

    def test_failed_timeout_and_missing_evidence_block_validation(self) -> None:
        runner = FakeCommandRunner(
            outputs={
                "python3 -m unittest discover -s tests/dispatcher -v": CommandOutput(
                    exit_code=1, stdout="", stderr=f"failure {CANARY_SECRET}"
                ),
                "make verify-foundation": CommandOutput(
                    exit_code=None, stdout="", stderr="timed out", timed_out=True
                ),
            }
        )
        partial_evidence = {"Commands execute cleanly.": "PASS"}
        report = run_validation_plan(
            issue_number=19,
            issue_body=ISSUE_BODY,
            candidate_commit=COMMIT_A,
            workspace_path=Path("/tmp/ws/issue-19"),
            command_runner=runner,
            evidence_map=partial_evidence,
            redact_secrets=(CANARY_SECRET,),
        )
        self.assertFalse(report.passed)
        self.assertNotIn(CANARY_SECRET, report.checks[0].stderr)
        self.assertTrue(any("failed" in r for r in report.blocking_reasons))
        self.assertTrue(any("timed out" in r for r in report.blocking_reasons))
        self.assertTrue(any("missing acceptance evidence" in r for r in report.blocking_reasons))

        # Non-passing evidence prefixes must block.
        for bad_ev in ("partial check", "blocked by env", "skipped", "pending review", "todo", "TBD", "error: x", "not run", "not verified", "n/a"):
            with self.subTest(bad_ev=bad_ev):
                ev_report = run_validation_plan(
                    issue_number=19,
                    issue_body=ISSUE_BODY,
                    candidate_commit=COMMIT_A,
                    workspace_path=Path("/tmp/ws/issue-19"),
                    command_runner=FakeCommandRunner(),
                    evidence_map={"Commands execute cleanly.": bad_ev, "Evidence maps every criterion.": "PASS"},
                )
                self.assertFalse(ev_report.passed)

    def test_empty_command_plan_blocks(self) -> None:
        report = run_validation_plan(
            issue_number=19,
            issue_body="## Acceptance criteria\n- Something.",
            candidate_commit=COMMIT_A,
            workspace_path=Path("/tmp/ws/issue-19"),
            command_runner=FakeCommandRunner(),
            evidence_map={"Something.": "Observed"},
        )
        self.assertFalse(report.passed)
        self.assertTrue(any("no approved validation commands" in r for r in report.blocking_reasons))

    def test_symlink_workspace_rejected_and_secret_redacted_in_blocking_reasons(self) -> None:
        import os
        import tempfile

        if os.name != "nt":
            with tempfile.TemporaryDirectory() as tmp:
                real = Path(tmp) / "real"
                real.mkdir()
                link = Path(tmp) / "link"
                link.symlink_to(real)
                with self.assertRaises(ValidationPolicyError):
                    run_validation_plan(
                        issue_number=19,
                        issue_body=ISSUE_BODY,
                        candidate_commit=COMMIT_A,
                        workspace_path=link,
                        command_runner=FakeCommandRunner(),
                        evidence_map=FULL_EVIDENCE,
                    )

        secret_issue = (
            f"## Acceptance criteria\n- Keep {CANARY_SECRET} safe.\n\n"
            "## Test and validation plan\n- `make verify-foundation`\n"
        )
        report = run_validation_plan(
            issue_number=19,
            issue_body=secret_issue,
            candidate_commit=COMMIT_A,
            workspace_path=Path("/tmp/ws/issue-19"),
            command_runner=FakeCommandRunner(
                {"make verify-foundation": CommandOutput(exit_code=1, stderr=CANARY_SECRET)}
            ),
            evidence_map={},
            redact_secrets=(CANARY_SECRET,),
        )
        self.assertFalse(report.passed)
        self.assertNotIn(CANARY_SECRET, json.dumps(report.blocking_reasons))


class ReviewGateTests(unittest.TestCase):
    def _passing_report(self, commit: str = COMMIT_A) -> object:
        return run_validation_plan(
            issue_number=19,
            issue_body=ISSUE_BODY,
            candidate_commit=commit,
            workspace_path=Path("/tmp/ws/issue-19"),
            command_runner=FakeCommandRunner(),
            evidence_map=FULL_EVIDENCE,
        )

    def test_security_review_triggers_for_all_in_scope_categories(self) -> None:
        cases = (
            (["apps/api/auth.py"], "", (), "auth"),
            (["services/api/migrations/001.sql"], "", (), "user_data"),
            (["services/ai/mcp_server.py"], "", (), "ai_mcp"),
            (["services/api/uploads.py"], "", (), "uploads"),
            (["config/.env.example"], "", (), "secrets"),
            (["tools/dispatcher/runner.py"], "", (), "dispatcher_security"),
            (["services/api/authService.ts"], "", (), "auth"),
            (["services/api/tokenManager.py"], "", (), "secrets"),
            (["services/api/secretStore.py"], "", (), "secrets"),
            (["services/api/apiKey.ts"], "", (), "secrets"),
            (["services/api/api_key.py"], "", (), "secrets"),
            (["services/api/user_data.py"], "", (), "user_data"),
            (["services/api/rate_limit.py"], "", (), "secrets"),
            (["services/api/object_storage.py"], "", (), "uploads"),
            (["services/ai/model_adapter.py"], "", (), "ai_mcp"),
            (["services/api/rate-limit.ts"], "", (), "secrets"),
            (["services/api/mcpServer.py"], "", (), "ai_mcp"),
            (["services/api/uploadHandler.py"], "", (), "uploads"),
            (["services/api/dbSchema.py"], "", (), "user_data"),
            (["services/api/jwtHelper.ts"], "", (), "auth"),
            ([r"tools\dispatcher\runner.py"], "", (), "dispatcher_security"),
            ([r".github\workflows\ci.yml"], "", (), "dispatcher_security"),
            (["Makefile"], "", (), "dispatcher_security"),
            (["package-lock.json"], "", (), "dispatcher_security"),
            (["CLAUDE.md"], "", (), "dispatcher_security"),
            (["docs/security_note.md"], "Add rate limit and sandbox check", (), "secrets"),
            (["docs/readme.md"], "", ("security-review",), "security_label"),
        )
        for files, body, labels, expected in cases:
            with self.subTest(files=files, expected=expected):
                required, reasons = requires_security_review(files, issue_body=body, labels=labels)
                self.assertTrue(required)
                self.assertIn(expected, reasons)

        # Pure docs change with no triggers does not mandate Security review.
        required, reasons = requires_security_review(["docs/UX/notes.md"], issue_body="Polish typos")
        self.assertFalse(required)
        self.assertEqual((), reasons)

    def test_qa_always_required_and_security_conditional(self) -> None:
        report = self._passing_report()
        qa_ok = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="qa-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
            criterion_coverage=FULL_QA_COVERAGE,
        )
        sec_ok = ReviewVerdict(
            role="security",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="sec-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
        )

        # Non-security change passes with QA only.
        docs_gate = run_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["docs/UX/notes.md"],
            diff_summary="docs tweak",
            validation_report=report,  # type: ignore[arg-type]
            qa_reviewer=FakeReviewer(qa_ok),
        )
        self.assertTrue(docs_gate.passed)
        self.assertTrue(docs_gate.qa_required)
        self.assertFalse(docs_gate.security_required)

        # Security-scoped change fails without Security verdict, passes with independent Security verdict.
        missing_sec = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["tools/dispatcher/reviews.py"],
            validation_report=report,  # type: ignore[arg-type]
            qa_verdict=qa_ok,
        )
        self.assertFalse(missing_sec.passed)
        self.assertTrue(missing_sec.security_required)

        with_sec = run_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["tools/dispatcher/reviews.py"],
            diff_summary="review gate",
            validation_report=report,  # type: ignore[arg-type]
            qa_reviewer=FakeReviewer(qa_ok),
            security_reviewer=FakeReviewer(sec_ok),
        )
        self.assertTrue(with_sec.passed)

    def test_blocks_self_approval_stale_commit_non_readonly_and_missing_coverage(self) -> None:
        report = self._passing_report()

        # Self-approval blocked.
        self_verdict = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="impl-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
            criterion_coverage=FULL_QA_COVERAGE,
        )
        res_self = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["docs/note.md"],
            validation_report=report,  # type: ignore[arg-type]
            qa_verdict=self_verdict,
        )
        self.assertFalse(res_self.passed)
        self.assertTrue(any("self-approval" in r for r in res_self.blocking_reasons))

        # Stale commit blocked.
        stale = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_B,
            reviewer_id="qa-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
            criterion_coverage=FULL_QA_COVERAGE,
        )
        res_stale = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["docs/note.md"],
            validation_report=report,  # type: ignore[arg-type]
            qa_verdict=stale,
        )
        self.assertFalse(res_stale.passed)
        self.assertTrue(any("stale" in r for r in res_stale.blocking_reasons))

        # Non-read-only review blocked.
        rw = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="qa-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
            criterion_coverage=FULL_QA_COVERAGE,
            read_only=False,
        )
        res_rw = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["docs/note.md"],
            validation_report=report,  # type: ignore[arg-type]
            qa_verdict=rw,
        )
        self.assertFalse(res_rw.passed)
        self.assertTrue(any("read-only" in r for r in res_rw.blocking_reasons))

        # Missing criterion coverage blocked.
        missing_cov = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="qa-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
            criterion_coverage={"Commands execute cleanly.": "PASS"},
        )
        res_cov = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["docs/note.md"],
            validation_report=report,  # type: ignore[arg-type]
            qa_verdict=missing_cov,
        )
        self.assertFalse(res_cov.passed)
        self.assertTrue(any("missing coverage" in r for r in res_cov.blocking_reasons))

        # Cross-issue validation report blocked.
        wrong_issue_report = run_validation_plan(
            issue_number=18,
            issue_body=ISSUE_BODY,
            candidate_commit=COMMIT_A,
            workspace_path=Path("/tmp/ws/issue-18"),
            command_runner=FakeCommandRunner(),
            evidence_map=FULL_EVIDENCE,
        )
        ok_qa = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="qa-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
            criterion_coverage=FULL_QA_COVERAGE,
        )
        res_cross = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["docs/note.md"],
            validation_report=wrong_issue_report,
            qa_verdict=ok_qa,
        )
        self.assertFalse(res_cross.passed)
        self.assertTrue(any("targets issue #18" in r for r in res_cross.blocking_reasons))

        # Unicode homoglyph / zero-width reviewer_id and string read_only blocked.
        for bad_reviewer in ("ｉｍｐｌ-agent-1", "impl\u200b-agent-1", "іmpl-agent-1"):
            with self.subTest(bad_reviewer=bad_reviewer):
                spoof = ReviewVerdict(
                    role="qa",
                    issue_number=19,
                    candidate_commit=COMMIT_A,
                    reviewer_id=bad_reviewer,
                    implementer_id="impl-agent-1",
                    disposition="APPROVE",
                    criterion_coverage=FULL_QA_COVERAGE,
                )
                self.assertFalse(
                    evaluate_review_gates(
                        issue_number=19,
                        candidate_commit=COMMIT_A,
                        implementer_id="impl-agent-1",
                        changed_files=["docs/note.md"],
                        validation_report=report,  # type: ignore[arg-type]
                        qa_verdict=spoof,
                    ).passed
                )
        str_ro = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="qa-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
            criterion_coverage=FULL_QA_COVERAGE,
            read_only="false",  # type: ignore[arg-type]
        )
        self.assertFalse(
            evaluate_review_gates(
                issue_number=19,
                candidate_commit=COMMIT_A,
                implementer_id="impl-agent-1",
                changed_files=["docs/note.md"],
                validation_report=report,  # type: ignore[arg-type]
                qa_verdict=str_ro,
            ).passed
        )

        # Identical reviewer cannot approve both QA and Security.
        same_sec = ReviewVerdict(
            role="security",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="qa-agent-1",
            implementer_id="impl-agent-1",
            disposition="APPROVE",
        )
        res_same = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-agent-1",
            changed_files=["tools/dispatcher/reviews.py"],
            validation_report=report,  # type: ignore[arg-type]
            qa_verdict=ok_qa,
            security_verdict=same_sec,
        )
        self.assertFalse(res_same.passed)
        self.assertTrue(any("distinct independent reviewers" in r for r in res_same.blocking_reasons))

        # Optional security rejection still blocks non-security-scoped issue.
        opt_reject = ReviewVerdict(
            role="security",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="sec-agent-1",
            implementer_id="impl-agent-1",
            disposition="REQUEST_CHANGES",
            findings=("unexpected secret exposure",),
        )
        self.assertFalse(
            evaluate_review_gates(
                issue_number=19,
                candidate_commit=COMMIT_A,
                implementer_id="impl-agent-1",
                changed_files=["docs/UX/notes.md"],
                validation_report=report,  # type: ignore[arg-type]
                qa_verdict=ok_qa,
                security_verdict=opt_reject,
            ).passed
        )


class LifecycleStatusTests(unittest.TestCase):
    def test_rework_cycle_revalidation_and_human_merge_required_for_done(self) -> None:
        report_a = run_validation_plan(
            issue_number=19,
            issue_body=ISSUE_BODY,
            candidate_commit=COMMIT_A,
            workspace_path=Path("/tmp/ws/issue-19"),
            command_runner=FakeCommandRunner(),
            evidence_map=FULL_EVIDENCE,
        )
        qa_reject = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_A,
            reviewer_id="qa-1",
            implementer_id="impl-1",
            disposition="REQUEST_CHANGES",
            findings=(f"missing edge check leak={CANARY_SECRET}",),
        )
        gate_reject = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_A,
            implementer_id="impl-1",
            changed_files=["tools/dispatcher/validation.py"],
            validation_report=report_a,
            qa_verdict=qa_reject,
            redact_secrets=(CANARY_SECRET,),
        )
        self.assertFalse(gate_reject.passed)

        rec = create_task_state(19, COMMIT_A)
        rec = transition_task_state(rec, "validation", actor="dispatcher", reason="starting validation")
        rec = transition_task_state(
            rec, "qa_review", actor="dispatcher", reason="validation passed", validation_report=report_a
        )
        # Cannot jump straight to ready_for_pr or done with rejected review.
        with self.assertRaises(TaskTransitionError):
            transition_task_state(
                rec, "ready_for_pr", actor="dispatcher", reason="skip", validation_report=report_a, review_gate=gate_reject
            )
        with self.assertRaises(TaskTransitionError):
            transition_task_state(
                rec, "done", actor="impl-1", reason="claim done", validation_report=report_a, review_gate=gate_reject
            )

        # Send to rework with redacted blocking reason, then retry on new commit B.
        rec = transition_task_state(
            rec,
            "rework",
            actor="dispatcher",
            reason="QA requested changes",
            review_gate=gate_reject,
            redact_secrets=(CANARY_SECRET,),
        )
        self.assertEqual("rework", rec.state)
        self.assertNotIn(CANARY_SECRET, json.dumps(rec.blocking_reasons))

        rec = transition_task_state(
            rec, "in_progress", actor="dispatcher", reason="rework started", new_candidate_commit=COMMIT_B
        )
        self.assertEqual(2, rec.attempt)
        self.assertEqual(COMMIT_B, rec.candidate_commit)

        report_b = run_validation_plan(
            issue_number=19,
            issue_body=ISSUE_BODY,
            candidate_commit=COMMIT_B,
            workspace_path=Path("/tmp/ws/issue-19"),
            command_runner=FakeCommandRunner(),
            evidence_map=FULL_EVIDENCE,
        )
        qa_ok = ReviewVerdict(
            role="qa",
            issue_number=19,
            candidate_commit=COMMIT_B,
            reviewer_id="qa-1",
            implementer_id="impl-1",
            disposition="APPROVE",
            criterion_coverage=FULL_QA_COVERAGE,
        )
        sec_ok = ReviewVerdict(
            role="security",
            issue_number=19,
            candidate_commit=COMMIT_B,
            reviewer_id="sec-1",
            implementer_id="impl-1",
            disposition="APPROVE",
        )
        gate_ok = evaluate_review_gates(
            issue_number=19,
            candidate_commit=COMMIT_B,
            implementer_id="impl-1",
            changed_files=["tools/dispatcher/validation.py"],
            validation_report=report_b,
            qa_verdict=qa_ok,
            security_verdict=sec_ok,
        )
        self.assertTrue(gate_ok.passed)

        rec = transition_task_state(rec, "validation", actor="dispatcher", reason="revalidate")
        rec = transition_task_state(
            rec, "qa_review", actor="dispatcher", reason="checks passed", validation_report=report_b
        )
        rec = transition_task_state(
            rec,
            "security_review",
            actor="dispatcher",
            reason="qa approved",
            validation_report=report_b,
            review_gate=gate_ok,
        )
        rec = transition_task_state(
            rec,
            "ready_for_pr",
            actor="dispatcher",
            reason="all gates passed",
            validation_report=report_b,
            review_gate=gate_ok,
        )
        # Cannot mutate candidate_commit when advancing to awaiting_human_merge.
        with self.assertRaises(TaskTransitionError):
            transition_task_state(
                rec,
                "awaiting_human_merge",
                actor="dispatcher",
                reason="sneak commit change",
                new_candidate_commit=COMMIT_A,
            )

        rec = transition_task_state(rec, "awaiting_human_merge", actor="dispatcher", reason="draft PR opened")

        # Cannot mark Done without verified human merge (including truthy non-bool).
        for bad_merge in (False, "true"):
            with self.subTest(bad_merge=bad_merge):
                with self.assertRaises(TaskTransitionError):
                    transition_task_state(
                        rec,
                        "done",
                        actor="dispatcher",
                        reason="no merge yet",
                        validation_report=report_b,
                        review_gate=gate_ok,
                        human_merge_verified=bad_merge,  # type: ignore[arg-type]
                    )

        rec = transition_task_state(
            rec,
            "done",
            actor="dispatcher",
            reason=f"human merged leak={CANARY_SECRET}",
            validation_report=report_b,
            review_gate=gate_ok,
            human_merge_verified=True,
            merged_commit=COMMIT_B,
            redact_secrets=(CANARY_SECRET,),
        )
        self.assertEqual("done", rec.state)

        summary = format_status_summary(
            rec,
            validation_report=report_b,
            review_gate=gate_ok,
            redact_secrets=(CANARY_SECRET,),
        )
        self.assertEqual("done", summary["state"])
        self.assertEqual(2, summary["attempt"])
        self.assertNotIn(CANARY_SECRET, json.dumps(summary))


if __name__ == "__main__":
    unittest.main()
