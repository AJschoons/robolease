"""`robolease release` of a device lease (robolease-013 D11; U1 check 8): the lease is removed and
nothing is done to the device, with or without `--no-shutdown`: no `devicectl` and no `simctl
shutdown`. A simulator lease released beside it is shut down as at the base.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    CLOCK, OWNER, PHONE_UDID, LeaseTestCase, device_id, device_lease, device_row, lease, row, sim,
)


class HeldPhonePool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed booted; slot 20 `Example Phone`, its device
    listed paired, Developer Mode on and connected, held by `session-abc`. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"))
        self.given_device_listing(physical_device(PHONE_UDID))
        self.mine = device_lease(owner=OWNER, clock=CLOCK)


# MARK: - R19 · releasing a device lease removes it and does nothing to the device (D11; check 8)

class ReleaseLeavesTheDeviceAlone(HeldPhonePool):

    def test_removes_the_lease_and_runs_no_devicectl_and_no_shutdown__for_release(self):
        """`release` drops the phone's lease and calls nothing — a `simctl shutdown` of a UDID, or any `devicectl` command, touches a device the next holder expects as it was (D11; check 8)"""
        self.given_store(self.mine)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual(([], []), (self.devicectl_calls(), self.shutdowns()))

    def test_removes_the_lease_and_runs_no_devicectl_and_no_shutdown__for_release_with_no_shutdown(self):
        """`--no-shutdown` is accepted and changes nothing for a device lease — refusing it would break a caller that always passes it (D11 "`--no-shutdown` is accepted and changes nothing"; check 8)"""
        self.given_store(self.mine)

        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual(([], []), (self.devicectl_calls(), self.shutdowns()))

    def test_shuts_down_only_slot_1s_simulator__when_the_owner_releases_slot_1_and_slot_20(self):
        """an owner holding both gives both back with one `simctl shutdown`, for the simulator — the device lease must not stop the simulator's shutdown, nor get one of its own (D11; check 8)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), self.mine)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual([device_id(1)], self.shutdowns())
        self.assertEqual([], self.devicectl_calls())


if __name__ == "__main__":
    unittest.main()
