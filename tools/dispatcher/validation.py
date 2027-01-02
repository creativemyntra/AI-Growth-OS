"""Approved test-plan command execution and criterion-to-evidence validation."""

from __future__ import annotations

import os
import platform
import re
import shlex
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Protocol

from .eligibility import _BULLET, _section_bodies
from .process_env import (
    extract_sensitive_env_values,
    redact_text,
    sanitize_control_chars,
    truncate_text,
)
from .workspaces import is_symlink_or_reparse_point, validate_issue_number


ALLOWED_VALIDATION_BINARIES = frozenset({"python", "python3", "make", "bash", "pytest", "npm", "node"})
_SHELL_META_RE = re.compile(r"[;&|`<>]|\$\(|\r|\n|\x00")
_SAFE_REL_PATH_RE = re.compile(r"^[A-Za-z0-9._][A-Za-z0-9._/\-]{0,127}$")
_SAFE_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:\-]{0,63}$")
_SAFE_GLOB_RE = re.compile(r"^[A-Za-z0-9._*?\-]{1,64}$")
_ALLOWED_PY_MODULES = frozenset({"unittest", "compileall", "pytest"})
_BACKTICK_CMD_RE = re.compile(r"`([^`\n]+)`")
_MAX_OUTPUT_BYTES = 16_384
_MAX_OUTPUT_BYTES_LIMIT = 1_048_576
_MAX_TIMEOUT_SECONDS = 3600.0
_NON_PASSING_PREFIXES = (
    "fail",
    "missing",
    "unrun",
    "partial",
    "blocked",
    "skip",
    "pending",
    "todo",
    "tbd",
    "error",
    "not run",
    "not verified",
    "n/a",
)


class ValidationPolicyError(ValueError):
    """Raised when a validation command or input violates policy."""


@dataclass(frozen=True)
class CommandOutput:
    """Raw output returned by an injected command-runner adapter."""

    exit_code: int | None
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    error: str | None = None
    duration_seconds: float | None = None


class CommandRunnerAdapter(Protocol):
    """Injectable command execution boundary for validation checks (must use shell=False)."""

    def run(
        self,
        argv: list[str],
        *,
        cwd: Path,
        timeout_seconds: float,
    ) -> CommandOutput:
        ...


@dataclass(frozen=True)
class CheckExecutionResult:
    """Recorded evidence for one executed approved validation command."""

    command: tuple[str, ...]
    command_text: str
    environment: dict[str, str]
    exit_code: int | None
    duration_seconds: float
    timed_out: bool
    passed: bool
    stdout: str
    stderr: str
    error: str | None = None
    log_ref: str | None = None


@dataclass(frozen=True)
class CriterionEvidence:
    """Observed evidence mapped to a single acceptance criterion."""

    criterion: str
    status: str  # "pass" | "fail" | "missing"
    evidence: str


@dataclass(frozen=True)
class ValidationReport:
    """Complete validation gate outcome for one issue candidate commit."""

    issue_number: int
    candidate_commit: str
    checks: tuple[CheckExecutionResult, ...]
    criteria: tuple[CriterionEvidence, ...]
    passed: bool
    blocking_reasons: tuple[str, ...]


def validate_candidate_commit(candidate_commit: str) -> str:
    if (
        not isinstance(candidate_commit, str)
        or not re.fullmatch(r"[0-9a-fA-F]{7,40}", candidate_commit)
    ):
        raise ValidationPolicyError(f"invalid candidate_commit SHA: {candidate_commit!r}")
    return candidate_commit.lower()


def _is_safe_rel_path(token: str) -> bool:
    if not token or token.startswith("-") or token.startswith("/") or "\\" in token:
        return False
    if ".." in token.split("/") or not _SAFE_REL_PATH_RE.fullmatch(token):
        return False
    return True


