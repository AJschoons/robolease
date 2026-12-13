"""Packaging and agent instructions: what an installer and a cold-start agent read first.

For robolease-035 U3 it also reads the release's version where the pages name it, the changelog's
order and its 0.1.1 entry, and the Homebrew formula's text (D2, D3, D5, D17). The entry's words and
the formula's caveat are the Owner's copy: those tests pin what each must name, not how it is put.

For robolease-036 the version and the tag are 0.1.2, the 0.1.1 entry is pinned as released, and the
0.1.2 entry is held to D7's bound (D6, D7).

For robolease-041 the version and the tag are 0.1.3, the 0.1.2 entry is pinned as released, and the
0.1.3 entry names each change a user of 0.1.2 can see."""
import hashlib
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import CLEARED, scratch_env
from tests.test_docs import sh_fences

ROOT = Path(__file__).resolve().parent.parent

# The workflow tool's name and its hook's path, assembled so this file does not contain them.
TOOL_WORD = "robo" + "wright"
HOOK_PATH = ".claude/" + TOOL_WORD + "/project.md"

# The hook script and the guard are run by the harness with the system interpreter, as the shims are (D1).
HOOK_SCRIPT = "adapters/claude-code/scripts/robolease_hook.py"
GUARD_SCRIPT = "adapters/claude-code/scripts/robolease_guard.py"
# The owner walk both scripts import; the harness never runs it.
WALK_SCRIPT = "adapters/claude-code/scripts/robolease_walk.py"

SHIMS = ("bin/robolease", "bin/robolease-admin", HOOK_SCRIPT, GUARD_SCRIPT)

SCRIPTS = (
    "bin/robolease",
    "bin/robolease-admin",
    "tools/check_personal_details.py",
    "tests/run.sh",
    "robolease/__init__.py",
    "robolease/cli.py",
    "robolease/admin.py",
    HOOK_SCRIPT,
    GUARD_SCRIPT,
    WALK_SCRIPT,
)

# A `python3` not preceded by `/usr/bin/`.
BARE_PYTHON = r"(?<!/usr/bin/)\bpython" + "3" + r"\b"


def read(relpath):
    return (ROOT / relpath).read_text(encoding="utf-8")


# MARK: - pyproject.toml, and where the version lives

class PyProject(unittest.TestCase):

    def setUp(self):
        self.text = read("pyproject.toml")

    def test_requires_python_3_9_or_newer(self):
        """requires-python is ">=3.9" — the supported floor; a higher one locks out the system interpreter"""
        self.assertRegex(self.text, r'(?m)^requires-python\s*=\s*">=3\.9"\s*$')

    def test_declares_both_console_scripts(self):
        """both commands are console scripts on their main — an install without one loses half the tool"""
        self.assertIn("[project.scripts]", self.text)
        self.assertIn('robolease = "robolease.cli:main"', self.text)
        self.assertIn('robolease-admin = "robolease.admin:main"', self.text)

    def test_lists_no_dependencies(self):
        """no dependency is declared — standard library only; a dependency is the maintainer's call"""
        self.assertNotRegex(self.text, r'(?m)^\s*dependencies\s*=\s*\[\s*["\']')
        self.assertNotIn("optional-dependencies", self.text)

    def test_builds_with_setuptools(self):
        """the build backend is setuptools — what an install from git builds with"""
        self.assertRegex(self.text, r'(?m)^build-backend\s*=\s*"setuptools\.build_meta"\s*$')

    def test_builds_with_setuptools_77_0_3_or_newer(self):
        """the build needs setuptools 77.0.3 or newer — an older one cannot read the SPDX `license` string or `license-files` (robolease-035 D4 `requires = ["setuptools>=77.0.3"]`; the packaging guide's minimum for the standard license fields)"""
        floor = re.search(r'(?m)^requires\s*=\s*\[\s*"setuptools>=([0-9]+(?:\.[0-9]+)*)"\s*\]\s*$', self.text)
        self.assertIsNotNone(floor, 'no `requires = ["setuptools>=…"]` in pyproject.toml')

        self.assertGreaterEqual(tuple(int(part) for part in floor.group(1).split(".")), (77, 0, 3))

    def test_reads_the_version_from_the_package(self):
        """pyproject.toml takes the version from robolease.__version__ — two copies would drift"""
        self.assertRegex(self.text, r'attr\s*=\s*"robolease\.__version__"')

    def test_lists_every_package_directory__in_the_setuptools_packages(self):
        """every directory under robolease/ holding an __init__.py is in `packages` — an install leaves an unlisted one out while the bin/ shims hide it"""
        declaration = re.search(r'(?m)^packages\s*=\s*\[([^\]]*)\]', self.text)
        self.assertIsNotNone(declaration, "no `packages = [...]` in pyproject.toml")
        listed = set(re.findall(r'"([^"]+)"', declaration.group(1)))
        on_disk = {".".join(init.parent.relative_to(ROOT).parts)
                   for init in (ROOT / "robolease").rglob("__init__.py")}

        self.assertEqual(set(), on_disk - listed)


