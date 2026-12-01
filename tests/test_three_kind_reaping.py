"""Reaping by kind in a pool of three kinds (robolease-021 D13; U2 rows 42 to 44): a device lease is
never reaped as `vanished`; an Android lease is `vanished` only when some Android slot has a device
and none of them is the lease's; an Android lease whose emulator may be alive is stopped by a command
that finishes abandoned releases, never dropped; each kind's reaped lease ends its own way (D12).

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`, on `tests/three_kind_pool.py`'s pool
and the real clock."""
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    GONE_PID, SECOND_PHONE_NAME, SECOND_PHONE_SLOT, SECOND_PHONE_UDID, device_row, emulator_record, pid_evidence,
    reaped_by_slot,
)
from tests.three_kind_pool import (
    A, AVD_2, AVD_4, B, LETTERED, ThreeKindTestCase, android_lease_on, phone_lease, simulator_lease_on, stop_calls,
)


# MARK: - Row 42 · a device lease whose device is not listed is never vanished (D13)

class HeldDeviceNotListed(ThreeKindTestCase):
    """A second device row, slot 21, whose device is listed; slot 20's device is not. `a`, alive by
    its pid, holds slot 20."""

    def setUp(self):
        super().setUp()
        self.given_three_kind_pool(device_row(slot=SECOND_PHONE_SLOT, name=SECOND_PHONE_NAME, udid=SECOND_PHONE_UDID))
        self.given_device_listing(physical_device(SECOND_PHONE_UDID))
        self.mine = phone_lease(A, evidence=pid_evidence(self.given_live_owner()))
        self.given_store(self.mine)

    def test_keeps_slot_20s_lease__after_status_json(self):
        """a device that dropped out of the listing keeps its lease, though another device row's device is listed (D13 "A device lease is never reaped as `vanished` (013's D10)"; row 42)"""
        result, _ = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.mine], self.stored_leases_of(A))

    def test_keeps_slot_20s_lease__after_b_acquires(self):
        """another owner's request reaps it no more than `status` does (D13; row 42) (assumed Q8). Declared guard: a request with no device kind never reads the device listing, so no edit to the reaper alone reddens it; it protects against such a request reaping a device lease by another kind's listing."""
        self.acquire(B)

        self.assertEqual([self.mine], self.stored_leases_of(A))


# MARK: - Row 43 · an Android lease whose AVD is gone, beside a listed AVD, is vanished (D13)

class AndroidLeaseWhoseAvdIsGone(ThreeKindTestCase):
    """`Example_AVD_1` is no longer listed, `Example_AVD_2` and `Example_AVD_4` are. `a`, alive by its
    time limit, holds slot 11; its recorded emulator, pid 999999, is gone."""

    def setUp(self):
        super().setUp()
        self.given_avds(AVD_2, AVD_4)
        self.given_store(android_lease_on(11, A, emulator=emulator_record(GONE_PID)))

    def test_drops_the_lease_and_reports_slot_11_vanished__for_status_json(self):
        """the lease is gone and `reaped` has slot 11, `a`, `vanished` — another Android slot has a device and none is this lease's, and nothing is left to stop (D13 "An Android lease is `vanished` only when some Android slot has a device and none of them is the lease's"; 010's D11; row 43)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], [{"slot": 11, "owner": A, "reason": "vanished"}]),
                         (self.stored_leases(), reaped_by_slot(status)))


# MARK: - Row 44 · an owner gone, holding a lease of each kind (D13, D12) (assumed Q8)

class OwnerGoneHoldingEachKind(ThreeKindTestCase):
    """`a`'s pid, 999999, is gone; `a` holds slot 1, slot 11 with its emulator `self.pid` running, and
    slot 20."""

    def setUp(self):
        super().setUp()
        gone = pid_evidence(GONE_PID)
        self.eleven = self.held_android_lease(11, A, evidence=gone)
        self.pid = self.eleven["emulator"]["pid"]
        self.given_store(simulator_lease_on(1, A, evidence=gone), self.eleven, phone_lease(A, evidence=gone))

    def test_keeps_slot_11s_lease_and_calls_no_adb__for_status_json(self):
        """`status` leaves an Android lease whose emulator may be alive as it is and calls no `adb` (D13 "an Android lease whose emulator may be alive is stopped by a command that finishes abandoned releases, never dropped"; 010's D11 "`status` and `converge` leave it as it is"; row 44)"""
        self.status_json()

        self.assertEqual((self.eleven, []), (self.stored_lease_on(11), self.android.adb_calls()))

    def test_stops_slot_11_and_removes_its_lease__for_b_acquire(self):
        """`b`'s `acquire` finishes the release: slot 11's stop calls are recorded and its lease is gone (D13; 010's D11 "a command that finishes abandoned releases (`acquire`, …) marks it `releasing`, stops it outside the lock and removes it"; row 44)"""
        self.acquire(B)

        self.assertEqual((stop_calls(11), None), (self.stop_calls_on("5701"), self.stored_lease_on(11)))

    def test_removes_slot_20s_lease_with_no_call_carrying_its_udid__for_b_acquire(self):
        """slot 20's lease is gone and no `xcrun` call names its UDID — a reaped device is left alone (D12 "A device is left alone"; 013's D11; row 44)"""
        self.acquire(B)

        self.assertEqual((None, []), (self.stored_lease_on(20), self.xcrun_calls_naming(LETTERED)))

    def test_removes_slot_1s_lease__for_b_acquire(self):
        """slot 1's lease is gone too, as at the base (D13 "A simulator lease is reaped as at the base"; row 44)"""
        self.acquire(B)

        self.assertEqual([], [entry for entry in self.stored_leases_of(A) if entry["slot"] == 1])


if __name__ == "__main__":
    unittest.main()
