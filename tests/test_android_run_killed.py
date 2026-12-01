"""A `run --kind android-emulator` wrapper killed with `SIGKILL` (D11): it gives nothing back, and its
lease, reaped as `owner-gone`, still has a live emulator. `status` leaves such a lease as it is; the
next command that finishes abandoned releases stops the emulator by D10 and removes the lease.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK, set up
by `tests/lease_harness.py`, on the real clock. The start, `adb`, stop and exit-wait limits are short
through their seams. The pool is the Formats spec: slot 1 `Example Sim 1` and slot 11
`Example_AVD_1` on console port 5600 behind adb server 5701, both listed and free. The wrapper's
start time reads, so its lease carries pid evidence."""
import signal
import unittest

from tests.fake_android import EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE
from tests.lease_harness import (
    ANDROID_SLOT, OTHER_OWNER, STARTED, AndroidRunTestCase, run_owner,
)


class KilledAndroidWrapper(AndroidRunTestCase):
    """A run held slot 11 with its command running and its emulator `self.pid` up when the test
    killed the wrapper with `SIGKILL`; the wrapper is dead and waited for."""

    def setUp(self):
        super().setUp()
        self.given_formats_pool()
        self.given_wrapper_start_readable(STARTED)
        process = self.start_run_android("--", *self.probe.command("--wait"))
        self.wait_until_command_started(process)
        self.pid = self.started_emulator_pid()
        self.send(process, signal.SIGKILL)
        self.wait_for_exit(process)
        self.owner = run_owner(process.pid)

    def slot_11_leases(self):
        return [held for held in self.stored_leases() if held["slot"] == ANDROID_SLOT]


# MARK: - R8 · the next finisher stops the killed wrapper's emulator and removes its lease (D11)

class AfterAnotherOwnersAcquire(KilledAndroidWrapper):

    def test_saves_kills_and_kills_the_server_on_5701__for_another_owners_bare_acquire(self):
        """the reaped lease reached `held`, so the finisher's stop is D10's: save, `emu kill`, `kill-server` (D11 "a command that finishes abandoned releases (`acquire`, …) marks it `releasing`, stops it outside the lock and removes it"; D10; U3 "after another command that finishes abandoned releases, the emulator is stopped")"""
        result = self.acquire(OTHER_OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([(SNAPSHOT_SAVE, "5701", "emulator-5600"), (EMU_KILL, "5701", "emulator-5600"),
                          (KILL_SERVER, "5701", None)], self.stop_calls_on("5701"))

    def test_ends_the_emulator_and_leaves_no_lease_on_slot_11__for_another_owners_bare_acquire(self):
        """the emulator has ended and slot 11 holds no lease — a killed wrapper must not strand a 6 to 8 GB emulator or its slot (D11 "An emulator lives as long as its lease"; U3 "the emulator is stopped and the lease gone")"""
        result = self.acquire(OTHER_OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((True, []), (self.has_ended(self.pid), self.slot_11_leases()))


# MARK: - R8 · status leaves the killed wrapper's lease while its emulator runs (D11)

class AfterStatus(KilledAndroidWrapper):

    def test_keeps_the_runs_lease_and_its_running_emulator_and_reports_nothing_reaped__for_status_json(self):
        """`status` cannot stop an emulator, so it leaves the lease and reports nothing yet (D11 "`status` and `converge` leave it as it is and report it under `reaped` only once it is gone")"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.owner], True, []),
                         ([held["owner"] for held in self.slot_11_leases()], self.android.is_running(self.pid),
                          status["reaped"]))


if __name__ == "__main__":
    unittest.main()