# MARK: - the two agent skills in the package (robolease-035 D11)

# The usage skill and the setup skill, under the root's `skills/` (robolease-035 Language).
SKILL_FILES = {"robolease/SKILL.md", "robolease-setup/SKILL.md"}


def setuptools_table(text, name):
    """The body of pyproject.toml's `[tool.setuptools.<name>]` table, up to the next table; empty
    when there is none."""
    table = re.search(r'(?ms)^\[tool\.setuptools\.%s\]\s*$(.*?)(?=^\[|\Z)' % re.escape(name), text)
    return "" if table is None else table.group(1)


class SkillsInThePackage(unittest.TestCase):
    """Read by regular expression, as the rest of this file reads pyproject.toml: Python 3.9 has no
    `tomllib`. Nothing here builds a wheel (robolease-035 D11: the sandbox cannot)."""

    def setUp(self):
        self.text = read("pyproject.toml")

    def test_lists_robolease_skills__in_the_setuptools_packages(self):
        """`packages` lists `robolease.skills` — an unlisted package is left out of the build, and the skills verb finds nothing in an install (robolease-035 D11 "lists a package `robolease.skills`")"""
        declaration = re.search(r'(?m)^packages\s*=\s*\[([^\]]*)\]', self.text)
        self.assertIsNotNone(declaration, "no `packages = [...]` in pyproject.toml")

        self.assertIn("robolease.skills", re.findall(r'"([^"]+)"', declaration.group(1)))

    def test_maps_robolease_skills_to_the_root_skills_folder__in_package_dir(self):
        """`robolease.skills` is built from the root's `skills/` — one copy of each skill in the tree, the one `npx skills add` and the agents page read (robolease-035 D10, D11 "maps it to the folder `skills` (`[tool.setuptools.package-dir]`)") (assumed Q10)"""
        self.assertRegex(setuptools_table(self.text, "package-dir"), r'(?m)^\s*"robolease\.skills"\s*=\s*"skills/?"\s*$')

    def test_takes_exactly_the_two_skill_files__by_the_package_data_globs(self):
        """the package data of `robolease.skills` matches the two `SKILL.md` files and nothing else under `skills/` — a glob that misses one ships an install without it (robolease-035 D11 "gives it the package data `*/SKILL.md` … checks the glob matches exactly the two files") (assumed Q10)"""
        entry = re.search(r'(?m)^\s*"robolease\.skills"\s*=\s*\[([^\]]*)\]', setuptools_table(self.text, "package-data"))
        self.assertIsNotNone(entry, 'no `"robolease.skills" = [...]` in `[tool.setuptools.package-data]`')
        globs = re.findall(r'"([^"]+)"', entry.group(1))

        self.assertEqual(SKILL_FILES, {path.relative_to(ROOT / "skills").as_posix()
                                       for pattern in globs for path in (ROOT / "skills").glob(pattern)
                                       if path.is_file()})


class VersionLivesInOnePlace(unittest.TestCase):

    def test_package_init_sets_the_version(self):
        """robolease/__init__.py holds `__version__ = "0.1.3"` — the one place to change it (robolease-035 D2)"""
        self.assertRegex(read("robolease/__init__.py"), r'(?m)^__version__\s*=\s*"0\.1\.3"\s*$')

    def test_no_other_packaged_file_spells_the_version(self):
        """no other packaged file spells 0.1.3 — declared guard: against a second copy of the version, the one the next bump misses (robolease-035 D2)"""
        for relpath in ("pyproject.toml", "robolease/cli.py", "robolease/admin.py") + SHIMS:
            with self.subTest(relpath):
                self.assertNotIn("0.1.3", read(relpath))


# MARK: - the changelog: an entry per version, newest first (robolease-035 D3)

