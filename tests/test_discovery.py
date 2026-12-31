"""Isolated integration fixtures. Run: python3 tests/test_discovery.py"""
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "bin/resume-globally"
BASH = shutil.which("bash")


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.env = {**os.environ, "HOME": str(self.home), "COLUMNS": "240",
                    "TMPDIR": str(self.home)}
        for key in ("PI_CODING_AGENT_DIR", "PI_CODING_AGENT_SESSION_DIR", "HERMES_HOME",
                    "CODEX_HOME", "HERDR_PANE_ID", "HERDR_TAB_ID", "HERDR_WORKSPACE_ID"):
            self.env.pop(key, None)
        # Never contact a real herdr server, much less launch a real agent.
        bindir = self.home / "bin"
        bindir.mkdir()
        stub = bindir / "herdr"
        stub.write_text('#!/bin/sh\nprintf \'{"result":{}}\\n\'\n')
        stub.chmod(0o755)
        self.env["PATH"] = str(bindir) + os.pathsep + os.environ["PATH"]

    def run_picker(self, *args):
        result = subprocess.run([BASH, str(SCRIPT), *args], env=self.env,
                                text=True, capture_output=True, check=True)
        self.assertFalse(list(self.home.glob("resume-globally*")), "temporary files leaked")
        return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result.stdout)

    def pi(self, root):
        path = root / "nested" / "session with spaces.jsonl"
        path.parent.mkdir(parents=True)
        entries = [{"type": "session", "id": "pi-fixture", "cwd": str(self.home)},
                   {"type": "session_info", "name": "Old title"},
                   {"type": "session_info", "name": "Pi fixture"},
                   {"type": "model_change", "provider": "test", "modelId": "fixture-model"},
                   {"type": "message", "message": {"content": "PRIVATE_SENTINEL"}}]
        path.write_text("\n".join(map(json.dumps, entries)) + '\n{"incomplete":')
        (path.parent / "untitled.jsonl").write_text(json.dumps(
            {"type": "session", "id": "pi-untitled", "cwd": str(self.home)}))
        (path.parent / "invalid.jsonl").write_text("not json\n")
        return path

    def hermes(self, root):
        root.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(root / "state.db")
        self.addCleanup(db.close)
        db.execute("pragma journal_mode=wal")
        db.execute("pragma wal_autocheckpoint=0")
        db.execute("create table sessions (id text, source text, title text, cwd text, model text, "
                   "started_at real, last_activity_at real, ended_at real, hidden integer, "
                   "archived integer, parent_session_id text)")
        rows = [("hermes-fixture", "cli", "Hermes fixture", 0, 0),
                ("hermes-untitled", "oneshot", None, 0, 0),
                ("hermes-tui", "tui", "Hermes TUI", 0, 0),
                ("hidden", "cli", "EXCLUDED_HIDDEN", 1, 0),
                ("archived", "cli", "EXCLUDED_ARCHIVED", 0, 1),
                ("subagent", "subagent", "EXCLUDED_SUBAGENT", 0, 0),
                ("telegram", "telegram", "EXCLUDED_GATEWAY", 0, 0)]
        for sid, source, title, hidden, archived in rows:
            db.execute("insert into sessions values (?,?,?,?,?,?,?,?,?,?,?)",
                       (sid, source, title, str(self.home), "fixture-model", 10, 20, None,
                        hidden, archived, None))
        db.commit()  # Keep the connection open: committed rows remain in the WAL.
        self.assertTrue(Path(str(root / "state.db") + "-wal").exists())

    def test_default_discovery_and_resume(self):
        path = self.pi(self.home / ".pi/agent/sessions")
        self.hermes(self.home / ".hermes")
        output = self.run_picker("--list", "fixture")
        self.assertIn("Pi fixture", output)
        self.assertIn("Hermes fixture", output)
        self.assertNotIn("PRIVATE_SENTINEL", output)
        self.assertNotIn("Old title", output)
        all_rows = self.run_picker("--list")
        for text in ("(no messages)", "hermes-untitled", "Hermes TUI"):
            self.assertIn(text, all_rows)
        self.assertNotIn("EXCLUDED", all_rows)
        output = self.run_picker("--select", "1", "Pi fixture")
        self.assertIn("pi --session", output)
        self.assertIn("session\\ with\\ spaces.jsonl", output)
        self.assertNotIn("pi --resume", output)
        output = self.run_picker("--select", "1", "Hermes fixture")
        self.assertIn("hermes --resume hermes-fixture", output)

    def test_overrides(self):
        self.env["PI_CODING_AGENT_DIR"] = str(self.home / "custom-pi")
        self.pi(self.home / "custom-pi/sessions")
        self.env["HERMES_HOME"] = str(self.home / "custom-hermes")
        self.hermes(self.home / "custom-hermes")
        self.assertIn("Pi fixture", self.run_picker("--list"))
        self.assertIn("Hermes fixture", self.run_picker("--list"))
        self.env["PI_CODING_AGENT_SESSION_DIR"] = str(self.home / "missing")
        self.assertNotIn("Pi fixture", self.run_picker("--list"))

    def test_existing_sources(self):
        claude = self.home / ".claude/projects/-fixture/claude-fixture.jsonl"
        claude.parent.mkdir(parents=True)
        claude.write_text('{"type":"ai-title","aiTitle":"Claude fixture"}\n')
        opencode = self.home / ".local/share/opencode/opencode.db"
        opencode.parent.mkdir(parents=True)
        with sqlite3.connect(opencode) as db:
            db.execute("create table session (id, directory, title, time_updated, agent, model)")
            db.execute("insert into session values (?,?,?,?,?,?)",
                       ("oc", str(self.home), "OpenCode fixture", 10000, "orchestrator",
                        '{"providerID":"test","id":"fixture-model"}'))
        cursor = self.home / ".cursor/chats/hash/chat/store.db"
        cursor.parent.mkdir(parents=True)
        with sqlite3.connect(cursor) as db:
            db.execute("create table meta (key, value)")
            db.execute("insert into meta values ('0',?)", (json.dumps(
                {"agentId": "cursor-id", "name": "Cursor fixture", "createdAt": 10000}
            ).encode().hex(),))
        for title in ("Claude fixture", "OpenCode fixture", "Cursor fixture"):
            self.assertIn(title, self.run_picker("--list"))
        for title, command in (("Claude fixture", "claude --resume claude-fixture"),
                               ("OpenCode fixture", "opencode --session oc"),
                               ("Cursor fixture", "cursor --resume cursor-id --trust")):
            self.assertIn(command, self.run_picker("--select", "1", title))

    def claude(self, launch_cwd, sid, title, cwds, entries=None):
        """Write a transcript under the directory Claude Code derives from launch_cwd."""
        path = (self.home / ".claude/projects" / re.sub(r"[^a-zA-Z0-9]", "-", launch_cwd)
                / f"{sid}.jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        if entries is None:
            entries = [{"type": "ai-title", "aiTitle": title}]
        entries = entries + [{"type": "attachment", "cwd": cwd} for cwd in cwds]
        # Compact like real transcripts, with a truncated final write.
        path.write_text("\n".join(json.dumps(e, separators=(",", ":")) for e in entries)
                        + '\n{"cwd":"/incomplete')
        return path

    def resume_cwd(self, title):
        """The folder a session would resume in, from the debug log's last selection."""
        self.run_picker("--select", "1", title)
        log = (self.home / ".resume-globally-debug.log").read_text()
        return re.findall(r"^selected idx=.* cwd=(.*)$", log, re.M)[-1]

    def test_claude_recorded_cwd(self):
        root = "/synthetic/my-app.example_v2"
        cases = [
            ("Hyphen and dot", root, [root], root),
            ("Moved later", root, [root, root + "/sub-dir", "/elsewhere"], root),
            ("Match is not first", root, ["/elsewhere", root + "/sub-dir", root], root),
            ("Nothing matches", root, ["/first-dir", "/second-dir"], "/first-dir"),
            ("No cwd", "/synthetic/plain", [], "/synthetic/plain"),
            ("Unusable cwd", "/synthetic/plain", [None, "", 7], "/synthetic/plain"),
        ]
        for i, (title, launch, cwds, _) in enumerate(cases):
            self.claude(launch, f"claude-{i}", title, cwds)
        for _ in range(2):  # Second pass reads the rows back from the cache.
            for title, _, _, expected in cases:
                with self.subTest(title=title):
                    self.assertEqual(self.resume_cwd(title), expected)

    def test_claude_cache(self):
        cwd = "/synthetic/my-app"
        path = self.claude(cwd, "claude-cached", 'Say "hi" \\ there', [cwd])
        self.assertIn('Say "hi"', self.run_picker("--list"))
        self.assertIn('Say "hi"', self.run_picker("--list"))  # From the cache.
        # Entries from older versions (0.4.0 had no version and a guessed cwd, 0.4.1
        # no custom titles) are parsed again in full.
        cache = self.home / ".resume-globally-cache.json"
        for version in (None, 2):
            with self.subTest(version=version):
                data = json.loads(cache.read_text())
                entry = data["claude-cached"]
                self.assertEqual(entry["row"]["cwd"], cwd)
                if version is None:
                    del entry["v"]
                else:
                    entry["v"] = version
                entry["row"].update(cwd="/synthetic/my/app", title="Old cached title")
                cache.write_text(json.dumps(data))
                self.assertNotIn("Old cached title", self.run_picker("--list"))
                row = json.loads(cache.read_text())["claude-cached"]["row"]
                self.assertEqual((row["cwd"], row["title"]), (cwd, 'Say "hi" \\ there'))
        # A current entry is reused while the transcript is unchanged...
        data = json.loads(cache.read_text())
        data["claude-cached"]["row"]["title"] = "Old cached title"
        cache.write_text(json.dumps(data))
        self.assertIn("Old cached title", self.run_picker("--list"))
        # ...and a changed transcript is parsed again in full.
        os.utime(path, (1, 1))
        self.assertNotIn("Old cached title", self.run_picker("--list"))

    def test_claude_titles(self):
        def custom(name):
            return {"type": "custom-title", "customTitle": name, "sessionId": "x"}

        def ai(name):
            return {"type": "ai-title", "aiTitle": name, "sessionId": "x"}

        prompt = {"type": "user", "message": {"role": "user", "content": "Prompt fallback title"}}
        cases = [
            ("custom beats ai", [prompt, ai("Generated loses"), custom("Custom wins"),
                                 ai("Later generated loses")], "Custom wins"),
            ("ai beats prompt", [prompt, ai("Generated wins")], "Generated wins"),
            ("latest rename", [prompt, custom("First name"), ai("Generated"),
                               custom("Second name"), custom("Final name"),
                               custom("   ")], "Final name"),
        ]
        for i, (_, entries, _) in enumerate(cases):
            self.claude(f"/synthetic/titles-{i}", f"claude-title-{i}", None, [], entries)
        for _ in range(2):  # Second pass reads the rows back from the cache.
            output = self.run_picker("--list")
            for name, _, expected in cases:
                with self.subTest(name=name):
                    self.assertIn(expected, output)
            for loser in ("loses", "First name", "Second name", "Prompt fallback"):
                self.assertNotIn(loser, output)
            cache = json.loads((self.home / ".resume-globally-cache.json").read_text())
            self.assertEqual([cache[f"claude-title-{i}"]["row"]["title"] for i in range(len(cases))],
                             [expected for _, _, expected in cases])

    def test_claude_duplicate_session_ids(self):
        projects = self.home / ".claude/projects"
        # A project renamed from aaa-old to new, leaving a symlink at the old name.
        # The link's name sorts first, so it is the copy found first.
        self.claude("/synthetic/new", "claude-moved", "Moved project",
                    ["/synthetic/aaa-old", "/synthetic/new"])
        (projects / "-synthetic-aaa-old").symlink_to("-synthetic-new")
        # Two real copies: the most recently modified one is kept.
        older = self.claude("/synthetic/one", "claude-copied", "Older copy", ["/synthetic/one"])
        self.claude("/synthetic/two", "claude-copied", "Newer copy", ["/synthetic/two"])
        os.utime(older, (1, 1))
        for _ in range(2):  # Second pass reads the rows back from the cache.
            output = self.run_picker("--list")
            self.assertEqual(output.count("Moved project"), 1)
            self.assertEqual(output.count("Newer copy"), 1)
            self.assertNotIn("Older copy", output)
            self.assertEqual(self.resume_cwd("Moved project"), "/synthetic/new")
            self.assertEqual(self.resume_cwd("Newer copy"), "/synthetic/two")

    def opencode(self, **tables):
        path = self.home / ".local/share/opencode/opencode.db"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        with sqlite3.connect(path) as db:
            for table, rows in tables.items():
                # Columns used here, as declared by OpenCode 1.x and 2.5.1.
                title = "text" if table == "session_v2" else "text not null"
                db.execute(f"create table {table} (id text primary key, directory text not null, "
                           f"title {title}, agent text, model text, "
                           "time_created integer not null, time_updated integer not null)")
                db.executemany(f"insert into {table} values (?,?,?,?,?,?,?)", [
                    (sid, "/synthetic/open-code", name, "build",
                     '{"id":"fixture-model","providerID":"test","variant":"default"}',
                     created, created) for sid, name, created in rows])
        db.close()
        return path

    def test_opencode_old_table_only(self):
        self.opencode(session=[("ses_old", "Old only", 1000)])
        output = self.run_picker("--list")
        self.assertIn("Old only", output)
        self.assertIn("test/fixture-model", output)

    def test_opencode_new_table_only(self):
        self.opencode(session_v2=[("ses_new", "New only", 1000), ("ses_blank", None, 2000)])
        output = self.run_picker("--list")
        self.assertIn("Untitled session", output)
        self.assertIn("test/fixture-model", output)
        self.assertEqual(self.resume_cwd("New only"), "/synthetic/open-code")
        self.assertIn("opencode --session ses_new", self.run_picker("--select", "1", "New only"))

    def test_opencode_both_tables(self):
        path = self.opencode(
            session=[("ses_both", "Stale copy", 1000), ("ses_old", "Not in new", 2000),
                     ("ses_later", "Made by 1.x later", 9000)],
            session_v2=[("ses_both", "Migrated copy", 1000), ("ses_new", "New row", 3000)])
        output = self.run_picker("--list")
        for title in ("Migrated copy", "Not in new", "Made by 1.x later", "New row"):
            self.assertEqual(output.count(title), 1, title)
        self.assertNotIn("Stale copy", output)

        def migration(value):
            with sqlite3.connect(path) as db:
                db.execute("create table if not exists kv (key text primary key, "
                           "value text not null, time_updated integer not null)")
                db.execute("insert or replace into kv values ('migration.v1-v2',?,5000)", (value,))
            db.close()

        migration('{"phase":"sessions","cursor":"ses_old"}')
        self.assertIn("Not in new", self.run_picker("--list"))
        # After the copy completes, a row missing from session_v2 was deleted in 2.x.
        migration('{"phase":"completed"}')
        output = self.run_picker("--list")
        self.assertNotIn("Not in new", output)
        for title in ("Migrated copy", "Made by 1.x later", "New row"):
            self.assertEqual(output.count(title), 1, title)

    def test_empty_and_escaped_resume_fields(self):
        path = self.pi(self.home / ".pi/agent/sessions")
        for cwd in ("", str(self.home / "back\\slash"), str(self.home / "tab\tline\n")):
            entries = [{"type": "session", "id": "pi-fixture", "cwd": cwd},
                       {"type": "session_info", "name": "Pi fixture"},
                       {"type": "model_change", "provider": "", "modelId": ""}]
            path.write_text("\n".join(map(json.dumps, entries)))
            output = self.run_picker("--select", "1", "Pi fixture")
            # Execute only the printed command against a harmless stub to verify quoting.
            stub = self.home / "bin/pi"
            stub.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$@"\n')
            stub.chmod(0o755)
            target = Path(cwd) if cwd else self.home
            target.mkdir(parents=True, exist_ok=True)
            command = output.splitlines()[-1].strip()
            result = subprocess.run([BASH, "-c", command], env=self.env,
                                    capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout, f"{target}\n--session\n{path.resolve()}\n")
        self.hermes(self.home / ".hermes")
        with sqlite3.connect(self.home / ".hermes/state.db") as db:
            db.execute("update sessions set cwd='', model='' where id='hermes-fixture'")
        output = self.run_picker("--select", "1", "Hermes fixture")
        self.assertIn("hermes --resume hermes-fixture", output)

    def test_empty_metadata(self):
        path = self.pi(self.home / ".pi/agent/sessions")
        rows = path.read_text().splitlines()
        header = json.loads(rows[0])
        header["cwd"] = ""
        rows[0] = json.dumps(header)
        path.write_text("\n".join(rows))
        output = self.run_picker("--select", "1", "Pi fixture")
        self.assertIn("pi --session", output)
        self.assertIn("session\\ with\\ spaces.jsonl", output)
        self.hermes(self.home / ".hermes")
        with sqlite3.connect(self.home / ".hermes/state.db") as db:
            db.execute("update sessions set cwd='', model='' where id='hermes-fixture'")
        output = self.run_picker("--select", "1", "Hermes fixture")
        self.assertIn("hermes --resume hermes-fixture", output)

    def test_pi_display_names(self):
        self.env["COLUMNS"] = "400"
        root = self.home / ".pi/agent/sessions"
        root.mkdir(parents=True)
        path = root / "titles.jsonl"

        def message(role, content):
            return {"type": "message", "message": {"role": role, "content": content}}

        ignored = [message("assistant", "ASSISTANT_SENTINEL"),
                   message("toolResult", "TOOL_SENTINEL"),
                   {"type": "custom", "customType": "session-title",
                    "data": {"title": "CUSTOM_SENTINEL"}},
                   message("user", [{"type": "image", "data": "IMAGE_SENTINEL"}]),
                   message("user", " \n\t ")]
        cases = [
            ([message("user", "Prompt fallback"),
              {"type": "session_info", "name": "Old name"},
              {"type": "session_info", "name": "  Explicit\n\tname  "}], "Explicit name"),
            (ignored + [message("user", "  String\n\tprompt  "),
                        message("user", "LATER_SENTINEL")], "String prompt"),
            (ignored + [message("user", [{"type": "text", "text": "Array\n"},
                                        {"type": "toolCall", "text": "BLOCK_SENTINEL"},
                                        {"type": "text", "text": " prompt"},
                                        {"type": "text", "text": 123}, None])], "Array prompt"),
            ([{"type": "session_info", "name": "Old name"},
              message("user", "Cleared name fallback"),
              {"type": "session_info", "name": " \n "}], "Cleared name fallback"),
            ([message("user", "Missing name fallback"),
              {"type": "session_info", "name": "Old name"},
              {"type": "session_info"}], "Missing name fallback"),
            (ignored + [message("user", None), {"type": "message", "message": []}],
             "(no messages)"),
            ([message("user", "x" * 210)], "x" * 200),
            ([{"type": "session_info", "name": "y" * 210}], "y" * 200),
        ]
        for entries, expected in cases:
            with self.subTest(expected=expected):
                header = {"type": "session", "id": "title-fixture", "cwd": str(self.home)}
                # Bad lines before/between entries and a truncated final write are tolerated.
                path.write_text(json.dumps(header) + '\nnot json\nnull\n42\n[]\n' +
                                '\nmalformed\n'.join(map(json.dumps, entries)) +
                                '\n{"incomplete":')
                output = self.run_picker("--list")
                self.assertIn(expected, output)
                for sentinel in ("ASSISTANT_SENTINEL", "TOOL_SENTINEL", "CUSTOM_SENTINEL",
                                 "IMAGE_SENTINEL", "BLOCK_SENTINEL", "LATER_SENTINEL", "Old name"):
                    self.assertNotIn(sentinel, output)
                if expected == "Explicit name":
                    self.assertNotIn("Prompt fallback", output)
                if expected.startswith(("x", "y")):
                    self.assertNotIn(expected + expected[0], output)

    def test_missing_sources(self):
        self.assertIn("No sessions found", self.run_picker("--list"))

    def codex(self, root, filename="state_5.sqlite", rows=None, wal=True):
        root.mkdir(parents=True, exist_ok=True)
        path = root / filename
        db = sqlite3.connect(path)
        self.addCleanup(db.close)
        if wal:
            db.execute("pragma journal_mode=wal")
            db.execute("pragma wal_autocheckpoint=0")
        db.execute(
            "create table threads ("
            "id text primary key, cwd text, title text, name text, "
            "first_user_message text, created_at_ms integer, updated_at_ms integer, "
            "recency_at_ms integer, archived integer, model text, source text, "
            "thread_source text, agent_role text)"
        )
        if rows is None:
            rows = [
                ("codex-named", str(self.home / "proj-a"), "Ignored title", "  Codex\n\tnamed  ",
                 "Ignored prompt", 1000, 2000, 5000000, 0, "gpt-5.4", "cli", "user", None),
                ("codex-titled", str(self.home / "proj-b"), "  Codex\n  titled  ", " \n\t ",
                 "Ignored prompt", 1000, 2000, 4000000, 0, "gpt-5.4", "vscode", "user", None),
                ("codex-prompt", str(self.home / "proj-c"), "", None,
                 "  First\tuser\nmessage  ", 1000, 3000000, None, 0, "gpt-5.4", "vscode", None, ""),
                ("codex-untitled", str(self.home / "proj-d"), "  ", None,
                 "\n", 2000000, 0, 0, 0, "gpt-5.4", "cli", "user", None),
                ("codex-archived", str(self.home), "EXCLUDED_ARCHIVED", None,
                 "msg", 1000, 2000, 9000000, 1, "gpt-5.4", "cli", "user", None),
                ("codex-subagent", str(self.home), "EXCLUDED_SUBAGENT", None,
                 "msg", 1000, 2000, 9000000, 0, "gpt-5.4", "vscode", "subagent", None),
                ("codex-role", str(self.home), "EXCLUDED_ROLE", None,
                 "msg", 1000, 2000, 9000000, 0, "gpt-5.4", "cli", None, "explorer"),
                ("codex-exec", str(self.home), "EXCLUDED_EXEC", None,
                 "msg", 1000, 2000, 9000000, 0, "gpt-5.4", "exec", "user", None),
                ("codex-mcp", str(self.home), "EXCLUDED_MCP", None,
                 "msg", 1000, 2000, 9000000, 0, "gpt-5.4", "mcp", "user", None),
                ("codex-subsrc", str(self.home), "EXCLUDED_SUBSRC", None,
                 "msg", 1000, 2000, 9000000, 0, "gpt-5.4", '{"subagent":"review"}', None, None),
            ]
        db.executemany(
            "insert into threads values (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows
        )
        db.commit()  # Keep connection open when wal=True so rows stay in the WAL.
        if wal:
            self.assertTrue(Path(str(path) + "-wal").exists())
        return path

    def test_codex_discovery_ordering_and_exclusions(self):
        self.codex(self.home / ".codex")
        output = self.run_picker("--list")
        expected = [
            "Codex named",
            "Codex titled",
            "First user message",
            "(untitled Codex session) codex-untitled",
        ]
        positions = []
        for text in expected:
            self.assertIn(text, output)
            positions.append(output.index(text))
        self.assertEqual(positions, sorted(positions), "Codex rows should sort by last activity")
        for forbidden in ("Ignored title", "Ignored prompt", "EXCLUDED_ARCHIVED",
                          "EXCLUDED_SUBAGENT", "EXCLUDED_ROLE", "EXCLUDED_EXEC",
                          "EXCLUDED_MCP", "EXCLUDED_SUBSRC"):
            self.assertNotIn(forbidden, output)

    def test_codex_title_cap(self):
        self.env["COLUMNS"] = "400"
        long_prompt = "z" * 210
        self.codex(self.home / ".codex", rows=[
            ("codex-long", str(self.home), "", None, long_prompt,
             1000, 2000, 3000000, 0, "gpt-5.4", "cli", "user", None),
        ])
        output = self.run_picker("--list")
        self.assertIn("z" * 200, output)
        self.assertNotIn("z" * 201, output)

    def test_codex_home_pattern_and_version_selection(self):
        custom = self.home / "custom-codex"
        self.env["CODEX_HOME"] = str(custom)
        # Non-_5 filename works, and numeric version 10 beats version 5.
        self.codex(custom, filename="state_5.sqlite", rows=[
            ("old-id", str(self.home), "Old schema row", None, "msg",
             1000, 2000, 3000000, 0, "gpt-5.4", "cli", "user", None),
        ])
        self.codex(custom, filename="state_10.sqlite", rows=[
            ("new-id", str(self.home), "Newer schema row", None, "msg",
             1000, 2000, 3000000, 0, "gpt-5.4", "cli", "user", None),
        ])
        output = self.run_picker("--list")
        self.assertIn("Newer schema row", output)
        self.assertNotIn("Old schema row", output)
        # Missing CODEX_HOME skips Codex quietly.
        self.env["CODEX_HOME"] = str(self.home / "missing-codex")
        self.assertIn("No sessions found", self.run_picker("--list"))

    def test_codex_unreadable_db_skipped_quietly(self):
        self.hermes(self.home / ".hermes")
        codex_dir = self.home / ".codex"
        codex_dir.mkdir(parents=True)
        bad_db = codex_dir / "state_5.sqlite"
        bad_db.write_text("not a sqlite database")
        res = subprocess.run([BASH, str(SCRIPT), "--list"], env=self.env,
                             text=True, capture_output=True, check=True)
        self.assertEqual(res.stderr, "")
        self.assertIn("Hermes fixture", res.stdout)
        bad_db.chmod(0o000)
        self.addCleanup(lambda: bad_db.chmod(0o644) if bad_db.exists() else None)
        res = subprocess.run([BASH, str(SCRIPT), "--list"], env=self.env,
                             text=True, capture_output=True, check=True)
        self.assertEqual(res.stderr, "")
        self.assertIn("Hermes fixture", res.stdout)

    def test_codex_incompatible_schema_skipped(self):
        codex_dir = self.home / ".codex"
        codex_dir.mkdir(parents=True)
        with sqlite3.connect(codex_dir / "state_5.sqlite") as db:
            # Missing required filtering columns (source, archived) must not fail open.
            db.execute("create table threads (id text primary key, title text, cwd text)")
            db.execute("insert into threads values ('unclassified', 'LEAKED_ROW', ?)",
                       (str(self.home),))
        db.close()
        self.assertIn("No sessions found", self.run_picker("--list"))

    def test_codex_resume_command_and_cwd(self):
        target = self.home / "codex workspace"
        target.mkdir()
        sid = "019c0000-0000-7000-8000-000000000001"
        self.codex(self.home / ".codex", rows=[
            (sid, str(target), "Codex resume fixture",
             None, "msg", 1000, 2000, 3000000, 0, "gpt-5.4", "cli", "user", None),
            ("019c0000-0000-7000-8000-000000000002", "", "Codex empty cwd",
             None, "msg", 1000, 2000, 2000000, 0, "gpt-5.4", "cli", "user", None),
        ])
        output = self.run_picker("--select", "1", "Codex resume fixture")
        self.assertIn(f"codex resume {sid}", output)
        stub = self.home / "bin/codex"
        stub.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$@"\n')
        stub.chmod(0o755)
        command = output.splitlines()[-1].strip()
        result = subprocess.run([BASH, "-c", command], env=self.env,
                                capture_output=True, text=True, check=True)
        self.assertEqual(
            result.stdout,
            f"{target}\nresume\n{sid}\n",
        )
        self.assertEqual(self.resume_cwd("Codex empty cwd"), str(self.home))

        # Verify herdr split + agent start arguments via a recording herdr stub.
        log_file = self.home / "herdr-calls.jsonl"
        herdr_stub = self.home / "bin/herdr"
        herdr_stub.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            f"with open({str(log_file)!r}, 'a') as f:\n"
            "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "if sys.argv[1:3] == ['pane', 'split']:\n"
            "    print(json.dumps({'result': {'pane': {'pane_id': 'pane-new'}}}))\n"
            "else:\n"
            "    print(json.dumps({'result': {}}))\n"
        )
        herdr_stub.chmod(0o755)
        self.env["HERDR_PANE_ID"] = "pane-origin"
        self.run_picker("--select", "1", "Codex resume fixture")
        deadline = time.monotonic() + 5.0
        calls = []
        while time.monotonic() < deadline:
            if log_file.exists():
                calls = [json.loads(line) for line in log_file.read_text().splitlines() if line]
                if len(calls) >= 2:
                    break
            time.sleep(0.1)
        self.assertEqual(len(calls), 2, f"expected split + start calls, got {calls}")
        self.assertEqual(
            calls[0],
            ["pane", "split", "--pane", "pane-origin", "--direction", "right",
             "--ratio", "0.5", "--cwd", str(target)],
        )
        self.assertEqual(calls[1][:2], ["agent", "start"])
        self.assertEqual(
            calls[1][3:],
            ["--kind", "codex", "--pane", "pane-new", "--", "resume", sid],
        )


if __name__ == "__main__":
    unittest.main()
