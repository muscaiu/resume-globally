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

Opens focused in the search box — just start typing to filter (matches harness/model/folder/title live). `tab` jumps down into the list (and back up again); arrow keys always move the selection. `space` flags a session while focused on the list, `enter` resumes it in a new pane. `esc` clears the search first, `esc` again (or `ctrl+c`) closes the picker. A legend line at the bottom always shows the current keys.

```
resume-globally [filter]       # interactive picker
resume-globally --list         # print only
resume-globally --select N     # resume entry N non-interactively
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

MIT
