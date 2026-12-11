"""`robolease-admin skills --to DIR [--replace]` (robolease-035 U2; D12's S1 to S10, D18). It copies
each skill this install holds to `DIR/<name>/SKILL.md`, making the folders it needs, and prints one
line per skill naming the path. A file that already holds the same bytes is left, and its line says
it is unchanged. A file in the way that differs stops the whole copy, exit 5, naming `--replace`;
with `--replace` only those files are written over. A symbolic link at `DIR/<name>` or at
`DIR/<name>/SKILL.md` is never written through, with or without `--replace`. The skills come from
`robolease/skills` beside the package, else the checkout's root `skills/`. The verb reads none of the
pool's state, takes no `--spec`, and names no harness.

The `pyproject.toml` settings that put the skills in the package are in `test_packaging`; the verb's
place in `robolease-admin --help` and its option lines are in `test_admin_usage` and
`test_verb_help`.

Every command runs as `bin/robolease-admin`, or as a copy of it beside a copy of the package, under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`. Which stream a copied or unchanged
skill's line is on is not pinned: those tests read both streams. A "line" the brief counts is a line
of standard output and standard error together, blank lines left out. Every `DIR` a test passes is
absolute and has no symbolic link in it unless the test says so, so the path a line names is the
same however the verb spells it."""
import os
import re
import shutil
import stat
import subprocess
import unittest

from tests.lease_harness import ADMIN, ROOT, TIMEOUT, LeaseTestCase, both_streams, contents_of, lines_with

SKILL_NAMES = ("robolease", "robolease-setup")
USAGE = "usage: robolease-admin skills"
REPLACE = "--replace"
# A modification time before any test runs: a file written again shows a later one.
OLD_MTIME_NS = 1700000000 * 1000000000
EDITED = b"---\nname: robolease\ndescription: Edited by hand for a test.\n---\n\nA local note.\n"
EDITED_SETUP = b"---\nname: robolease-setup\ndescription: Edited by hand for a test.\n---\n\nA local note.\n"
LINKED_TO = b"---\nname: robolease\ndescription: The file a link points at, for a test.\n---\n"
# What a copied install's own skills hold: invented, and unlike the checkout's, so a copy read from
# the wrong place shows.
PACKAGE_COPY = {
    "robolease": b"---\nname: robolease\ndescription: The package's copy, for a test.\n---\n",
    "robolease-setup": b"---\nname: robolease-setup\ndescription: The package's copy, for a test.\n---\n",
}
ROOT_COPY = {
    "robolease": b"---\nname: robolease\ndescription: The root's copy, for a test.\n---\n",
    "robolease-setup": b"---\nname: robolease-setup\ndescription: The root's copy, for a test.\n---\n",
}
# S10: a harness, or a harness's folder, named in any case.
HARNESS_WORDS = re.compile(r"claude|codex|cursor|copilot|gemini|windsurf", re.IGNORECASE)


def root_skill(name):
    """The checkout's own copy of the skill, `skills/<name>/SKILL.md`: what a copy made from this
    checkout holds."""
    return (ROOT / "skills" / name / "SKILL.md").read_bytes()


def mtime_ns(path):
    return os.lstat(str(path)).st_mtime_ns


def printed_lines(result):
    """Standard output's lines, then standard error's, blank ones left out."""
    return [line for line in both_streams(result).splitlines() if line.strip()]


def names(path, text):
    """`text` names `path`, and not only as the start of a longer name: `DIR/robolease` is not named
    by `DIR/robolease-setup`."""
    return re.search(re.escape(str(path)) + r"(?![\w-])", text) is not None


class SkillsCase(LeaseTestCase):
    """`DIR` is `agent-skills` in the scratch directory: its parent is there, it is not, until a test
    makes it."""

    def setUp(self):
        super().setUp()
        self.target = self.scratch / "agent-skills"

    def skills(self, *args, env=None):
        """`robolease-admin skills <args>`, waited for."""
        return self.admin("skills", *args, env=env)

    def skills_to(self, target, *args):
        """`robolease-admin skills --to <target> <args>`, waited for."""
        return self.admin("skills", "--to", str(target), *args)

    def skill_file(self, name, target=None):
        return (self.target if target is None else target) / name / "SKILL.md"

    def given_old_file(self, path, data):
        """`path` holds `data`, last modified at `OLD_MTIME_NS`. Returns the path."""
        written = self.given_bytes(path, data)
        os.utime(str(written), ns=(OLD_MTIME_NS, OLD_MTIME_NS))
        return written

    def given_skill_file(self, name, data):
        return self.given_old_file(self.skill_file(name), data)

    def given_read_only(self, path):
        """`path`, a folder, may be read and not written until the test ends."""
        os.chmod(str(path), 0o555)
        self.addCleanup(os.chmod, str(path), 0o755)

    def without_scratch(self, text):
        """`text` with the scratch directory's path and the checkout's left out: a path the test
        chose is not the verb naming a harness."""
        return text.replace(str(self.scratch), "<scratch>").replace(str(ROOT), "<checkout>")

    def harness_words_in(self, result):
        return HARNESS_WORDS.findall(self.without_scratch(both_streams(result)))


