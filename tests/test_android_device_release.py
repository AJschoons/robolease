"""`robolease release` of a phone lease (robolease-014 D4, D10; U1 check 8): the lease is removed and
nothing is done to the phone or the default server, with or without `--no-shutdown`: no `adb`, no
`emulator` and no `simctl shutdown`, and no read of the listing. A simulator lease released beside it
is shut down as at the base.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server and the fake SDK. Now is the
clock seam, `CLOCK`."""
import unittest

from tests.android_device_pool import AndroidDeviceTestCase, phone_lease
from tests.lease_harness import CLOCK, OWNER, SIM_NAME, device_id, lease


class HeldPhonePool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed booted; slot 30 `Example Phone`, listed `device`, held by
    `session-abc` (a). Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_phone_pool(sim_state="Booted")
        self.mine = phone_lease(owner=OWNER, clock=CLOCK)


# MARK: - R11 · releasing a phone lease removes it and does nothing to the phone or the server (D10; check 8)

class ReleaseLeavesThePhoneAlone(HeldPhonePool):

    def test_removes_the_lease_and_runs_no_adb_no_emulator_and_no_shutdown__for_release(self):
        """`release` drops the phone's lease and runs nothing — an `adb` call at 5037 can restart the server every tool shares, and a `simctl shutdown` or emulator stop of a serial touches what the next holder expects as it was (D10 "Ending a device lease by `release` … removes it under the lock and runs nothing"; check 8)"""
        self.given_store(self.mine)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual(([], [], []), (self.adb_calls(), self.android.emulator_calls(), self.shutdowns()))

    def test_removes_the_lease_and_runs_no_adb_no_emulator_and_no_shutdown__for_release_no_shutdown(self):
        """`--no-shutdown` is accepted and changes nothing for a phone lease — refusing it, as for an emulator, would break a caller that always passes it (D10 "`--no-shutdown` is accepted and changes nothing for it"; check 8 "The same with `--no-shutdown`")"""
        self.given_store(self.mine)

        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual(([], [], []), (self.adb_calls(), self.android.emulator_calls(), self.shutdowns()))

    def test_connects_to_no_adb_server__for_release(self):
        """giving a phone back does not read the listing — only `status` and a request of the kind do (D4 "It is fetched only … by `status` and by an `acquire` or `run` of kind `android-device`")"""
        self.given_store(self.mine)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(0, self.connections())

    def test_shuts_down_only_slot_1s_simulator__when_the_owner_releases_slot_1_and_slot_30(self):
        """an owner holding both gives both back with one `simctl shutdown`, slot 1's — the phone lease must neither stop the simulator's shutdown nor get one of its own (D10; check 8 "An owner holding slots 1 and 30 releases both: one `simctl shutdown`, slot 1's")"""
        self.given_store(lease(1, SIM_NAME, 1, owner=OWNER, clock=CLOCK), self.mine)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual([device_id(1)], self.shutdowns())
        self.assertEqual([], self.adb_calls())


if __name__ == "__main__":
    unittest.main()
