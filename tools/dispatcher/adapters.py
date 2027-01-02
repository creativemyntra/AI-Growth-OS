"""Pluggable, strictly allowlisted CLI adapters for Codex, Claude Code, and Antigravity."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping, Protocol


REQUIRED_SANDBOX_MODE = "workspace-write"
_MODEL_VALUE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/:]{0,63}$")


class RunnerPolicyError(ValueError):
    """Raised when a requested agent adapter or launch configuration violates policy."""


class AgentAdapter(Protocol):
    """Uniform non-interactive command-construction contract for coding-agent CLIs."""

    @property
    def name(self) -> str:
        ...

    @property
    def default_executable(self) -> str:
        ...

    @property
    def cli_sandbox_enforced(self) -> bool:
        ...

    def validate_extra_args(self, extra_args: tuple[str, ...]) -> None:
        ...

    def build_command(
        self,
        executable: str,
        workspace_path: Path,
        extra_args: tuple[str, ...] = (),
    ) -> list[str]:
        ...


def validate_executable_path(executable: str, *, workspace_path: Path | None = None) -> None:
    """Reject empty, control-char, relative-slash, or inside-workspace executables."""
    if (
        not isinstance(executable, str)
        or not executable
        or any(ch in executable for ch in ("\x00", "\n", "\r"))
    ):
        raise RunnerPolicyError("executable must be a non-empty single-line string")
    exe_candidate = Path(executable)
    has_sep = os.sep in executable or (bool(os.altsep) and os.altsep in executable)
    if has_sep and not exe_candidate.is_absolute():
        raise RunnerPolicyError("relative executable paths containing separators are not allowed")
    if workspace_path is not None and exe_candidate.is_absolute():
        resolved_exe = os.path.normcase(os.path.realpath(exe_candidate))
        resolved_ws = os.path.normcase(os.path.realpath(workspace_path))
        try:
            common = os.path.commonpath([resolved_ws, resolved_exe])
        except ValueError:
            common = ""
        if common == resolved_ws:
            raise RunnerPolicyError("executable must not reside inside the task workspace")


def validate_allowed_extra_args(
    extra_args: tuple[str, ...],
    *,
    standalone_flags: frozenset[str],
    value_flags: Mapping[str, re.Pattern[str]],
    adapter_name: str,
) -> None:
    """Strict allowlist validation: rejects unknown flags, attached short flags, and positionals."""
    index = 0
    while index < len(extra_args):
        arg = extra_args[index]
        if not isinstance(arg, str) or not arg or "\x00" in arg or "\n" in arg or "\r" in arg:
            raise RunnerPolicyError("extra_args entries must be non-empty single-line strings")
        if arg in standalone_flags:
            index += 1
            continue
        if "=" in arg:
            flag, value = arg.split("=", 1)
            pattern = value_flags.get(flag)
            if pattern is None or not pattern.fullmatch(value):
                raise RunnerPolicyError(f"disallowed {adapter_name} launch flag or value: {arg}")
            index += 1
            continue
        pattern = value_flags.get(arg)
        if pattern is not None:
            if index + 1 >= len(extra_args):
                raise RunnerPolicyError(f"missing value for allowed {adapter_name} flag: {arg}")
            value = extra_args[index + 1]
            if not isinstance(value, str) or not pattern.fullmatch(value):
                raise RunnerPolicyError(f"disallowed value for {adapter_name} flag {arg}: {value!r}")
            index += 2
            continue
        raise RunnerPolicyError(f"disallowed {adapter_name} launch argument: {arg}")


@dataclass(frozen=True)
class CodexAdapter:
    """OpenAI Codex CLI adapter pinned to `exec --sandbox workspace-write --cd <ws> -`."""

    name: str = "codex"
    default_executable: str = "codex"
    cli_sandbox_enforced: bool = True

    _STANDALONE_FLAGS: frozenset[str] = frozenset({"--json", "--quiet"})
    _VALUE_FLAGS: Mapping[str, re.Pattern[str]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "_VALUE_FLAGS",
            MappingProxyType(
                {
                    "--model": _MODEL_VALUE_RE,
                    "--color": re.compile(r"^(?:always|never|auto)$"),
                }
            ),
        )

    def validate_extra_args(self, extra_args: tuple[str, ...]) -> None:
        validate_allowed_extra_args(
            extra_args,
            standalone_flags=self._STANDALONE_FLAGS,
            value_flags=self._VALUE_FLAGS,
            adapter_name=self.name,
        )

    def build_command(
        self,
        executable: str,
        workspace_path: Path,
        extra_args: tuple[str, ...] = (),
    ) -> list[str]:
        validate_executable_path(executable, workspace_path=workspace_path)
        self.validate_extra_args(extra_args)
        return [
            executable,
            "exec",
            "--sandbox",
            REQUIRED_SANDBOX_MODE,
            "--cd",
            str(workspace_path),
            *extra_args,
            "-",
        ]


@dataclass(frozen=True)
class ClaudeCodeAdapter:
    """Claude Code CLI adapter using non-interactive stdin print mode (`-p`).

    Exact live headless permission flags must be verified against an installed
    `claude` binary before unattended execution; bypass/permission-skip flags
    (`--dangerously-skip-permissions`, `--permission-mode`, `--add-dir`, etc.)
    are strictly rejected by the allowlist.
    """

    name: str = "claude"
    default_executable: str = "claude"
    cli_sandbox_enforced: bool = False

    _STANDALONE_FLAGS: frozenset[str] = frozenset({"--verbose"})
    _VALUE_FLAGS: Mapping[str, re.Pattern[str]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "_VALUE_FLAGS",
            MappingProxyType(
                {
                    "--model": _MODEL_VALUE_RE,
                    "--output-format": re.compile(r"^(?:text|json|stream-json)$"),
                }
            ),
        )

    def validate_extra_args(self, extra_args: tuple[str, ...]) -> None:
        validate_allowed_extra_args(
            extra_args,
            standalone_flags=self._STANDALONE_FLAGS,
            value_flags=self._VALUE_FLAGS,
            adapter_name=self.name,
        )

    def build_command(
        self,
        executable: str,
        workspace_path: Path,
        extra_args: tuple[str, ...] = (),
    ) -> list[str]:
        validate_executable_path(executable, workspace_path=workspace_path)
        self.validate_extra_args(extra_args)
        return [
            executable,
            "-p",
            *extra_args,
        ]


@dataclass(frozen=True)
class AntigravityAdapter:
    """Antigravity CLI adapter targeting `agy --non-interactive` with stdin prompt delivery.

    Exact live headless CLI flags must be verified against an installed `agy`
    binary before unattended execution. When `agy` is absent, the runner fails
    closed with `launch_error` / `unavailable` without falling back to a shell
    or another agent.
    """

    name: str = "antigravity"
    default_executable: str = "agy"
    cli_sandbox_enforced: bool = False

    _STANDALONE_FLAGS: frozenset[str] = frozenset()
    _VALUE_FLAGS: Mapping[str, re.Pattern[str]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "_VALUE_FLAGS",
            MappingProxyType(
                {
                    "--model": _MODEL_VALUE_RE,
                    "--output-format": re.compile(r"^(?:text|json)$"),
                }
            ),
        )

    def validate_extra_args(self, extra_args: tuple[str, ...]) -> None:
        validate_allowed_extra_args(
            extra_args,
            standalone_flags=self._STANDALONE_FLAGS,
            value_flags=self._VALUE_FLAGS,
            adapter_name=self.name,
        )

    def build_command(
        self,
        executable: str,
        workspace_path: Path,
        extra_args: tuple[str, ...] = (),
    ) -> list[str]:
        validate_executable_path(executable, workspace_path=workspace_path)
        self.validate_extra_args(extra_args)
        return [
            executable,
            "--non-interactive",
            *extra_args,
        ]


_ADAPTERS: Mapping[str, AgentAdapter] = {
    "codex": CodexAdapter(),
    "claude": ClaudeCodeAdapter(),
    "antigravity": AntigravityAdapter(),
}


def list_agent_adapters() -> tuple[str, ...]:
    """Return supported adapter names in deterministic order."""
    return tuple(sorted(_ADAPTERS))


def get_agent_adapter(name: str) -> AgentAdapter:
    """Resolve an explicitly allowlisted agent adapter; fail closed on unknown names."""
    if not isinstance(name, str) or name not in _ADAPTERS:
        raise RunnerPolicyError(
            f"unsupported agent adapter: {name!r}; allowed: {', '.join(list_agent_adapters())}"
        )
    return _ADAPTERS[name]