# MARK: - S1 · it copies each skill to DIR/<name>/SKILL.md, making the folders, one line each

class CopiesIntoAFolder(SkillsCase):

    def test_writes_both_skill_files_equal_to_the_checkouts_and_exits_0__into_an_empty_folder(self):
        """both skills land in an empty folder byte for byte — a copy that differs is a skill the harness loads wrong (S1; U2 row "`skills --to <empty folder>` → exit 0, both `SKILL.md` files equal the root's")"""
        self.target.mkdir()

        result = self.skills_to(self.target)

        self.assertEqual((0, root_skill("robolease"), root_skill("robolease-setup")),
                         (result.returncode, contents_of(self.skill_file("robolease")),
                          contents_of(self.skill_file("robolease-setup"))), result.stderr)

    def test_makes_the_folder_and_both_skill_folders__when_the_folder_is_missing(self):
        """a `DIR` not yet there is made — a person pointing at a fresh skills folder would otherwise have to make it first (S1 "makes `DIR` and each `<name>` folder when missing")"""
        result = self.skills_to(self.target)

        self.assertEqual((0, root_skill("robolease"), root_skill("robolease-setup")),
                         (result.returncode, contents_of(self.skill_file("robolease")),
                          contents_of(self.skill_file("robolease-setup"))), result.stderr)

    def test_leaves_nothing_in_the_folder_but_the_two_skill_files__after_a_copy(self):
        """only `DIR/<name>/SKILL.md` is written — a leftover partial or extra file is something the harness may load as a skill (S1 "copies each skill … to `DIR/<name>/SKILL.md`"; Hotspot "whether any path writes outside `DIR/<name>/SKILL.md`")"""
        self.skills_to(self.target)

        self.assertEqual((("directory", ["robolease", "robolease-setup"]), ("directory", ["SKILL.md"]),
                          ("directory", ["SKILL.md"])),
                         (contents_of(self.target), contents_of(self.target / "robolease"),
                          contents_of(self.target / "robolease-setup")))

    def test_prints_one_line_naming_each_path_written__into_an_empty_folder(self):
        """each skill gets one line with the path it wrote — the person learns where the files went (S1 "prints one line per skill with the path written")"""
        result = self.skills_to(self.target)

        self.assertEqual([1, 1], [len([line for line in printed_lines(result) if names(self.skill_file(name), line)])
                                  for name in SKILL_NAMES], both_streams(result))

    def test_makes_the_folders_parents_too__when_they_are_missing(self):
        """a `DIR` two folders deep under nothing is made whole — a project's skills folder often sits in a folder not yet there (S1 "makes `DIR` … when missing") (assumed Q3)"""
        deeper = self.scratch / "project" / "agent-folder" / "skills"

        result = self.skills_to(deeper)

        self.assertEqual((0, root_skill("robolease"), root_skill("robolease-setup")),
                         (result.returncode, contents_of(self.skill_file("robolease", deeper)),
                          contents_of(self.skill_file("robolease-setup", deeper))), result.stderr)

    def test_writes_under_the_current_folder__for_a_relative_folder(self):
        """a relative `DIR` is read against the folder the command runs in — reading it against HOME or the install would put the skills where the person did not ask (S1 "`DIR/<name>/SKILL.md`") (assumed Q4)"""
        result = self.skills("--to", "relative-skills")

        self.assertEqual((0, root_skill("robolease"), root_skill("robolease-setup")),
                         (result.returncode, contents_of(self.skill_file("robolease", self.work / "relative-skills")),
                          contents_of(self.skill_file("robolease-setup", self.work / "relative-skills"))),
                         result.stderr)

    def test_writes_into_the_links_target__when_the_folder_itself_is_a_symbolic_link(self):
        """a `DIR` that is a link to a folder is written into — a skills folder kept in a dotfiles checkout and linked into place is common, and S5 names only `DIR/<name>` and `DIR/<name>/SKILL.md` (S5) (assumed Q5)"""
        real = self.scratch / "dotfiles-skills"
        real.mkdir()
        os.symlink(str(real), str(self.target))

        result = self.skills_to(self.target)

        self.assertEqual((0, root_skill("robolease"), root_skill("robolease-setup"), str(real)),
                         (result.returncode, contents_of(self.skill_file("robolease", real)),
                          contents_of(self.skill_file("robolease-setup", real)), os.readlink(str(self.target))),
                         result.stderr)

    def test_names_no_harness__in_the_lines_of_a_copy(self):
        """the lines of a copy name no harness — the core names none, and the person chose the folder (S10 "no line of the verb … names a harness or a harness's folder"; D18)"""
        result = self.skills_to(self.target)

        self.assertEqual((0, []), (result.returncode, self.harness_words_in(result)), both_streams(result))


# MARK: - S2 · a file that already holds the same bytes is left, and its line says unchanged

