"""The verbs at the entry point: `robolease` takes `acquire`, `status` and `release`;
`robolease-admin` does not."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.fake_xcrun import FakeXcrun
from tests.support import CLEARED, scratch_env

ROOT = Path(__file__).resolve().parent.parent
ROBOLEASE = ROOT / "bin" / "robolease"
ROBOLEASE_ADMIN = ROOT / "bin" / "robolease-admin"
VERBS = ("acquire", "status")


def first_line(text):
    return (text.splitlines() or [""])[0]


class EntryTestCase(unittest.TestCase):

    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix="cli-verbs-"))
        self.addCleanup(shutil.rmtree, str(self.scratch), True)
        self.home = self.scratch / "home"
        self.home.mkdir()
        self.fake = FakeXcrun(self.scratch)

    def env(self):
        """Scratch HOME, the fake `xcrun`, spec and state under the scratch directory: a verb
        wrongly dispatched must not reach a real simulator or the real state."""
        env = self.fake.env_for(scratch_env(self.home, CLEARED))
        env["ROBOLEASE_SPEC"] = str(self.scratch / "pool.json")
        env["ROBOLEASE_STATE_DIR"] = str(self.scratch / "state")
        return env

    def run_command(self, command, *args):
        return subprocess.run(
            [str(command)] + list(args),
            cwd=str(self.scratch),
            env=self.env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )


# MARK: - E1 · robolease's help names its verbs

class HelpNamesTheVerbs(EntryTestCase):

    def test_names_acquire_and_status_and_exits_0__for_help(self):
        """`robolease --help` names each verb on stdout — an agent reading the help would not learn the commands exist"""
        result = self.run_command(ROBOLEASE, "--help")

        self.assertEqual((0, ""), (result.returncode, result.stderr))
        for verb in VERBS:
            with self.subTest(verb):
                self.assertRegex(result.stdout, r"\b%s\b" % verb)

    def test_names_release_and_exits_0__for_help(self):
        """`robolease --help` names `release` too — an agent reading the help would never give a device back"""
        result = self.run_command(ROBOLEASE, "--help")

        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertRegex(result.stdout, r"\brelease\b")


# MARK: - E2 · robolease-admin takes no verbs: they are usage errors there (D26)

class AdminTakesNoVerbs(EntryTestCase):

    def test_exits_2_with_usage_on_stderr_and_nothing_on_stdout__for_a_robolease_verb(self):
        """`robolease-admin acquire` and `status` are usage errors — the verbs leaking into the shared entry code would widen the admin command"""
        for verb in VERBS:
            with self.subTest(verb):
                result = self.run_command(ROBOLEASE_ADMIN, verb)

                self.assertEqual((2, ""), (result.returncode, result.stdout))
                self.assertTrue(first_line(result.stderr).startswith("usage: robolease-admin "),
                                result.stderr)

    def test_exits_2_with_usage_on_stderr_and_nothing_on_stdout__for_release(self):
        """`robolease-admin release` is a usage error — force release is robolease-003's, not a leak of the verb (D12, D26)"""
        result = self.run_command(ROBOLEASE_ADMIN, "release")

        self.assertEqual((2, ""), (result.returncode, result.stdout))
        self.assertTrue(first_line(result.stderr).startswith("usage: robolease-admin "), result.stderr)


if __name__ == "__main__":
    unittest.main()
