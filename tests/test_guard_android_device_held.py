"""The guard on `adb` aimed at a held phone (robolease-014 D2, D16; U2 checks 1 and 4): what the
session holds gains each `android-device` slot `status` shows leased to it as a (port, serial)
pair, the port the integer 5037 and the serial 1 to 64 of `A-Z a-z 0-9`. The held form and how a
command is found are the base's: a session reaches a held phone as
`adb -P 5037 -s <serial> <subcommand>`, the two options in either order, behind `env` or `time`.
A shown phone slot outside those forms, of another kind, or with no session named, is not held.
A held phone is held only as that pair: its serial is no simulator the session holds.

This module also holds what the other `test_guard_android_device_*` suites share: the
`status --json` entry of a phone slot and U2's machine.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`
with U2's machine (`u2_slots`): slot 1's simulator free; slot 11 the emulator `emulator-5600` behind
5701; slot 30 the phone `EXAMPLE0SERIAL1`; each leased as the class says. Fixture serials are
invented letters and digits."""
import unittest

from tests.android_device_pool import (
    DEFAULT_SERVER_PORT, PHONE_KIND, PHONE_NAME, PHONE_SERIAL, PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_SERIAL,
    SECOND_PHONE_SLOT,
)
from tests.lease_harness import (
    ADB_SERVER_PORT, ANDROID_KIND, ANDROID_SLOT, AUTO_VARIABLE, AVD_1, OWNER, SERIAL, SIM_SLOT,
    HookTestCase, emulator_status_slot, simulator_status_slot,
)

PHONE_HELD_GETPROP = "adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop"
EMULATOR_HELD_GETPROP = "adb -P 5701 -s emulator-5600 shell getprop"
# U2 check 1's lines, each in the held form of slot 30's phone.
CHECK_1_LINES = (
    "adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop",
    "adb -s EXAMPLE0SERIAL1 -P 5037 install app.apk",
    "adb -P 5037 -s EXAMPLE0SERIAL1 reboot",
    "env adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop",
    "time adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop",
)
# D2's form at its edges: 64 characters, and one past.
SERIAL_OF_64 = "EXAMPLE0" * 8
SERIAL_OF_65 = SERIAL_OF_64 + "X"
# A serial may begin with the letters of a tool's name (Invariants and hotspots, `ANDROID_TOOL_NAME`).
SERIAL_STARTING_ADB = "ADB0EXAMPLE0SERIAL"


def phone_status_slot(slot=PHONE_SLOT, name=PHONE_NAME, serial=PHONE_SERIAL, owner=None, state="leased",
                      adb_server_port=DEFAULT_SERVER_PORT, kind=PHONE_KIND):
    """A `status --json` entry for an `android-device` slot, as D11 and "Formats" give it: `device_id`
    the row's serial, `model`, `runtime` and `booted` null. `owner` None is a free slot, shown with
    no `serial` and no `adb_server_port` (D11 "set only while the slot is leased"); with an owner it
    is in `state` and shows `serial` and `adb_server_port` as given."""
    entry = {"slot": slot, "kind": kind, "name": name, "model": None, "runtime": None, "state": "free",
             "reason": None, "device_id": serial, "booted": None, "owner": None, "folder": None, "evidence": None,
             "note": None, "reserved_at": None, "serial": None, "adb_server_port": None}
    if owner is not None:
        entry.update(state=state, owner=owner, serial=serial, adb_server_port=adb_server_port)
    return entry


def second_phone_status_slot(owner=None, serial=SECOND_PHONE_SERIAL):
    """Slot 31's phone, `Example Phone 2`, leased to `owner` (None: free)."""
    return phone_status_slot(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, serial, owner=owner)


def u2_slots(phone=None, emulator=None):
    """U2's machine: slot 1's simulator free; slot 11, `Example_AVD_1` as `emulator-5600` behind 5701,
    leased to `emulator`; slot 30, `Example Phone` as `EXAMPLE0SERIAL1`, leased to `phone` (None: free)."""
    return (simulator_status_slot(SIM_SLOT, 1),
            emulator_status_slot(ANDROID_SLOT, AVD_1, SERIAL, ADB_SERVER_PORT, owner=emulator),
            phone_status_slot(owner=phone))


def phone_only_slots(phone=None):
    """A machine with no emulator slot: slot 1's simulator free and slot 30's phone leased to `phone`."""
    return simulator_status_slot(SIM_SLOT, 1), phone_status_slot(owner=phone)


class U2Machine(HookTestCase):

    def given_machine(self, *extra, phone=None, emulator=None):
        """`status` shows U2's machine, slot 30 leased to `phone` and slot 11 to `emulator`, and `extra`."""
        self.given_status_answer(*(u2_slots(phone=phone, emulator=emulator) + extra))


