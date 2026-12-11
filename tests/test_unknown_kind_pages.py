"""The pages say what this version does with a lease, ticket or key it does not know (robolease-030
U2, Pages; D17's first three clauses, D9, D10, D20): `docs/limits.md` says an older `robolease` reads a
store holding a lease of a kind it does not know and leaves that lease alone, that a spec row of a
kind it does not know is still exit 5, and that a store or entry whose `schema` it does not know is
still exit 5; `docs/cli.md` names `lease_kind` among `status --json`'s keys and says what `release` and
`robolease-admin release --force` do with such a lease; `AGENTS.md` and `CHANGELOG.md`'s 0.1.0 entry
say such a lease is kept. The words are the Owner's copy: each test pins what the statement must
carry, not how it is put."""
import re
import unittest

from tests.lease_harness import ROOT

UNKNOWN = re.compile(r"(?i)does not know|doesn't know|unknown|not one it knows")
EXIT_5 = re.compile(r"(?i)\bexits? (with )?5\b|\bexit status 5\b|`5`")


def page(relpath):
    return (ROOT / relpath).read_text(encoding="utf-8")


def section_of(relpath, heading):
    """The lines under the page's heading line `heading`, up to the next heading of the same or a
    higher level, joined."""
    lines = page(relpath).splitlines()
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


def about_an_older_robolease():
    """`docs/limits.md`'s paragraphs and list items that speak of an older `robolease`, joined."""
    return " ".join(one for one in paragraphs_of(page("docs/limits.md")) if re.search(r"(?i)\bolder\b", one))


# MARK: - Pages (1) · docs/limits.md says what an older robolease reads (D17's first three clauses)

class Limits(unittest.TestCase):

    def test_says_an_older_robolease_leaves_a_lease_of_a_kind_it_does_not_know_alone(self):
        """an older version reads such a store and leaves the lease alone — the page said it exits 5 (D17 "an older `robolease` reads a store holding a lease of a kind it does not know and leaves that lease alone")"""
        text = about_an_older_robolease()

        self.assertRegex(text, r"(?i)\bkind\b")
        self.assertRegex(text, r"(?i)\b(alone|leaves|left|keeps|kept)\b")

    def test_says_a_spec_row_of_a_kind_it_does_not_know_is_still_exit_5(self):
        """a spec row of an unknown kind is still exit 5 (D17 "a spec row of a kind it does not know is still exit 5"; D7)"""
        text = about_an_older_robolease()

        self.assertRegex(text, r"(?i)\bspec\b")
        self.assertRegex(text, EXIT_5)

    def test_says_a_store_or_entry_whose_schema_it_does_not_know_is_still_exit_5(self):
        """a `schema` it does not know is still exit 5 (D17 "a store or entry whose `schema` it does not know is still exit 5") (assumed Q6)"""
        text = about_an_older_robolease()

        self.assertRegex(text, r"\bschema\b")
        self.assertRegex(text, EXIT_5)

    def test_no_longer_says_an_older_robolease_cannot_read_a_newer_store(self):
        """the old sentence is rewritten, not kept beside the new one (D17 "`docs/limits.md:20-21` is rewritten in U2")"""
        self.assertNotIn("cannot read a newer store", page("docs/limits.md"))


# MARK: - Pages (2) · docs/cli.md: lease_kind, release and release --force

class Commands(unittest.TestCase):

    def test_names_lease_kind__among_status_jsons_keys(self):
        """`status --json`'s keys include `lease_kind` — an agent reading the page learns why a slot is held by no kind it knows (U2 Pages (2); D9)"""
        self.assertIn("`lease_kind`", section_of("docs/cli.md", "## `robolease status`"))

    def test_says_what_release_does_with_such_a_lease_and_names_release_force__under_release(self):
        """`release`'s section says such a lease is left, naming the command that removes it (U2 Pages (2) "what `release` … do[es] with such a lease"; D10)"""
        text = section_of("docs/cli.md", "## `robolease release`")

        self.assertRegex(text, r"(?i)\bkind\b")
        self.assertIn("robolease-admin release --force", text)

    def test_says_no_device_is_touched_for_such_a_lease__under_robolease_admin_release(self):
        """`robolease-admin release`'s section says such a lease is removed and its device left alone (U2 Pages (2) "what … `release --force` do[es] with such a lease"; R8)"""
        text = section_of("docs/cli.md", "## `robolease-admin release`")

        self.assertRegex(text, r"(?i)\bkind\b")
        self.assertRegex(text, r"(?i)\bno device\b|\btouch")


# MARK: - Pages (3) · AGENTS.md where it describes the store; CHANGELOG.md's 0.1.0 entry (D20)

class AgentsAndChangelog(unittest.TestCase):

    def test_says_a_lease_of_a_kind_this_version_does_not_know_is_kept__in_agents_md(self):
        """`AGENTS.md` tells a contributor that the store keeps what it does not know (U2 Pages (3)) (assumed Q7)"""
        paragraphs = [one for one in paragraphs_of(page("AGENTS.md"))
                      if re.search(r"(?i)\bkind\b", one) and UNKNOWN.search(one) and re.search(r"(?i)\blease", one)]

        self.assertTrue(paragraphs)

    def test_says_a_lease_of_a_kind_this_version_does_not_know_is_kept__in_the_0_1_0_changelog(self):
        """the 0.1.0 entry says it, as D20 puts every change of this work there (U2 Pages (3); D20) (assumed Q7)"""
        paragraphs = [one for one in paragraphs_of(section_of("CHANGELOG.md", "## 0.1.0"))
                      if re.search(r"(?i)\bkind\b", one) and UNKNOWN.search(one)]

        self.assertTrue(paragraphs)


# MARK: - robolease-035 U1 · docs/cli.md's release section: the line whatever the lease's state (D7)

class ReleaseWhateverItsState(unittest.TestCase):

    def test_says_such_a_lease_is_left_whatever_its_state__under_release(self):
        """the paragraph on a lease of a kind it does not know speaks of its state, not of a held lease alone — `releasing` and `starting` ones are left and named too (D7 "whatever its state"; R1; U1 "Pages: `docs/cli.md`'s `release` … section[s] say the same") (assumed Q9)"""
        paragraphs = [one for one in paragraphs_of(section_of("docs/cli.md", "## `robolease release`"))
                      if re.search(r"(?i)\bkind\b", one) and "robolease-admin release --force" in one]

        self.assertTrue(paragraphs)
        self.assertRegex(" ".join(paragraphs), r"(?i)\bstates?\b|\breleasing\b|\bstarting\b")


if __name__ == "__main__":
    unittest.main()
