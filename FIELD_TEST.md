# Field tests and maintainer reports (v1.8.0)

## Current maintainer report — 2026-12-05

The maintainer confirmed that the manual tests had already been completed,
including all twelve supported agent integrations, and that agentbell is
currently in use with OpenCode. The earlier “not yet tested” labels had not
kept up with that testing and use.

This is a maintainer report, recorded on 2026-12-05, not a new test run on
that date. Individual test dates, agentbell and host versions, operating
systems and per-scenario logs were not supplied with this update. In
particular, ongoing OpenCode use does not identify which host generation
was used.

The dated protocols below remain the detailed historical record. Unchecked
rows in the archived regression checklist mean that a separate result was
not recorded there; they are not a current backlog of tests the maintainer
has never run. Use the procedures again when a relevant change needs
verification, rather than repeating them solely because an old box is empty.

## Recording future test runs

- Record the OS, Python version (`python3 --version` or `py --version`), agentbell version (`agentbell --version`), ntfy server, and agent/editor version before starting.
- Use a real ntfy app subscription for the configured main and `-responses` topics; automated tests do not prove phone delivery.
- Treat Telegram, MCP desktop clients, agent hooks, and network recovery as separate integration tests. Do not mark one as passed because another worked.
- For every completed row, retain the command, exit code, relevant `agentbell history --limit 10` record, and either the received phone notification or an app/editor screenshot. Redact topics, tokens, and message content before sharing evidence.

**Start here:**

```bash
pipx install agentbell     # public PyPI pip and pipx installs verified below
agentbell init            # wizard: topic, quiet hours, agent hooks, test push
agentbell doctor          # should be all OK
agentbell test            # real delivery check
```

A checkout install also works: `./install.sh` on macOS/Linux or
`py -m pip install --user .` on Windows PowerShell. Use `py -m ...` for Python
commands on Windows before its Scripts directory is on `PATH`.

If anything is ever unclear: **`agentbell doctor`** prints the problem *and* the command that fixes it.

### PyPI release preparation result (2026-09-03)

This is local artifact evidence, **not** proof that PyPI serves agentbell:

- The exact PyPI JSON endpoint returned HTTP 404 before release.
- A fresh release-tools venv built the v1.6.3 wheel and sdist; `twine check`
  passed both. Archive inspection found `agentbell.py` as the only Python
  runtime file and the `agentbell = agentbell:main` console entry point. No
  tests or `internal/` files were present.
- Fresh local-wheel installs through both `pip` and an isolated pipx 1.17.2
  environment reported `agentbell 1.6.3`; `pip show` listed no requirements.
  In the deliberately unconfigured pipx home, `agentbell doctor` completed
  its checks and returned the expected exit 1 with `agentbell init` as the
  config/topic fix.
- A Claude hook installed in that home used the absolute pipx launcher path.
  `agentbell uninstall` first listed `pipx uninstall agentbell` in its dry
  run, then `--yes` removed the package, state and owned hooks. `pipx list`
  was empty afterwards. Running the checkout's `install.sh` in the same
  isolated home selected pipx and restored a working v1.6.3 command.

### Public PyPI install result (2026-09-05)

Proof that PyPI itself serves the package, not just a local wheel:

- `pip index versions agentbell` reports a single version, `1.6.3`.
- `curl https://pypi.org/pypi/agentbell/json` returns 200 with real project
  metadata (no longer the pre-release 404 recorded above).
- A brand-new `python3 -m venv` with no other agentbell install anywhere on
  its `PATH`, then `pip install agentbell`, downloaded
  `agentbell-1.6.3-py3-none-any.whl` from PyPI and installed cleanly.
  `agentbell --version` reported `agentbell 1.6.3`; `agentbell doctor` ran
  its full check set (install, config, ntfy topic, channels, quiet hours,
  agent hooks, MCP, state dir) and correctly flagged the two
  expected pre-`init` gaps (no config, no topic) with their fix commands.

Rows 1 and 19 below are updated to reflect this. `pipx` itself was not
re-tested in this pass (sandbox has no `pipx`); the isolated-pipx result
from 2026-09-03 above still stands as pipx-specific evidence.

