"""Bounded per-issue git worktree management with ownership tracking."""

from __future__ import annotations

import errno
import hashlib
import hmac
import json
import os
import re
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator


METADATA_DIRNAME = ".dispatcher-workspaces"
LOCK_FILENAME = ".workspaces.lock"
ALLOWED_STATES = (
    "creating",
    "active",
    "completed",
    "failed",
    "timed_out",
    "interrupted",
    "launch_error",
    "cleanup_failed",
    "cleaned",
)
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
_SAFE_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-]{0,127}$")
_WINDOWS_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)
_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_UNSAFE_REPO_CONFIG_KEYS = (
    "credential.",
    "http.",
    "url.",
    "core.hookspath",
    "core.fsmonitor",
    "core.sshcommand",
)


class WorkspaceBoundaryError(RuntimeError):
    """Raised when a workspace or metadata path escapes the configured root."""


class WorkspaceCollisionError(RuntimeError):
    """Raised when a workspace path or active metadata record already exists."""


class WorkspaceOwnershipError(RuntimeError):
    """Raised when cleanup or state update does not match the owning claim."""


class WorkspaceCommandError(RuntimeError):
    """Raised when a git worktree command fails or times out."""


CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class WorkspaceRecord:
    """Persisted metadata describing one owned issue workspace."""

    issue_number: int
    claim_token: str
    worktree_path: str
    branch: str
    repo_root: str
    base_ref: str
    state: str
    created_at: str
    updated_at: str
    last_error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "issue_number": self.issue_number,
            "claim_token": self.claim_token,
            "worktree_path": self.worktree_path,
            "branch": self.branch,
            "repo_root": self.repo_root,
            "base_ref": self.base_ref,
            "state": self.state,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_error": self.last_error,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> WorkspaceRecord:
        issue_number = validate_issue_number(payload.get("issue_number"))  # type: ignore[arg-type]
        claim_token = payload.get("claim_token")
        worktree_path = payload.get("worktree_path")
        branch = payload.get("branch")
        repo_root = payload.get("repo_root")
        base_ref = payload.get("base_ref")
        state = payload.get("state")
        created_at = payload.get("created_at")
        updated_at = payload.get("updated_at")
        last_error = payload.get("last_error")
        for field_name, value in (
            ("claim_token", claim_token),
            ("worktree_path", worktree_path),
            ("branch", branch),
            ("repo_root", repo_root),
            ("base_ref", base_ref),
            ("state", state),
            ("created_at", created_at),
            ("updated_at", updated_at),
        ):
            if not isinstance(value, str) or not value:
                raise WorkspaceOwnershipError(f"workspace metadata has invalid {field_name}")
        if state not in ALLOWED_STATES:
            raise WorkspaceOwnershipError(f"workspace metadata has invalid state: {state}")
        if last_error is not None and not isinstance(last_error, str):
            raise WorkspaceOwnershipError("workspace metadata has invalid last_error")
        validate_base_ref(branch)  # type: ignore[arg-type]
        validate_base_ref(base_ref)  # type: ignore[arg-type]
        return cls(
            issue_number=issue_number,
            claim_token=claim_token,  # type: ignore[arg-type]
            worktree_path=worktree_path,  # type: ignore[arg-type]
            branch=branch,  # type: ignore[arg-type]
            repo_root=repo_root,  # type: ignore[arg-type]
            base_ref=base_ref,  # type: ignore[arg-type]
            state=state,  # type: ignore[arg-type]
            created_at=created_at,  # type: ignore[arg-type]
            updated_at=updated_at,  # type: ignore[arg-type]
            last_error=last_error,
        )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _chmod_private_dir(path: Path) -> None:
    if os.name != "nt":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def validate_issue_number(issue_number: object) -> int:
    if isinstance(issue_number, bool) or not isinstance(issue_number, int) or issue_number <= 0:
        raise ValueError("issue_number must be a positive integer")
    return issue_number


