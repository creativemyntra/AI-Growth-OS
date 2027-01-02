"""Secret-redacted structured logs and local dispatcher status views."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Iterable, Mapping, Sequence

from .handoff import HandoffPolicyError, validate_github_pr_url
from .process_env import (
    extract_sensitive_env_values,
    redact_text,
    sanitize_control_chars,
    truncate_text,
)
from .pull_requests import validate_repository
from .state import DispatcherState, RunEntry


def _clean_str(value: str, secrets_tuple: tuple[str, ...], max_bytes: int = 512) -> str:
    return truncate_text(sanitize_control_chars(redact_text(value, secrets_tuple)), max_bytes)


def _next_safe_action(entry: RunEntry, *, stopped: bool) -> str:
    if entry.stage == "done":
        return "none (verified merged/completed)"
    if entry.stage == "awaiting_human_merge":
        return "human review and merge of open draft PR"
    if entry.stage == "stopped_checkpoint":
        if stopped:
            return "inspect checkpoint, then run --clear-stop when ready to resume"
        return "reconcile state and resume when ready"
    if entry.stage == "blocked":
        return "resolve listed blocker(s) before resuming"
    if entry.stage == "rework":
        return "address findings and re-run validation/review on a new candidate commit"
    if stopped:
        return "dispatcher stopped; run --clear-stop before new dispatch"
    if entry.stage in {"in_progress", "validation", "review"}:
        return "monitor active task until draft PR handoff or checkpoint"
    return "run --dry-run to preview eligible tasks"


def format_log_event(
    event: str,
    *,
    actor: str = "dispatcher",
    issue_number: int | None = None,
    stage: str | None = None,
    details: Mapping[str, object] | None = None,
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Build a JSON-serializable, timestamped, secret-redacted audit event."""
    source_env = os.environ if parent_env is None else parent_env
    secrets_tuple = (*redact_secrets, *extract_sensitive_env_values(source_env))
    safe_details: dict[str, object] = {}
    if details:
        for key, value in details.items():
            key_lower = str(key).casefold()
            if any(
                tok in key_lower
                for tok in (
                    "token",
                    "secret",
                    "password",
                    "prompt",
                    "authorization",
                    "cookie",
                    "credential",
                    "api_key",
                    "apikey",
                    "bearer",
                )
            ):
                safe_details[str(key)] = "[REDACTED]"
            elif isinstance(value, str):
                safe_details[str(key)] = _clean_str(value, secrets_tuple, 512)
            elif isinstance(value, (int, float, bool)) or value is None:
                safe_details[str(key)] = value
            else:
                safe_details[str(key)] = _clean_str(str(value), secrets_tuple, 512)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor": _clean_str(actor, secrets_tuple, 64),
        "event": _clean_str(event, secrets_tuple, 64),
        "issue_number": issue_number,
        "stage": _clean_str(stage, secrets_tuple, 64) if stage is not None else None,
        "details": safe_details,
    }


def _safe_pr_url(pr_url: str | None, pr_number: int | None, explicit_secrets: tuple[str, ...]) -> str | None:
    if pr_url is None:
        return None
    try:
        canonical = validate_github_pr_url(pr_url, expected_number=pr_number)
    except HandoffPolicyError:
        return _clean_str(pr_url, explicit_secrets, 256)
    return canonical


def build_local_status(
    state: DispatcherState,
    *,
    repository: str = "creativemyntra/AI-Growth-OS",
    warnings: Sequence[str] = (),
    redact_secrets: Iterable[str] = (),
    parent_env: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Build a truthful, secret-redacted local status snapshot."""
    repo = validate_repository(repository)
    source_env = os.environ if parent_env is None else parent_env
    explicit_secrets = tuple(redact_secrets)
    secrets_tuple = (*explicit_secrets, *extract_sensitive_env_values(source_env))
    stopped = state.stop is not None and state.stop.requested
    stop_reason = _clean_str(state.stop.reason, secrets_tuple, 512) if stopped and state.stop else None

    tasks: list[dict[str, object]] = []
    for issue_number in sorted(state.runs):
        entry = state.runs[issue_number]
        safe_branch = (
            truncate_text(sanitize_control_chars(redact_text(entry.branch, explicit_secrets)), 128)
            if entry.branch
            else None
        )
        tasks.append(
            {
                "issue_number": entry.issue_number,
                "issue_url": f"https://github.com/{repo}/issues/{entry.issue_number}",
                "pr_number": entry.pr_number,
                "pr_url": _safe_pr_url(entry.pr_url, entry.pr_number, secrets_tuple),
                "branch": safe_branch,
                "stage": entry.stage,
                "attempt": entry.attempt,
                "max_retries": entry.max_retries,
                "last_status": _clean_str(entry.last_status, secrets_tuple, 64),
                "last_check_summary": _clean_str(entry.last_check_summary, secrets_tuple, 512),
                "last_error": _clean_str(entry.last_error, secrets_tuple, 512) if entry.last_error else None,
                "blockers": [_clean_str(b, secrets_tuple, 512) for b in entry.blockers],
                "next_safe_action": _next_safe_action(entry, stopped=stopped),
                "updated_at": entry.updated_at,
            }
        )

    if warnings:
        overall_next_action = "inspect warnings / corrupt state before dispatching"
    elif stopped:
        overall_next_action = "run --clear-stop when ready to resume dispatch"
    elif state.active_issue is not None:
        overall_next_action = f"monitor active issue #{state.active_issue}"
    else:
        overall_next_action = "run --dry-run to preview eligible agent-ready issues"

    return {
        "mode": "status",
        "repository": repo,
        "stopped": stopped,
        "stop_reason": stop_reason,
        "active_issue": state.active_issue,
        "warnings": [_clean_str(w, secrets_tuple, 512) for w in warnings],
        "tasks": tasks,
        "next_safe_action": overall_next_action,
        "updated_at": state.updated_at,
        "mutations": [],
    }


def render_status_text(status_payload: Mapping[str, object]) -> str:
    """Format a local status snapshot as concise human-readable text."""
    lines = [
        f"Dispatcher Status ({status_payload.get('repository', 'unknown')})",
        f"- Stopped: {status_payload.get('stopped')}"
        + (f" ({status_payload.get('stop_reason')})" if status_payload.get("stop_reason") else ""),
        f"- Active issue: {status_payload.get('active_issue')}",
        f"- Next safe action: {status_payload.get('next_safe_action')}",
    ]
    warnings = status_payload.get("warnings")
    if isinstance(warnings, list) and warnings:
        lines.append("- Warnings:")
        for w in warnings:
            lines.append(f"  - {w}")
    tasks = status_payload.get("tasks")
    if isinstance(tasks, list) and tasks:
        lines.append("- Tracked tasks:")
        for task in tasks:
            if not isinstance(task, Mapping):
                continue
            pr_part = f" PR={task.get('pr_url')}" if task.get("pr_url") else ""
            lines.append(
                f"  - #{task.get('issue_number')} [{task.get('stage')}] "
                f"attempt={task.get('attempt')} status={task.get('last_status')}{pr_part}"
            )
            lines.append(f"    next: {task.get('next_safe_action')}")
            blockers = task.get("blockers")
            if isinstance(blockers, list) and blockers:
                lines.append(f"    blockers: {', '.join(str(b) for b in blockers)}")
    else:
        lines.append("- Tracked tasks: none")
    return "\n".join(lines)
