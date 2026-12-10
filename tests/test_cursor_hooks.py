"""PR 2 (1.9.0 series): Cursor ~/.cursor/hooks.json integration, bounded
multi-chunk stdin JSON reader, turn correlation, Claude-import guard,
agent binary detection, and safe legacy .cursor/rules/agentbell.mdc cleanup.

Run with: python3 -m unittest discover -s tests -p test_cursor_hooks.py -v
"""

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agentbell as an  # noqa: E402
import test_agentbell as base  # noqa: E402


class _CursorCase(unittest.TestCase):
    """Isolated HOME, state/config dir, cwd, and stand-in launcher."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ab-cursor-test-")
        self.home = os.path.join(self.tmp, "home")
        self.project = os.path.join(self.tmp, "repo")
        self.state = os.path.join(self.tmp, "state")
        os.makedirs(self.home)
        os.makedirs(self.project)
        os.makedirs(self.state)
        self.old_home = base._set_home(self.home)
        self.old_argv0 = sys.argv[0]
        self.launcher = base._fake_launcher(self.tmp)
        sys.argv[0] = self.launcher
        self.old_cwd = os.getcwd()
        os.chdir(self.project)
        self.env_patch = unittest.mock.patch.dict(os.environ, {
            an.STATE_DIR_ENV: self.state,
            an.CONFIG_FILE_ENV: os.path.join(self.tmp, "config.json"),
            "GROK_HOME": os.path.join(self.home, ".grok"),
        })
        self.env_patch.start()
        for key in ("CURSOR_VERSION", "CURSOR_PROJECT_DIR",
                    "GROK_HOOK_EVENT", "GROK_SESSION_ID"):
            os.environ.pop(key, None)
        self.which_patch = unittest.mock.patch.object(an.shutil, "which", lambda _prog: None)
        self.which_patch.start()

    def tearDown(self):
        self.which_patch.stop()
        self.env_patch.stop()
        os.chdir(self.old_cwd)
        sys.argv[0] = self.old_argv0
        base._restore_home(self.old_home)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run_cli(self, argv):
        parser = an.build_parser()
        args = parser.parse_args(argv)
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = args.func(args)
                if isinstance(rc, int):
                    code = rc
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, out.getvalue(), err.getvalue()


class TestCursorHooksConfig(_CursorCase):
    def test_install_idempotency_and_empty_uninstall_preserves_valid_hooks_object(self):
        result = an.install_hooks("cursor", project=self.project)
        self.assertTrue(result["changed"])
        path = an.cursor_hooks_path()
        self.assertEqual(result["path"], path)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["version"], 1)
        self.assertEqual(set(data["hooks"]), {"beforeSubmitPrompt", "stop"})
        for step in ("beforeSubmitPrompt", "stop"):
            entries = data["hooks"][step]
            self.assertEqual(len(entries), 1)
            entry = entries[0]
            self.assertEqual(entry["type"], "command")
            self.assertEqual(entry["timeout"], 10)
            self.assertNotIn("async", entry)
            self.assertNotIn("hooks", entry)
        self.assertIn("hook started --agent cursor --silent",
                      data["hooks"]["beforeSubmitPrompt"][0]["command"])
        self.assertIn(f"hook run_completed --agent cursor --min-duration {an.HOOK_MIN_DURATION}",
                      data["hooks"]["stop"][0]["command"])

        status = dict((a, s) for a, s, _, _ in an.hooks_status(project=self.project))
        self.assertEqual(status["cursor"], "installed")
        self.assertFalse(an.install_hooks("cursor", project=self.project)["changed"])

        removed = an.install_hooks("cursor", project=self.project, add=False)
        self.assertTrue(removed["changed"])
        with open(path, encoding="utf-8") as fh:
            after = json.load(fh)
        # validators/hooksConfig.js requires both version >= 1 and hooks as an object
        self.assertEqual(after, {"version": 1, "hooks": {}})
        status = dict((a, s) for a, s, _, _ in an.hooks_status(project=self.project))
        self.assertEqual(status["cursor"], "not installed")
        self.assertFalse(an.install_hooks("cursor", project=self.project, add=False)["changed"])

    def test_preserves_foreign_hooks_tuned_min_duration_and_file_mode(self):
        path = an.cursor_hooks_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        old_bin = os.path.join(self.tmp, "gone", "agentbell")
        initial = {
            "version": 1,
            "hooks": {
                "beforeShellExecution": [{"type": "command", "command": "/usr/local/bin/audit.sh"}],
                "beforeSubmitPrompt": [
                    {"type": "command", "timeout": 10,
                     "command": f"{old_bin} hook started --agent cursor --silent"},
                ],
                "stop": [
                    {"type": "command", "command": "/usr/local/bin/my-stop.sh"},
                    {"type": "command", "matcher": "CustomOnly",
                     "command": f"{old_bin} hook run_completed --agent cursor"},
                    {"type": "command", "timeout": 10,
                     "command": f"{old_bin} hook run_completed --agent cursor --min-duration 240"},
                ],
            },
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(initial, fh)
        if os.name != "nt":
            os.chmod(path, 0o600)

        result = an.install_hooks("cursor", project=self.project)
        self.assertTrue(result["changed"])
        if os.name != "nt":
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path, encoding="utf-8") as fh:
            updated = json.load(fh)
        self.assertEqual(updated["hooks"]["beforeShellExecution"],
                         [{"type": "command", "command": "/usr/local/bin/audit.sh"}])
        stop_cmds = [e["command"] for e in updated["hooks"]["stop"]]
        self.assertIn("/usr/local/bin/my-stop.sh", stop_cmds)
        self.assertIn(f"{old_bin} hook run_completed --agent cursor", stop_cmds)
        prefix = an._hook_prefix("cursor")
        self.assertTrue(any("--min-duration 240" in c and prefix in c for c in stop_cmds),
                        stop_cmds)

        uninstalled = an.install_hooks("cursor", project=self.project, add=False)
        self.assertTrue(uninstalled["changed"])
        self.assertTrue(any("left in place" in n for n in uninstalled["notes"]))
        with open(path, encoding="utf-8") as fh:
            after = json.load(fh)
        self.assertNotIn("beforeSubmitPrompt", after["hooks"])
        self.assertEqual(len(after["hooks"]["stop"]), 2)

    def test_windows_cursor_commands_use_powershell_quoting(self):
        spaced = ["C:\\Users\\Jo Do\\Python312\\python.exe", "C:\\src\\agent bell\\agentbell.py"]
        with unittest.mock.patch.object(an, "agentbell_command", lambda: spaced), \
                unittest.mock.patch.object(an.os, "name", "nt"):
            hooks = an.cursor_event_hooks()
        cmd = hooks["stop"][0]["command"]
        self.assertTrue(
            cmd.startswith("& 'C:/Users/Jo Do/Python312/python.exe' 'C:/src/agent bell/agentbell.py'"),
            cmd,
        )
        self.assertEqual(an._parse_our_hook_command(cmd), ("run_completed", "cursor"))

    def test_user_wrapper_is_reported_and_not_duplicated(self):
        path = an.cursor_hooks_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        wrapper = "sh -c 'agentbell hook run_completed --agent cursor; echo ok'"
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "hooks": {"stop": [{"command": wrapper}]}}, fh)
        status = dict((a, s) for a, s, _, _ in an.hooks_status(project=self.project))
        self.assertEqual(status["cursor"], "user wrapper")
        result = an.install_hooks("cursor", project=self.project)
        self.assertFalse(result["changed"])
        self.assertEqual(an._json_hook_commands(path), [wrapper])

        # Owned stop + additional wrapper on moved binary: owned entry updates, wrapper stays
        an.install_hooks("cursor", project=self.project, add=False)
        os.remove(path)
        an.install_hooks("cursor", project=self.project)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        data["hooks"]["stop"].append({"type": "command", "command": wrapper})
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        new_dir = os.path.join(self.tmp, "moved")
        os.makedirs(new_dir)
        sys.argv[0] = base._fake_launcher(new_dir)
        self.assertTrue(an.install_hooks("cursor", project=self.project)["changed"])
        with open(path, encoding="utf-8") as fh:
            moved = json.load(fh)
        self.assertEqual(len(moved["hooks"]["stop"]), 2)
        self.assertIn(wrapper, [e["command"] for e in moved["hooks"]["stop"]])
        moved_prefix = an._hook_prefix("cursor")
        self.assertTrue(any(moved_prefix in e["command"] for e in moved["hooks"]["stop"]))

    def test_refuses_invalid_version_or_jsonc_comments(self):
        path = an.cursor_hooks_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        for bad in ('{"version": 0, "hooks": {}}',
                    '{"version": "1", "hooks": {}}',
                    '// keep comment\n{"version": 1, "hooks": {}}'):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(bad)
            code, _out, err = self._run_cli(["hooks", "install", "cursor"])
            self.assertEqual(code, 1, bad)
            self.assertIn("not changed", err)
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), bad)


class TestBoundedStdinReader(_CursorCase):
    class _Pipe:
        def __init__(self, fd, tty=False):
            self._fd = fd
            self._tty = tty

        def fileno(self):
            return self._fd

        def isatty(self):
            return self._tty

    def test_delayed_multichunk_split_utf8_and_early_json_stop(self):
        payload = {
            "conversation_id": "conv-utf8",
            "generation_id": "gen-utf8",
            "workspace_roots": ["/proj/Übung-🎉"],
            "note": "café € 🚀 " * 200,
        }
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        # Split right inside a multi-byte UTF-8 sequence
        split_at = encoded.index("🎉".encode("utf-8")) + 2
        chunks = [encoded[:25], encoded[25:split_at], encoded[split_at:]]

        read_fd, write_fd = os.pipe()
        # Keep write_fd open after the final chunk to prove complete-JSON early stop!
        def writer():
            time.sleep(0.02)
            for part in chunks:
                os.write(write_fd, part)
                time.sleep(0.01)

        t = threading.Thread(target=writer, daemon=True)
        with unittest.mock.patch.object(an, "HOOK_STDIN_WAIT_SECONDS", 2.0):
            started = time.monotonic()
            t.start()
            try:
                raw = an._read_ready_text(self._Pipe(read_fd), wait=2.0)
                parsed = an.read_hook_payload(raw=raw)
                elapsed = time.monotonic() - started
            finally:
                t.join(timeout=1.0)
                os.close(write_fd)
                os.close(read_fd)
        self.assertEqual(parsed["conversation_id"], "conv-utf8")
        self.assertEqual(parsed["workspace_roots"], ["/proj/Übung-🎉"])
        self.assertEqual(parsed["note"], payload["note"])
        self.assertLess(elapsed, 1.0)

    def test_tty_returns_immediately_and_64kib_cap_bounds_oversized_input(self):
        read_fd, write_fd = os.pipe()
        try:
            started = time.monotonic()
            self.assertEqual(an._read_ready_text(self._Pipe(read_fd, tty=True)), "")
            self.assertLess(time.monotonic() - started, 0.03)
        finally:
            os.close(read_fd)
            os.close(write_fd)

        big_read, big_write = os.pipe()
        oversized = (b'{"prompt":"' + (b"x" * 90000) + b'"}')

        def pump():
            view = memoryview(oversized)
            off = 0
            while off < len(view):
                try:
                    n = os.write(big_write, view[off:off + 8192])
                except BrokenPipeError:
                    break
                off += n
            with contextlib.suppress(OSError):
                os.close(big_write)

        t = threading.Thread(target=pump, daemon=True)
        t.start()
        try:
            raw = an._read_ready_text(self._Pipe(big_read))
            self.assertEqual(len(raw.encode("utf-8")), an.HOOK_STDIN_MAX_BYTES)
            self.assertEqual(an.read_hook_payload(raw=raw), {})
        finally:
            os.close(big_read)
            t.join(timeout=1.0)


class TestCursorRuntimeAndTurnCorrelation(_CursorCase):
    def setUp(self):
        super().setUp()
        self.ntfy = base.MockNtfy()
        self.cfg = base.make_config(self.ntfy.url, topic="cursortesttopic123456")
        self.cfg.path = os.environ[an.CONFIG_FILE_ENV]
        self.cfg.save()
        self.dedupe_patch = unittest.mock.patch.object(an, "HOOK_DEDUPE_WINDOW_SECONDS", 5.0)
        self.dedupe_patch.start()

    def tearDown(self):
        self.dedupe_patch.stop()
        self.ntfy.stop()
        super().tearDown()

    def _fire_cursor_hook(self, argv, payload, cwd=None, env=None):
        prev_cwd = os.getcwd()
        if cwd is not None:
            os.makedirs(cwd, exist_ok=True)
            os.chdir(cwd)
        try:
            with unittest.mock.patch.object(an, "read_hook_payload", return_value=payload), \
                    unittest.mock.patch.dict(os.environ, env or {}):
                code, _out, _err = self._run_cli(["hook"] + argv)
            self.assertEqual(code, 0)
        finally:
            os.chdir(prev_cwd)

    def _posts(self):
        return list(self.ntfy.posts.get("cursortesttopic123456", []))

    def test_workspace_cwd_resolution_and_stop_statuses(self):
        cursor_dir = os.path.join(self.home, ".cursor")
        workspace = os.path.join(self.tmp, "real-workspace")
        os.makedirs(workspace)

        # 1. aborted: consumes start marker, sends zero notifications
        start_aborted = {
            "conversation_id": "conv-abort", "generation_id": "gen-abort",
            "hook_event_name": "beforeSubmitPrompt", "workspace_roots": [workspace],
        }
        self._fire_cursor_hook(["started", "--agent", "cursor", "--silent"],
                               start_aborted, cwd=cursor_dir)
        self._fire_cursor_hook(["run_completed", "--agent", "cursor", "--min-duration", "60"],
                               dict(start_aborted, hook_event_name="stop", status="aborted"),
                               cwd=cursor_dir)
        self.assertEqual(len(self._posts()), 0)

        # 2. error: routes to run_failed and ignores --min-duration even on a 1s turn
        start_err = {
            "conversation_id": "conv-err", "generation_id": "gen-err",
            "hook_event_name": "beforeSubmitPrompt",
        }
        env = {"CURSOR_PROJECT_DIR": workspace}
        self._fire_cursor_hook(["started", "--agent", "cursor", "--silent"],
                               start_err, cwd=cursor_dir, env=env)
        self._fire_cursor_hook(["run_completed", "--agent", "cursor", "--min-duration", "60"],
                               dict(start_err, hook_event_name="stop", status="error"),
                               cwd=cursor_dir, env=env)
        self.assertEqual(len(self._posts()), 1)
        self.assertIn("Cursor run_failed", self._posts()[0]["body"])
        self.assertIn(workspace, self._posts()[0]["body"])
        self.assertNotIn(cursor_dir, self._posts()[0]["body"])

        # 3. unknown status: safe fallback to run_completed
        self._fire_cursor_hook(
            ["run_completed", "--agent", "cursor"],
            {"conversation_id": "conv-unk", "generation_id": "gen-unk",
             "status": "future_substate", "workspace_roots": [workspace]},
            cwd=cursor_dir,
        )
        self.assertEqual(len(self._posts()), 2)
        self.assertIn("Cursor run_completed", self._posts()[1]["body"])

    def test_same_turn_duplicate_stop_dedupes_across_consumed_duration_and_short_turns(self):
        workspace = os.path.join(self.tmp, "dup-workspace")
        os.makedirs(workspace)
        clock = [1_700_000_000.0]
        fake_time = unittest.mock.patch.object(an.time, "time", side_effect=lambda: clock[0])

        with fake_time:
            # Boundary short turn (59.9s < 60s) fired twice (+0.3s -> 60.2s):
            # retained marker uses original consumed_at so neither stop rings the phone!
            turn_short = {"conversation_id": "c-short", "generation_id": "g-short",
                          "workspace_roots": [workspace]}
            self._fire_cursor_hook(["started", "--agent", "cursor", "--silent"], turn_short)
            clock[0] += 59.9
            self._fire_cursor_hook(["run_completed", "--agent", "cursor", "--min-duration", "60"],
                                   dict(turn_short, status="completed"))
            clock[0] += 0.3
            self._fire_cursor_hook(["run_completed", "--agent", "cursor", "--min-duration", "60"],
                                   dict(turn_short, status="completed"))
            self.assertEqual(len(self._posts()), 0)

            # Long turn (180.9s -> 181.2s across a 1s formatted-duration boundary):
            # second stop for the same (conversation_id, generation_id) is suppressed
            turn_long = {"conversation_id": "c-long", "generation_id": "g-long",
                         "workspace_roots": [workspace]}
            self._fire_cursor_hook(["started", "--agent", "cursor", "--silent"], turn_long)
            clock[0] += 180.9
            self._fire_cursor_hook(["run_completed", "--agent", "cursor", "--min-duration", "60"],
                                   dict(turn_long, status="completed"))
            clock[0] += 0.3
            self._fire_cursor_hook(["run_completed", "--agent", "cursor", "--min-duration", "60"],
                                   dict(turn_long, status="completed"))
            self.assertEqual(len(self._posts()), 1)
            self.assertIn("in 3m", self._posts()[0]["body"])

        records = an.read_history(limit=0)
        dups = [r for r in records if r.get("event") == "hook.skipped_duplicate"]
        self.assertEqual(len(dups), 1)

    def test_parallel_chats_both_deliver_without_verify_false_alarm_while_double_wiring_warns(self):
        an.install_hooks("cursor", project=self.project)
        workspace = self.project
        chat_a = {"conversation_id": "secret-conv-A", "generation_id": "secret-gen-1",
                  "workspace_roots": [workspace], "status": "completed"}
        chat_b = {"conversation_id": "secret-conv-B", "generation_id": "secret-gen-2",
                  "workspace_roots": [workspace], "status": "completed"}
        self._fire_cursor_hook(["run_completed", "--agent", "cursor"], chat_a)
        self._fire_cursor_hook(["run_completed", "--agent", "cursor"], chat_b)
        self.assertEqual(len(self._posts()), 2)

        # Raw conversation/generation IDs never appear in history; only opaque hex scopes do
        with open(an.history_path(), encoding="utf-8") as fh:
            raw_history = fh.read()
        self.assertNotIn("secret-conv-A", raw_history)
        self.assertNotIn("secret-gen-1", raw_history)

        report = an.verify_report(self.cfg, agent="cursor")
        self.assertTrue(report["verified"])
        self.assertEqual(report["agents"][0]["duplicates"], [])

        # If a rule file ALSO fires `hook run_completed --agent cursor` with no scope,
        # verify flags the double integration!
        self._fire_cursor_hook(["run_completed", "--agent", "cursor"], {})
        report2 = an.verify_report(self.cfg, agent="cursor")
        self.assertEqual(len(report2["agents"][0]["duplicates"]), 1)


class TestCursorDetectionAndClaudeImportGuard(_CursorCase):
    def test_agent_binary_detection_excludes_grok_and_unrelated_binaries(self):
        # Empty home + no PATH binaries -> cursor not detected
        os.chdir(self.tmp)  # no ./.cursor here
        self.assertNotIn("cursor", an.find_agents())

        # Grok's ~/.grok/bin/agent -> ../downloads/grok-1.0.100-linux-x86_64 is NOT Cursor
        grok_dl = os.path.join(self.home, ".grok", "downloads")
        grok_bin_dir = os.path.join(self.home, ".grok", "bin")
        os.makedirs(grok_dl)
        os.makedirs(grok_bin_dir)
        grok_exe = os.path.join(grok_dl, "grok-1.0.100-linux-x86_64")
        with open(grok_exe, "wb") as fh:
            fh.write(b"#!/bin/sh\necho grok 1.0.100\n")
        grok_agent = os.path.join(grok_bin_dir, "agent")
        if os.name == "nt":
            shutil.copyfile(grok_exe, grok_agent)
        else:
            os.symlink("../downloads/grok-1.0.100-linux-x86_64", grok_agent)
        with unittest.mock.patch.object(
                an.shutil, "which", lambda name: grok_agent if name == "agent" else None):
            self.assertNotIn("cursor", an.find_agents())

        # Unrelated `agent` script inside a temp dir whose name contains "cursor" is NOT Cursor
        other_agent = os.path.join(self.tmp, "unrelated-agent")
        with open(other_agent, "wb") as fh:
            fh.write(b"#!/bin/sh\necho some other daemon\n")
        with unittest.mock.patch.object(
                an.shutil, "which", lambda name: other_agent if name == "agent" else None):
            self.assertNotIn("cursor", an.find_agents())

        # Real Cursor CLI `agent` wrapper script IS detected
        cursor_ver_dir = os.path.join(self.tmp, "share", "cursor-agent", "versions", "2026.12.04")
        os.makedirs(cursor_ver_dir)
        cursor_target = os.path.join(cursor_ver_dir, "cursor-agent")
        with open(cursor_target, "wb") as fh:
            fh.write(b'#!/usr/bin/env bash\nexport CURSOR_INVOKED_AS="$(basename "$0")"\n')
        with unittest.mock.patch.object(
                an.shutil, "which", lambda name: cursor_target if name == "agent" else None):
            self.assertIn("cursor", an.find_agents())

    def test_claude_import_runtime_suppression_and_stale_180_launcher_refusal(self):
        ntfy = base.MockNtfy()
        self.addCleanup(ntfy.stop)
        cfg = base.make_config(ntfy.url, topic="cursorclaudeguard12345")
        cfg.path = os.environ[an.CONFIG_FILE_ENV]
        cfg.save()

        # 1. Stale 1.8.0 launcher in ~/.claude/settings.json blocks `hooks install cursor`
        stale_dir = os.path.join(self.tmp, "old-180")
        os.makedirs(stale_dir)
        stale_bin = base._fake_launcher(stale_dir)
        os.makedirs(os.path.dirname(an.claude_settings_path()), exist_ok=True)
        with open(an.claude_settings_path(), "w", encoding="utf-8") as fh:
            json.dump({
                "hooks": {
                    "Stop": [{"hooks": [{"type": "command", "async": True,
                                         "command": f"{stale_bin} hook run_completed --agent claude"}]}],
                    "Notification": [{"matcher": "permission_prompt",
                                      "hooks": [{"type": "command", "async": True,
                                                 "command": f"{stale_bin} hook permission_required --agent claude"}]}],
                },
            }, fh)

        os.makedirs(os.path.join(self.home, ".cursor"), exist_ok=True)
        code, out, _err = self._run_cli(["hooks", "install", "cursor"])
        self.assertEqual(code, 1)
        self.assertIn("auto-imports Claude Code hooks", out)
        self.assertFalse(os.path.exists(an.cursor_hooks_path()))

        # Read-only doctor also flags the imported Claude conflict
        checks = an.doctor_checks(cfg, send=False)
        self.assertTrue(any(c["name"] == "cursor hooks" and c["status"] == an.WARN
                            for c in checks), checks)

        # Upgrading Claude hooks to current 1.9.0 unblocks Cursor install
        self.assertEqual(self._run_cli(["hooks", "install", "claude"])[0], 0)
        self.assertEqual(self._run_cli(["hooks", "install", "cursor"])[0], 0)
        self.assertTrue(os.path.exists(an.cursor_hooks_path()))

        # 2. Runtime: Cursor running imported `--agent claude` hook is suppressed (exit 0, 0 pushes)
        cursor_imported_payload = {
            "conversation_id": "c1",
            "generation_id": "g1",
            "hook_event_name": "stop",
            "cursor_version": "2026.12.04-3564be9",
            "workspace_roots": [self.project],
        }
        with unittest.mock.patch.object(an, "read_hook_payload",
                                        return_value=cursor_imported_payload), \
                unittest.mock.patch.dict(os.environ, {"CURSOR_VERSION": "2026.12.04-3564be9"}):
            self.assertEqual(self._run_cli(["hook", "run_completed", "--agent", "claude"])[0], 0)
        self.assertEqual(len(ntfy.posts.get("cursorclaudeguard12345", [])), 0)

        # 3. Runtime: Real Claude Code inside a Cursor IDE terminal (CURSOR_VERSION in env,
        # but Claude's own stdin JSON without cursor_version) STILL delivers!
        real_claude_payload = {
            "session_id": "claude-sess-1",
            "cwd": self.project,
            "hook_event_name": "Stop",
        }
        with unittest.mock.patch.object(an, "read_hook_payload",
                                        return_value=real_claude_payload), \
                unittest.mock.patch.dict(os.environ, {"CURSOR_VERSION": "2026.12.04-3564be9"}):
            self.assertEqual(self._run_cli(["hook", "run_completed", "--agent", "claude"])[0], 0)
        self.assertEqual(len(ntfy.posts.get("cursorclaudeguard12345", [])), 1)

        # 4. Empty stdin or truncated >64 KiB real Claude payload with inherited CURSOR_VERSION
        # is NOT suppressed; truncated >64 KiB Cursor payload IS suppressed.
        with unittest.mock.patch.dict(os.environ, {"CURSOR_VERSION": "2026.12.04-3564be9"}):
            self.assertFalse(an._running_under_cursor_host({}, ""))
            self.assertFalse(an._running_under_cursor_host(
                {}, '{"session_id":"s1","transcript_path":"/t","prompt":"' + ("x" * 100)))
            self.assertTrue(an._running_under_cursor_host(
                {}, '{"conversation_id":"c1","generation_id":"g1","prompt":"' + ("x" * 100)))

    def test_launcher_guard_checks_actual_venv_interpreter_and_rejects_old_standalone(self):
        venv = os.path.join(self.tmp, "fake-venv")
        bin_dir = os.path.join(venv, "bin")
        py311_sp = os.path.join(venv, "lib", "python3.11", "site-packages")
        py312_sp = os.path.join(venv, "lib", "python3.12", "site-packages")
        os.makedirs(bin_dir)
        os.makedirs(py311_sp)
        os.makedirs(py312_sp)
        py311_bin = os.path.join(bin_dir, "python3.11")
        with open(py311_bin, "wb") as fh:
            fh.write(b"#!/bin/sh\n")
        with open(os.path.join(py311_sp, "agentbell.py"), "wb") as fh:
            fh.write(b"# old 1.8.0 module\n")
        with open(os.path.join(py312_sp, "agentbell.py"), "wb") as fh:
            fh.write(b"# 1.9.0 module with _running_under_cursor_host\n")

        # Standalone old script next to guarded site-packages -> rejected
        standalone_old = os.path.join(bin_dir, "agentbell-standalone")
        with open(standalone_old, "wb") as fh:
            fh.write(b"#!/usr/bin/env python3\ndef cmd_hook(args):\n    pass\n")
        self.assertFalse(an._launcher_has_guard(standalone_old, b"_running_under_cursor_host"))

        # Console script pinned to python3.11 -> checks python3.11 (unguarded), ignores python3.12
        console_311 = os.path.join(bin_dir, "agentbell")
        with open(console_311, "wb") as fh:
            fh.write(f"#!{py311_bin}\nfrom agentbell import main\nmain()\n".encode("utf-8"))
        self.assertFalse(an._launcher_has_guard(console_311, b"_running_under_cursor_host"))

        # Once python3.11's module carries the guard, console_311 passes
        with open(os.path.join(py311_sp, "agentbell.py"), "wb") as fh:
            fh.write(b"# upgraded 1.9.0 with _running_under_cursor_host\n")
        self.assertTrue(an._launcher_has_guard(console_311, b"_running_under_cursor_host"))


class TestLegacyCursorRuleCleanup(_CursorCase):
    def _rule_path(self):
        return os.path.join(self.project, ".cursor", "rules", "agentbell.mdc")

    def test_exact_lf_and_crlf_legacy_rule_migrated_and_pruned(self):
        for label, body in (("lf", an.CURSOR_RULE.encode("utf-8")),
                            ("crlf", an.CURSOR_RULE.replace("\n", "\r\n").encode("utf-8"))):
            with self.subTest(eol=label):
                if os.path.exists(an.cursor_hooks_path()):
                    os.remove(an.cursor_hooks_path())
                rule = self._rule_path()
                os.makedirs(os.path.dirname(rule), exist_ok=True)
                with open(rule, "wb") as fh:
                    fh.write(body)
                status = dict((a, s) for a, s, _, _ in an.hooks_status(project=self.project))
                self.assertEqual(status["cursor"], "update needed")

                result = an.install_hooks("cursor", project=self.project)
                self.assertTrue(result["changed"])
                self.assertFalse(os.path.exists(rule))
                self.assertFalse(os.path.exists(os.path.join(self.project, ".cursor")))
                status = dict((a, s) for a, s, _, _ in an.hooks_status(project=self.project))
                self.assertEqual(status["cursor"], "installed")

    def test_modified_or_symlinked_legacy_rule_is_refused_and_preserved(self):
        rule = self._rule_path()
        os.makedirs(os.path.dirname(rule), exist_ok=True)
        custom = an.CURSOR_RULE + "\n- Also keep team custom rule here.\n"
        with open(rule, "w", encoding="utf-8") as fh:
            fh.write(custom)

        code, out, _err = self._run_cli(["hooks", "install", "cursor", "--project", self.project])
        self.assertEqual(code, 1)
        self.assertIn("modified or a symlink", out)
        self.assertFalse(os.path.exists(an.cursor_hooks_path()))
        with open(rule, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), custom)

        # Uninstall also refuses to delete the modified rule file
        code_un, _out_un, _err_un = self._run_cli(
            ["hooks", "uninstall", "cursor", "--project", self.project])
        self.assertEqual(code_un, 1)
        with open(rule, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), custom)

        if os.name != "nt":
            target = os.path.join(self.tmp, "outside.mdc")
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(an.CURSOR_RULE)
            os.remove(rule)
            os.symlink(target, rule)
            code_sym, _out_sym, _err_sym = self._run_cli(
                ["hooks", "install", "cursor", "--project", self.project])
            self.assertEqual(code_sym, 1)
            self.assertTrue(os.path.islink(rule))
            self.assertTrue(os.path.exists(target))

    def test_global_purge_leaves_other_project_legacy_rule_untouched(self):
        repo_a = os.path.join(self.tmp, "repo-a")
        repo_b = os.path.join(self.tmp, "repo-b")
        rule_a = os.path.join(repo_a, ".cursor", "rules", "agentbell.mdc")
        rule_b = os.path.join(repo_b, ".cursor", "rules", "agentbell.mdc")
        for path in (rule_a, rule_b):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(an.CURSOR_RULE)
        an.install_hooks("cursor", project=self.tmp)  # installs ~/.cursor/hooks.json

        os.chdir(repo_a)
        report = an.purge_report(project=repo_b)
        for entry in report["entries"]:
            if entry["kind"] == "hooks":
                entry["apply"]()
        self.assertTrue(os.path.exists(rule_a))
        self.assertFalse(os.path.exists(rule_b))
        self.assertFalse(an._file_contains_our_hook(an.cursor_hooks_path()))


if __name__ == "__main__":
    unittest.main()
