"""Stops that will not end (D10). For a lease that reached `held`: `snapshot save`, `emu kill`, a
wait for the recorded pid to end, then `SIGKILL` to that pid if it has not, and only while its start
time still reads as recorded; then `kill-server`. Each `adb` call has a limit, and one whole stop
ends inside 120 seconds. For a lease that never reached `held`: `SIGKILL` only, then `kill-server`.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
with the fake SDK, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`. The stop's
limits are set short through their seams where a class says so: the exit wait (60 s in use), each
`adb` call's limit, and the whole stop's (120 s)."""
import time
import unittest

from tests.fake_android import EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE
from tests.lease_harness import (
    ANDROID_SLOT, CLOCK, OTHER_EMULATOR_STARTED, OTHER_OWNER, OWNER, SERIAL, AndroidTestCase, android_lease,
    calls_in_short, emulator_record,
)

THE_STOPS_CALLS = [(SNAPSHOT_SAVE, "5701", SERIAL), (EMU_KILL, "5701", SERIAL), (KILL_SERVER, "5701", None)]
QUICK_EXIT_WAIT = 1
QUICK_ADB_LIMIT = 2
QUICK_STOP_LIMIT = 2
# Each `adb` call may take this long, so a stop that ends within WHOLE_STOP_BOUND_SECONDS was cut
# short by the whole stop's limit and by nothing else.
LONG_ADB_LIMIT = 20
WHOLE_STOP_BOUND_SECONDS = 10


class HeldStopPool(AndroidTestCase):
    """The Formats pool, now = CLOCK; `session-abc` holds slot 11, its emulator `self.pid` running
    on 5600 behind server 5701."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()
        self.mine, self.pid = self.given_held_android_lease(OWNER)
        self.given_store(self.mine)


# MARK: - R4 · an emulator that outlives `emu kill` is ended by SIGKILL after the wait (D10)

class EmuKillLeavesItRunning(HeldStopPool):
    """`emu kill` is answered but the fake emulator stays up; the exit wait is 1 s."""

    def setUp(self):
        super().setUp()
        self.android.emu_kill_leaves_running()
        self.given_stop_exit_wait(QUICK_EXIT_WAIT)

    def test_ends_the_emulator_by_sigkill__for_release_when_emu_kill_leaves_it_running(self):
        """the emulator has ended by `SIGKILL` when `release` exits — an emulator left running holds 6 to 8 GB and blocks the slot's next start (D10 "then a wait of up to 60 seconds for the recorded pid to end, then `SIGKILL` to that pid if it has not"; U2 "the process is ended by signal") Declared guard, red at red only by a hang: against a stop leaving running an emulator that outlived `emu kill`."""
        self.release(OWNER)

        self.assertTrue(self.has_ended_by_sigkill(self.pid))

    def test_saves_sends_emu_kill_then_kills_the_server__for_release_when_emu_kill_leaves_it_running(self):
        """the adb calls are still the save, `emu kill`, then `kill-server` (D10 "Then `adb -P <S> kill-server`"; U2 "`kill-server` follows") Declared guard, red at red only by a hang: against a stop that skips `kill-server` after its `SIGKILL`."""
        self.release(OWNER)

        self.assertEqual(THE_STOPS_CALLS, calls_in_short(self.android.adb_calls()))

    def test_removes_the_lease_and_exits_0__for_release_when_emu_kill_leaves_it_running(self):
        """exit 0 and no lease left (U2 "the lease is removed") Declared guard, red at red only by a hang: against a stop that waits past its exit wait."""
        result = self.release(OWNER)

        self.assertEqual((0, []), (result.returncode, self.stored_leases()), result.stderr)


class PidNowAnotherProcess(HeldStopPool):
    """`emu kill` leaves the fake emulator up, the exit wait is 1 s, and the fake `ps` now reports
    another start time for the recorded pid."""

    def setUp(self):
        super().setUp()
        self.android.emu_kill_leaves_running()
        self.given_stop_exit_wait(QUICK_EXIT_WAIT)
        self.ps.set_start(self.pid, OTHER_EMULATOR_STARTED)

    def test_sends_no_signal__for_release_when_the_recorded_pid_reads_another_start_time(self):
        """the process on that pid is still running when `release` exits — a pid whose start time differs belongs to another process, which must never be killed (D10 "A signal is sent only to a pid whose start time still reads as recorded"; U2 "no signal is sent (the process is still running after `release` exits)")"""
        self.release(OWNER)

        self.assertTrue(self.android.is_running(self.pid))

    def test_removes_the_lease_and_exits_0__for_release_when_the_recorded_pid_reads_another_start_time(self):
        """exit 0 and no lease left (U2 "and the lease is removed") Declared guard: against a stop that sends no signal leaving its lease stored."""
        result = self.release(OWNER)

        self.assertEqual((0, []), (result.returncode, self.stored_leases()), result.stderr)


# MARK: - R4 · each adb call has a limit, and emu kill follows a save cut short by it (D10)

