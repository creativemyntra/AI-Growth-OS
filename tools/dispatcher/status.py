"""Deterministic task lifecycle state transitions and redacted status summaries."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Mapping

from .process_env import (
    extract_sensitive_env_values,
    redact_text,
    sanitize_control_chars,
    truncate_text,
)
from .reviews import ReviewGateResult, check_single_verdict
from .validation import ValidationReport, validate_candidate_commit
from .workspaces import validate_issue_number


VALID_TASK_STATES = frozenset(
    {
        "in_progress",
        "validation",
        "qa_review",
        "security_review",
        "rework",
        "ready_for_pr",
        "awaiting_human_merge",
        "blocked",
        "done",
    }
)
_ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "in_progress": frozenset({"validation", "blocked"}),
    "validation": frozenset({"qa_review", "rework", "blocked"}),
    "qa_review": frozenset({"security_review", "ready_for_pr", "rework", "blocked"}),
    "security_review": frozenset({"ready_for_pr", "rework", "blocked"}),
    "rework": frozenset({"in_progress", "validation", "blocked"}),
    "ready_for_pr": frozenset({"awaiting_human_merge", "rework", "blocked"}),
    "awaiting_human_merge": frozenset({"done", "rework", "blocked"}),
    "blocked": frozenset({"in_progress", "rework"}),
    "done": frozenset(),
}
_COMMIT_CHANGE_TRANSITIONS = frozenset(
    {
        ("rework", "in_progress"),
        ("rework", "validation"),
        ("blocked", "in_progress"),
    }
)


class TaskTransitionError(RuntimeError):
    """Raised when a requested task lifecycle transition violates workflow gates."""


@dataclass(frozen=True)
class StateTransition:
    """Immutable audit entry for one lifecycle transition."""

    from_state: str
    to_state: str
    actor: str
    reason: str
    candidate_commit: str
    attempt: int
    timestamp: str


@dataclass(frozen=True)
class TaskStateRecord:
    """Current task lifecycle state plus full transition history."""

    issue_number: int
    state: str
    candidate_commit: str
    attempt: int
    history: tuple[StateTransition, ...] = ()
    blocking_reasons: tuple[str, ...] = ()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_task_state(issue_number: int, candidate_commit: str) -> TaskStateRecord:
    issue_number = validate_issue_number(issue_number)
    commit = validate_candidate_commit(candidate_commit)
    return TaskStateRecord(
        issue_number=issue_number,
        state="in_progress",
        candidate_commit=commit,
        attempt=1,
    )


def _assert_validation_matches(
    validation_report: ValidationReport | None,
    *,
    issue_number: int,
    commit: str,
) -> ValidationReport:
    if validation_report is None or not validation_report.passed:
        raise TaskTransitionError("passing validation report required for this transition")
    if validation_report.issue_number != issue_number:
        raise TaskTransitionError("validation report does not match task issue number")
    if validation_report.candidate_commit.lower() != commit:
        raise TaskTransitionError("validation report commit does not match candidate commit")
    return validation_report


def _assert_review_gate_matches(
    review_gate: ReviewGateResult | None,
    *,
    issue_number: int,
    commit: str,
) -> ReviewGateResult:
    if review_gate is None or not review_gate.passed:
        raise TaskTransitionError("passing independent review gates required for this transition")
    if review_gate.issue_number != issue_number:
        raise TaskTransitionError("review gate does not match task issue number")
    if review_gate.candidate_commit.lower() != commit:
        raise TaskTransitionError("review gate commit does not match candidate commit")
    return review_gate


def transition_task_state(
    record: TaskStateRecord,
    to_state: str,
    *,
    actor: str,
    reason: str,
    validation_report: ValidationReport | None = None,
    review_gate: ReviewGateResult | None = None,
    human_merge_verified: bool = False,
    merged_commit: str | None = None,
    new_candidate_commit: str | None = None,
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> TaskStateRecord:
    """Enforce deterministic workflow gates before advancing task state."""
    if not isinstance(actor, str) or not actor.strip():
        raise TaskTransitionError("transition actor must be non-empty")
    if not isinstance(reason, str) or not reason.strip():
        raise TaskTransitionError("transition reason must be non-empty")
    if to_state not in VALID_TASK_STATES:
        raise TaskTransitionError(f"unsupported task state: {to_state!r}")
    if to_state not in _ALLOWED_TRANSITIONS[record.state]:
        raise TaskTransitionError(f"illegal transition: {record.state} -> {to_state}")

    if new_candidate_commit is not None:
        if (record.state, to_state) not in _COMMIT_CHANGE_TRANSITIONS:
            raise TaskTransitionError(
                f"new_candidate_commit is not allowed on transition {record.state} -> {to_state}"
            )
        commit = validate_candidate_commit(new_candidate_commit)
    else:
        commit = record.candidate_commit

    blocking: list[str] = []

    if to_state == "qa_review":
        _assert_validation_matches(validation_report, issue_number=record.issue_number, commit=commit)

    elif to_state == "security_review":
        val_report = _assert_validation_matches(
            validation_report, issue_number=record.issue_number, commit=commit
        )
        if review_gate is None or not review_gate.security_required:
            raise TaskTransitionError("security_review transition requires a scoped security_required gate")
        if review_gate.issue_number != record.issue_number:
            raise TaskTransitionError("review gate does not match task issue number")
        if review_gate.candidate_commit.lower() != commit:
            raise TaskTransitionError("review gate commit does not match candidate commit")
        qa_verdicts = [v for v in review_gate.verdicts if v.role == "qa"]
        if len(qa_verdicts) != 1:
            raise TaskTransitionError("security_review requires exactly one independent QA verdict")
        qa_errors = check_single_verdict(
            role="qa",
            verdict=qa_verdicts[0],
            issue_number=record.issue_number,
            candidate_commit=commit,
            implementer_id=qa_verdicts[0].implementer_id,
            validation_report=val_report,
        )
        if qa_errors:
            raise TaskTransitionError(f"cannot enter security_review: {'; '.join(qa_errors)}")

    elif to_state == "ready_for_pr":
        _assert_validation_matches(validation_report, issue_number=record.issue_number, commit=commit)
        _assert_review_gate_matches(review_gate, issue_number=record.issue_number, commit=commit)

    elif to_state == "done":
        _assert_validation_matches(validation_report, issue_number=record.issue_number, commit=commit)
        _assert_review_gate_matches(review_gate, issue_number=record.issue_number, commit=commit)
        if human_merge_verified is not True or not merged_commit:
            raise TaskTransitionError("cannot mark done before human-approved PR merge is verified")
        validate_candidate_commit(merged_commit)

    elif to_state == "rework":
        if validation_report is not None and not validation_report.passed:
            blocking.extend(validation_report.blocking_reasons)
        if review_gate is not None and not review_gate.passed:
            blocking.extend(review_gate.blocking_reasons)

    elif to_state == "blocked":
        blocking.append(reason)

    source_parent_env = os.environ if parent_env is None else parent_env
    secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_parent_env))
    safe_actor = truncate_text(sanitize_control_chars(redact_text(actor, secrets_tuple)), 128)
    safe_reason = truncate_text(sanitize_control_chars(redact_text(reason, secrets_tuple)), 1024)
    safe_blocking = tuple(
        truncate_text(sanitize_control_chars(redact_text(item, secrets_tuple)), 1024)
        for item in blocking
    )
    next_attempt = record.attempt + 1 if (record.state, to_state) in _COMMIT_CHANGE_TRANSITIONS else record.attempt
    entry = StateTransition(
        from_state=record.state,
        to_state=to_state,
        actor=safe_actor,
        reason=safe_reason,
        candidate_commit=commit,
        attempt=next_attempt,
        timestamp=_utc_now(),
    )
    return TaskStateRecord(
        issue_number=record.issue_number,
        state=to_state,
        candidate_commit=commit,
        attempt=next_attempt,
        history=(*record.history, entry),
        blocking_reasons=safe_blocking,
    )


def format_status_summary(
    record: TaskStateRecord,
    *,
    validation_report: ValidationReport | None = None,
    review_gate: ReviewGateResult | None = None,
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Return a JSON-serializable, secret-redacted status summary."""
    source_parent_env = os.environ if parent_env is None else parent_env
    secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_parent_env))

    def _clean(text: str) -> str:
        return truncate_text(sanitize_control_chars(redact_text(text, secrets_tuple)), 512)

    validation_summary: dict[str, object] | None = None
    if validation_report is not None:
        validation_summary = {
            "passed": validation_report.passed,
            "checks_total": len(validation_report.checks),
            "checks_passed": sum(1 for c in validation_report.checks if c.passed),
            "criteria_total": len(validation_report.criteria),
            "criteria_passed": sum(1 for c in validation_report.criteria if c.status == "pass"),
            "blocking_reasons": [_clean(r) for r in validation_report.blocking_reasons],
        }

    review_summary: dict[str, object] | None = None
    if review_gate is not None:
        review_summary = {
            "passed": review_gate.passed,
            "qa_required": review_gate.qa_required,
            "security_required": review_gate.security_required,
            "security_reasons": list(review_gate.security_reasons),
            "verdicts": [
                {
                    "role": v.role,
                    "disposition": v.disposition,
                    "reviewer_id": _clean(v.reviewer_id),
                    "candidate_commit": v.candidate_commit,
                    "findings_count": len(v.findings),
                }
                for v in review_gate.verdicts
            ],
            "blocking_reasons": [_clean(r) for r in review_gate.blocking_reasons],
        }

    return {
        "issue_number": record.issue_number,
        "state": record.state,
        "attempt": record.attempt,
        "candidate_commit": record.candidate_commit,
        "blocking_reasons": [_clean(r) for r in record.blocking_reasons],
        "validation": validation_summary,
        "reviews": review_summary,
        "history": [
            {
                "from_state": h.from_state,
                "to_state": h.to_state,
                "actor": _clean(h.actor),
                "reason": _clean(h.reason),
                "candidate_commit": h.candidate_commit,
                "attempt": h.attempt,
                "timestamp": h.timestamp,
            }
            for h in record.history
        ],
    }
