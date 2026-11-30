"""Held devices by kind (robolease-013 D13, D17; U3 check 3): `simctl` rules count held
simulators only and `devicectl` rules held phones only, so a phone lease never lets `simctl` at
its UDID and a simulator lease never lets `devicectl` at its id; `xcodebuild -destination id=` runs
for a held device of either kind, by the base's rule. With the real `status`, a phone's slot entry
carries what the guard needs: `kind` `ios-device`, `state` `leased`, its owner and its UDID.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH. It answers `status --json` with
slot 1's simulator `H` and slot 20's phone `P` leased as the class says; in `WithTheRealStatus` it
runs the checkout's `bin/robolease` against a scratch spec, store and fake `xcrun` instead."""
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    DEVICE_KIND, OTHER_OWNER, OWNER, PHONE_UDID, SECOND_PHONE_NAME, SECOND_PHONE_SLOT, SECOND_PHONE_UDID,
    HookTestCase, device_id, device_lease, device_row, row, sim, status_slot,
)

H = device_id(1)
P = PHONE_UDID
Q = SECOND_PHONE_UDID


def phone_slot(slot, udid, owner=None):
    """A `status --json` entry for an `ios-device` slot (D13), with only the keys the guard reads
    beside `slot`; `owner` None is a free slot."""
    return dict(status_slot(slot, 0, owner=owner), kind=DEVICE_KIND, device_id=udid)


def simulator_slot(slot, n, owner=None):
    """A `status --json` entry for an `ios-simulator` slot, `kind` written as the real `status`
    writes it."""
    return dict(status_slot(slot, n, owner=owner), kind="ios-simulator")


# MARK: - D17 · one kind's lease does not reach the other kind's tool (rows 28 to 30)

class HoldsOnlyAPhone(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(simulator_slot(1, 1, owner=OTHER_OWNER), phone_slot(20, P, owner=OWNER))

    def test_denies_simctl_boot_of_the_held_phones_udid(self):
        """`xcrun simctl boot P` is refused though P is held — `simctl` rules count held simulators only (D17 "`simctl` rules count held simulators only"; U3 check 3; row 28)"""
        self.denial_reason(self.guard_command("xcrun simctl boot %s" % P))

    def test_denies_simctl_aimed_at_the_device_variable(self):
        """`xcrun simctl boot $ROBOLEASE_DEVICE_ID` is refused — the variable stands for a held simulator, and this session holds none (D17 "`simctl` rules count held simulators only"; row 29) (assumed Q5)"""
        self.denial_reason(self.guard_command("xcrun simctl boot $ROBOLEASE_DEVICE_ID"))


class HoldsOnlyASimulator(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(simulator_slot(1, 1, owner=OWNER), phone_slot(20, P, owner=OTHER_OWNER))

    def test_denies_devicectl_reboot_aimed_at_the_held_simulators_id(self):
        """`xcrun devicectl device reboot --device H` is refused though H is held — `devicectl` rules count held phones only, and `devicectl` can reach a simulator too (D17 "`devicectl` rules held devices only"; row 30)"""
        self.denial_reason(self.guard_command("xcrun devicectl device reboot --device %s" % H))


# MARK: - D17 · a session holding one of each (rows 31 to 33)

class HoldsOneOfEach(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(simulator_slot(1, 1, owner=OWNER), phone_slot(20, P, owner=OWNER))

    def test_allows_simctl_at_the_simulator_and_devicectl_at_the_phone(self):
        """`xcrun simctl boot H` and `xcrun devicectl device reboot --device P` both run — each tool reaches the held device of its own kind (D17; row 31)"""
        for command in ("xcrun simctl boot %s" % H, "xcrun devicectl device reboot --device %s" % P):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_denies_simctl_at_the_phone_and_devicectl_at_the_simulator(self):
        """`xcrun simctl boot P` and `xcrun devicectl device reboot --device H` are refused — holding both kinds does not pool their ids (D17 "`simctl` rules count held simulators only, `devicectl` rules held devices only"; row 32)"""
        for command in ("xcrun simctl boot %s" % P, "xcrun devicectl device reboot --device %s" % H):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_allows_xcodebuild_test__aimed_at_either_held_device(self):
        """`xcodebuild test -destination 'id=H'` and `'platform=iOS,id=P'` run — `xcodebuild` takes a held device of either kind (D17 "`xcodebuild -destination` with `id=` a held device is allowed by the base's rule"; row 33)"""
        for destination in ("'id=%s'" % H, "'platform=iOS,id=%s'" % P):
            with self.subTest(destination=destination):
                self.assertAllowed(self.guard_command("xcodebuild test -destination %s" % destination))


# MARK: - D13, D17 · through the real `status` (rows 34, 35)

class WithTheRealStatus(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), device_row(),
                         device_row(slot=SECOND_PHONE_SLOT, name=SECOND_PHONE_NAME, udid=Q)])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(P), physical_device(Q))
        self.given_store(device_lease(owner=OWNER))

    def test_allows_devicectl_reboot_of_the_held_phone(self):
        """with slot 20 leased to this session in the store, `xcrun devicectl device reboot --device P` runs — the real `status` shows a held phone as `leased` to its owner with its UDID and kind (D13, D17; row 34)"""
        self.assertAllowed(self.guard_command("xcrun devicectl device reboot --device %s" % P))

    def test_denies_devicectl_at_the_free_phone_and_simctl_at_the_held_one(self):
        """with slot 20 leased to this session, `devicectl device reboot --device Q` (slot 21, free) and `xcrun simctl boot P` are refused — the real `status`'s `kind` keeps the two kinds apart (D13, D17; U3 check 3; row 35)"""
        for command in ("xcrun devicectl device reboot --device %s" % Q, "xcrun simctl boot %s" % P):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


if __name__ == "__main__":
    unittest.main()
