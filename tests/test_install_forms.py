"""The adapter's install forms (D14, D15, D16): the plugin's `hooks/hooks.json` runs the hook script
at session start and at session end, and the guard before the shell and the simulator tool (U5 D16); `adapters/claude-code/settings-snippet.json` is the same
hooks map for `settings.json`, naming the checkout where the plugin names its own folder; neither
sets a `timeout`, and only the guard's groups a `matcher`. The marketplace file `.claude-plugin/marketplace.json` at the
repository root lists the plugin under D16's names, and the skill `skills/robolease/SKILL.md`
opens with its `name` and `description`. Each guard command tests for its script file before it
runs it, and no other command does (017 D2, D3); no hook has `args`, `timeout` or `onFailure`.

It reads files only and starts no subprocess, so it needs no `tests.support.scratch_env`."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "adapters" / "claude-code"
HOOKS = PLUGIN / "hooks" / "hooks.json"
SNIPPET = PLUGIN / "settings-snippet.json"
MANIFEST = PLUGIN / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
SKILL = PLUGIN / "skills" / "robolease" / "SKILL.md"

PLUGIN_ROOT = "${CLAUDE_PLUGIN_ROOT}"
CHECKOUT_PLACEHOLDER = "/path/to/robolease"
SNIPPET_PLUGIN_FOLDER = "/path/to/robolease/adapters/claude-code"
SESSION_START_COMMAND = '/usr/bin/python3 "${CLAUDE_PLUGIN_ROOT}/scripts/robolease_hook.py" session-start'
SESSION_END_COMMAND = '/usr/bin/python3 "${CLAUDE_PLUGIN_ROOT}/scripts/robolease_hook.py" session-end'
GUARD_SCRIPT_TEXT = '"${CLAUDE_PLUGIN_ROOT}/scripts/robolease_guard.py"'
GUARD_COMMAND = '[ -f %s ] || exit 0; /usr/bin/python3 %s' % (GUARD_SCRIPT_TEXT, GUARD_SCRIPT_TEXT)
GUARD_COMMAND_FORM = '[ -f "%s" ] || exit 0; /usr/bin/python3 "%s"'
WIDENING_KEYS = ("args", "timeout", "onFailure")
GUARD_MATCHERS = ["Bash", "mcp__Claude_Code_iOS_Simulator__.*"]
FRONT_MATTER_FENCE = "---"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def command_of(document, event):
    """The first command `document`'s hooks map runs for `event`, or None when it has none."""
    try:
        return document["hooks"][event][0]["hooks"][0]["command"]
    except (KeyError, IndexError, TypeError):
        return None


def front_matter(path):
    """The `key: value` lines between the file's opening `---` line and the next, as a dict; None
    when the file does not open with `---`."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != FRONT_MATTER_FENCE:
        return None
    closing = next((index for index in range(1, len(lines)) if lines[index].strip() == FRONT_MATTER_FENCE), None)
    if closing is None:
        return None
    pairs = (line.split(":", 1) for line in lines[1:closing] if ":" in line)
    return {key.strip(): value.strip() for key, value in pairs}


# MARK: - R8 · the plugin's hooks file runs the hook script at session end too (D14 "the same ending `session-end`"; U2 check 7)

class PluginHooksAtSessionEnd(unittest.TestCase):

    def setUp(self):
        self.document = read_json(HOOKS)

    def test_runs_d14s_command_at_session_end_with_no_matcher_and_no_timeout(self):
        """`SessionEnd` holds one command hook, exactly D14's `session-end` string, with no `matcher` and no `timeout` — a timeout of the plugin's own does not raise session end's budget, and a matcher would skip some ends (D14; D12 docs; U2 check 7)"""
        self.assertEqual([{"hooks": [{"type": "command", "command": SESSION_END_COMMAND}]}],
                         self.document.get("hooks", {}).get("SessionEnd"))

    def test_names_session_start_session_end_and_pre_tool_use_only(self):
        """the hooks map has exactly the events `SessionStart`, `SessionEnd` and `PreToolUse` — any other event would run a script with a payload it does not handle (D14's shape; U5 D16)"""
        self.assertEqual({"SessionStart", "SessionEnd", "PreToolUse"}, set(self.document.get("hooks", {})))