# A `## ` heading that is a version and nothing else.
VERSION_HEADING = re.compile(r"^## ([0-9]+)\.([0-9]+)\.([0-9]+)$")
# The 0.1.0 entry's lines, joined, as released at `96b468a`: sha256 of the text under `## 0.1.0`.
ENTRY_0_1_0_SHA256 = "57e2f7fa1e2735735af4e63ec810dd3bd7399dcaf75d272248929f90e84675fb"
# The 0.1.1 entry's lines, joined, as released at `3a09ca4`: sha256 of the text under `## 0.1.1`.
ENTRY_0_1_1_SHA256 = "a53b0208bdbfbb238b8211f63175dcf08dd12696ae77efaca0beb003210ee7c2"
# The 0.1.2 entry's lines, joined, as released at `dfb478c`: sha256 of the text under `## 0.1.2`.
ENTRY_0_1_2_SHA256 = "e172aabe2b41fc407049b15edd0480d2f02d56cbb743490364e9ec933f653691"


def changelog_headings():
    return [line for line in read("CHANGELOG.md").splitlines() if line.startswith("## ")]


def changelog_entry(heading):
    """The lines under the changelog's heading line `heading`, up to the next `## ` heading, joined;
    "" when there is no such heading."""
    lines = read("CHANGELOG.md").splitlines()
    if heading not in lines:
        return ""
    start = lines.index(heading) + 1
    end = next((index for index in range(start, len(lines)) if lines[index].startswith("## ")), len(lines))
    return "\n".join(lines[start:end])


def paragraphs_of(text):
    """`text`'s paragraphs, split at blank lines, each joined into one line; a list item starts a new one."""
    found, current = [], []
    for line in text.splitlines():
        if (not line.strip() or line.startswith("- ")) and current:
            found.append(" ".join(current))
            current = []
        if line.strip():
            current.append(line.strip())
    if current:
        found.append(" ".join(current))
    return found


class ChangelogOrder(unittest.TestCase):

    def test_the_first_entry_is_the_versions(self):
        """CHANGELOG.md's first `## ` heading is `## 0.1.3` — a release whose entry is missing, or below an older one, misleads whoever reads its notes (robolease-035 D3 "the first `## ` heading is the version's")"""
        self.assertEqual("## 0.1.3", (changelog_headings() or [None])[0])

    def test_every_heading_is_a_version(self):
        """each `## ` heading is a version and nothing else — a heading like `## Unreleased` breaks the first-entry rule and the release notes the script takes (robolease-035 D3 "every heading is a version")"""
        self.assertEqual([], [heading for heading in changelog_headings() if not VERSION_HEADING.match(heading)])

    def test_the_entries_run_newest_first(self):
        """each version heading is newer than the one below it — an entry out of order reads as the latest when it is not (robolease-035 D3 "newest first")"""
        versions = [tuple(int(part) for part in VERSION_HEADING.match(heading).groups())
                    for heading in changelog_headings() if VERSION_HEADING.match(heading)]

        self.assertEqual([], [(newer, older) for newer, older in zip(versions, versions[1:]) if not newer > older])

    def test_keeps_the_0_1_0_entry_as_released(self):
        """the text under `## 0.1.0` is byte for byte as at `96b468a` — a released entry rewritten no longer says what that release held (robolease-035 D3 "the 0.1.0 entry is not edited")"""
        self.assertEqual(ENTRY_0_1_0_SHA256, hashlib.sha256(changelog_entry("## 0.1.0").encode("utf-8")).hexdigest())

    def test_keeps_the_0_1_1_entry_as_released(self):
        """the text under `## 0.1.1` is byte for byte as at `3a09ca4`, tag `v0.1.1` — a released entry rewritten no longer says what that release held (robolease-036 D6 "the 0.1.1 entry is not edited")"""
        self.assertEqual(ENTRY_0_1_1_SHA256, hashlib.sha256(changelog_entry("## 0.1.1").encode("utf-8")).hexdigest())

    def test_keeps_the_0_1_2_entry_as_released(self):
        """the text under `## 0.1.2` is byte for byte as at `dfb478c`, tag `v0.1.2` — a released entry rewritten no longer says what that release held (robolease-041)"""
        self.assertEqual(ENTRY_0_1_2_SHA256, hashlib.sha256(changelog_entry("## 0.1.2").encode("utf-8")).hexdigest())


# MARK: - the changelog's 0.1.1 entry: what it names (robolease-035 D3's bound; the words are the Owner's copy)

