"""An emulator running with no record (011's D17; U3 rules L3, L4). `acquire` or `run` killed by
`SIGKILL` after the launch and before the emulator's pid is recorded leaves a `starting` lease with
no emulator and an emulator still running. Once that start is more than 300 seconds old, the next
command that finishes abandoned leases ends that emulator by console command (`emu kill`), only after
the slot's own adb server shows the device on the lease's serial to be the row's AVD, and the lease
is reaped. When the device on the serial is another AVD, or the slot's server shows no device there
or does not answer, nothing is signalled and the lease is reaped as at the base. The mechanism is the
Worker's; the tests hold what the fake SDK was asked and how its emulator ended.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
with the fake `xcrun`, the fake `ps` and the fake SDK, set up by `tests/lease_harness.py`. Now is the
clock seam: `CLOCK` for the killed start, and 301 seconds later for the command after it. The pool is
the Formats spec: slot 1 `Example Sim 1` and slot 11 `Example_AVD_1` on console port 5600 behind adb
server 5701, both listed.

The AVD name may be checked by `adb shell getprop ro.boot.qemu.avd_name` or by `adb emu avd name`
(assumed Q6); either, on server 5701 and serial `emulator-5600`, counts."""
import signal
import time
import unittest

from tests.fake_android import AVD_NAME, EMU_AVD_NAME, EMU_KILL
from tests.lease_harness import (
    ANDROID_KIND, ANDROID_SLOT, AVD_1, CLOCK, CONSOLE_PORT, OTHER_OWNER, OWNER, SERIAL, AndroidTestCase,
    android_lease, both_streams, calls_in_short, slot_entry, slot_lines_with,
)

# 010's D12: a start more than 300 seconds old is abandoned.
AFTER_THE_AGE = CLOCK + 301
AT_THE_AGE = CLOCK + 300
SLOTS_SERVER = "5701"
NAME_QUERIES = {(AVD_NAME, SLOTS_SERVER, SERIAL), (EMU_AVD_NAME, SLOTS_SERVER, SERIAL)}
EMU_KILL_ON_THE_SLOT = (EMU_KILL, SLOTS_SERVER, SERIAL)
ANOTHER_AVD = "Example_AVD_9"
ANOTHER_SERVER_PORT = 5703
# Seconds an emulator is given to end once a command has returned; a console `kill` ends the fake
# within a poll or two.
ENDING_WAIT = 10
STILL_RUNNING = "still running"
NOT_ANSWERING_ADB_LIMIT = 1


