"""Atomic local single-task claim registry."""

from __future__ import annotations

import json
import os
import secrets
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class ClaimConflict(RuntimeError):
    """A task is already claimed or the claim record is not trustworthy."""


class ClaimOwnershipError(RuntimeError):
    """The requested release does not own the active claim."""


class ClaimRegistry:
    """Use one exclusive file to enforce a single active implementation task."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def _transaction_lock(self) -> Iterator[None]:
        """Serialize claim and release transactions across local processes."""
        lock_path = self.path.with_name(self.path.name + ".lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a+b") as lock_file:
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

    def claim(self, issue_number: int) -> str:
        if isinstance(issue_number, bool) or issue_number <= 0:
            raise ValueError("issue_number must be a positive integer")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction_lock():
            return self._claim_locked(issue_number)

    def _claim_locked(self, issue_number: int) -> str:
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
            self.path.unlink(missing_ok=True)
            raise
        return token

    def release(self, issue_number: int, token: str) -> None:
        with self._transaction_lock():
            self._release_locked(issue_number, token)

    def _release_locked(self, issue_number: int, token: str) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise ClaimConflict("claim record is missing or invalid") from None
        if payload.get("issue_number") != issue_number or payload.get("token") != token:
            raise ClaimOwnershipError("claim does not match this issue and token")
        self.path.unlink()