# MARK: - R2 · check 1 · the held form reaches the held phone

class TheHeldForm(U2Machine):

    def setUp(self):
        super().setUp()
        self.given_machine(phone=OWNER)

    def test_allows_shell_getprop__with_port_5037_then_the_held_phones_serial(self):
        """`adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` runs — the session reaches its own phone on the default server (U2 check 1; D16 "a session reaches a held phone as `adb -P 5037 -s <serial> <subcommand>`")"""
        self.assertAllowed(self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop"))

    def test_allows_install__with_the_serial_before_the_port(self):
        """`adb -s EXAMPLE0SERIAL1 -P 5037 install app.apk` runs — the two options may come in either order, as at the base (U2 check 1; D16 "The held form and how a command is found are the base's, unchanged")"""
        self.assertAllowed(self.guard_command("adb -s EXAMPLE0SERIAL1 -P 5037 install app.apk"))

    def test_allows_reboot_with_no_further_word__in_the_held_form(self):
        """`adb -P 5037 -s EXAMPLE0SERIAL1 reboot` runs — a holder may reboot its phone, which comes back by itself (U2 check 1; D16 "`reboot` with no further word is allowed, the device coming back by itself")"""
        self.assertAllowed(self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL1 reboot"))

    def test_allows_the_held_form__behind_env(self):
        """`env adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` runs — `env` with no option is a wrapper the base reads through (U2 check 1 "the first behind `env`"; D16)"""
        self.assertAllowed(self.guard_command("env adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop"))

    def test_allows_the_held_form__behind_time(self):
        """`time adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` runs (U2 check 1 "and behind `time`"; D16)"""
        self.assertAllowed(self.guard_command("time adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop"))


class TwoHeldPairs(U2Machine):

    def test_allows_each_held_form__when_the_session_holds_the_phone_and_the_emulator(self):
        """holding slot 30's phone and slot 11's emulator, `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` and `adb -P 5701 -s emulator-5600 shell getprop` each run — the held pairs are a set of both Android kinds (D16 "What the session holds gains each leased `android-device` slot as a (port, serial) pair")"""
        self.given_machine(phone=OWNER, emulator=OWNER)
        for command in (PHONE_HELD_GETPROP, EMULATOR_HELD_GETPROP):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_the_second_phones_held_form__when_the_session_holds_two_phones(self):
        """holding slots 30 and 31, `adb -P 5037 -s EXAMPLE0SERIAL2 shell getprop` runs (D16 "each leased `android-device` slot")"""
        self.given_machine(second_phone_status_slot(owner=OWNER), phone=OWNER)

        self.assertAllowed(self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL2 shell getprop"))


# MARK: - R1 · check 4 · what `status` must show for a phone to be held

class WhatIsHeld(U2Machine):

    def given_own_phone(self, serial=PHONE_SERIAL, port=DEFAULT_SERVER_PORT, kind=PHONE_KIND):
        """`status` shows U2's machine with slot 30 leased to this session, showing `serial`, `port`
        and `kind`."""
        self.given_status_answer(simulator_status_slot(SIM_SLOT, 1),
                                 emulator_status_slot(ANDROID_SLOT, AVD_1, SERIAL, ADB_SERVER_PORT),
                                 phone_status_slot(serial=serial, owner=OWNER, adb_server_port=port, kind=kind))

    def test_allows_the_held_form__for_a_serial_of_64_characters(self):
        """slot 30 showing a 64-character serial of letters and digits: `adb -P 5037 -s <it> shell getprop` runs — the longest serial in D2's form (D16 "the serial in D2's form"; D2 "`serial` is 1 to 64 characters of `[A-Za-z0-9]`")"""
        self.given_own_phone(serial=SERIAL_OF_64)

        self.assertAllowed(self.guard_command("adb -P 5037 -s %s shell getprop" % SERIAL_OF_64))

    def test_allows_the_held_form__for_a_serial_that_begins_with_adb(self):
        """slot 30 showing `ADB0EXAMPLE0SERIAL`: `adb -P 5037 -s ADB0EXAMPLE0SERIAL shell getprop` runs — a serial in D2's form may begin with a tool's letters (D16 "the serial in D2's form"; D2; Invariants and hotspots "a serial is letters and digits, so one may start `adb`")"""
        self.given_own_phone(serial=SERIAL_STARTING_ADB)

        self.assertAllowed(self.guard_command("adb -P 5037 -s %s shell getprop" % SERIAL_STARTING_ADB))

    def test_denies_the_form_status_shows__when_the_phones_port_is_not_5037(self):
        """slot 30 showing `adb_server_port` 5701 or 5038: `adb -P <that port> -s EXAMPLE0SERIAL1 shell getprop` is refused — that slot is not held (U2 check 4 "A leased slot 30 whose `adb_server_port` is not 5037 … is not held"; D16 "the port 5037 exactly")"""
        for port in (5701, 5038):
            with self.subTest(port=port):
                self.given_own_phone(port=port)

                self.denial_reason(self.guard_command("adb -P %d -s EXAMPLE0SERIAL1 shell getprop" % port))

    def test_denies_the_form_with_5037__when_the_phones_port_is_shown_as_5701(self):
        """slot 30 showing `adb_server_port` 5701: `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` is refused too — the guard does not mend a port it was shown (U2 check 4; D16 "the port 5037 exactly") Declared guard: the guard mending a shown port to 5037; no compiling edit of the tip reddens it alone."""
        self.given_own_phone(port=5701)

        self.denial_reason(self.guard_command(PHONE_HELD_GETPROP))

    def test_denies_the_held_form__when_the_port_is_shown_as_text(self):
        """slot 30 showing `adb_server_port` as the text `"5037"`: `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` is refused (D16 "the port 5037 exactly"; the base's rule that a held port is an integer)"""
        self.given_own_phone(port="5037")

        self.denial_reason(self.guard_command(PHONE_HELD_GETPROP))

    def test_denies_the_held_form__when_the_serial_holds_a_dash(self):
        """slot 30 showing `EXAMPLE-SERIAL1`: `adb -P 5037 -s EXAMPLE-SERIAL1 shell getprop` is refused (U2 check 4 "or whose `serial` holds `-`, is not held"; D2's form leaves out `-`)"""
        self.given_own_phone(serial="EXAMPLE-SERIAL1")

        self.denial_reason(self.guard_command("adb -P 5037 -s EXAMPLE-SERIAL1 shell getprop"))

    def test_denies_the_held_form__when_the_serial_is_outside_its_form(self):
        """slot 30 showing a 65-character serial, `10.0.0.2:5555` (a wireless serial) or `EXAMPLE_SERIAL1`: each named in the held form is refused (D16 "the serial in D2's form"; D2 "1 to 64 characters of `[A-Za-z0-9]`", "The form leaves out `:` `.` `-` and `_`")"""
        for serial in (SERIAL_OF_65, "10.0.0.2:5555", "EXAMPLE_SERIAL1"):
            with self.subTest(serial=serial):
                self.given_own_phone(serial=serial)

                self.denial_reason(self.guard_command("adb -P 5037 -s %s shell getprop" % serial))

    def test_denies_the_phone_pair__when_the_slot_is_shown_as_an_emulators_kind(self):
        """slot 30 shown as `android-emulator`, leased to this session with `EXAMPLE0SERIAL1` and 5037: `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` is refused — only an `android-device` slot holds a phone, and an emulator's pair never has 5037 (D16 "each leased `android-device` slot as a (port, serial) pair … For a pair that is an emulator every decision is the base's")"""
        self.given_own_phone(kind=ANDROID_KIND)

        self.denial_reason(self.guard_command(PHONE_HELD_GETPROP))

    def test_denies_the_held_form__when_the_payload_has_no_session_id(self):
        """with no `session_id` in the payload, `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` is refused though slot 30 is leased to `session-abc` — the guard cannot say whose lease it is (D16 "The held form … the base's, unchanged"; the base's rule for an emulator, `test_guard_android_held`) Declared guard: phone pairs gathered before the owner is known."""
        self.given_own_phone()

        self.denial_reason(self.guard_command(PHONE_HELD_GETPROP, owner=None))

    def test_denies_the_held_form__with_the_serial_in_another_letter_case(self):
        """holding `EXAMPLE0SERIAL1`, `adb -P 5037 -s example0serial1 shell getprop` is refused — a serial is compared exactly (D2 "compared exactly, letter case included") (assumed Q1)"""
        self.given_own_phone()

        self.denial_reason(self.guard_command("adb -P 5037 -s example0serial1 shell getprop"))


# MARK: - R7 · a held phone is no simulator

class NotASimulator(U2Machine):

    def test_denies_simctl_aimed_at_the_phones_serial__when_the_session_holds_only_the_phone(self):
        """holding only slot 30's phone, with leasing at first need off, `xcrun simctl boot EXAMPLE0SERIAL1` is refused — a phone is held as an adb pair, not as a simulator id (D16 "What the session holds gains each leased `android-device` slot as a (port, serial) pair"; Language "Device kind … `android-device`, a physical Android phone or tablet") (assumed Q9)"""
        self.given_machine(phone=OWNER)

        self.denial_reason(self.guard_command("xcrun simctl boot EXAMPLE0SERIAL1",
                                              env=self.hook_env(**{AUTO_VARIABLE: "off"})))


if __name__ == "__main__":
    unittest.main()