class ChangelogEntry0_1_1(unittest.TestCase):

    def setUp(self):
        self.entry = changelog_entry("## 0.1.1")
        self.paragraphs = paragraphs_of(self.entry)

    def paragraphs_with(self, *patterns):
        return [one for one in self.paragraphs if all(re.search(pattern, one) for pattern in patterns)]

    def test_names_the_skills_verb(self):
        """the entry names `robolease-admin skills` — the new verb is the change a person runs (robolease-035 D3 "it names the skills verb")"""
        self.assertIn("robolease-admin skills", self.entry)

    def test_names_each_route_the_skills_take(self):
        """the entry names the plugin, Homebrew, `npx skills add` and the skills verb — the four routes of D14 (robolease-035 D3 "and the four routes") (assumed Q5)"""
        for route in (r"(?i)\bplugin\b", r"\bHomebrew\b", r"npx skills add", r"robolease-admin skills"):
            with self.subTest(route):
                self.assertRegex(self.entry, route)

    def test_names_the_security_page_and_the_signers_file(self):
        """the entry names `SECURITY.md` and `.github/allowed_signers`, added since 0.1.0 (robolease-035 D3 "the security page and the signers file") (assumed Q5)"""
        for name in ("SECURITY.md", ".github/allowed_signers"):
            with self.subTest(name):
                self.assertIn(name, self.entry)

    def test_names_the_setup_skill_and_the_agents_page(self):
        """the entry names the setup skill, `robolease-setup`, and `docs/agents.md` — the usage skill's name, `robolease`, is in every line and checks nothing (robolease-035 D3 "the two agent skills and the agents page") (assumed Q5)"""
        for name in ("robolease-setup", "docs/agents.md"):
            with self.subTest(name):
                self.assertIn(name, self.entry)

    def test_says_a_failed_save_under_repair_apply_leaves_no_copy(self):
        """one paragraph names `repair`, its copy and the save — fix (a), in a sentence a user can check (robolease-035 D3 "the three fixes of D6 to D8 each in a sentence a user can check"; D6) (assumed Q6)"""
        self.assertTrue(self.paragraphs_with(r"\brepair\b", r"(?i)\bcop(?:y|ies)\b", r"(?i)\bsav(?:e|es|ed|ing)\b"),
                        self.paragraphs)

    def test_says_release_names_a_lease_of_an_unknown_kind_whatever_its_state(self):
        """one paragraph names `release`, the lease's kind and its state — fix (b) (robolease-035 D3; D7) (assumed Q6)"""
        self.assertTrue(self.paragraphs_with(r"\brelease\b", r"(?i)\bkind\b",
                                             r"(?i)\bstates?\b|\breleasing\b|\bstarting\b"),
                        self.paragraphs)

    def test_says_repair_reads_a_schema_below_1_without_calling_it_newer(self):
        """one paragraph names `repair` and `schema` — fix (c) (robolease-035 D3; D8) (assumed Q6)"""
        self.assertTrue(self.paragraphs_with(r"\brepair\b", r"\bschema\b"), self.paragraphs)

    def test_names_the_spdx_license_form(self):
        """the entry names the SPDX form of the license — the one metadata change an installer sees (robolease-035 D3 "and the SPDX license form"; D4) (assumed Q7)"""
        self.assertRegex(self.entry, r"(?i)\bSPDX\b|\blicense expression\b|License-Expression")

    def test_names_no_internal_unit_and_no_test(self):
        """no unit id (`U30`), no work id (`robolease-030`), no test name and no `tests/` path — a user cannot look any of them up (robolease-035 D3 "it names no internal unit and no test")"""
        self.assertTrue(self.entry, "CHANGELOG.md has no `## 0.1.1` entry")

        self.assertEqual([], re.findall(r"\bU[0-9]+\b|\brobolease-[0-9]{3}\b|\btest_[a-z0-9_]+|\btests/", self.entry))


# MARK: - the changelog's 0.1.2 entry: what it names (robolease-036 D7's bound; the words are the Owner's copy)

ENTRY_0_1_2_LINE_LIMIT = 6


