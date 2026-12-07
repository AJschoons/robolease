"""The maintainer's verbs with an `android-device` row (robolease-014 D4, D9, D10, D14; U1 check 12):
`converge`, `converge --apply` and `converge --check` plan, create and count exactly what they do
without slot 30, and `init` adopts no phone; `reserve`, `unreserve`, `release --force` and `reap`
work on slot 30 as on any slot. None of them runs `adb` or reads the default server's listing.

Every command runs as `bin/robolease-admin` or `bin/robolease` under `tests.support.scratch_env`,
set up by `tests/android_device_pool.py`, against the fake default adb server and the fake SDK. Now
is the clock seam, `CLOCK`."""
import unittest

from tests.android_device_pool import (
    PHONE_NAME, PHONE_SERIAL, AndroidDeviceTestCase, phone_lease, phone_row,
)
from tests.fake_adb_server import usb_line
from tests.lease_harness import (
    CLOCK, CREATE_LINE, GONE_PID, OTHER_OWNER, OWNER, RUNTIME_ID, SIM_NAME, TYPE_ID, both_streams, lease,
    lines_naming, lines_with, pid_evidence, reservation, row, sim, slot_lines_with,
)

# 0.000001 × 10⁹ = 1,000 bytes: slot 1's 5,000-byte folder is over it (`test_converge_size`).
THOUSAND_BYTES_GB = 0.000001
SLOT_1_BYTES = 5000


class AdminPool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed booted; slot 30 `Example Phone`, listed `device`. No store until a
    test seeds one. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_phone_pool(sim_state="Booted")
        self.mine_1 = lease(1, SIM_NAME, 1, owner=OWNER, clock=CLOCK)
        self.theirs_30 = phone_lease(owner=OTHER_OWNER, clock=CLOCK)

    def assertNothingReserved(self):
        self.assertIn(self.stored_reservations(), (None, []))

    def assertTouchedNothingAndroid(self):
        """No `adb` call, no `emulator` call, no `simctl shutdown`, no connection to the server."""
        self.assertEqual(([], [], [], 0), (self.adb_calls(), self.android.emulator_calls(), self.shutdowns(),
                                           self.connections()))


# MARK: - R16 · `reserve` and `unreserve` work on slot 30 (D14; check 12)

class Reserve(AdminPool):

    def test_stores_slot_30s_reservation_and_touches_nothing_android__for_reserve_slot_30(self):
        """slot 30 is reserved in the base's shape, and neither the phone nor the server is reached (D14 "`reserve` … work on a device slot"; D4 "fetched only … by `status` and by an `acquire` or `run`")"""
        result = self.reserve(30)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([reservation(30, None, CLOCK)], self.stored_reservations())
        self.assertTouchedNothingAndroid()

    def test_exits_3_leasing_nothing__for_acquire_slot_30_when_slot_30_is_reserved(self):
        """a reserved phone is never granted to a request (D14; check 12 "`reserve --slot 30` then `acquire --slot 30` is exit 3")"""
        self.given_store(reservations=[reservation(30, None, CLOCK)])

        result = self.acquire(OWNER, "--slot", "30")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_exits_3_naming_session_def_and_reserving_nothing__for_reserve_slot_30_held_by_b(self):
        """a held phone is not reserved from under its holder, and the holder is named, as for any slot (D14 "`reserve` … work on a device slot, by D9 and D10")"""
        self.given_store(self.theirs_30)

        result = self.reserve(30)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertIn(OTHER_OWNER, both_streams(result))
        self.assertNothingReserved()
        self.assertEqual([self.theirs_30], self.stored_leases())


class Unreserve(AdminPool):

    def test_removes_slot_30s_reservation_and_touches_nothing_android__for_unreserve_slot_30(self):
        """`unreserve` frees the phone's slot (D14; check 12 "`unreserve` frees it")"""
        self.given_store(reservations=[reservation(30, None, CLOCK)])

        result = self.unreserve("--slot", "30")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNothingReserved()
        self.assertTouchedNothingAndroid()


# MARK: - R16 · `release --force` on slot 30 removes the lease and runs nothing (D10, D14; check 12)

class ForceRelease(AdminPool):

    def setUp(self):
        super().setUp()
        self.given_store(self.mine_1, self.theirs_30)

    def test_removes_slot_30s_lease_and_touches_nothing_android__for_release_force_slot_30(self):
        """the lease is taken back and nothing is run — the base's emulator stop would run `adb -P 5037 kill-server` on the server every tool shares (D10 "`release --force` … removes it under the lock and runs nothing"; check 12 "removes `a`'s lease with no `adb` call")"""
        result = self.force_release(30)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.mine_1], self.stored_leases())
        self.assertTouchedNothingAndroid()

    def test_removes_slot_30s_lease_and_touches_nothing_android__for_release_force_slot_30_no_shutdown(self):
        """the same with `--no-shutdown`, which an emulator slot refuses and a phone slot accepts (D10 "`--no-shutdown` is accepted and changes nothing for it"; check 12 "with or without `--no-shutdown`")"""
        result = self.force_release(30, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.mine_1], self.stored_leases())
        self.assertTouchedNothingAndroid()

    def test_prints_session_def_and_slot_30__for_release_force_slot_30(self):
        """the previous holder and the slot are named, as for any slot (D14 "`release --force` work[s] on a device slot")"""
        result = self.force_release(30)

        output = both_streams(result)
        self.assertIn(OTHER_OWNER, output)
        self.assertTrue(lines_naming(output, 30), output)


