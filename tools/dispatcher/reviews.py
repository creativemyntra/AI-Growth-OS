"""Independent QA and conditional Security review gate evaluation."""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, Mapping, Protocol

from .process_env import (
    extract_sensitive_env_values,
    redact_text,
    sanitize_control_chars,
    truncate_text,
)
from .validation import ValidationReport, is_passing_evidence_text, validate_candidate_commit
from .workspaces import validate_issue_number


VALID_ROLES = frozenset({"qa", "security"})
VALID_DISPOSITIONS = frozenset({"APPROVE", "REQUEST_CHANGES", "BLOCKED"})
_ACTOR_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@\-]{0,127}$")
_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_SECURITY_LABELS = frozenset({"security", "security-review"})
_SECURITY_PATH_RE = re.compile(
    r"(?:^|/)(?:"
    r"tools/dispatcher/"
    r"|\.github/"
    r"|\.devcontainer/"
    r"|scripts/"
    r"|makefile$"
    r"|dockerfile"
    r"|docker-compose"
    r"|firestore\.rules$"
    r"|storage\.rules$"
    r"|requirements.*\.txt$"
    r"|pyproject\.toml$"
    r"|package(?:-lock)?\.json$"
    r"|agents\.md$"
    r"|codex\.md$"
    r"|claude\.md$"
    r"|workflow\.md$"
    r")",
    re.I,
)
_SECURITY_PATTERNS: Mapping[str, re.Pattern[str]] = {
    "auth": re.compile(
        r"(?:^|[^a-z0-9])(?:auth|oauth|oidc|login|signin|sign[_-]?in|session|jwt|rbac|permission|authoriz\w*|mfa|2fa|sso|saml|iam)(?:$|[^a-z0-9])",
        re.I,
    ),
    "user_data": re.compile(
        r"(?:^|[^a-z0-9])(?:privacy|pii|user\s+data|learner|workspace|export|delet\w*|retention|migrations?|schema|database|postgres\w*|sql|billing|payments?|stripe)(?:$|[^a-z0-9])",
        re.I,
    ),
    "ai_mcp": re.compile(
        r"(?:^|[^a-z0-9])(?:mcp|prompts?|llm|openai|anthropic|gemini|model\s+adapter|rag|coach|agents?|evals?)(?:$|[^a-z0-9])",
        re.I,
    ),
    "uploads": re.compile(
        r"(?:^|[^a-z0-9])(?:uploads?|attachments?|object\s+storage|buckets?|s3|gcs|webhook)(?:$|[^a-z0-9])",
        re.I,
    ),
    "secrets": re.compile(
        r"(?:^|[^a-z0-9])(?:secrets?|credentials?|tokens?|api\s*key|keyring|vault|crypto|encrypt\w*|decrypt\w*|hmac|tls|ssl|certs?|ssh|gpg|kms|csrf|cors|csp|xss|ssrf|sandbox|symlinks?|traversal|rate\s*limit|subprocess|pickle)(?:$|[^a-z0-9])|(?:^|/)env(?:\.|$)|\.env(?:\.|$|[^a-z0-9])",
        re.I,
    ),
}


@dataclass(frozen=True)
class ReviewRequest:
    """Read-only review assignment dispatched for a frozen candidate commit."""

    role: str
    issue_number: int
    candidate_commit: str
    implementer_id: str
    read_only: bool = True
    scope_reasons: tuple[str, ...] = ()
    agent_name: str = "codex"


@dataclass(frozen=True)
class ReviewVerdict:
    """Structured review result submitted by an independent reviewer adapter."""

    role: str
    issue_number: int
    candidate_commit: str
    reviewer_id: str
    implementer_id: str
    disposition: str
    findings: tuple[str, ...] = ()
    criterion_coverage: Mapping[str, str] = None  # type: ignore[assignment]
    read_only: bool = True
    evidence_ref: str = ""

    def __post_init__(self) -> None:
        if self.criterion_coverage is None:
            object.__setattr__(self, "criterion_coverage", {})


class ReviewerAdapter(Protocol):
    """Read-only reviewer boundary for QA and Security gates."""

    def review(
        self,
        request: ReviewRequest,
        *,
        diff_summary: str,
        validation_report: ValidationReport,
    ) -> ReviewVerdict:
        ...


@dataclass(frozen=True)
class ReviewGateResult:
    """Combined gate evaluation for mandatory QA and conditional Security review."""

    issue_number: int
    candidate_commit: str
    qa_required: bool
    security_required: bool
    security_reasons: tuple[str, ...]
    passed: bool
    blocking_reasons: tuple[str, ...]
    verdicts: tuple[ReviewVerdict, ...]


def _normalize_for_match(text: str) -> str:
    normalized = text.replace("\\", "/")
    spaced = normalized.replace("_", " ").replace("-", " ")
    return _CAMEL_BOUNDARY_RE.sub(r"\1 \2", spaced)


