"""Which machines the Android rules judge (robolease-014 D16; U2 check 4): the Android tools are
judged when `status` shows a slot of either Android kind, so a machine whose only Android slot is a
phone's judges them as one with an emulator slot does, whoever holds the phone and in whatever
state `status` shows it; a machine whose `status` shows no Android slot runs them, as at the base.
What counts as held is `test_guard_android_device_held`'s.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`
as each test says: slot 1's simulator, and slot 30's phone `EXAMPLE0SERIAL1` with no emulator slot."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER, SIM_SLOT, HookTestCase, simulator_status_slot
from tests.test_guard_android_device_held import phone_only_slots, phone_status_slot


# MARK: - R5 · check 4 · a phone's slot alone brings the Android rules in

class PhoneSlotOnly(HookTestCase):

    def test_denies_adb_devices__when_status_shows_a_phone_slot_and_no_emulator_slot(self):
        """`status` showing slot 1's simulator and slot 30's phone free, no emulator slot: `adb devices` is refused (U2 check 4 "`status` showing slot 30 and no emulator slot: `adb devices` is refused"; D16 "the Android tools are judged when `status` shows a slot of either Android kind")"""
        self.given_status_answer(*phone_only_slots())

        self.denial_reason(self.guard_command("adb devices"))

    def test_denies_adb_devices__whatever_state_the_phones_slot_is_shown_in(self):
        """slot 30 shown leased to `session-def`, `unavailable` (`not connected`) or `reserved`, no emulator slot: `adb devices` is refused each time — a slot of the kind is what counts (D16 "when `status` shows a slot of either Android kind"; D11's states)"""
        unavailable = dict(phone_status_slot(), state="unavailable", reason="not connected")
        reserved = dict(phone_status_slot(), state="reserved")
        for name, slot in (("leased to another", phone_status_slot(owner=OTHER_OWNER)), ("unavailable", unavailable),
                           ("reserved", reserved)):
            with self.subTest(phone=name):
                self.given_status_answer(simulator_status_slot(SIM_SLOT, 1), slot)

                self.denial_reason(self.guard_command("adb devices"))

    def test_denies_adb_devices__when_the_payload_has_no_session_id(self):
        """`status` showing slot 30 and no emulator slot, a payload with no `session_id`: `adb devices` is refused — the machine is judged whoever asks (D16 "the Android tools are judged when `status` shows a slot of either Android kind"; the base reads the machine before the owner)"""
        self.given_status_answer(*phone_only_slots())

        self.denial_reason(self.guard_command("adb devices", owner=None))

    def test_denies_adb_run_by_a_shell__when_status_shows_only_a_phone_slot(self):
        """`sh -c 'adb devices'` is refused on a machine whose only Android slot is slot 30's — the base's rule for an Android tool the guard cannot read applies (D16 "the Android tools are judged …"; "how a command is found are the base's, unchanged")"""
        self.given_status_answer(*phone_only_slots(phone=OWNER))

        self.denial_reason(self.guard_command("sh -c 'adb devices'"))

    def test_allows_adb_version__when_status_shows_only_a_phone_slot(self):
        """`adb version` runs for a session holding nothing on a machine whose only Android slot is slot 30's — it reaches no server, and the base's reads run for every session (D16 "how a command is found are the base's, unchanged"; the base's `adb version`, `help`, `--version`, `--help`; D19 "`adb version`, which reaches no server")"""
        self.given_status_answer(*phone_only_slots(phone=OTHER_OWNER))

        self.assertAllowed(self.guard_command("adb version"))


# MARK: - R5 · check 4 · no Android slot: as at the base

class NoAndroidSlot(HookTestCase):

    def test_allows_adb_devices__when_status_shows_no_android_slot(self):
        """`status` showing slot 1's simulator, held by this session, and no Android slot: `adb devices` runs, as at the base (U2 check 4 "Showing no Android slot: it runs, as at the base"; Goal "For a spec with no `android-device` row, every … guard decision is as at the base")"""
        self.given_status_answer(simulator_status_slot(SIM_SLOT, 1, owner=OWNER))

        self.assertAllowed(self.guard_command("adb devices"))


if __name__ == "__main__":
    unittest.main()
