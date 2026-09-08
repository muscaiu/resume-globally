# Changelog

## 0.2.0

- Fix: OpenCode sessions could go missing entirely. `opencode session list`
  silently scopes its output to whatever project the caller's own cwd
  belongs to; since the plugin's popup always runs from its own plugin-root
  directory, OpenCode rows could vanish completely. Now reads
  `opencode.db` (sqlite) directly instead, which is genuinely global across
  every project.
- Improve: orchestrator-session detection. Previously only matched the word
  "orchestrator" in the title. Claude now checks the transcript for the
  badge `/orchestrator`'s SessionStart hook re-injects when the mode is
  active; OpenCode now reads the `agent` column directly from its DB.
  Cursor has no reliable on-disk signal (message content is encrypted) —
  manual flagging remains the only option there.
- Add: live type-to-search in the interactive picker, with a two-region
  focus model (search box / list) — `tab` switches between them, `space`
  flags a session while the list has focus.
- Add: always-visible legend line at the bottom of the picker.
- Fix: selected row lost all per-column color (rendered as an unreadable
  plain block); now keeps each column's color with a background highlight
  underneath.
- Fix: search box header could scroll off-screen and disappear when the
  list exactly filled the terminal height.
- Fix: two Escape presses close together could land in the same key-read
  window and get silently dropped instead of clearing-then-quitting.
- Fix: Ctrl-C could leave the terminal stuck in alt-screen mode if it
  killed the script before cleanup ran.
- Fix: popup opened as a full-screen overlay instead of a sized popup.
- Add: MIT license, README, preview screenshot.

## 0.1.0

- Initial release: popup pane listing recent sessions across Claude Code,
  Cursor, and OpenCode, read directly from each harness's own on-disk
  session data. Arrow-key picker, resume into a new herdr pane.
