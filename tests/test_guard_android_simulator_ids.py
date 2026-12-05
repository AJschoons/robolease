"""An emulator is never a held simulator, and a held emulator changes no simulator answer
(robolease-011 D12, D15; U2 rule G14, and the invariant that the guard's simulator and `devicectl`
answers are the base's). At the base the guard counts every held slot that is not an `ios-device`
as a simulator, so an AVD named only with letters, digits and hyphens passed as a simulator id: G14
is the one answer U2 changes. Every other command naming no Android tool is answered as at the
base, its text included, though `status` shows the session an emulator.

No existing suite pins G14's old answer: no other `tests/test_guard_*.py` names an emulator, and
the one other suite that runs the guard beside Android rows, `test_three_kind_admin`'s
`GuardOnThePool`, holds no emulator.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers every verb with
`status --json`: slot 1's simulator `H` and slot 11's emulator, both leased to this session."""
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, BASE_HELD_ONE, BASE_SIMCTL_DEVICE, BASE_XCODEBUILD_DESTINATION, OWNER, HookTestCase,
    base_refusal, device_id, emulator_status_slot, simulator_status_slot,
)

H = device_id(1)
# An AVD name in the device id form (letters, digits and `-` only), which the base reads as a simulator id.
HYPHEN_AVD = "Example-AVD-1"


# MARK: - G14 · an emulator's `device_id` is never a held simulator

class HoldsASimulatorAndAHyphenNamedEmulator(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(simulator_status_slot(1, 1, owner=OWNER),
                                 emulator_status_slot(ANDROID_SLOT, HYPHEN_AVD, "emulator-5600", 5701, owner=OWNER))

    def test_denies_simctl_boot__aimed_at_the_held_emulators_avd_name(self):
        """`xcrun simctl boot Example-AVD-1`, the session holding `H` and the emulator of AVD `Example-AVD-1`, is refused, where the base allows it (G14; D12 "Its `device_id` is never counted as a held simulator")"""
        self.denial_reason(self.guard_command("xcrun simctl boot %s" % HYPHEN_AVD))

    def test_names_only_H_as_a_held_simulator__when_simctl_aimed_at_the_avd_name_is_refused(self):
        """the G14 refusal's reason carries `H` and not `Example-AVD-1`: the AVD is not offered as a simulator (G14; D12; D13 "Only a serial, a port and an owner in their forms reach a reason")"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot %s" % HYPHEN_AVD))

        self.assertEqual((True, False), (H in reason, HYPHEN_AVD in reason), reason)

    def test_allows_simctl_boot__aimed_at_the_held_simulator(self):
        """`xcrun simctl boot H` runs as at the base (invariant "its simulator and `devicectl` answers are the base's")"""
        self.assertAllowed(self.guard_command("xcrun simctl boot %s" % H))


# MARK: - D15 · a text with no Android tool is answered as at the base

class HoldsASimulatorAndAnEmulator(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(simulator_status_slot(1, 1, owner=OWNER),
                                 emulator_status_slot(ANDROID_SLOT, AVD_1, "emulator-5600", 5701, owner=OWNER))

    def test_refuses_simctl_shutdown_all_with_the_bases_text__when_the_session_also_holds_an_emulator(self):
        """`xcrun simctl shutdown all` is refused with exactly the base's text for a session holding `H` — a text with no Android tool does not differ from the base (D15 "counts 1 and 2 are owed 0 for every text with no Android tool"; invariant "its simulator and `devicectl` answers are the base's") (assumed Q9)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl shutdown all"))

        self.assertEqual(base_refusal(BASE_SIMCTL_DEVICE, BASE_HELD_ONE % (H, H)), reason)

    def test_refuses_an_xcodebuild_destination_by_name_with_the_bases_text__when_the_session_also_holds_an_emulator(self):
        """`xcodebuild test -destination 'name=iPhone 17 Pro'` is refused with exactly the base's text for a session holding `H` (D15; invariant "its simulator and `devicectl` answers are the base's") (assumed Q9)"""
        reason = self.denial_reason(self.guard_command("xcodebuild test -destination 'name=iPhone 17 Pro'"))

        self.assertEqual(base_refusal(BASE_XCODEBUILD_DESTINATION, BASE_HELD_ONE % (H, H)), reason)


if __name__ == "__main__":
    unittest.main()
