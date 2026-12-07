"""How the guard reads a held phone's subcommand words (robolease-029 D1 to D4): in the held form at
a held phone, leading `wait-for-` words are skipped; behind `shell` and its options, `exec-out` or
`exec-in`, a device command whose first word is `reboot` is refused; the word left otherwise is
judged as at the base. `root`, `unroot` and `sideload` stay allowed. An emulator's pair, a pair not
held and every other command are decided as at the base. The `emulator` start refusal names no
`robolease acquire` on a pool with no emulator slot.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`
with U2's machine (`u2_slots`), or the phone-only one (`phone_only_slots`), each leased as the class
says."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER
from tests.test_guard_android_device_held import U2Machine, phone_only_slots

P = "adb -P 5037 -s EXAMPLE0SERIAL1"
E = "adb -P 5701 -s emulator-5600"
# Row 1: a life word after a wait word.
LIFE_AFTER_A_WAIT = ("wait-for-device kill-server", "wait-for-usb-device start-server", "wait-for-device tcpip 5555",
                     "wait-for-device reboot bootloader", "wait-for-device reboot-bootloader",
                     "wait-for-device emu kill")
# Row 3: a device command `reboot` behind `exec-out` or `exec-in`.
REBOOT_BEHIND_EXEC = ("exec-out reboot bootloader", "exec-out reboot", "exec-in reboot")
# Row 4: a device command `reboot` behind `shell`'s options.
REBOOT_BEHIND_SHELL_OPTIONS = ("shell -t reboot", "shell -n reboot", "shell -T reboot -p", "shell -x reboot",
                               "shell -tt reboot", "shell -Tt reboot", "shell -- reboot", "shell -t -- reboot")
# Row 5: `e`'s value skipped, joined or the next word.
REBOOT_AFTER_E_VALUE = ("shell -e none reboot", "shell -enone reboot", "shell -te none reboot",
                        "shell -e x -t reboot")
# Row 6: the device command as one quoted word.
REBOOT_QUOTED = ("shell 'reboot -p'", "shell -t 'reboot -p'", "exec-out 'reboot bootloader'")
# Row 7: wait words before a device command, and upper case.
WAIT_THEN_DEVICE_COMMAND = ("wait-for-device shell reboot", "wait-for-device shell -t reboot",
                            "wait-for-device exec-out reboot", "WAIT-FOR-DEVICE KILL-SERVER")
# Row 8: allowed after wait words, and `exec-out` and `exec-in` with another command.
ALLOWED_AFTER_A_WAIT = ("wait-for-device", "wait-for-device shell getprop", "wait-for-device reboot",
                        "wait-for-device root", "wait-for-device sideload x.zip", "exec-out screencap -p",
                        "exec-in cat")
# Row 9: only the device command's first word is read.
ALLOWED_DEVICE_COMMANDS = ("shell -t getprop", "shell -e none getprop", "shell -e reboot getprop",
                           "shell echo reboot", "shell 'echo reboot'", "shell -t", "shell")
# Row 10: the same forms at an emulator's pair.
EMULATOR_FORMS = ("wait-for-device kill-server", "exec-out reboot bootloader", "shell -t reboot", "shell 'reboot -p'")
# Row 11: the forms at a phone another session holds.
NOT_HELD_FORMS = ("wait-for-device kill-server", "shell -t reboot")
HELD_FORM_RULE = "an `adb` command must write `-P <port> -s <serial>` before its subcommand"
EMULATOR_START_COMMAND = "emulator -avd Example_AVD_1"
ANY_ACQUIRE = "robolease acquire"
EMULATOR_ACQUIRE = "robolease acquire --kind android-emulator"


class ThePhonesHolder(U2Machine):

    def setUp(self):
        super().setUp()
        self.given_machine(phone=OWNER)

    def assertEachRefused(self, subcommands):
        for subcommand in subcommands:
            with self.subTest(subcommand=subcommand):
                self.denial_reason(self.guard_command("%s %s" % (P, subcommand)))

    def assertEachAllowed(self, subcommands):
        for subcommand in subcommands:
            with self.subTest(subcommand=subcommand):
                self.assertAllowed(self.guard_command("%s %s" % (P, subcommand)))

    # MARK: - refused (D2)

    def test_denies_a_life_word__after_a_wait_word(self):
        """row 1: `kill-server`, `start-server`, `tcpip 5555`, `reboot bootloader`, `reboot-bootloader` and `emu kill` after `wait-for-device` or `wait-for-usb-device` are refused (D2 (a), (d): "Every leading wait word is skipped"; the diagnosis's first form)"""
        self.assertEachRefused(LIFE_AFTER_A_WAIT)

    def test_denies_kill_server__after_two_wait_words(self):
        """row 2: `wait-for-device wait-for-device kill-server` is refused (D2 (a) "Every leading wait word is skipped")"""
        self.assertEachRefused(("wait-for-device wait-for-device kill-server",))

    def test_denies_a_device_reboot__behind_exec_out_and_exec_in(self):
        """row 3: `exec-out reboot bootloader`, `exec-out reboot` and `exec-in reboot` are refused (D2 (c) "after `exec-out` or `exec-in`, the device command's first word … when that is `reboot` the command is refused"; the diagnosis's second form)"""
        self.assertEachRefused(REBOOT_BEHIND_EXEC)

    def test_denies_a_device_reboot__behind_shells_options(self):
        """row 4: `reboot` after `shell -t`, `-n`, `-T … -p`, `-x`, `-tt`, `-Tt`, `--` and `-t --` is refused (D2 (b) "each word that starts with `-` … a word that is `--` ends the options", (c); the diagnosis's third form)"""
        self.assertEachRefused(REBOOT_BEHIND_SHELL_OPTIONS)

    def test_denies_a_device_reboot__after_es_value(self):
        """row 5: `shell -e none reboot`, `-enone reboot`, `-te none reboot` and `-e x -t reboot` are refused (D2 (b) "`e` takes a value, the rest of its own word when letters follow it there, else the next word")"""
        self.assertEachRefused(REBOOT_AFTER_E_VALUE)

    def test_denies_a_device_reboot__written_as_one_quoted_word(self):
        """row 6: `shell 'reboot -p'`, `shell -t 'reboot -p'` and `exec-out 'reboot bootloader'` are refused (D2 (c) "the device command's first word is the next word's first whitespace-separated part")"""
        self.assertEachRefused(REBOOT_QUOTED)

    def test_denies_a_device_reboot_and_upper_case_life_words__after_a_wait_word(self):
        """row 7: `wait-for-device shell reboot`, `… shell -t reboot`, `… exec-out reboot` and `WAIT-FOR-DEVICE KILL-SERVER` are refused (D2 (a) with (c); "Words are compared in lower case, as at the base")"""
        self.assertEachRefused(WAIT_THEN_DEVICE_COMMAND)

    # MARK: - allowed (D2, D3)

    def test_allows_wait_words_alone_reboot_alone_root_and_sideload__and_exec_with_another_command(self):
        """row 8: `wait-for-device` alone, then `shell getprop`, `reboot`, `root` or `sideload x.zip`, and `exec-out screencap -p` and `exec-in cat` run (D2 (a) "with nothing after them the command is allowed", (d) "`reboot` alone … is allowed"; D3)"""
        self.assertEachAllowed(ALLOWED_AFTER_A_WAIT)

    def test_allows_a_device_command_whose_first_word_is_not_reboot(self):
        """row 9: `shell -t getprop`, `shell -e none getprop`, `shell -e reboot getprop` (`reboot` being `e`'s value), `shell echo reboot`, `shell 'echo reboot'`, `shell -t` and `shell` run (D2 (b), (c) "Only its first word is read here")"""
        self.assertEachAllowed(ALLOWED_DEVICE_COMMANDS)


class TheEmulatorsHolder(U2Machine):

    def test_allows_the_same_forms__at_the_emulators_pair(self):
        """row 10: holding the emulator, `wait-for-device kill-server`, `exec-out reboot bootloader`, `shell -t reboot` and `shell 'reboot -p'` after `adb -P 5701 -s emulator-5600` run, as at the base (D1 "The phone's pair only"; "`adb -P 5701 -s emulator-5600 wait-for-device kill-server` stays allowed")"""
        self.given_machine(phone=OTHER_OWNER, emulator=OWNER)
        for subcommand in EMULATOR_FORMS:
            with self.subTest(subcommand=subcommand):
                self.assertAllowed(self.guard_command("%s %s" % (E, subcommand)))


class APhoneNotHeld(U2Machine):

    def test_denies_with_the_held_form_rule__at_another_sessions_phone(self):
        """row 11: the phone `session-def`'s, `wait-for-device kill-server` and `shell -t reboot` after `adb -P 5037 -s EXAMPLE0SERIAL1` are refused by the held-form rule, not the life rule, as at the base (D1 "a pair not held … the decision and the reason are as at the base")"""
        self.given_machine(phone=OTHER_OWNER)
        for subcommand in NOT_HELD_FORMS:
            with self.subTest(subcommand=subcommand):
                reason = self.denial_reason(self.guard_command("%s %s" % (P, subcommand)))

                self.assertIn(HELD_FORM_RULE, reason)


class TheEmulatorStartRefusal(U2Machine):

    def test_names_no_acquire__on_a_pool_with_no_emulator_slot(self):
        """row 12: slots 1 and 30 alone, the phone free, `session-def`'s or this session's: `emulator -avd Example_AVD_1` is refused and the reason holds no `robolease acquire` (D4 "carries no `robolease acquire` words"; 014's D16 "only when `status` shows an emulator slot")"""
        for phone in (None, OTHER_OWNER, OWNER):
            with self.subTest(phone=phone):
                self.given_status_answer(*phone_only_slots(phone=phone))

                reason = self.denial_reason(self.guard_command(EMULATOR_START_COMMAND))

                self.assertNotIn(ANY_ACQUIRE, reason)

    def test_names_acquire_kind_android_emulator__on_a_pool_with_an_emulator_slot(self):
        """row 13: U2's machine, nothing held: `emulator -avd Example_AVD_1` is refused with `robolease acquire --kind android-emulator` in the reason, as at the base (D4 "On a pool whose `status` shows an emulator slot … its words are as at the base")"""
        self.given_machine()

        reason = self.denial_reason(self.guard_command(EMULATOR_START_COMMAND))

        self.assertIn(EMULATOR_ACQUIRE, reason)

    def test_names_acquire_kind_android_emulator__when_status_cannot_be_read(self):
        """row 13: `status` exiting 5: `emulator -avd Example_AVD_1` is refused with `robolease acquire --kind android-emulator` in the reason, as at the base (D4 "and when `status` cannot be read, its words are as at the base"; `NOTHING_HELD.emulator_slot` is true)"""
        self.given_robolease_answering("", exit_code=5, stderr="robolease: the store is malformed\n")

        reason = self.denial_reason(self.guard_command(EMULATOR_START_COMMAND))

        self.assertIn(EMULATOR_ACQUIRE, reason)


if __name__ == "__main__":
    unittest.main()
