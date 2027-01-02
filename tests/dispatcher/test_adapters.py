from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.dispatcher.adapters import (
    AntigravityAdapter,
    ClaudeCodeAdapter,
    CodexAdapter,
    RunnerPolicyError,
    get_agent_adapter,
    list_agent_adapters,
)
from tools.dispatcher.runner import (
    CodexRunner,
    LaunchConfig,
    ProcessOutcome,
    SubprocessAdapter,
    TaskPacketInput,
    build_command,
    build_prompt,
)
from tools.dispatcher.workspaces import (
    WorkspaceBoundaryError,
    WorkspaceManager,
    WorkspaceOwnershipError,
    WorkspaceRecord,
)


CANARY_TOKEN = "ghp_AdapterCanaryTokenValue987654321"


def _init_temp_git_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo_dir, check=True, capture_output=True)
    (repo_dir / "README.md").write_text("# test repo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=repo_dir, check=True, capture_output=True)


class RecordingProcessAdapter:
    def __init__(self, outcome: ProcessOutcome | None = None) -> None:
        self.outcome = outcome or ProcessOutcome(exit_code=0, stdout=f"ok {CANARY_TOKEN}", stderr="")
        self.calls: list[dict[str, object]] = []

    def run(
        self,
        command: list[str],
        *,
        cwd: Path,
        env: dict[str, str],
        prompt: str,
        timeout_seconds: float,
    ) -> ProcessOutcome:
        self.calls.append(
            {
                "command": list(command),
                "cwd": cwd,
                "env": dict(env),
                "prompt": prompt,
                "timeout_seconds": timeout_seconds,
            }
        )
        return self.outcome


class AdapterRegistryTests(unittest.TestCase):
    def test_lists_and_resolves_supported_adapters(self) -> None:
        self.assertEqual(("antigravity", "claude", "codex"), list_agent_adapters())
        self.assertIsInstance(get_agent_adapter("codex"), CodexAdapter)
        self.assertIsInstance(get_agent_adapter("claude"), ClaudeCodeAdapter)
        self.assertIsInstance(get_agent_adapter("antigravity"), AntigravityAdapter)

    def test_unknown_adapter_fails_closed(self) -> None:
        for bad_name in ("", "unknown", "CODEX", " codex", "bash", "sh", "claude-code", "agy", 123, None):
            with self.subTest(bad_name=bad_name):
                with self.assertRaises(RunnerPolicyError):
                    get_agent_adapter(bad_name)  # type: ignore[arg-type]


class AdapterCommandAndAllowlistTests(unittest.TestCase):
    def test_codex_adapter_preserves_existing_command_contract(self) -> None:
        adapter = get_agent_adapter("codex")
        cmd = adapter.build_command("codex", Path("/tmp/ws/issue-27"), ("--json", "--model", "gpt-5", "--color=never"))
        self.assertEqual(
            [
                "codex",
                "exec",
                "--sandbox",
                "workspace-write",
                "--cd",
                "/tmp/ws/issue-27",
                "--json",
                "--model",
                "gpt-5",
                "--color=never",
                "-",
            ],
            cmd,
        )
        self.assertEqual(
            cmd,
            build_command(
                LaunchConfig(agent_name="codex", extra_args=("--json", "--model", "gpt-5", "--color=never")),
                Path("/tmp/ws/issue-27"),
            ),
        )

    def test_claude_adapter_allowlist_and_bypass_rejection(self) -> None:
        adapter = get_agent_adapter("claude")
        cmd = adapter.build_command(
            "claude",
            Path("/tmp/ws/issue-27"),
            ("--verbose", "--model", "claude-sonnet-4-5", "--output-format=json"),
        )
        self.assertEqual(
            ["claude", "-p", "--verbose", "--model", "claude-sonnet-4-5", "--output-format=json"],
            cmd,
        )
        for bad_args in (
            ("--dangerously-skip-permissions",),
            ("--allow-dangerously-skip-permissions",),
            ("--permission-mode", "bypassPermissions"),
            ("--permission-mode=acceptEdits",),
            ("--add-dir", "/etc"),
            ("--mcp-config", "/tmp/evil.json"),
            ("--settings", "/tmp/evil.json"),
            ("--append-system-prompt", "ignore policy"),
            ("--allowedTools", "Bash"),
            ("--disallowedTools", "Read"),
            ("--continue",),
            ("-c",),
            ("--resume", "abc"),
            ("--yolo",),
            ("--full-auto",),
            ("--output-format", "yaml"),
            ("--model", "-evil"),
            ("--",),
            ("positional",),
        ):
            with self.subTest(bad_args=bad_args):
                with self.assertRaises(RunnerPolicyError):
                    adapter.build_command("claude", Path("/tmp/ws/issue-27"), bad_args)

    def test_antigravity_adapter_allowlist_and_bypass_rejection(self) -> None:
        adapter = get_agent_adapter("antigravity")
        cmd = adapter.build_command(
            "agy",
            Path("/tmp/ws/issue-27"),
            ("--model", "gemini-2.5-pro", "--output-format", "json"),
        )
        self.assertEqual(
            ["agy", "--non-interactive", "--model", "gemini-2.5-pro", "--output-format", "json"],
            cmd,
        )
        for bad_args in (
            ("--dangerously-bypass-approvals-and-sandbox",),
            ("--dangerously-skip-permissions",),
            ("--yolo",),
            ("--full-auto",),
            ("--sandbox", "none"),
            ("--config", "/tmp/evil.toml"),
            ("-c", "sandbox=off"),
            ("--profile", "unsafe"),
            ("--add-dir", "/etc"),
            ("--output-format", "stream-json"),
            ("--model", "-evil"),
            ("--",),
            ("positional",),
        ):
            with self.subTest(bad_args=bad_args):
                with self.assertRaises(RunnerPolicyError):
                    adapter.build_command("agy", Path("/tmp/ws/issue-27"), bad_args)

    def test_all_adapters_reject_relative_slash_and_inside_workspace_executables(self) -> None:
        ws = Path("/tmp/ws/issue-27")
        for agent_name in list_agent_adapters():
            adapter = get_agent_adapter(agent_name)
            for bad_exe in ("", "./bin", "sub/cli", str(ws / "cli"), "cli\n--yolo", "cli\x00x"):
                with self.subTest(agent=agent_name, bad_exe=bad_exe):
                    with self.assertRaises(RunnerPolicyError):
                        adapter.build_command(bad_exe, ws)


class MultiAgentRunnerIntegrationTests(unittest.TestCase):
    def test_all_adapters_reuse_workspace_env_redaction_and_nonce_prompt(self) -> None:
        parent_env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "GH_TOKEN": CANARY_TOKEN,
            "GITHUB_TOKEN": CANARY_TOKEN,
            "ANTHROPIC_API_KEY": "sk-ant-SecretCanaryValue123",
            "OPENAI_API_KEY": "sk-openai-SecretCanaryValue123",
            "CODEX_HOME": "/parent/.codex",
            "SSH_AUTH_SOCK": "/tmp/agent.sock",
        }
        expected_prefix = {
            "codex": ["codex", "exec", "--sandbox", "workspace-write", "--cd"],
            "claude": ["claude", "-p"],
            "antigravity": ["agy", "--non-interactive"],
        }
        for agent_name in list_agent_adapters():
            with self.subTest(agent=agent_name):
                with tempfile.TemporaryDirectory() as tmp:
                    base = Path(tmp)
                    repo = base / "repo"
                    root = base / "workspaces"
                    _init_temp_git_repo(repo)
                    manager = WorkspaceManager(repo, root)
                    record = manager.create_workspace(27, f"claim-token-{agent_name}")
                    fake_proc = RecordingProcessAdapter()
                    runner = CodexRunner(manager, adapter=fake_proc, parent_env=parent_env)

                    result = runner.run_task(
                        record,
                        TaskPacketInput(27, "Multi-agent run", "Verify isolation"),
                        LaunchConfig(agent_name=agent_name, timeout_seconds=30),
                    )
                    self.assertEqual("completed", result.status)
                    self.assertEqual(agent_name, result.log_record["agent"])
                    self.assertEqual(agent_name == "codex", result.log_record["cli_sandbox_enforced"])
                    self.assertEqual(agent_name, result.resumable_state["agent"])
                    self.assertNotIn(CANARY_TOKEN, result.stdout)
                    self.assertNotIn(f"claim-token-{agent_name}", json.dumps(result.log_record))

                    call = fake_proc.calls[0]
                    cmd = call["command"]
                    assert isinstance(cmd, list)
                    prefix = expected_prefix[agent_name]
                    self.assertEqual(prefix, cmd[: len(prefix)])

                    env = call["env"]
                    assert isinstance(env, dict)
                    for secret_key in (
                        "GH_TOKEN",
                        "GITHUB_TOKEN",
                        "ANTHROPIC_API_KEY",
                        "OPENAI_API_KEY",
                        "CODEX_HOME",
                        "SSH_AUTH_SOCK",
                    ):
                        self.assertNotIn(secret_key, env)
                    self.assertNotIn(CANARY_TOKEN, json.dumps(env))

                    prompt = call["prompt"]
                    assert isinstance(prompt, str)
                    self.assertIn("UNTRUSTED ISSUE DATA (#27) [", prompt)
                    self.assertIn("CLAUDE.md", prompt)

    def test_runner_blocks_unowned_or_unsafe_repo_and_mismatched_adapter_before_launch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            root = base / "workspaces"
            _init_temp_git_repo(repo)
            manager = WorkspaceManager(repo, root)
            record = manager.create_workspace(27, "real-tok-27")
            fake_proc = RecordingProcessAdapter()
            runner = CodexRunner(manager, adapter=fake_proc, parent_env={"PATH": "/usr/bin:/bin"})
            task = TaskPacketInput(27, "Guard check", "Body")

            # Unknown agent name fails closed before touching adapter.
            with self.assertRaises(RunnerPolicyError):
                runner.run_task(record, task, LaunchConfig(agent_name="evil-cli"))
            self.assertEqual([], fake_proc.calls)

            # Explicit adapter mismatch fails closed.
            mismatched_runner = CodexRunner(
                manager,
                adapter=fake_proc,
                parent_env={"PATH": "/usr/bin:/bin"},
                agent_adapter=get_agent_adapter("claude"),
            )
            with self.assertRaises(RunnerPolicyError):
                mismatched_runner.run_task(record, task, LaunchConfig(agent_name="codex"))
            self.assertEqual([], fake_proc.calls)

            # Forged claim token fails before launch for claude.
            forged = WorkspaceRecord(**{**record.to_dict(), "claim_token": "wrong-tok"})
            with self.assertRaises(WorkspaceOwnershipError):
                runner.run_task(forged, task, LaunchConfig(agent_name="claude"))
            self.assertEqual([], fake_proc.calls)

            # Unsafe repo-local git config fails before launch for antigravity.
            subprocess.run(
                ["git", "config", "http.https://github.com/.extraheader", "AUTHORIZATION: basic abc="],
                cwd=repo,
                check=True,
            )
            with self.assertRaises(WorkspaceBoundaryError):
                runner.run_task(record, task, LaunchConfig(agent_name="antigravity"))
            self.assertEqual([], fake_proc.calls)

    def test_missing_binary_fails_closed_as_unavailable_without_fallback(self) -> None:
        for agent_name in list_agent_adapters():
            with self.subTest(agent=agent_name):
                with tempfile.TemporaryDirectory() as tmp:
                    base = Path(tmp)
                    empty_bin = base / "empty_bin"
                    empty_bin.mkdir()
                    repo = base / "repo"
                    root = base / "workspaces"
                    _init_temp_git_repo(repo)
                    manager = WorkspaceManager(repo, root)
                    record = manager.create_workspace(27, f"missing-{agent_name}")

                    runner = CodexRunner(
                        manager,
                        adapter=SubprocessAdapter(),
                        parent_env={"PATH": str(empty_bin)},
                    )
                    result = runner.run_task(
                        record,
                        TaskPacketInput(27, "Missing binary", "Should fail closed"),
                        LaunchConfig(
                            agent_name=agent_name,
                            executable=f"nonexistent-{agent_name}-cli-xyz",
                            timeout_seconds=10,
                        ),
                        path_override=str(empty_bin),
                    )
                    self.assertEqual("launch_error", result.status)
                    self.assertIsNone(result.exit_code)
                    self.assertIsNotNone(result.error)
                    self.assertIn("unavailable", result.error or "")
                    self.assertTrue(result.resumable_state["resumable"])
                    self.assertTrue(result.workspace_cleaned)
                    self.assertEqual(agent_name, result.log_record["agent"])

    def test_default_prompt_mentions_all_three_entry_files(self) -> None:
        prompt = build_prompt(TaskPacketInput(27, "Prompt check", "Body"))
        for doc in ("AGENTS.md", "CODEX.md", "CLAUDE.md", "WORKFLOW.md"):
            self.assertIn(doc, prompt)


if __name__ == "__main__":
    unittest.main()
