"""The pages say what `robolease-admin repair` does (robolease-030 U3, Pages; D12 to D16, D17's last
clause, D18, D20). `docs/cli.md` has a `repair` section naming `--apply`, what it sets aside, what it
keeps, that a set-aside lease's device is left as it is, the copy, and its exit statuses. Its exit
table's row 5 names `robolease-admin repair`. `cli.RULES` has an exit-5 entry. `AGENTS.md` names the
verb in its module map and among the admin verbs, and `CHANGELOG.md`'s 0.1.0 entry names it.
`docs/limits.md` states the guard's loop, wrapper and variable gaps with forms D16's scratch run
allowed, and gains no `sh` fence. It says `repair --apply` sets aside an entry a newer version
changed, and that `repair` leaves a `schema` it does not know. D18's two passages read true. The words
are the Owner's copy: each test pins what a passage must carry, not how it is put."""
import re
import unittest

from robolease import cli
from tests.lease_harness import ROOT

REPAIR_COMMAND = "robolease-admin repair"
REPAIR_HEADING = "## `robolease-admin repair`"
EXITS_HEADING = "When acquire or run exits non-zero"
EXIT_0 = re.compile(r"(?i)\bexits? (with )?0\b|\bexit status 0\b|`0`")
EXIT_5 = re.compile(r"(?i)\bexits? (with )?5\b|\bexit status 5\b|`5`")
OLD_GUARD_SENTENCE = "The Claude Code adapter's guard judges `devicectl` and `xcodebuild` only."
# D16's scratch run (`evidence/U3-guard-forms/results.txt`): every form it showed allowed, for a
# session that does not hold the device, the device written `<udid>`.
SCRATCH_DEVICE = "00000000-0000-0000-0000-000000000002"
DEVICE_PLACEHOLDER = "<udid>"
ALLOWED_FORMS = {
    "loop": {
        "for d in 1; do xcrun simctl boot <udid>; done",
        "for d in 1 2; do xcrun simctl shutdown <udid>; done",
        "while true; do xcrun simctl boot <udid>; done",
        "until false; do xcrun simctl boot <udid>; done",
        "if true; then xcrun simctl boot <udid>; fi",
        "if false; then true; else xcrun simctl boot <udid>; fi",
    },
    "wrapper": {
        "nice xcrun simctl boot <udid>",
        "nice -n 5 xcrun simctl boot <udid>",
        "timeout 5 xcrun simctl boot <udid>",
        "timeout 60 xcrun simctl shutdown <udid>",
    },
    "variable": {
        "T=xcrun; $T simctl boot <udid>",
        "S=simctl; xcrun $S boot <udid>",
        'T=xcrun; "$T" simctl boot <udid>',
        'S=simctl; xcrun "$S" shutdown <udid>',
    },
}


def page(relpath):
    return (ROOT / relpath).read_text(encoding="utf-8")


def section_of(relpath, heading):
    """The lines under the page's heading line `heading`, up to the next heading of the same or a
    higher level, joined; "" when the page has no such heading."""
    lines = page(relpath).splitlines()
    if heading not in lines:
        return ""
    level = len(heading) - len(heading.lstrip("#"))
    start = lines.index(heading) + 1
    end = next((index for index in range(start, len(lines))
                if lines[index].startswith("#") and len(lines[index]) - len(lines[index].lstrip("#")) <= level),
               len(lines))
    return "\n".join(lines[start:end])


def paragraphs_of(text):
    """`text`'s paragraphs, split at blank lines, each joined into one line; a list item starts a new one."""
    found, current = [], []
    for line in text.splitlines():
        if not line.strip() or line.startswith("- "):
            if current:
                found.append(" ".join(current))
            current = [line.strip()] if line.strip() else []
        else:
            current.append(line.strip())
    if current:
        found.append(" ".join(current))
    return found


