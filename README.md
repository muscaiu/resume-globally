# resume-globally

A [herdr](https://herdr.dev) plugin that lists and resumes recent sessions across Claude Code, Cursor, OpenCode, Pi, Hermes, and Codex — reading each harness's existing on-disk session data directly, with no hooks, logging, or plugins required on their end.

![Preview](docs/preview.png)

## Install

```
herdr plugin install muscaiu/resume-globally
```

Existing installs update with `herdr plugin update resume-globally` (Herdr 0.9.4+).

## Bind a key

Add to `~/.config/herdr/config.toml`:

```toml
[[keys.command]]
key = "prefix+u"
type = "plugin_action"
command = "open"
```

Then `herdr server reload-config`.

## Requirements

- bash >= 4 (macOS ships 3.2 by default — `brew install bash`)
- `jq`, `sqlite3` (both usually already present or a `brew install` away)
- A herdr version whose `agent start --help` lists `pi`, `hermes`, and `codex` (verified with 0.9.5)
- The selected harness's CLI installed and available on the pane's `PATH`

## Usage

Opens focused in the search box — just start typing to filter (matches harness/model/folder/title live). `tab` jumps down into the list (and back up again); arrow keys always move the selection. `space` flags a session while focused on the list, `enter` resumes it in a new pane. `esc` clears the search first, `esc` again (or `ctrl+c`) closes the picker. A legend line at the bottom always shows the current keys.

```
resume-globally [filter]       # interactive picker
resume-globally --list         # print only
resume-globally --select N     # resume entry N non-interactively
```

## Session sources

All six sources are discovered in parallel; the picker keeps a 2,000-session
pool and shows 44 rows by default in `--list` (pass a filter to show more).

- **Pi:** recursively scans `~/.pi/agent/sessions/**/*.jsonl`. Honors
  `PI_CODING_AGENT_DIR` and, with higher precedence, `PI_CODING_AGENT_SESSION_DIR`.
  Reads session headers, latest display names, and model-change metadata. Like
  Pi's native picker, falls back to the first text-bearing user prompt when no
  name is stored, or `(no messages)` if none exists. Titles have whitespace
  normalized and are capped at 200 characters; prompt previews can appear in
  the picker and list output.
  Resumes with `pi --session <absolute-file-path>` in the recorded working folder,
  not `--resume` (which opens Pi's picker). Recency uses file modification time.
- **Hermes:** reads `~/.hermes/state.db`, or `$HERMES_HOME/state.db`, using a
  read-only SQLite connection that sees committed WAL updates. Includes `cli`,
  `oneshot`, and `tui` sources, excludes hidden/archived sessions and other sources
  (including subagents/gateways), and keeps untitled sessions with an ID fallback.
  Sorts by last activity, falling back to start time. Resumes with
  `hermes --resume <session-id>`.
- **Codex:** finds the latest `state_*.sqlite` database in `~/.codex`, or
  `$CODEX_HOME`, using a read-only SQLite connection that sees committed WAL
  updates. Includes interactive `cli` and `vscode` user sessions, excludes
  archived, subagent, and non-interactive (`exec`, `mcp`, etc.) sessions, and
  chooses the title from user-assigned `name`, then `title`, then
  `first_user_message`, falling back to the session ID. Titles have whitespace
  normalized and are capped at 200 characters. Sorts by last activity
  (`recency_at_ms`, falling back to `updated_at_ms` and `created_at_ms`).
  Resumes with `codex resume <session-id>` in the recorded working folder.

Pi's project-specific `sessionDir` settings and per-invocation `--session-dir`
overrides are not discovered automatically; export `PI_CODING_AGENT_SESSION_DIR`
to scan a custom location. For non-default Hermes or Codex locations, export
`HERMES_HOME` or `CODEX_HOME`; this plugin does not resolve sticky Hermes
profile selection. Environment overrides must also be available in the target
pane. Missing or unreadable stores are skipped. The installed herdr supports
these kinds directly; older unsupported versions must be upgraded. No
shell-command fallback or agent hooks are needed.

## Tests

```sh
bash -n bin/resume-globally
python3 tests/test_discovery.py
```

Use Bash >= 4 on `PATH`. Tests use isolated homes and synthetic JSONL/SQLite
fixtures (including live WAL data), with herdr stubbed; no real agents are launched.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

MIT