class SameBytesAlreadyThere(SkillsCase):
    """Both skill files already in `DIR`, each byte for byte the checkout's, last modified at
    `OLD_MTIME_NS`."""

    def setUp(self):
        super().setUp()
        for name in SKILL_NAMES:
            self.given_skill_file(name, root_skill(name))

    def test_exits_0_leaving_both_modification_times__when_both_files_hold_the_same_bytes(self):
        """a second copy writes nothing — rewriting identical files churns a folder another tool may watch (S2 "is left … exit 0"; U2 row "again → exit 0 … modification times unchanged")"""
        result = self.skills_to(self.target)

        self.assertEqual((0, OLD_MTIME_NS, OLD_MTIME_NS),
                         (result.returncode, mtime_ns(self.skill_file("robolease")),
                          mtime_ns(self.skill_file("robolease-setup"))), result.stderr)

    def test_says_each_skill_is_unchanged__when_both_files_hold_the_same_bytes(self):
        """each skill's line names its path and says unchanged — a person must not read a no-op as a write (S2 "its line says it is unchanged"; U2 row "both lines say unchanged")"""
        result = self.skills_to(self.target)

        self.assertEqual([1, 1], [len(lines_with(both_streams(result), str(self.skill_file(name)), "unchanged"))
                                  for name in SKILL_NAMES], both_streams(result))


class OneSameOneMissing(SkillsCase):
    """`DIR/robolease-setup/SKILL.md` holds the checkout's bytes, last modified at `OLD_MTIME_NS`;
    `DIR/robolease` is not there."""

    def setUp(self):
        super().setUp()
        self.given_skill_file("robolease-setup", root_skill("robolease-setup"))

    def test_writes_the_missing_skill_and_leaves_the_same_one__when_one_is_there(self):
        """the missing skill is written and the same one is left — an up-to-date copy must not stop the other being added (S1 with S2, each "a skill whose file … holds the same bytes is left")"""
        result = self.skills_to(self.target)

        self.assertEqual((0, root_skill("robolease"), OLD_MTIME_NS),
                         (result.returncode, contents_of(self.skill_file("robolease")),
                          mtime_ns(self.skill_file("robolease-setup"))), result.stderr)

    def test_says_unchanged_only_for_the_skill_already_there__when_one_is_there(self):
        """the left skill's line says unchanged and the written one's does not — otherwise the person cannot tell which was written (S1 "the path written"; S2 "its line says it is unchanged")"""
        result = self.skills_to(self.target)
        text = both_streams(result)

        self.assertEqual((1, 1),
                         (len(lines_with(text, str(self.skill_file("robolease-setup")), "unchanged")),
                          len([line for line in lines_with(text, without=("unchanged",))
                               if names(self.skill_file("robolease"), line)])), text)


# MARK: - S3 · a file in the way that differs: nothing written for any skill, exit 5, --replace named

class EditedFileInTheWay(SkillsCase):
    """`DIR/robolease/SKILL.md` was edited by hand; `DIR/robolease-setup/SKILL.md` holds the
    checkout's bytes. Both last modified at `OLD_MTIME_NS`."""

    def setUp(self):
        super().setUp()
        self.given_skill_file("robolease", EDITED)
        self.given_skill_file("robolease-setup", root_skill("robolease-setup"))

    def test_exits_5_writing_neither_file__when_one_file_was_edited(self):
        """an edited skill is kept and the other is not touched — overwriting a person's edit unasked loses their work, and writing one skill then refusing another leaves a mixed pair (S3 "nothing is written for any skill … exit 5"; U2 row "one file edited, again → exit 5, neither file written")"""
        result = self.skills_to(self.target)

        self.assertEqual((5, EDITED, OLD_MTIME_NS, OLD_MTIME_NS),
                         (result.returncode, contents_of(self.skill_file("robolease")),
                          mtime_ns(self.skill_file("robolease")), mtime_ns(self.skill_file("robolease-setup"))),
                         result.stderr)

    def test_names_the_edited_file_and_replace_on_standard_error__when_one_file_was_edited(self):
        """the refusal names the edited file and `--replace` — the person learns what is in the way and how through (S3 "each one in the way is named on standard error with `--replace` as the way through"; U2 row "the edited one named")"""
        result = self.skills_to(self.target)

        self.assertEqual((5, True, True),
                         (result.returncode, names(self.skill_file("robolease"), result.stderr),
                          REPLACE in result.stderr), result.stderr)

    def test_names_no_harness__in_the_lines_of_a_refusal_for_an_edited_file(self):
        """the refusal names no harness (S10 "no line of the verb … names a harness or a harness's folder")"""
        result = self.skills_to(self.target)

        self.assertEqual((5, []), (result.returncode, self.harness_words_in(result)), both_streams(result))


class EditedFileAndMissingFile(SkillsCase):
    """`DIR/robolease/SKILL.md` was edited by hand; `DIR/robolease-setup` is not there."""

    def setUp(self):
        super().setUp()
        self.given_skill_file("robolease", EDITED)

    def test_exits_5_making_no_folder_for_the_missing_skill__when_the_other_was_edited(self):
        """the missing skill is not written either — a refusal that still adds one skill leaves the person with half an install and a false exit 5 (S3 "nothing is written for any skill"; Hotspot "writes one skill and then refuses another")"""
        result = self.skills_to(self.target)

        self.assertEqual((5, ("directory", ["robolease"]), EDITED),
                         (result.returncode, contents_of(self.target), contents_of(self.skill_file("robolease"))),
                         result.stderr)


