"""`robolease rules` (D13): the usage rules for any agent on standard output and exit 0, read from
no spec, store, listing or environment variable; any argument is exit 2 with usage; `--help`
names the verb. The text carries the facts its bound lists and names no harness.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with the fake `xcrun` and the fake `ps` first on PATH."""
import unittest

from tests.lease_harness import LeaseTestCase, lines_naming


# MARK: - R1 · the rules print from nothing (D13 "reads no spec, store, listing or environment variable")

class PrintedFromNothing(LeaseTestCase):

    def test_exits_0_with_text_on_stdout_and_nothing_on_stderr__with_no_spec_and_no_state_directory(self):
        """`robolease rules` prints the rules on a machine with no pool — an agent on such a machine could not learn them (D13; U1 check 1)"""
        result = self.robolease("rules")

        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertTrue(result.stdout.strip(), result.stdout)

    def test_creates_no_state_directory_and_lists_no_devices__when_it_prints_the_rules(self):
        """printing the rules touches no state and runs no `simctl list` — a read of the rules would cost a fetch or leave files (D13 "reads no spec, store, listing")"""
        self.robolease("rules")

        self.assertEqual((False, 0), (self.state_dir.exists(), self.list_calls()))

    def test_exits_0_with_nothing_on_stderr__with_a_malformed_spec_an_unreadable_store_and_a_bad_owner(self):
        """a broken spec, store or ROBOLEASE_OWNER does not stop the rules — the agent that most needs them is on a broken machine (D13 "reads no spec, store, listing or environment variable")"""
        self.given_bytes(self.spec_path, b"not json")
        self.given_store()
        self.given_unopenable(self.store_path)

        result = self.robolease("rules", env=self.env(ROBOLEASE_SPEC=str(self.spec_path), ROBOLEASE_OWNER="bad owner!"))

        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertTrue(result.stdout.strip(), result.stdout)


# MARK: - R1 · the verb takes no argument (D13 "takes no flag; any argument is exit 2 with usage")

class TakesNoArgument(LeaseTestCase):

    def test_exits_2_with_usage_on_stderr_and_nothing_on_stdout__for_an_extra_word(self):
        """`robolease rules extra` is a usage error — an ignored argument hides a caller's mistake (D13; U1 check 1; usage on stderr assumed Q4)"""
        result = self.robolease("rules", "extra")

        self.assertEqual((2, ""), (result.returncode, result.stdout))
        self.assertIn("usage", result.stderr.lower())

    def test_exits_2__for_a_flag(self):
        """`robolease rules --json` is a usage error — the verb takes no flag (D13 "takes no flag")"""
        result = self.robolease("rules", "--json")

        self.assertEqual(2, result.returncode, result.stdout)


# MARK: - R1 · the help names the verb (D13 "`robolease --help` names it")

class HelpNamesRules(LeaseTestCase):

    def test_names_rules_and_exits_0__for_help(self):
        """`robolease --help` names `rules` — an agent reading the help would not find the rules (D13; U1 check 1)"""
        result = self.robolease("--help")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertRegex(result.stdout, r"\brules\b")


# MARK: - R2 · the text carries its bound's facts and names no harness (D13 "The text's bound")

class CarriesTheFacts(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.text = self.robolease("rules").stdout

    def test_names_acquire_release_status_and_run(self):
        """the rules name each verb a consumer uses — an agent would not know how to get, look at or give back a device (D13; U1 check 1)"""
        for verb in ("acquire", "release", "status", "run"):
            with self.subTest(verb):
                self.assertRegex(self.text, r"\b%s\b" % verb)

    def test_names_booted_and_every_other_target_never_to_use(self):
        """the rules name `booted`, `all`, `shutdown all`, `erase` and `killall Simulator` — those are what break another agent's device (D13 "never `booted`, `all`, `shutdown all`, `erase` or `killall Simulator`")"""
        for target in ("booted", "all", "shutdown all", "erase", "killall Simulator"):
            with self.subTest(target):
                self.assertIn(target, self.text)

    def test_names_robolease_admin(self):
        """the rules name `robolease-admin` as the maintainer's — an agent would try the admin command (D13; U1 check 1)"""
        self.assertIn("robolease-admin", self.text)

    def test_names_exit_3_and_exit_4(self):
        """the rules say what exits 3 and 4 mean — an agent would retry a pool that has no device (D13 "what exits 3 and 4 mean")"""
        for status in (3, 4):
            with self.subTest(status):
                self.assertTrue(lines_naming(self.text, status), self.text)


if __name__ == "__main__":
    unittest.main()