def sentences_of(text):
    """`text`'s sentences, its paragraphs split after each `.` that a blank follows."""
    return [one for paragraph in paragraphs_of(text) for one in re.split(r"(?<=\.)\s+", paragraph)]


def blanks_as_one(text):
    return " ".join(text.split())


def rules_entry(code):
    """The entry of `cli.RULES`'s "When acquire or run exits non-zero" section that begins
    `  Exit <code>`, to the next `  Exit` entry or the section's end, runs of blanks read as one; ""
    when there is none."""
    if EXITS_HEADING + "\n" not in cli.RULES:
        return ""
    section = cli.RULES.split(EXITS_HEADING + "\n", 1)[1].split("\n\n", 1)[0]
    entries = re.split(r"\n(?=  Exit \d)", section)
    return blanks_as_one(next((entry for entry in entries if entry.startswith("  Exit %d" % code)), ""))


def shown_forms():
    """Each code span of `docs/limits.md` that names `xcrun` or `simctl` and reads as one of D16's
    classes, as (class, the span with the device written `<udid>` and runs of blanks read as one)."""
    found = []
    for span in re.findall(r"`([^`]+)`", page("docs/limits.md")):
        if "xcrun" not in span and "simctl" not in span:
            continue
        text = blanks_as_one(span.replace(SCRATCH_DEVICE, DEVICE_PLACEHOLDER))
        if re.match(r"(for|while|until|if)\b", text):
            found.append(("loop", text))
        elif re.match(r"(nice|timeout)\b", text):
            found.append(("wrapper", text))
        elif "$" in text:
            found.append(("variable", text))
    return found


def about_an_older_robolease():
    """`docs/limits.md`'s paragraphs and list items that speak of an older `robolease`, joined."""
    return " ".join(one for one in paragraphs_of(page("docs/limits.md")) if re.search(r"(?i)\bolder\b", one))


# MARK: - Pages (1) · docs/cli.md: the repair section, and the exit table's row 5

class RepairSection(unittest.TestCase):

    def setUp(self):
        self.text = section_of("docs/cli.md", REPAIR_HEADING)

    def test_names_apply__in_the_repair_section(self):
        """the page has a `repair` section naming `--apply` — `docs/cli.md` is the complete reference for both commands (U3 Pages (1) "a `repair` section naming `--apply`"; D2) (assumed Q8)"""
        self.assertIn("--apply", self.text)

    def test_says_what_it_sets_aside(self):
        """the section says what is set aside (U3 Pages (1) "with what it sets aside")"""
        self.assertRegex(self.text, r"(?i)\baside\b")

    def test_says_what_it_keeps(self):
        """the section says what is kept, a kind it does not know among it (U3 Pages (1) "what it keeps"; R13f)"""
        self.assertRegex(self.text, r"(?i)\bkind\b")
        self.assertRegex(self.text, r"(?i)\bkeeps?\b|\bkept\b")

    def test_says_a_set_aside_leases_device_is_left_as_it_is(self):
        """a sentence says the device of a lease set aside is left as it is — a maintainer would otherwise expect it freed or stopped (U3 Pages (1) "that a set-aside lease's device is left as it is"; D5)"""
        sentences = [one for one in sentences_of(self.text) if re.search(r"(?i)\bdevices?\b", one)
                     and re.search(r"(?i)\bleft\b|\bas it is\b|\buntouched\b|\bno device\b|\btouch", one)]

        self.assertTrue(sentences, self.text)

    def test_names_the_copy(self):
        """the section names the copy, `leases.json.before-repair-<seconds>` (U3 Pages (1) "the copy"; D13)"""
        self.assertIn("before-repair", self.text)

    def test_names_exit_0_and_exit_5(self):
        """the section gives its exit statuses (U3 Pages (1) "and its exit statuses"; D12)"""
        self.assertRegex(self.text, EXIT_0)
        self.assertRegex(self.text, EXIT_5)