class ChangelogEntry0_1_2(unittest.TestCase):

    def setUp(self):
        self.entry = changelog_entry("## 0.1.2")
        self.flat = " ".join(self.entry.split())

    def test_is_at_most_six_lines(self):
        """the entry is 1 to 6 lines that are not blank — a one-line fix told at length buries what changed (robolease-036 D7 "At most six lines under the heading")"""
        self.assertTrue(1 <= len([line for line in self.entry.splitlines() if line.strip()]) <= ENTRY_0_1_2_LINE_LIMIT,
                        self.entry)

    def test_names_the_plugins_skill_and_yaml(self):
        """the entry names the Claude Code plugin, its `robolease` skill and YAML — the fix is to that skill's front matter, which was not valid YAML (robolease-036 D7 "the Claude Code plugin's `robolease` skill had a description that is not valid YAML")"""
        for token in (r"(?i)\bplugin\b", r"`robolease`", r"\bYAML\b"):
            with self.subTest(token):
                self.assertRegex(self.flat, token)

    def test_names_npx_skills(self):
        """the entry names `npx skills`, the reader a user saw skip the skill (robolease-036 D7 "`npx skills add` is one such reader")"""
        self.assertIn("npx skills", self.flat)

    def test_names_no_internal_unit_and_no_test(self):
        """no unit id (`U36`), no work id (`robolease-036`), no test name and no `tests/` path — a user cannot look any of them up (robolease-036 D7 "It names no internal unit, no test and no script")"""
        self.assertTrue(self.entry, "CHANGELOG.md has no `## 0.1.2` entry")

        self.assertEqual([], re.findall(r"\bU[0-9]+\b|\brobolease-[0-9]{3}\b|\btest_[a-z0-9_]+|\btests/|\bpublish-[0-9-]+\.sh\b",
                                        self.entry))


# MARK: - the changelog's 0.1.3 entry: what it names (robolease-041; the words are the Owner's copy)

# One token per change of 0.1.3 a user of 0.1.2 can see, each matched in the entry with its line breaks joined.
ENTRY_0_1_3_CHANGES = (
    ("converge keeps a runtime that shares a row's runtime name", r"robolease-admin converge"),
    ("the setup skill waits on the person's yes", r"`robolease-setup`"),
    ("the setup skill records a runtime's identifier", r"`runtime_id`"),
    ("the plugin's usage skill leases first", r"`robolease acquire"),
    ("the guard's refusal for text it cannot read", r"(?i)\bguard\b"),
    ("the install page's pipx step", r"pipx ensurepath"),
    ("the formula's caveats", r"\bHomebrew\b"),
)


class ChangelogEntry0_1_3(unittest.TestCase):

    def setUp(self):
        self.entry = changelog_entry("## 0.1.3")
        self.flat = " ".join(self.entry.split())

    def test_names_each_change_a_user_can_see(self):
        """the entry names converge, the setup skill, `runtime_id`, the plugin skill's `robolease acquire`, the guard, `pipx ensurepath` and Homebrew — the changes since 0.1.2 a user meets (robolease-041; robolease-040's change description)"""
        for change, token in ENTRY_0_1_3_CHANGES:
            with self.subTest(change):
                self.assertRegex(self.flat, token)

    def test_names_no_internal_unit_and_no_test(self):
        """no unit id (`U40`), no work id (`robolease-040`), no finding id (`F2`), no test name, no `tests/` path and no script — a user cannot look any of them up (robolease-036 D7, kept for 0.1.3)"""
        self.assertTrue(self.entry, "CHANGELOG.md has no `## 0.1.3` entry")

        self.assertEqual([], re.findall(r"\b[UFR][0-9]+\b|\brobolease-[0-9]{3}\b|\btest_[a-z0-9_]+|\btests/|\bpublish-[0-9-]+\.sh\b",
                                        self.entry))


# MARK: - the pages and the formula name the release (robolease-035 D5)

INSTALL_PAGE_COMMANDS = (
    "pipx install git+https://github.com/AJschoons/robolease@v0.1.3",
    "git clone --branch v0.1.3 https://github.com/AJschoons/robolease",
    "claude plugin marketplace add AJschoons/robolease#v0.1.3",
)


