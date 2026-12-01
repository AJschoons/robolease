"""A start nobody finishes (D12): a `starting` lease whose `starting_at` is more than 300 seconds
old is abandoned, reason `start-abandoned`, handled as D11's reaped lease and stopped by `SIGKILL`
only. At 300 seconds or less it is untouched.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
with the fake SDK, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`; a lease's age
is `CLOCK` less its `starting_at`."""
import unittest

from tests.fake_android import KILL_SERVER
from tests.lease_harness import (
    ANDROID_SLOT, CLOCK, GONE_PID, OTHER_OWNER, OWNER, AndroidTestCase, android_lease, both_streams,
    calls_in_short, emulator_record, reaped_by_slot, slot_lines_with,
)


def starting_lease(emulator, age):
    """`session-def`'s lease on slot 11, `starting` since `age` seconds before CLOCK, alive by its
    time limit."""
    return android_lease(owner=OTHER_OWNER, state="starting", starting_at=CLOCK - age, acquired_at=CLOCK - age,
                         renewed_at=CLOCK - age, emulator=emulator)


class StartingLeasePool(AndroidTestCase):
    """The Formats pool, now = CLOCK; `session-def`'s lease on slot 11 is `starting`, `age` seconds
    old, its emulator `self.pid` running."""

    age = None

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()
        self.pid = self.given_running_emulator()
        self.theirs = starting_lease(emulator_record(self.pid), self.age)
        self.given_store(self.theirs)


# MARK: - R8 · a start more than 300 seconds old is abandoned and stopped by SIGKILL only (D12)

class AbandonedStart(StartingLeasePool):
    age = 301

    def test_ends_the_emulator_by_sigkill__for_another_owners_bare_acquire(self):
        """`session-abc`'s bare `acquire` ends the emulator by `SIGKILL` — an emulator left by a start nobody finished holds its AVD and 6 to 8 GB (D12 "handled as D11's reaped lease, stopped by `SIGKILL` only"; U2 "the process has ended by signal")"""
        self.acquire(OWNER)

        self.assertTrue(self.has_ended_by_sigkill(self.pid))

    def test_sends_kill_server_alone_with_no_save_and_no_emu_kill__for_another_owners_bare_acquire(self):
        """the only adb call is `kill-server` on 5701 — the device never came up, so it is never saved (D12 "stopped by `SIGKILL` only"; D10 "For a lease that never reached `held`: `SIGKILL` only. Then `adb -P <S> kill-server`"; U2 "no `snapshot save`")"""
        self.acquire(OWNER)

        self.assertEqual([(KILL_SERVER, "5701", None)], calls_in_short(self.android.adb_calls()))

    def test_removes_the_lease__for_another_owners_bare_acquire(self):
        """`session-def` holds nothing afterwards (U2 "the lease is gone")"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases_of(OTHER_OWNER))

    def test_prints_slot_11_the_owner_and_start_abandoned__for_reap(self):
        """`robolease-admin reap` prints a line carrying slot 11, `session-def` and `start-abandoned` (D12 "reason `start-abandoned`"; U2 "`robolease-admin reap` on the same store prints slot 11, the owner and `start-abandoned`")"""
        result = self.reap()

        self.assertTrue(slot_lines_with(both_streams(result), ANDROID_SLOT, OTHER_OWNER, "start-abandoned"),
                        both_streams(result))

    def test_keeps_the_lease_and_its_emulator_and_reports_nothing_reaped__for_status_json(self):
        """`status --json` leaves the lease as it was, its emulator running, and `reaped` empty (D12 "handled as D11's reaped lease"; D11 "`status` and `converge` leave it as it is and report it under `reaped` only once it is gone")"""
        _, status = self.status_json()

        self.assertEqual(([self.theirs], [], True),
                         (self.stored_leases(), status["reaped"], self.android.is_running(self.pid)))

    def test_drops_the_lease_and_reports_start_abandoned__for_status_json_when_its_emulator_is_gone(self):
        """with the recorded emulator pid gone, `status --json` drops the lease and reports slot 11, `session-def` and `start-abandoned` under `reaped` (D11 "One whose emulator is provably gone is dropped by any command"; D14 "`reaped` may carry `start-abandoned`")"""
        self.given_store(starting_lease(emulator_record(GONE_PID), self.age))

        _, status = self.status_json()

        self.assertEqual(([], [{"slot": ANDROID_SLOT, "owner": OTHER_OWNER, "reason": "start-abandoned"}]),
                         (self.stored_leases(), reaped_by_slot(status)))


# MARK: - R8 · a start 300 seconds old or less is untouched (D12)

class StartNotYetAbandoned:
    """Mixed into a `StartingLeasePool` whose `age` is 300 or less."""

    def test_leaves_the_starting_lease_and_its_emulator_with_no_adb_call__for_another_owners_bare_acquire(self):
        """`session-abc`'s bare `acquire` leaves the lease as it was and its emulator running, with no `adb` call — that start may still finish (D12 "more than 300 seconds old is abandoned"; U2 "At 299 seconds: untouched")"""
        self.acquire(OWNER)

        self.assertEqual(([self.theirs], True, []),
                         (self.stored_leases_of(OTHER_OWNER), self.android.is_running(self.pid),
                          self.android.adb_calls()))


class StartOf299Seconds(StartNotYetAbandoned, StartingLeasePool):
    age = 299


class StartOf300Seconds(StartNotYetAbandoned, StartingLeasePool):
    age = 300


if __name__ == "__main__":
    unittest.main()