class ExitTable(unittest.TestCase):

    def test_names_robolease_admin_repair__in_row_5(self):
        """the exit table's row 5 names the cure (U3 Pages (1) "the exit table's row 5 names `repair`")"""
        rows = [line for line in page("docs/cli.md").splitlines() if line.startswith("| `5` |")]

        self.assertEqual(1, len(rows), rows)
        self.assertIn(REPAIR_COMMAND, rows[0])


# MARK: - Pages (3) · cli.RULES has an exit-5 entry

class RulesText(unittest.TestCase):

    def test_has_an_exit_5_entry__under_when_acquire_or_run_exits_non_zero(self):
        """`robolease rules` tells an agent what exit 5 means (U3 Pages (3) "`cli.RULES` gains an exit-5 line") (assumed Q18)"""
        self.assertNotEqual("", rules_entry(5), cli.RULES)

    def test_says_the_store_or_spec_cannot_be_used__in_the_exit_5_entry(self):
        """the entry names the store and the spec (U3 Pages (3) "the store or spec cannot be used")"""
        entry = rules_entry(5)

        self.assertRegex(entry, r"(?i)\bstore\b")
        self.assertRegex(entry, r"(?i)\bspec\b")

    def test_names_robolease_admin_repair_as_the_maintainers__in_the_exit_5_entry(self):
        """the entry names `robolease-admin repair` as the maintainer's, so an agent does not run it (U3 Pages (3) "`robolease-admin repair` is the maintainer's")"""
        entry = rules_entry(5)

        self.assertIn(REPAIR_COMMAND, entry)
        self.assertRegex(entry, r"(?i)\bmaintainer")

    def test_tells_the_agent_to_use_no_device_it_does_not_hold_and_to_tell_the_person__in_the_exit_5_entry(self):
        """after exit 5 an agent uses no device it does not hold and tells the person (U3 Pages (3) "use no device not held and tell the person")"""
        entry = rules_entry(5)

        self.assertRegex(entry, r"no device (you do not hold|not held)")
        self.assertIn("tell the person", entry)


# MARK: - Pages (4) · AGENTS.md and CHANGELOG.md (D20)

class AgentsAndChangelog(unittest.TestCase):

    def test_names_repair__in_the_module_map(self):
        """a row of the Layout table says where `repair` lives (U3 Pages (4) "`AGENTS.md`'s module map") (assumed Q17)"""
        rows = [line for line in page("AGENTS.md").splitlines() if line.startswith("| `") and "repair" in line]

        self.assertTrue(rows)

    def test_describes_robolease_admin_repair_and_apply__among_the_admin_verbs(self):
        """a paragraph begins with `repair`'s line and names `--apply`, as each admin verb's does (U3 Pages (4) "and admin verbs") (assumed Q17)"""
        paragraphs = [one for one in paragraphs_of(page("AGENTS.md")) if one.startswith("`%s" % REPAIR_COMMAND)]

        self.assertTrue(paragraphs)
        self.assertIn("--apply", paragraphs[0])

    def test_names_robolease_admin_repair__in_the_0_1_0_changelog(self):
        """the 0.1.0 entry names the verb, as D20 puts every change of this work there (U3 Pages (4); D20)"""
        self.assertIn(REPAIR_COMMAND, section_of("CHANGELOG.md", "## 0.1.0"))


# MARK: - Pages (5) · docs/limits.md: the guard's gaps (D16)

