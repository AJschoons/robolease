"""Reaping with an `android-device` row (robolease-014 D9, D10; U1 check 9): a phone lease is reaped
when its owner is gone or its time limit has passed, never as vanished, and with no `adb` call; with
slot 30 in the spec, an emulator lease and a simulator lease are still reaped `vanished` as at the
base.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server and the fake SDK. Now is the
clock seam, `CLOCK`."""
import unittest

from tests.android_device_pool import PHONE_SERIAL, AndroidDeviceTestCase, phone_lease, phone_row
from tests.fake_adb_server import usb_line
from tests.lease_harness import (
    AVD_1, AVD_2, CLOCK, GONE_PID, OTHER_OWNER, SIM_NAME, android_lease, android_row, emulator_record, lease,
    pid_evidence, reaped_by_slot, row, sim, time_limit,
)


class ReapingPool(AndroidDeviceTestCase):
    """Slots 1 and 2 the simulators `Example Sim 1` and `Example Sim 2`, both listed, so the simulator
    listing is known; slot 30 `Example Phone`, listed `device`. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, SIM_NAME), row(2, "Example Sim 2"), phone_row()])
        self.given_devices(sim(SIM_NAME, 1), sim("Example Sim 2", 2))
        self.given_listed(usb_line(PHONE_SERIAL))


# MARK: - R12 · a phone lease is reaped owner-gone or expired as any lease (D9; check 9)

class PhoneLeaseReaped(ReapingPool):

    def test_reaps_slot_30_owner_gone_with_no_adb__when_its_owner_pid_is_gone(self):
        """a phone held by a process that is gone is freed by `status`, and nothing is run at it (D9 "Owner-gone and expired reap it as any lease"; D10 "reaping removes it … and runs nothing"; check 9)"""
        self.given_store(phone_lease(owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 30, "owner": OTHER_OWNER, "reason": "owner-gone"}], reaped_by_slot(status))
        self.assertEqual(([], []), (self.stored_leases(), self.adb_calls()))

    def test_reaps_slot_30_expired__past_its_time_limit(self):
        """a phone lease renewed 601 seconds ago on a 600-second limit is freed `expired` (D9; check 9 "one past its time limit, `expired`")"""
        self.given_store(phone_lease(owner=OTHER_OWNER, evidence=time_limit(600), renewed_at=CLOCK - 601,
                                     acquired_at=CLOCK - 601, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 30, "owner": OTHER_OWNER, "reason": "expired"}], reaped_by_slot(status))
        self.assertEqual([], self.stored_leases())

    def test_reaps_slot_30_owner_gone_and_not_vanished__when_its_owner_is_gone_and_the_phone_is_not_listed(self):
        """with the phone missing and its owner gone the reason is `owner-gone` — a phone lease is never vanished, whichever the base would test first (D9 "A device lease is never reaped as vanished")"""
        self.given_listed()
        self.given_store(phone_lease(owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 30, "owner": OTHER_OWNER, "reason": "owner-gone"}], reaped_by_slot(status))


# MARK: - R12 · a phone lease is never reaped as vanished (D9; check 9)

class NeverVanished(ReapingPool):

    def test_keeps_slot_30s_lease__when_the_simulators_are_listed_and_the_phone_is_not(self):
        """a known listing without the phone reaps nothing of the phone's — a rebooting or unplugged phone keeps its holder (D9 "A device lease is never reaped as vanished"; check 9 "one whose phone left the listing is not reaped")"""
        theirs = phone_lease(owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(theirs)
        self.given_listed()

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], status["reaped"])
        self.assertEqual([theirs], self.stored_leases())

    def test_keeps_slot_30s_lease__when_nothing_listens(self):
        """an unreadable listing is unknown, and unknown reaps nothing (D5 "An unreadable listing is unknown, never \"no device\""; D9)"""
        theirs = phone_lease(owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(theirs)
        self.adb_server.refuse()

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], status["reaped"])
        self.assertEqual([theirs], self.stored_leases())

    def test_reaps_slot_1_vanished__when_its_simulator_left_the_listing_and_the_spec_has_slot_30(self):
        """a simulator lease whose device is gone from a known simulator listing is still `vanished` — the phone row must not shield it (check 9 "a simulator lease [is] reaped `vanished` as at the base with slot 30 in the spec")"""
        self.given_devices(sim("Example Sim 2", 2))
        self.given_store(lease(1, SIM_NAME, 1, owner=OTHER_OWNER, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 1, "owner": OTHER_OWNER, "reason": "vanished"}], reaped_by_slot(status))
        self.assertEqual([], self.stored_leases())


class EmulatorVanishedBesidePhone(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed; slots 11 `Example_AVD_1` and 12 `Example_AVD_2`, only
    `Example_AVD_2` in the AVD home; slot 30 `Example Phone`, listed `device`. Now = CLOCK."""

    def test_reaps_slot_11_vanished__when_its_avd_left_the_avd_home_and_its_emulator_is_gone(self):
        """an emulator lease whose AVD is no longer listed, its emulator provably gone, is dropped `vanished` as at the base — a phone row must not make every Android lease hardware (D9 "`broker.py:311-321` spares a kind whose rows are hardware"; check 9 "An emulator lease … [is] reaped `vanished` as at the base with slot 30 in the spec")"""
        self.given_clock(CLOCK)
        self.given_spec([row(1, SIM_NAME), android_row(11, AVD_1, 5600, 5701), android_row(12, AVD_2, 5602, 5702),
                         phone_row()])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_2)
        self.given_listed(usb_line(PHONE_SERIAL))
        self.given_store(android_lease(owner=OTHER_OWNER, emulator=emulator_record(GONE_PID), clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 11, "owner": OTHER_OWNER, "reason": "vanished"}], reaped_by_slot(status))
        self.assertEqual([], self.stored_leases())


if __name__ == "__main__":
    unittest.main()