def _validate_python_args(args: list[str]) -> None:
    if len(args) < 2 or args[0] != "-m" or args[1] not in _ALLOWED_PY_MODULES:
        raise ValidationPolicyError("python validation commands must run `-m unittest|compileall|pytest` only")
    module = args[1]
    rest = args[2:]
    if module == "unittest":
        idx = 0
        while idx < len(rest):
            tok = rest[idx]
            if tok in {"discover", "-v", "-q", "-f", "--failfast", "--verbose", "--quiet"}:
                idx += 1
            elif tok in {"-s", "-t", "--start-directory", "--top-level-directory"}:
                if idx + 1 >= len(rest) or not _is_safe_rel_path(rest[idx + 1]):
                    raise ValidationPolicyError(f"unsafe unittest path argument after {tok}")
                idx += 2
            elif tok in {"-p", "--pattern"}:
                if idx + 1 >= len(rest) or not _SAFE_GLOB_RE.fullmatch(rest[idx + 1]):
                    raise ValidationPolicyError(f"unsafe unittest pattern argument after {tok}")
                idx += 2
            elif _is_safe_rel_path(tok):
                idx += 1
            else:
                raise ValidationPolicyError(f"disallowed unittest argument: {tok!r}")
    elif module == "compileall":
        for tok in rest:
            if tok in {"-q", "-f", "-b"}:
                continue
            if _is_safe_rel_path(tok):
                continue
            raise ValidationPolicyError(f"disallowed compileall argument: {tok!r}")
    else:
        _validate_pytest_args(rest)


def _validate_pytest_args(args: list[str]) -> None:
    idx = 0
    while idx < len(args):
        tok = args[idx]
        if tok in {"-q", "-v", "-x", "--quiet", "--verbose", "--exitfirst"}:
            idx += 1
        elif tok.startswith("--tb=") and tok.split("=", 1)[1] in {"short", "line", "no"}:
            idx += 1
        elif tok.startswith("--maxfail=") and tok.split("=", 1)[1].isdigit():
            idx += 1
        elif tok == "-k":
            if idx + 1 >= len(args) or not re.fullmatch(r"[A-Za-z0-9_ \-()]+", args[idx + 1]):
                raise ValidationPolicyError("unsafe pytest -k expression")
            idx += 2
        elif _is_safe_rel_path(tok):
            idx += 1
        else:
            raise ValidationPolicyError(f"disallowed pytest argument: {tok!r}")


def _validate_make_args(args: list[str]) -> None:
    if not args:
        raise ValidationPolicyError("bare `make` is disallowed; specify an explicit target")
    for tok in args:
        if "=" in tok or tok.startswith("-") or not _SAFE_TARGET_RE.fullmatch(tok):
            raise ValidationPolicyError(f"disallowed make argument: {tok!r}")


def _validate_bash_args(args: list[str]) -> None:
    if len(args) == 1:
        script = args[0]
    elif len(args) == 2 and args[0] == "-n":
        script = args[1]
    else:
        raise ValidationPolicyError("bash validation commands allow only `bash [-n] <script.sh>`")
    if not _is_safe_rel_path(script) or not script.endswith(".sh"):
        raise ValidationPolicyError(f"unsafe bash validation script path: {script!r}")


def _validate_npm_args(args: list[str]) -> None:
    idx = 0
    if idx + 1 < len(args) and args[idx] == "--prefix":
        if not _is_safe_rel_path(args[idx + 1]):
            raise ValidationPolicyError("unsafe npm --prefix path")
        idx += 2
    tail = args[idx:]
    if tail == ["test"]:
        return
    if len(tail) == 2 and tail[0] == "run" and _SAFE_TARGET_RE.fullmatch(tail[1]):
        return
    raise ValidationPolicyError("npm validation commands allow only `test` or `run <script>`")


def _validate_node_args(args: list[str]) -> None:
    if len(args) >= 2 and args[0] in {"--test", "--check"}:
        if all(_is_safe_rel_path(tok) for tok in args[1:]):
            return
    raise ValidationPolicyError("node validation commands allow only `--test|--check <relative-path>`")


