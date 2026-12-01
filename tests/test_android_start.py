"""Start (D8) and the lease it prints (D7). `acquire --kind android-emulator` saves the lease
`starting` under the lock, then outside it runs `adb -P <S> start-server`, the emulator as
`emulator -avd <name> -port <P> -no-window -no-audio` with `ANDROID_ADB_SERVER_PORT=<S>`, in its
own session, its output to `emulator-slot-<N>.log`, saves its pid and start time, and polls until
`sys.boot_completed` is `1`, `ro.boot.qemu.avd_name` is the row's name and the storage `touch`
exits 0; then the lease is `held` and printed. The lock is never held across any of it (D17).

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`; D8's poll is 0.05 s through
its seam."""
import unittest

from tests.fake_android import (
    ADB_SAID, AVD_NAME, BOOT_COMPLETED, EMULATOR_COMPLAINED, EMULATOR_SAID, EMULATOR_STARTED, POLLS,
    START_SERVER, STORAGE,
)
from tests.lease_harness import (
    ANDROID_SLOT, CLOCK, CONSOLE_PORT, FORMATS_CWD, OTHER_OWNER, OWNER, SERIAL, STEP_WAIT,
    AndroidTestCase, both_streams, emulator_record, formats_lease, slot_entry,
)

EMULATOR_ARGUMENTS = ["-avd", "Example_AVD_1", "-port", "5600", "-no-window", "-no-audio"]


class StartPool(AndroidTestCase):
    """The Formats pool, both slots free, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_formats_pool()

    def acquire_slot_11(self):
        """`acquire --kind android-emulator --owner session-abc --cwd /work/app`, waited for."""
        return self.acquire_android(OWNER, "--cwd", FORMATS_CWD)

    def start_acquiring_slot_11(self):
        return self.start_acquire_android(OWNER, "--cwd", FORMATS_CWD)

    def position_of(self, predicate):
        """The index in the SDK's call record of the first call `predicate` holds for."""
        calls = self.android.calls()
        found = [index for index, call in enumerate(calls) if not call.get("given") and predicate(call)]
        self.assertTrue(found, calls)
        return found[0]


# MARK: - R6 · the start runs the slot's adb server, then the emulator, then the polls (D8)

