"""Read-only GitHub issue loading for dispatcher planning."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from typing import Callable, Iterable


_DEPENDENCY_LINE = re.compile(r"(?im)^\s*depends on:\s*(.*?)\s*$")
_ISSUE_REFERENCE = re.compile(r"#(\d+)")


@dataclass(frozen=True)
class Issue:
    """Small normalized GitHub issue snapshot used by eligibility checks."""

    number: int
    title: str
    body: str
    state: str
    labels: frozenset[str]
    dependencies: tuple[int, ...] = ()
    state_reason: str | None = None
    has_merged_pr: bool = False

    @classmethod
    def from_github_payload(cls, payload: dict[str, object]) -> Issue:
        labels_payload = payload.get("labels", [])
        labels: set[str] = set()
        if isinstance(labels_payload, list):
            for label in labels_payload:
                if isinstance(label, str):
                    labels.add(label)
                elif isinstance(label, dict) and isinstance(label.get("name"), str):
                    labels.add(label["name"])

        body = payload.get("body", "")
        if not isinstance(body, str):
            body = ""

        number = payload.get("number")
        if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
            raise ValueError("GitHub issue payload has an invalid issue number")

        title = payload.get("title", "")
        state = payload.get("state", "")
        state_reason = payload.get("stateReason", payload.get("state_reason"))
        if not isinstance(title, str) or not isinstance(state, str):
            raise ValueError(f"GitHub issue #{number} has invalid title or state data")
        if state_reason is not None and not isinstance(state_reason, str):
            raise ValueError(f"GitHub issue #{number} has invalid state reason data")

        return cls(
            number=number,
            title=title,
            body=body,
            state=state.lower(),
            labels=frozenset(labels),
            dependencies=parse_dependencies(body),
            state_reason=state_reason.lower() if state_reason else None,
            has_merged_pr=bool(payload.get("has_merged_pr", False)),
        )


def parse_dependencies(body: str) -> tuple[int, ...]:
    """Read only explicit ``Depends on: #N`` lines, never parent references."""

    found: set[int] = set()
    for match in _DEPENDENCY_LINE.finditer(body):
        found.update(int(number) for number in _ISSUE_REFERENCE.findall(match.group(1)))
    return tuple(sorted(found))


class GitHubCliIssueSource:
    """Read issues through the authenticated GitHub CLI without performing writes."""

    def __init__(
        self,
        repository: str,
        *,
        timeout_seconds: int = 30,
        run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    ) -> None:
        if not repository or "/" not in repository:
            raise ValueError("repository must use owner/name form")
        self.repository = repository
        self.timeout_seconds = timeout_seconds
        self._run = run

    def _run_gh(self, args: list[str], *, json_fields: str = "number,title,state,stateReason,body,labels") -> str:
        command = ["gh", *args, "--repo", self.repository, "--json", json_fields]
        try:
            result = self._run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(f"GitHub CLI read failed: {type(exc).__name__}") from None

        if result.returncode != 0:
            raise RuntimeError(f"GitHub CLI read failed with exit code {result.returncode}")
        return result.stdout

    def fetch_ready_issues(self) -> list[Issue]:
        """Fetch ready issues and read-only dependency snapshots."""

        raw_ready = self._run_gh(
            ["issue", "list", "--state", "open", "--label", "agent-ready", "--limit", "100"]
        )
        try:
            payloads = json.loads(raw_ready)
        except json.JSONDecodeError as exc:
            raise RuntimeError("GitHub CLI returned invalid issue JSON") from exc
        if not isinstance(payloads, list):
            raise RuntimeError("GitHub CLI issue response must be a JSON array")

        ready = [Issue.from_github_payload(item) for item in payloads if isinstance(item, dict)]
        dependency_ids = sorted({dependency for issue in ready for dependency in issue.dependencies})
        by_number = {issue.number: issue for issue in ready}
        for number in dependency_ids:
            if number in by_number:
                continue
            raw_dependency = self._run_gh(["issue", "view", str(number)])
            try:
                payload = json.loads(raw_dependency)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"GitHub CLI returned invalid JSON for dependency #{number}") from exc
            if not isinstance(payload, dict):
                raise RuntimeError(f"GitHub CLI dependency #{number} response must be a JSON object")
            dependency = Issue.from_github_payload(payload)
            if dependency.number != number:
                raise RuntimeError(f"GitHub CLI returned the wrong issue for dependency #{number}")
            merged_prs = self._run_gh(
                ["pr", "list", "--state", "merged", "--search", f"closes:#{number}", "--limit", "100"],
                json_fields="number,mergedAt",
            )
            try:
                pr_payloads = json.loads(merged_prs)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"GitHub CLI returned invalid merged PR JSON for dependency #{number}") from exc
            if not isinstance(pr_payloads, list):
                raise RuntimeError(f"GitHub CLI merged PR response for dependency #{number} must be a JSON array")
            dependency = Issue(
                **{**dependency.__dict__, "has_merged_pr": bool(pr_payloads)}
            )
            by_number[number] = dependency

        return sorted(by_number.values(), key=lambda issue: issue.number)


def issue_payloads_to_records(payloads: Iterable[dict[str, object]]) -> list[Issue]:
    """Normalize a supplied GitHub payload collection for tests and adapters."""

    return sorted((Issue.from_github_payload(item) for item in payloads), key=lambda issue: issue.number)

