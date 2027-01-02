"""Minimal allowlist-only child environment construction and output redaction."""

from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Mapping


SAFE_POSIX_PASSTHROUGH = ("LANG", "LC_ALL", "LC_CTYPE", "TERM", "TZ")
SAFE_WINDOWS_PASSTHROUGH = (
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "OS",
    "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
)
FORBIDDEN_ENV_PREFIXES = (
    "GH_",
    "GITHUB_",
    "GIT_",
    "GCM_",
    "SSH_",
    "OPENAI_",
    "ANTHROPIC_",
    "AZURE_",
    "AWS_",
    "GOOGLE_",
    "GCP_",
    "FIREBASE_",
    "CODEX_",
    "DOCKER_",
    "NPM_CONFIG_",
    "NPM_TOKEN",
    "PIP_",
    "TWINE_",
    "PYPI_",
    "DBUS_",
    "GNOME_KEYRING_",
    "KRB5",
    "GITLAB_",
    "GL_",
    "HF_",
    "VAULT_",
    "STRIPE_",
    "LD_",
    "DYLD_",
)
PROTECTED_ENV_KEYS = frozenset(
    {
        "HOME",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "APPDATA",
        "LOCALAPPDATA",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
        "XDG_STATE_HOME",
        "XDG_RUNTIME_DIR",
        "GH_CONFIG_DIR",
        "GIT_CONFIG_NOSYSTEM",
        "GIT_CONFIG_GLOBAL",
        "GIT_TERMINAL_PROMPT",
        "GCM_INTERACTIVE",
        "TMPDIR",
        "TEMP",
        "TMP",
        "PATH",
        "PYTHONPATH",
        "PYTHONSTARTUP",
        "PYTHONHOME",
        "NODE_OPTIONS",
        "NODE_EXTRA_CA_CERTS",
        "BASH_ENV",
        "ENV",
        "ZDOTDIR",
        "RUBYOPT",
        "PERL5OPT",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "NO_PROXY",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
        "CURL_CA_BUNDLE",
        "NETRC",
        "KUBECONFIG",
        "PGPASSFILE",
        "GNUPGHOME",
    }
)
_SENSITIVE_NAME_TOKENS = ("TOKEN", "SECRET", "KEY", "PASSWORD", "CREDENTIAL", "AUTH", "COOKIE")
_DEFAULT_POSIX_PATH = "/usr/local/bin:/usr/bin:/bin"
_MAX_REDACT_INPUT_BYTES = 1_048_576
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_SECRET_VALUE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{8,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{8,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}\b"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\b"),
    re.compile(r"://[^/\s:@]+:[^/\s@]+@"),
    re.compile(r"(?i)\b(authorization)\s*:\s*(?:bearer|basic|token)\s+[A-Za-z0-9._\-/+=]{8,}"),
    re.compile(r"(?i)\b(?:bearer)\s+[A-Za-z0-9._\-/+=]{8,}"),
    re.compile(
        r"(?i)[A-Za-z0-9_\-]*(?:token|secret|password|api[_\-]?key|set-cookie|cookie|client_secret)"
        r"[\"']?[ \t]*[:=][ \t]*[\"']?[A-Za-z0-9._\-/+=]{8,}[\"']?"
    ),
)


@dataclass(frozen=True)
class IsolatedChildEnv:
    """Isolated temporary home/config directories paired with a scrubbed environment."""

    root_dir: Path
    home_dir: Path
    gh_config_dir: Path
    git_config_global: Path
    tmp_dir: Path
    env: dict[str, str]


def _is_forbidden_extra_key(key: str) -> bool:
    upper = key.upper()
    if upper in PROTECTED_ENV_KEYS:
        return True
    if upper.startswith(FORBIDDEN_ENV_PREFIXES):
        return True
    return any(token in upper for token in _SENSITIVE_NAME_TOKENS)


