"""Packaging and agent instructions: what an installer and a cold-start agent read first."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import CLEARED, scratch_env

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


class VersionLivesInOnePlace(unittest.TestCase):

    def test_package_init_sets_the_version(self):
        """robolease/__init__.py holds `__version__ = "0.1.0"` — the one place to change it"""
        self.assertRegex(read("robolease/__init__.py"), r'(?m)^__version__\s*=\s*"0\.1\.0"\s*$')

    def test_no_other_packaged_file_spells_the_version(self):
        """no other packaged file spells 0.1.0 — declared guard: against a second copy of the version, the one the next bump misses"""
        for relpath in ("pyproject.toml", "robolease/cli.py", "robolease/admin.py") + SHIMS:
            with self.subTest(relpath):
                self.assertNotIn("0.1.0", read(relpath))

    def test_the_changelog_has_one_entry__for_the_version(self):
        """CHANGELOG.md has one `## ` entry, headed by the version — a release with no entry, or a stale one, misleads"""
        headings = [line for line in read("CHANGELOG.md").splitlines() if line.startswith("## ")]

        self.assertEqual(["## 0.1.0"], headings)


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
        """pyproject.toml's `license` is MIT — what an installed package's metadata names"""
        self.assertRegex(read("pyproject.toml"), r'(?m)^license\s*=\s*\{\s*text\s*=\s*"MIT"\s*\}\s*$')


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