class StartCalls(StartPool):

    def test_starts_the_slots_adb_server_first__for_acquire_kind_android_emulator(self):
        """the first adb call is `adb -P 5701 start-server`, before the emulator is started — an emulator started first registers with whatever server is already up (D8 "in this order: `adb -P <S> start-server`; the emulator"; U1 "the recorded calls are, in order, `adb -P 5701 start-server`, then the emulator")"""
        result = self.acquire_slot_11()

        self.assertEqual(0, result.returncode, result.stderr)
        first = self.android.adb_calls()[0]
        self.assertEqual((START_SERVER, "5701", None), (first["operation"], first["port"], first["serial"]))
        self.assertLess(self.position_of(lambda call: call["tool"] == "adb"),
                        self.position_of(lambda call: call["operation"] == "start"))

    def test_starts_one_emulator_with_exactly_avd_port_no_window_and_no_audio__for_acquire_kind_android_emulator(self):
        """one start, with exactly `-avd Example_AVD_1 -port 5600 -no-window -no-audio` — any other flag, `-wipe-data` or `-no-snapshot-save` above all, loses the slot's saved state (D8 "No other emulator flag is passed; never `-read-only`, `-no-snapshot`, `-no-snapshot-save` or `-wipe-data`"; U1 "with exactly the arguments `-avd Example_AVD_1 -port 5600 -no-window -no-audio`")"""
        result = self.acquire_slot_11()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([EMULATOR_ARGUMENTS], [call["argv"] for call in self.android.emulator_starts()])

    def test_gives_the_emulator_android_adb_server_port_5701__for_acquire_kind_android_emulator(self):
        """the emulator's environment carries `ANDROID_ADB_SERVER_PORT=5701` — without it the emulator registers with the default server on 5037 (D8 "with `ANDROID_ADB_SERVER_PORT=<S>` in its environment"; U1 "and `ANDROID_ADB_SERVER_PORT=5701`")"""
        self.acquire_slot_11()

        self.assertEqual(["5701"], [call["env"]["ANDROID_ADB_SERVER_PORT"] for call in self.android.emulator_starts()])

    def test_starts_the_emulator_in_its_own_session__for_acquire_kind_android_emulator(self):
        """the emulator leads its own session — in the caller's, a terminal's hang-up or Ctrl-C would end the slot's device (D8 "in its own session")"""
        result = self.acquire_slot_11()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([True], [start["pid"] == start["session"] for start in self.android.emulator_starts()])

    def test_polls_boot_completed_avd_name_and_storage_after_the_start__for_acquire_kind_android_emulator(self):
        """each of D8's three shell calls is made, and every shell call comes after the emulator's start — usable means all three, not `sys.boot_completed` alone (D8 "then about once a second until all three hold"; U1 "then the `shell` polls")"""
        result = self.acquire_slot_11()

        self.assertEqual(0, result.returncode, result.stderr)
        started_at = self.position_of(lambda call: call["operation"] == "start")
        shell_calls = [index for index, call in enumerate(self.android.calls())
                       if call["tool"] == "adb" and call["operation"] in POLLS]
        self.assertEqual(set(POLLS), {call["operation"] for call in self.android.adb_calls() if call["operation"] in POLLS})
        self.assertTrue(all(index > started_at for index in shell_calls), self.android.calls())

    def test_sends_every_shell_call_to_server_5701_and_serial_emulator_5600__for_acquire_kind_android_emulator(self):
        """every shell poll carries `-P 5701 -s emulator-5600` — a poll on another server or serial would trust another device (D8 "`adb -P <S> -s emulator-<P> shell …`"; U1 "the `shell` polls with `-P 5701 -s emulator-5600`"; Invariants "every `adb` call carries `-P` with a row's `adb_server_port`")"""
        self.acquire_slot_11()

        polls = [call for call in self.android.adb_calls() if call["operation"] in POLLS]
        self.assertTrue(polls)
        self.assertEqual({("5701", SERIAL)}, {(call["port"], call["serial"]) for call in polls})

    def test_never_makes_an_adb_call_on_another_server_or_one_the_fake_cannot_answer__for_acquire(self):
        """every adb call of the start names server 5701 and is one of D8's — no call reaches 5037, and nothing else is asked of the device (Invariants "every `adb` call carries `-P` with a row's `adb_server_port`; no call can reach port 5037")"""
        self.acquire_slot_11()

        self.assertEqual([], [call["argv"] for call in self.android.adb_calls()
                              if call["port"] != "5701" or call["operation"] is None])

    def test_keeps_the_emulator_running_after_acquire_exits__as_the_pid_in_the_lease(self):
        """the emulator outlives `acquire`, and it is the process the lease records — the caller uses the device after `acquire` returns (U1 "the emulator process is still running after `acquire` has exited"; D7 "the lease records the emulator's pid")"""
        result = self.acquire_slot_11()

        self.assertEqual(0, result.returncode, result.stderr)
        pid = self.printed_lease(result)["emulator"]["pid"]
        self.assertEqual([pid], [start["pid"] for start in self.android.emulator_starts()])
        self.assertTrue(self.android.is_running(pid))


class StartLog(StartPool):

    def test_writes_the_emulators_output_to_emulator_slot_11_log_in_the_state_directory__for_acquire(self):
        """`emulator-slot-11.log` in the state directory holds what the emulator printed — the one place a person reads why a start went wrong (D8 "its output to `emulator-slot-<N>.log` in the state directory"; U1 "`emulator-slot-11.log` exists in the state directory")"""
        result = self.acquire_slot_11()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn(EMULATOR_SAID, self.emulator_log().read_text(encoding="utf-8"))

    def test_replaces_an_earlier_starts_log__for_acquire(self):
        """the log holds this start's output only — an earlier start's lines would be read as this one's (D8 "replaced at each start")"""
        self.given_bytes(self.emulator_log(), b"an earlier start's output\n")

        self.acquire_slot_11()

        self.assertNotIn("an earlier start's output", self.emulator_log().read_text(encoding="utf-8"))


# MARK: - R5 · the lease is the Formats lease, `starting` until usable and `held` after (D7, D8)