### Public PyPI 1.8.0 install verification (2026-10-10)

- A fresh Python 3.12.3 venv installed `agentbell==1.8.0` from public PyPI;
  `agentbell --version` reported `agentbell 1.8.0`.
- An isolated pipx environment installed `agentbell==1.8.0` from public PyPI;
  its launcher also reported `agentbell 1.8.0`.
- In separate fresh homes, `doctor` from both installs returned the expected
  exit 1 for missing setup and pointed to `agentbell init`.
- This verifies packaging and startup, not phone delivery or an OpenCode host
  session. No real notification was sent.

### Current-checkout installation result (2026-08-22)

The post-merge Linux/WSL2 installation was refreshed from `main` at commit
`b1aa21e`. `install.sh` selected its standalone-copy fallback and installed
to the user `PATH`. The checkout's `agentbell.py` and the installed executable
had the same SHA-256 digest, proving that the command on `PATH` used the exact
reviewed checkout rather than an older copy carrying the same `1.6.0` version
number.

- `agentbell hooks install aider` migrated the project block; the following
  `agentbell hooks status` reported Aider as installed with no repair banner.
- `agentbell doctor` returned all checks OK for delivery configuration, ntfy,
  parallel ntfy/Telegram channels, the Telegram answer daemon, MCP
  registrations, and the state directory. Its agent-hooks check listed all 12
  native integrations as installed; this records detected installation status,
  not manual end-to-end proof for every agent in the table below.
- `agentbell test` published the notification and read it back from the ntfy
  server successfully.
- `agentbell ask "Does this reach my phone?" --timeout 60` was answered within
  the timeout and returned `approved` through the parallel ntfy/Telegram flow.

Topic names and other credential-like values are deliberately omitted from
this retained evidence.

## Core checklist

