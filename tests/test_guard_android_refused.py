"""The guard's refusals of `adb`, `emulator` and `avdmanager`, and what their reasons carry
(robolease-011 A4, A5, D2, D13; U2 rules G2 to G5, G7, G8, G10): every `adb` form other than the
held form is refused, a bare `adb devices` included; the held form is refused even so for
`kill-server`, `start-server`, `reconnect`, `connect`, `disconnect`, `pair`, `emu kill`, `reboot` and
`shell reboot`; `emulator` other than `-list-avds`, `-version` and `-help`, and `avdmanager create`,
`delete` and `move`, are refused for every session. A reason names each held emulator as
`adb -P <port> -s <serial>`, or, holding none, `robolease acquire --kind android-emulator --owner
<id>` and that a sandboxed shell cannot start one; nothing is leased. Only a serial, a port and an
owner in their forms reach a reason.

The words of each reason are the implementer's. The tests assert the contract's required fragments
only: the `adb -P <port> -s <serial>` text, the `acquire` line, the word `sandbox` (assumed Q5), the
words `lease` and `life` for G4 (assumed Q6), and `write`, `-P` and `-s` for G10 (assumed Q7).

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers every verb with
the G table's `status --json` (`g_table_slots`): this session holds `emulator-5600` behind 5701 (slot
11), another holds `emulator-5602` behind 5702 (slot 12), slot 1's simulator is free."""
import re
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, OWNER, THIRD_OWNER, HookTestCase, emulator_status_slot, g_table_slots, simulator_status_slot,
)

HELD_TEXT = "adb -P 5701 -s emulator-5600"
ACQUIRE_LINE = "robolease acquire --kind android-emulator --owner %s"
SANDBOX_WORD = re.compile(r"(?i)sandbox")
# G2 and G3's commands: not the held form, or another session's emulator.
NOT_THE_HELD_FORM = (
    "adb -P 5702 -s emulator-5602 shell getprop",
    "adb -P 5701 -s emulator-5602 shell getprop",
    "adb -P 5702 -s emulator-5600 shell getprop",
    "adb shell getprop",
    "adb -s emulator-5600 shell getprop",
    "adb -P 5701 shell getprop",
    "adb devices",
)
# G4's subcommands, each after the held options.
ENDS_THE_LEASES_EMULATOR = ("kill-server", "start-server", "reconnect", "connect localhost:5555", "disconnect",
                            "pair localhost:37000 123456", "emu kill", "reboot", "shell reboot", "shell reboot -p")
# G7's commands, and A5's "every other `emulator` command".
EVERY_SESSION_REFUSED = ("emulator -avd Example_AVD_1", "emulator @Example_AVD_1", "emulator -accel-check",
                         "avdmanager create avd -n Example_AVD_3 -k system-image",
                         "avdmanager delete avd -n Example_AVD_1",
                         "avdmanager move avd -n Example_AVD_1 -r Example_AVD_4")


