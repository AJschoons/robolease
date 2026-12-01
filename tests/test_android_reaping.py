"""Reaping an Android lease (D11). A lease reaped as `owner-gone`, `expired` or `vanished` whose
emulator may be alive is not dropped: `status` and `converge` leave it as it is, and the next
command that finishes abandoned releases stops its emulator and removes it. One whose emulator is
provably gone is dropped by any command and reported with its reason. `robolease-admin release
--force` and `reap` stop an Android slot's emulator; `release --force --no-shutdown` is refused for
one. A held lease whose emulator died is kept while its owner lives (D13).

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
with the fake SDK, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_android import EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE
from tests.lease_harness import (
    ANDROID_SLOT, AVD_2, CLOCK, GONE_PID, OTHER_OWNER, OWNER, SERIAL, SIM_NAME, SIM_SLOT, THIRD_OWNER,
    AndroidTestCase, android_lease, android_row, both_streams, calls_in_short, emulator_record, formats_rows,
    lease, pid_evidence, reaped_by_slot, slot_entry, slot_lines_with, time_limit,
)

THE_STOPS_CALLS = [(SNAPSHOT_SAVE, "5701", SERIAL), (EMU_KILL, "5701", SERIAL), (KILL_SERVER, "5701", None)]
SECOND_SLOT = 12


class ReapingPool(AndroidTestCase):
    """The Formats pool (slot 1 `Example Sim 1` listed and free; slot 11 `Example_AVD_1` listed),
    now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()


# MARK: - R6 · a reaped Android lease is stopped by a finisher, left by status, dropped once its emulator is gone (D11)

class ReapedAndroidLease:
    """Mixed into a `ReapingPool`: `reapable(emulator)` is `session-def`'s held lease on slot 11,
    reapable as `reason`; it is stored with its emulator `self.pid` running."""

    reason = None

    def setUp(self):
        super().setUp()
        self.pid = self.given_running_emulator()
        self.theirs = self.reapable(emulator_record(self.pid))
        self.given_store(self.theirs)

    def test_keeps_the_lease_and_reports_nothing_reaped__for_status_json_while_its_emulator_runs(self):
        """after `status --json` the lease is stored as it was and `reaped` is empty — `status` cannot stop an emulator, and dropping the lease would orphan one holding 6 to 8 GB (D11 "`status` and `converge` leave it as it is and report it under `reaped` only once it is gone"; U2 "the lease is still stored, nothing in `reaped`")"""
        _, status = self.status_json()

        self.assertEqual(([self.theirs], []), (self.stored_leases(), status["reaped"]))

    def test_calls_no_adb_and_leaves_the_emulator_running__for_status_json(self):
        """`status --json` records no `adb` call and the emulator still runs (D14 "`status` calls `emulator -list-avds` and `ps`, and never `adb`"; U2 "no `adb` call") Declared guard: against `status` stopping a reaped emulator, which would make it call `adb` (D14)."""
        self.status_json()

        self.assertEqual(([], True), (self.android.adb_calls(), self.android.is_running(self.pid)))

    def test_saves_kills_and_kills_the_server__for_another_owners_bare_acquire(self):
        """`session-abc`'s bare `acquire` records the stop's calls: the save and `emu kill` on `-P 5701 -s emulator-5600`, then `kill-server` — the lease reached `held`, so it is saved before it ends (D11 "a command that finishes abandoned releases (`acquire`, …) marks it `releasing`, stops it outside the lock and removes it"; D10; U2 "the save, the kill and `kill-server` are recorded")"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(THE_STOPS_CALLS, calls_in_short(self.android.adb_calls()))

    def test_removes_the_lease__for_another_owners_bare_acquire(self):
        """`session-def` holds nothing after `session-abc`'s bare `acquire` (U2 "the lease is gone")"""
        self.acquire(OWNER)

        self.assertEqual([], self.stored_leases_of(OTHER_OWNER))

    def test_drops_the_lease_and_reports_its_reason__for_status_json_when_its_emulator_is_gone(self):
        """with the recorded emulator pid gone, `status --json` drops the lease and reports slot 11, `session-def` and the reason under `reaped` — nothing is left to stop (D11 "One whose emulator is provably gone is dropped by any command, as a simulator lease is"; U2 "The same lease with its emulator provably gone: `status` drops it and reports `owner-gone`")"""
        self.given_store(self.reapable(emulator_record(GONE_PID)))

        _, status = self.status_json()

        self.assertEqual(([], [{"slot": ANDROID_SLOT, "owner": OTHER_OWNER, "reason": self.reason}]),
                         (self.stored_leases(), reaped_by_slot(status)))


class SlotFreeAfterwards:
    """Mixed into a `ReapedAndroidLease` context whose slot 11 is listed."""

    def test_shows_slot_11_free__after_another_owners_bare_acquire(self):
        """a following `status --json` shows slot 11 `free` (U2 "and slot 11 is `free` in a following `status --json`")"""
        self.acquire(OWNER)

        _, status = self.status_json()

        self.assertEqual("free", slot_entry(status, ANDROID_SLOT)["state"])