def parse_approved_command(command_text: str) -> tuple[str, ...]:
    """Parse one approved command string into a strictly allowlisted argv tuple (no shell)."""
    if not isinstance(command_text, str) or not command_text.strip():
        raise ValidationPolicyError("validation command must be non-empty")
    if _SHELL_META_RE.search(command_text):
        raise ValidationPolicyError(f"shell metacharacters forbidden in validation command: {command_text!r}")
    try:
        tokens = shlex.split(command_text, posix=True)
    except ValueError as exc:
        raise ValidationPolicyError(f"malformed validation command: {exc}") from None
    if not tokens:
        raise ValidationPolicyError("validation command parsed to empty argv")
    binary = tokens[0]
    if "/" in binary or "\\" in binary or binary not in ALLOWED_VALIDATION_BINARIES:
        raise ValidationPolicyError(f"disallowed validation binary: {binary!r}")

    args = tokens[1:]
    for tok in args:
        if "\\" in tok or ".." in tok.split("/") or ".." in tok:
            raise ValidationPolicyError(f"path traversal forbidden in validation command arg: {tok!r}")

    if binary in {"python", "python3"}:
        _validate_python_args(args)
    elif binary == "pytest":
        _validate_pytest_args(args)
    elif binary == "make":
        _validate_make_args(args)
    elif binary == "bash":
        _validate_bash_args(args)
    elif binary == "npm":
        _validate_npm_args(args)
    elif binary == "node":
        _validate_node_args(args)

    return tuple(tokens)


def extract_approved_commands(issue_body: str) -> tuple[str, ...]:
    """Extract allowlisted backticked commands from the approved issue test/validation plan."""
    sections = _section_bodies(issue_body)
    test_plan = sections.get("test and validation plan", sections.get("verification plan", ""))
    if not test_plan:
        return ()
    commands: list[str] = []
    seen: set[str] = set()
    for match in _BACKTICK_CMD_RE.finditer(test_plan):
        candidate = match.group(1).strip()
        if not candidate or candidate in seen:
            continue
        first_token = candidate.split(None, 1)[0]
        if first_token not in ALLOWED_VALIDATION_BINARIES:
            continue
        parse_approved_command(candidate)
        seen.add(candidate)
        commands.append(candidate)
    return tuple(commands)


def extract_acceptance_criteria(issue_body: str) -> tuple[str, ...]:
    """Extract bulleted acceptance criteria text from an approved issue body."""
    sections = _section_bodies(issue_body)
    acceptance = sections.get("acceptance criteria", "")
    criteria: list[str] = []
    for line in acceptance.splitlines():
        if _BULLET.match(line):
            text = re.sub(r"^\s*[-*]\s+", "", line).strip()
            if text:
                criteria.append(text)
    return tuple(criteria)


def _clean_text(text: str, secrets_to_redact: Iterable[str], max_bytes: int = 512) -> str:
    return truncate_text(sanitize_control_chars(redact_text(text, secrets_to_redact)), max_bytes)


def _safe_environment_summary(workspace_path: Path) -> dict[str, str]:
    return {
        "os": platform.system(),
        "python_version": platform.python_version(),
        "workspace_name": workspace_path.name,
    }


def is_passing_evidence_text(cleaned_text: str) -> bool:
    lowered = cleaned_text.strip().casefold()
    if not lowered:
        return False
    return not lowered.startswith(_NON_PASSING_PREFIXES)


def validate_criterion_evidence(
    criteria: Iterable[str],
    evidence_map: Mapping[str, str] | None,
    *,
    secrets_to_redact: Iterable[str] = (),
) -> tuple[tuple[CriterionEvidence, ...], tuple[str, ...]]:
    """Verify every acceptance criterion maps to non-empty passing observed evidence."""
    records: list[CriterionEvidence] = []
    reasons: list[str] = []
    mapping = evidence_map or {}
    criteria_list = list(criteria)
    if not criteria_list:
        reasons.append("issue has no acceptance criteria to validate")
        return (), tuple(reasons)

    for criterion in criteria_list:
        safe_criterion = _clean_text(criterion, secrets_to_redact, 256)
        raw_evidence = mapping.get(criterion)
        if not isinstance(raw_evidence, str) or not raw_evidence.strip():
            records.append(CriterionEvidence(criterion=criterion, status="missing", evidence=""))
            reasons.append(f"missing acceptance evidence for criterion: {safe_criterion}")
            continue
        cleaned = _clean_text(raw_evidence.strip(), secrets_to_redact, 1024)
        if not is_passing_evidence_text(cleaned):
            records.append(CriterionEvidence(criterion=criterion, status="fail", evidence=cleaned))
            reasons.append(f"criterion not passing: {safe_criterion}")
        else:
            records.append(CriterionEvidence(criterion=criterion, status="pass", evidence=cleaned))
    return tuple(records), tuple(reasons)


