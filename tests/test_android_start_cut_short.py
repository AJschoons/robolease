"""A start cut short (D9): a `SIGTERM`, `SIGINT` or `SIGHUP` to `acquire` during its start, and
`robolease-admin release --force` taking the starting lease. Either way the emulator is ended with
`SIGKILL` and never saved, and the start removes the lease and kills the slot's adb server only
while the lease is still this start's. A signal exits 128 + N; a lease taken away exits 6.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
with the fake SDK, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`; D8's poll is
0.05 s through its seam. Each test starts with `session-abc`'s `acquire --kind android-emulator`
waiting on the fake's `sys.boot_completed`, its emulator up."""
import signal
import unittest

from tests.fake_android import BOOT_COMPLETED, EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE
from tests.lease_harness import (
    ANDROID_SLOT, CLOCK, GONE_PID, OTHER_OWNER, OWNER, SIM_NAME, AndroidTestCase, android_lease, android_row,
    calls_in_short, emulator_record, formats_rows, pid_evidence, sim,
)

# Seconds: the blocked boot poll must outlast every step a test takes before it lets the poll go.
BLOCKED_POLL_LIMIT = 120


class CutShortPool(AndroidTestCase):
    """The Formats pool, now = CLOCK; `session-abc`'s `acquire --kind android-emulator` is blocked
    in its boot poll, its emulator `self.pid` launched."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_formats_pool()
        self.given_adb_limit(BLOCKED_POLL_LIMIT)
        self.android.block(BOOT_COMPLETED)
        self.first = self.start_acquire_android(OWNER)
        self.wait_until_sdk_blocked(BOOT_COMPLETED, self.first)
        self.pid = self.started_emulator_pid()


# MARK: - R3 · a signal during a start ends it as a failed start and exits 128 + N (D9)

class SignalDuringStart:
    """Mixed into a `CutShortPool`: `signal_number` is sent to the `acquire` and only to it."""

    signal_number = None
    expected_exit = None

    def setUp(self):
        super().setUp()
        self.send(self.first, self.signal_number)

    def test_exits_128_plus_the_signal__for_a_signal_during_the_boot_poll(self):
        """`acquire` exits 128 + N — the caller's shell must see that it was interrupted, not that a device was granted or busy (D9 "A signal (`SIGINT`, `SIGTERM`, `SIGHUP`) during a start does the same and exits 128 + N"; U2 "exit 143 … 130 and 129")"""
        self.assertEqual(self.expected_exit, self.wait_for_exit(self.first))

    def test_ends_the_emulator_by_sigkill_and_saves_nothing__for_a_signal_during_the_boot_poll(self):
        """the emulator has ended by `SIGKILL`, and no `snapshot save` or `emu kill` was sent — an interrupted start must not leave an emulator running or write a snapshot of a half-booted device (D9 "does the same": "ended with `SIGKILL` and never saved"; U2 "the emulator process ended")"""
        self.wait_for_exit(self.first)

        self.assertTrue(self.has_ended_by_sigkill(self.pid))
        self.assertEqual(([], []), (self.android.adb_calls(SNAPSHOT_SAVE), self.android.adb_calls(EMU_KILL)))

    def test_removes_the_lease_and_kills_the_slots_adb_server__for_a_signal_during_the_boot_poll(self):
        """no lease is left and `adb -P 5701 kill-server` is recorded once — the slot is free for the next request (D9 "the lease is removed and the slot's adb server killed"; U2 "no lease")"""
        self.wait_for_exit(self.first)

        self.assertEqual(([], [(KILL_SERVER, "5701", None)]),
                         (self.stored_leases(), calls_in_short(self.android.adb_calls(KILL_SERVER))))


class SigtermDuringStart(SignalDuringStart, CutShortPool):
    signal_number = signal.SIGTERM
    expected_exit = 143


class SigintDuringStart(SignalDuringStart, CutShortPool):
    signal_number = signal.SIGINT
    expected_exit = 130


class SighupDuringStart(SignalDuringStart, CutShortPool):
    signal_number = signal.SIGHUP
    expected_exit = 129