class GuardGaps(unittest.TestCase):

    def forms_of(self, kind):
        return [text for found, text in shown_forms() if found == kind]

    def test_shows_a_loop_or_conditional_form_the_scratch_run_allowed(self):
        """the loop and conditional gap is shown by a form the guard was seen to allow (D16 "inside a loop or a conditional (`for`, `while`, `if`)"; "Each example form … shown allowed") (Q14)"""
        self.assertTrue(set(self.forms_of("loop")) & ALLOWED_FORMS["loop"], shown_forms())

    def test_shows_a_wrapper_form_the_scratch_run_allowed(self):
        """the wrapper gap is shown by such a form (D16 "behind a wrapper the guard does not look through (`nice`, `timeout`)")"""
        self.assertTrue(set(self.forms_of("wrapper")) & ALLOWED_FORMS["wrapper"], shown_forms())

    def test_shows_a_variable_form_the_scratch_run_allowed(self):
        """the variable gap is shown by such a form (D16 "or by a shell variable that holds the tool's name")"""
        self.assertTrue(set(self.forms_of("variable")) & ALLOWED_FORMS["variable"], shown_forms())

    def test_shows_no_form_the_scratch_run_did_not_allow(self):
        """every form on the page is one the run allowed — a refused form stated as a gap is false, and some loop forms are refused (D16 "a form the run refuses is not written"; Landmines "Some loop forms are refused")"""
        self.assertEqual([], [(kind, text) for kind, text in shown_forms() if text not in ALLOWED_FORMS[kind]])

    def test_names_the_guard_and_the_three_classes__beside_the_forms(self):
        """the passage that shows the forms names the guard and the three classes (D16 "a command the guard would judge is not judged when it runs inside a loop or a conditional …, behind a wrapper …, or by a shell variable")"""
        forms = [text for _, text in shown_forms()]
        passage = " ".join(one for one in paragraphs_of(page("docs/limits.md"))
                           if any(form in blanks_as_one(one.replace(SCRATCH_DEVICE, DEVICE_PLACEHOLDER))
                                  for form in forms))

        for word in (r"\bguard\b", r"\bloops?\b", r"\bwrappers?\b", r"\bvariables?\b"):
            with self.subTest(word=word):
                self.assertRegex(passage, re.compile(word, re.IGNORECASE))

    def test_has_no_sh_fence(self):
        """the limits page gains no `sh` fence (D16 "The page gains no `sh` fence")"""
        self.assertEqual([], [line for line in page("docs/limits.md").splitlines() if line.strip().startswith("```sh")])


# MARK: - Pages (5) · docs/limits.md: what an older version reads, with repair (D17's last clause)

class OlderVersion(unittest.TestCase):

    def test_says_repair_apply_sets_aside_an_entry_a_newer_version_changed(self):
        """an entry a newer version changed is exit 5 to an older one, and `repair --apply` sets it aside (D17 "an entry of a kind it knows, with `schema` 1, that a newer version changed is exit 5, and `repair --apply` sets it aside (U3)")"""
        text = about_an_older_robolease()

        self.assertIn("repair --apply", text)
        self.assertRegex(text, r"(?i)\baside\b")

    def test_says_repair_leaves_a_schema_it_does_not_know(self):
        """a sentence on the `schema` it does not know says `repair` leaves it (D17 "a store or entry whose `schema` it does not know is still exit 5, and `repair` leaves it")"""
        sentences = [one for one in sentences_of(about_an_older_robolease())
                     if "schema" in one and "repair" in one and re.search(r"(?i)\bleaves?\b|\bleft\b|\balone\b", one)]

        self.assertTrue(sentences, about_an_older_robolease())


# MARK: - Pages (5) · D18's two follow-ups of U9's

class FollowUps(unittest.TestCase):

    def test_says_a_request_with_wait_queues_before_exit_3__in_acquire(self):
        """the passage on moving to another `--runtime` says that with `--wait` the request queues before it exits 3 (D18 "`docs/cli.md:40-41` is reworded to say that with `--wait` the request queues before it exits 3") (assumed Q16)"""
        paragraphs = [one for one in paragraphs_of(section_of("docs/cli.md", "## `robolease acquire`"))
                      if "--runtime" in one and re.search(r"\bexits? 3\b", one)]

        self.assertTrue(paragraphs)
        self.assertIn("--wait", paragraphs[0])
        self.assertRegex(paragraphs[0], r"(?i)\bqueue")

    def test_says_which_devices_the_guard_sentence_is_about__in_limits(self):
        """the guard's `devicectl` sentence names the physical devices it is about, so it reads true outside its heading (D18 "`docs/limits.md:40-41` is reworded so it reads true outside its heading") (assumed Q15)"""
        text = page("docs/limits.md")
        items = [one for one in paragraphs_of(text) if "guard" in one and "`devicectl`" in one]

        self.assertNotIn(OLD_GUARD_SENTENCE, blanks_as_one(text))
        self.assertTrue(items)
        self.assertRegex(" ".join(items), r"(?i)\bphysical\b|\biPhones?\b|\biPads?\b")