class BothFilesEdited(SkillsCase):

    def setUp(self):
        super().setUp()
        self.given_skill_file("robolease", EDITED)
        self.given_skill_file("robolease-setup", EDITED_SETUP)

    def test_names_both_files_on_standard_error__when_both_were_edited(self):
        """every file in the way is named, not just the first — otherwise the person fixes one and meets the next (S3 "each one in the way is named on standard error")"""
        result = self.skills_to(self.target)

        self.assertEqual((5, True, True),
                         (result.returncode, names(self.skill_file("robolease"), result.stderr),
                          names(self.skill_file("robolease-setup"), result.stderr)), result.stderr)


# MARK: - S4 · --replace overwrites the files that differ, and no other file in DIR

class ReplaceOverAnEditedFile(SkillsCase):
    """`DIR/robolease/SKILL.md` was edited by hand; `DIR/robolease-setup/SKILL.md` holds the
    checkout's bytes; `DIR/notes.txt` and `DIR/robolease/notes.md` are the person's own. All last
    modified at `OLD_MTIME_NS`."""

    def setUp(self):
        super().setUp()
        self.given_skill_file("robolease", EDITED)
        self.given_skill_file("robolease-setup", root_skill("robolease-setup"))
        self.third = self.given_old_file(self.target / "notes.txt", b"the person's own notes\n")
        self.beside = self.given_old_file(self.target / "robolease" / "notes.md", b"a note beside the skill\n")

    def test_writes_this_installs_copy_over_the_edited_file__with_replace(self):
        """`--replace` brings a stale or edited skill up to this install's — the way through after an upgrade (S4 "`--replace` overwrites those files"; U2 row "`--replace` → exit 0, both equal the root's")"""
        result = self.skills_to(self.target, REPLACE)

        self.assertEqual((0, root_skill("robolease"), root_skill("robolease-setup")),
                         (result.returncode, contents_of(self.skill_file("robolease")),
                          contents_of(self.skill_file("robolease-setup"))), result.stderr)

    def test_leaves_a_third_file_in_the_folder_and_one_in_a_skill_folder__with_replace(self):
        """the person's other files survive `--replace` — it replaces skill files, not folders (S4 "and no other file in `DIR`"; U2 row "a third file put in `DIR` is untouched")"""
        result = self.skills_to(self.target, REPLACE)

        self.assertEqual((0, b"the person's own notes\n", OLD_MTIME_NS, b"a note beside the skill\n", OLD_MTIME_NS),
                         (result.returncode, contents_of(self.third), mtime_ns(self.third),
                          contents_of(self.beside), mtime_ns(self.beside)), result.stderr)

    def test_leaves_the_file_that_holds_the_same_bytes__with_replace(self):
        """`--replace` writes only what differs — the same bytes are left as S2 leaves them (S4 "overwrites those files and no other file"; S2)"""
        result = self.skills_to(self.target, REPLACE)

        self.assertEqual((0, OLD_MTIME_NS), (result.returncode, mtime_ns(self.skill_file("robolease-setup"))),
                         result.stderr)


class ReplaceIntoAnEmptyFolder(SkillsCase):

    def test_writes_both_skill_files__with_replace_into_an_empty_folder(self):
        """`--replace` with nothing in the way is a plain copy — a person who always passes it must still get both skills (S1; S4)"""
        self.target.mkdir()

        result = self.skills_to(self.target, REPLACE)

        self.assertEqual((0, root_skill("robolease"), root_skill("robolease-setup")),
                         (result.returncode, contents_of(self.skill_file("robolease")),
                          contents_of(self.skill_file("robolease-setup"))), result.stderr)


# MARK: - S5 · a symbolic link at DIR/<name> or DIR/<name>/SKILL.md is never written through

class LinkedSkillFolder(SkillsCase):
    """`DIR/robolease` is a link to `elsewhere`, a folder holding a `SKILL.md` of its own;
    `DIR/robolease-setup` is not there."""

    def setUp(self):
        super().setUp()
        self.elsewhere = self.scratch / "elsewhere"
        self.given_bytes(self.elsewhere / "SKILL.md", LINKED_TO)
        self.target.mkdir()
        self.link = self.target / "robolease"
        os.symlink(str(self.elsewhere), str(self.link))

    def assertLeftAlone(self, result):
        """Exit 5, the link's target byte for byte, the link where it was, and no setup skill."""
        self.assertEqual((5, LINKED_TO, str(self.elsewhere), None),
                         (result.returncode, contents_of(self.elsewhere / "SKILL.md"), os.readlink(str(self.link)),
                          contents_of(self.target / "robolease-setup")), result.stderr)

    def test_exits_5_writing_nothing_and_leaving_the_links_target__for_a_linked_skill_folder(self):
        """a linked skill folder is not written through — the link may point into an install a rebuild owns, or at another copy the person keeps (S5 "never written through … it is named, nothing is written, exit 5"; U2 row "`DIR/robolease` a symbolic link → exit 5 … the link's target unchanged")"""
        self.assertLeftAlone(self.skills_to(self.target))

    def test_exits_5_writing_nothing_and_leaving_the_links_target__for_a_linked_skill_folder_with_replace(self):
        """`--replace` does not replace a link either (S5 "with or without `--replace`"; U2 row "exit 5 with and without `--replace`")"""
        self.assertLeftAlone(self.skills_to(self.target, REPLACE))

    def test_names_the_link__for_a_linked_skill_folder(self):
        """the refusal names the link — the person learns which path to look at (S5 "it is named")"""
        result = self.skills_to(self.target)

        self.assertEqual((5, True), (result.returncode, names(self.link, both_streams(result))), both_streams(result))

    def test_names_no_harness__in_the_lines_of_a_refusal_for_a_link(self):
        """the refusal names no harness (S10 "no line of the verb … names a harness or a harness's folder")"""
        result = self.skills_to(self.target)

        self.assertEqual((5, []), (result.returncode, self.harness_words_in(result)), both_streams(result))