class SignalBeforeTheEmulatorStarts(AndroidTestCase):
    """Slot 11 free; slot 12, `Example_AVD_2` on 5602 behind 5702, holds `session-def`'s lease whose
    owner is gone and whose emulator runs. `session-abc`'s `acquire --kind android-emulator` is
    granted slot 11 and, before starting its emulator, stops slot 12's, its save blocked; then
    `SIGINT` reaches it and the save is let go."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec(formats_rows() + [android_row(12, "Example_AVD_2", 5602, 5702)])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds("Example_AVD_1", "Example_AVD_2")
        pid = self.given_running_emulator(avd="Example_AVD_2", console_port=5602, adb_server_port=5702)
        self.given_store(android_lease(slot=12, name="Example_AVD_2", console_port=5602, adb_server_port=5702,
                                       owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID),
                                       emulator=emulator_record(pid), clock=CLOCK))
        self.android.block(SNAPSHOT_SAVE)
        self.acquiring = self.start_acquire_android(OWNER)
        self.wait_until_sdk_blocked(SNAPSHOT_SAVE, self.acquiring)
        self.send(self.acquiring, signal.SIGINT)
        self.android.release_block(SNAPSHOT_SAVE)
        self.exit = self.wait_for_exit(self.acquiring)

    def test_exits_130_starting_no_emulator_and_leaving_no_lease__for_sigint_after_the_grant(self):
        """exit 130, no emulator started and no lease for `session-abc` — the signal came after slot 11 was granted `starting`, so it falls inside the start (D8 "A granted Android lease is saved `starting`"; D9 "A signal … during a start does the same and exits 128 + N")"""
        self.assertEqual((130, [], None),
                         (self.exit, self.android.emulator_starts(), self.stored_lease_of(OWNER)))


# MARK: - R1 · a lease taken mid-start fails the start, and only its own start is undone (D9)

class ForceReleaseMidStart(CutShortPool):
    """`robolease-admin release --force --slot 11` runs to its end, then the boot poll is let go."""

    def setUp(self):
        super().setUp()
        self.force_release(ANDROID_SLOT)
        self.android.release_block(BOOT_COMPLETED)

    def test_exits_6__for_the_acquire_whose_starting_lease_was_force_released(self):
        """the `acquire` whose lease was taken exits 6 — it holds no lease, so it must not print one (D9 "It fails … when its lease is no longer `starting` in the store at the confirm (a force release took it)"; U2 "that `acquire` exits 6")"""
        exit_status = self.wait_for_exit(self.first)

        self.assertEqual(6, exit_status, self.output_of(self.first)[1])

    def test_leaves_no_lease_and_ends_the_emulator_by_sigkill__after_a_force_release_mid_start(self):
        """no lease is left and the emulator has ended by `SIGKILL` (U2 "the emulator process has ended, no lease is left"; D10 "For a lease that never reached `held`: `SIGKILL` only")"""
        self.wait_for_exit(self.first)

        self.assertEqual([], self.stored_leases())
        self.assertTrue(self.has_ended_by_sigkill(self.pid))

    def test_sends_no_save_and_no_emu_kill__after_a_force_release_mid_start(self):
        """neither the force release nor the failed start sends `snapshot save` or `emu kill` (U2 "and no `snapshot save` call is recorded"; D9 "never saved"; D10 "`SIGKILL` only")"""
        self.wait_for_exit(self.first)

        self.assertEqual(([], []), (self.android.adb_calls(SNAPSHOT_SAVE), self.android.adb_calls(EMU_KILL)))


class AnotherStartUnderWayAtTheConfirm(CutShortPool):
    """`release --force --slot 11` runs to its end; `session-def`'s `acquire --kind
    android-emulator` is granted slot 11 and blocks in its own boot poll on a new emulator on 5600;
    then the boot poll is let go for both."""

    def setUp(self):
        super().setUp()
        self.force_release(ANDROID_SLOT)
        self.second = self.start_acquire_android(OTHER_OWNER)
        self.wait_until_called(BOOT_COMPLETED, 2, self.second)
        self.kill_servers_before = len(self.android.adb_calls(KILL_SERVER))
        self.android.release_block(BOOT_COMPLETED)
        self.first_exit = self.wait_for_exit(self.first)
        self.second_exit = self.wait_for_exit(self.second)

    def test_exits_6_killing_no_adb_server__for_the_first_acquire_when_another_owners_start_is_under_way(self):
        """the first `acquire` exits 6 and sends no `kill-server` — server 5701 now serves the other owner's emulator (D9 "the lease is removed and the slot's adb server killed, both only if the lease is still this start's"; U2 "With another owner's start on slot 11 under way by then: no `kill-server` from the first `acquire`")"""
        self.assertEqual((6, self.kill_servers_before),
                         (self.first_exit, len(self.android.adb_calls(KILL_SERVER))))

    def test_leaves_the_other_owners_lease_held_on_its_running_emulator__when_the_first_acquire_fails(self):
        """`session-def` is granted slot 11 `held`, and the emulator its lease records is still running — a failed start undoes only its own start (D9 "the lease is removed … only if the lease is still this start's"; D8 "Then, under the lock, the lease becomes `held`") Declared guard: against a failed start removing or stopping a lease that is no longer its own."""
        theirs = self.stored_lease_of(OTHER_OWNER)

        self.assertEqual(0, self.second_exit, self.output_of(self.second)[1])
        self.assertIsNotNone(theirs, self.stored_leases())
        self.assertEqual(("held", True), (theirs["state"], self.android.is_running(theirs["emulator"]["pid"])))


if __name__ == "__main__":
    unittest.main()
