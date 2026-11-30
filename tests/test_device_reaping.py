"""Reaping with an `ios-device` row (robolease-013 D10; U1 check 9): a device lease is reaped when
its owner is gone or its time limit has passed, never as vanished; a lease is vanished only on
evidence from slots of its own kind, so a simulator lease whose device left the simulator listing
is still reaped `vanished`, also when the device listing cannot be read.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import DEVICE_LIST, physical_device
from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, PHONE_UDID, SECOND_PHONE_UDID, LeaseTestCase, device_lease, device_row, lease, pid_evidence,
    reaped_by_slot, row, sim, time_limit,
)


class ReapingPool(LeaseTestCase):
    """Slots 1 and 2 the simulators `Example Sim 1` and `Example Sim 2`, both listed, so the
    simulator listing is known; slot 20 `Example Phone`, its device listed paired, Developer Mode on
    and connected. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), device_row()])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_device_listing(physical_device(PHONE_UDID))


# MARK: - R20 · a device lease is reaped owner-gone or expired as any lease (D10; check 9)

class DeviceLeaseReaped(ReapingPool):

    def test_reaps_slot_20_owner_gone__when_its_owner_pid_is_gone(self):
        """a phone held by a process that is gone is freed by `status` — the phone would stay held by no one (D10 "Owner-gone and expired reap it as any lease"; check 9)"""
        self.given_store(device_lease(owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 20, "owner": OTHER_OWNER, "reason": "owner-gone"}], reaped_by_slot(status))
        self.assertEqual([], self.stored_leases())

    def test_reaps_slot_20_expired__past_its_time_limit(self):
        """a phone lease renewed 601 seconds ago on a 600-second limit is freed `expired` (D10; check 9)"""
        self.given_store(device_lease(owner=OTHER_OWNER, evidence=time_limit(600), renewed_at=CLOCK - 601,
                                      acquired_at=CLOCK - 601, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 20, "owner": OTHER_OWNER, "reason": "expired"}], reaped_by_slot(status))
        self.assertEqual([], self.stored_leases())

    def test_reaps_slot_20_owner_gone_and_not_vanished__when_its_owner_is_gone_and_the_phone_is_not_listed(self):
        """with the phone missing and its owner gone the reason is `owner-gone` — a device lease is never vanished, whatever comes first at the base (D10 "never reaped as vanished")"""
        self.given_device_listing()
        self.given_store(device_lease(owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 20, "owner": OTHER_OWNER, "reason": "owner-gone"}], reaped_by_slot(status))


# MARK: - R21 · a device lease is never reaped as vanished; a lease is vanished only on its own kind's evidence (D10; check 9)

class VanishedByKind(ReapingPool):

    def test_keeps_slot_20s_lease__when_the_simulators_are_listed_and_the_phone_is_not(self):
        """a known simulator listing without the phone reaps nothing of the phone's — a rebooting phone would lose its holder (D10 "a simulator listing never reaps a device lease"; findings P2; check 9)"""
        theirs = device_lease(owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(theirs)
        self.given_device_listing()

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], status["reaped"])
        self.assertEqual([theirs], self.stored_leases())

    def test_reaps_slot_1_vanished__when_its_simulator_left_the_listing_and_the_spec_has_a_device_row(self):
        """a simulator lease whose device is gone from a known simulator listing is still `vanished` — the device row must not shield it (D10; check 9)"""
        self.given_devices(sim("Example Sim 2", 2))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 1, "owner": OTHER_OWNER, "reason": "vanished"}], reaped_by_slot(status))
        self.assertEqual([], self.stored_leases())

    def test_reaps_slot_1_vanished__when_its_simulator_left_the_listing_and_the_device_listing_fails(self):
        """an unreadable device listing says nothing about simulators — the vanished simulator lease is still reaped (D10 "nothing about devices reaps a simulator lease", and nothing about them spares one; check 9)"""
        self.given_devices(sim("Example Sim 2", 2))
        self.fake.set_exit(DEVICE_LIST, 1)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 1, "owner": OTHER_OWNER, "reason": "vanished"}], reaped_by_slot(status))
        self.assertEqual([], self.stored_leases())


# MARK: - D10 · a device listing and a simulator listing are evidence about their own kind only

class VanishedByKindHeldOut(ReapingPool):

    def test_keeps_slot_20s_lease__when_another_phone_is_listed_and_slot_20s_is_not(self):
        """a device listing that shows another declared phone still reaps nothing of slot 20's — a device lease is never vanished (D10 "A device lease is never reaped as vanished")"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), device_row(),
                         device_row(slot=21, name="Example Phone 2", udid=SECOND_PHONE_UDID)])
        self.given_device_listing(physical_device(SECOND_PHONE_UDID))
        theirs = device_lease(owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(theirs)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], status["reaped"])
        self.assertEqual([theirs], self.stored_leases())

    def test_keeps_slot_1s_lease__when_the_simulator_listing_fails_and_the_phone_is_listed(self):
        """a listed phone is no evidence about simulators — with no simulator listing the simulator lease stays (D10 "nothing about devices reaps a simulator lease")"""
        self.fake.set_exit("list", 1)
        theirs = lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(theirs)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], status["reaped"])
        self.assertEqual([theirs], self.stored_leases())


if __name__ == "__main__":
    unittest.main()
