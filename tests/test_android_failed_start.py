"""A start that fails (D9): the emulator's process ends, its start time cannot be read, or the start
limit passes with the device not usable. The emulator is ended with `SIGKILL` and never saved, the
lease is removed and the slot's adb server killed, and `acquire` exits 6 with the slot, the AVD name
and the log's path on standard error. `--wait` does not retry exit 6.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK, set up
by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`; D8's poll is 0.05 s through its seam,
and where a context says so the start limit, 180 s in use, is 1 s through its seam."""
import time
import unittest

from tests.fake_android import AVD_NAME, BOOT_COMPLETED, EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE
from tests.lease_harness import AVD_1, CLOCK, OWNER, AndroidTestCase, calls_in_short, lines_naming

QUICK_START_LIMIT = 1
ANOTHER_AVD = "Example_AVD_9"
# Well under the 30 seconds `--wait 30` would spend in the queue.
NO_WAIT_BOUND_SECONDS = 15


class FailedStartPool(AndroidTestCase):
    """The Formats pool, both slots free, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_formats_pool()


# MARK: - R1 · a failed start exits 6, ends its emulator unsaved, and leaves no lease (D9)

class FailedStart:
    """Mixed into a `FailedStartPool`: `given_failing_start` makes slot 11's start fail, and each
    test runs `acquire --kind android-emulator --owner session-abc`."""

    def setUp(self):
        super().setUp()
        self.given_failing_start()

    def test_exits_6_naming_slot_11_its_avd_and_its_log__when_the_start_fails(self):
        """exit 6, and standard error carries slot 11, `Example_AVD_1` and the path of `emulator-slot-11.log` — the caller must be able to tell a device that did not start from a busy pool, and find out why (D9 "the command exits 6 with the slot, the AVD name and the log's path on standard error"; U2 "exit 6; standard error carries slot 11, `Example_AVD_1` and the log's path")"""
        result = self.acquire_android(OWNER)

        self.assertEqual(6, result.returncode, result.stderr)
        self.assertTrue(lines_naming(result.stderr, 11), result.stderr)
        self.assertIn(AVD_1, result.stderr)
        self.assertIn(str(self.emulator_log()), result.stderr)

    def test_leaves_no_lease__when_the_start_fails(self):
        """the store holds no lease afterwards — a lease left `starting` would block the slot until it is abandoned (D9 "the lease is removed … only if the lease is still this start's"; U2 "no lease is left")"""
        self.acquire_android(OWNER)

        self.assertEqual([], self.stored_leases())

    def test_kills_the_slots_adb_server_and_sends_no_save_and_no_emu_kill__when_the_start_fails(self):
        """one `adb -P 5701 kill-server`, and no `snapshot save` and no `emu kill` — a snapshot of a device that never came up may never quick-boot again (D9 "the emulator is ended with `SIGKILL` and never saved … the slot's adb server killed"; D10 "For a lease that never reached `held`: `SIGKILL` only"; U2 "`kill-server -P 5701` is recorded; no `snapshot save` call", "no `snapshot save` and no `emu kill` call")"""
        self.acquire_android(OWNER)

        self.assertEqual([(KILL_SERVER, "5701", None)], calls_in_short(self.android.adb_calls(KILL_SERVER)))
        self.assertEqual(([], []), (self.android.adb_calls(SNAPSHOT_SAVE), self.android.adb_calls(EMU_KILL)))


class EndsItsRunningEmulator:
    """Mixed into a `FailedStart` context whose emulator was still running when the start failed."""

    def test_ends_the_emulator_by_sigkill__when_the_start_fails(self):
        """the emulator the start launched has ended by `SIGKILL`, not by a signal it could catch and save on — an emulator left running holds its AVD and 6 to 8 GB (D9 "Then the emulator is ended with `SIGKILL` and never saved"; U2 "the emulator process has ended by signal")"""
        self.acquire_android(OWNER)

        self.assertTrue(self.has_ended_by_sigkill(self.started_emulator_pid()))


class EmulatorExitsAtOnce(FailedStart, FailedStartPool):

    def given_failing_start(self):
        """The fake emulator exits 132 as soon as it is started, as one does in a sandboxed shell
        (U2 "The fake `emulator` exits 132 on start"; findings Q7)."""
        self.android.exit_at_once(132)


class BootNeverCompletes(EndsItsRunningEmulator, FailedStart, FailedStartPool):

    def given_failing_start(self):
        """`sys.boot_completed` answers `0` every time; the start limit is 1 s (U2 "The boot poll
        never answers `1`, the limit set short by its seam")."""
        self.given_start_limit(QUICK_START_LIMIT)
        self.android.set_answers(BOOT_COMPLETED, ["0"])


class AnotherAvdAnswers(EndsItsRunningEmulator, FailedStart, FailedStartPool):

    def given_failing_start(self):
        """`ro.boot.qemu.avd_name` answers `Example_AVD_9` every time; the start limit is 1 s (U2
        "The same when `ro.boot.qemu.avd_name` answers another name")."""
        self.given_start_limit(QUICK_START_LIMIT)
        self.android.set_answers(AVD_NAME, [ANOTHER_AVD])


class StartTimeUnreadable(EndsItsRunningEmulator, FailedStart, FailedStartPool):

    def given_failing_start(self):
        """The fake `ps` can report no start time for the emulator (U2 "and when the fake `ps`
        cannot report the emulator's start time"; D9 "when its start time cannot be read")."""
        self.android.start_time_unreadable()


# MARK: - R2 · exit 6 is final: --wait does not retry it (D9)

class WaitDoesNotRetryAFailedStart(FailedStartPool):
    """The fake emulator exits 132 as soon as it is started."""

    def setUp(self):
        super().setUp()
        self.android.exit_at_once(132)

    def test_exits_6_after_one_start_without_waiting__for_wait_30_when_the_start_fails(self):
        """`acquire --kind android-emulator --wait 30` exits 6 after a single start, long before 30 seconds — a device that did not start will not start by waiting (D9 "`--wait` does not retry it"; A4 "`--wait` never retries a failed start"; U2 "exits 6 without waiting")"""
        began = time.monotonic()

        result = self.acquire_android(OWNER, "--wait", "30")

        self.assertEqual((6, 1), (result.returncode, len(self.android.emulator_starts())), result.stderr)
        self.assertLess(time.monotonic() - began, NO_WAIT_BOUND_SECONDS)

    def test_leaves_no_ticket__for_wait_30_when_the_start_fails(self):
        """the store holds no ticket afterwards — a ticket left behind would hold back the next request (U2 "and leaves no ticket") Declared guard: against an emulator request with `--wait` leaving its ticket after exit 6, once emulator requests can queue."""
        self.acquire_android(OWNER, "--wait", "30")

        self.assertEqual([], self.stored_tickets())


if __name__ == "__main__":
    unittest.main()