class LinkedSkillFile(SkillsCase):
    """`DIR/robolease` is a folder; its `SKILL.md` is a link to `elsewhere.md`. `DIR/robolease-setup`
    is not there."""

    def setUp(self):
        super().setUp()
        self.elsewhere = self.given_bytes(self.scratch / "elsewhere.md", LINKED_TO)
        (self.target / "robolease").mkdir(parents=True)
        self.link = self.skill_file("robolease")
        os.symlink(str(self.elsewhere), str(self.link))

    def assertLeftAlone(self, result):
        """Exit 5, the link's target byte for byte, the link where it was, and no setup skill."""
        self.assertEqual((5, LINKED_TO, str(self.elsewhere), None),
                         (result.returncode, contents_of(self.elsewhere), os.readlink(str(self.link)),
                          contents_of(self.target / "robolease-setup")), result.stderr)

    def test_exits_5_writing_nothing_and_leaving_the_links_target__for_a_linked_skill_file(self):
        """a linked `SKILL.md` is not written through — it would change the file the link points at (S5 "a `DIR/<name>/SKILL.md` that is a symbolic link is never written through or replaced … exit 5")"""
        self.assertLeftAlone(self.skills_to(self.target))

    def test_exits_5_writing_nothing_and_leaving_the_links_target__for_a_linked_skill_file_with_replace(self):
        """`--replace` does not replace the link with a file either (S5 "with or without `--replace`")"""
        self.assertLeftAlone(self.skills_to(self.target, REPLACE))


class LinkedSkillFileWithTheSameBytes(SkillsCase):
    """`DIR/robolease/SKILL.md` is a link to `elsewhere.md`, which holds the checkout's bytes for the
    usage skill: what a link made by hand into another install looks like."""

    def setUp(self):
        super().setUp()
        self.elsewhere = self.given_bytes(self.scratch / "elsewhere.md", root_skill("robolease"))
        (self.target / "robolease").mkdir(parents=True)
        self.link = self.skill_file("robolease")
        os.symlink(str(self.elsewhere), str(self.link))

    def test_exits_5_leaving_the_link__when_a_linked_skill_file_holds_the_same_bytes(self):
        """a link is refused even when what it points at matches — S5's words have no exception, and a link that matches today stops matching on the next upgrade (S5 "is never written through or replaced … it is named, nothing is written, exit 5") (assumed Q6)"""
        result = self.skills_to(self.target)

        self.assertEqual((5, str(self.elsewhere), None),
                         (result.returncode, os.readlink(str(self.link)), contents_of(self.target / "robolease-setup")),
                         result.stderr)


# MARK: - S6, S9 · a line the verb does not take is exit 2 with the usage line, and writes nothing