class UnrecordedPool(AndroidTestCase):
    """The Formats pool, both slots listed, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()

    def how_it_ended(self, pid):
        """How the fake emulator `pid` ended (`EMU_KILL`, a catchable signal's name, or None for
        `SIGKILL`), or `STILL_RUNNING` when it has not ended `ENDING_WAIT` seconds from now."""
        self.true_before(lambda: not self.android.is_running(pid), time.time() + ENDING_WAIT)
        return STILL_RUNNING if self.android.is_running(pid) else self.android.ended_by(pid)

    def emulators_recorded(self, owner):
        """The `emulator` field of each lease `owner` holds."""
        return [held["emulator"] for held in self.stored_leases_of(owner)]


# MARK: - L3 · a killed start's emulator is ended by console command once the start is abandoned (D17)

class KilledAcquire(UnrecordedPool):
    """`session-abc`'s `acquire --kind android-emulator` at CLOCK was killed by `SIGKILL` as soon as
    its emulator was launched: slot 11's lease is `starting` with no emulator recorded, and the
    emulator `self.pid` runs `Example_AVD_1` on `emulator-5600` behind server 5701."""

    def setUp(self):
        super().setUp()
        self.android.kill_caller_at_next_start()
        result = self.acquire_android(OWNER)
        self.assertEqual(-signal.SIGKILL, result.returncode, result.stderr)
        self.pid = self.android.wait_until_registered(CONSOLE_PORT)
        self.assertIsNotNone(self.pid, "the launched emulator did not come up")
        self.assertEqual([None], self.emulators_recorded(OWNER))

    def test_ends_the_emulator_by_emu_kill__for_reap_after_the_start_abandoned_age(self):
        """`robolease-admin reap` 301 seconds on ends the emulator by `emu kill` — an emulator nobody recorded holds its AVD and 6 to 8 GB until someone finds it (D17 "the next command that reaps ends that emulator … by console command (`emu kill`), never by process name"; L3 "The emulator is ended by console command"; L3.1)"""
        self.reap(env=self.env_at(AFTER_THE_AGE))

        self.assertEqual(EMU_KILL, self.how_it_ended(self.pid))

    def test_asks_the_slots_server_for_the_avd_on_emulator_5600_before_emu_kill__for_reap_after_the_age(self):
        """before its `emu kill`, reap asks server 5701 for the AVD on `emulator-5600` — a console `kill` sent to whatever answers on the port could end another session's emulator (D17 "only after the slot's own server shows the device on the lease's serial to be the row's AVD"; L3 "after its AVD name is checked"; L3.2) (assumed Q6)"""
        self.reap(env=self.env_at(AFTER_THE_AGE))

        calls = calls_in_short(self.android.adb_calls())
        kill_at = next((index for index, call in enumerate(calls) if call == EMU_KILL_ON_THE_SLOT), None)
        self.assertIsNotNone(kill_at, calls)
        self.assertTrue(NAME_QUERIES & set(calls[:kill_at]), calls)

    def test_removes_the_lease_and_leaves_slot_11_free__for_reap_after_the_start_abandoned_age(self):
        """`session-abc` holds nothing afterwards and slot 11 reads `free` (L3 "the lease is reaped; the slot is free"; L3.3)"""
        self.reap(env=self.env_at(AFTER_THE_AGE))

        _, status = self.status_json(env=self.env_at(AFTER_THE_AGE))
        self.assertEqual(([], "free"), (self.stored_leases_of(OWNER), slot_entry(status, ANDROID_SLOT)["state"]))

    def test_prints_slot_11_and_session_abc__for_reap_after_the_start_abandoned_age(self):
        """reap prints a line naming slot 11 and `session-abc` — the maintainer sees what was reaped (L3 "the lease is reaped"; `robolease-admin reap` "prints each reaped lease's slot, owner and reason" (`AGENTS.md`); L3.4)"""
        result = self.reap(env=self.env_at(AFTER_THE_AGE))

        self.assertTrue(slot_lines_with(both_streams(result), ANDROID_SLOT, OWNER), both_streams(result))

    def test_ends_the_emulator_by_emu_kill__for_another_owners_bare_acquire_after_the_age(self):
        """`session-def`'s bare `acquire` 301 seconds on is granted and ends the emulator by `emu kill` (D17 "the next command that reaps ends that emulator"; L3 "The next reaping command"; L3.5)"""
        result = self.acquire(OTHER_OWNER, env=self.env_at(AFTER_THE_AGE))

        self.assertEqual((0, EMU_KILL), (result.returncode, self.how_it_ended(self.pid)), result.stderr)

    def test_keeps_the_lease_and_its_emulator_and_reports_nothing_reaped__for_status_json_after_the_age(self):
        """`status --json` 301 seconds on leaves the lease stored, the emulator running, no `emu kill` sent and nothing reaped — `status` never stops an emulator, and dropping the lease would leave the emulator with no record (D17 "No emulator of a pool AVD is left running without a record"; `AGENTS.md:203-205` "`status` and `converge` leave it as it is"; L3.6) (assumed Q3)"""
        _, status = self.status_json(env=self.env_at(AFTER_THE_AGE))

        self.assertEqual(([None], [], True, []),
                         (self.emulators_recorded(OWNER), status["reaped"], self.android.is_running(self.pid),
                          self.android.adb_calls(EMU_KILL)))

    def test_keeps_the_lease_and_its_emulator_with_no_emu_kill__for_reap_at_300_seconds(self):
        """at exactly 300 seconds reap leaves the lease and the emulator alone and sends no `emu kill` — that start may still be running and about to record its pid (L3 "after the start-abandoned age"; 010's D12 "more than 300 seconds old is abandoned"; L3.7)"""
        self.reap(env=self.env_at(AT_THE_AGE))

        self.assertEqual(([None], True, []), (self.emulators_recorded(OWNER), self.android.is_running(self.pid),
                                              self.android.adb_calls(EMU_KILL)))


