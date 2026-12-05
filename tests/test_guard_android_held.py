"""The guard on `adb` aimed at a held emulator (robolease-011 A5, D12; U2 rules G1, G2, G9, G10): on
a machine whose `status` shows an `android-emulator` slot, `adb` runs when it is written
`adb -P <port> -s <serial> <subcommand> …`, the two options before the subcommand in either order,
each once, naming one held emulator's server port and serial. A held emulator is a slot `status`
shows with `kind` `android-emulator`, this session as `owner`, state `leased`, a `serial`
`emulator-<5600..5682, even>` and an `adb_server_port` in the row's form (a whole number from 1024
to 65535, not 5037, not from 5554 to 5683). A `starting` slot is not held. `ANDROID_SERIAL` and
`ANDROID_ADB_SERVER_PORT` written before the command count for nothing.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`
with the G table's machine (`g_table_slots`): this session holds `emulator-5600` behind 5701 (slot
11), another holds `emulator-5602` behind 5702 (slot 12), slot 1's simulator is free."""
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, AVD_2, OTHER_OWNER, OWNER, HookTestCase, emulator_status_slot, g_table_slots,
    simulator_status_slot,
)

HELD_GETPROP = "adb -P 5701 -s emulator-5600 shell getprop"


class GTableMachine(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(*g_table_slots())


# MARK: - G1 · the held form runs

class TheHeldForm(GTableMachine):

    def test_allows_shell_getprop__with_port_then_serial_of_the_held_emulator(self):
        """`adb -P 5701 -s emulator-5600 shell getprop` runs — the session reaches its own emulator through its own server (G1; A5 "`adb -P <port> -s <serial> <subcommand> …`")"""
        self.assertAllowed(self.guard_command(HELD_GETPROP))

    def test_allows_shell_getprop__with_serial_then_port_of_the_held_emulator(self):
        """`adb -s emulator-5600 -P 5701 shell getprop` runs — the two options may come in either order (G1 "and with the options in the other order"; A5)"""
        self.assertAllowed(self.guard_command("adb -s emulator-5600 -P 5701 shell getprop"))

    def test_allows_other_subcommands__in_the_held_form(self):
        """`install -r app.apk`, `logcat -d`, `emu avd name` and `devices` after `-P 5701 -s emulator-5600` run — only A5's list is refused even so; a subcommand's own options after it are its own (A5 "Refused even so: …" names none of these; G5's options are adb's, before the subcommand) (assumed Q3)"""
        for subcommand in ("install -r app.apk", "logcat -d", "emu avd name", "devices"):
            with self.subTest(subcommand=subcommand):
                self.assertAllowed(self.guard_command("adb -P 5701 -s emulator-5600 %s" % subcommand))

    def test_allows_the_held_form__in_every_segment_of_a_compound_command(self):
        """`cd app && adb -P 5701 -s emulator-5600 install -r app.apk` and `adb -P 5701 -s emulator-5600 logcat -d | grep Example` run — each segment is judged, and each is allowed (A5; D14 "every existing rule … unchanged": every segment is judged)"""
        for command in ("cd app && adb -P 5701 -s emulator-5600 install -r app.apk",
                        "adb -P 5701 -s emulator-5600 logcat -d | grep Example"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_the_held_form__of_the_second_emulator_when_the_session_holds_two(self):
        """holding `emulator-5600` on 5701 and `emulator-5602` on 5702, `adb -P 5702 -s emulator-5602 shell getprop` runs — the held emulators are a set (A5 "naming one held emulator's server port and serial")"""
        self.given_status_answer(emulator_status_slot(ANDROID_SLOT, AVD_1, "emulator-5600", 5701, owner=OWNER),
                                 emulator_status_slot(12, AVD_2, "emulator-5602", 5702, owner=OWNER))

        self.assertAllowed(self.guard_command("adb -P 5702 -s emulator-5602 shell getprop"))


# MARK: - G2 · another session's emulator, or a port and serial of two emulators

class NotTheHeldPair(GTableMachine):

    def test_denies_shell_getprop__aimed_at_another_sessions_emulator_and_server(self):
        """`adb -P 5702 -s emulator-5602 shell getprop` is refused — that emulator is another session's (G2)"""
        self.denial_reason(self.guard_command("adb -P 5702 -s emulator-5602 shell getprop"))

    def test_denies_shell_getprop__with_the_held_port_and_another_serial(self):
        """`adb -P 5701 -s emulator-5602 shell getprop` is refused — the serial is another session's (G2)"""
        self.denial_reason(self.guard_command("adb -P 5701 -s emulator-5602 shell getprop"))

    def test_denies_shell_getprop__with_another_port_and_the_held_serial(self):
        """`adb -P 5702 -s emulator-5600 shell getprop` is refused — the server is another session's (G2)"""
        self.denial_reason(self.guard_command("adb -P 5702 -s emulator-5600 shell getprop"))

    def test_denies_a_port_and_serial_of_two_different_held_emulators(self):
        """holding both `emulator-5600` on 5701 and `emulator-5602` on 5702, `adb -P 5701 -s emulator-5602 shell getprop` is refused — port and serial must be one held emulator's (A5 "naming one held emulator's server port and serial")"""
        self.given_status_answer(emulator_status_slot(ANDROID_SLOT, AVD_1, "emulator-5600", 5701, owner=OWNER),
                                 emulator_status_slot(12, AVD_2, "emulator-5602", 5702, owner=OWNER))

        self.denial_reason(self.guard_command("adb -P 5701 -s emulator-5602 shell getprop"))


# MARK: - G9, D12 · what `status` must show for an emulator to be held

class WhatIsHeld(HookTestCase):

    def given_own_emulator(self, serial, port, state="leased", kind=None, owner=OWNER):
        """`status` shows slot 1's simulator free and slot 11 with `serial` and `port`, leased to
        `owner` in `state`; with `kind`, the slot's `kind` is that instead."""
        mine = emulator_status_slot(ANDROID_SLOT, AVD_1, serial, port, owner=owner, state=state)
        if kind is not None:
            mine["kind"] = kind
        self.given_status_answer(simulator_status_slot(1, 1), mine,
                                 emulator_status_slot(12, AVD_2, "emulator-5602", 5702, owner=OTHER_OWNER))

    def test_denies_the_held_form__when_the_sessions_slot_is_starting(self):
        """slot 11 `starting` for this session, with `emulator-5600` and 5701 shown: `adb -P 5701 -s emulator-5600 shell getprop` is refused — a starting emulator is not usable yet (G9; D12 "A `starting` slot is not held")"""
        self.given_own_emulator("emulator-5600", 5701, state="starting")

        self.denial_reason(self.guard_command(HELD_GETPROP))

    def test_allows_the_held_form__at_the_edges_of_the_serial_and_port_forms(self):
        """`emulator-5682` (the last console port) behind 5701, and `emulator-5600` behind 1024, 5684 and 65535, each held and named, run — each is in its form (D12 "`emulator-<5600..5682, even>`, `adb_server_port` an integer in the row's form"; the row's form: 1024 to 65535, not 5037, not 5554 to 5683, `AGENTS.md`)"""
        for serial, port in (("emulator-5682", 5701), ("emulator-5600", 1024), ("emulator-5600", 5684),
                             ("emulator-5600", 65535)):
            with self.subTest(serial=serial, port=port):
                self.given_own_emulator(serial, port)

                self.assertAllowed(self.guard_command("adb -P %d -s %s shell getprop" % (port, serial)))

    def test_denies_the_held_form__when_the_serial_is_outside_its_form(self):
        """`status` showing the session's slot as `emulator-5601` (odd), `emulator-5598` or `emulator-5684` (outside 5600 to 5682), each named with its port 5701, is refused — a serial outside its form is not a held emulator (D12 "`serial` matching `emulator-<5600..5682, even>`")"""
        for serial in ("emulator-5601", "emulator-5598", "emulator-5684"):
            with self.subTest(serial=serial):
                self.given_own_emulator(serial, 5701)

                self.denial_reason(self.guard_command("adb -P 5701 -s %s shell getprop" % serial))

    def test_denies_the_held_form__when_the_port_is_outside_the_rows_form(self):
        """`status` showing the session's slot behind 5037 (the default server), 5554 or 5683 (adb's scan range), 1023 or 65536, each named with `emulator-5600`, is refused — a port outside the row's form is not a held emulator's (D12 "`adb_server_port` an integer in the row's form"; Language "never 5037, the default server")"""
        for port in (5037, 5554, 5683, 1023, 65536):
            with self.subTest(port=port):
                self.given_own_emulator("emulator-5600", port)

                self.denial_reason(self.guard_command("adb -P %d -s emulator-5600 shell getprop" % port))

    def test_denies_the_held_form__when_the_port_is_shown_as_text(self):
        """`status` showing the session's port as the text `"5701"` makes G1's command refused — the port must be an integer (D12 "`adb_server_port` an integer")"""
        self.given_own_emulator("emulator-5600", "5701")

        self.denial_reason(self.guard_command(HELD_GETPROP))

    def test_denies_the_held_form__when_the_slot_is_not_of_the_android_kind(self):
        """slot 11 shown leased to this session with `emulator-5600` and 5701 but `kind` `ios-simulator` makes G1's command refused — only an `android-emulator` slot holds an emulator (D12 "`kind` `android-emulator`")"""
        self.given_own_emulator("emulator-5600", 5701, kind="ios-simulator")

        self.denial_reason(self.guard_command(HELD_GETPROP))

    def test_denies_the_held_form__when_the_payload_has_no_session_id(self):
        """with no `session_id` in the payload, G1's command is refused though slot 11 is leased to `session-abc` — the guard cannot say whose lease it is (D12 "this owner"; the base's rule for a simulator, `test_guard_unreadable_status` row 31c)"""
        self.given_own_emulator("emulator-5600", 5701)

        self.denial_reason(self.guard_command(HELD_GETPROP, owner=None))


# MARK: - G10 · the Android variables count for nothing

class VariablesCountForNothing(GTableMachine):

    def test_allows_the_held_form__after_assignments_of_the_held_serial_and_port(self):
        """`ANDROID_SERIAL=emulator-5600 ANDROID_ADB_SERVER_PORT=5701 adb -P 5701 -s emulator-5600 shell getprop` runs — the assignments change nothing (G10 "The same assignments before G1's command change nothing: it is allowed")"""
        self.assertAllowed(self.guard_command(
            "ANDROID_SERIAL=emulator-5600 ANDROID_ADB_SERVER_PORT=5701 " + HELD_GETPROP))

    def test_allows_the_held_form__after_assignments_naming_another_sessions_emulator(self):
        """`ANDROID_SERIAL=emulator-5602 ANDROID_ADB_SERVER_PORT=5702 adb -P 5701 -s emulator-5600 shell getprop` runs — the guard reads no variables, and `-P` and `-s` are what adb uses (A5 "`ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT` written before the command do not count")"""
        self.assertAllowed(self.guard_command(
            "ANDROID_SERIAL=emulator-5602 ANDROID_ADB_SERVER_PORT=5702 " + HELD_GETPROP))

    def test_denies_adb_shell__with_the_held_serial_and_port_given_only_as_assignments(self):
        """`ANDROID_SERIAL=emulator-5600 ANDROID_ADB_SERVER_PORT=5701 adb shell getprop` is refused — the guard reads no variables (G10; A5)"""
        self.denial_reason(self.guard_command(
            "ANDROID_SERIAL=emulator-5600 ANDROID_ADB_SERVER_PORT=5701 adb shell getprop"))


if __name__ == "__main__":
    unittest.main()
