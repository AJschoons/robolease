"""The refusal's text (robolease-013 D17, D18; U3 check 4): it names the devices the session holds
by kind, with `--device <id>` advice for a phone and the base's advice for a simulator; with
nothing held it offers the base's `acquire` line, and no refusal tells an agent to lease hardware
(no `--kind ios-device`, no `--slot`). It carries no other phone's UDID and no word of the command.

The advice is told apart from the rule sentence by the command refused: `xcrun simctl shutdown
all`'s rule is about `simctl`, so a `--device` in its reason is the phone advice.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's simulator `H`, slot 20's phone `P` and slot 21's phone `Q`, each leased as the class says."""
import unittest

from tests.lease_harness import (
    DEVICE_KIND, OTHER_OWNER, OWNER, PHONE_UDID, SECOND_PHONE_UDID, HookTestCase, device_id, status_slot,
)

H = device_id(1)
P = PHONE_UDID
Q = SECOND_PHONE_UDID
DEVICE_ADVICE = "--device"
HARDWARE_REQUESTS = ("--kind ios-device", "--slot")


def phone_slot(slot, udid, owner=None):
    """A `status --json` entry for an `ios-device` slot (D13), with only the keys the guard reads
    beside `slot`; `owner` None is a free slot."""
    return dict(status_slot(slot, 0, owner=owner), kind=DEVICE_KIND, device_id=udid)


def simulator_slot(slot, n, owner=None):
    """A `status --json` entry for an `ios-simulator` slot, `kind` written as the real `status`
    writes it."""
    return dict(status_slot(slot, n, owner=owner), kind="ios-simulator")


# MARK: - D17 · what the session holds, by kind (rows 36 to 38)

class NamesWhatIsHeld(HookTestCase):

    def test_names_the_phone_with_device_advice__when_the_session_holds_only_a_phone(self):
        """holding only P, `xcrun simctl shutdown all` is refused and the reason carries P and `--device` — the agent learns its phone and how `devicectl` takes it (D17 "a refusal names what the session holds by kind"; D19 I2; U3 check 4; row 36)"""
        self.given_status_answer(simulator_slot(1, 1, owner=OTHER_OWNER), phone_slot(20, P, owner=OWNER))

        reason = self.denial_reason(self.guard_command("xcrun simctl shutdown all"))

        self.assertEqual((True, True), (P in reason, DEVICE_ADVICE in reason), reason)

    def test_names_the_simulator_with_the_base_advice_and_no_hardware_request__when_it_holds_only_a_simulator(self):
        """holding only H, `devicectl device reboot --device P` is refused; the reason carries `id=H` and neither `--kind ios-device` nor `--slot` — the base's advice for a simulator, and never a nudge toward hardware (D17 "A refusal never tells an agent to lease hardware"; U3 check 4; row 37)"""
        self.given_status_answer(simulator_slot(1, 1, owner=OWNER), phone_slot(20, P, owner=OTHER_OWNER))

        reason = self.denial_reason(self.guard_command("xcrun devicectl device reboot --device %s" % P))

        self.assertEqual((True, []), ("id=%s" % H in reason, [text for text in HARDWARE_REQUESTS if text in reason]),
                         reason)

    def test_names_the_simulator_and_the_phone__when_the_session_holds_one_of_each(self):
        """holding H and P, `xcrun simctl shutdown all` is refused and the reason carries H, P and `--device` — both leases are named, the phone with its own advice (D17 "a refusal names what the session holds by kind"; U3 check 4; row 38)"""
        self.given_status_answer(simulator_slot(1, 1, owner=OWNER), phone_slot(20, P, owner=OWNER))

        reason = self.denial_reason(self.guard_command("xcrun simctl shutdown all"))

        self.assertEqual((True, True, True), (H in reason, P in reason, DEVICE_ADVICE in reason), reason)


# MARK: - D17 · nothing held (row 39)

class NothingHeld(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(simulator_slot(1, 1, owner=OTHER_OWNER), phone_slot(20, P, owner=OTHER_OWNER))

    def test_offers_the_acquire_line_and_no_hardware_request__for_devicectl_and_simctl_refusals(self):
        """holding nothing, `devicectl device reboot --device P` and `simctl boot H` are refused with `robolease acquire --owner session-abc` and neither `--kind ios-device` nor `--slot` — a physical device is leased only on an explicit request (D17 "A refusal never tells an agent to lease hardware: I1 leaves that to an explicit request"; U3 check 4; row 39)"""
        for command in ("xcrun devicectl device reboot --device %s" % P, "xcrun simctl boot %s" % H):
            with self.subTest(command=command):
                reason = self.denial_reason(self.guard_command(command))

                self.assertEqual((True, []), ("robolease acquire --owner %s" % OWNER in reason,
                                              [text for text in HARDWARE_REQUESTS if text in reason]), reason)


# MARK: - D17, D18 · what the reason never carries (rows 40, 41)

class NeverCarried(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(phone_slot(20, P, owner=OWNER), phone_slot(21, Q, owner=OTHER_OWNER))

    def test_names_the_held_phone_not_the_other__when_reboot_of_the_other_is_refused(self):
        """holding P, `devicectl device reboot --device Q` is refused and the reason carries P and not Q — the agent learns which phone is its own (D17; D18 "Everything printed is built from validated fields"; row 40)"""
        reason = self.denial_reason(self.guard_command("xcrun devicectl device reboot --device %s" % Q))

        self.assertEqual((True, False), (P in reason, Q in reason), reason)

    def test_holds_no_word_of_the_command__when_a_device_name_is_refused(self):
        """`devicectl device reboot --device "Quokka Phone"` is refused and the printed object holds no `Quokka` — a name in a command is text no one validated (D18; the base's "the reason never carries the command"; row 41)"""
        result = self.guard_command('xcrun devicectl device reboot --device "Quokka Phone"')

        self.denial_reason(result)
        self.assertNotIn("Quokka", result.stdout)


if __name__ == "__main__":
    unittest.main()