| # | What | Command / setup | Expected |
|---|------|-----------------|----------|
| 1 | Install + init | `pipx install agentbell && agentbell init` | Fresh install reports the released version — **`pip` and isolated `pipx` both confirmed from public PyPI on 2026-10-10 (`1.8.0`);** wizard completes, config saved, test push arrives, "NEXT STEPS" block printed |
| 2 | doctor | `agentbell doctor` | All checks OK; exit 0 |
| 3 | Basic notify | `agentbell notify "hello" --priority high --tags test` | Push with title/priority/tags |
| 4 | ask via ntfy (buttons) | `agentbell ask "Deploy to prod?"` | Question + Approve/Deny on the phone; CLI exits 0/1 |
| 5 | ask free text | `agentbell ask "Which env?" --no-buttons` | Typed answer is printed by the CLI, exit 0; with `--json`, `approved` is `false` (a free-text answer is not an approval). Since 1.7.0 a typed reply is used only while this is the only open question (see row 36) |
| 6 | ask timeout | `agentbell ask "Anyone there?" --timeout 15` | Exit 2 after ~15 s, "timeout" |
| 7 | two asks in a row | run #4, answer it, immediately run #6 | The second ask does **not** inherit the first answer |
| 8 | watch | `agentbell watch -- sleep 5` / `agentbell watch -- false` | ✅ exit 0 + duration / 🔴 exit 1; exit code passed through |
| 9 | Claude Code hooks | `agentbell hooks install claude`, finish a real turn | `run_completed` push **with duration**; nothing printed into the session |
| 9b | No spam on short turns | ask Claude something trivial (< 60 s) | **No push**; `agentbell history` shows `hook.skipped_short` |
| 10 | Codex hooks | `agentbell hooks install codex`, finish a turn | `run_completed` push; check `/hooks` inside Codex if not |
| 11 | OpenCode plugin | `agentbell hooks install opencode`, finish a turn in **any** repo | `run_completed` push **with duration** (plugin is global); exactly one push per turn; a turn under 60 s stays silent (`hook.skipped_short`); a doubled `session.idle` shows up as at most one `hook.skipped_duplicate` record, never as a second buzz — **v1.6.0 result: failed** (24 same-second doubles in 415 turns, no short-turn filter; see the agent table), fixed in v1.6.1. **Re-verification 2026-09-03 (v1.6.2 plugin, OpenCode 1.18.26): passed.** Three consecutive real turns in one session: 9 s → one `hook.skipped_short`; 62 s → exactly one `hook.run_completed` delivered to ntfy + Telegram with `in 1m02s` in the text; 51 s → one `hook.skipped_short`. No second record for any turn; `verify --agent opencode --since 10m` reported `3 event(s): 1 delivered, 2 skipped (short turn)`, exit 0 |
| 12 | MCP in a desktop app | `agentbell mcp add claude-desktop chatgpt-desktop`, restart the app | The app lists `notify` / `ask_approval` and can call them |
| 13 | Telegram | `agentbell init`, `agentbell bot install-service` | Question with Telegram buttons; a press answers the ask; `bot status` healthy after closing the terminal |
| 14 | Parallel channels | with ntfy + Telegram: `agentbell ask "Deploy?"` | Both get it; first answer wins; `channel` in `--json` says which. A button press gives `approved: true`; a typed free-text answer exits 0 with `approved: false` |
| 15 | Quiet hours / defer | set quiet hours to "now", mode `defer`, send a low-prio notify | No push now; after the window / `queue flush` it arrives (up to 3 due items one by one, 4 or more → one summary) |
| 16 | Offline queue | point the server at a dead port, `agentbell notify "offline"` | Exit 0 + stderr warning; `queue list` shows it; after fixing, `queue flush` delivers |
| 17 | history | `agentbell history --limit 20` | sent / suppressed / deferred / queued / ask results all visible |
| 18 | secrets | `agentbell config show` | bot token, ntfy password, `ntfy.action_auth` and webhook token redacted, the topic shortened to its first 6 characters; `ls -l` on config.json shows `-rw-------` |
| 19 | Full purge + re-init | `agentbell uninstall`, then `--yes`, then `pipx install agentbell && agentbell init` | Dry run lists the pipx package and everything else; purge uses `pipx uninstall agentbell`, removes config/state/hooks/MCP, and keeps foreign config — pipx-specific removal still only verified in the 2026-09-03 isolated-pipx test above, not re-run here |
| 20 | Bot status | `agentbell bot status` | Shows whether the Telegram bot is configured and running |
| 21 | Change one setting | `agentbell config set ntfy.topic <long-random>` | Written + re-subscribe hint; `doctor` turns the topic WARN into OK; no wizard needed |
| 22 | Setup survives a hiccup | in `init`, paste a bot token while offline | Says "could not reach Telegram", offers to keep it — the topic entered before is **not** lost |
| 23 | Self-integration (unknown agent) | hand `agentbell integrate` output to an agent NOT in the table (e.g. GitHub Copilot CLI), let it wire itself, finish one real turn | `verify --agent <slug> --since 10m` exit 0, event shown as real (not forced); push arrived with the slug as its label — **passed 2026-08-21** with GitHub Copilot CLI 1.0.80, see Tier-1 result below |
| 24 | Double integration is detected | wire the same agent via hooks AND the Appendix A rules block on purpose, finish a turn **of at least 60 s** (a shorter turn hits `--min-duration` on the hook side, leaves only one `run_completed` record and defeats the check) | One push — the identical second one is suppressed and recorded as `hook.skipped_duplicate` (v1.6.0 delivered both); `agentbell verify` WARNs "possible double integration" either way; after removing one mechanism, a fresh window is clean (`verify --since 10m`) — **passed 2026-08-21** with GitHub Copilot CLI 1.0.80 under v1.6.0 semantics (two pushes); the default 7-day window keeps warning until the old duplicate records age out |
| 25 | Old Aider block migration | put a pre-scope agentbell block containing `--agent aider` in an `AGENTS.md` that also has user sections; run `agentbell hooks status`, `agentbell verify --json`, then `agentbell hooks install aider` | status/text verify show the bordered ACTION REQUIRED banner; JSON has `repair_notices[0].code == "aider_agents_block_outdated"`; reinstall preserves user sections and the next status says `installed` with no banner |

