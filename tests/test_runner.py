"""Behavior of tests/run.sh, the whole-suite runner.

Each scenario copies run.sh and the personal-details check into a scratch git tree with two small
suites of its own, so the runner never recurses into this repository's suites or touches its index.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNER = ROOT / "tests" / "run.sh"
CHECK = ROOT / "tools" / "check_personal_details.py"
CLEARED = None

MAC_HOMES = "/Us" + "ers/"
NAME = "zor" + "bin"

PASSING_SUITE = '''import unittest


class Passing(unittest.TestCase):

    def test_passes(self):
        self.assertEqual(2, 1 + 1)
'''

FAILING_SUITE = '''import unittest


class Failing(unittest.TestCase):

    def test_fails(self):
        self.assertEqual(3, 1 + 1)
'''


def scratch_env(home, denylist):
    """A minimal environment: scratch HOME, system paths only, no inherited git or python state."""
    env = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "LANG": "en_US.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    tmp = os.environ.get("TMPDIR")
    if tmp:
        env["TMPDIR"] = tmp
    if denylist is not CLEARED:
        env["ROBOLEASE_DENYLIST"] = str(denylist)
    return env


def git(repo, home, *args):
    result = subprocess.run(
        ["git"] + list(args),
        cwd=str(repo),
        env=scratch_env(home, CLEARED),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise AssertionError("git %s failed: %s" % (" ".join(args), result.stderr))
    return result.stdout


def commit(repo, home, subject):
    git(repo, home, "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", subject)
    return git(repo, home, "rev-parse", "HEAD").strip()


def given_tree(scratch, home, beta_suite):
    """A scratch git tree on main: run.sh, the check, and suites test_alpha (passing) and test_beta, committed."""
    repo = Path(tempfile.mkdtemp(dir=str(scratch))) / "tree"
    (repo / "tests").mkdir(parents=True)
    (repo / "tools").mkdir()
    shutil.copy2(str(RUNNER), str(repo / "tests" / "run.sh"))
    shutil.copy2(str(CHECK), str(repo / "tools" / "check_personal_details.py"))
    (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "tests" / "test_alpha.py").write_text(PASSING_SUITE, encoding="utf-8")
    (repo / "tests" / "test_beta.py").write_text(beta_suite, encoding="utf-8")
    git(repo, home, "init", "-q", "-b", "main")
    git(repo, home, "config", "user.name", "Test Author")
    git(repo, home, "config", "user.email", "author" + "@" + "example.com")
    git(repo, home, "config", "commit.gpgsign", "false")
    git(repo, home, "add", "-A")
    commit(repo, home, "tests: scratch suites")
    return repo


def run_runner(repo, home):
    """Run the copied tests/run.sh from the scratch tree's root; stdout and stderr merged."""
    return subprocess.run(
        [str(repo / "tests" / "run.sh")],
        cwd=str(repo),
        env=scratch_env(home, CLEARED),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=300,
    )


class RunnerScenario:
    """One scratch tree and one runner run per class; the tests read the shared result."""

    beta_suite = PASSING_SUITE

    @classmethod
    def setUpClass(cls):
        cls.scratch = Path(tempfile.mkdtemp(prefix="runner-"))
        cls.addClassCleanup(shutil.rmtree, str(cls.scratch), True)
        cls.home = cls.scratch / "home"
        cls.home.mkdir()
        cls.repo = given_tree(cls.scratch, cls.home, cls.beta_suite)
        cls.arrange()
        cls.result = run_runner(cls.repo, cls.home)

    @classmethod
    def arrange(cls):
        """Scenario-specific changes to the committed tree, made before the run."""

    def output_lines(self):
        return self.result.stdout.splitlines()

    def last_line(self):
        return (self.result.stdout.rstrip("\n").splitlines() or [""])[-1]

    def lines_starting(self, prefix):
        return [line for line in self.output_lines() if line.startswith(prefix)]


# MARK: - one verdict line per suite, then the check over the tree and main..HEAD, then EXIT=<n>

class AllSuitesPassAndTheCheckIsClean(RunnerScenario, unittest.TestCase):

    def test_prints_an_ok_line_for_each_suite(self):
        """each suite gets a `<module>: OK` line — a green run must show which suites it ran"""
        self.assertIn("test_alpha: OK", self.output_lines(), self.result.stdout)
        self.assertIn("test_beta: OK", self.output_lines(), self.result.stdout)

    def test_ends_with_exit_0_and_exits_0(self):
        """a green run ends `EXIT=0` and exits 0 — gates read either one"""
        self.assertEqual(("EXIT=0", 0), (self.last_line(), self.result.returncode), self.result.stdout)


class OneSuiteFailsAndTheCheckIsClean(RunnerScenario, unittest.TestCase):

    beta_suite = FAILING_SUITE

    def test_prints_a_failed_line_for_the_failing_suite(self):
        """a failing suite gets a `<module>: FAILED (` line — the reader must see which suite broke"""
        self.assertEqual(1, len(self.lines_starting("test_beta: FAILED (")), self.result.stdout)

    def test_still_prints_an_ok_line_for_the_passing_suite(self):
        """one failing suite does not stop the others — a single red must not hide the rest of the picture"""
        self.assertIn("test_alpha: OK", self.output_lines(), self.result.stdout)

    def test_ends_with_exit_1_and_exits_1__even_though_the_check_passes(self):
        """a failing suite followed by a clean check still ends non-zero — the last command's 0 must not mask the failure"""
        self.assertEqual(("EXIT=1", 1), (self.last_line(), self.result.returncode), self.result.stdout)


class AStagedFileHasAHomePath(RunnerScenario, unittest.TestCase):

    @classmethod
    def arrange(cls):
        (cls.repo / "planted.txt").write_text(
            "nothing here\nsee " + MAC_HOMES + NAME + "/notes\n", encoding="utf-8")
        git(cls.repo, cls.home, "add", "planted.txt")

    def test_names_the_file_and_line_of_the_hit(self):
        """the check's hit reaches the runner's output with file and line — a bare non-zero exit leaves nothing to fix"""
        self.assertEqual(1, len(self.lines_starting("planted.txt:2: home-path: ")), self.result.stdout)

    def test_ends_with_exit_1_and_exits_1(self):
        """a check hit fails the run even when every suite passes — the tripwire must stop the gate"""
        self.assertEqual(("EXIT=1", 1), (self.last_line(), self.result.returncode), self.result.stdout)


class ABranchCommitHasAHomePath(RunnerScenario, unittest.TestCase):

    @classmethod
    def arrange(cls):
        git(cls.repo, cls.home, "checkout", "-q", "-b", "topic")
        cls.commit_id = commit(cls.repo, cls.home, "notes: moved from " + MAC_HOMES + NAME + "/notes")

    def test_reports_the_commit_hit_from_main_to_head(self):
        """the runner also checks main..HEAD — a personal detail in a branch's commit message is published with it"""
        prefix = "commit " + self.commit_id[:12] + ": subject: home-path: "

        self.assertEqual(1, len(self.lines_starting(prefix)), self.result.stdout)

    def test_ends_with_exit_1_and_exits_1(self):
        """a commit-message hit fails the run — the tree being clean is not enough"""
        self.assertEqual(("EXIT=1", 1), (self.last_line(), self.result.returncode), self.result.stdout)


if __name__ == "__main__":
    unittest.main()
