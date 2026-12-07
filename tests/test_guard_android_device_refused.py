"""The guard refuses `adb` aimed at a phone the session does not hold, or not in the held form
(robolease-014 D16; U2 check 2): U2 check 1's lines are refused when the session holds nothing,
only the emulator, or another phone; and, holding the phone, every other form: no `-P`, another
server's port, the default server's port with an emulator's serial, a bare `adb devices`, a serial
given only as `ANDROID_SERIAL`, and a serial no row has.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`
with U2's machine (`u2_slots`): slot 1's simulator free; slot 11 the emulator `emulator-5600` behind
5701; slot 30 the phone `EXAMPLE0SERIAL1`; slot 31, where a class adds it, `EXAMPLE0SERIAL2`; each
leased as the class says."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER, THIRD_OWNER
from tests.test_guard_android_device_held import CHECK_1_LINES, U2Machine, second_phone_status_slot


# MARK: - R2 · check 2 · check 1's lines from a session that does not hold the phone

class HoldingNothing(U2Machine):

    def test_denies_each_check_1_line__when_the_phone_is_another_sessions(self):
        """slot 30 leased to `session-def`, slot 11 free, this session holding nothing: each of check 1's lines is refused (U2 check 2 "Refused: check 1's lines when the session holds nothing"; D16)"""
        self.given_machine(phone=OTHER_OWNER)
        for command in CHECK_1_LINES:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_each_check_1_line__when_the_phone_is_free(self):
        """slot 30 free, this session holding nothing: each of check 1's lines is refused — a phone is reached only through a lease (U2 check 2; D16; D18 I3 "the lease is what keeps two consumers off one phone") Declared guard: a free slot's serial taken as held."""
        self.given_machine()
        for command in CHECK_1_LINES:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


class HoldingOnlyTheEmulator(U2Machine):

    def test_denies_each_check_1_line__when_the_session_holds_only_the_emulator(self):
        """slot 11 leased to this session, slot 30 to `session-def`: each of check 1's lines is refused (U2 check 2 "… only the emulator"; D16)"""
        self.given_machine(phone=OTHER_OWNER, emulator=OWNER)
        for command in CHECK_1_LINES:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


class HoldingAnotherPhone(U2Machine):

    def test_denies_each_check_1_line__when_the_session_holds_only_another_phone(self):
        """slot 31's `EXAMPLE0SERIAL2` leased to this session, slot 30 to `session-def`: each of check 1's lines, naming `EXAMPLE0SERIAL1`, is refused (U2 check 2 "… or another phone"; D16)"""
        self.given_machine(second_phone_status_slot(owner=OWNER), phone=OTHER_OWNER)
        for command in CHECK_1_LINES:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


# MARK: - R2 · check 2 · the wrong form, holding the phone

class TheWrongForm(U2Machine):

    def setUp(self):
        super().setUp()
        self.given_machine(phone=OWNER, emulator=THIRD_OWNER)

    def test_denies_the_held_phones_serial__with_no_port(self):
        """`adb -s EXAMPLE0SERIAL1 shell getprop` is refused — the held form names the server too (U2 check 2; D16 "The held form … the base's, unchanged")"""
        self.denial_reason(self.guard_command("adb -s EXAMPLE0SERIAL1 shell getprop"))

    def test_denies_the_held_phones_serial__with_an_emulators_server_port(self):
        """`adb -P 5701 -s EXAMPLE0SERIAL1 shell getprop` is refused — the phone is on the default server, not slot 11's (U2 check 2; D16 "the port 5037 exactly")"""
        self.denial_reason(self.guard_command("adb -P 5701 -s EXAMPLE0SERIAL1 shell getprop"))

    def test_denies_a_bare_adb_devices__holding_the_phone(self):
        """`adb devices` is refused — it is not the held form (U2 check 2; D16; the base's "a bare `adb devices` included")"""
        self.denial_reason(self.guard_command("adb devices"))

    def test_denies_adb_shell__with_the_held_serial_given_only_as_android_serial(self):
        """`ANDROID_SERIAL=EXAMPLE0SERIAL1 adb shell getprop` is refused — the guard reads no variables (U2 check 2; D16 "The held form … the base's, unchanged")"""
        self.denial_reason(self.guard_command("ANDROID_SERIAL=EXAMPLE0SERIAL1 adb shell getprop"))

    def test_denies_port_5037__with_a_serial_no_row_has(self):
        """`adb -P 5037 -s EXAMPLE0SERIAL9 shell getprop` is refused — 5037 is no pass: the serial must be a held phone's (D16 "the port 5037 exactly and the serial in D2's form"; D17 "an `adb -P 5037 -s <a serial not held> shell getprop`")"""
        self.denial_reason(self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL9 shell getprop"))


class PairsOfTwoKinds(U2Machine):

    def test_denies_port_5037_with_the_emulators_serial__by_the_emulators_holder(self):
        """slot 11 leased to this session, slot 30 to `session-def`: `adb -P 5037 -s emulator-5600 shell getprop` is refused — the emulator is on its own server (U2 check 2 "`adb -P 5037 -s emulator-5600 shell getprop` by the emulator's holder")"""
        self.given_machine(phone=OTHER_OWNER, emulator=OWNER)

        self.denial_reason(self.guard_command("adb -P 5037 -s emulator-5600 shell getprop"))

    def test_denies_the_emulators_port_with_the_phones_serial__when_the_session_holds_both(self):
        """holding slot 11 and slot 30: `adb -P 5701 -s EXAMPLE0SERIAL1 shell getprop` and `adb -P 5037 -s emulator-5600 shell getprop` are refused — port and serial must be one held pair's (D16 "a (port, serial) pair"; the base's "naming one held emulator's server port and serial")"""
        self.given_machine(phone=OWNER, emulator=OWNER)
        for command in ("adb -P 5701 -s EXAMPLE0SERIAL1 shell getprop", "adb -P 5037 -s emulator-5600 shell getprop"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


if __name__ == "__main__":
    unittest.main()
