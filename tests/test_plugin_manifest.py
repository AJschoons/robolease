"""The plugin (D1, D14): `adapters/claude-code/.claude-plugin/plugin.json` names `robolease`, has a
description and no version; `adapters/claude-code/hooks/hooks.json` has D14's shape, with no
`matcher` and no `timeout`, and its session-start command is D14's string, naming a hook script
that is there and imports nothing from `robolease`.

The plugin's skills (robolease-035 D16): its `skills/` holds its own usage skill, byte for byte as at
`96b468a`, and the setup skill, a file of its own that is byte for byte the root's
`skills/robolease-setup/SKILL.md`; the adapter's page says the adapter comes with two skills and
what the setup skill is for. The page's words are the Owner's copy: those tests pin what it must
name, not how it is put.

It reads files only and starts no subprocess, so it needs no `tests.support.scratch_env`."""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "adapters" / "claude-code"
SESSION_START_COMMAND = '/usr/bin/python3 "${CLAUDE_PLUGIN_ROOT}/scripts/robolease_hook.py" session-start'

PLUGIN_SKILLS = PLUGIN / "skills"
PLUGIN_USAGE_SKILL = PLUGIN_SKILLS / "robolease" / "SKILL.md"
PLUGIN_SETUP_SKILL = PLUGIN_SKILLS / "robolease-setup" / "SKILL.md"
ROOT_SETUP_SKILL = ROOT / "skills" / "robolease-setup" / "SKILL.md"
ADAPTER_PAGE = PLUGIN / "README.md"
# sha256 of `adapters/claude-code/skills/robolease/SKILL.md` as robolease-040 left it (`shasum -a 256 <path>`).
PLUGIN_USAGE_SKILL_AT_BASE = "efcc09b23f1034af8fc572a498b3605422f2d9a9f550938138c0fa5e7db56386"
LEASE_FIRST = 'robolease acquire --owner "$ROBOLEASE_OWNER"'
# "set RoboLease up", "setting it up", "sets a Mac up": a form of "set", up to three words, then "up".
SETS_UP = re.compile(r"(?i)\bset(?:s|ting)?\b(?:\W+\w+){0,3}?\W+up\b")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def bytes_or_none(path):
    return path.read_bytes() if path.is_file() else None


def paragraphs_of(text):
    """`text`'s paragraphs outside its fences, split at blank lines, each joined into one line; a list
    item starts a new one."""
    found, current, in_fence = [], [], False
    for line in text.splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if (not line.strip() or line.startswith("- ")) and current:
            found.append(" ".join(current))
            current = []
        if line.strip():
            current.append(line.strip())
    if current:
        found.append(" ".join(current))
    return found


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


# MARK: - robolease-035 D16 · the plugin ships its own usage skill and the setup skill

class PluginSkills(unittest.TestCase):

    def test_ships_exactly_its_usage_skill_and_the_setup_skill(self):
        """the plugin's `skills/` holds `robolease` and `robolease-setup`, nothing else — the root's usage skill added too would give a session two usage skills of one name (robolease-035 D16 "The plugin ships two skills … The root's usage skill is not added to the plugin")"""
        self.assertEqual({"robolease", "robolease-setup"}, {path.parent.name for path in PLUGIN_SKILLS.glob("*/SKILL.md")})

    def test_its_setup_skill_is_byte_for_byte_the_roots(self):
        """`adapters/claude-code/skills/robolease-setup/SKILL.md` holds the same bytes as `skills/robolease-setup/SKILL.md` — two copies that drift tell an agent two ways to set up (robolease-035 D16 "byte for byte the root's, and a test keeps the two equal")"""
        self.assertEqual(ROOT_SETUP_SKILL.read_bytes(), bytes_or_none(PLUGIN_SETUP_SKILL))

    def test_its_setup_skill_is_a_file_in_its_own_folder__not_a_link(self):
        """the setup skill and its folder in the plugin are no symbolic links — a plugin installed from a local path drops a link that leaves its folder (robolease-035 D16 "A copy, because a plugin installed from a local path keeps no link that leaves its folder")"""
        self.assertEqual((True, False, False),
                         (PLUGIN_SETUP_SKILL.is_file(), PLUGIN_SETUP_SKILL.parent.is_symlink(), PLUGIN_SETUP_SKILL.is_symlink()))

    def test_its_usage_skill_leases_first_and_falls_back_on_the_refusal__with_no_context_block(self):
        """with no context block, the skill gives the `acquire` line before the refused-once route — an agent that reads the refusal as the way in aims a command at a made-up simulator to be refused (040 D4; U39 F4)"""
        section = PLUGIN_USAGE_SKILL.read_text(encoding="utf-8").split("**No RoboLease context block**", 1)[1].split("\n\n", 1)[0]

        self.assertEqual((True, True), (LEASE_FIRST in section, "refused once" in section), section)
        self.assertLess(section.find(LEASE_FIRST), section.find("refused once"), section)

    def test_its_own_usage_skill_is_byte_for_byte_as_at_the_base(self):
        """the plugin's usage skill is byte for byte as robolease-040 left it — the guard's suites pin its context blocks and refusals (robolease-035 D16; robolease-036 D2, D5; 040 D4)"""
        self.assertEqual(PLUGIN_USAGE_SKILL_AT_BASE, hashlib.sha256(PLUGIN_USAGE_SKILL.read_bytes()).hexdigest())


# MARK: - robolease-035 D16 · the adapter's page says it comes with two skills

class AdapterPageNamesTwoSkills(unittest.TestCase):

    def setUp(self):
        self.text = ADAPTER_PAGE.read_text(encoding="utf-8")
        self.flat = " ".join(self.text.split())

    def test_says_the_adapter_comes_with_two_skills(self):
        """the page says "two skills" — a reader counts what the plugin installs (robolease-035 D16 "`adapters/claude-code/README.md` says the adapter comes with two skills")"""
        self.assertIn("two skills", self.flat.lower())

    def test_no_longer_says_three_hooks_and_a_skill(self):
        """the page's "three hooks and a skill" is gone — it would contradict the two skills (robolease-035 D16; "What is true at the base": `README.md:42,62` says "three hooks and a skill")"""
        self.assertNotIn("three hooks and a skill", self.flat)

    def test_says_what_the_setup_skill_is_for(self):
        """a paragraph naming the setup skill says it is for setting RoboLease up — the reader learns why a second skill is there (robolease-035 D16 "and what the second is for"; Language "The setup skill … for an agent asked to set RoboLease up") (assumed Q12)"""
        paragraphs = [one for one in paragraphs_of(self.text) if re.search(r"(?i)robolease-setup|setup skill", one)]

        self.assertTrue([one for one in paragraphs if SETS_UP.search(one)], paragraphs)


if __name__ == "__main__":
    unittest.main()
