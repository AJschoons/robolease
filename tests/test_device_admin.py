"""The maintainer's verbs on a physical device's slot (robolease-013 D10, D11, D16; U2 check 7):
`reserve`, `unreserve`, `release --force` and `reap` work on slot 20 as on any slot, shut nothing
down and run no `devicectl`; and `init` reads simulators only, adopting no device and running no
`devicectl`.

Every command runs as `bin/robolease-admin` or `bin/robolease` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, PHONE_UDID, LeaseTestCase, both_streams, device_lease, device_row, lease,
    lines_naming, pid_evidence, reservation, row, sim, slot_lines_with,
)


class AdminPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed and booted; slot 20 `Example Phone`, its phone
    usable. No store until a test seeds one. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"))
        self.given_device_listing(physical_device(PHONE_UDID))
        self.mine_1 = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        self.theirs_20 = device_lease(owner=OTHER_OWNER, clock=CLOCK)

    def assertNothingReserved(self):
        self.assertIn(self.stored_reservations(), (None, []))


# MARK: - R21 · `reserve` and `unreserve` work on a device slot and run no devicectl (D16; check 7)

class Reserve(AdminPool):

    def test_stores_slot_20s_reservation_and_runs_no_devicectl__for_reserve_slot_20(self):
        """slot 20 is reserved in the base's shape, and no `devicectl` runs — the maintainer's verbs never reach the device service (D16 "`reserve` … work on a device slot"; check 7 "None of the four runs `devicectl`")"""
        result = self.reserve(20)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([reservation(20, None, CLOCK)], []), (self.stored_reservations(), self.devicectl_calls()))

    def test_exits_3_leasing_nothing__for_acquire_slot_20_when_slot_20_is_reserved(self):
        """a reserved phone is never granted to a request (D16; check 7 "`reserve --slot 20` then `acquire --slot 20` is exit 3")"""
        self.given_store(reservations=[reservation(20, None, CLOCK)])

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_exits_3_naming_session_def_and_reserves_nothing__for_reserve_slot_20_held_by_b(self):
        """a held phone is not reserved from under its holder, and the holder is named (D16 "by D10 and D11"; base 006-reserve "a slot with a stored lease … is exit 3 naming the lease's owner")"""
        self.given_store(self.theirs_20)

        result = self.reserve(20)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertIn(OTHER_OWNER, both_streams(result))
        self.assertNothingReserved()
        self.assertEqual(([self.theirs_20], []), (self.stored_leases(), self.devicectl_calls()))


class Unreserve(AdminPool):

    def test_removes_slot_20s_reservation_and_runs_no_devicectl__for_unreserve_slot_20(self):
        """`unreserve` frees the phone's slot without a `devicectl` call (D16; check 7 "`unreserve` frees it", "None of the four runs `devicectl`")"""
        self.given_store(reservations=[reservation(20, None, CLOCK)])

        result = self.unreserve("--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNothingReserved()
        self.assertEqual([], self.devicectl_calls())


# MARK: - R21 · `release --force` on a device slot removes the lease and does nothing to the device (D11, D16; check 7)

class ForceRelease(AdminPool):

    def setUp(self):
        super().setUp()
        self.given_store(self.mine_1, self.theirs_20)

    def test_removes_slot_20s_lease_with_no_devicectl_and_no_shutdown__for_release_force_slot_20(self):
        """the lease is taken back and nothing is run against the phone — `simctl shutdown` of a UDID, or any `devicectl` call, would touch hardware (D11 "`release --force` … runs no `devicectl` and no `simctl` command"; check 7)"""
        result = self.force_release(20)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.mine_1], [], []), (self.stored_leases(), self.shutdowns(), self.devicectl_calls()))

    def test_removes_slot_20s_lease_with_no_devicectl_and_no_shutdown__for_release_force_slot_20_no_shutdown(self):
        """the same with `--no-shutdown` (D11; check 7 "with or without `--no-shutdown`")"""
        result = self.force_release(20, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.mine_1], [], []), (self.stored_leases(), self.shutdowns(), self.devicectl_calls()))

    def test_prints_session_def_and_slot_20__for_release_force_slot_20(self):
        """the previous holder and the slot are named — the maintainer must know whose test run was cut off (base D13 "It prints the slot and the previous owner"; D16)"""
        result = self.force_release(20)

        output = both_streams(result)
        self.assertIn(OTHER_OWNER, output)
        self.assertTrue(lines_naming(output, 20), output)


# MARK: - R21 · `reap` drops a gone owner's device lease and says so (D10, D16; check 7)

class Reap(AdminPool):

    def test_drops_slot_20s_gone_owners_lease_and_says_so_with_no_devicectl__for_reap(self):
        """the dead holder's phone lease is dropped and reported `owner-gone`, with no `devicectl` and no shutdown (D10; check 7 "`reap` drops a device lease whose owner is gone and says so")"""
        gone_20 = device_lease(owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK)
        self.given_store(self.mine_1, gone_20)

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(both_streams(result), 20, OTHER_OWNER, "owner-gone"), both_streams(result))
        self.assertEqual(([self.mine_1], [], []), (self.stored_leases(), self.devicectl_calls(), self.shutdowns()))


# MARK: - R22 · `init` reads simulators only (D16, A8)

class Init(LeaseTestCase):
    """No spec file. The fake lists the simulator `Example Sim 1`; the device listing holds a phone
    whose own name is `Example Sim 2`, which a prefix of `Example Sim` would match. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID, name="Example Sim 2"))

    def test_adopts_no_device_and_runs_no_devicectl__for_init_prefix_with_a_phone_listed(self):
        """`init` writes the simulator row alone and never asks the device service — a phone in a written spec would be leased to the first `--kind ios-device` (D16 "`init` read[s] simulator rows only … run no `devicectl`"; A8 "`init` lists no attached devices")"""
        result = self.init("--prefix", "Example Sim")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([row(1, "Example Sim 1")], []), (self.written_rows(), self.devicectl_calls()))


if __name__ == "__main__":
    unittest.main()
