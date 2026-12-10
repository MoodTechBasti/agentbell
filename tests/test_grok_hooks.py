"""Grok 1.0.100 fixtures: embedded 10-hooks.md and isolated `grok inspect`.

The host uses matcher groups, seconds (10 here), no async; its payload uses
sessionId/cwd/reason and it injects both GROK_* hook environment variables.
Windows detects a shell and inserts & for a quoted executable in PowerShell.
All payloads below are synthetic, with no captured user content.
"""
import json
import os
import unittest
from unittest.mock import patch

import agentbell as an
from test_cursor_hooks import _CursorCase


class TestGrokHooks(_CursorCase):
    def write_json(self, path, value):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(value, fh)

    def read_json(self, path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_native_schema_idempotency_detection_and_empty_removal(self):
        path = an.grok_hooks_path()
        self.assertEqual(path, os.path.join(self.home, ".grok", "hooks", "agentbell.json"))
        self.assertTrue(an.install_hooks("grok")["changed"])
        self.assertIn("grok", an.find_agents())
        data = self.read_json(path)
        self.assertEqual(set(data["hooks"]), {"UserPromptSubmit", "Stop", "StopFailure", "Notification"})
        self.assertEqual(data["hooks"]["Notification"][0]["matcher"], "permission_prompt")
        for event, _group, entry in an._iter_json_hooks(data["hooks"]):
            self.assertEqual(set(entry), {"type", "command", "timeout"})
            self.assertEqual(entry["timeout"], 10)
            self.assertEqual(entry["type"], "command")
            self.assertIn("--agent grok", entry["command"])
        self.assertFalse(an.install_hooks("grok")["changed"])
        self.assertTrue(an.install_hooks("grok", add=False)["changed"])
        self.assertFalse(os.path.exists(path))
        self.assertFalse(an.install_hooks("grok", add=False)["changed"])

    def test_grok_home_override_and_registry_order(self):
        with patch.dict(os.environ, {"GROK_HOME": os.path.join(self.tmp, "other")}):
            self.assertEqual(an.grok_hooks_path(), os.path.join(self.tmp, "other", "hooks", "agentbell.json"))
        self.assertEqual(an.AGENT_LABELS["grok"], "Grok CLI")
        self.assertEqual(len(an._grok_imported_hook_paths(self.project)), 6)
        with patch.object(an.os, "getcwd", return_value=self.project):
            self.assertEqual(an._grok_imported_hook_paths(None),
                             an._grok_imported_hook_paths(self.project))
        for agent in ("claude", "cursor"):
            self.assertLess(an.AGENTS.index(agent), an.AGENTS.index("grok"))

    def test_preserves_foreign_content_duration_and_mode(self):
        path = an.grok_hooks_path()
        hooks = an.grok_event_hooks()
        hooks["Stop"][0]["hooks"][0]["command"] = hooks["Stop"][0]["hooks"][0]["command"].replace("--min-duration 60", "--min-duration 240")
        foreign = {"matcher": "custom", "hooks": [{"type": "command", "command": "echo keep"}]}
        hooks["Notification"].append(foreign)
        self.write_json(path, {"hooks": hooks, "user_note": "keep"})
        if os.name != "nt":
            os.chmod(path, 0o600)
        an.install_hooks("grok")
        self.assertIn("--min-duration 240", self.read_json(path)["hooks"]["Stop"][0]["hooks"][0]["command"])
        self.assertTrue(an.install_hooks("grok", add=False)["changed"])
        self.assertEqual(self.read_json(path), {"hooks": {"Notification": [foreign]}, "user_note": "keep"})
        if os.name != "nt":
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_wrapper_is_kept_without_second_hook(self):
        path = an.grok_hooks_path()
        self.write_json(path, {"hooks": {"Stop": [{"hooks": [{"command": "echo custom; agentbell hook run_completed --agent grok"}]}]}})
        before = self.read_json(path)
        self.assertFalse(an.install_hooks("grok")["changed"])
        self.assertFalse(an.install_hooks("grok", add=False)["changed"])
        self.assertEqual(self.read_json(path), before)
        status = {a: s for a, s, _, _ in an.hooks_status()}
        self.assertEqual(status["grok"], "user wrapper")

    def test_stale_imports_refused_and_current_imports_allowed(self):
        old = os.path.join(self.tmp, "old", "agentbell")
        os.makedirs(os.path.dirname(old))
        with open(old, "w", encoding="utf-8") as fh:
            fh.write('VERSION = "1.8.0"\ndef cmd_hook(args): pass\n')
        for agent, path in an._grok_imported_hook_paths(self.project):
            with self.subTest(agent=agent, path=path):
                hook = {"command": an._windows_command_line([old], "cmd") + " hook run_completed --agent " + agent}
                self.write_json(path, {"hooks": {"Stop": [{"hooks": [hook]}]}})
                self.assertIn(path, an._grok_imported_hook_conflicts(self.project))
                result = an.install_hooks("grok", project=self.project)
                self.assertTrue(result["refused"])
                self.assertFalse(os.path.exists(an.grok_hooks_path()))
                code, _out, _err = self._run_cli(["hooks", "install", "grok"])
                self.assertEqual(code, 1)
                hook["command"] = an._hook_command("run_completed", agent)
                self.write_json(path, {"hooks": {"Stop": [{"hooks": [hook]}]}})
                self.assertNotIn(path, an._grok_imported_hook_conflicts(self.project))
                os.unlink(path)
        self.assertTrue(an.install_hooks("grok", project=self.project)["changed"])

    def test_flat_cursor_and_ancestor_imports_are_checked(self):
        os.mkdir(os.path.join(self.project, ".git"))
        nested = os.path.join(self.project, "pkg")
        os.mkdir(nested)
        path = os.path.join(self.project, ".cursor", "hooks.json")
        command = "agentbell hook run_completed --agent cursor --force"
        self.write_json(path, {"version": 1, "hooks": {"stop": [{"command": command}]}})
        self.assertIn(path, an._grok_imported_hook_conflicts(nested))

    def test_doctor_warns_without_writing(self):
        os.makedirs(an.grok_home_dir(), exist_ok=True)
        path = an.claude_settings_path()
        self.write_json(path, {"hooks": {"Stop": [{"hooks": [{"command": "agentbell hook run_completed --agent claude --force"}]}]}})
        before = self.read_json(path)
        checks = an.doctor_checks(an.Config())
        self.assertTrue(any(c["name"] == "grok hooks" for c in checks), checks)
        self.assertEqual(self.read_json(path), before)
        self.assertFalse(os.path.exists(an.grok_hooks_path()))

    def test_windows_quoted_executable_works_with_grok_shell_rewrite(self):
        with patch.object(an.os, "name", "nt"), patch.object(an, "agentbell_command", return_value=["C:\\Program Files\\Python\\python.exe", "C:\\Tools\\agentbell.py"]):
            command = an.grok_event_hooks()["Stop"][0]["hooks"][0]["command"]
        self.assertTrue(command.startswith('"C:/Program Files/Python/python.exe" "C:/Tools/agentbell.py"'), command)
        self.assertEqual(an._parse_our_hook_command(command), ("run_completed", "grok"))

    def invoke_hook(self, agent, event, payload, force=False):
        argv = ["hook", event, "--agent", agent]
        if force:
            argv.append("--force")
        with patch.object(an, "read_hook_payload", return_value=payload):
            code, out, err = self._run_cli(argv)
        self.assertEqual((code, out, err), (0, "", ""))

    def test_session_close_stops_clear_marker_and_never_send(self):
        for reason in ("channel_closed", "shutdown", "interrupted", "unknown"):
            with self.subTest(reason=reason):
                an.write_start_marker("grok", session_id="fixture-session")
                with patch.object(an, "run_hook") as run:
                    self.invoke_hook("grok", "run_completed", {"sessionId": "fixture-session", "cwd": self.project, "reason": reason})
                run.assert_not_called()
                self.assertIsNone(an.read_start_marker("grok", session_id="fixture-session"))

    def test_real_completion_and_manual_smoke_reach_runtime(self):
        for payload in ({"sessionId": "fixture-session", "cwd": self.project, "reason": "end_turn"}, {}, {"reason": ""}):
            with patch.object(an, "run_hook") as run:
                self.invoke_hook("grok", "run_completed", payload)
            self.assertEqual(run.call_args.args[1:3], ("run_completed", "grok"))
        with patch.object(an, "run_hook") as run:
            self.invoke_hook("grok", "run_failed", {"reason": "api_error"})
        self.assertEqual(run.call_args.args[1], "run_failed")

    def test_imported_hooks_suppress_only_with_both_host_keys_unless_forced(self):
        for agent in ("claude", "cursor"):
            for event in ("started", "run_completed", "permission_required", "run_failed"):
                with patch.dict(os.environ, {"GROK_HOOK_EVENT": "stop", "GROK_SESSION_ID": "fixture-session"}), patch.object(an, "run_hook") as run:
                    self.invoke_hook(agent, event, {})
                    run.assert_not_called()
                    self.invoke_hook(agent, event, {}, force=True)
                    run.assert_called_once()
            with patch.dict(os.environ, {"GROK_SESSION_ID": "fixture-session"}), patch.object(an, "run_hook") as run:
                self.invoke_hook(agent, "run_completed", {})
                run.assert_called_once()
        with patch.dict(os.environ, {"GROK_HOOK_EVENT": "stop", "GROK_SESSION_ID": "fixture-session"}), patch.object(an, "run_hook") as run:
            self.invoke_hook("grok", "run_completed", {"reason": "end_turn"})
            run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
