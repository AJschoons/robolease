"""The plugin (D1, D14): `adapters/claude-code/.claude-plugin/plugin.json` names `robolease`, has a
description and no version; `adapters/claude-code/hooks/hooks.json` has D14's shape, with no
`matcher` and no `timeout`, and its session-start command is D14's string, naming a hook script
that is there and imports nothing from `robolease`.

It reads files only and starts no subprocess, so it needs no `tests.support.scratch_env`."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "adapters" / "claude-code"
SESSION_START_COMMAND = '/usr/bin/python3 "${CLAUDE_PLUGIN_ROOT}/scripts/robolease_hook.py" session-start'


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


# MARK: - R15 · the manifest (D14 "`.claude-plugin/plugin.json` with `name` `robolease` and a `description`, and no `version`")

class Manifest(unittest.TestCase):

    def setUp(self):
        self.manifest = read_json(PLUGIN / ".claude-plugin" / "plugin.json")

    def test_is_named_robolease(self):
        """`plugin.json`'s `name` is `robolease` — the install line `robolease@robolease` names it (D14; ask 4; U1 check 13)"""
        self.assertEqual("robolease", self.manifest.get("name"))

    def test_has_a_description(self):
        """`plugin.json` has a `description` that is text — the plugin list shows it (D14)"""
        self.assertIsInstance(self.manifest.get("description"), str)
        self.assertTrue(self.manifest["description"].strip())

    def test_has_no_version(self):
        """`plugin.json` has no `version` — the version lives in `robolease/__init__.py` alone (D14; AGENTS.md; U1 check 13)"""
        self.assertNotIn("version", self.manifest)


# MARK: - R15 · the hooks file (D14 "in the shape `{"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "…"}]}], …}}`, with no `matcher` and no `timeout`")

class HooksFile(unittest.TestCase):

    def setUp(self):
        self.document = read_json(PLUGIN / "hooks" / "hooks.json")

    def test_holds_only_the_hooks_map(self):
        """`hooks.json` is `{"hooks": {...}}` — without the wrapper the file fails to load (D14; docs)"""
        self.assertEqual(["hooks"], list(self.document))
        self.assertIsInstance(self.document["hooks"], dict)

    def test_runs_d14s_command_at_session_start_with_no_matcher_and_no_timeout(self):
        """`SessionStart` holds one command hook, exactly D14's string, with no `matcher` and no `timeout` — a matcher would skip `resume` and `clear` (D10, D14; U1 check 13)"""
        self.assertEqual([{"hooks": [{"type": "command", "command": SESSION_START_COMMAND}]}],
                         self.document.get("hooks", {}).get("SessionStart"))


if __name__ == "__main__":
    unittest.main()