# MARK: - robolease-035 U1 · docs/cli.md's repair section: a failed save (D6) and a schema below 1 (D8)

SAVE_WORD = re.compile(r"(?i)\bsav(e|es|ed|ing)\b")
FAIL_WORD = re.compile(r"(?i)\bfail|\bcannot\b|\bcan't\b|\bunable\b")
COPY_GONE = re.compile(r"(?i)\bremov|\bdelet|\bno copy\b|\bleaves no\b|\bnot kept\b")
BELOW_1 = re.compile(r"(?i)\bbelow 1\b|\bless than 1\b|\bunder 1\b|\blower than 1\b|\bnegative\b|\bzero\b")
ABOVE_1 = re.compile(r"(?i)\babove\b|\bgreater than\b|\bhigher than\b|\bmore than 1\b|\bover 1\b")
OLD_SCHEMA_SENTENCE = "whose `schema` is a whole number other than 1 was written by a newer version"


class RepairSectionFailedSave(unittest.TestCase):

    def setUp(self):
        self.text = section_of("docs/cli.md", REPAIR_HEADING)

    def test_says_a_failed_save_leaves_no_copy_and_exits_5(self):
        """a paragraph with a sentence on the save failing says the copy is removed and gives exit 5 — the page said nothing about a save that fails (D6 "`docs/cli.md`'s `repair` section says what a failed save leaves"; base "`docs/cli.md:291-292` … nothing about a save that fails") (assumed Q9)"""
        paragraphs = [one for one in paragraphs_of(self.text)
                      if any(SAVE_WORD.search(sentence) and FAIL_WORD.search(sentence)
                             for sentence in re.split(r"(?<=\.)\s+", one))]

        self.assertTrue(paragraphs, self.text)
        self.assertRegex(" ".join(paragraphs), COPY_GONE)
        self.assertRegex(" ".join(paragraphs), EXIT_5)


class RepairSectionSchema(unittest.TestCase):

    def setUp(self):
        self.text = section_of("docs/cli.md", REPAIR_HEADING)

    def test_no_longer_says_any_schema_other_than_1_was_written_by_a_newer_version(self):
        """the base sentence calling a `schema` of 0 newer is gone (D8 "`docs/cli.md:301-303` says the same"; base (c) "says a store or entry 'whose `schema` is a whole number other than 1 was written by a newer version'")"""
        self.assertNotIn(OLD_SCHEMA_SENTENCE, blanks_as_one(self.text))

    def test_says_a_schema_above_1_was_written_by_a_newer_version(self):
        """a sentence ties "newer" to a `schema` above 1 (D8 R6 "a store whose `schema` is an integer above 1 … a line saying a newer version wrote it") (assumed Q9)"""
        sentences = [one for one in sentences_of(self.text)
                     if "schema" in one and ABOVE_1.search(one) and re.search(r"(?i)\bnewer\b", one)]

        self.assertTrue(sentences, self.text)

    def test_says_what_repair_does_with_a_schema_below_1(self):
        """a sentence speaks of a `schema` below 1, which the page had folded into "newer" (D8 R7 "a store or entry whose `schema` is an integer below 1 (0, a negative number) is also left alone") (assumed Q9)"""
        sentences = [one for one in sentences_of(self.text) if "schema" in one and BELOW_1.search(one)]

        self.assertTrue(sentences, self.text)


if __name__ == "__main__":
    unittest.main()