class InstallPageNamesTheRelease(unittest.TestCase):

    def setUp(self):
        self.text = read("docs/install.md")

    def test_names_no_0_1_0(self):
        """none of the page's six mentions of the release still says 0.1.0 — a reader would install the old tag (robolease-035 D5 "`docs/install.md` (its six mentions)")"""
        self.assertEqual([], [line for line in self.text.splitlines() if "0.1.0" in line])

    def test_pins_each_command_to_the_v0_1_3_tag(self):
        """the `pipx`, `git clone` and `claude plugin marketplace add` lines name `v0.1.3` — each install is pinned to the release's tag (robolease-035 D5; the lines as at `96b468a`, the tag moved)"""
        lines = [line for fence in sh_fences("docs/install.md") for line in fence.splitlines()]
        for command in INSTALL_PAGE_COMMANDS:
            with self.subTest(command):
                self.assertIn(command, lines)

    def test_names_0_1_3_where_it_names_the_release(self):
        """the opening names RoboLease 0.1.3 and the tag `v0.1.3`, and the checkout's commands print `0.1.3` (robolease-035 D5; the sentences as at `96b468a`, the version moved)"""
        flat = " ".join(self.text.split())
        for token in ("RoboLease 0.1.3", "`v0.1.3`", "`robolease 0.1.3`", "`robolease-admin 0.1.3`"):
            with self.subTest(token):
                self.assertIn(token, flat)


# MARK: - the Homebrew formula: the tag, the skills, the caveat and its test (robolease-035 D5, D17)

FORMULA = "packaging/homebrew/robolease.rb"
FORMULA_URL = 'url "https://github.com/AJschoons/robolease/archive/refs/tags/v0.1.3.tar.gz"'
ZERO_SHA256 = 'sha256 "%s"' % ("0" * 64)
SHA256_COMMENT = "# The tag's tarball does not exist until the tag is pushed; its sha256 is filled in then."
VIRTUALENV_LINE = "virtualenv_install_with_resources"
PKGSHARE_LINE = 'pkgshare.install "skills"'
SKILL_NAMES = ("robolease", "robolease-setup")
# A skill's folder named through `opt_pkgshare`: `#{opt_pkgshare}/skills/<name>` or `opt_pkgshare/"skills/<name>"`.
OPT_SKILL_FOLDER = re.compile(r'opt_pkgshare\W{1,4}skills/([a-z0-9-]+)')


def ruby_block(text, opening):
    """The stripped lines of the block whose opening line, stripped, is `opening`, up to the `end` at
    that line's indentation; [] when there is no such block."""
    lines = text.splitlines()
    start = next((index for index, line in enumerate(lines) if line.strip() == opening), None)
    if start is None:
        return []
    indent = lines[start][:len(lines[start]) - len(lines[start].lstrip())]
    end = next((index for index in range(start + 1, len(lines)) if lines[index] == indent + "end"), len(lines))
    return [line.strip() for line in lines[start + 1:end]]