class StartLease(StartPool):

    def test_prints_the_formats_lease_with_the_emulators_pid_and_exits_0__for_acquire_kind_android_emulator(self):
        """the printed lease is the Formats lease key for key, its `emulator` the started process's pid and the start time `ps` reports for it — the caller reads `serial` and `adb_server_port` from here (D7; Formats; U1 "Exit 0; the printed lease is the Formats lease in every key but the times, pid and start time"; `starting_at` null once held (assumed Q1))"""
        result = self.acquire_slot_11()

        self.assertEqual(0, result.returncode, result.stderr)
        started = self.android.emulator_starts()
        self.assertEqual(1, len(started), started)
        self.assertEqual(formats_lease(started[0]["pid"]), self.printed_lease(result))

    def test_stores_the_printed_lease_held__for_acquire_kind_android_emulator(self):
        """the store holds exactly what was printed, `held` (U1 "the store holds it `held`"; D8 "Then, under the lock, the lease becomes `held` and is printed")"""
        result = self.acquire_slot_11()

        self.assertEqual([self.printed_lease(result)], self.stored_leases())
        self.assertEqual("held", self.stored_lease_of(OWNER)["state"])

    def test_stores_the_lease_starting_with_starting_at_serial_and_port_and_no_emulator__before_the_server_starts(self):
        """before anything is run the lease is saved `starting`, `starting_at` now, `serial` and `adb_server_port` from the row, `emulator` null — another command sees the slot taken from the grant on (D8 "A granted Android lease is saved `starting`, with `starting_at`, under the lock"; Formats "`serial` and `adb_server_port` are set from the row when the lease is granted; `emulator` is null until the process has started")"""
        self.android.block(START_SERVER)
        process = self.start_acquiring_slot_11()
        self.wait_until_sdk_blocked(START_SERVER, process)

        stored = self.stored_lease_of(OWNER)

        self.assertEqual(("starting", CLOCK, SERIAL, 5701, None),
                         (stored["state"], stored["starting_at"], stored["serial"], stored["adb_server_port"],
                          stored["emulator"]))

    def test_stores_the_emulators_pid_and_start_time_in_the_starting_lease__before_the_boot_poll_answers(self):
        """once the emulator runs, its pid and the start time `ps` reports are in the stored lease, still `starting` — a command that ends the lease meanwhile must find the process (D8 "its pid and start time saved into the lease under the lock; then about once a second …")"""
        self.android.block(BOOT_COMPLETED)
        process = self.start_acquiring_slot_11()
        self.wait_until_sdk_blocked(BOOT_COMPLETED, process)
        pid = self.android.running_on(CONSOLE_PORT)["pid"]

        stored = self.stored_lease_of(OWNER)

        self.assertEqual(("starting", emulator_record(pid, EMULATOR_STARTED)), (stored["state"], stored["emulator"]))


# MARK: - R7 · usable means all three polls hold; until then the lease stays `starting` (D8)

