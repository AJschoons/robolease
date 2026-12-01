"""An Android run whose start does not finish (D16, with D8, D9 and D12): one failed start stops every
emulator the run started, removes its leases and is exit 6 before the command starts; `--wait` does
not retry it; a signal during a start ends the run as 128 + N. Each lease's `starting_at` is stamped
again when its own start begins, so a slow first start does not leave the second lease to be reaped
as an abandoned start.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK, set up
by `tests/lease_harness.py`, on the real clock. D8's poll is 0.05 s through its seam, and the start,
`adb`, stop and exit-wait limits are short through theirs, except where a test blocks the boot poll.
The pool: slot 1 `Example Sim 1`; slot 11 `Example_AVD_1` on console port 5600 behind adb server
5701; slot 12 `Example_AVD_2` on 5602 behind 5702; all listed and free."""
import signal
import time
import unittest

from tests.fake_android import BOOT_COMPLETED, EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE, START_SERVER
from tests.lease_harness import AVD_2, OTHER_OWNER, AndroidRunTestCase, both_streams, lines_naming, run_owner

# Seconds: a blocked boot poll must outlast every step a test takes before it lets the poll go.
BLOCKED_POLL_LIMIT = 120
# Well under the 30 seconds `--wait 30` would spend in the queue.
NO_WAIT_BOUND_SECONDS = 15
# D12's 300 seconds, set short through its seam. The first start is held for FIRST_START_SECONDS, so
# its own lease is not abandoned at its confirm; another owner's `acquire` then runs once the grant
# is more than SHORT_ABANDONED_AGE + 2 seconds old: past the age counted from the grant, inside it
# counted from the second start's beginning.
SHORT_ABANDONED_AGE = 8
FIRST_START_SECONDS = 4


class TwoAndroidRows(AndroidRunTestCase):

    def setUp(self):
        super().setUp()
        self.given_two_android_rows()


# MARK: - R5 · one failed start: every emulator the run started is stopped, no lease is left, exit 6 (D16, D9)

class SecondStartFails(TwoAndroidRows):
    """The emulator on console port 5602 (slot 12's) exits 1 at once when started."""

    def setUp(self):
        super().setUp()
        self.android.exit_at_once_on(5602, 1)

    def run_two(self, *args):
        return self.run_android("--devices", "2", *args, "--", *self.probe.command())

    def test_exits_6_and_never_starts_the_command__when_the_second_emulator_exits_on_start(self):
        """a device that did not start is exit 6, and the command never runs without its devices (D16 "one failed start … is exit 6, which 002's D13 gains"; U3 "exit 6, the probe never started")"""
        result = self.run_two()

        self.assertEqual((6, False), (result.returncode, self.probe.has_started()), result.stderr)

    def test_names_slot_12_example_avd_2_and_its_log_on_standard_error__when_the_second_emulator_exits_on_start(self):
        """standard error carries the failed start's slot, AVD and log path — the person cannot tell which device to look at otherwise (D9 "exits 6 with the slot, the AVD name and the log's path on standard error")"""
        result = self.run_two()

        self.assertEqual(6, result.returncode, result.stderr)
        self.assertTrue(lines_naming(result.stderr, 12), result.stderr)
        self.assertIn(AVD_2, result.stderr)
        self.assertIn(str(self.emulator_log(12)), result.stderr)

    def test_stops_the_first_emulator_with_a_save_a_kill_and_kill_server__when_the_second_exits_on_start(self):
        """slot 11's lease reached `held`, so its emulator is stopped by D10, save first, and has ended on the `emu kill` (D16 "one failed start stops every emulator the run started"; Language "Stop: Saving a leased slot's snapshot and ending its emulator (D10)"; D10 "For a lease that reached `held`: … snapshot save … then `emu kill`"; U3 "the first emulator stopped")"""
        self.run_two()

        first = self.android.launched_pids()[0]
        self.assertEqual(([(SNAPSHOT_SAVE, "5701", "emulator-5600"), (EMU_KILL, "5701", "emulator-5600"),
                           (KILL_SERVER, "5701", None)], EMU_KILL),
                         (self.stop_calls_on("5701"), self.android.ended_by(first)))

    def test_saves_nothing_on_slot_12_and_kills_its_server__when_its_emulator_exits_on_start(self):
        """the failed start is never saved and its slot's adb server is killed (D9 "never saved, the lease is removed and the slot's adb server killed")"""
        self.run_two()

        self.assertEqual([(KILL_SERVER, "5702", None)], self.stop_calls_on("5702"))

    def test_leaves_no_lease__when_the_second_emulator_exits_on_start(self):
        """neither lease is left — a lease left behind would hold a slot nobody uses (D16 "removes its leases"; U3 "no lease left")"""
        self.run_two()

        self.assertEqual([], self.stored_leases())

    def test_exits_6_within_15_seconds__for_wait_30_when_the_second_emulator_exits_on_start(self):
        """a run with `--wait` does not wait out a failed start (D9 "`--wait` does not retry it"; A4 "`--wait` never retries a failed start")"""
        started = time.monotonic()

        result = self.run_two("--wait", "30")

        self.assertEqual((6, True), (result.returncode, time.monotonic() - started < NO_WAIT_BOUND_SECONDS),
                         result.stderr)


