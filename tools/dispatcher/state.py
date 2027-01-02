"""Durable local dispatcher state, stop checkpointing, bounded retries, and restart reconciliation."""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Mapping

from .handoff import HandoffPolicyError, validate_github_pr_url
from .issues import Issue
from .process_env import (
    extract_sensitive_env_values,
    redact_text,
    sanitize_control_chars,
    truncate_text,
)
from .pull_requests import PullRequestRef
from .workspaces import is_symlink_or_reparse_point, validate_base_ref, validate_issue_number


STATE_SCHEMA_VERSION = 1
STATE_FILENAME = "state.json"
LOCK_FILENAME = "state.lock"
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_TRANSIENT_STATUSES = frozenset({"timed_out", "interrupted"})
_PERMANENT_STATUSES = frozenset({"launch_error", "policy_error", "ownership_error"})
_TRANSIENT_ERROR_RE = re.compile(
    r"(?:timeout|timed out|temporary|rate.?limit|429|502|503|504|connection reset|econnreset|unavailable)",
    re.I,
)
_PERMANENT_ERROR_RE = re.compile(
    r"(?:executable not found|policy|ownership|permission denied|unauthorized|forbidden|401|403|invalid|corrupt)",
    re.I,
)
VALID_RUN_STAGES = frozenset(
    {
        "pending",
        "in_progress",
        "validation",
        "review",
        "awaiting_human_merge",
        "stopped_checkpoint",
        "rework",
        "blocked",
        "done",
    }
)


class DispatcherStateError(RuntimeError):
    """Raised when local dispatcher state is unsafe, corrupt, or unreadable."""


@dataclass(frozen=True)
class RetryPolicy:
    """Bounded deterministic retry/backoff policy."""

    max_retries: int = 2
    base_backoff_seconds: float = 5.0
    max_backoff_seconds: float = 60.0

    def __post_init__(self) -> None:
        if isinstance(self.max_retries, bool) or self.max_retries < 0 or self.max_retries > 10:
            raise ValueError("max_retries must be in [0, 10]")
        if (
            isinstance(self.base_backoff_seconds, bool)
            or not math.isfinite(self.base_backoff_seconds)
            or self.base_backoff_seconds < 0
        ):
            raise ValueError("base_backoff_seconds must be finite and >= 0")
        if (
            isinstance(self.max_backoff_seconds, bool)
            or not math.isfinite(self.max_backoff_seconds)
            or self.max_backoff_seconds < self.base_backoff_seconds
        ):
            raise ValueError("max_backoff_seconds must be finite and >= base_backoff_seconds")


@dataclass(frozen=True)
class RetryDecision:
    """Outcome of classifying a failure and evaluating remaining retry budget."""

    should_retry: bool
    failure_class: str  # "transient" | "permanent"
    next_attempt: int
    backoff_seconds: float
    reason: str


@dataclass(frozen=True)
class StopMarker:
    """Persisted explicit stop request preventing new dispatches."""

    requested: bool
    reason: str
    requested_at: str
    actor: str

    def to_dict(self) -> dict[str, object]:
        return {
            "requested": self.requested,
            "reason": self.reason,
            "requested_at": self.requested_at,
            "actor": self.actor,
        }

    @classmethod
    def from_dict(cls, payload: object) -> StopMarker:
        if not isinstance(payload, dict):
            raise DispatcherStateError("stop marker must be a JSON object")
        requested = payload.get("requested")
        reason = payload.get("reason")
        requested_at = payload.get("requested_at")
        actor = payload.get("actor")
        if not isinstance(requested, bool):
            raise DispatcherStateError("stop marker has invalid requested flag")
        if not isinstance(reason, str) or not isinstance(requested_at, str) or not isinstance(actor, str):
            raise DispatcherStateError("stop marker has invalid string fields")
        return cls(requested=requested, reason=reason, requested_at=requested_at, actor=actor)