class HomebrewFormula(unittest.TestCase):
    """Read as text: no test runs `brew` (robolease-035 Landmines). `brew style` and `brew test` are
    the outward script's (D19 steps 6 and 7)."""

    def setUp(self):
        self.text = read(FORMULA)
        self.lines = [line.strip() for line in self.text.splitlines()]

    def test_fetches_the_v0_1_3_tag(self):
        """the `url` is the tarball of `v0.1.3` — the tap's formula is written from this one (robolease-035 D5 "`packaging/homebrew/robolease.rb:6`")"""
        self.assertIn(FORMULA_URL, self.lines)

    def test_keeps_the_zero_sha256_and_its_comment(self):
        """the tarball's `sha256` is still the zero placeholder under its comment — the script fills the real hash in the tap's copy (robolease-035 D5 "the formula's zero `sha256` and its comment stay")"""
        first = next(index for index, line in enumerate(self.lines) if line.startswith("sha256 "))

        self.assertEqual([SHA256_COMMENT, ZERO_SHA256], self.lines[first - 1:first + 1])

    def test_installs_the_skills_into_pkgshare__after_the_virtualenv(self):
        """`install` runs `virtualenv_install_with_resources`, then `pkgshare.install "skills"` — the other order moves `skills/` away before the package build reads it (robolease-035 D17 "After `virtualenv_install_with_resources`, `pkgshare.install` … The order matters")"""
        install = ruby_block(self.text, "def install")

        self.assertEqual([VIRTUALENV_LINE, PKGSHARE_LINE], [line for line in install if line in (VIRTUALENV_LINE, PKGSHARE_LINE)])

    def test_caveats_name_the_folder_through_opt_pkgshare_alone(self):
        """the caveat names the skills through `opt_pkgshare`, never the versioned `pkgshare` — a link made from it breaks on the next upgrade (robolease-035 D17 "names the folder through the stable `opt` path")"""
        caveats = "\n".join(ruby_block(self.text, "def caveats"))

        self.assertEqual((True, []), ("opt_pkgshare" in caveats, re.findall(r"(?<!opt_)\bpkgshare\b", caveats)))

    def test_caveats_give_one_ln_s_line_per_skill(self):
        """two `ln -s` lines, one from each skill's folder under `opt_pkgshare` — a reader links each skill by copying a line (robolease-035 D17 "gives one `ln -s` line per skill") (assumed Q3)"""
        linked = [OPT_SKILL_FOLDER.findall(line) for line in ruby_block(self.text, "def caveats") if "ln -s" in line]

        self.assertEqual([["robolease"], ["robolease-setup"]], sorted(linked))

    def test_caveats_link_each_skill_into_a_skills_folder(self):
        """each `ln -s` line ends in a harness's skills folder — the example says where a link goes, not only where it comes from (robolease-035 D17 "into a harness's skills folder as an example") (assumed Q3)"""
        ln_lines = [line for line in ruby_block(self.text, "def caveats") if "ln -s" in line]
        self.assertTrue(ln_lines, "the formula has no caveat with an `ln -s` line")

        self.assertEqual([], [line for line in ln_lines if "skills" not in line.split()[-1]])

    def test_caveats_tell_a_claude_code_plugin_user_to_skip_the_links(self):
        """a caveat line names the Claude Code plugin and that it brings its own skills — linked as well, a session holds two skills of one name (040 D5; U39 F9)"""
        caveats = ruby_block(self.text, "def caveats")

        self.assertTrue([line for line in caveats if "plugin" in line and "skills" in line], caveats)

    def test_caveats_name_the_agents_page(self):
        """the caveat names `docs/agents.md` — the page with the other routes and harnesses (robolease-035 D17 "and names `docs/agents.md`")"""
        self.assertIn("docs/agents.md", "\n".join(ruby_block(self.text, "def caveats")))

    def test_test_block_asserts_both_skill_files_under_pkgshare(self):
        """`test do` names each `skills/<name>/SKILL.md` under `pkgshare` — `brew test` then fails an install that lost a skill (robolease-035 D17 "`test do` asserts both `SKILL.md` files exist under `pkgshare`") (assumed Q4)"""
        test_block = ruby_block(self.text, "test do")
        for name in SKILL_NAMES:
            with self.subTest(name):
                self.assertTrue([line for line in test_block if "pkgshare" in line and "skills/%s/SKILL.md" % name in line],
                                test_block)

    def test_test_block_runs_the_skills_verb_into_testpath(self):
        """`test do` runs `robolease-admin skills --to` a folder under `testpath` — the one place a built Homebrew package runs the verb (robolease-035 D17 "`robolease-admin skills --to` a folder under `testpath`") (assumed Q4)"""
        test_block = ruby_block(self.text, "test do")

        self.assertTrue([line for line in test_block
                         if re.search(r"robolease-admin\W+skills\b", line) and "--to" in line and "testpath" in line],
                        test_block)

    def test_test_block_checks_the_verb_wrote_both_skills(self):
        """`test do` names each `<name>/SKILL.md` under `testpath` — the verb's exit 0 alone does not show it wrote both (robolease-035 D17 "exits 0 and writes both") (assumed Q4)"""
        test_block = ruby_block(self.text, "test do")
        for name in SKILL_NAMES:
            with self.subTest(name):
                self.assertTrue([line for line in test_block if "testpath" in line and "%s/SKILL.md" % name in line],
                                test_block)


# MARK: - every script names /usr/bin/python3, never python3

class SystemInterpreter(unittest.TestCase):

    def test_shims_start_with_the_system_python_shebang(self):
        """each shim's first line is `#!/usr/bin/python3` — PATH's python3 may be newer than the 3.9 floor"""
        for relpath in SHIMS:
            with self.subTest(relpath):
                self.assertEqual("#!/usr/bin/python3", read(relpath).splitlines()[0])

    def test_no_script_names_a_bare_python3(self):
        """no script calls a bare python3 — that resolves to whatever PATH holds, not the 3.9 floor"""
        for relpath in SCRIPTS:
            with self.subTest(relpath):
                self.assertNotRegex(read(relpath), BARE_PYTHON)


# MARK: - AGENTS.md and the README

