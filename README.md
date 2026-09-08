# resume-globally

A [herdr](https://herdr.dev) plugin that lists and resumes recent sessions across Claude Code, Cursor, and OpenCode — reading each harness's existing on-disk session data directly, with no hooks, logging, or plugins required on their end.

![Preview](docs/preview.png)

## Install

```
herdr plugin install muscaiu/resume-globally
```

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

## Usage

Just start typing to search (matches harness/model/folder/title live); arrow keys to move, `tab` to flag a session, `enter` to resume it in a new pane. `esc` clears the search first, `esc` again (or `ctrl+c`) closes the picker.

```
resume-globally [filter]       # interactive picker
resume-globally --list         # print only
resume-globally --select N     # resume entry N non-interactively
```

## License

MIT