def validate_claim_token(claim_token: str) -> str:
    if not isinstance(claim_token, str) or not claim_token or "\x00" in claim_token:
        raise ValueError("claim_token must be a non-empty string")
    return claim_token


def validate_base_ref(base_ref: str) -> str:
    if (
        not isinstance(base_ref, str)
        or not base_ref
        or base_ref.startswith("-")
        or ".." in base_ref
        or "//" in base_ref
        or base_ref.endswith("/")
        or base_ref.endswith(".")
        or not _SAFE_REF_RE.fullmatch(base_ref)
    ):
        raise ValueError(f"unsafe git ref: {base_ref!r}")
    for part in base_ref.split("/"):
        if not part or part.startswith(".") or part.endswith(".") or part.endswith(".lock"):
            raise ValueError(f"unsafe git ref component: {base_ref!r}")
    return base_ref


def is_symlink_or_reparse_point(path: Path) -> bool:
    """Return True if *path* itself is a POSIX symlink or Windows reparse point."""
    try:
        info = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    file_attributes = getattr(info, "st_file_attributes", 0)
    return bool(file_attributes & _FILE_ATTRIBUTE_REPARSE_POINT)


def _normalize_for_compare(path_str: str) -> str:
    return os.path.normcase(os.path.realpath(path_str))


def _is_within_or_equal(parent: Path, candidate: Path) -> bool:
    parent_real = _normalize_for_compare(str(parent))
    cand_real = _normalize_for_compare(str(candidate))
    parent_drive, _ = os.path.splitdrive(parent_real)
    cand_drive, _ = os.path.splitdrive(cand_real)
    if parent_drive != cand_drive:
        return False
    try:
        common = os.path.commonpath([parent_real, cand_real])
    except ValueError:
        return False
    return common == parent_real


def _is_strictly_within(root: Path, candidate: Path) -> bool:
    return _is_within_or_equal(root, candidate) and _normalize_for_compare(str(root)) != _normalize_for_compare(str(candidate))


def _assert_no_reparse_under_root(root: Path, target: Path) -> None:
    """Verify neither *root* nor any path segment from *root* through *target* is a link."""
    if is_symlink_or_reparse_point(root):
        raise WorkspaceBoundaryError("configured workspace root must not be a symlink or reparse point")
    try:
        relative = target.relative_to(root)
    except ValueError:
        raise WorkspaceBoundaryError("target path is outside configured workspace root") from None
    current = root
    for part in relative.parts:
        current = current / part
        if is_symlink_or_reparse_point(current):
            raise WorkspaceBoundaryError(f"symlink or reparse point rejected inside workspace root: {part}")


def _validate_child_name(raw_name: str) -> str:
    if not isinstance(raw_name, str) or not raw_name:
        raise WorkspaceBoundaryError("workspace name must be non-empty")
    if "\x00" in raw_name or raw_name != raw_name.strip():
        raise WorkspaceBoundaryError("workspace name contains illegal characters or whitespace")
    if raw_name.startswith("\\\\") or raw_name.startswith("//"):
        raise WorkspaceBoundaryError("UNC paths are not allowed for workspaces")
    if _WINDOWS_DRIVE_PREFIX_RE.match(raw_name):
        raise WorkspaceBoundaryError("drive-prefixed or drive-relative paths are not allowed")
    if "/" in raw_name or "\\" in raw_name or ".." in raw_name:
        raise WorkspaceBoundaryError("path traversal or separators are not allowed in workspace name")
    if raw_name in {".", ".."} or raw_name.endswith("."):
        raise WorkspaceBoundaryError("invalid workspace directory name")
    stem = raw_name.split(".", 1)[0].upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        raise WorkspaceBoundaryError("reserved device name is not allowed for workspace")
    if not _SAFE_NAME_RE.fullmatch(raw_name):
        raise WorkspaceBoundaryError("workspace name contains disallowed characters")
    return raw_name