class AgentsMd(unittest.TestCase):

    def setUp(self):
        self.text = read("AGENTS.md")

    def test_names_each_exact_term(self):
        """AGENTS.md spells the interpreter, the runner, HOME and the subject form — a cold-start agent copies them"""
        for term in ("/usr/bin/python3", "tests/run.sh", "HOME", "<area>: <what changed>"):
            with self.subTest(term):
                self.assertIn(term, self.text)

    def test_names_each_working_rule_in_any_case(self):
        """AGENTS.md names standard library only, fakes, a scratch home, invented examples"""
        for phrase in ("standard library", "fake", "scratch", "invented"):
            with self.subTest(phrase):
                self.assertIn(phrase, self.text.lower())


class Readme(unittest.TestCase):

    def setUp(self):
        self.text = read("README.md")

    def test_links_the_install_page_and_the_claude_code_page(self):
        """the README links `docs/install.md` and the adapter's page — a stranger's first two questions"""
        for target in ("docs/install.md", "adapters/claude-code/README.md"):
            with self.subTest(target):
                self.assertIn("](%s)" % target, self.text)

    def test_says_the_lease_is_not_access_control(self):
        """the README says leasing is not access control — a reader must not mistake it for isolation"""
        self.assertIn("not access control", self.text)

    def test_installs_with_homebrew__in_its_first_command(self):
        """the README's first `sh` fence is the Homebrew install alone — the install most visitors run, first on the page"""
        fence = re.search(r"^```sh\n(.*?)^```$", self.text, re.MULTILINE | re.DOTALL)

        self.assertEqual("brew install ajschoons/tap/robolease\n", fence.group(1))

    def test_fits_in_90_lines(self):
        """the README is at most 90 lines — a landing page a visitor scans, with the detail one link deeper"""
        self.assertLessEqual(len(self.text.splitlines()), 90)


# MARK: - CLAUDE.md, the LICENSE and the license metadata

class ClaudeMd(unittest.TestCase):

    def test_is_exactly_an_import_of_agents_md(self):
        """CLAUDE.md is the one line `@AGENTS.md` — the rules live in one file, read by every harness"""
        self.assertEqual("@AGENTS.md\n", read("CLAUDE.md"))


class License(unittest.TestCase):

    def setUp(self):
        self.lines = read("LICENSE").splitlines()

    def test_is_the_mit_license(self):
        """the LICENSE's first line is `MIT License` — the license the metadata and the pages name"""
        self.assertEqual("MIT License", self.lines[0])

    def test_has_a_2026_copyright_line(self):
        """the LICENSE carries a `Copyright (c) 2026 ` line — the year the code was first published"""
        self.assertTrue(any(line.startswith("Copyright (c) 2026 ") for line in self.lines), self.lines[:4])

    def test_pyproject_declares_the_mit_license(self):
        """pyproject.toml's `license` is the SPDX expression "MIT", not the table setuptools deprecates — what an installed package's metadata names (robolease-035 D4 `license = "MIT"`)"""
        self.assertRegex(read("pyproject.toml"), r'(?m)^license\s*=\s*"MIT"\s*$')

    def test_pyproject_names_the_license_file__in_license_files(self):
        """`license-files` is `["LICENSE"]`, a file that is there — a build that ships no license text breaks the MIT terms (robolease-035 D4 `license-files = ["LICENSE"]`)"""
        declaration = re.search(r'(?m)^license-files\s*=\s*\[([^\]]*)\]', read("pyproject.toml"))
        self.assertIsNotNone(declaration, "no `license-files = [...]` in pyproject.toml")
        named = re.findall(r'"([^"]+)"', declaration.group(1))

        self.assertEqual((["LICENSE"], [True]), (named, [(ROOT / name).is_file() for name in named]))


# MARK: - nothing but the hook names the workflow tool

class OnlyTheHookNamesTheTool(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.scratch = Path(tempfile.mkdtemp(prefix="packaging-"))
        cls.addClassCleanup(shutil.rmtree, str(cls.scratch), True)

    def test_git_grep_finds_the_word_only_in_the_hook(self):
        """`git grep -il` finds the tool's name in the hook alone — the repository becomes public"""
        result = subprocess.run(
            ["git", "grep", "-il", TOOL_WORD],
            cwd=str(ROOT),
            env=scratch_env(self.scratch, CLEARED),
            capture_output=True,
            text=True,
            timeout=60,
        )

        self.assertEqual(HOOK_PATH + "\n", result.stdout, result.stderr)


if __name__ == "__main__":
    unittest.main()
