"""What the guard runs for every session on a machine with an emulator slot (robolease-011 A5; U2
rules G6, G11): `adb version`, `adb help`, `adb --version`, `adb --help`, `emulator -list-avds`,
`-version` and `-help`, and `avdmanager` other than `create`, `delete` and `move`, run holding an
emulator or not; and a command whose command word is `robolease` runs whatever `adb` it carries.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers every verb with
the G table's `status --json` (`g_table_slots`), slot 11 leased to this session or to a third."""
import unittest

from tests.lease_harness import THIRD_OWNER, HookTestCase, g_table_slots

EVERY_SESSION_ALLOWED = ("adb version", "adb help", "adb --version", "adb --help", "emulator -list-avds",
                         "emulator -version", "emulator -help", "avdmanager list avd")


# MARK: - G6 · reads that reach no emulator

class Reads(HookTestCase):

    def test_allows_each_read__when_the_session_holds_an_emulator(self):
        """`adb version`, `adb help`, `adb --version`, `adb --help`, `emulator -list-avds`, `-version`, `-help` and `avdmanager list avd` run holding `emulator-5600` (G6; A5 "Runs for every session")"""
        self.given_status_answer(*g_table_slots())
        for command in EVERY_SESSION_ALLOWED:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_each_read__when_the_session_holds_no_emulator(self):
        """the same eight commands run when slot 11 is another session's (G6 "Allowed, holding or not")"""
        self.given_status_answer(*g_table_slots(mine=THIRD_OWNER))
        for command in EVERY_SESSION_ALLOWED:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_avdmanager_list_target__when_the_session_holds_no_emulator(self):
        """`avdmanager list target` runs holding no emulator — only `create`, `delete` and `move` are the maintainer's (A5 "`avdmanager create`, `delete` and `move` (the maintainer's)")"""
        self.given_status_answer(*g_table_slots(mine=THIRD_OWNER))

        self.assertAllowed(self.guard_command("avdmanager list target"))


# MARK: - G11 · `robolease run` is RoboLease's command, not `adb`

class RoboleaseRun(HookTestCase):

    def test_allows_robolease_run_with_an_adb_command__when_the_session_holds_no_emulator(self):
        """`robolease run --kind android-emulator -- adb shell getprop` and `robolease run --slot 11 -- adb -s emulator-5600 shell getprop` run — the command word is `robolease` (G11)"""
        self.given_status_answer(*g_table_slots(mine=THIRD_OWNER))
        for command in ("robolease run --kind android-emulator -- adb shell getprop",
                        "robolease run --slot 11 -- adb -s emulator-5600 shell getprop"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))


if __name__ == "__main__":
    unittest.main()