def resolve_contained_workspace(allowed_root: Path, candidate: str | Path) -> Path:
    """Validate *candidate* as a direct child directory strictly inside *allowed_root*."""
    raw = str(candidate)
    if not raw or "\x00" in raw:
        raise WorkspaceBoundaryError("workspace path must be non-empty and contain no null bytes")
    if raw.startswith("\\\\") or raw.startswith("//"):
        raise WorkspaceBoundaryError("UNC paths are not allowed for workspaces")

    if is_symlink_or_reparse_point(allowed_root):
        raise WorkspaceBoundaryError("configured workspace root must not be a symlink or reparse point")
    root_real = Path(os.path.realpath(allowed_root))

    if isinstance(candidate, Path) and candidate.is_absolute():
        if is_symlink_or_reparse_point(candidate):
            raise WorkspaceBoundaryError("workspace path must not be a symlink or reparse point")
        try:
            rel = candidate.relative_to(allowed_root)
        except ValueError:
            try:
                rel = candidate.relative_to(root_real)
            except ValueError:
                raise WorkspaceBoundaryError("workspace path escapes configured root") from None
        if len(rel.parts) != 1:
            raise WorkspaceBoundaryError("workspace path must be a direct child of configured root")
        child_name = _validate_child_name(rel.parts[0])
    else:
        child_name = _validate_child_name(raw)

    target = root_real / child_name
    _assert_no_reparse_under_root(root_real, target)
    if not _is_strictly_within(root_real, target):
        raise WorkspaceBoundaryError("resolved workspace path escapes configured root")
    return target


def _write_json_atomic(path: Path, payload: dict[str, object], *, exclusive: bool = False) -> None:
    encoded = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.tmp.")
    tmp_path = Path(tmp_name)
    try:
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        if exclusive:
            try:
                os.link(tmp_path, path)
            except FileExistsError:
                raise WorkspaceCollisionError("workspace metadata already exists") from None
            except OSError as exc:
                if exc.errno not in {errno.ENOSYS, errno.EOPNOTSUPP, errno.EXDEV}:
                    raise WorkspaceBoundaryError(f"refused unsafe metadata write: {type(exc).__name__}") from None
                # Fallback when filesystem does not support hard links.
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW
                try:
                    fallback_fd = os.open(path, flags, 0o600)
                except FileExistsError:
                    raise WorkspaceCollisionError("workspace metadata already exists") from None
                except OSError as inner_exc:
                    raise WorkspaceBoundaryError(
                        f"refused unsafe metadata write: {type(inner_exc).__name__}"
                    ) from None
                try:
                    with os.fdopen(fallback_fd, "wb") as handle:
                        handle.write(encoded)
                        handle.flush()
                        os.fsync(handle.fileno())
                except Exception:
                    path.unlink(missing_ok=True)
                    raise
            tmp_path.unlink(missing_ok=True)
            return
        if is_symlink_or_reparse_point(path):
            raise WorkspaceBoundaryError("workspace metadata target must not be a symlink or reparse point")
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _read_json_nofollow(path: Path) -> dict[str, object]:
    flags = os.O_RDONLY | _O_NOFOLLOW
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise WorkspaceBoundaryError(f"refused unsafe metadata read: {type(exc).__name__}") from None
    with os.fdopen(fd, "rb") as handle:
        raw = handle.read().decode("utf-8")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise WorkspaceOwnershipError("workspace metadata must be a JSON object")
    return payload


def _scrubbed_git_env() -> dict[str, str]:
    env: dict[str, str] = {
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
    }
    if "PATH" in os.environ:
        env["PATH"] = os.environ["PATH"]
    elif os.name != "nt":
        env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    for key in ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def _tokens_match(expected: str, supplied: str) -> bool:
    return hmac.compare_digest(expected.encode("utf-8"), supplied.encode("utf-8"))


def _short_token_suffix(claim_token: str) -> str:
    return hashlib.sha256(claim_token.encode("utf-8")).hexdigest()[:8]


