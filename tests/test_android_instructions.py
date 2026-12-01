"""`robolease rules` carries the Android facts (U3 "Instructions"): the Android row, `--kind`, the
serial and the two `ANDROID_` variables, exit 6, and their bound — the device only through the
lease's `adb_server_port` and `serial`, never `adb kill-server` or `adb shell reboot -p`, a sandboxed
shell cannot start an emulator — and nothing that says an app's sign-in survives. The tests hold the
facts, not the sentences: the wording is copy for the maintainer, checked by the scratch run.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import unittest

from tests.lease_harness import LeaseTestCase, lines_naming

# Words that would claim a signed-in app survives a stop: the evidence is one marker file. Not
# "log in", which the log's path in the state directory may read as.
SIGN_IN_CLAIM = r"(?i)\bsign(ed|s)?[- ]?in\b|\blogged[- ]in\b|\blogin\b"


class AndroidRules(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.text = self.robolease("rules").stdout


# MARK: - R11 · the rules carry the Android facts (U3 "Instructions")

class CarriesTheAndroidFacts(AndroidRules):

    def test_names_kind_and_android_emulator(self):
        """an agent learns how to ask for an emulator — without `--kind android-emulator` it would never get one (D3 "So a bare `acquire`, a bare `run` … never get an emulator"; U3 "gain … `--kind`")"""
        for fact in ("--kind", "android-emulator"):
            with self.subTest(fact):
                self.assertIn(fact, self.text)

    def test_names_the_android_rows_console_port_and_adb_server_port(self):
        """the rules name the Android row's two port keys (D2 the row `console_port`, `adb_server_port`; U3 "gain the Android row") (assumed Q5)"""
        for key in ("console_port", "adb_server_port"):
            with self.subTest(key):
                self.assertIn(key, self.text)

    def test_names_serial_android_serial_and_android_adb_server_port(self):
        """an agent learns where its device is named: the lease's `serial` and the two variables `run` sets (D7 `serial`; D16 "`ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT`"; U3 "the serial and the two `ANDROID_` variables")"""
        for fact in ("serial", "ANDROID_SERIAL", "ANDROID_ADB_SERVER_PORT"):
            with self.subTest(fact):
                self.assertIn(fact, self.text)

    def test_says_what_exit_6_means(self):
        """a line names exit 6 — an agent would retry a device that did not start (D9 "Exit 6 is new: a device that did not start"; U3 "and exit 6")"""
        self.assertTrue(lines_naming(self.text, 6), self.text)

    def test_names_the_sandbox(self):
        """the rules say a sandboxed shell cannot start an emulator — an agent there would read exit 6 as a broken pool (U3 "a sandboxed shell cannot start one, so exit 6 there means ask outside it"; D9 Q7)"""
        self.assertIn("sandbox", self.text.lower())

    def test_names_adb_kill_server_and_reboot_p_as_never_to_use(self):
        """the rules name the two `adb` commands that break another agent's emulator or the pool's server (U3 "never `adb kill-server`, `adb shell reboot -p` or another serial"; D10 "Never `adb shell reboot -p`")"""
        for target in ("adb kill-server", "reboot -p"):
            with self.subTest(target):
                self.assertIn(target, self.text)

    def test_claims_nothing_about_a_sign_in_surviving(self):
        """nothing says an app's sign-in survives a stop — the only evidence is a marker file (U3 "Nothing in them says an app's sign-in survives: the evidence is a marker file")"""
        self.assertNotRegex(self.text, SIGN_IN_CLAIM)


if __name__ == "__main__":
    unittest.main()
