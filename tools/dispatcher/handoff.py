"""Agent-agnostic PR URL validation and optional interactive browser handoff."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Protocol
from urllib.parse import urlparse

from .process_env import redact_text, sanitize_control_chars, truncate_text
from .workspaces import validate_issue_number


_PR_PATH_RE = re.compile(r"^/([A-Za-z0-9_.\-]+)/([A-Za-z0-9_.\-]+)/pull/([1-9][0-9]*)$")


class HandoffPolicyError(ValueError):
    """Raised when a PR URL fails strict GitHub HTTPS validation."""


class BrowserHandoffAdapter(Protocol):
    """Optional interactive browser opener; absent in headless/remote environments."""

    def open(self, url: str) -> bool:
        ...


@dataclass(frozen=True)
class HandoffResult:
    """User-facing PR handoff record (direct URL always present; browser optional)."""

    pr_number: int
    pr_url: str
    browser_opened: bool
    mode: str  # "interactive" | "headless" | "fallback"
    message: str


def validate_github_pr_url(
    url: str,
    *,
    expected_repository: str | None = None,
    expected_number: int | None = None,
) -> str:
    """Strictly validate an HTTPS GitHub pull request URL with no credentials, query, or fragment."""
    if not isinstance(url, str) or not url or any(ch.isspace() or ord(ch) < 0x20 for ch in url):
        raise HandoffPolicyError("PR URL must be a non-empty string without whitespace or control chars")
    if "\\" in url:
        raise HandoffPolicyError("PR URL must not contain backslashes")
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise HandoffPolicyError(f"PR URL must use https:// scheme, got {parsed.scheme!r}")
    if parsed.netloc != "github.com" or parsed.username is not None or parsed.password is not None:
        raise HandoffPolicyError("PR URL must target github.com with no userinfo or custom port")
    if parsed.params or parsed.query or parsed.fragment:
        raise HandoffPolicyError("PR URL must not contain params, query, or fragment")
    match = _PR_PATH_RE.fullmatch(parsed.path)
    if match is None:
        raise HandoffPolicyError(f"PR URL path is not a canonical GitHub pull request path: {parsed.path!r}")
    owner, repo, number_str = match.groups()
    if owner in {".", ".."} or repo in {".", ".."}:
        raise HandoffPolicyError("PR URL must not contain traversal segments")
    if expected_repository is not None and f"{owner}/{repo}".casefold() != expected_repository.casefold():
        raise HandoffPolicyError(
            f"PR URL repository {owner}/{repo} does not match expected {expected_repository}"
        )
    number = int(number_str)
    if expected_number is not None and number != expected_number:
        raise HandoffPolicyError(f"PR URL number #{number} does not match expected #{expected_number}")
    return f"https://github.com/{owner}/{repo}/pull/{number}"


def build_pr_handoff(
    pr_number: int,
    pr_url: str,
    *,
    repository: str | None = None,
    browser_opener: BrowserHandoffAdapter | None = None,
    redact_secrets: Iterable[str] = (),
) -> HandoffResult:
    """Emit the validated direct PR URL and optionally open it if the environment supports a browser."""
    pr_number = validate_issue_number(pr_number)
    canonical_url = validate_github_pr_url(
        pr_url,
        expected_repository=repository,
        expected_number=pr_number,
    )
    secrets_tuple = tuple(redact_secrets)

    if browser_opener is None:
        return HandoffResult(
            pr_number=pr_number,
            pr_url=canonical_url,
            browser_opened=False,
            mode="headless",
            message=f"Draft PR ready for human review: {canonical_url}",
        )

    try:
        opened = browser_opener.open(canonical_url) is True
    except Exception as exc:
        safe_err = truncate_text(
            sanitize_control_chars(redact_text(type(exc).__name__, secrets_tuple)),
            128,
        )
        return HandoffResult(
            pr_number=pr_number,
            pr_url=canonical_url,
            browser_opened=False,
            mode="fallback",
            message=f"Draft PR ready for human review (browser opener failed: {safe_err}): {canonical_url}",
        )

    if opened:
        return HandoffResult(
            pr_number=pr_number,
            pr_url=canonical_url,
            browser_opened=True,
            mode="interactive",
            message=f"Draft PR opened for human review: {canonical_url}",
        )
    return HandoffResult(
        pr_number=pr_number,
        pr_url=canonical_url,
        browser_opened=False,
        mode="fallback",
        message=f"Draft PR ready for human review (browser open declined): {canonical_url}",
    )