class OwnerGone(SlotFreeAfterwards, ReapedAndroidLease, ReapingPool):
    reason = "owner-gone"

    def reapable(self, emulator):
        """`session-def`'s lease records pid 999999, which no process has (U2 "A `held` Android lease
        whose owner pid is provably gone")."""
        return android_lease(owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), emulator=emulator, clock=CLOCK)

    def test_keeps_the_lease_and_calls_no_adb__for_converge(self):
        """`robolease-admin converge` leaves the lease stored as it was and records no `adb` call (D11 "`status` and `converge` leave it as it is"; Hotspots "`broker.reap` … with `finishes_abandoned` false (`status`, `converge`, `reserve`)")"""
        self.converge()

        self.assertEqual(([self.theirs], []), (self.stored_leases(), self.android.adb_calls()))


class Expired(SlotFreeAfterwards, ReapedAndroidLease, ReapingPool):
    reason = "expired"

    def reapable(self, emulator):
        """`session-def`'s time limit of 600 s was last renewed 601 s ago (U2 "a time-limit lease
        past its limit")."""
        return android_lease(owner=OTHER_OWNER, evidence=time_limit(600), acquired_at=CLOCK - 601,
                             renewed_at=CLOCK - 601, emulator=emulator)


class Vanished(ReapedAndroidLease, ReapingPool):
    """Slot 12 `Example_AVD_2` on 5602 behind 5702 is in the spec as well, and `-list-avds` prints
    `Example_AVD_2` alone. Slot 11 is then `missing` (D5), so no row asks for it to be `free`."""

    reason = "vanished"

    def setUp(self):
        super().setUp()
        self.given_spec(formats_rows() + [android_row(SECOND_SLOT, AVD_2, 5602, 5702)])
        self.given_avds(AVD_2)

    def reapable(self, emulator):
        """`session-def`'s lease, alive by its time limit, on slot 11 whose AVD is no longer listed
        while slot 12's is (U2 "a `held` lease whose AVD `-list-avds` no longer prints while its
        emulator is alive, beside a second Android row whose AVD is listed (D6)")."""
        return android_lease(owner=OTHER_OWNER, emulator=emulator, clock=CLOCK)


class VanishedRelease(ReapingPool):
    """As `Vanished`'s pool, slot 11's AVD no longer listed; `session-def`'s lease on slot 11 is
    `releasing`, its emulator `self.pid` running: the `release` that marked it was cut short."""

    def setUp(self):
        super().setUp()
        self.given_spec(formats_rows() + [android_row(SECOND_SLOT, AVD_2, 5602, 5702)])
        self.given_avds(AVD_2)
        self.pid = self.given_running_emulator()

    def given_release_marked(self, seconds_ago):
        theirs = android_lease(owner=OTHER_OWNER, state="releasing", releasing_at=CLOCK - seconds_ago,
                               emulator=emulator_record(self.pid), clock=CLOCK)
        self.given_store(theirs)
        return theirs

    def test_stops_its_emulator_and_removes_it__for_another_owners_bare_acquire_once_the_release_is_abandoned(self):
        """marked 121 s ago: `session-abc`'s bare `acquire` records the stop's calls, the emulator has ended and no lease is left — an Android lease's emulator is stopped on every path that ends the lease (D11 "Every path that ends an Android lease stops its emulator when the recorded pid is not provably gone"; 001's D13 for the 120 s)"""
        self.given_release_marked(121)

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((THE_STOPS_CALLS, False, []),
                         (calls_in_short(self.android.adb_calls()), self.android.is_running(self.pid),
                          self.stored_leases_of(OTHER_OWNER)))

    def test_keeps_the_lease_and_reports_nothing_reaped__for_status_json_while_its_release_runs(self):
        """marked 10 s ago: `status --json` leaves the lease as it was and reports nothing under `reaped` — its release may still be stopping the emulator (D11 "`status` and `converge` leave it as it is and report it under `reaped` only once it is gone")"""
        theirs = self.given_release_marked(10)

        _, status = self.status_json()

        self.assertEqual(([theirs], []), (self.stored_leases(), status["reaped"]))


# MARK: - R9 · a held lease whose emulator died is kept while its owner lives (D13)

class HeldLeaseWhoseEmulatorDied(ReapingPool):
    """`session-def` holds slot 11, alive by its time limit; its recorded emulator pid is gone."""

    def setUp(self):
        super().setUp()
        self.theirs = android_lease(owner=OTHER_OWNER, emulator=emulator_record(GONE_PID), clock=CLOCK)
        self.given_store(self.theirs)

    def test_keeps_the_lease__for_another_owners_bare_acquire(self):
        """`session-abc`'s bare `acquire` leaves `session-def`'s lease as it was — its owner's next `acquire` starts the emulator again (D13 "If that lease is `held` and its emulator is provably gone, the same call starts it again"; A8 "A held lease whose emulator died is kept … The alternative reaps the lease") Declared guard: against reaping a held lease because its emulator died while its owner lives (A8)."""
        self.acquire(OWNER)

        self.assertEqual([self.theirs], self.stored_leases_of(OTHER_OWNER))


