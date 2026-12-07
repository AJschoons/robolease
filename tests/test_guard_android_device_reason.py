"""The refusal's text (robolease-014 D15, D16; U2 check 5): a refusal of `adb` not in a held form
names each phone the session holds as `adb -P 5037 -s <serial>`, beside each held emulator as at
the base. Holding nothing Android, it gives the base's `robolease acquire --kind android-emulator`
line only when `status` shows an emulator slot, so on a machine whose only Android slot is a phone's
it gives no `acquire` line; and no refusal tells an agent to lease a phone: none holds
`--kind android-device` or `--slot`. Only a held serial in D2's form reaches a reason.

The words of each reason are the implementer's. The tests assert the contract's fragments only: the
`adb -P 5037 -s <serial>` text, the base's `acquire` line, and the absence of `robolease acquire`,
`--kind android-device`, `--slot` and serials not held.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`
with U2's machine (`u2_slots`): slot 1's simulator free; slot 11 the emulator `emulator-5600` behind
5701; slot 30 the phone `EXAMPLE0SERIAL1`; slot 31, where a test adds it, `EXAMPLE0SERIAL2`; each
leased as the test says. A phone-only machine shows slots 1 and 30 alone."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER, THIRD_OWNER
from tests.test_guard_android_device_held import U2Machine, phone_only_slots, second_phone_status_slot, u2_slots

PHONE_HELD_TEXT = "adb -P 5037 -s EXAMPLE0SERIAL1"
SECOND_PHONE_HELD_TEXT = "adb -P 5037 -s EXAMPLE0SERIAL2"
EMULATOR_HELD_TEXT = "adb -P 5701 -s emulator-5600"
EMULATOR_ACQUIRE_LINE = "robolease acquire --kind android-emulator --owner session-abc"
ANY_ACQUIRE_LINE = "robolease acquire"
# U2 check 2's commands refused for not being a held form, each from the phone's holder.
NOT_A_HELD_FORM = (
    "adb devices",
    "adb -s EXAMPLE0SERIAL1 shell getprop",
    "adb -P 5701 -s EXAMPLE0SERIAL1 shell getprop",
    "ANDROID_SERIAL=EXAMPLE0SERIAL1 adb shell getprop",
    "adb -P 5037 -s EXAMPLE0SERIAL9 shell getprop",
)
# Refusals with no `acquire` line on a phone-only machine holding nothing: the base names a lease to
# take after each of these (its held-emulator part).
NAMES_WHAT_TO_HOLD = ("adb devices", "adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop", "sh -c 'adb devices'")
# Phone-lease requests no refusal may carry (D16 "never tells an agent to lease a phone").
PHONE_REQUESTS = ("--kind android-device", "--slot")


# MARK: - R6 · check 5 · holding a phone, the refusal names it in the held form

class NamesTheHeldPhone(U2Machine):

    def test_names_the_held_phone_as_adb_P_5037_and_s__in_each_refusal_of_the_wrong_form(self):
        """holding slot 30, each of check 2's wrong forms is refused with `adb -P 5037 -s EXAMPLE0SERIAL1` in the reason — the agent learns how to reach its phone (U2 check 5 "Holding the phone, it names `adb -P 5037 -s <serial>`"; D16 "A refusal names the phones held in the held form")"""
        self.given_machine(phone=OWNER)
        for command in NOT_A_HELD_FORM:
            with self.subTest(command=command):
                reason = self.denial_reason(self.guard_command(command))

                self.assertIn(PHONE_HELD_TEXT, reason)

    def test_names_the_phone_and_the_emulator__when_the_session_holds_both(self):
        """holding slots 30 and 11, `adb devices` is refused with both `adb -P 5037 -s EXAMPLE0SERIAL1` and `adb -P 5701 -s emulator-5600` in the reason (D16 "A refusal names the phones held in the held form"; the base names each held emulator)"""
        self.given_machine(phone=OWNER, emulator=OWNER)

        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertEqual([], [text for text in (PHONE_HELD_TEXT, EMULATOR_HELD_TEXT) if text not in reason], reason)

    def test_names_each_held_phone__when_the_session_holds_two(self):
        """holding slots 30 and 31, `adb devices` is refused with both `adb -P 5037 -s EXAMPLE0SERIAL1` and `adb -P 5037 -s EXAMPLE0SERIAL2` in the reason (D16 "names the phones held")"""
        self.given_machine(second_phone_status_slot(owner=OWNER), phone=OWNER)

        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertEqual([], [text for text in (PHONE_HELD_TEXT, SECOND_PHONE_HELD_TEXT) if text not in reason],
                         reason)

    def test_names_the_phone_held__when_the_command_aims_at_another_phone(self):
        """holding slot 31 only, `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` (slot 30, `session-def`'s) is refused with `adb -P 5037 -s EXAMPLE0SERIAL2` in the reason (D16 "A refusal names the phones held in the held form")"""
        self.given_machine(second_phone_status_slot(owner=OWNER), phone=OTHER_OWNER)

        reason = self.denial_reason(self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop"))

        self.assertIn(SECOND_PHONE_HELD_TEXT, reason)

    def test_names_the_held_emulator_as_at_the_base__beside_a_phone_slot_not_held(self):
        """holding slot 11 only, slot 30 `session-def`'s: `adb devices` is refused with `adb -P 5701 -s emulator-5600` in the reason, as at the base (D16 "For a pair that is an emulator every decision is the base's"; the base's emulator reason)"""
        self.given_machine(phone=OTHER_OWNER, emulator=OWNER)

        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertIn(EMULATOR_HELD_TEXT, reason)

    def test_gives_no_emulator_acquire_line__when_the_session_holds_the_phone_and_no_emulator(self):
        """holding slot 30, slot 11 free: `adb devices` is refused and the reason holds no `robolease acquire --kind android-emulator` — the base gives that line only to a session holding nothing Android (D16 "With nothing Android held it gives the base's `acquire --kind android-emulator` line") (assumed Q2)"""
        self.given_machine(phone=OWNER)

        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertNotIn("acquire --kind android-emulator", reason)


# MARK: - R6 · check 5 · holding nothing Android: the acquire line by the machine

class HoldingNothing(U2Machine):

    def test_gives_the_bases_emulator_acquire_line__on_a_machine_with_an_emulator_slot(self):
        """slot 11 free, slot 30 `session-def`'s, this session holding nothing: `adb devices` is refused with `robolease acquire --kind android-emulator --owner session-abc` in the reason (U2 check 5 "Holding nothing on a pool with an emulator slot, it gives the base's `acquire --kind android-emulator` line"; D16)"""
        self.given_machine(phone=OTHER_OWNER)

        reason = self.denial_reason(self.guard_command("adb devices"))

        self.assertIn(EMULATOR_ACQUIRE_LINE, reason)

    def test_gives_no_acquire_line__on_a_machine_whose_only_android_slot_is_a_phone(self):
        """slots 1 and 30 alone, slot 30 free or `session-def`'s, this session holding nothing: `adb devices`, `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` and `sh -c 'adb devices'` are refused with no `robolease acquire` in the reason (U2 check 5 "Holding nothing on a pool with only slot 30, it gives no `acquire` line"; D16 "only when `status` shows an emulator slot, and never tells an agent to lease a phone") (assumed Q5)"""
        for phone in (None, OTHER_OWNER):
            for command in NAMES_WHAT_TO_HOLD:
                with self.subTest(phone=phone, command=command):
                    self.given_status_answer(*phone_only_slots(phone=phone))

                    reason = self.denial_reason(self.guard_command(command))

                    self.assertNotIn(ANY_ACQUIRE_LINE, reason)


# MARK: - R6 · check 5 · no refusal tells an agent to lease a phone

PHONE_ONLY_NOTHING_HELD = phone_only_slots(phone=OTHER_OWNER)
PHONE_ONLY_PHONE_HELD = phone_only_slots(phone=OWNER)
EMULATOR_SLOT_NOTHING_HELD = u2_slots(phone=OTHER_OWNER)
EMULATOR_HELD = u2_slots(phone=THIRD_OWNER, emulator=OWNER)
# (the machine's name, what `status` shows, a command the Android rules refuse there).
ANDROID_REFUSALS = (
    ("phone-only, nothing held", PHONE_ONLY_NOTHING_HELD, "adb devices"),
    ("phone-only, nothing held", PHONE_ONLY_NOTHING_HELD, "adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop"),
    ("phone-only, nothing held", PHONE_ONLY_NOTHING_HELD, "sh -c 'adb devices'"),
    ("phone-only, nothing held", PHONE_ONLY_NOTHING_HELD, "emulator -avd Example_AVD_1"),
    ("phone-only, phone held", PHONE_ONLY_PHONE_HELD, "adb devices"),
    ("phone-only, phone held", PHONE_ONLY_PHONE_HELD, "adb -P 5037 -s EXAMPLE0SERIAL1 reboot bootloader"),
    ("phone-only, phone held", PHONE_ONLY_PHONE_HELD, "adb -P 5037 -s EXAMPLE0SERIAL1 usb"),
    ("phone-only, phone held", PHONE_ONLY_PHONE_HELD, "adb -P 5037 -s EXAMPLE0SERIAL1 kill-server"),
    ("emulator slot, nothing held", EMULATOR_SLOT_NOTHING_HELD, "adb devices"),
    ("emulator held", EMULATOR_HELD, "adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop"),
)


class NoPhoneRequest(U2Machine):

    def test_holds_no_phone_request__in_any_android_refusal(self):
        """each refusal of `ANDROID_REFUSALS` — of the wrong form, of a reboot into another mode, of a transport or server command, of an `emulator` start, of an unread Android command, on a phone-only machine and on one with an emulator slot, holding nothing, the phone or the emulator — holds neither `--kind android-device` nor `--slot` (U2 check 5 "No refusal text holds `--kind android-device`"; D16 "never tells an agent to lease a phone")"""
        for name, slots, command in ANDROID_REFUSALS:
            with self.subTest(machine=name, command=command):
                self.given_status_answer(*slots)

                reason = self.denial_reason(self.guard_command(command))

                self.assertEqual([], [request for request in PHONE_REQUESTS if request in reason], reason)


# MARK: - R6 · D15 · only a held serial in D2's form reaches a reason

class OnlyHeldSerials(U2Machine):

    def test_names_no_other_sessions_phone__when_the_session_holds_nothing(self):
        """slot 30 `session-def`'s, this session holding nothing: `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` is refused and the printed object holds no `EXAMPLE0SERIAL1` — the reason names what is held, never the command's words (D16 "A refusal names the phones held"; the base's "names what is held") (assumed Q3)"""
        self.given_machine(phone=OTHER_OWNER)

        result = self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop")

        self.denial_reason(result)
        self.assertNotIn("EXAMPLE0SERIAL1", result.stdout)

    def test_names_no_other_sessions_phone__when_the_session_holds_another_phone(self):
        """holding slot 31, slot 30 `session-def`'s: `adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop` is refused and the printed object holds no `EXAMPLE0SERIAL1` (D16 "A refusal names the phones held"; the base's "names what is held") (assumed Q3)"""
        self.given_machine(second_phone_status_slot(owner=OWNER), phone=OTHER_OWNER)

        result = self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL1 shell getprop")

        self.denial_reason(result)
        self.assertNotIn("EXAMPLE0SERIAL1", result.stdout)

    def test_names_no_serial_outside_its_form__beside_the_held_phone(self):
        """holding slot 30, and `status` also showing this session slot 31 with serial `EXAMPLE-SERIAL2`: `adb devices` is refused, the reason carries `adb -P 5037 -s EXAMPLE0SERIAL1` and the printed object no `EXAMPLE-SERIAL2` (D15 "a serial only in D2's form"; D16 "the serial in D2's form")"""
        self.given_machine(second_phone_status_slot(owner=OWNER, serial="EXAMPLE-SERIAL2"), phone=OWNER)

        result = self.guard_command("adb devices")

        self.assertIn(PHONE_HELD_TEXT, self.denial_reason(result))
        self.assertNotIn("EXAMPLE-SERIAL2", result.stdout)


if __name__ == "__main__":
    unittest.main()