## Archived regression checklist — changes introduced in 1.7.0

The 2026-09 audit introduced these scenarios. The status column preserves
what was recorded at that time: `[ ]` means no individual result was
entered in this checklist. See the current maintainer report above for the
subsequent testing update. Keep these procedures for future regression
checks; record a new dated result when one is run.

| # | What | Command / setup | Expected | Status |
|---|------|-----------------|----------|--------|
| 26 | Password prompt under watch | in a terminal: `agentbell watch -- sudo -k true` | sudo asks for the password in the terminal and accepts it; push "succeeded (exit 0)" | [ ] |
| 27 | Ctrl-C under watch | `agentbell watch -- sleep 60`, press Ctrl-C once; then `agentbell watch -- sh -c 'trap "echo cleanup; exit 0" INT; sleep 60'`, Ctrl-C once | first: exit 130 and a "failed (exit 130)" push; second: `cleanup` printed once, exit 0, success push | [ ] |
| 28 | Ctrl-Z under watch | `agentbell watch -- sleep 60`, press Ctrl-Z, then `fg` | the job stops and resumes; one push when `sleep` ends | [ ] |
| 29 | Closing the terminal | `agentbell watch -- sleep 30` in a terminal window, then close the window | the command gets the hangup (a plain `sleep` ends with exit 129); the push still arrives and `agentbell history` records it | [ ] |
| 30 | `timeout` around watch (Linux) | `timeout 5 agentbell watch -- sh -c 'trap "echo term; exit 0" TERM; sleep 60 & wait'` | `term` is printed once (one SIGTERM, not two); push arrives | [ ] |
| 31 | Ctrl-C while the push hangs | on a test config whose `ntfy.server` points at a port that accepts but never answers (e.g. `nc -l 8099`): `agentbell watch -- true`, press Ctrl-C while it sends | watch exits at once with 0; stderr says the notification was queued; `agentbell queue list` shows it | [ ] |
| 32 | Stop the bot service | `systemctl --user stop agentbell-bot`, then `systemctl --user status agentbell-bot` and `agentbell bot status` | unit `inactive`, not `failed`, and not restarted; `bot status` says not running (not "stale") | [ ] |
| 33 | Kill the bot service | `systemctl --user kill agentbell-bot` (SIGTERM); start it again; then `systemctl --user kill -s KILL agentbell-bot` | SIGTERM: clean stop, stays stopped. SIGKILL: systemd restarts it after ~10 s, the old lock does not block the new bot, `bot status` healthy | [ ] |
| 34 | Service from a checkout, removed by uninstall | from a checkout: `python3 ./agentbell.py bot install-service`; later, during row 19, `agentbell uninstall --yes` | the service starts (`systemctl --user status agentbell-bot`); after uninstall the unit file and its `default.target.wants` link are gone and no bot runs | [ ] |
| 35 | Claude Code permission prompt | `agentbell hooks install claude` again (existing installs lack the hook), then let Claude Code show a permission dialog and leave it open | a `permission_required` push labelled Claude Code; `agentbell history` shows `hook.permission_required`. Wired in 1.7.0 from Claude Code's hooks docs | [ ] |
| 36 | Typed reply with two open asks | two terminals: `agentbell ask "A?" --timeout 120` and `agentbell ask "B?" --timeout 120`; type `yes` as a reply in the ntfy app | neither ask is approved; a "Reply not used" notification arrives; `agentbell history` has `stale_answer` with `notice: sent`; the buttons still answer each ask. With Telegram: the bot answers the typed `yes` with "was not used", and Reply on one question answers that question | [ ] |
| 37 | Typed reply right after an unanswered ask | let `agentbell ask "A?" --timeout 15` time out, then within a minute run `agentbell ask "B?"` and type `yes` | refused with a notice (A's question may still be on the phone); about a minute after A ended, a typed reply to a new single ask is used again | [ ] |
| 38 | Codex config with foreign tables | back up `~/.codex/config.toml` (with your own tables, e.g. `[tui]`, `[projects."…"]`, `[mcp_servers.other]`, a `[profiles.x]` with `features.hooks`); `agentbell hooks install codex`; finish a real Codex turn; `agentbell hooks uninstall codex`; `diff` against the backup | Codex loads the config and the push arrives; after uninstall the only differences are entries Codex itself wrote in the meantime; CRLF stays CRLF if the file used it | [ ] |
| 39 | Windows PowerShell setup | Windows PowerShell: `py -m pip install --user agentbell` (or pipx), `py -m agentbell init`, `agentbell doctor`, `agentbell test` | init completes; if the Scripts directory is not on `PATH`, doctor prints the PowerShell fix; the test push arrives | [ ] |
| 40 | Windows `watch -- npm` | in a scratch project: `agentbell watch -- npm --version`, `agentbell watch -- npm install lodash@^4.17.0`, `agentbell watch -- npm run build -- 100%` | npm runs (the `.cmd` is found on `PATH`); `npm ls lodash` shows the newest 4.x release, not exactly 4.17.0 (the caret survived); the `%` argument is refused with exit 127, one stderr line and a "could not be started" push | [ ] |
| 41 | Server change drops credentials | on a config with `ntfy.auth` (and `ntfy.action_auth`): `agentbell config set ntfy.server https://other.example`, then `agentbell config show`; also re-run `agentbell init` and enter another server | stderr says each credential was cleared; `config show` has no auth; the next `ask`/`notify` sends no password to the new server. Setting the same server with a trailing slash or different letter case keeps them | [ ] |
| 42 | Parallel sessions keep their own durations | two Claude Code sessions in one repo; a long turn (> 60 s) in one while a short turn ends in the other | the long turn pushes with its own duration; the short one is `hook.skipped_short` | [ ] |
| 43 | Tuned `--min-duration` survives reinstall | change `--min-duration 60` to `120` in agentbell's `Stop` hook in `~/.claude/settings.json`, run `agentbell hooks install claude` | the hook still says `120` | [ ] |
| 44 | OpenCode plugin update | after upgrading, `agentbell hooks status` (shows `update needed`), `agentbell hooks install opencode`, then the three turns of row 11 | status `installed`; row 11's expectations hold with the current plugin, on OpenCode 1.x and on 2.x (version-specific loader contracts: DECISIONS §38) | [ ] |
| 45 | Purge with a shared state dir | `AGENTBELL_STATE_DIR` pointing at a directory that also holds a foreign file, plus a foreign file inside its `runs/`; `agentbell uninstall`, then `--yes` | the dry run lists the foreign files as kept; after `--yes` they are still there and only agentbell's entries are gone | [ ] |
| 46 | Typed reply after a lost connection | `agentbell ask "A?" --timeout 300` on a laptop; disconnect the laptop (Wi-Fi off), type `yes` as a reply in the ntfy app, wait about a minute, reconnect | `A` is not approved; a "Reply not used" notification says the reply arrived more than 30 s after it was sent; `agentbell history` has `stale_answer` with that reason; the Approve button still answers `A` | [ ] |

## Agent wiring — all 12

The maintainer reported all twelve integrations tested on 2026-12-05.
The table keeps the earlier dated observations alongside that update.

**Status legend:**

- `[x]` = a detailed historical manual result is recorded below
- `[reported]` = manual testing confirmed by the maintainer on 2026-12-05;
  individual dates and versions were not supplied
- `[ci]` = automated coverage, separate from manual use

Reliability class (shown by `agentbell hooks status`):
- **hook** = deterministic lifecycle hook/plugin (Claude, Codex, Gemini, Kimi, Qwen, OpenCode)
- **rule** = instruction in a rule file the agent is asked to follow — best-effort by construction (Cursor, Windsurf, Cline, Continue, Zed, Aider)

| Agent | Mechanism | Scope | Expected when a turn ends | Status |
|---|---|---|---|---|
| Claude Code | `~/.claude/settings.json` hooks | global | finished (with duration), failed, needs-input; since 1.7.0 also a permission dialog (`permission_prompt`, procedure in row 35) | `[x]` 2026-08-20 → 09-02, WSL2: 242 `run_completed` (223 with duration), 181 `skipped_short`, 43 `run_failed`, 1 `input_required`; delivered to ntfy + Telegram (rows 9, 9b). Finding: one API outage → 6 `run_failed` in 7 s from parallel sessions — collapsed since v1.6.1; `[reported]` testing confirmed 2026-12-05 |
| Codex | `~/.codex/config.toml` `[[hooks.…]]` | global | finished (with duration) | `[x]` 2026-08-21 → 09-02: 70 `run_completed`, all with duration, 62 `skipped_short`; delivered to ntfy + Telegram (row 10); `[reported]` testing confirmed 2026-12-05 |
| OpenCode | plugin in `~/.config/opencode/plugin/` | global | finished (with duration), failed, permission asked — exactly one push per turn | `[x]` events 2026-08-21 → 09-02 on OpenCode 1.18.26: 415 `run_completed`, 24 `run_failed`, 36 `permission_required`, all delivered. **"Exactly one push per turn" failed:** 24 same-second doubles (~6% of turns, same session and project) and 0 short-turn skips (no duration). Fixed in v1.6.1 (per-session idle dedupe, `--duration` + `--min-duration 60`). Fixed plugin, 2026-09-03: `[x]` short turns (7 s, 9 s, 51 s → one `skipped_short` each, no push), `[x]` 62 s turn → one delivered push with `in 1m02s`, no duplicate (row 11 passed). The 1.7.0 plugin changed again (re-sent prompts are ignored). `[reported]` ongoing OpenCode use confirmed 2026-12-05; host version unspecified |
| Gemini CLI | `~/.gemini/settings.json` `AfterAgent` | global | finished only — Gemini exposes no failure event | `[reported]` tested; the earlier 2026-09-02 snapshot had no events in the preceding seven days |
| Kimi Code | `~/.kimi-code/config.toml` `[[hooks]]` | global | finished (with duration), failed | `[x]` 2026-08-26/27: 5 `run_completed` with duration, 4 `skipped_short`, 1 `run_failed`; delivered to ntfy + Telegram; `[reported]` testing confirmed 2026-12-05 |
| Qwen Code | `~/.qwen/settings.json` hooks | global | finished (with duration), failed; hooks are async, so the end of a turn never waits on the network | `[reported]` tested; the earlier 2026-09-02 snapshot had no events in the preceding seven days |
| Cursor | `.cursor/rules/agentbell.mdc` | project | best-effort: the agent calls the CLI on finish / needs-input / failure | `[reported]` tested |
| Windsurf | `.windsurf/rules/agentbell.md` + legacy `.mdc` | project | best-effort; on a current (Devin) build the `.md` is the file that fires | `[reported]` tested |
| Cline | `.clinerules/agentbell.md` (or a marked block in an existing single `.clinerules` file) | project | best-effort | `[reported]` tested |
| Continue | `.continue/rules/agentbell.md` | project | best-effort | `[reported]` tested |
| Zed | `.rules` block | project | best-effort; if the repo already had a `.rules`, check its own content survived | `[reported]` tested |
| Aider | `AGENTS.md` block | project | best-effort; check a legacy OpenCode `AGENTS.md` block is not counted as Aider's | `[reported]` tested |

Evidence for the historical `[x]` results: `agentbell history --json` on the maintainer's
WSL2 machine (2026-08-20 → 2026-09-02, 1,339 records), summarized per agent
and event; topic names and message contents are not retained here. Delivery
means the record lists both channels as delivered; the phone subscription
was confirmed by `agentbell doctor` / `agentbell test` on 2026-08-22. A
self-integrated agent (`dsh`, 68 events 2026-08-26 → 08-31: 30 finished,
16 failed, 3 permission, 1 needs-input, 18 short skips) appears in the same
history; it is listed as an observation only — no Tier protocol was kept for
it.

For the six rule-file agents, **"it didn't notify" is a result worth writing
down, not a bug to hunt.** They are prompt-driven; the useful number is how
*often* the agent follows the rule over two weeks, not whether it can once.

Also worth checking once, on any agent: `agentbell hooks status` lists it as
installed, and `agentbell hooks uninstall <agent>` leaves the rest of the
config file — including your own rules — intact.

## Self-integration field test (rows 23-24, expanded)

The strong "any agent" claim stays gated until Tier 1 passes at least once
(see README "Any other agent" and DECISIONS §16g). Candidates were checked
against live vendor docs on 2026-08-21 — re-check before testing, vendors
drift. Evidence to keep per tier: exit codes, `verify --agent <slug> --json`,
`history --json` excerpt, the agent's own section-8 report, phone screenshot.

- **Tier 1 — unknown agent with real lifecycle hooks (highest value).**
  **PASSED 2026-08-21 with GitHub Copilot CLI 1.0.80** — see result block
  below. Further candidates, best first: Factory Droid
  (`~/.factory/hooks.json`), Auggie CLI (`~/.augment/settings.json`),
  Goose (hooks shipped 2026-05). Flow: install → run `agentbell integrate`
  → hand the output to the agent → let it wire itself → end the session →
  one real turn → `agentbell verify --agent <slug> --since 10m` (expect
  exit 0, event NOT marked forced) → re-run its integration (idempotent?)→
  `agentbell verify` (no duplicate WARN) → have it remove the wiring.

### Tier-1 result: GitHub Copilot CLI 1.0.80 (2026-08-21, WSL2, v1.6.0 branch)

The agent received **only** the `agentbell integrate` output as
agentbell-specific knowledge (no repo, source, README, config, state,
history, topic, token or credential access). Observed, with evidence kept
per the rules above:

- Detected its own native lifecycle hooks, chose the unreserved slug
  `github-copilot-cli`, proposed exactly ONE deterministic hook integration
  (`~/.copilot/hooks/agentbell-github-copilot-cli.json`) and waited for
  explicit user approval before writing outside the project.
- Wired all five events; used the paired anti-spam flags
  (`started --silent`, `run_completed --min-duration 60`).
- Its forced smoke test was correctly NOT counted as wiring proof; real
  `permission_required` events from real Copilot prompts and a real
  non-forced `run_completed` after an ~8-minute turn arrived on the phone.
- `agentbell verify --agent github-copilot-cli --since 10m` exit 0 (row 23
  **passed**).
- A second `integrate` run recognized the integration as complete and
  changed nothing — no second hook file, no second lifecycle mechanism.
- Removal via its own documented steps left no agentbell wiring behind.

Row 24 was exercised separately with an isolated Copilot user hook plus a
slug-scoped `AGENTS.md` block. One real turn produced two delivered
`run_completed` records two seconds apart; `verify --since 10m` stayed exit 0
and emitted exactly one "possible double integration" warning. A new turn
with an empty `COPILOT_HOME` (rules block only) produced one record and a
clean verify result. No persistent Copilot configuration was changed.

The same run exposed two false alarms in agentbell's own diagnostics, both
root-caused and fixed on this branch (DECISIONS §16i, CHANGELOG 1.6.0
"Fixed"): `agentbell test` reported "NOT delivered" for delivered messages
(local-clock poll cursor vs. server-side `since` filter under WSL2 clock
drift, poll errors swallowed), and `verify` warned "possible double
integration" for several real `permission_required` prompts inside one
second (the near-duplicate heuristic now only covers per-turn events).
- **Tier 2 — MCP-only mechanism: PASSED 2026-08-21.** GitHub Copilot CLI
  1.0.80 received an ephemeral stdio MCP config with custom instructions,
  built-in MCPs and shell use excluded from the test. It called agentbell's
  `notify` tool once with `agent: "github-copilot-mcp"`; history recorded one
  delivered, attributed event and `verify` exited 0. This proves the MCP-only
  mechanism on a real host, not yet one of the MCP-only products originally
  proposed (Crush, Amp or Warp Agent CLI).
- **Tier 3 — rules-only mechanism: PASSED 2026-08-21 (3/3 turns).** A
  committed slug-scoped `AGENTS.md` was the only agentbell integration in
  three independent GitHub Copilot CLI sessions. All three produced exactly
  one delivered, attributed event; `verify` exited 0 with no duplicates.
  This measures rules-only behavior on a hook-capable host, not yet a product
  whose only integration surface is a rules file.
- **Tier 4 — failure modes: PASSED 2026-08-21.** (a) with agentbell absent
  from `PATH`, the JSON guide used the absolute checkout path and returned a
  concrete `path_fix`; (b) all-day quiet hours recorded one event as held and
  `verify` exited 0; (c) two concurrent same-slug sessions produced two held
  records plus a duplicate WARN while verify stayed exit 0; (d) an empty
  state for a forgotten rule returned exit 1, "nothing known", and the
  `agentbell integrate --agent tier4-forgotten` fix. All Tier-4 checks used
  isolated config/state directories.

## Things worth trying on purpose

- Kill the network mid-`watch` and see the queue catch it.
- Run two agents in two repos at once and check the notifications are attributable.
- Stop the Telegram bot and ask again — the question should arrive **without** buttons and say so.
- Run `agentbell uninstall` (dry run) in a repo that has other hooks/MCP servers and verify they are not listed.

## Known limitations (expected, not bugs)

- **Possible duplicate on retry**: a timed-out POST may have been delivered anyway, so a rare duplicate push can occur (approval answers are deduplicated by request ID). The same holds for a hook send given up at the 6 s hook budget and queued: if the server had accepted it, the queued retry repeats it.
- **Typed replies need a single open question**: a typed reply is used only when exactly one approval question can still be on the phone. With two asks open, or for 60 seconds after an ask ended without an answer on that channel (timeout, a send that timed out or got a server error, killed, or answered on the other channel; an ask killed without closing its question ends when the first reader finds it), it is refused with a notice ("Reply not used" on ntfy, a reply from the Telegram bot) and recorded as `stale_answer`. A question the server rejected (HTTP 4xx, Telegram `ok: false`) does not count. A reply that reaches agentbell more than 30 seconds after it was sent (a lost connection, a Telegram bot that was down) is refused as well. Buttons, a typed `APPROVED <id>` / `DENIED <id>` and Telegram's Reply on the question always name their question.
- **Deferred delivery needs activity**: without the `bot` daemon, deferred items go out with the next notification/`queue flush` after the window — not exactly at window end.
- **Queue/defer are local**: no multi-device sync; they live in the state dir on this machine.
- **Caps**: 200 deferred items, 100 queued items / 24 h age (counted from the first queueing, also across a quiet-hours defer), history rotated at 2 MB.
- **Six agents are wired by rule file, not by hook**: for Cursor, Windsurf, Cline, Continue, Zed and Aider agentbell writes an instruction the agent is asked to follow, per project (run `hooks install <agent>` in each repo). Cursor has since documented lifecycle hooks of its own; agentbell does not use them yet. Best-effort by construction — the model can skip it, and sometimes will. The other six (Claude Code, Codex, Gemini CLI, OpenCode, Kimi Code, Qwen Code) have real hook systems and are deterministic.
- **ChatGPT web** cannot use a local MCP server (desktop app can).
- **A manual smoke test without `--force` is indistinguishable from a real event**: `verify` marks `--force` events as smoke tests, but an agent running the plain hook command by hand looks like real wiring. The trust anchor is procedural — end the session, do one real turn, then `verify`.
- **MCP attribution only works when the client passes `agent`**: the `notify` tool's `agent` argument is optional; calls without it appear in history without attribution.

## When something surprises you

```bash
agentbell verify              # what is broken, without your topic or server
agentbell history --limit 10  # what the tool thought it did
agentbell queue list          # what is still waiting
```

Paste those three outputs plus the command you ran — that is everything needed to diagnose it (redact message text you would not share). `agentbell doctor` prints the fix for each problem, but it also prints your topic, which is a credential: read it, do not paste it.