def extract_sensitive_env_values(parent_env: Mapping[str, str] | None) -> tuple[str, ...]:
    """Collect exact values (len >= 8) from sensitive-looking parent env vars for redaction."""
    if not parent_env:
        return ()
    values: set[str] = set()
    for key, value in parent_env.items():
        if not isinstance(value, str) or len(value) < 8:
            continue
        upper = key.upper()
        if upper.startswith(FORBIDDEN_ENV_PREFIXES) or any(tok in upper for tok in _SENSITIVE_NAME_TOKENS):
            values.add(value)
    return tuple(sorted(values))


def _sanitize_path(raw_path: str, *, exclude_dir: Path | None = None) -> str:
    sep = os.pathsep
    cleaned: list[str] = []
    exclude_real = os.path.normcase(os.path.realpath(exclude_dir)) if exclude_dir is not None else None
    for entry in raw_path.split(sep):
        if not entry or "\x00" in entry or "\n" in entry or "\r" in entry:
            continue
        if not os.path.isabs(entry):
            continue
        if exclude_real is not None:
            entry_real = os.path.normcase(os.path.realpath(entry))
            try:
                if os.path.commonpath([exclude_real, entry_real]) == exclude_real:
                    continue
            except ValueError:
                pass
        cleaned.append(entry)
    if cleaned:
        return sep.join(cleaned)
    return _DEFAULT_POSIX_PATH if os.name != "nt" else raw_path