class WorkspaceManager:
    """Create, track, and safely clean isolated git worktrees under one safe root."""

    def __init__(
        self,
        repo_root: Path,
        allowed_root: Path,
        *,
        run: CommandRunner = subprocess.run,
        timeout_seconds: int = 60,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if is_symlink_or_reparse_point(allowed_root):
            raise WorkspaceBoundaryError("configured workspace root must not be a symlink or reparse point")
        self.repo_root = Path(os.path.realpath(repo_root))
        self.allowed_root = Path(os.path.realpath(allowed_root))
        self._run = run
        self.timeout_seconds = timeout_seconds

        if _is_within_or_equal(self.repo_root, self.allowed_root):
            raise WorkspaceBoundaryError("workspace root must be disjoint from repository root")
        if _is_within_or_equal(self.allowed_root, self.repo_root):
            raise WorkspaceBoundaryError("workspace root must not contain the repository root")

    def _metadata_dir(self) -> Path:
        meta_dir = self.allowed_root / METADATA_DIRNAME
        _assert_no_reparse_under_root(self.allowed_root, meta_dir)
        return meta_dir

    def _metadata_path(self, issue_number: int) -> Path:
        issue_number = validate_issue_number(issue_number)
        meta_path = self._metadata_dir() / f"issue-{issue_number}.json"
        _assert_no_reparse_under_root(self.allowed_root, meta_path)
        if not _is_strictly_within(self.allowed_root, meta_path):
            raise WorkspaceBoundaryError("workspace metadata path escapes configured root")
        return meta_path

    @contextmanager
    def _transaction_lock(self) -> Iterator[None]:
        """Serialize workspace metadata mutations across local processes and threads."""
        self.allowed_root.mkdir(parents=True, exist_ok=True)
        meta_dir = self._metadata_dir()
        meta_dir.mkdir(parents=True, exist_ok=True)
        _chmod_private_dir(meta_dir)
        lock_path = meta_dir / LOCK_FILENAME
        _assert_no_reparse_under_root(self.allowed_root, lock_path)
        flags = os.O_RDWR | os.O_CREAT | _O_NOFOLLOW
        fd = os.open(lock_path, flags, 0o600)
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

    def _run_git(self, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        command = [
            "git",
            "-C",
            str(self.repo_root),
            "-c",
            f"core.hooksPath={os.devnull}",
            "-c",
            "core.fsmonitor=false",
            *args,
        ]
        try:
            result = self._run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                env=_scrubbed_git_env(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise WorkspaceCommandError(f"git worktree command failed: {type(exc).__name__}") from None
        if check and result.returncode != 0:
            raise WorkspaceCommandError(f"git worktree command failed with exit code {result.returncode}")
        return result

    def _branch_exists(self, branch: str) -> bool:
        try:
            result = self._run_git(["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], check=False)
        except WorkspaceCommandError:
            return False
        return result.returncode == 0

    def assert_safe_repo_git_config(self) -> None:
        """Fail closed if repo-local git config contains credential headers, helpers, includes, or hook overrides."""
        result = self._run_git(["config", "--local", "--includes", "--list"], check=False)
        if result.returncode != 0:
            if (self.repo_root / ".git").exists():
                raise WorkspaceBoundaryError(f"failed to inspect repo-local git config (exit {result.returncode})")
            return
        for raw_line in (result.stdout or "").splitlines():
            key, _, value = raw_line.partition("=")
            key_lower = key.strip().lower()
            if key_lower.startswith("http.") and key_lower.endswith(".extraheader"):
                raise WorkspaceBoundaryError(f"unsafe repo-local git config key detected: {key_lower}")
            if key_lower.startswith("url.") and (
                key_lower.endswith(".insteadof") or key_lower.endswith(".pushinsteadof")
            ):
                if "@" in key_lower or "@" in value:
                    raise WorkspaceBoundaryError(f"unsafe repo-local git URL rewrite detected: {key_lower}")
            for prefix in (
                "credential.",
                "core.hookspath",
                "core.fsmonitor",
                "core.sshcommand",
                "include.",
                "includeif.",
            ):
                if key_lower == prefix or key_lower.startswith(prefix):
                    raise WorkspaceBoundaryError(f"unsafe repo-local git config key detected: {key_lower}")

    def load_record(self, issue_number: int) -> WorkspaceRecord | None:
        meta_path = self._metadata_path(issue_number)
        if not os.path.lexists(meta_path):
            return None
        _assert_no_reparse_under_root(self.allowed_root, meta_path)
        try:
            payload = _read_json_nofollow(meta_path)
        except FileNotFoundError:
            return None
        except (OSError, json.JSONDecodeError) as exc:
            raise WorkspaceOwnershipError(f"workspace metadata is unreadable: {type(exc).__name__}") from None
        return WorkspaceRecord.from_dict(payload)

    def create_workspace(
        self,
        issue_number: int,
        claim_token: str,
        *,
        base_ref: str = "HEAD",
        branch_name: str | None = None,
        directory_name: str | None = None,
    ) -> WorkspaceRecord:
        issue_number = validate_issue_number(issue_number)
        claim_token = validate_claim_token(claim_token)
        base_ref = validate_base_ref(base_ref)
        explicit_branch = validate_base_ref(branch_name) if branch_name is not None else None

        if is_symlink_or_reparse_point(self.allowed_root):
            raise WorkspaceBoundaryError("configured workspace root must not be a symlink or reparse point")

        target_name = directory_name if directory_name is not None else f"issue-{issue_number}"
        worktree_path = resolve_contained_workspace(self.allowed_root, target_name)
        if os.path.lexists(worktree_path):
            raise WorkspaceCollisionError(f"workspace path already exists: {worktree_path.name}")

        # Pre-check metadata symlink safety before creating any directory on disk.
        self._metadata_dir()
        meta_path = self._metadata_path(issue_number)

        with self._transaction_lock():
            worktree_path = resolve_contained_workspace(self.allowed_root, target_name)
            if os.path.lexists(worktree_path):
                raise WorkspaceCollisionError(f"workspace path already exists: {worktree_path.name}")
            existing = self.load_record(issue_number)
            if existing is not None and existing.state != "cleaned":
                raise WorkspaceCollisionError(
                    f"issue #{issue_number} already has workspace record in state {existing.state}"
                )

            if explicit_branch is not None:
                branch = explicit_branch
            else:
                default_branch = f"agent/issue-{issue_number}"
                if existing is None and not self._branch_exists(default_branch):
                    branch = default_branch
                else:
                    branch = f"{default_branch}-{_short_token_suffix(claim_token)}"
                branch = validate_base_ref(branch)

            now = _utc_now()
            record = WorkspaceRecord(
                issue_number=issue_number,
                claim_token=claim_token,
                worktree_path=str(worktree_path),
                branch=branch,
                repo_root=str(self.repo_root),
                base_ref=base_ref,
                state="creating",
                created_at=now,
                updated_at=now,
            )
            _write_json_atomic(meta_path, record.to_dict(), exclusive=(existing is None))

            try:
                self._run_git(["worktree", "add", "-b", branch, str(worktree_path), base_ref])
                _assert_no_reparse_under_root(self.allowed_root, worktree_path)
                if not _is_strictly_within(self.allowed_root, worktree_path):
                    raise WorkspaceBoundaryError("created workspace escaped configured root")
            except Exception as exc:
                # If no directory was created, revert to cleaned so retries are not wedged.
                safe_error = str(exc).replace(claim_token, "[REDACTED]")
                next_state = "failed" if os.path.lexists(worktree_path) else "cleaned"
                updated = WorkspaceRecord(
                    **{**record.to_dict(), "state": next_state, "updated_at": _utc_now(), "last_error": safe_error}
                )
                _write_json_atomic(meta_path, updated.to_dict(), exclusive=False)
                raise

            active = WorkspaceRecord(**{**record.to_dict(), "state": "active", "updated_at": _utc_now()})
            _write_json_atomic(meta_path, active.to_dict(), exclusive=False)
            return active

    def _load_owned_record(self, issue_number: int, claim_token: str) -> WorkspaceRecord:
        record = self.load_record(issue_number)
        if record is None:
            raise WorkspaceOwnershipError(f"no workspace record exists for issue #{issue_number}")
        if record.issue_number != issue_number or not _tokens_match(record.claim_token, claim_token):
            raise WorkspaceOwnershipError("workspace claim does not match this issue and token")
        if _normalize_for_compare(record.repo_root) != _normalize_for_compare(str(self.repo_root)):
            raise WorkspaceOwnershipError("workspace record belongs to a different repository")
        return record

    def verify_owned_active_workspace(self, issue_number: int, claim_token: str) -> WorkspaceRecord:
        """Verify ownership, active state, and path containment before launching a child."""
        issue_number = validate_issue_number(issue_number)
        claim_token = validate_claim_token(claim_token)
        record = self._load_owned_record(issue_number, claim_token)
        if record.state != "active":
            raise WorkspaceOwnershipError(f"workspace is not active (state={record.state})")
        verified_path = resolve_contained_workspace(self.allowed_root, Path(record.worktree_path))
        _assert_no_reparse_under_root(self.allowed_root, verified_path)
        if not verified_path.is_dir():
            raise WorkspaceBoundaryError("owned workspace directory does not exist")
        return WorkspaceRecord(**{**record.to_dict(), "worktree_path": str(verified_path)})

    def update_state(
        self,
        issue_number: int,
        claim_token: str,
        state: str,
        *,
        last_error: str | None = None,
    ) -> WorkspaceRecord:
        issue_number = validate_issue_number(issue_number)
        claim_token = validate_claim_token(claim_token)
        if state not in ALLOWED_STATES:
            raise ValueError(f"unsupported workspace state: {state!r}")
        with self._transaction_lock():
            return self._update_state_locked(issue_number, claim_token, state, last_error=last_error)

    def _update_state_locked(
        self,
        issue_number: int,
        claim_token: str,
        state: str,
        *,
        last_error: str | None = None,
    ) -> WorkspaceRecord:
        record = self._load_owned_record(issue_number, claim_token)
        updated = WorkspaceRecord(
            **{
                **record.to_dict(),
                "state": state,
                "updated_at": _utc_now(),
                "last_error": last_error,
            }
        )
        _write_json_atomic(self._metadata_path(issue_number), updated.to_dict(), exclusive=False)
        return updated

    def cleanup_workspace(self, issue_number: int, claim_token: str) -> WorkspaceRecord:
        """Remove only the git worktree owned by *(issue_number, claim_token)*."""
        issue_number = validate_issue_number(issue_number)
        claim_token = validate_claim_token(claim_token)
        with self._transaction_lock():
            record = self._load_owned_record(issue_number, claim_token)
            worktree_path = resolve_contained_workspace(self.allowed_root, Path(record.worktree_path))
            _assert_no_reparse_under_root(self.allowed_root, worktree_path)

            if os.path.lexists(worktree_path):
                try:
                    self._run_git(["worktree", "remove", "--force", str(worktree_path)])
                except Exception as exc:
                    failed = self._update_state_locked(
                        issue_number, claim_token, "cleanup_failed", last_error=str(exc)
                    )
                    raise WorkspaceCommandError(failed.last_error or "worktree removal failed") from exc
                if os.path.lexists(worktree_path):
                    message = "worktree path still exists after git worktree remove"
                    self._update_state_locked(issue_number, claim_token, "cleanup_failed", last_error=message)
                    raise WorkspaceCommandError(message)
            else:
                # Best-effort prune if directory was deleted externally.
                try:
                    self._run_git(["worktree", "prune"], check=False)
                except WorkspaceCommandError:
                    pass

            return self._update_state_locked(issue_number, claim_token, "cleaned", last_error=record.last_error)