def run_validation_plan(
    *,
    issue_number: int,
    issue_body: str,
    candidate_commit: str,
    workspace_path: Path,
    command_runner: CommandRunnerAdapter,
    evidence_map: Mapping[str, str] | None = None,
    requested_commands: Iterable[str] | None = None,
    timeout_seconds: float = 300.0,
    max_output_bytes: int = _MAX_OUTPUT_BYTES,
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> ValidationReport:
    """Execute only approved commands from *issue_body* and validate complete criterion evidence."""
    issue_number = validate_issue_number(issue_number)
    commit = validate_candidate_commit(candidate_commit)
    if isinstance(timeout_seconds, bool) or timeout_seconds <= 0 or timeout_seconds > _MAX_TIMEOUT_SECONDS:
        raise ValidationPolicyError(f"timeout_seconds must be in (0, {_MAX_TIMEOUT_SECONDS}]")
    if isinstance(max_output_bytes, bool) or max_output_bytes <= 0 or max_output_bytes > _MAX_OUTPUT_BYTES_LIMIT:
        raise ValidationPolicyError(f"max_output_bytes must be in [1, {_MAX_OUTPUT_BYTES_LIMIT}]")
    if is_symlink_or_reparse_point(workspace_path):
        raise ValidationPolicyError("validation workspace_path must not be a symlink or reparse point")

    approved_commands = extract_approved_commands(issue_body)
    approved_set = set(approved_commands)
    blocking: list[str] = []

    if requested_commands is not None:
        selected = tuple(requested_commands)
        for cmd in selected:
            if cmd not in approved_set:
                raise ValidationPolicyError(f"command is not in the approved issue test plan: {cmd!r}")
        commands_to_run = selected
        omitted = [cmd for cmd in approved_commands if cmd not in set(selected)]
        if omitted:
            blocking.append(f"validation omitted {len(omitted)} approved command(s)")
    else:
        commands_to_run = approved_commands

    source_parent_env = os.environ if parent_env is None else parent_env
    secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_parent_env))
    results: list[CheckExecutionResult] = []
    env_summary = _safe_environment_summary(workspace_path)

    if not approved_commands:
        blocking.append("no approved validation commands found in issue test plan")

    for index, cmd_text in enumerate(commands_to_run, start=1):
        argv = parse_approved_command(cmd_text)
        safe_cmd = _clean_text(cmd_text, secrets_tuple, 256)
        start = time.monotonic()
        try:
            output = command_runner.run(list(argv), cwd=workspace_path, timeout_seconds=timeout_seconds)
        except Exception as exc:
            output = CommandOutput(
                exit_code=None,
                stdout="",
                stderr="",
                error=f"command runner error: {type(exc).__name__}",
                duration_seconds=round(time.monotonic() - start, 4),
            )
        duration = (
            output.duration_seconds
            if output.duration_seconds is not None
            else round(time.monotonic() - start, 4)
        )
        stdout = _clean_text(output.stdout, secrets_tuple, max_output_bytes)
        stderr = _clean_text(output.stderr, secrets_tuple, max_output_bytes)
        error = _clean_text(output.error, secrets_tuple, 1024) if output.error else None
        check_passed = (not output.timed_out) and (output.error is None) and (output.exit_code == 0)
        if output.timed_out:
            blocking.append(f"validation command timed out: {safe_cmd}")
        elif not check_passed:
            blocking.append(f"validation command failed (exit={output.exit_code}): {safe_cmd}")

        results.append(
            CheckExecutionResult(
                command=argv,
                command_text=safe_cmd,
                environment=dict(env_summary),
                exit_code=output.exit_code,
                duration_seconds=duration,
                timed_out=output.timed_out,
                passed=check_passed,
                stdout=stdout,
                stderr=stderr,
                error=error,
                log_ref=f"issue-{issue_number}-{commit[:7]}-check-{index}",
            )
        )

    criteria = extract_acceptance_criteria(issue_body)
    evidence_records, evidence_reasons = validate_criterion_evidence(
        criteria,
        evidence_map,
        secrets_to_redact=secrets_tuple,
    )
    blocking.extend(evidence_reasons)

    return ValidationReport(
        issue_number=issue_number,
        candidate_commit=commit,
        checks=tuple(results),
        criteria=evidence_records,
        passed=not blocking,
        blocking_reasons=tuple(blocking),
    )