def _create_dir(path: Path) -> None:
    if path.is_symlink():
        raise ValueError(f"refused symlink directory in isolated env: {path.name}")
    path.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def build_child_environment(
    child_root: Path,
    *,
    parent_env: Mapping[str, str] | None = None,
    extra_allowed: Mapping[str, str] | None = None,
    path_override: str | None = None,
    exclude_path_dir: Path | None = None,
) -> IsolatedChildEnv:
    """Construct an allowlist-only environment with empty CLI and Git config paths.

    Note: Environment and config isolation removes inherited env tokens, GitHub CLI
    configuration, and global/system Git config lookups. It is NOT a substitute for
    OS-level or container-level isolation where host keyrings, D-Bus sockets, host
    files outside HOME, or credential proxies remain reachable from the same OS user.
    """
    if child_root.is_symlink():
        raise ValueError("isolated child root must not be a symlink")
    source = os.environ if parent_env is None else parent_env
    root_dir = Path(os.path.realpath(child_root))
    home_dir = root_dir / "home"
    xdg_config = home_dir / ".config"
    xdg_data = home_dir / ".local" / "share"
    xdg_cache = home_dir / ".cache"
    xdg_state = home_dir / ".local" / "state"
    gh_config_dir = xdg_config / "gh"
    git_config_global = home_dir / ".gitconfig"
    tmp_dir = root_dir / "tmp"

    for directory in (root_dir, home_dir, xdg_config, xdg_data, xdg_cache, xdg_state, gh_config_dir, tmp_dir):
        _create_dir(directory)

    if any(gh_config_dir.iterdir()):
        raise ValueError("isolated GH_CONFIG_DIR must be empty")
    if git_config_global.is_symlink():
        raise ValueError("isolated GIT_CONFIG_GLOBAL must not be a symlink")
    if git_config_global.exists() and git_config_global.stat().st_size != 0:
        raise ValueError("isolated GIT_CONFIG_GLOBAL must be empty")
    if not git_config_global.exists():
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(git_config_global, flags, 0o600)
        os.close(fd)

    env: dict[str, str] = {}
    safe_keys = SAFE_POSIX_PASSTHROUGH + (SAFE_WINDOWS_PASSTHROUGH if os.name == "nt" else ())
    for key in safe_keys:
        if key in source:
            env[key] = source[key]

    if extra_allowed:
        for key, value in extra_allowed.items():
            if _is_forbidden_extra_key(key):
                raise ValueError(f"disallowed child environment variable: {key}")
            env[key] = value

    # Apply protected isolation variables LAST so nothing can override them.
    if path_override is not None:
        env["PATH"] = _sanitize_path(path_override, exclude_dir=exclude_path_dir)
    elif "PATH" in source:
        env["PATH"] = _sanitize_path(source["PATH"], exclude_dir=exclude_path_dir)
    elif os.name != "nt":
        env["PATH"] = _DEFAULT_POSIX_PATH

    if os.name == "nt":
        drive, tail = os.path.splitdrive(str(home_dir))
        if drive:
            env["HOMEDRIVE"] = drive
            env["HOMEPATH"] = tail or "\\"
        env["APPDATA"] = str(xdg_config)
        env["LOCALAPPDATA"] = str(xdg_data)

    env.update(
        {
            "HOME": str(home_dir),
            "USERPROFILE": str(home_dir),
            "XDG_CONFIG_HOME": str(xdg_config),
            "XDG_DATA_HOME": str(xdg_data),
            "XDG_CACHE_HOME": str(xdg_cache),
            "XDG_STATE_HOME": str(xdg_state),
            "GH_CONFIG_DIR": str(gh_config_dir),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": str(git_config_global),
            "GIT_TERMINAL_PROMPT": "0",
            "GCM_INTERACTIVE": "never",
            "TMPDIR": str(tmp_dir),
            "TEMP": str(tmp_dir),
            "TMP": str(tmp_dir),
            "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )

    return IsolatedChildEnv(
        root_dir=root_dir,
        home_dir=home_dir,
        gh_config_dir=gh_config_dir,
        git_config_global=git_config_global,
        tmp_dir=tmp_dir,
        env=env,
    )


def _clear_readonly_and_retry(func: object, path: str, _exc: object) -> None:
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        if callable(func):
            func(path)
    except OSError:
        pass


def _safe_remove_tree(path: Path) -> None:
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode):
        path.unlink(missing_ok=True)
        return
    shutil.rmtree(path, onerror=_clear_readonly_and_retry)


@contextmanager
def isolated_child_env(
    *,
    parent_env: Mapping[str, str] | None = None,
    extra_allowed: Mapping[str, str] | None = None,
    path_override: str | None = None,
    exclude_path_dir: Path | None = None,
) -> Iterator[IsolatedChildEnv]:
    """Create and clean up an isolated temporary environment directory for one child run."""
    temp_root = Path(tempfile.mkdtemp(prefix="ai-growth-os-child-"))
    if os.name != "nt":
        try:
            os.chmod(temp_root, 0o700)
        except OSError:
            pass
    try:
        isolated = build_child_environment(
            temp_root,
            parent_env=parent_env,
            extra_allowed=extra_allowed,
            path_override=path_override,
            exclude_path_dir=exclude_path_dir,
        )
        yield isolated
    finally:
        _safe_remove_tree(temp_root)


def sanitize_control_chars(text: str) -> str:
    """Strip ANSI escape sequences and non-printable control characters except newline/tab."""
    cleaned = _ANSI_RE.sub("", text)
    return "".join(ch for ch in cleaned if ch in ("\n", "\t") or ord(ch) >= 0x20)


def redact_text(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Scrub known canary/secret values and common token formats from logs or output."""
    redacted = text[:_MAX_REDACT_INPUT_BYTES]
    for secret in extra_secrets:
        if isinstance(secret, str) and len(secret) >= 4:
            redacted = redacted.replace(secret, "[REDACTED]")
    for pattern in _SECRET_VALUE_PATTERNS:
        if pattern.pattern.startswith("://"):
            redacted = pattern.sub("://[REDACTED]@", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def truncate_text(text: str, max_bytes: int = 16_384) -> str:
    """Bound captured output size safely on a UTF-8 boundary."""
    if max_bytes <= 0:
        return ""
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return text
    marker = "\n...[truncated]..."
    marker_bytes = marker.encode("utf-8")
    if max_bytes <= len(marker_bytes):
        return marker[:max_bytes]
    kept = encoded[: max_bytes - len(marker_bytes)].decode("utf-8", errors="ignore")
    return kept + marker