def _normalize_actor_id(raw_id: str) -> str:
    if not isinstance(raw_id, str):
        return ""
    nfkc = unicodedata.normalize("NFKC", raw_id).strip()
    if not _ACTOR_ID_RE.fullmatch(nfkc):
        return ""
    return nfkc.casefold()


def requires_security_review(
    changed_files: Iterable[str],
    *,
    issue_body: str = "",
    labels: Iterable[str] = (),
) -> tuple[bool, tuple[str, ...]]:
    """Deterministically detect whether independent Security review is mandatory."""
    reasons: set[str] = set()
    normalized_labels = {label.strip().casefold() for label in labels if isinstance(label, str)}
    if normalized_labels & _SECURITY_LABELS:
        reasons.add("security_label")

    norm_paths = [str(path).replace("\\", "/") for path in changed_files]
    for path in norm_paths:
        if _SECURITY_PATH_RE.search(path):
            reasons.add("dispatcher_security")
            break

    searchable_paths = "\n".join(_normalize_for_match(path) for path in norm_paths)
    searchable_body = _normalize_for_match(issue_body)
    for category, pattern in _SECURITY_PATTERNS.items():
        if pattern.search(searchable_paths) or pattern.search(searchable_body):
            reasons.add(category)

    return bool(reasons), tuple(sorted(reasons))


def _sanitize_verdict(verdict: ReviewVerdict, secrets_to_redact: tuple[str, ...]) -> ReviewVerdict:
    sanitized_findings = tuple(
        truncate_text(sanitize_control_chars(redact_text(item, secrets_to_redact)), 1024)
        for item in verdict.findings
    )
    sanitized_coverage = {
        key: truncate_text(sanitize_control_chars(redact_text(str(val), secrets_to_redact)), 512)
        for key, val in (verdict.criterion_coverage or {}).items()
    }
    return ReviewVerdict(
        role=verdict.role,
        issue_number=verdict.issue_number,
        candidate_commit=verdict.candidate_commit,
        reviewer_id=truncate_text(sanitize_control_chars(redact_text(verdict.reviewer_id, secrets_to_redact)), 128),
        implementer_id=truncate_text(
            sanitize_control_chars(redact_text(verdict.implementer_id, secrets_to_redact)), 128
        ),
        disposition=verdict.disposition,
        findings=sanitized_findings,
        criterion_coverage=sanitized_coverage,
        read_only=verdict.read_only,
        evidence_ref=truncate_text(sanitize_control_chars(redact_text(verdict.evidence_ref, secrets_to_redact)), 256),
    )


def check_single_verdict(
    *,
    role: str,
    verdict: ReviewVerdict | None,
    issue_number: int,
    candidate_commit: str,
    implementer_id: str,
    validation_report: ValidationReport,
) -> list[str]:
    """Validate one independent review verdict (anti-self-approval, read-only, fresh commit)."""
    reasons: list[str] = []
    if verdict is None:
        return [f"missing required {role} review verdict"]
    if verdict.role != role:
        reasons.append(f"{role} review verdict has wrong role: {verdict.role!r}")
    if verdict.issue_number != issue_number:
        reasons.append(f"{role} review verdict targets issue #{verdict.issue_number}, expected #{issue_number}")
    if verdict.candidate_commit.lower() != candidate_commit.lower():
        reasons.append(f"{role} review verdict is stale (commit mismatch)")
    if verdict.read_only is not True:
        reasons.append(f"{role} review must run read-only")

    reviewer_norm = _normalize_actor_id(verdict.reviewer_id)
    impl_expected = _normalize_actor_id(implementer_id)
    impl_recorded = _normalize_actor_id(verdict.implementer_id)
    if not reviewer_norm:
        reasons.append(f"{role} review verdict has missing or invalid ASCII reviewer_id")
    if not impl_expected or not impl_recorded:
        reasons.append(f"{role} review verdict has missing or invalid ASCII implementer_id")
    elif reviewer_norm == impl_expected or reviewer_norm == impl_recorded:
        reasons.append(f"{role} review self-approval is forbidden (reviewer matches implementer)")
    if impl_expected and impl_recorded and impl_recorded != impl_expected:
        reasons.append(f"{role} review verdict implementer_id mismatch")

    if verdict.disposition not in VALID_DISPOSITIONS:
        reasons.append(f"{role} review verdict has invalid disposition: {verdict.disposition!r}")
    elif verdict.disposition != "APPROVE":
        detail = "; ".join(verdict.findings[:3]) if verdict.findings else verdict.disposition
        reasons.append(f"{role} review rejected ({verdict.disposition}): {detail}")

    if role == "qa" and verdict.disposition == "APPROVE":
        for criterion_rec in validation_report.criteria:
            covered = (verdict.criterion_coverage or {}).get(criterion_rec.criterion, "")
            if not isinstance(covered, str) or not covered.strip():
                reasons.append(f"qa review missing coverage for criterion: {criterion_rec.criterion}")
            elif not is_passing_evidence_text(covered):
                reasons.append(f"qa review flagged criterion non-passing: {criterion_rec.criterion}")
    return reasons