class UsageLines(SkillsCase):

    def assertRefusedWritingNothing(self, result):
        """Exit 2, the verb's usage line on standard error, and nothing in the work folder or HOME."""
        self.assertEqual((2, True, ("directory", []), ("directory", [])),
                         (result.returncode, result.stderr.startswith(USAGE), contents_of(self.work),
                          contents_of(self.home)), result.stderr)

    def test_exits_2_with_the_usage_line_writing_nothing__with_no_to(self):
        """`skills` alone is refused — there is no default folder, because the core names no harness (S6 "without `--to`, exit 2 with the usage line, and nothing is written"; D12 "There is no default for `DIR`"; U2 row "no `--to` → exit 2")"""
        self.assertRefusedWritingNothing(self.skills())

    def test_exits_2_with_the_usage_line_writing_nothing__with_replace_and_no_to(self):
        """`--replace` alone is still no `--to` (S6)"""
        self.assertRefusedWritingNothing(self.skills(REPLACE))

    def test_exits_2_with_the_usage_line_writing_nothing__for_to_with_no_folder(self):
        """`--to` with no folder after it names no folder (S6; D12 "`--to DIR`")"""
        self.assertRefusedWritingNothing(self.skills("--to"))

    def test_exits_2_with_the_usage_line_making_no_folder__for_an_extra_word(self):
        """a word the verb does not take is refused before anything is made — a mistyped line must not copy (D12's line `skills --to DIR [--replace]`; every admin verb's usage error prints its usage line, test_admin_usage R2) (assumed Q7)"""
        result = self.skills("--to", str(self.target), "extra")

        self.assertEqual((2, True, None),
                         (result.returncode, result.stderr.startswith(USAGE), contents_of(self.target)), result.stderr)

    def test_exits_2_with_the_usage_line_naming_the_empty_value_writing_nothing__for_an_empty_to(self):
        """`--to ""` is refused, not read as the current folder — an unset variable in `--to "$X"` must not copy into wherever the shell stands (the Owner, 2026-12-10: "Refuse it (exit 2)", writes nothing, its message names the empty value)"""
        result = self.skills("--to", "")

        self.assertRefusedWritingNothing(result)
        self.assertEqual([True], [("--to" in line and '""' in line) for line in result.stderr.splitlines()[-1:]],
                         result.stderr)

    def test_exits_2_with_the_usage_line_making_no_folder__for_spec(self):
        """`skills` has no `--spec` — it uses no pool, and taking the option would suggest it does (S9 "has no `--spec` option") (assumed Q7)"""
        result = self.skills("--to", str(self.target), "--spec", str(self.spec_path))

        self.assertEqual((2, True, None),
                         (result.returncode, result.stderr.startswith(USAGE), contents_of(self.target)), result.stderr)


# MARK: - S7 · the skills come from beside the package, else the checkout's root, else exit 5