# MARK: - R5 · a signal during a run's start ends it as a failed start, exit 128 + N (D9)

class SigtermDuringTheFirstStart(TwoAndroidRows):
    """`run --kind android-emulator --devices 2` is blocked in slot 11's boot poll, its emulator up,
    when the test sends the wrapper `SIGTERM`."""

    def setUp(self):
        super().setUp()
        self.given_adb_limit(BLOCKED_POLL_LIMIT)
        self.given_start_limit(BLOCKED_POLL_LIMIT)
        self.android.block(BOOT_COMPLETED)
        self.process = self.start_run_android("--devices", "2", "--", *self.probe.command())
        self.wait_until_sdk_blocked(BOOT_COMPLETED, self.process)
        self.pid = self.started_emulator_pid()
        self.send(self.process, signal.SIGTERM)

    def test_exits_143_and_never_starts_the_command__for_sigterm_during_the_first_boot_poll(self):
        """the run ends as 128 + 15 before its command (D9 "A signal (`SIGINT`, `SIGTERM`, `SIGHUP`) during a start does the same and exits 128 + N")"""
        status = self.wait_for_exit(self.process)

        self.assertEqual((143, False), (status, self.probe.has_started()))

    def test_ends_the_emulator_by_sigkill_and_saves_nothing__for_sigterm_during_the_first_boot_poll(self):
        """the half-started emulator is ended by `SIGKILL`, with no save and no `emu kill` (D9 "ended with `SIGKILL` and never saved"; D10 "For a lease that never reached `held`: `SIGKILL` only")"""
        self.wait_for_exit(self.process)

        self.assertTrue(self.has_ended_by_sigkill(self.pid))
        self.assertEqual(([], []), (self.android.adb_calls(SNAPSHOT_SAVE), self.android.adb_calls(EMU_KILL)))

    def test_leaves_no_lease_and_kills_slot_11s_server__for_sigterm_during_the_first_boot_poll(self):
        """neither lease is left, and slot 11's adb server is killed (D9 "the lease is removed and the slot's adb server killed"; D16 "removes its leases")"""
        self.wait_for_exit(self.process)

        self.assertEqual(([], [(KILL_SERVER, "5701", None)]), (self.stored_leases(), self.stop_calls_on("5701")))


# MARK: - R6 · a slow first start does not age the second lease (D8, D12)

class SlowFirstStart(TwoAndroidRows):
    """D12's age set to 8 s through its seam. `run --kind android-emulator --devices 2` was held in
    slot 11's boot poll for 4 s after the grant; then slot 11's start finished and slot 12's start
    is blocked at its `adb -P 5702 start-server`, and the grant is now more than 10 s old."""

    def setUp(self):
        super().setUp()
        self.given_adb_limit(BLOCKED_POLL_LIMIT)
        self.given_start_limit(BLOCKED_POLL_LIMIT)
        self.given_start_abandoned_age(SHORT_ABANDONED_AGE)
        self.android.block(BOOT_COMPLETED)
        self.process = self.start_run_android("--devices", "2", "--", *self.probe.command("--wait"))
        self.wait_until_sdk_blocked(BOOT_COMPLETED, self.process)
        granted_at = [held["starting_at"] for held in self.stored_run_leases() if held["slot"] == 12][0]
        self.wait_for_clock(granted_at + FIRST_START_SECONDS)
        self.android.block(START_SERVER)
        self.android.release_block(BOOT_COMPLETED)
        self.wait_until_sdk_blocked(START_SERVER, self.process)
        self.wait_for_clock(granted_at + SHORT_ABANDONED_AGE + 2)

    def test_keeps_slot_12_starting_for_the_run__when_another_owners_acquire_runs_once_slot_12s_start_has_begun(self):
        """slot 12's `starting_at` was stamped again when its own start began, so another owner's `acquire` (which finishes abandoned starts) leaves it as it is (D8 "`starting_at` is stamped again, under the lock, when that lease's own start begins, so the second lease of a `run` is not aged by the first's start"; D12 "more than 300 seconds old is abandoned"; U3 "the second lease is untouched (D8)") (assumed Q6)"""
        theirs = self.acquire(OTHER_OWNER)

        self.assertEqual(0, theirs.returncode, both_streams(theirs))
        self.assertEqual([(run_owner(self.process.pid), "starting")],
                         [(held["owner"], held["state"]) for held in self.stored_leases() if held["slot"] == 12])


if __name__ == "__main__":
    unittest.main()
