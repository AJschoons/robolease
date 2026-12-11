"""Every skill file the repository holds opens with front matter in one narrow form, kept clear of the
shapes a strict YAML reader refuses in a plain scalar.

A skill file is a file named `SKILL.md`, found by walking the checkout from its root, `.git` and
`.worktrees` skipped, so a skill added later is checked without being listed here. The rule below is
hand-written, not a YAML parser: `key: value` lines only, each value with none of the shapes YAML
1.2.2 refuses in a plain scalar (§7.3.3) and no leading indicator character (§5.3). It does not
refuse every value a strict reader does: a control character other than tab passes it. Its name and
description bounds are the open format's: https://agentskills.io/specification

For robolease-036 D3, rows F1 to F7: `npx skills add` skipped the Claude Code plugin's usage skill
because its description held `: `, and no test read that file's front matter strictly.
"""
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_FILE_NAME = "SKILL.md"
SKIPPED_FOLDERS = (".git", ".worktrees")
# The four skill files the repository tracked when this suite was written.
KNOWN_SKILL_FILES = (
    "skills/robolease/SKILL.md",
    "skills/robolease-setup/SKILL.md",
    "adapters/claude-code/skills/robolease/SKILL.md",
    "adapters/claude-code/skills/robolease-setup/SKILL.md",
)

FENCE = "---"
FIELD_LINE = re.compile(r"^([a-z][a-z0-9_-]*): (.+)$")
# The open format's name: lowercase letters and digits, single hyphens between them.
NAME_FORM = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_LIMIT = 64
DESCRIPTION_LIMIT = 1024
# YAML's indicator characters (YAML 1.2.2 §5.3); a plain scalar may start with a few of them, and this rule allows none.
INDICATORS = "-?:,[]{}#&*!|>'\"%@`"
# Shapes a plain scalar must never hold (YAML 1.2.2 §7.3.3), and a tab, which YAML allows and some readers do not.
REFUSED_INSIDE = (": ", " #", "\t")


def skill_files():
    """Every `SKILL.md` under the checkout's root, as paths relative to it, sorted."""
    found = []
    for folder, subfolders, files in os.walk(ROOT):
        subfolders[:] = [name for name in subfolders if name not in SKIPPED_FOLDERS]
        if SKILL_FILE_NAME in files:
            found.append((Path(folder) / SKILL_FILE_NAME).relative_to(ROOT).as_posix())
    return sorted(found)


def front_matter_lines(relpath):
    """The lines between the file's first line, `---`, and the next `---` line; None when the first line
    is not `---` or no `---` line follows it."""
    lines = (ROOT / relpath).read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != FENCE or FENCE not in lines[1:]:
        return None
    return lines[1:lines.index(FENCE, 1)]


def fields_of(relpath):
    """The front matter's `key: value` lines as a dict; a line in any other form is left out."""
    fields = {}
    for line in front_matter_lines(relpath) or []:
        match = FIELD_LINE.match(line)
        if match:
            fields[match.group(1)] = match.group(2)
    return fields


def plain_scalar_problems(value):
    """Why a strict reader would refuse `value` as a plain scalar, as a list; [] when it would not."""
    problems = ["holds %r" % shape for shape in REFUSED_INSIDE if shape in value]
    if value.endswith(":"):
        problems.append("ends with ':'")
    if value != value.strip(" "):
        problems.append("starts or ends with a space")
    if value[:1] and value[0] in INDICATORS:
        problems.append("starts with %r" % value[0])
    return problems


class SkillFrontMatter(unittest.TestCase):

    def setUp(self):
        self.files = skill_files()

    def test_f1_the_listing_finds_every_known_skill_file(self):
        """F1: the walk finds at least the four skill files the repository tracks — a listing that finds none would leave every other row with nothing to check"""
        self.assertEqual([], [relpath for relpath in KNOWN_SKILL_FILES if relpath not in self.files], self.files)

    def test_f2_opens_with_front_matter_between_two_fence_lines(self):
        """F2: the first line is `---` and a second `---` line follows — Claude Code reads front matter only from line 1, and a file with none is listed by no reader"""
        for relpath in self.files:
            with self.subTest(relpath):
                self.assertIsNotNone(front_matter_lines(relpath))

    def test_f3_holds_only_key_value_lines__each_key_once(self):
        """F3: every front-matter line is `key: value`, a lowercase key and a value that is not empty, no key twice — a blank, indented or repeated line is YAML a reader may take another way, or refuse"""
        for relpath in self.files:
            with self.subTest(relpath):
                lines = front_matter_lines(relpath) or []
                keys = [FIELD_LINE.match(line).group(1) for line in lines if FIELD_LINE.match(line)]

                self.assertEqual(([], []), ([line for line in lines if not FIELD_LINE.match(line)],
                                            sorted({key for key in keys if keys.count(key) > 1})))

    def test_f4_has_a_name_and_a_description(self):
        """F4: the front matter has `name` and `description` — the format requires both, and a harness lists a skill by its name and loads it by its description"""
        for relpath in self.files:
            with self.subTest(relpath):
                self.assertEqual({"name", "description"}, {"name", "description"} & set(fields_of(relpath)))

    def test_f5_every_value_is_a_plain_scalar_a_strict_reader_accepts(self):
        """F5: no value holds `: `, ` #` or a tab, ends with `:`, starts or ends with a space, or starts with an indicator — `npx skills` refused the whole file for one `: ` in a description"""
        for relpath in self.files:
            with self.subTest(relpath):
                self.assertEqual({}, {key: problems for key, value in fields_of(relpath).items()
                                      for problems in [plain_scalar_problems(value)] if problems})

    def test_f6_the_name_is_the_folders_name__in_the_formats_form(self):
        """F6: `name` equals the skill's folder name, lowercase letters, digits and single hyphens, at most 64 characters — the format requires it, and a reader may drop a skill whose name does not match"""
        for relpath in self.files:
            with self.subTest(relpath):
                name = fields_of(relpath).get("name", "")

                self.assertEqual((Path(relpath).parent.name, True, True),
                                 (name, bool(NAME_FORM.match(name)), len(name) <= NAME_LIMIT))

    def test_f7_the_description_is_1_to_1024_characters(self):
        """F7: `description` is 1 to 1024 characters — the format's bound on the text a harness keeps loaded"""
        for relpath in self.files:
            with self.subTest(relpath):
                description = fields_of(relpath).get("description", "")

                self.assertTrue(1 <= len(description) <= DESCRIPTION_LIMIT, len(description))


if __name__ == "__main__":
    unittest.main()
