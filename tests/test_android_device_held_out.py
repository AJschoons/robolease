"""Held-out examples for the guard on a physical Android device (robolease-014 D2, D16): one each
for rules R1, R3, R4, R5 and R7 of U2's behavior table, each a case the suites written before the
change do not hold, its expected decision taken from the brief.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, with a recording
`robolease` first on PATH answering `status --json` with U2's machine (`u2_slots`) or a phone-only
one (`phone_only_slots`)."""
import unittest

from tests.lease_harness import AUTO_VARIABLE, OWNER, SIM_SLOT, simulator_status_slot
from tests.test_guard_android_device_held import U2Machine, phone_only_slots, phone_status_slot


class HeldOut(U2Machine):

    def test_allows_the_held_form__for_a_serial_of_one_character(self):
        """R1: slot 30 showing the serial `A`, leased to this session: `adb -P 5037 -s A shell getprop` runs — the shortest serial in D2's form (D2 "`serial` is 1 to 64 characters of `[A-Za-z0-9]`"; D16)"""
        self.given_status_answer(simulator_status_slot(SIM_SLOT, 1), phone_status_slot(serial="A", owner=OWNER))

        self.assertAllowed(self.guard_command("adb -P 5037 -s A shell getprop"))

    def test_denies_a_reboot_into_another_mode__written_in_capitals(self):
        """R3: holding slot 30, `adb -P 5037 -s EXAMPLE0SERIAL1 REBOOT BOOTLOADER` is refused — the base reads a subcommand in any letter case, and `reboot <any word>` needs hands (D16 "`reboot <any word>` … refused")"""
        self.given_machine(phone=OWNER)

        self.denial_reason(self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL1 REBOOT BOOTLOADER"))

    def test_denies_shell_reboot_on_the_emulator__while_the_phone_is_held(self):
        """R4: holding slots 11 and 30, `adb -P 5701 -s emulator-5600 shell reboot` is refused, as at the base (D16 "For a pair that is an emulator every decision is the base's")"""
        self.given_machine(phone=OWNER, emulator=OWNER)

        self.denial_reason(self.guard_command("adb -P 5701 -s emulator-5600 shell reboot"))

    def test_denies_avdmanager_delete__on_a_machine_whose_only_android_slot_is_a_phone(self):
        """R5: `status` showing slot 30 and no emulator slot: `avdmanager delete avd -n X` is refused — every Android tool is judged when `status` shows a slot of either Android kind (D16)"""
        self.given_status_answer(*phone_only_slots())

        self.denial_reason(self.guard_command("avdmanager delete avd -n X"))

    def test_denies_an_xcodebuild_destination_naming_the_phones_serial(self):
        """R7: holding only slot 30, with leasing at first need off, `xcodebuild -destination id=EXAMPLE0SERIAL1 test` is refused — the phone is held only as its adb pair (D16; Language "`android-device`, a physical Android phone or tablet")"""
        self.given_machine(phone=OWNER)

        self.denial_reason(self.guard_command("xcodebuild -destination id=EXAMPLE0SERIAL1 test",
                                              env=self.hook_env(**{AUTO_VARIABLE: "off"})))


if __name__ == "__main__":
    unittest.main()
