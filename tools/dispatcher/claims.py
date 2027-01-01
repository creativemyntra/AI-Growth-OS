"""Atomic local single-task claim registry."""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path


class ClaimConflict(RuntimeError):
    """A task is already claimed or the claim record is not trustworthy."""


class ClaimOwnershipError(RuntimeError):
    """The requested release does not own the active claim."""


class ClaimRegistry:
    """Use one exclusive file to enforce a single active implementation task."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def claim(self, issue_number: int) -> str:
        if isinstance(issue_number, bool) or issue_number <= 0:
            raise ValueError("issue_number must be a positive integer")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        token = secrets.token_hex(16)
        payload = json.dumps({"issue_number": issue_number, "token": token}).encode("utf-8")
        try:
            descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise ClaimConflict("another task claim already exists") from None

        try:
            with os.fdopen(descriptor, "wb") as claim_file:
                claim_file.write(payload)
                claim_file.flush()
                os.fsync(claim_file.fileno())
        except Exception:
            try:
                self.path.unlink(missing_ok=True)
            finally:
                raise
        return token

    def release(self, issue_number: int, token: str) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise ClaimConflict("claim record is missing or invalid") from None
        if payload.get("issue_number") != issue_number or payload.get("token") != token:
            raise ClaimOwnershipError("claim does not match this issue and token")
        self.path.unlink()