# MARK: - U5 D16 · the plugin's hooks file runs the guard before the shell and the simulator tool

class PluginHooksBeforeATool(unittest.TestCase):

    def test_runs_the_guard_in_two_groups__matching_bash_and_the_simulator_server(self):
        """`PreToolUse` holds two groups, `matcher` `Bash` and `mcp__Claude_Code_iOS_Simulator__.*`, each one command hook running the guard script with no argument and no `timeout` — a missing group lets that tool's commands through unjudged (U5 D2, D16)"""
        groups = read_json(HOOKS).get("hooks", {}).get("PreToolUse")

        self.assertEqual([{"matcher": matcher, "hooks": [{"type": "command", "command": GUARD_COMMAND}]}
                          for matcher in GUARD_MATCHERS], groups)


# MARK: - R8 · the settings snippet is the plugin's hooks map with the checkout named (D15; U2 check 7)

class SettingsSnippet(unittest.TestCase):

    def setUp(self):
        self.text = SNIPPET.read_text(encoding="utf-8")
        self.snippet = json.loads(self.text)
        self.plugin = read_json(HOOKS)

    def test_equals_the_plugins_hooks_file__once_its_placeholder_is_the_plugin_root(self):
        """with `/path/to/robolease/adapters/claude-code` replaced by `${CLAUDE_PLUGIN_ROOT}`, the snippet is the plugin's `hooks.json` — two forms that drift would install two behaviors (D15 "the two files are equal once one text is replaced by the other") (assumed Q2)"""
        self.assertEqual(self.plugin, json.loads(self.text.replace(SNIPPET_PLUGIN_FOLDER, PLUGIN_ROOT)))

    def test_runs_the_plugins_command_for_each_event__once_both_name_this_checkout(self):
        """with `/path/to/robolease` replaced by the checkout and `${CLAUDE_PLUGIN_ROOT}` by the plugin's folder, both forms run `/usr/bin/python3 "<checkout>/adapters/claude-code/scripts/robolease_hook.py" <event>` at session start and end, and the guard behind a test for its file before a tool, event for event (U2 check 7; 017 D2, row 9)"""
        script = PLUGIN / "scripts" / "robolease_hook.py"
        guard = PLUGIN / "scripts" / "robolease_guard.py"
        expected = {"SessionStart": '/usr/bin/python3 "%s" session-start' % script,
                    "SessionEnd": '/usr/bin/python3 "%s" session-end' % script,
                    "PreToolUse": GUARD_COMMAND_FORM % (guard, guard)}
        for event, command in expected.items():
            with self.subTest(event=event):
                from_snippet = command_of(self.snippet, event).replace(CHECKOUT_PLACEHOLDER, str(ROOT))
                from_plugin = command_of(self.plugin, event).replace(PLUGIN_ROOT, str(PLUGIN))

                self.assertEqual((command, command), (from_snippet, from_plugin))

    def test_sets_no_timeout_and_matchers_only_on_the_guards_groups(self):
        """no hook in the snippet has a `timeout`, no `SessionStart` or `SessionEnd` group a `matcher`, and the `PreToolUse` groups match `Bash` and the simulator server, in that order — session end fits the default budget, and a matcher on it would skip some ends (D11, D12; U2 check 7; U5 D16)"""
        events = self.snippet.get("hooks", {})
        groups = [group for event in events.values() for group in event]
        hooks = [hook for group in groups for hook in group.get("hooks", [])]
        session_groups = events.get("SessionStart", []) + events.get("SessionEnd", [])

        self.assertEqual(([], [], GUARD_MATCHERS),
                         ([group for group in session_groups if "matcher" in group],
                          [hook for hook in hooks if "timeout" in hook],
                          [group.get("matcher") for group in events.get("PreToolUse", [])]))
        self.assertTrue(hooks, self.snippet)


# MARK: - 017 D3 · only the guard commands changed; no hook widened (row 10)