# MARK: - R7 · robolease-admin on an Android slot: release --force stops it, --no-shutdown is refused, reap stops it (D11)

class ForceReleaseAndroidSlot(ReapingPool):
    """`session-def` holds slot 11, alive by its time limit, its emulator `self.pid` running."""

    def setUp(self):
        super().setUp()
        self.pid = self.given_running_emulator()
        self.theirs = android_lease(owner=OTHER_OWNER, emulator=emulator_record(self.pid), clock=CLOCK)
        self.given_store(self.theirs)

    def test_saves_kills_and_kills_the_server__for_release_force_slot_11(self):
        """`robolease-admin release --force --slot 11` records the stop's calls: the save, `emu kill`, then `kill-server` (D11 "Every path that ends an Android lease stops its emulator …: … `release --force`"; D10; U2 "`release --force --slot 11` on a held lease: the stop's calls")"""
        result = self.force_release(ANDROID_SLOT)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(THE_STOPS_CALLS, calls_in_short(self.android.adb_calls()))

    def test_names_the_previous_owner_and_removes_the_lease__for_release_force_slot_11(self):
        """its output carries `session-def`, and no lease is left (U2 "the previous owner printed"; D19 "`release --force` work on an Android slot") Declared guard: against the force release of an emulator slot dropping the holder from its line or keeping the lease."""
        result = self.force_release(ANDROID_SLOT)

        self.assertIn(OTHER_OWNER, both_streams(result))
        self.assertEqual([], self.stored_leases())

    def test_exits_2_naming_the_flag_and_the_kind__for_release_force_slot_11_no_shutdown(self):
        """`release --force --slot 11 --no-shutdown` exits 2, standard error carrying `--no-shutdown` and `android-emulator` — the caller would ask for a running emulator with no lease and get one that blocks the slot (D11 "refused for an emulator, exit 2 with the flag and the kind named on standard error … and on `release --force` for an Android slot"; U2 "With `--no-shutdown`: exit 2")"""
        result = self.force_release(ANDROID_SLOT, "--no-shutdown")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("--no-shutdown", result.stderr)
        self.assertIn("android-emulator", result.stderr)

    def test_leaves_the_store_and_the_emulator_as_they_were_with_no_adb_call__for_release_force_slot_11_no_shutdown(self):
        """the store is not rewritten, no `adb` call is recorded and the emulator still runs (D11 "and the store unchanged"; U2 "no call, the lease as it was")"""
        before = self.store_snapshot()

        self.force_release(ANDROID_SLOT, "--no-shutdown")

        self.assertEqual(before, self.store_snapshot())
        self.assertEqual(([], True), (self.android.adb_calls(), self.android.is_running(self.pid)))

    def test_takes_slot_1_back_without_a_shutdown_and_keeps_slot_11__for_release_force_slot_1_no_shutdown(self):
        """on the simulator slot the flag still works: exit 0, slot 1's lease gone with no `simctl shutdown`, slot 11's lease and emulator untouched (U2 "on a simulator slot the flag works as at the base")"""
        self.given_store(lease(SIM_SLOT, SIM_NAME, 1, owner=THIRD_OWNER, clock=CLOCK), self.theirs)

        result = self.force_release(SIM_SLOT, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.theirs], [], [], True),
                         (self.stored_leases(), self.shutdowns(), self.android.adb_calls(),
                          self.android.is_running(self.pid)))


class ReapAnOwnerGoneAndroidLease(ReapingPool):
    """`session-def`'s held lease on slot 11 records pid 999999, which no process has; its emulator
    `self.pid` is running."""

    def setUp(self):
        super().setUp()
        self.pid = self.given_running_emulator()
        self.given_store(android_lease(owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID),
                                       emulator=emulator_record(self.pid), clock=CLOCK))

    def test_saves_kills_and_kills_the_server__for_reap(self):
        """`robolease-admin reap` records the stop's calls: the save, `emu kill`, then `kill-server` (D11 "This changes 003's D14 for an emulator: `reap` stops one"; U2 "`reap` with the owner-gone lease: the stop's calls")"""
        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(THE_STOPS_CALLS, calls_in_short(self.android.adb_calls()))

    def test_prints_slot_11_the_owner_and_owner_gone__for_reap(self):
        """a line of its output carries slot 11, `session-def` and `owner-gone` (U2 "its line carries slot 11, the owner and `owner-gone`")"""
        result = self.reap()

        self.assertTrue(slot_lines_with(both_streams(result), ANDROID_SLOT, OTHER_OWNER, "owner-gone"),
                        both_streams(result))


if __name__ == "__main__":
    unittest.main()