# MARK: - R16 · `reap` drops a gone owner's phone lease and says so (D9, D14; check 12)

class Reap(AdminPool):

    def test_drops_slot_30s_gone_owners_lease_says_so_and_touches_nothing_android__for_reap(self):
        """the dead holder's phone lease is dropped and reported `owner-gone`, with nothing run (D9; D10 "reaping removes it … and runs nothing"; check 12 "`reap` drops a device lease whose owner is gone")"""
        gone_30 = phone_lease(owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK)
        self.given_store(self.mine_1, gone_30)

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(both_streams(result), 30, OTHER_OWNER, "owner-gone"), both_streams(result))
        self.assertEqual([self.mine_1], self.stored_leases())
        self.assertTouchedNothingAndroid()


# MARK: - R16 · converge reads no phone row: slot 30 changes nothing it plans, creates or counts (D14; check 12)

class DriftedPool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1` listed, its folder over `bloat_gb`; slot 2 `Example Sim 2` missing, so
    there is one row to create and one oversized device; a simulator named `Example Phone`, slot 30's
    label, listed on the pool's model and runtime; the server lists the phone. `given_spec_with_phone`
    and `given_spec_without_phone` write the two specs the tests compare. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        data = self.given_device_folder(1, SLOT_1_BYTES)
        self.given_devices(sim(SIM_NAME, 1, data_path=data), sim(PHONE_NAME, 7))
        self.given_listed(usb_line(PHONE_SERIAL))

    def given_spec_without_phone(self):
        self.given_spec([row(1, SIM_NAME), row(2, "Example Sim 2")], bloat_gb=THOUSAND_BYTES_GB)

    def given_spec_with_phone(self):
        self.given_spec([row(1, SIM_NAME), row(2, "Example Sim 2"), phone_row()], bloat_gb=THOUSAND_BYTES_GB)

    @staticmethod
    def outcome(result):
        return result.returncode, result.stdout, result.stderr


class ConvergeIgnoresThePhoneRow(DriftedPool):

    def test_prints_and_exits_as_for_the_spec_without_slot_30__for_a_dry_run(self):
        """the dry run's plan, sizes and exit status are the same with slot 30 as without it, and nothing Android is reached (D14 "`converge` … read[s] no `android-device` row: it is never created, deleted, counted as drift or adopted"; check 12 "plan … exactly what they do without it")"""
        self.given_spec_without_phone()
        without_phone = self.converge()
        self.assertTrue(lines_with(without_phone.stdout, "Example Sim 2", kind=CREATE_LINE), without_phone.stdout)
        self.given_spec_with_phone()

        with_phone = self.converge()

        self.assertEqual(self.outcome(without_phone), self.outcome(with_phone))
        self.assertEqual(([], 0), (self.adb_calls(), self.connections()))

    def test_prints_and_exits_as_for_the_spec_without_slot_30__for_check(self):
        """`--check` counts the same drift with slot 30 as without it — a phone row is never drift (D14 "counted as drift"; check 12 "count exactly what they do without it")"""
        self.given_spec_without_phone()
        without_phone = self.converge("--check")
        self.assertEqual(1, without_phone.returncode, without_phone.stdout)
        self.given_spec_with_phone()

        with_phone = self.converge("--check")

        self.assertEqual(self.outcome(without_phone), self.outcome(with_phone))
        self.assertEqual(([], 0), (self.adb_calls(), self.connections()))

    def test_creates_only_example_sim_2_and_deletes_nothing__for_apply_with_slot_30(self):
        """`--apply` creates the missing simulator row alone: nothing for slot 30, no AVD, and the simulator carrying its label is not deleted (D14 "never created, deleted"; check 12 "`converge --apply` … create exactly what they do without it")"""
        self.given_spec_with_phone()

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["Example Sim 2", TYPE_ID, RUNTIME_ID]], self.creates())
        self.assertEqual([], self.deletes())
        self.assertEqual(([], [], 0), (self.adb_calls(), self.android.emulator_calls(), self.connections()))


class ConvergedPool(AndroidDeviceTestCase):

    def test_prints_nothing_and_exits_0__for_check_on_converged_simulators_with_slot_30(self):
        """a converged simulator pool is silent under `--check` with slot 30 in the spec — a phone row read as drift would nag on every session start (D14 "counted as drift"; check 12)"""
        self.given_clock(CLOCK)
        self.given_spec([row(1, SIM_NAME), row(2, "Example Sim 2"), phone_row()])
        self.given_devices(sim(SIM_NAME, 1), sim("Example Sim 2", 2))
        self.given_listed(usb_line(PHONE_SERIAL))

        result = self.converge("--check")

        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))
        self.assertEqual(0, self.connections())


# MARK: - R16 · `init` adopts no phone (D14)

class Init(AndroidDeviceTestCase):
    """No spec file. The fake `xcrun` lists `Example Sim 1`; the fake server lists a phone. Now = CLOCK."""

    def test_writes_the_simulator_row_alone_and_connects_to_no_adb_server__for_init_prefix(self):
        """`init` writes the simulator's row and never asks the default server — a phone in a written spec would be leased to the first `--kind android-device` (D14 "`init` read[s] no `android-device` row: it is never … adopted")"""
        self.given_clock(CLOCK)
        self.given_devices(sim(SIM_NAME, 1))
        self.given_listed(usb_line(PHONE_SERIAL))

        result = self.init("--prefix", "Example Sim")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([row(1, SIM_NAME)], 0), (self.written_rows(), self.connections()))


if __name__ == "__main__":
    unittest.main()
