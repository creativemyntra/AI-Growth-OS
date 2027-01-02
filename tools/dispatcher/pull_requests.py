"""Gated, idempotent draft PR creation and human-merge state reconciliation."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from typing import Callable, Iterable, Mapping, Protocol

from .handoff import BrowserHandoffAdapter, HandoffResult, build_pr_handoff, validate_github_pr_url
from .process_env import (
    extract_sensitive_env_values,
    redact_text,
    sanitize_control_chars,
    truncate_text,
)
from .reviews import ReviewGateResult
from .status import TaskStateRecord, transition_task_state
from .validation import ValidationReport, validate_candidate_commit
from .workspaces import validate_base_ref, validate_issue_number


_REPO_RE = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")
_VALID_PR_STATES = frozenset({"open", "closed", "merged"})
_MAX_PR_BODY_BYTES = 60_000
_MAX_PR_TITLE_BYTES = 200
_MAX_TIMEOUT_SECONDS = 120.0
_PR_JSON_FIELDS = "number,url,state,isDraft,isCrossRepository,headRefName,headRefOid,baseRefName,mergeCommit"

CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


class PullRequestPolicyError(ValueError):
    """Raised when draft PR creation or reconciliation violates workflow policy."""


class PullRequestClientError(RuntimeError):
    """Raised when the GitHub PR adapter fails or returns invalid data."""


@dataclass(frozen=True)
class PullRequestRef:
    """Normalized snapshot of one GitHub pull request."""

    number: int
    url: str
    state: str  # "open" | "closed" | "merged"
    is_draft: bool
    head_branch: str
    head_sha: str
    base_branch: str
    merge_commit: str | None = None
    is_cross_repository: bool = False


@dataclass(frozen=True)
class DraftPrRequest:
    """Validated payload passed to PullRequestClient.create_draft_pr."""

    issue_number: int
    title: str
    head_branch: str
    base_branch: str
    candidate_commit: str
    body: str


class PullRequestClient(Protocol):
    """Narrow draft-only PR boundary: exposes NO mark_ready, approve, or merge methods."""

    def find_existing_pr(self, head_branch: str, issue_number: int) -> PullRequestRef | None:
        ...

    def create_draft_pr(self, request: DraftPrRequest) -> PullRequestRef:
        ...

    def get_pr_state(self, pr_number: int) -> PullRequestRef:
        ...


@dataclass(frozen=True)
class CreateOrReuseResult:
    """Outcome of gated, idempotent draft PR creation/reuse."""

    pr: PullRequestRef
    created: bool
    handoff: HandoffResult


@dataclass(frozen=True)
class ReconcileResult:
    """Outcome of reconciling live PR state into the task lifecycle state machine."""

    task_state: TaskStateRecord
    pr_state: str
    outcome: str  # "awaiting_human_merge" | "merged_done" | "closed_unmerged" | "stale_head" | "blocked"
    reason: str


def validate_repository(repository: str) -> str:
    if not isinstance(repository, str) or not _REPO_RE.fullmatch(repository):
        raise PullRequestPolicyError(f"repository must use owner/name form: {repository!r}")
    owner, name = repository.split("/", 1)
    if owner in {".", ".."} or name in {".", ".."} or owner.startswith("-") or name.startswith("-"):
        raise PullRequestPolicyError(f"unsafe repository identifier: {repository!r}")
    return repository


def _clean_line(text: str, secrets_tuple: tuple[str, ...], max_bytes: int = 256) -> str:
    single_line = " ".join(text.splitlines()).strip()
    return truncate_text(sanitize_control_chars(redact_text(single_line, secrets_tuple)), max_bytes)


def _clean_block(text: str, secrets_tuple: tuple[str, ...], max_bytes: int = 2048) -> str:
    return truncate_text(sanitize_control_chars(redact_text(text.strip(), secrets_tuple)), max_bytes)


def _parse_pr_payload(payload: object, *, repository: str, expected_number: int | None = None) -> PullRequestRef:
    if not isinstance(payload, dict):
        raise PullRequestClientError("GitHub PR response must be a JSON object")
    number = payload.get("number")
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        raise PullRequestClientError("GitHub PR payload has invalid number")
    if expected_number is not None and number != expected_number:
        raise PullRequestClientError(f"GitHub PR response #{number} does not match requested #{expected_number}")

    raw_url = payload.get("url")
    if not isinstance(raw_url, str):
        raise PullRequestClientError("GitHub PR payload missing url")
    url = validate_github_pr_url(raw_url, expected_repository=repository, expected_number=number)

    raw_state = payload.get("state")
    if not isinstance(raw_state, str) or raw_state.lower() not in _VALID_PR_STATES:
        raise PullRequestClientError(f"GitHub PR payload has invalid state: {raw_state!r}")
    state = raw_state.lower()

    is_draft = payload.get("isDraft")
    if not isinstance(is_draft, bool):
        raise PullRequestClientError("GitHub PR payload has non-boolean isDraft")

    head_branch = payload.get("headRefName")
    base_branch = payload.get("baseRefName")
    head_sha = payload.get("headRefOid")
    if not isinstance(head_branch, str) or not head_branch:
        raise PullRequestClientError("GitHub PR payload missing headRefName")
    if not isinstance(base_branch, str) or not base_branch:
        raise PullRequestClientError("GitHub PR payload missing baseRefName")
    if not isinstance(head_sha, str) or not head_sha:
        raise PullRequestClientError("GitHub PR payload missing headRefOid")
    head_sha = validate_candidate_commit(head_sha)

    merge_commit: str | None = None
    raw_merge_commit = payload.get("mergeCommit")
    if isinstance(raw_merge_commit, dict):
        oid = raw_merge_commit.get("oid")
        if isinstance(oid, str) and oid:
            merge_commit = validate_candidate_commit(oid)
    elif isinstance(raw_merge_commit, str) and raw_merge_commit:
        merge_commit = validate_candidate_commit(raw_merge_commit)

    is_cross_repository = payload.get("isCrossRepository", False)
    if not isinstance(is_cross_repository, bool):
        raise PullRequestClientError("GitHub PR payload has non-boolean isCrossRepository")

    return PullRequestRef(
        number=number,
        url=url,
        state=state,
        is_draft=is_draft,
        head_branch=head_branch,
        head_sha=head_sha,
        base_branch=base_branch,
        merge_commit=merge_commit,
        is_cross_repository=is_cross_repository,
    )


class GitHubCliPullRequestClient:
    """Allowlisted `gh` CLI adapter supporting only lookup, view, and draft PR creation."""

    def __init__(
        self,
        repository: str,
        *,
        timeout_seconds: float = 30.0,
        run: CommandRunner = subprocess.run,
    ) -> None:
        self.repository = validate_repository(repository)
        if isinstance(timeout_seconds, bool) or timeout_seconds <= 0 or timeout_seconds > _MAX_TIMEOUT_SECONDS:
            raise PullRequestPolicyError(f"timeout_seconds must be in (0, {_MAX_TIMEOUT_SECONDS}]")
        self.timeout_seconds = timeout_seconds
        self._run = run

    def _run_gh(self, args: list[str], *, stdin_text: str | None = None) -> str:
        command = ["gh", *args]
        try:
            result = self._run(
                command,
                check=False,
                capture_output=True,
                text=True,
                input=stdin_text,
                timeout=self.timeout_seconds,
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise PullRequestClientError(f"GitHub CLI PR operation failed: {type(exc).__name__}") from None
        if result.returncode != 0:
            raise PullRequestClientError(f"GitHub CLI PR operation failed with exit code {result.returncode}")
        return result.stdout

    def find_existing_pr(self, head_branch: str, issue_number: int) -> PullRequestRef | None:
        validate_issue_number(issue_number)
        head_branch = validate_base_ref(head_branch)
        stdout = self._run_gh(
            [
                "pr",
                "list",
                f"--repo={self.repository}",
                "--state",
                "open",
                f"--head={head_branch}",
                "--limit",
                "100",
                "--json",
                _PR_JSON_FIELDS,
            ]
        )
        try:
            payloads = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise PullRequestClientError("GitHub CLI returned invalid PR list JSON") from exc
        if not isinstance(payloads, list):
            raise PullRequestClientError("GitHub CLI PR list response must be a JSON array")
        parsed = [_parse_pr_payload(item, repository=self.repository) for item in payloads]
        # Exclude cross-repository fork PRs and verify exact head_branch match.
        same_repo_open = [
            pr
            for pr in parsed
            if pr.state == "open" and not pr.is_cross_repository and pr.head_branch == head_branch
        ]
        return same_repo_open[0] if same_repo_open else None

    def create_draft_pr(self, request: DraftPrRequest) -> PullRequestRef:
        validate_issue_number(request.issue_number)
        head = validate_base_ref(request.head_branch)
        base = validate_base_ref(request.base_branch)
        if head == base:
            raise PullRequestPolicyError("head_branch must differ from base_branch")
        if (
            not isinstance(request.title, str)
            or not request.title.strip()
            or any(ch in request.title for ch in ("\x00", "\r", "\n"))
            or len(request.title.encode("utf-8")) > _MAX_PR_TITLE_BYTES
        ):
            raise PullRequestPolicyError("PR title must be a bounded single-line non-empty string")
        if not isinstance(request.body, str) or "\x00" in request.body or len(request.body.encode("utf-8")) > _MAX_PR_BODY_BYTES:
            raise PullRequestPolicyError("PR body must be a bounded string without null bytes")
        stdout = self._run_gh(
            [
                "pr",
                "create",
                f"--repo={self.repository}",
                "--draft",
                f"--base={base}",
                f"--head={head}",
                f"--title={request.title}",
                "--body-file",
                "-",
            ],
            stdin_text=request.body,
        )
        pr_url = stdout.strip().splitlines()[-1].strip() if stdout.strip() else ""
        validated_url = validate_github_pr_url(pr_url, expected_repository=self.repository)
        pr_number = int(validated_url.rsplit("/", 1)[1])
        return self.get_pr_state(pr_number)

    def get_pr_state(self, pr_number: int) -> PullRequestRef:
        pr_number = validate_issue_number(pr_number)
        stdout = self._run_gh(
            [
                "pr",
                "view",
                str(pr_number),
                "--repo",
                self.repository,
                "--json",
                _PR_JSON_FIELDS,
            ]
        )
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise PullRequestClientError(f"GitHub CLI returned invalid JSON for PR #{pr_number}") from exc
        return _parse_pr_payload(payload, repository=self.repository, expected_number=pr_number)


def render_pr_body(
    *,
    issue_number: int,
    summary: str,
    candidate_commit: str,
    head_branch: str,
    validation_report: ValidationReport,
    review_gate: ReviewGateResult,
    risks: Iterable[str] = (),
    limitations: Iterable[str] = (),
    unrun_checks: Iterable[str] = (),
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> str:
    """Render a deterministic, secret-redacted draft PR body from verified gate evidence."""
    issue_number = validate_issue_number(issue_number)
    commit = validate_candidate_commit(candidate_commit)
    head_branch = validate_base_ref(head_branch)
    source_parent_env = os.environ if parent_env is None else parent_env
    secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_parent_env))

    lines: list[str] = [
        "## Summary",
        _clean_block(summary, secrets_tuple, 2048),
        "",
        f"Closes #{issue_number}",
        "",
        "## Traceability",
        f"- Issue: #{issue_number}",
        f"- Branch: `{head_branch}`",
        f"- Candidate commit: `{commit}`",
        "",
        "## Verification",
    ]
    for check in validation_report.checks:
        status_label = "PASS" if check.passed else f"FAIL (exit={check.exit_code})"
        cmd_clean = _clean_line(check.command_text, secrets_tuple, 256).replace("`", "'")
        log_ref = _clean_line(check.log_ref or "none", secrets_tuple, 128).replace("`", "'")
        lines.append(f"- `{cmd_clean}` -> **{status_label}** ({check.duration_seconds}s, ref: `{log_ref}`)")

    lines.extend(["", "## Acceptance evidence", "| Criterion | Status | Evidence |", "|---|---|---|"])
    for crit in validation_report.criteria:
        c_text = _clean_line(crit.criterion, secrets_tuple, 256).replace("|", "\\|")
        e_text = _clean_line(crit.evidence, secrets_tuple, 256).replace("|", "\\|")
        lines.append(f"| {c_text} | {crit.status.upper()} | {e_text} |")

    lines.extend(["", "## Independent reviews"])
    lines.append(f"- QA required: `{review_gate.qa_required}`")
    clean_sec_reasons = [_clean_line(r, secrets_tuple, 64) for r in review_gate.security_reasons]
    lines.append(
        f"- Security required: `{review_gate.security_required}`"
        + (f" ({', '.join(clean_sec_reasons)})" if clean_sec_reasons else "")
    )
    for verdict in review_gate.verdicts:
        reviewer = _clean_line(verdict.reviewer_id, secrets_tuple, 128)
        lines.append(
            f"- **{verdict.role.upper()}**: `{verdict.disposition}` "
            f"(reviewer: `{reviewer}`, commit: `{verdict.candidate_commit}`, findings: {len(verdict.findings)})"
        )

    lines.extend(["", "## Risks, limitations, and unrun checks"])
    extra_items = [
        *[f"Risk: {_clean_line(item, secrets_tuple, 256)}" for item in risks],
        *[f"Limitation: {_clean_line(item, secrets_tuple, 256)}" for item in limitations],
        *[f"UNRUN: {_clean_line(item, secrets_tuple, 256)}" for item in unrun_checks],
    ]
    if extra_items:
        lines.extend(f"- {item}" for item in extra_items)
    else:
        lines.append("- None reported.")

    lines.extend(["", "Leaving as **Draft PR** for human review and merge per `WORKFLOW.md`."])
    return truncate_text("\n".join(lines), _MAX_PR_BODY_BYTES)


def _assert_gates_for_pr(
    *,
    issue_number: int,
    candidate_commit: str,
    validation_report: ValidationReport,
    review_gate: ReviewGateResult,
) -> None:
    if not validation_report.passed:
        raise PullRequestPolicyError("cannot open draft PR before validation report passes")
    if not review_gate.passed:
        raise PullRequestPolicyError("cannot open draft PR before required independent review gates pass")
    if validation_report.issue_number != issue_number or review_gate.issue_number != issue_number:
        raise PullRequestPolicyError("validation/review report does not match issue number")
    if (
        validation_report.candidate_commit.lower() != candidate_commit
        or review_gate.candidate_commit.lower() != candidate_commit
    ):
        raise PullRequestPolicyError("validation/review report commit does not match candidate commit")


def create_or_reuse_draft_pr(
    *,
    client: PullRequestClient,
    repository: str,
    issue_number: int,
    title: str,
    summary: str,
    head_branch: str,
    base_branch: str,
    candidate_commit: str,
    validation_report: ValidationReport,
    review_gate: ReviewGateResult,
    browser_opener: BrowserHandoffAdapter | None = None,
    risks: Iterable[str] = (),
    limitations: Iterable[str] = (),
    unrun_checks: Iterable[str] = (),
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> CreateOrReuseResult:
    """Create a draft PR only after all gates pass, or idempotently reuse an existing PR."""
    repository = validate_repository(repository)
    issue_number = validate_issue_number(issue_number)
    commit = validate_candidate_commit(candidate_commit)
    head_branch = validate_base_ref(head_branch)
    base_branch = validate_base_ref(base_branch)
    if head_branch == base_branch:
        raise PullRequestPolicyError("head_branch must differ from base_branch")

    _assert_gates_for_pr(
        issue_number=issue_number,
        candidate_commit=commit,
        validation_report=validation_report,
        review_gate=review_gate,
    )

    source_parent_env = os.environ if parent_env is None else parent_env
    secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_parent_env))

    existing = client.find_existing_pr(head_branch, issue_number)
    if existing is not None and existing.state == "open":
        validate_github_pr_url(existing.url, expected_repository=repository, expected_number=existing.number)
        if existing.is_cross_repository:
            raise PullRequestPolicyError("refusing to reuse cross-repository fork PR")
        if existing.head_branch != head_branch or existing.base_branch != base_branch:
            raise PullRequestPolicyError("existing PR branches do not match requested head/base")
        if existing.head_sha.lower() != commit:
            raise PullRequestPolicyError("existing PR head SHA does not match validated candidate commit")
        handoff = build_pr_handoff(
            existing.number,
            existing.url,
            repository=repository,
            browser_opener=browser_opener,
            redact_secrets=secrets_tuple,
        )
        return CreateOrReuseResult(pr=existing, created=False, handoff=handoff)

    clean_title = _clean_line(title, secrets_tuple, _MAX_PR_TITLE_BYTES)
    if not clean_title:
        raise PullRequestPolicyError("PR title must be non-empty")
    body = render_pr_body(
        issue_number=issue_number,
        summary=summary,
        candidate_commit=commit,
        head_branch=head_branch,
        validation_report=validation_report,
        review_gate=review_gate,
        risks=risks,
        limitations=limitations,
        unrun_checks=unrun_checks,
        redact_secrets=secrets_tuple,
        parent_env=source_parent_env,
    )
    request = DraftPrRequest(
        issue_number=issue_number,
        title=clean_title,
        head_branch=head_branch,
        base_branch=base_branch,
        candidate_commit=commit,
        body=body,
    )
    created_pr = client.create_draft_pr(request)
    validate_github_pr_url(created_pr.url, expected_repository=repository, expected_number=created_pr.number)
    if created_pr.is_draft is not True:
        raise PullRequestPolicyError("created PR must remain a draft for human review")
    if created_pr.is_cross_repository:
        raise PullRequestPolicyError("created PR must not be a cross-repository fork PR")
    if created_pr.head_branch != head_branch or created_pr.base_branch != base_branch:
        raise PullRequestPolicyError("created PR branches do not match requested head/base")
    if created_pr.head_sha.lower() != commit:
        raise PullRequestPolicyError("created PR head SHA does not match validated candidate commit")

    handoff = build_pr_handoff(
        created_pr.number,
        created_pr.url,
        repository=repository,
        browser_opener=browser_opener,
        redact_secrets=secrets_tuple,
    )
    return CreateOrReuseResult(pr=created_pr, created=True, handoff=handoff)


def reconcile_pr_state(
    *,
    client: PullRequestClient,
    repository: str,
    pr_number: int,
    task_state: TaskStateRecord,
    validation_report: ValidationReport,
    review_gate: ReviewGateResult,
    expected_head_branch: str | None = None,
    expected_base_branch: str | None = None,
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> ReconcileResult:
    """Reconcile live GitHub PR state without ever modifying human merge decisions."""
    repository = validate_repository(repository)
    pr_number = validate_issue_number(pr_number)
    pr = client.get_pr_state(pr_number)
    validate_github_pr_url(pr.url, expected_repository=repository, expected_number=pr_number)

    def _block(reason: str, outcome: str) -> ReconcileResult:
        next_state = (
            task_state
            if task_state.state == "blocked"
            else transition_task_state(
                task_state,
                "blocked",
                actor="dispatcher",
                reason=reason,
                redact_secrets=redact_secrets,
                parent_env=parent_env,
            )
        )
        return ReconcileResult(task_state=next_state, pr_state=pr.state, outcome=outcome, reason=reason)

    if pr.is_cross_repository:
        return _block(f"PR #{pr_number} is a cross-repository fork PR", "blocked")
    if expected_head_branch is not None and pr.head_branch != expected_head_branch:
        return _block(
            f"PR #{pr_number} head branch ({pr.head_branch}) does not match expected ({expected_head_branch})",
            "blocked",
        )
    if expected_base_branch is not None and pr.base_branch != expected_base_branch:
        return _block(
            f"PR #{pr_number} base branch ({pr.base_branch}) does not match expected ({expected_base_branch})",
            "blocked",
        )

    if pr.head_sha.lower() != task_state.candidate_commit.lower():
        reason = (
            f"PR #{pr_number} head SHA ({pr.head_sha[:7]}) does not match "
            f"validated candidate commit ({task_state.candidate_commit[:7]})"
        )
        return _block(reason, "stale_head")

    if pr.state == "merged":
        if not pr.merge_commit or not validation_report.passed or not review_gate.passed:
            reason = f"PR #{pr_number} merged without verified merge commit SHA or passing evidence"
            return _block(reason, "blocked")
        reason = f"verified human merge of PR #{pr_number} at {pr.merge_commit[:7]}"
        if task_state.state == "done":
            return ReconcileResult(task_state=task_state, pr_state=pr.state, outcome="merged_done", reason=reason)
        current = task_state
        if current.state == "ready_for_pr":
            current = transition_task_state(
                current,
                "awaiting_human_merge",
                actor="dispatcher",
                reason=f"reconciling merged PR #{pr_number}",
                redact_secrets=redact_secrets,
                parent_env=parent_env,
            )
        next_state = transition_task_state(
            current,
            "done",
            actor="dispatcher",
            reason=reason,
            validation_report=validation_report,
            review_gate=review_gate,
            human_merge_verified=True,
            merged_commit=pr.merge_commit,
            redact_secrets=redact_secrets,
            parent_env=parent_env,
        )
        return ReconcileResult(task_state=next_state, pr_state=pr.state, outcome="merged_done", reason=reason)

    if pr.state == "closed":
        reason = f"PR #{pr_number} closed without merge; returning to rework"
        if task_state.state == "rework":
            return ReconcileResult(
                task_state=task_state, pr_state=pr.state, outcome="closed_unmerged", reason=reason
            )
        next_state = transition_task_state(
            task_state,
            "rework",
            actor="dispatcher",
            reason=reason,
            redact_secrets=redact_secrets,
            parent_env=parent_env,
        )
        return ReconcileResult(
            task_state=next_state,
            pr_state=pr.state,
            outcome="closed_unmerged",
            reason=reason,
        )

    reason = f"PR #{pr_number} remains open awaiting human review/merge"
    next_state = (
        transition_task_state(
            task_state,
            "awaiting_human_merge",
            actor="dispatcher",
            reason=reason,
            redact_secrets=redact_secrets,
            parent_env=parent_env,
        )
        if task_state.state == "ready_for_pr"
        else task_state
    )
    return ReconcileResult(
        task_state=next_state,
        pr_state=pr.state,
        outcome="awaiting_human_merge",
        reason=reason,
    )