@dataclass(frozen=True)
class RunEntry:
    """Durable, secret-free summary of one issue's dispatcher run state."""

    issue_number: int
    stage: str
    attempt: int
    max_retries: int
    last_status: str
    last_check_summary: str
    pr_number: int | None
    pr_url: str | None
    branch: str | None
    blockers: tuple[str, ...]
    updated_at: str
    last_error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "issue_number": self.issue_number,
            "stage": self.stage,
            "attempt": self.attempt,
            "max_retries": self.max_retries,
            "last_status": self.last_status,
            "last_check_summary": self.last_check_summary,
            "pr_number": self.pr_number,
            "pr_url": self.pr_url,
            "branch": self.branch,
            "blockers": list(self.blockers),
            "updated_at": self.updated_at,
            "last_error": self.last_error,
        }

    @classmethod
    def from_dict(cls, payload: object) -> RunEntry:
        if not isinstance(payload, dict):
            raise DispatcherStateError("run entry must be a JSON object")
        try:
            issue_number = validate_issue_number(payload.get("issue_number"))
        except ValueError as exc:
            raise DispatcherStateError(f"run entry has invalid issue_number: {exc}") from None
        stage = payload.get("stage")
        if not isinstance(stage, str) or stage not in VALID_RUN_STAGES:
            raise DispatcherStateError(f"run entry has invalid stage: {stage!r}")
        attempt = payload.get("attempt")
        max_retries = payload.get("max_retries")
        if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
            raise DispatcherStateError("run entry has invalid attempt")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise DispatcherStateError("run entry has invalid max_retries")
        last_status = payload.get("last_status")
        last_check_summary = payload.get("last_check_summary")
        updated_at = payload.get("updated_at")
        if not isinstance(last_status, str) or not isinstance(last_check_summary, str) or not isinstance(updated_at, str):
            raise DispatcherStateError("run entry has invalid string fields")
        pr_number = payload.get("pr_number")
        if pr_number is not None and (isinstance(pr_number, bool) or not isinstance(pr_number, int) or pr_number <= 0):
            raise DispatcherStateError("run entry has invalid pr_number")
        pr_url = payload.get("pr_url")
        if pr_url is not None:
            if not isinstance(pr_url, str):
                raise DispatcherStateError("run entry has invalid pr_url")
            try:
                pr_url = validate_github_pr_url(pr_url, expected_number=pr_number)
            except HandoffPolicyError as exc:
                raise DispatcherStateError(f"run entry has invalid pr_url: {exc}") from None
        branch = payload.get("branch")
        if branch is not None:
            if not isinstance(branch, str):
                raise DispatcherStateError("run entry has invalid branch")
            try:
                validate_base_ref(branch)
            except ValueError as exc:
                raise DispatcherStateError(f"run entry has invalid branch: {exc}") from None
        blockers_raw = payload.get("blockers", [])
        if not isinstance(blockers_raw, list) or not all(isinstance(b, str) for b in blockers_raw):
            raise DispatcherStateError("run entry has invalid blockers")
        last_error = payload.get("last_error")
        if last_error is not None and not isinstance(last_error, str):
            raise DispatcherStateError("run entry has invalid last_error")
        return cls(
            issue_number=issue_number,
            stage=stage,
            attempt=attempt,
            max_retries=max_retries,
            last_status=last_status,
            last_check_summary=last_check_summary,
            pr_number=pr_number,
            pr_url=pr_url,
            branch=branch,
            blockers=tuple(blockers_raw),
            updated_at=updated_at,
            last_error=last_error,
        )