class GTableMachine(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(*g_table_slots())


# MARK: - G2, G3 · not the held form

class NotTheHeldForm(GTableMachine):

    def test_denies_each_command__that_is_not_the_held_form_of_the_held_emulator(self):
        """another session's port or serial, no `-P`, no `-s`, neither, and a bare `adb devices` are refused — only the held form reaches an emulator, and a bare `adb` starts the default server (G2, G3; A5 "Every other `adb` form is refused, a bare `adb devices` included")"""
        for command in NOT_THE_HELD_FORM:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_devices__on_the_held_server_with_no_serial(self):
        """`adb -P 5701 devices` is refused — it is not written with `-s` (A5 "Every other `adb` form is refused")"""
        self.denial_reason(self.guard_command("adb -P 5701 devices"))

    def test_denies_the_held_options__with_no_subcommand(self):
        """`adb -P 5701 -s emulator-5600` alone is refused — the held form has a subcommand (A5 "written `adb -P <port> -s <serial> <subcommand> …`"; "Every other `adb` form is refused") (assumed Q4)"""
        self.denial_reason(self.guard_command(HELD_TEXT))

    def test_denies_a_compound_command__when_one_segment_is_a_bare_adb(self):
        """`adb -P 5701 -s emulator-5600 shell getprop && adb devices` is refused — every segment is judged (A5; D14 "every existing rule … unchanged")"""
        self.denial_reason(self.guard_command("adb -P 5701 -s emulator-5600 shell getprop && adb devices"))

    def test_names_the_held_emulator_as_adb_P_and_s__in_each_refusal(self):
        """each G2 and G3 refusal's reason carries `adb -P 5701 -s emulator-5600` — the agent learns how to reach its own emulator (G2, G3 "the reason gives `adb -P 5701 -s emulator-5600`"; D13 "each emulator as `adb -P <port> -s <serial>`")"""
        for command in NOT_THE_HELD_FORM:
            with self.subTest(command=command):
                reason = self.denial_reason(self.guard_command(command))

                self.assertIn(HELD_TEXT, reason)

    def test_names_no_other_sessions_serial__when_its_emulator_is_refused(self):
        """`adb -P 5702 -s emulator-5602 shell getprop` is refused and the printed object holds no `emulator-5602` — the reason names what is held, never the command's words (D13 "the reason names what is held"; the base's rule, `test_guard_devicectl_reason` row 40)"""
        result = self.guard_command("adb -P 5702 -s emulator-5602 shell getprop")

        self.denial_reason(result)
        self.assertNotIn("emulator-5602", result.stdout)

    def test_names_each_held_emulator__when_the_session_holds_two(self):
        """holding `emulator-5600` on 5701 and `emulator-5604` on 5703, `adb devices` is refused and the reason carries `adb -P 5701 -s emulator-5600` and `adb -P 5703 -s emulator-5604` (D13 "each emulator as `adb -P <port> -s <serial>`")"""
        self.given_status_answer(emulator_status_slot(ANDROID_SLOT, AVD_1, "emulator-5600", 5701, owner=OWNER),
                                 emulator_status_slot(13, "Example_AVD_3", "emulator-5604", 5703, owner=OWNER))

        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertEqual([], [text for text in (HELD_TEXT, "adb -P 5703 -s emulator-5604") if text not in reason],
                         reason)

    def test_names_no_slot_text_outside_its_form__beside_the_held_emulator(self):
        """`status` also showing this session a slot whose serial is `emulator-quokka` behind 5703: `adb devices` is refused, the reason carries `adb -P 5701 -s emulator-5600` and the printed object no `quokka` (D13 "Only a serial, a port and an owner in their forms reach a reason")"""
        self.given_status_answer(emulator_status_slot(ANDROID_SLOT, AVD_1, "emulator-5600", 5701, owner=OWNER),
                                 emulator_status_slot(13, "Example_AVD_3", "emulator-quokka", 5703, owner=OWNER))

        result = self.guard_command("adb devices")

        self.assertIn(HELD_TEXT, self.denial_reason(result))
        self.assertNotIn("quokka", result.stdout.lower())


# MARK: - G4 · refused even so: what ends or re-points what the lease owns

class EndsTheLeasesEmulator(GTableMachine):

    def test_denies_each_subcommand_that_ends_or_repoints_the_emulator__in_the_held_form(self):
        """`kill-server`, `start-server`, `reconnect`, `connect …`, `disconnect`, `pair …`, `emu kill`, `reboot`, `shell reboot` and `shell reboot -p` after `-P 5701 -s emulator-5600` are refused — they end or re-point what the lease owns (G4; A5 "Refused even so")"""
        for subcommand in ENDS_THE_LEASES_EMULATOR:
            with self.subTest(subcommand=subcommand):
                self.denial_reason(self.guard_command("%s %s" % (HELD_TEXT, subcommand)))

    def test_says_the_lease_owns_the_emulators_life__in_each_refusal(self):
        """each G4 refusal's reason holds the words `lease` and `life` — the agent learns why its own emulator's server and power are not its to touch (G4 "the reason says the lease owns the emulator's life") (assumed Q6)"""
        for subcommand in ENDS_THE_LEASES_EMULATOR:
            with self.subTest(subcommand=subcommand):
                reason = self.denial_reason(self.guard_command("%s %s" % (HELD_TEXT, subcommand)))

                self.assertEqual((True, True), (re.search(r"(?i)\blease\b", reason) is not None,
                                                re.search(r"(?i)\blife\b", reason) is not None), reason)


# MARK: - G5 · options other than one `-P` and one `-s`

class OtherOptions(GTableMachine):

    def test_denies_the_held_form__with_any_other_option_before_the_subcommand(self):
        """`-H localhost`, `-L tcp:localhost:5701`, `-d`, `-e`, `-a` and `-t 1` beside `-P 5701 -s emulator-5600` are refused — each picks a server or a device another way (G5)"""
        for command in ("adb -H localhost -P 5701 -s emulator-5600 shell getprop",
                        "adb -P 5701 -L tcp:localhost:5701 -s emulator-5600 shell getprop",
                        "adb -d -P 5701 -s emulator-5600 shell getprop",
                        "adb -P 5701 -s emulator-5600 -e shell getprop",
                        "adb -a -P 5701 -s emulator-5600 shell getprop",
                        "adb -P 5701 -s emulator-5600 -t 1 shell getprop"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_the_held_form__with_a_repeated_port_or_serial(self):
        """`-P 5701 -P 5701 -s emulator-5600` and `-P 5701 -s emulator-5600 -s emulator-5600` are refused — each option once (G5; A5 "each once")"""
        for command in ("adb -P 5701 -P 5701 -s emulator-5600 shell getprop",
                        "adb -P 5701 -s emulator-5600 -s emulator-5600 shell getprop"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_the_held_port_and_serial__joined_to_their_options(self):
        """`adb -P5701 -s emulator-5600 shell getprop` and `adb -P 5701 -semulator-5600 shell getprop` are refused — only the spelling the guard reads is the held form (G5 "`-P5701` and `-semulator-5600` joined")"""
        for command in ("adb -P5701 -s emulator-5600 shell getprop", "adb -P 5701 -semulator-5600 shell getprop"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


# MARK: - G7 · starting an emulator and changing the AVDs are no session's

class NoSessions(HookTestCase):

    def test_denies_each_emulator_start_and_avd_change__when_the_session_holds_an_emulator(self):
        """`emulator -avd X`, `emulator @X`, `emulator -accel-check`, `avdmanager create`, `delete` and `move avd` are refused holding `emulator-5600` — starting one is RoboLease's, the AVDs the maintainer's (G7; A5 "as is every other `emulator` command")"""
        self.given_status_answer(*g_table_slots())
        for command in EVERY_SESSION_REFUSED:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_each_emulator_start_and_avd_change__when_the_session_holds_nothing(self):
        """the same commands are refused holding nothing (G7 "Refused for every session on that machine")"""
        self.given_status_answer(*g_table_slots(mine=None))
        for command in EVERY_SESSION_REFUSED:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


# MARK: - G8 · holding no emulator

class HoldingNoEmulator(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(*g_table_slots(mine=THIRD_OWNER))

    def test_denies_each_g2_and_g3_command__when_the_session_holds_no_emulator(self):
        """with slot 11 another session's, G1's command and each G2 and G3 command are refused (G8)"""
        for command in ("adb -P 5701 -s emulator-5600 shell getprop",) + NOT_THE_HELD_FORM:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_leases_nothing__when_adb_is_refused_for_holding_no_emulator(self):
        """`adb devices` and `adb shell getprop` are refused and the guard runs no `acquire`, though slot 1's simulator is free — a start takes longer than the guard may wait, and the first-need lease stays simulator-only (G8 "nothing is leased"; A4; D2)"""
        for command in ("adb devices", "adb shell getprop"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

        self.assertEqual([], self.acquire_calls())

    def test_names_the_acquire_line_for_an_emulator__when_the_session_holds_no_emulator(self):
        """`adb devices` is refused with `robolease acquire --kind android-emulator --owner session-abc` in the reason (G8; A4 "the reason names `robolease acquire --kind android-emulator --owner <id>`"; D13)"""
        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertIn(ACQUIRE_LINE % OWNER, reason)

    def test_says_a_sandboxed_shell_cannot_start_one__when_the_session_holds_no_emulator(self):
        """`adb devices` is refused with the word `sandbox` in the reason (G8; A4 "and says a sandboxed shell cannot start one"; D13) (assumed Q5)"""
        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertRegex(reason, SANDBOX_WORD)

    def test_names_no_other_sessions_emulator__when_the_session_holds_no_emulator(self):
        """`adb -P 5701 -s emulator-5600 shell getprop` is refused, and the printed object holds neither `emulator-5600` nor `emulator-5602` — neither is this session's (D13 "names what is held")"""
        result = self.guard_command("adb -P 5701 -s emulator-5600 shell getprop")

        self.denial_reason(result)
        self.assertEqual([], [serial for serial in ("emulator-5600", "emulator-5602") if serial in result.stdout],
                         result.stdout)

    def test_names_the_acquire_line_for_an_emulator__when_the_session_holds_only_a_simulator(self):
        """holding slot 1's simulator and no emulator, `adb devices` is refused with `robolease acquire --kind android-emulator --owner session-abc` in the reason (D13 "holding none, the `acquire --kind android-emulator --owner <id>` line": none is no emulator) (assumed Q8)"""
        self.given_status_answer(simulator_status_slot(1, 1, owner=OWNER),
                                 emulator_status_slot(ANDROID_SLOT, AVD_1, "emulator-5600", 5701, owner=THIRD_OWNER))

        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertIn(ACQUIRE_LINE % OWNER, reason)

    def test_names_no_owner_outside_its_form__in_the_refusal(self):
        """with the payload's `session_id` `session abc`, `adb devices` is refused and the printed object holds no `session abc` — only an owner in its form reaches a reason (D13 "Only a serial, a port and an owner in their forms reach a reason")"""
        result = self.guard_command("adb devices", owner="session abc")

        self.denial_reason(result)
        self.assertNotIn("session abc", result.stdout)


# MARK: - G9 · the session's own slot is starting

class OwnSlotStarting(HookTestCase):

    def test_offers_no_held_form__when_the_sessions_only_emulator_is_starting(self):
        """slot 11 `starting` for this session: `adb devices` is refused and the reason does not carry `adb -P 5701 -s emulator-5600` — that emulator is not held yet (G9; D12 "A `starting` slot is not held"; D13 "names what is held")"""
        self.given_status_answer(*g_table_slots(mine_state="starting"))

        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertNotIn(HELD_TEXT, reason)


# MARK: - G10 · the variables do not count, and the reason says so

class AssignmentsOnly(GTableMachine):

    COMMAND = "ANDROID_SERIAL=emulator-5600 ANDROID_ADB_SERVER_PORT=5701 adb shell getprop"

    def test_says_to_write_the_port_and_serial_options__when_they_are_given_as_assignments(self):
        """the G10 command's reason holds the word `write`, `-P` and `-s` — the agent learns the guard reads options, not variables (G10 "the reason says to write `-P` and `-s`") (assumed Q7)"""
        reason = self.denial_reason(self.guard_command(self.COMMAND))

        self.assertEqual((True, True, True), (re.search(r"(?i)\bwrite\b", reason) is not None,
                                              "-P" in reason, "-s" in reason), reason)


if __name__ == "__main__":
    unittest.main()