def evaluate_review_gates(
    *,
    issue_number: int,
    candidate_commit: str,
    implementer_id: str,
    changed_files: Iterable[str],
    validation_report: ValidationReport,
    qa_verdict: ReviewVerdict | None = None,
    security_verdict: ReviewVerdict | None = None,
    issue_body: str = "",
    labels: Iterable[str] = (),
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> ReviewGateResult:
    """Evaluate mandatory QA and conditional Security review verdicts with anti-self-approval rules."""
    issue_number = validate_issue_number(issue_number)
    commit = validate_candidate_commit(candidate_commit)
    source_parent_env = os.environ if parent_env is None else parent_env
    secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_parent_env))
    security_required, security_reasons = requires_security_review(
        changed_files,
        issue_body=issue_body,
        labels=labels,
    )

    blocking: list[str] = []
    if validation_report.issue_number != issue_number:
        blocking.append(
            f"validation report targets issue #{validation_report.issue_number}, expected #{issue_number}"
        )
    if not validation_report.passed:
        blocking.append("validation report has failing checks or missing evidence")
    if validation_report.candidate_commit.lower() != commit:
        blocking.append("validation report commit does not match review candidate commit")

    recorded_verdicts: list[ReviewVerdict] = []
    sanitized_qa = _sanitize_verdict(qa_verdict, secrets_tuple) if qa_verdict is not None else None
    if sanitized_qa is not None:
        recorded_verdicts.append(sanitized_qa)
    blocking.extend(
        check_single_verdict(
            role="qa",
            verdict=sanitized_qa,
            issue_number=issue_number,
            candidate_commit=commit,
            implementer_id=implementer_id,
            validation_report=validation_report,
        )
    )

    sanitized_sec = _sanitize_verdict(security_verdict, secrets_tuple) if security_verdict is not None else None
    if sanitized_sec is not None:
        recorded_verdicts.append(sanitized_sec)

    if security_required:
        blocking.extend(
            check_single_verdict(
                role="security",
                verdict=sanitized_sec,
                issue_number=issue_number,
                candidate_commit=commit,
                implementer_id=implementer_id,
                validation_report=validation_report,
            )
        )
        if sanitized_qa is not None and sanitized_sec is not None:
            qa_id = _normalize_actor_id(sanitized_qa.reviewer_id)
            sec_id = _normalize_actor_id(sanitized_sec.reviewer_id)
            if qa_id and sec_id and qa_id == sec_id:
                blocking.append("qa and security verdicts must come from distinct independent reviewers")
    elif sanitized_sec is not None and sanitized_sec.disposition != "APPROVE":
        # Honor explicit rejection from an optional security review.
        detail = "; ".join(sanitized_sec.findings[:3]) if sanitized_sec.findings else sanitized_sec.disposition
        blocking.append(f"security review rejected ({sanitized_sec.disposition}): {detail}")

    return ReviewGateResult(
        issue_number=issue_number,
        candidate_commit=commit,
        qa_required=True,
        security_required=security_required,
        security_reasons=security_reasons,
        passed=not blocking,
        blocking_reasons=tuple(blocking),
        verdicts=tuple(recorded_verdicts),
    )


def run_review_gates(
    *,
    issue_number: int,
    candidate_commit: str,
    implementer_id: str,
    changed_files: Iterable[str],
    diff_summary: str,
    validation_report: ValidationReport,
    qa_reviewer: ReviewerAdapter,
    security_reviewer: ReviewerAdapter | None = None,
    issue_body: str = "",
    labels: Iterable[str] = (),
    agent_name: str = "codex",
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> ReviewGateResult:
    """Invoke read-only QA and conditional Security reviewer adapters and evaluate gates."""
    issue_number = validate_issue_number(issue_number)
    commit = validate_candidate_commit(candidate_commit)
    security_required, security_reasons = requires_security_review(
        changed_files,
        issue_body=issue_body,
        labels=labels,
    )

    qa_request = ReviewRequest(
        role="qa",
        issue_number=issue_number,
        candidate_commit=commit,
        implementer_id=implementer_id,
        read_only=True,
        agent_name=agent_name,
    )
    qa_verdict = qa_reviewer.review(qa_request, diff_summary=diff_summary, validation_report=validation_report)

    security_verdict: ReviewVerdict | None = None
    if security_required and security_reviewer is not None:
        sec_request = ReviewRequest(
            role="security",
            issue_number=issue_number,
            candidate_commit=commit,
            implementer_id=implementer_id,
            read_only=True,
            scope_reasons=security_reasons,
            agent_name=agent_name,
        )
        security_verdict = security_reviewer.review(
            sec_request,
            diff_summary=diff_summary,
            validation_report=validation_report,
        )

    return evaluate_review_gates(
        issue_number=issue_number,
        candidate_commit=commit,
        implementer_id=implementer_id,
        changed_files=changed_files,
        validation_report=validation_report,
        qa_verdict=qa_verdict,
        security_verdict=security_verdict,
        issue_body=issue_body,
        labels=labels,
        redact_secrets=redact_secrets,
        parent_env=parent_env,
    )