@dataclass(frozen=True)
class DispatcherState:
    """Persisted top-level local dispatcher state."""

    version: int
    stop: StopMarker | None
    active_issue: int | None
    runs: dict[int, RunEntry]
    updated_at: str

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "stop": self.stop.to_dict() if self.stop is not None else None,
            "active_issue": self.active_issue,
            "runs": {str(k): v.to_dict() for k, v in sorted(self.runs.items())},
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, payload: object) -> DispatcherState:
        if not isinstance(payload, dict):
            raise DispatcherStateError("dispatcher state must be a JSON object")
        version = payload.get("version")
        if isinstance(version, bool) or version != STATE_SCHEMA_VERSION:
            raise DispatcherStateError(f"unsupported dispatcher state version: {version!r}")
        raw_stop = payload.get("stop")
        stop = StopMarker.from_dict(raw_stop) if raw_stop is not None else None
        active_issue = payload.get("active_issue")
        if active_issue is not None:
            try:
                active_issue = validate_issue_number(active_issue)
            except ValueError as exc:
                raise DispatcherStateError(f"dispatcher state has invalid active_issue: {exc}") from None
        raw_runs = payload.get("runs", {})
        if not isinstance(raw_runs, dict):
            raise DispatcherStateError("dispatcher state runs must be a JSON object")
        runs: dict[int, RunEntry] = {}
        for key, value in raw_runs.items():
            entry = RunEntry.from_dict(value)
            if str(entry.issue_number) != str(key):
                raise DispatcherStateError(f"run key {key!r} does not match issue_number {entry.issue_number}")
            runs[entry.issue_number] = entry
        updated_at = payload.get("updated_at")
        if not isinstance(updated_at, str) or not updated_at:
            raise DispatcherStateError("dispatcher state has invalid updated_at")
        return cls(version=version, stop=stop, active_issue=active_issue, runs=runs, updated_at=updated_at)


@dataclass(frozen=True)
class ReconciliationAction:
    """One reconciliation decision recorded during startup recovery."""

    issue_number: int | None
    action: str
    detail: str


@dataclass(frozen=True)
class ReconciliationReport:
    """Summary returned by DispatcherStateStore.reconcile_on_startup."""

    state: DispatcherState
    corrupt_state: bool
    warnings: tuple[str, ...]
    actions: tuple[ReconciliationAction, ...]
    safe_to_dispatch: bool


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_text(text: str, secrets_tuple: tuple[str, ...], max_bytes: int = 512) -> str:
    return truncate_text(sanitize_control_chars(redact_text(text, secrets_tuple)), max_bytes)


def classify_failure(status: str, error: str | None = None) -> str:
    """Classify a run failure distinctly as 'transient' or 'permanent'."""
    normalized_status = (status or "").strip().casefold()
    err_text = error or ""
    if normalized_status in _PERMANENT_STATUSES:
        return "permanent"
    if _PERMANENT_ERROR_RE.search(err_text):
        return "permanent"
    if normalized_status in _TRANSIENT_STATUSES:
        return "transient"
    if _TRANSIENT_ERROR_RE.search(err_text):
        return "transient"
    return "permanent"


def evaluate_retry(
    attempts: int,
    status: str,
    *,
    error: str | None = None,
    policy: RetryPolicy | None = None,
) -> RetryDecision:
    """Compute bounded, deterministic retry eligibility and exponential backoff."""
    if isinstance(attempts, bool) or attempts < 1:
        raise ValueError("attempts must be a positive integer")
    cfg = policy or RetryPolicy()
    failure_class = classify_failure(status, error)
    if failure_class != "transient":
        return RetryDecision(
            should_retry=False,
            failure_class="permanent",
            next_attempt=attempts,
            backoff_seconds=0.0,
            reason=f"permanent failure ({status}); manual investigation required",
        )
    max_attempts = cfg.max_retries + 1
    if attempts >= max_attempts:
        return RetryDecision(
            should_retry=False,
            failure_class="transient",
            next_attempt=attempts,
            backoff_seconds=0.0,
            reason=f"retry budget exhausted after {attempts}/{max_attempts} attempt(s)",
        )
    delay = min(cfg.base_backoff_seconds * (2 ** (attempts - 1)), cfg.max_backoff_seconds)
    return RetryDecision(
        should_retry=True,
        failure_class="transient",
        next_attempt=attempts + 1,
        backoff_seconds=round(delay, 3),
        reason=f"transient failure ({status}); scheduling attempt {attempts + 1}/{max_attempts}",
    )


def _empty_state() -> DispatcherState:
    return DispatcherState(
        version=STATE_SCHEMA_VERSION,
        stop=None,
        active_issue=None,
        runs={},
        updated_at=_utc_now(),
    )