class SaveRunsPastItsLimit(HeldStopPool):
    """The fake's `snapshot save` never answers; each `adb` call's limit is 2 s."""

    def setUp(self):
        super().setUp()
        self.android.block(SNAPSHOT_SAVE)
        self.given_adb_limit(QUICK_ADB_LIMIT)

    def test_sends_emu_kill_then_kills_the_server__for_release_when_the_save_runs_past_its_limit(self):
        """after the save is given up, `emu kill` and then `kill-server` are still sent — a hung save must not leave the emulator running (D10 "Each `adb` call has a limit"; U2 "The save blocked past its limit, set short by its seam: `emu kill` still follows") Declared guard, red at red only by a hang: against a save that ran out of time ending the stop before `emu kill`."""
        self.release(OWNER)

        self.assertEqual(THE_STOPS_CALLS, calls_in_short(self.android.adb_calls()))

    def test_ends_the_emulator_by_emu_kill_and_removes_the_lease__for_release_when_the_save_runs_past_its_limit(self):
        """the emulator ends on the `emu kill`, exit 0, and no lease is left (D10 "then `emu kill`"; D11 "An emulator lives as long as its lease") Declared guard, red at red only by a hang: against the save outliving its own limit."""
        result = self.release(OWNER)

        self.assertEqual((0, []), (result.returncode, self.stored_leases()), result.stderr)
        self.assertEqual((False, EMU_KILL), (self.android.is_running(self.pid), self.android.ended_by(self.pid)))


# MARK: - R4 · one whole stop, kill-server included, ends inside its limit (D10)

class WholeStopRunsOutOfTime(HeldStopPool):
    """The whole stop's limit is 2 s and each `adb` call's 20 s; the fake's `snapshot save` and
    `kill-server` never answer."""

    def setUp(self):
        super().setUp()
        self.given_stop_limit(QUICK_STOP_LIMIT)
        self.given_adb_limit(LONG_ADB_LIMIT)
        self.android.block(SNAPSHOT_SAVE)
        self.android.block(KILL_SERVER)

    def test_exits_0_inside_the_whole_stops_limit__for_release_when_the_save_and_kill_server_hang(self):
        """`release` exits 0 within 10 s, well under one 20 s `adb` limit — a stop longer than 120 s outlives `releasing`'s abandon limit, and another command starts a second stop of the same emulator (D10 "Each `adb` call has a limit, and one whole stop ends inside 120 seconds"; "120 seconds is `broker.RELEASE_ABANDONED_AFTER_SECONDS`") (assumed Q1) Declared guard, red at red only by a hang: against `kill-server` running past the whole stop's limit."""
        began = time.monotonic()

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertLess(time.monotonic() - began, WHOLE_STOP_BOUND_SECONDS)

    def test_ends_the_emulator__for_release_when_the_stop_runs_out_of_time(self):
        """the emulator has ended when `release` exits, though the save never answered — the lease is gone, so its emulator must be too (D10 "then `SIGKILL` to that pid if it has not"; D11 "An emulator lives as long as its lease") Declared guard, red at red only by a hang: against a stop out of time leaving the emulator running."""
        self.release(OWNER)

        self.assertTrue(self.has_ended(self.pid))


# MARK: - R5 · a lease that never reached held is stopped by SIGKILL only (D10)

class NeverReachedHeld(AndroidTestCase):
    """The Formats pool, now = CLOCK; `session-def`'s lease on slot 11 is `starting`, 10 s old, its
    emulator `self.pid` running."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()
        self.pid = self.given_running_emulator()
        self.given_store(android_lease(owner=OTHER_OWNER, state="starting", starting_at=CLOCK - 10,
                                       acquired_at=CLOCK - 10, renewed_at=CLOCK - 10,
                                       emulator=emulator_record(self.pid)))

    def test_ends_the_emulator_by_sigkill__for_release_force_of_a_starting_lease(self):
        """`robolease-admin release --force --slot 11` ends the emulator by `SIGKILL` (D10 "For a lease that never reached `held`: `SIGKILL` only"; U2 "A `starting` lease with a live emulator, force released: the process ended by signal")"""
        self.force_release(ANDROID_SLOT)

        self.assertTrue(self.has_ended_by_sigkill(self.pid))

    def test_sends_kill_server_alone__for_release_force_of_a_starting_lease(self):
        """the only adb call is `kill-server` on 5701: no `snapshot save`, no `emu kill` — a snapshot of a device that never came up may never quick-boot again (D10 "`SIGKILL` only. Then `adb -P <S> kill-server`"; U2 "no `snapshot save` call"; findings Q6)"""
        self.force_release(ANDROID_SLOT)

        self.assertEqual([(KILL_SERVER, "5701", None)], calls_in_short(self.android.adb_calls()))

    def test_removes_the_lease_and_exits_0__for_release_force_of_a_starting_lease(self):
        """exit 0 and no lease left (D11 "Every path that ends an Android lease stops its emulator … `release --force`") Declared guard: against a stop that ends by `SIGKILL` alone leaving its lease stored."""
        result = self.force_release(ANDROID_SLOT)

        self.assertEqual((0, []), (result.returncode, self.stored_leases()), result.stderr)


if __name__ == "__main__":
    unittest.main()
