"""The adapter's install forms (D14, D15, D16): the plugin's `hooks/hooks.json` runs the hook script
at session start and at session end; `adapters/claude-code/settings-snippet.json` is the same
hooks map for `settings.json`, naming the checkout where the plugin names its own folder; neither
sets a `timeout` or a `matcher`. The marketplace file `.claude-plugin/marketplace.json` at the
repository root lists the plugin under D16's names, and the skill `skills/robolease/SKILL.md`
opens with its `name` and `description`.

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

    def test_names_session_start_and_session_end_only(self):
        """the hooks map has exactly the events `SessionStart` and `SessionEnd` — any other event would run the hook script with an argument it does not handle (D14's shape)"""
        self.assertEqual({"SessionStart", "SessionEnd"}, set(self.document.get("hooks", {})))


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
        """with `/path/to/robolease` replaced by the checkout and `${CLAUDE_PLUGIN_ROOT}` by the plugin's folder, both forms run `/usr/bin/python3 "<checkout>/adapters/claude-code/scripts/robolease_hook.py" <event>`, event for event (U2 check 7)"""
        script = PLUGIN / "scripts" / "robolease_hook.py"
        expected = {"SessionStart": '/usr/bin/python3 "%s" session-start' % script,
                    "SessionEnd": '/usr/bin/python3 "%s" session-end' % script}
        for event, command in expected.items():
            with self.subTest(event=event):
                from_snippet = command_of(self.snippet, event).replace(CHECKOUT_PLACEHOLDER, str(ROOT))
                from_plugin = command_of(self.plugin, event).replace(PLUGIN_ROOT, str(PLUGIN))

                self.assertEqual((command, command), (from_snippet, from_plugin))

    def test_sets_no_timeout_and_no_matcher(self):
        """no hook group in the snippet has a `matcher` and no hook a `timeout` — session end fits the default budget in both forms (D11, D12; U2 check 7)"""
        groups = [group for event in self.snippet.get("hooks", {}).values() for group in event]
        hooks = [hook for group in groups for hook in group.get("hooks", [])]

        self.assertEqual(([], []), ([group for group in groups if "matcher" in group],
                                    [hook for hook in hooks if "timeout" in hook]))
        self.assertTrue(hooks, self.snippet)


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