class CopiedInstall(SkillsCase):
    """`install/` holds a copy of the `robolease` package and of `bin/robolease-admin`, which puts its
    parent's parent first on `sys.path` as it does in the checkout. The copy has no `skills` folder of
    its own and there is no `install/skills`, until a test puts one there."""

    def setUp(self):
        super().setUp()
        self.install = self.scratch / "install"
        shutil.copytree(str(ROOT / "robolease"), str(self.install / "robolease"),
                        ignore=shutil.ignore_patterns("__pycache__", "skills"))
        (self.install / "bin").mkdir()
        shutil.copy2(str(ADMIN), str(self.install / "bin" / "robolease-admin"))

    def given_package_skills(self, copies):
        """The copied package's own `robolease/skills/<name>/SKILL.md`, as a built package holds them."""
        for name, data in copies.items():
            self.given_bytes(self.install / "robolease" / "skills" / name / "SKILL.md", data)

    def given_root_skills(self, copies):
        """`install/skills/<name>/SKILL.md`, beside the package as a checkout's root `skills/` is."""
        for name, data in copies.items():
            self.given_bytes(self.install / "skills" / name / "SKILL.md", data)

    def copied_skills_to(self, target):
        """The copy's `robolease-admin skills --to <target>`, waited for."""
        return subprocess.run(
            [str(self.install / "bin" / "robolease-admin"), "skills", "--to", str(target)],
            cwd=str(self.work),
            env=self.env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def written(self):
        return (contents_of(self.skill_file("robolease")), contents_of(self.skill_file("robolease-setup")))

    def test_copies_the_packages_skills__when_only_the_package_holds_them(self):
        """an installed package's own skills are found — a pipx or Homebrew install has no checkout root (S7 "it finds the skills beside the package (`robolease/skills`)"; U2 row "the package folder copied to a scratch folder with `skills/` inside it and no root `skills/` … → exit 0")"""
        self.given_package_skills(PACKAGE_COPY)

        result = self.copied_skills_to(self.target)

        self.assertEqual((0, (PACKAGE_COPY["robolease"], PACKAGE_COPY["robolease-setup"])),
                         (result.returncode, self.written()), result.stderr)

    def test_copies_the_packages_skills_over_the_roots__when_both_hold_them(self):
        """beside the package comes first — the root's copy is the fallback, not a rival (S7 "beside the package … and, when that folder is missing, at the checkout's root")"""
        self.given_package_skills(PACKAGE_COPY)
        self.given_root_skills(ROOT_COPY)

        result = self.copied_skills_to(self.target)

        self.assertEqual((0, (PACKAGE_COPY["robolease"], PACKAGE_COPY["robolease-setup"])),
                         (result.returncode, self.written()), result.stderr)

    def test_copies_the_roots_skills__when_the_package_holds_none(self):
        """with no `robolease/skills`, the `skills/` beside the package's folder is read — that is how a checkout run finds them, wherever the checkout is (S7 "when that folder is missing, at the checkout's root `skills/`"; base fact "`robolease/admin.py`'s parent's parent holds `skills/`")"""
        self.given_root_skills(ROOT_COPY)

        result = self.copied_skills_to(self.target)

        self.assertEqual((0, (ROOT_COPY["robolease"], ROOT_COPY["robolease-setup"])),
                         (result.returncode, self.written()), result.stderr)

    def test_exits_5_with_one_line_writing_no_skill__when_neither_holds_them(self):
        """an install with no skills says so once and writes nothing — an empty `DIR` would look like success (S7 "with neither, one line and exit 5"; U2 row "with neither → exit 5")"""
        result = self.copied_skills_to(self.target)

        self.assertEqual((5, 1, True),
                         (result.returncode, len(printed_lines(result)),
                          contents_of(self.target) in (None, ("directory", []))), both_streams(result))

    def test_exits_5_with_one_line_writing_no_skill__when_the_packages_skills_folder_is_empty_beside_a_root_one(self):
        """an empty `robolease/skills` is not a missing one, so the root's copy is not read — a broken package must not quietly copy a checkout's skills (S7 "when that folder is missing, at the checkout's root"; the Owner, 2026-12-10: test U2's untested branches)"""
        (self.install / "robolease" / "skills").mkdir()
        self.given_root_skills(ROOT_COPY)

        result = self.copied_skills_to(self.target)

        self.assertEqual((5, 1, True),
                         (result.returncode, len(printed_lines(result)),
                          contents_of(self.target) in (None, ("directory", []))), both_streams(result))

    def test_exits_5_with_one_line_naming_the_folder__when_the_packages_skills_folder_cannot_be_read(self):
        """a `robolease/skills` that cannot be listed is one line naming it, not a traceback, and the root's copy is not read instead (S7; S8's "one line and exit 5"; the Owner, 2026-12-10: test U2's untested branches)"""
        self.given_package_skills(PACKAGE_COPY)
        self.given_root_skills(ROOT_COPY)
        package_skills = self.install / "robolease" / "skills"
        os.chmod(str(package_skills), 0o000)
        self.addCleanup(os.chmod, str(package_skills), 0o755)

        result = self.copied_skills_to(self.target)

        self.assertEqual((5, 1, True, True),
                         (result.returncode, len(printed_lines(result)), names(package_skills, result.stderr),
                          contents_of(self.target) in (None, ("directory", []))), both_streams(result))

    def test_names_no_harness__in_the_line_for_no_skills_found(self):
        """the no-skills line names no harness (S10 "no line of the verb … names a harness or a harness's folder")"""
        result = self.copied_skills_to(self.target)

        self.assertEqual((5, []), (result.returncode, self.harness_words_in(result)), both_streams(result))


# MARK: - S8 · a DIR that cannot be made or written: one line, exit 5, no half-written skill folder

class FolderThatCannotBeWritten(SkillsCase):

    def test_exits_5_with_one_line__when_the_folder_cannot_be_made_under_a_file(self):
        """a `DIR` under a file cannot be made — one line says so, not a traceback, and the file is kept (S8 "a `DIR` that cannot be made … is one line and exit 5")"""
        blocker = self.given_bytes(self.scratch / "not-a-folder", b"a file, not a folder\n")

        result = self.skills_to(blocker / "skills")

        self.assertEqual((5, 1, b"a file, not a folder\n"),
                         (result.returncode, len(printed_lines(result)), contents_of(blocker)), both_streams(result))

    def test_exits_5_with_one_line_leaving_the_folder_empty__when_the_folder_is_read_only(self):
        """a `DIR` that cannot be written into is one line and nothing in it (S8 "a `DIR` that cannot be … written is one line and exit 5, with nothing left half-written")"""
        self.target.mkdir()
        self.given_read_only(self.target)

        result = self.skills_to(self.target)

        self.assertEqual((5, 1, ("directory", [])),
                         (result.returncode, len(printed_lines(result)), contents_of(self.target)), both_streams(result))

    def test_exits_5_leaving_the_skill_folder_empty__when_a_skill_folder_is_read_only(self):
        """a skill folder the copy cannot finish holds no partial file — a harness could load half a skill (S8 "with nothing left half-written in a skill folder it did not finish")"""
        (self.target / "robolease").mkdir(parents=True)
        self.given_read_only(self.target / "robolease")

        result = self.skills_to(self.target)

        self.assertEqual((5, ("directory", [])), (result.returncode, contents_of(self.target / "robolease")),
                         result.stderr)

    def test_exits_5_leaving_the_file__when_a_file_stands_where_a_skill_folder_goes(self):
        """a file at `DIR/<name>` is not removed to make the folder — it is the person's (S8 "cannot be made or written … exit 5"; S4 "no other file in `DIR`") (assumed Q8)"""
        in_the_way = self.given_bytes(self.target / "robolease", b"a file where a folder goes\n")

        result = self.skills_to(self.target)

        self.assertEqual((5, b"a file where a folder goes\n"), (result.returncode, contents_of(in_the_way)),
                         result.stderr)

    def test_exits_5_naming_the_folder_and_writing_nothing__when_a_folder_stands_where_a_skill_file_goes(self):
        """a folder at `DIR/<name>/SKILL.md` is named as not a file and nothing is written for either skill (S5's sibling in the docs/cli.md section, "a folder where its `SKILL.md` goes stops the whole copy"; the Owner, 2026-12-10: test U2's untested branches)"""
        in_the_way = self.skill_file("robolease")
        in_the_way.mkdir(parents=True)

        result = self.skills_to(self.target)

        self.assertEqual((5, 1, True, True, ("directory", []), None),
                         (result.returncode, len(printed_lines(result)), names(in_the_way, result.stderr),
                          "not a file" in result.stderr, contents_of(in_the_way),
                          contents_of(self.target / "robolease-setup")), both_streams(result))

    def test_exits_5_leaving_the_file__when_replace_cannot_write_in_a_read_only_skill_folder(self):
        """`--replace` that cannot write is one line, and the edited file is the person's as it was — it is never written in place (S4, S8; the Owner, 2026-12-10: test U2's untested branches)"""
        edited = self.given_skill_file("robolease", EDITED)
        self.given_read_only(self.target / "robolease")

        result = self.skills_to(self.target, REPLACE)

        self.assertEqual((5, 1, EDITED, ["SKILL.md"]),
                         (result.returncode, len(printed_lines(result)), edited.read_bytes(),
                          sorted(os.listdir(str(self.target / "robolease")))), both_streams(result))

    def test_exits_5_leaving_the_file_and_no_partial__when_replace_cannot_put_its_copy_in_place(self):
        """the copy is written beside the file and moved over it; when the move fails, the partial copy is removed — a harness could load it (S8 "nothing left half-written in a skill folder it did not finish"; the Owner, 2026-12-10: test U2's untested branches)"""
        edited = self.given_skill_file("robolease", EDITED)
        os.chflags(str(edited), stat.UF_IMMUTABLE)
        self.addCleanup(os.chflags, str(edited), 0)

        result = self.skills_to(self.target, REPLACE)

        self.assertEqual((5, 1, EDITED, ["SKILL.md"]),
                         (result.returncode, len(printed_lines(result)), edited.read_bytes(),
                          sorted(os.listdir(str(self.target / "robolease")))), both_streams(result))

    def test_exits_5_leaving_the_file__when_a_file_stands_where_a_skill_folder_goes_with_replace(self):
        """`--replace` overwrites skill files only, so it does not remove that file either (S4 "overwrites those files and no other file in `DIR`"; S8) (assumed Q8)"""
        in_the_way = self.given_bytes(self.target / "robolease", b"a file where a folder goes\n")

        result = self.skills_to(self.target, REPLACE)

        self.assertEqual((5, b"a file where a folder goes\n"), (result.returncode, contents_of(in_the_way)),
                         result.stderr)


# MARK: - S9 · it reads no spec, no store and no listing, takes no lock, runs no device command

class ReadsNoPoolState(SkillsCase):
    """`ROBOLEASE_SPEC` names a spec that is not JSON, and the state directory holds a store that is
    not JSON: any verb that read either would exit 5."""

    def test_copies_the_skills_leaving_the_state_folder_and_calling_no_xcrun__beside_a_spec_and_store_it_cannot_read(self):
        """the verb works on a Mac with no pool or a broken one, and makes no lock file — copying skills has nothing to do with leases (S9 "reads no spec, no store and no listing, takes no lock, runs no device command")"""
        self.given_bytes(self.spec_path, b"not json\n")
        store_before = self.given_bytes(self.store_path, b"not json\n").read_bytes()

        result = self.skills("--to", str(self.target), env=self.env(ROBOLEASE_SPEC=str(self.spec_path)))

        self.assertEqual((0, ("directory", ["leases.json"]), store_before, []),
                         (result.returncode, contents_of(self.state_dir), contents_of(self.store_path),
                          self.fake.calls()), result.stderr)


# MARK: - S10 · its help follows the other verbs' form and names no harness

class SkillsHelp(SkillsCase):

    def test_prints_its_usage_naming_no_harness__for_skills_help(self):
        """`skills --help` answers like every other verb and names no harness — the folder is the person's to choose (S10 "`--help` follows the other verbs' form, and no line of the verb or its help names a harness")"""
        result = self.skills("--help")

        self.assertEqual((0, True, []),
                         (result.returncode, result.stdout.startswith(USAGE), self.harness_words_in(result)),
                         both_streams(result))

    def test_prints_the_help_and_makes_no_folder__for_to_and_help(self):
        """a `--help` beside `--to` wins and copies nothing, as on every other verb (S10 "follows the other verbs' form"; test_verb_help D6 "`--help` wins over everything else on the line")"""
        result = self.skills("--to", str(self.target), "--help")

        self.assertEqual((0, True, None),
                         (result.returncode, result.stdout.startswith(USAGE), contents_of(self.target)), result.stderr)


# MARK: - D18 · nothing under robolease/ or bin/ names a harness

class NoHarnessInTheCore(unittest.TestCase):

    def test_names_no_harness__in_any_file_under_robolease_or_bin(self):
        """no file of the package or the shims names a harness — a default folder or an example path written there would put one harness in the core (D18 "Nothing under `robolease/` or `bin/` names a harness"; Invariant `git grep -il -e claude -- robolease bin` prints nothing)"""
        named = [str(path.relative_to(ROOT)) for folder in ("robolease", "bin")
                 for path in sorted((ROOT / folder).rglob("*"))
                 if path.is_file() and "__pycache__" not in path.parts
                 and HARNESS_WORDS.search(path.read_text(encoding="utf-8", errors="replace"))]

        self.assertEqual([], named)


if __name__ == "__main__":
    unittest.main()
