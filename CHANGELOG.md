# Changelog

All notable changes to this plugin are documented here. Versioning follows
[SemVer](https://semver.org): MAJOR.MINOR.PATCH — MINOR for new capabilities,
PATCH for fixes to existing behavior.

## 0.5.0

### Added
- Codex CLI discovery alongside the existing five harnesses, gathered in
  parallel with its own picker color and direct `codex resume <id>` resume
  support via `herdr --kind codex`.
- Read-only SQLite/WAL discovery of `$CODEX_HOME/state_*.sqlite` (defaulting to
  `~/.codex`) matched by filename pattern rather than a hard-coded schema
  version, preferring user-assigned `name`, then `title`, then
  `first_user_message`, then an ID fallback, sorted by last activity.
- Excludes archived, subagent, and non-interactive Codex sessions, and skips
  Codex quietly when the database is missing or unreadable.
- Isolated SQLite/WAL fixture tests covering Codex title order, session
  filtering, `CODEX_HOME`, filename-pattern matching, missing/unreadable
  databases, and resume arguments.

## 0.4.2

### Fixed
- **Claude Code sessions ignored the titles users gave them.** Only Claude's own
  generated `ai-title` entries were read, so a session named with `/rename` or
  by a tool such as T3 (a `custom-title` entry, far more common) fell back to
  its first prompt. Titles now come from the latest `custom-title`, then the
  latest `ai-title`, then the first prompt. Rows cached by earlier versions are
  read again once, so the first run after upgrading takes longer.
- **Sessions were listed twice after a project folder was renamed.** A symlink
  left at the old name in `~/.claude/projects` made every transcript appear
  under both directories. Each session ID is now listed once, from the real
  directory when one copy is in one, else from the most recently modified
  copy.

## 0.4.1

### Fixed
- **Claude Code sessions could show and resume in the wrong folder.** The
  folder was guessed from the encoded `~/.claude/projects` directory name,
  which is lossy: `my-app` became `my/app`, and any
  path containing `-` or `.` was affected. Now reads the `cwd` recorded in the
  transcript, picking the one that matches the project directory when a session
  changed folders. Rows cached by earlier versions are corrected on first run.
- **The picker could come up empty ("No sessions found") from its second run
  on.** A Claude title containing a double quote or backslash was corrupted
  when read back from the cache, which discarded every harness's sessions, not
  just that one.
- **OpenCode 2.x sessions were missing.** 2.x stores them in a new `session_v2`
  table; the plugin only read the 1.x `session` table. Now reads whichever
  exist, lists a session found in both only once, and leaves out old rows that
  were since deleted in 2.x. 1.x databases work as before. Based on the OpenCode
  2.5.1 source and synthetic databases, not yet tested against a live 2.x install.

## 0.4.0

### Added
- Pi and Hermes discovery alongside the existing three harnesses, gathered in
  parallel with distinct picker colors and correct direct resume arguments.
- Pi recursive JSONL metadata discovery, config/session-directory environment
  overrides, and ID-based titles for unnamed sessions.
- Hermes read-only SQLite/WAL discovery, `HERMES_HOME` support, CLI/oneshot/TUI
  filtering, hidden/archive exclusion, and unnamed-session fallbacks.
- Isolated discovery/resume regression tests for all five harnesses; no real
  agents are launched.

### Fixed
- Picker terminal cleanup now also removes discovery temporary files on exit,
  including cancellation; manual resume instructions shell-quote arguments.

### Docs
- README notes that existing installs update with
  `herdr plugin update resume-globally` (Herdr 0.9.4+).

## 0.3.1

### Added
- Legend line now explains the yellow flag dot ("orchestrator-related").

## 0.3.0

### Fixed
- **OpenCode sessions could go missing entirely.** `opencode session list`
  turns out to silently scope its output to whatever project the *caller's*
  own cwd belongs to (undocumented — contradicts what the returned
  id/title/directory JSON implies). Since the plugin's popup always runs
  from its own plugin-root directory, OpenCode rows could vanish
  completely. Now reads `opencode.db` (sqlite) directly instead — the same
  approach already used for Cursor, and genuinely global across every
  project.

### Improved
- **Orchestrator-session detection**, across all three harnesses:
  - Claude: previously only matched the word "orchestrator" in the title
    (7 of 44 recent sessions). Now checks the transcript for the badge
    `/orchestrator`'s own SessionStart hook re-injects whenever the mode is
    active for that project — catches 27 of 44.
  - OpenCode: now reads the `agent` column directly from its DB instead of
    guessing from the title.
  - Cursor: no fix possible — message content is AES-encrypted per-session
    and the store's metadata has no such field. Manual flagging (`space`,
    list-focused) remains the only option for this harness.
  - Title-substring match is kept only as a last-resort fallback for all
    three.
- Model lookups for OpenCode sessions now come straight from the DB instead
  of a slow, occasionally-flaky per-row `opencode export` call — faster and
  more reliable at once.

## 0.2.2

### Fixed
- Selected row lost all per-column color, rendering as a single unreadable
  plain-white block. Now keeps each column's own color (harness, model,
  date, title) with a background highlight underneath instead of replacing
  them with plain reverse video.

## 0.2.1

### Fixed
- Search box header could scroll off-screen and disappear entirely when the
  list exactly filled the terminal height (header + rows + footer summing
  to precisely the visible height pushed the last line's newline past the
  bottom, scrolling everything up by one).
- Two Escape presses close together could land inside the same key-read
  disambiguation window and get silently dropped instead of
  clearing-then-quitting.
- Ctrl-C could leave the terminal stuck in alt-screen mode (hidden cursor,
  no prompt) if it killed the script before cleanup ran.
- Popup opened as a full-screen overlay instead of a properly sized popup.

## 0.2.0

### Added
- Live type-to-search in the interactive picker — matches harness, model,
  folder, and title as you type, no subprocess spawned per keystroke.
- Two-region focus model: opens focused in the search box; `tab` jumps down
  into the list and back. `space` flags a session while the list has focus.
- Always-visible legend line at the bottom of the picker.

## 0.1.0

### Added
- Initial release: popup pane listing recent sessions across Claude Code,
  Cursor, and OpenCode, read directly from each harness's own on-disk
  session data — no hooks, logging, or plugins required on their end.
- Arrow-key picker; `enter` resumes the selected session in a new herdr
  pane.
- MIT license, README, install/keybind instructions, preview screenshot.