class KilledRun(UnrecordedPool):
    """`robolease run --kind android-emulator -- /usr/bin/true` at CLOCK was killed by `SIGKILL` as
    soon as its emulator was launched; the emulator `self.pid` runs, recorded nowhere."""

    def setUp(self):
        super().setUp()
        self.android.kill_caller_at_next_start()
        result = self.robolease_run("--kind", ANDROID_KIND, "--", "/usr/bin/true")
        self.assertEqual(-signal.SIGKILL, result.returncode, result.stderr)
        self.pid = self.android.wait_until_registered(CONSOLE_PORT)
        self.assertIsNotNone(self.pid, "the launched emulator did not come up")

    def test_ends_the_emulator_by_emu_kill__for_reap_after_the_start_abandoned_age(self):
        """`robolease-admin reap` 301 seconds on ends the killed run's emulator by `emu kill` (D17 "after `acquire` or `run` is killed between the launch and the pid's record, the next command that reaps ends that emulator"; L3.8)"""
        self.reap(env=self.env_at(AFTER_THE_AGE))

        self.assertEqual(EMU_KILL, self.how_it_ended(self.pid))


# MARK: - L4 · nothing is signalled unless the slot's server shows the row's AVD on the serial (D17)

class AbandonedUnrecordedStart(UnrecordedPool):
    """`session-def`'s lease on slot 11 is `starting` since 301 seconds before CLOCK with no emulator
    recorded; `given_device_on_the_serial` says what runs on console port 5600."""

    def setUp(self):
        super().setUp()
        self.given_store(android_lease(owner=OTHER_OWNER, state="starting", starting_at=CLOCK - 301,
                                       acquired_at=CLOCK - 301, renewed_at=CLOCK - 301, emulator=None))
        self.pid = self.given_device_on_the_serial()


class NothingSignalled:
    """Mixed into an `AbandonedUnrecordedStart` whose emulator is not shown to be slot 11's AVD."""

    def test_sends_no_emu_kill_and_leaves_the_emulator_running__for_reap(self):
        """reap sends no `emu kill` and the emulator on console port 5600 is still running, ended by nothing — it may be another session's (L4 "Nothing is signalled"; D17 "only after the slot's own server shows the device … to be the row's AVD"; hotspot "D17's fix must not signal a process it has not identified"; L4.1, L4.3, L4.5)"""
        self.reap()

        self.assertEqual(([], True, None), (self.android.adb_calls(EMU_KILL), self.android.is_running(self.pid),
                                            self.android.ended_by(self.pid)))

    def test_removes_the_lease_and_prints_slot_11_session_def_and_start_abandoned__for_reap(self):
        """the lease is gone and reap prints slot 11, `session-def` and `start-abandoned`, as at the base (L4 "the lease is reaped as today"; 010's D12 "reason `start-abandoned`"; L4.2, L4.4, L4.6)"""
        result = self.reap()

        self.assertEqual([], self.stored_leases())
        self.assertTrue(slot_lines_with(both_streams(result), ANDROID_SLOT, OTHER_OWNER, "start-abandoned"),
                        both_streams(result))


class AnotherAvdOnTheSerial(NothingSignalled, AbandonedUnrecordedStart):

    def given_device_on_the_serial(self):
        """`Example_AVD_9`, not the row's AVD, runs on console port 5600 behind server 5701."""
        return self.given_running_emulator(avd=ANOTHER_AVD)


class NoDeviceOnTheSlotsServer(NothingSignalled, AbandonedUnrecordedStart):

    def given_device_on_the_serial(self):
        """`Example_AVD_1` runs on console port 5600 behind server 5703, so server 5701 shows no
        device on `emulator-5600`."""
        return self.given_running_emulator(adb_server_port=ANOTHER_SERVER_PORT)


class SlotsServerDoesNotAnswer(NothingSignalled, AbandonedUnrecordedStart):

    def given_device_on_the_serial(self):
        """`Example_AVD_1` runs on console port 5600 behind server 5701, and every AVD-name query
        to it hangs past the 1 s `adb` limit (assumed Q5)."""
        self.given_adb_limit(NOT_ANSWERING_ADB_LIMIT)
        self.android.block(AVD_NAME)
        self.android.block(EMU_AVD_NAME)
        return self.given_running_emulator()


if __name__ == "__main__":
    unittest.main()