class DispatcherStateStore:
    """Cross-process locked, symlink-safe, atomic local state store."""

    def __init__(self, state_dir: Path) -> None:
        raw = str(state_dir)
        if not raw or "\x00" in raw:
            raise DispatcherStateError("state_dir must be non-empty and contain no null bytes")
        if is_symlink_or_reparse_point(state_dir):
            raise DispatcherStateError("state_dir must not be a symlink or reparse point")
        self.state_dir = state_dir
        self.state_path = self.state_dir / STATE_FILENAME
        self.lock_path = self.state_dir / LOCK_FILENAME

    def _assert_safe_paths(self) -> None:
        if is_symlink_or_reparse_point(self.state_dir):
            raise DispatcherStateError("state_dir must not be a symlink or reparse point")
        if is_symlink_or_reparse_point(self.state_path):
            raise DispatcherStateError("state file must not be a symlink or reparse point")
        if is_symlink_or_reparse_point(self.lock_path):
            raise DispatcherStateError("state lock file must not be a symlink or reparse point")

    def _ensure_dir(self) -> None:
        self._assert_safe_paths()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            try:
                os.chmod(self.state_dir, 0o700)
            except OSError:
                pass

    @contextmanager
    def _transaction_lock(self) -> Iterator[None]:
        self._ensure_dir()
        flags = os.O_RDWR | os.O_CREAT | _O_NOFOLLOW
        try:
            fd = os.open(self.lock_path, flags, 0o600)
        except OSError as exc:
            raise DispatcherStateError(f"refused unsafe state lock open: {type(exc).__name__}") from None
        with os.fdopen(fd, "a+b") as lock_file:
            if os.name == "nt":
                import msvcrt

                lock_file.seek(0, os.SEEK_END)
                if lock_file.tell() == 0:
                    lock_file.write(b"\0")
                    lock_file.flush()
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def _read_locked(self) -> DispatcherState:
        self._assert_safe_paths()
        try:
            fd = os.open(self.state_path, os.O_RDONLY | _O_NOFOLLOW)
        except FileNotFoundError:
            return _empty_state()
        except OSError as exc:
            raise DispatcherStateError(f"refused unsafe state read: {type(exc).__name__}") from None
        with os.fdopen(fd, "rb") as handle:
            raw_bytes = handle.read()
        try:
            raw = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise DispatcherStateError("corrupt dispatcher state encoding: invalid UTF-8") from None
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DispatcherStateError(f"corrupt dispatcher state JSON: {exc.msg}") from None
        return DispatcherState.from_dict(payload)

    def _write_locked(self, state: DispatcherState) -> None:
        self._assert_safe_paths()
        encoded = json.dumps(state.to_dict(), indent=2, sort_keys=True).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(dir=self.state_dir, prefix=f".{STATE_FILENAME}.tmp.")
        tmp_path = Path(tmp_name)
        try:
            if os.name != "nt":
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            if is_symlink_or_reparse_point(self.state_path):
                raise DispatcherStateError("state file target must not be a symlink or reparse point")
            os.replace(tmp_path, self.state_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def load_state(self) -> DispatcherState:
        """Read and validate durable state (returns empty state if missing; raises if corrupt)."""
        self._assert_safe_paths()
        if not os.path.lexists(self.state_path):
            return _empty_state()
        with self._transaction_lock():
            return self._read_locked()

    def is_stopped(self) -> bool:
        state = self.load_state()
        return state.stop is not None and state.stop.requested

    def request_stop(
        self,
        reason: str = "operator requested stop",
        *,
        actor: str = "operator",
        redact_secrets: Iterable[str] = (),
        parent_env: Mapping[str, str] | None = None,
    ) -> DispatcherState:
        """Persist an explicit stop marker and safely checkpoint any in-flight active issue."""
        source_env = os.environ if parent_env is None else parent_env
        secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_env))
        safe_reason = _clean_text(reason or "operator requested stop", secrets_tuple, 512)
        safe_actor = _clean_text(actor or "operator", secrets_tuple, 128)
        now = _utc_now()

        with self._transaction_lock():
            current = self._read_locked()
            runs = dict(current.runs)
            if current.active_issue is not None and current.active_issue in runs:
                active = runs[current.active_issue]
                if active.stage in {"in_progress", "validation", "review"}:
                    runs[current.active_issue] = RunEntry(
                        **{
                            **active.to_dict(),
                            "stage": "stopped_checkpoint",
                            "last_status": "stopped",
                            "blockers": tuple([safe_reason]),
                            "updated_at": now,
                        }
                    )
            updated = DispatcherState(
                version=STATE_SCHEMA_VERSION,
                stop=StopMarker(requested=True, reason=safe_reason, requested_at=now, actor=safe_actor),
                active_issue=current.active_issue,
                runs=runs,
                updated_at=now,
            )
            self._write_locked(updated)
            return updated

    def clear_stop(self) -> DispatcherState:
        """Clear an explicit stop marker so future eligible dispatches can proceed."""
        with self._transaction_lock():
            current = self._read_locked()
            updated = DispatcherState(
                version=STATE_SCHEMA_VERSION,
                stop=None,
                active_issue=current.active_issue,
                runs=dict(current.runs),
                updated_at=_utc_now(),
            )
            self._write_locked(updated)
            return updated

    def record_run(
        self,
        *,
        issue_number: int,
        stage: str,
        attempt: int = 1,
        max_retries: int = 2,
        last_status: str = "ok",
        last_check_summary: str = "",
        pr_number: int | None = None,
        pr_url: str | None = None,
        branch: str | None = None,
        blockers: Iterable[str] = (),
        last_error: str | None = None,
        set_active: bool = False,
        clear_active: bool = False,
        redact_secrets: Iterable[str] = (),
        parent_env: Mapping[str, str] | None = None,
    ) -> DispatcherState:
        """Persist a redacted RunEntry atomically under the state lock."""
        issue_number = validate_issue_number(issue_number)
        if stage not in VALID_RUN_STAGES:
            raise ValueError(f"invalid run stage: {stage!r}")
        if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
            raise ValueError("attempt must be a positive integer")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")
        if pr_number is not None and (isinstance(pr_number, bool) or not isinstance(pr_number, int) or pr_number <= 0):
            raise ValueError("pr_number must be a positive integer")
        if pr_url is not None:
            pr_url = validate_github_pr_url(pr_url, expected_number=pr_number)
        if branch is not None:
            branch = validate_base_ref(branch)
        source_env = os.environ if parent_env is None else parent_env
        secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_env))
        now = _utc_now()

        entry = RunEntry(
            issue_number=issue_number,
            stage=stage,
            attempt=attempt,
            max_retries=max_retries,
            last_status=_clean_text(last_status, secrets_tuple, 64),
            last_check_summary=_clean_text(last_check_summary, secrets_tuple, 512),
            pr_number=pr_number,
            pr_url=pr_url,
            branch=branch,
            blockers=tuple(_clean_text(b, secrets_tuple, 512) for b in blockers),
            updated_at=now,
            last_error=_clean_text(last_error, secrets_tuple, 512) if last_error else None,
        )

        with self._transaction_lock():
            current = self._read_locked()
            runs = dict(current.runs)
            runs[issue_number] = entry
            active = current.active_issue
            if set_active:
                active = issue_number
            elif clear_active and active == issue_number:
                active = None
            updated = DispatcherState(
                version=STATE_SCHEMA_VERSION,
                stop=current.stop,
                active_issue=active,
                runs=runs,
                updated_at=now,
            )
            self._write_locked(updated)
            return updated

    def reconcile_on_startup(
        self,
        issues_by_number: Mapping[int, Issue],
        prs_by_number: Mapping[int, PullRequestRef] | None = None,
        *,
        redact_secrets: Iterable[str] = (),
        parent_env: Mapping[str, str] | None = None,
    ) -> ReconciliationReport:
        """Rebuild trustworthy local state from authoritative GitHub issues/PRs on restart."""
        source_env = os.environ if parent_env is None else parent_env
        secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_env))
        prs = prs_by_number or {}
        now = _utc_now()

        try:
            self._assert_safe_paths()
        except DispatcherStateError as exc:
            msg = _clean_text(str(exc), secrets_tuple, 256)
            return ReconciliationReport(
                state=_empty_state(),
                corrupt_state=True,
                warnings=(msg,),
                actions=(ReconciliationAction(None, "blocked_corrupt_state", msg),),
                safe_to_dispatch=False,
            )

        if not os.path.lexists(self.state_path):
            return ReconciliationReport(
                state=_empty_state(),
                corrupt_state=False,
                warnings=(),
                actions=(ReconciliationAction(None, "clean_start", "no prior local state file"),),
                safe_to_dispatch=True,
            )

        with self._transaction_lock():
            try:
                current = self._read_locked()
            except DispatcherStateError as exc:
                msg = _clean_text(str(exc), secrets_tuple, 256)
                return ReconciliationReport(
                    state=_empty_state(),
                    corrupt_state=True,
                    warnings=(msg,),
                    actions=(ReconciliationAction(None, "blocked_corrupt_state", msg),),
                    safe_to_dispatch=False,
                )

            runs = dict(current.runs)
            active = current.active_issue
            actions: list[ReconciliationAction] = []
            warnings: list[str] = []

            for issue_number, entry in sorted(current.runs.items()):
                issue = issues_by_number.get(issue_number)
                pr = prs.get(entry.pr_number) if entry.pr_number is not None else None

                if pr is not None:
                    if pr.is_cross_repository:
                        reason = f"PR #{pr.number} is a cross-repository fork PR"
                        runs[issue_number] = RunEntry(
                            **{**entry.to_dict(), "stage": "blocked", "blockers": (reason,), "updated_at": now}
                        )
                        if active == issue_number:
                            active = None
                        actions.append(ReconciliationAction(issue_number, "blocked_fork_pr", reason))
                        continue
                    if pr.number != entry.pr_number:
                        reason = f"PR number mismatch (expected #{entry.pr_number}, got #{pr.number})"
                        runs[issue_number] = RunEntry(
                            **{**entry.to_dict(), "stage": "blocked", "blockers": (reason,), "updated_at": now}
                        )
                        if active == issue_number:
                            active = None
                        actions.append(ReconciliationAction(issue_number, "blocked_pr_mismatch", reason))
                        continue
                    if entry.branch is not None and pr.head_branch != entry.branch:
                        reason = f"PR #{pr.number} branch ({pr.head_branch}) does not match tracked ({entry.branch})"
                        runs[issue_number] = RunEntry(
                            **{**entry.to_dict(), "stage": "blocked", "blockers": (reason,), "updated_at": now}
                        )
                        if active == issue_number:
                            active = None
                        actions.append(ReconciliationAction(issue_number, "blocked_branch_mismatch", reason))
                        continue

                if pr is not None and pr.state == "merged":
                    if pr.merge_commit:
                        runs[issue_number] = RunEntry(
                            **{
                                **entry.to_dict(),
                                "stage": "done",
                                "last_status": "merged",
                                "blockers": (),
                                "updated_at": now,
                            }
                        )
                        if active == issue_number:
                            active = None
                        actions.append(
                            ReconciliationAction(
                                issue_number,
                                "marked_done_from_merged_pr",
                                f"PR #{pr.number} merged at {pr.merge_commit[:7]}",
                            )
                        )
                    else:
                        runs[issue_number] = RunEntry(
                            **{
                                **entry.to_dict(),
                                "stage": "blocked",
                                "blockers": ("merged PR missing merge commit SHA",),
                                "updated_at": now,
                            }
                        )
                        if active == issue_number:
                            active = None
                        actions.append(
                            ReconciliationAction(
                                issue_number, "blocked_missing_merge_sha", f"PR #{pr.number} missing merge commit"
                            )
                        )
                    continue

                if pr is not None and pr.state == "open":
                    runs[issue_number] = RunEntry(
                        **{
                            **entry.to_dict(),
                            "stage": "awaiting_human_merge",
                            "last_status": "pr_open",
                            "updated_at": now,
                        }
                    )
                    if active == issue_number:
                        active = None
                    actions.append(
                        ReconciliationAction(
                            issue_number,
                            "reused_open_pr",
                            f"PR #{pr.number} is open; skipping duplicate dispatch/PR creation",
                        )
                    )
                    continue

                if pr is not None and pr.state == "closed":
                    runs[issue_number] = RunEntry(
                        **{
                            **entry.to_dict(),
                            "stage": "rework",
                            "last_status": "pr_closed_unmerged",
                            "blockers": (f"PR #{pr.number} closed without merge",),
                            "updated_at": now,
                        }
                    )
                    if active == issue_number:
                        active = None
                    actions.append(
                        ReconciliationAction(
                            issue_number, "returned_to_rework", f"PR #{pr.number} closed without merge"
                        )
                    )
                    continue

                if issue is not None and issue.state == "closed":
                    if issue.state_reason == "completed" and issue.has_merged_pr:
                        runs[issue_number] = RunEntry(
                            **{
                                **entry.to_dict(),
                                "stage": "done",
                                "last_status": "issue_closed_completed",
                                "blockers": (),
                                "updated_at": now,
                            }
                        )
                        actions.append(
                            ReconciliationAction(issue_number, "marked_done_from_closed_issue", "closed completed with merged PR")
                        )
                    elif issue.state_reason == "completed":
                        reason = "issue closed completed without verified merged PR"
                        runs[issue_number] = RunEntry(
                            **{
                                **entry.to_dict(),
                                "stage": "blocked",
                                "last_status": "issue_closed_unmerged",
                                "blockers": (reason,),
                                "updated_at": now,
                            }
                        )
                        actions.append(ReconciliationAction(issue_number, "blocked_unmerged_closed_issue", reason))
                    else:
                        runs[issue_number] = RunEntry(
                            **{
                                **entry.to_dict(),
                                "stage": "blocked",
                                "last_status": "issue_closed_unplanned",
                                "blockers": ("issue closed without completed state",),
                                "updated_at": now,
                            }
                        )
                        actions.append(
                            ReconciliationAction(issue_number, "blocked_closed_issue", "closed not completed")
                        )
                    if active == issue_number:
                        active = None
                    continue

                if issue is not None and (
                    "agent-blocked" in issue.labels or "agent-ready" not in issue.labels
                ):
                    if entry.stage in {"in_progress", "validation", "review"}:
                        reason = (
                            "issue labeled agent-blocked"
                            if "agent-blocked" in issue.labels
                            else "agent-ready label removed"
                        )
                        runs[issue_number] = RunEntry(
                            **{
                                **entry.to_dict(),
                                "stage": "blocked",
                                "blockers": (reason,),
                                "updated_at": now,
                            }
                        )
                        if active == issue_number:
                            active = None
                        actions.append(ReconciliationAction(issue_number, "blocked_eligibility_changed", reason))
                        continue

                if current.stop is not None and current.stop.requested and entry.stage in {
                    "in_progress",
                    "validation",
                    "review",
                }:
                    runs[issue_number] = RunEntry(
                        **{
                            **entry.to_dict(),
                            "stage": "stopped_checkpoint",
                            "blockers": (current.stop.reason,),
                            "updated_at": now,
                        }
                    )
                    actions.append(
                        ReconciliationAction(issue_number, "checkpointed_due_to_stop", current.stop.reason)
                    )
                elif active == issue_number and issue is None:
                    warnings.append(f"active issue #{issue_number} not present in GitHub snapshot")
                    actions.append(
                        ReconciliationAction(issue_number, "stale_active_issue", "missing from snapshot")
                    )

            updated = DispatcherState(
                version=STATE_SCHEMA_VERSION,
                stop=current.stop,
                active_issue=active,
                runs=runs,
                updated_at=now,
            )
            self._write_locked(updated)
            safe_to_dispatch = (updated.stop is None or not updated.stop.requested) and updated.active_issue is None
            return ReconciliationReport(
                state=updated,
                corrupt_state=False,
                warnings=tuple(warnings),
                actions=tuple(actions),
                safe_to_dispatch=safe_to_dispatch,
            )