class CommandsThatCannotBlock(unittest.TestCase):

    def test_keeps_the_session_start_and_session_end_strings_and_no_hook_has_args_timeout_or_on_failure__in_both_forms(self):
        """row 10: session start and end keep the base's commands, their failure being the one sign left that the checkout is gone, and no hook gains `args`, `timeout` or `onFailure` (017 D2, D3)"""
        plugin, snippet = read_json(HOOKS), read_json(SNIPPET)
        from_snippet = [command_of(snippet, event).replace(SNIPPET_PLUGIN_FOLDER, PLUGIN_ROOT)
                        for event in ("SessionStart", "SessionEnd")]
        hooks = [hook for document in (plugin, snippet) for groups in document.get("hooks", {}).values()
                 for group in groups for hook in group.get("hooks", [])]

        self.assertEqual([SESSION_START_COMMAND, SESSION_END_COMMAND],
                         [command_of(plugin, "SessionStart"), command_of(plugin, "SessionEnd")])
        self.assertEqual([SESSION_START_COMMAND, SESSION_END_COMMAND], from_snippet)
        self.assertEqual([], [hook for hook in hooks if any(key in hook for key in WIDENING_KEYS)])
        self.assertTrue(hooks)


# MARK: - R9 · the marketplace file lists the plugin under D16's names (D16; U2 check 8)

class MarketplaceFile(unittest.TestCase):

    def setUp(self):
        self.text = MARKETPLACE.read_text(encoding="utf-8")
        self.marketplace = json.loads(self.text)

    def the_one_entry(self):
        plugins = self.marketplace.get("plugins")
        self.assertIsInstance(plugins, list, self.text)
        self.assertEqual(1, len(plugins), self.text)
        return plugins[0]

    def test_is_named_robolease_and_owned_by_robolease_with_only_d16s_keys(self):
        """the file is `name` `robolease`, `owner` `{"name": "RoboLease"}` and `plugins`, nothing else — the install line `robolease@robolease` names it, and no person may be its owner (D16; U2 check 8)"""
        self.assertEqual(("robolease", {"name": "RoboLease"}, {"name", "owner", "plugins"}),
                         (self.marketplace.get("name"), self.marketplace.get("owner"), set(self.marketplace)))

    def test_lists_one_plugin_named_robolease_from_the_adapters_folder(self):
        """one entry, `name` `robolease`, `source` `./adapters/claude-code`, a `description` and no other key (D16; U2 check 8)"""
        entry = self.the_one_entry()

        self.assertEqual(("robolease", "./adapters/claude-code", {"name", "source", "description"}),
                         (entry.get("name"), entry.get("source"), set(entry)))
        self.assertIsInstance(entry.get("description"), str)
        self.assertTrue(entry["description"].strip())

    def test_sources_a_folder_that_holds_the_plugin_manifest(self):
        """the entry's `source`, from the repository root, holds `.claude-plugin/plugin.json` — an install from the marketplace would find no plugin (U2 check 8)"""
        source = ROOT / self.the_one_entry().get("source", "")

        self.assertTrue((source / ".claude-plugin" / "plugin.json").is_file(), source)

    def test_names_the_plugin_as_its_manifest_does(self):
        """the entry's `name` equals `plugin.json`'s `name` (U2 check 8)"""
        self.assertEqual(read_json(MANIFEST).get("name"), self.the_one_entry().get("name"))

    def test_holds_no_email_and_no_url(self):
        """the file holds no `@` and no `://` — the repository goes public with its history (D16 "No person's name, no email, no URL")"""
        self.assertEqual((False, False), ("@" in self.text, "://" in self.text))


# MARK: - R10 · the skill opens with its name and description (D14 "`skills/robolease/SKILL.md`"; U2 check 9)

class SkillFrontMatter(unittest.TestCase):

    def setUp(self):
        self.fields = front_matter(SKILL)

    def test_opens_with_front_matter_holding_a_name_and_a_description(self):
        """`SKILL.md` opens with `---` front matter whose `name` and `description` are not empty — the harness lists a skill by them and loads it by its description (D14; U2 check 9)"""
        self.assertIsNotNone(self.fields, "SKILL.md does not open with front matter between --- lines")
        self.assertEqual((True, True), (bool(self.fields.get("name")), bool(self.fields.get("description"))),
                         self.fields)


if __name__ == "__main__":
    unittest.main()