class UsableMeansAllThree(StartPool):

    def test_has_not_exited_and_status_shows_slot_11_starting_with_the_owner__while_storage_fails(self):
        """`sys.boot_completed` is `1` but the storage `touch` fails: `acquire` keeps polling and `status --json` shows slot 11 `starting`, held by `session-abc` — a booted device whose storage is not up is not usable (D8 "until all three hold"; D14 "A slot's `state` may be `starting`"; U1 "`acquire` has not exited and `status --json` shows slot 11 `starting` with the owner")"""
        self.android.set_exit(STORAGE, 1)
        process = self.start_acquiring_slot_11()
        self.wait_until_called(STORAGE, 2, process)

        _, status = self.status_json()

        self.assertIsNone(process.poll())
        self.assertEqual(("starting", OWNER), (slot_entry(status, ANDROID_SLOT)["state"],
                                               slot_entry(status, ANDROID_SLOT)["owner"]))

    def test_shows_null_serial_and_adb_server_port_for_slot_11__while_its_lease_is_starting(self):
        """a `starting` slot shows no serial and no port — the device is not usable yet (D14 "`serial` and `adb_server_port`, null unless the slot's lease is `held` or `releasing`")"""
        self.android.set_exit(STORAGE, 1)
        process = self.start_acquiring_slot_11()
        self.wait_until_called(STORAGE, 2, process)

        _, status = self.status_json()

        self.assertEqual((None, None), (slot_entry(status, ANDROID_SLOT)["serial"],
                                        slot_entry(status, ANDROID_SLOT)["adb_server_port"]))

    def test_grants_slot_11_held__once_storage_answers_after_failing_twice(self):
        """the storage `touch` fails twice then exits 0: the poll goes on and the lease is granted `held` (D8 "about once a second until all three hold … Then … the lease becomes `held` and is printed"; U1 "Then storage answers: granted")"""
        self.android.set_exits(STORAGE, [1, 1, 0])

        result = self.acquire_slot_11()

        self.assertEqual((0, "held"), (result.returncode, self.printed_lease(result)["state"]), result.stderr)
        self.assertGreaterEqual(len(self.android.adb_calls(STORAGE)), 3)

    def test_grants_slot_11_held__once_boot_completed_answers_1_after_answering_0_twice(self):
        """`sys.boot_completed` answers `0` twice, then `1`: granted, after at least three asks — a first boot takes half a minute (D8 "`… getprop sys.boot_completed` prints `1`"; Landmines "A fresh AVD's first boot took 30 to 34 seconds")"""
        self.android.set_answers(BOOT_COMPLETED, ["0", "0", "1"])

        result = self.acquire_slot_11()

        self.assertEqual((0, "held"), (result.returncode, self.printed_lease(result)["state"]), result.stderr)
        self.assertGreaterEqual(len(self.android.adb_calls(BOOT_COMPLETED)), 3)

    def test_has_not_granted_the_lease__while_boot_completed_keeps_answering_0(self):
        """a device that never finishes booting is never granted (D8 "until all three hold")"""
        self.android.set_answers(BOOT_COMPLETED, ["0"])
        process = self.start_acquiring_slot_11()
        self.wait_until_called(BOOT_COMPLETED, 3, process)

        stored = self.stored_lease_of(OWNER)

        self.assertIsNone(process.poll())
        self.assertEqual("starting", stored["state"])

    def test_has_not_granted_the_lease__while_avd_name_keeps_answering_another_name(self):
        """`ro.boot.qemu.avd_name` answering `Example_AVD_9` keeps the lease `starting` — a serial alone is never trusted, another AVD may be on the port (D8 "`shell getprop ro.boot.qemu.avd_name` prints the row's name"; U1 "`ro.boot.qemu.avd_name` answering another name: never granted (U2 bounds it)")"""
        self.android.set_answers(AVD_NAME, ["Example_AVD_9"])
        process = self.start_acquiring_slot_11()
        self.wait_until_called(AVD_NAME, 3, process)

        stored = self.stored_lease_of(OWNER)

        self.assertIsNone(process.poll())
        self.assertEqual("starting", stored["state"])


# MARK: - R14 · nothing the emulator or adb printed reaches acquire's output (D18)

class StartPrintsOnlyValidatedFields(StartPool):

    def test_prints_nothing_the_fake_emulator_or_adb_printed__for_acquire_kind_android_emulator(self):
        """neither stream of `acquire` carries a line from the emulator or `adb` — what they print is attacker-reachable text (D18 "Nothing the emulator or `adb` printed is echoed"; U1 "nothing the fake `adb` printed appears in any output")"""
        result = self.acquire_slot_11()

        self.assertEqual(0, result.returncode, result.stderr)
        output = both_streams(result)
        self.assertEqual([], [said for said in (ADB_SAID, EMULATOR_SAID, EMULATOR_COMPLAINED) if said in output])


# MARK: - R8 · the store's lock is never held across a start (D17)

class StartOutsideTheLock(StartPool):

    def setUp(self):
        super().setUp()
        self.android.block(BOOT_COMPLETED)
        self.starting = self.start_acquiring_slot_11()
        self.wait_until_sdk_blocked(BOOT_COMPLETED, self.starting)

    def test_finishes_another_status_json__while_a_start_is_in_its_boot_poll(self):
        """`status --json` exits 0 while slot 11's start waits on its boot poll — a lock held across a half-minute boot stalls every agent (D17 "The lock is never held across a start"; U1 "another owner's `robolease status --json` … finish")"""
        process = self.start_robolease("status", "--json", "--spec", str(self.spec_path))

        self.assertEqual(0, self.wait_for_exit(process, timeout=STEP_WAIT))

    def test_grants_another_owner_the_simulator__while_a_start_is_in_its_boot_poll(self):
        """a bare `acquire` by `session-def` is granted slot 1 while slot 11 boots (D17; U1 "and a bare `acquire` both finish")"""
        process = self.start_acquire(OTHER_OWNER)

        self.assertEqual(0, self.wait_for_exit(process, timeout=STEP_WAIT))
        self.assertEqual(1, self.stored_lease_of(OTHER_OWNER)["slot"])

    def test_leaves_the_stores_lock_free__while_a_start_is_in_its_boot_poll(self):
        """the lock can be taken at once during the poll (D17; Invariants "the store's lock is never held across `-list-avds`, a start, a poll or a stop")"""
        self.assertTrue(self.lock_is_free())


if __name__ == "__main__":
    unittest.main()
