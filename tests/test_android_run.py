"""`robolease run --kind android-emulator` (D16, with D3, D8, D10 and D11): N leases of the kind, all
or none, each started in slot order; the command sees `ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT`
for the first lease and `ROBOLEASE_SERIALS` and `ROBOLEASE_ADB_SERVER_PORTS` comma-joined in slot
order, with the three device variables carrying AVD names and slots; when it ends every emulator is
stopped by D10 and every lease removed. `--no-shutdown` is refused before any lease is taken,
whatever `--devices` says.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK, set up
by `tests/lease_harness.py`, on the real clock. D8's poll is 0.05 s through its seam, and the start,
`adb`, stop and exit-wait limits are short through theirs. A run's command is
`tests/run_probe.py`, which reports what it saw."""
import unittest

from tests.fake_android import EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE, START_SERVER, STORAGE
from tests.lease_harness import (
    AVD_2, AndroidRunTestCase, android_lease, calls_in_short, emulator_record, now, run_owner,
)

ANDROID_VARIABLES = ("ANDROID_SERIAL", "ANDROID_ADB_SERVER_PORT")
SERIAL_VARIABLES = ("ROBOLEASE_SERIALS", "ROBOLEASE_ADB_SERVER_PORTS")


class TwoAndroidRows(AndroidRunTestCase):
    """Slot 1 `Example Sim 1`; slot 11 `Example_AVD_1` on console port 5600 behind adb server 5701;
    slot 12 `Example_AVD_2` on 5602 behind 5702. All listed and free."""

    def setUp(self):
        super().setUp()
        self.given_two_android_rows()


class OneAndroidRow(AndroidRunTestCase):
    """The Formats pool: slot 1 `Example Sim 1` and slot 11 `Example_AVD_1` on 5600 behind 5701,
    both listed and free."""

    def setUp(self):
        super().setUp()
        self.given_formats_pool()


# MARK: - R2 · the command sees the serials and server ports (D16)

class Environment(TwoAndroidRows):

    def test_sees_android_serial_emulator_5600_and_android_adb_server_port_5701__for_devices_2(self):
        """the command sees the first lease's serial and server port in the two variables `adb` reads — without them a bare `adb` in the command reaches the default server or no device (D16 "The command's environment gains `ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT` for the first lease"; U3 "the probe sees `ANDROID_SERIAL` `emulator-5600`, `ANDROID_ADB_SERVER_PORT` `5701`")"""
        result = self.run_android("--devices", "2", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ANDROID_SERIAL": "emulator-5600", "ANDROID_ADB_SERVER_PORT": "5701"},
                         self.probe.variables(*ANDROID_VARIABLES))

    def test_sees_both_serials_and_both_server_ports_comma_joined_in_slot_order__for_devices_2(self):
        """`ROBOLEASE_SERIALS` is `emulator-5600,emulator-5602` and `ROBOLEASE_ADB_SERVER_PORTS` `5701,5702` — a command driving two emulators could not reach the second (D16 "`ROBOLEASE_SERIALS` and `ROBOLEASE_ADB_SERVER_PORTS`, comma-joined in slot order"; U3 "`emulator-5600,emulator-5602` … `5701,5702`")"""
        result = self.run_android("--devices", "2", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_SERIALS": "emulator-5600,emulator-5602", "ROBOLEASE_ADB_SERVER_PORTS": "5701,5702"},
                         self.probe.variables(*SERIAL_VARIABLES))

    def test_sees_the_two_avd_names_and_slots_11_and_12_in_the_device_variables__for_devices_2(self):
        """`ROBOLEASE_DEVICE_IDS` names both AVDs, `ROBOLEASE_DEVICE_ID` the first, `ROBOLEASE_SLOTS` `11,12` (D16 "`ROBOLEASE_DEVICE_ID`, `ROBOLEASE_DEVICE_IDS` and `ROBOLEASE_SLOTS` carry AVD names and slots as 002's D12 says"; D7 "`device_id` … the AVD name"; U3 "`ROBOLEASE_DEVICE_IDS` the two AVD names")"""
        result = self.run_android("--devices", "2", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_DEVICE_IDS": "Example_AVD_1,Example_AVD_2", "ROBOLEASE_DEVICE_ID": "Example_AVD_1",
                          "ROBOLEASE_SLOTS": "11,12"},
                         self.probe.device_variables())


class EnvironmentForOne(OneAndroidRow):

    def test_sees_one_serial_and_one_port_in_all_four_variables__for_devices_1(self):
        """one lease gives each of the four variables one value, no comma (D16 "for the first lease", "comma-joined in slot order")"""
        result = self.run_android("--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ANDROID_SERIAL": "emulator-5600", "ANDROID_ADB_SERVER_PORT": "5701",
                          "ROBOLEASE_SERIALS": "emulator-5600", "ROBOLEASE_ADB_SERVER_PORTS": "5701"},
                         self.probe.variables(*(ANDROID_VARIABLES + SERIAL_VARIABLES)))

    def test_sees_its_own_serial_and_port_not_the_callers__when_the_caller_set_all_four(self):
        """values the caller set are replaced by the lease's — a stale `ANDROID_SERIAL` would send the command's `adb` to another agent's device (D16 "The command's environment gains `ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT` for the first lease"; hook §7: never another serial)"""
        stale = self.env(ANDROID_SERIAL="emulator-5554", ANDROID_ADB_SERVER_PORT="6001",
                         ROBOLEASE_SERIALS="emulator-5554", ROBOLEASE_ADB_SERVER_PORTS="6001")

        result = self.run_android("--", *self.probe.command(), env=stale)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ANDROID_SERIAL": "emulator-5600", "ANDROID_ADB_SERVER_PORT": "5701",
                          "ROBOLEASE_SERIALS": "emulator-5600", "ROBOLEASE_ADB_SERVER_PORTS": "5701"},
                         self.probe.variables(*(ANDROID_VARIABLES + SERIAL_VARIABLES)))


# MARK: - R1 · N leases of the kind, each started in slot order, before the command (D16, D8, D3)

class StartsInSlotOrder(TwoAndroidRows):

    def test_starts_example_avd_1_on_5600_then_example_avd_2_on_5602_each_behind_its_own_server__for_devices_2(self):
        """two emulator starts, slot 11's first, each with D8's exact arguments and its row's `ANDROID_ADB_SERVER_PORT` (D16 "each started in slot order"; D8 "`emulator -avd <name> -port <P> -no-window -no-audio`, with `ANDROID_ADB_SERVER_PORT=<S>`")"""
        result = self.run_android("--devices", "2", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([(["-avd", "Example_AVD_1", "-port", "5600", "-no-window", "-no-audio"], "5701"),
                          (["-avd", "Example_AVD_2", "-port", "5602", "-no-window", "-no-audio"], "5702")],
                         [(call["argv"], call["env"]["ANDROID_ADB_SERVER_PORT"])
                          for call in self.android.emulator_starts()])

    def test_starts_slot_12s_server_only_after_slot_11s_storage_call_answered__for_devices_2(self):
        """the second start begins once the first is usable, not beside it — the re-stamp of D8 exists because the second waits on the first (D16 "each started in slot order"; D8 "`starting_at` is stamped again … when that lease's own start begins, so the second lease of a `run` is not aged by the first's start")"""
        self.run_android("--devices", "2", "--", *self.probe.command())

        calls = self.android.adb_calls()
        last_storage_on_5701 = max(index for index, call in enumerate(calls)
                                   if call["operation"] == STORAGE and call["port"] == "5701")
        first_server_on_5702 = min(index for index, call in enumerate(calls)
                                   if call["operation"] == START_SERVER and call["port"] == "5702")
        self.assertLess(last_storage_on_5701, first_server_on_5702, calls_in_short(calls))

    def test_holds_slots_11_and_12_for_run_pid_with_their_serials_and_running_emulators__while_the_command_runs(self):
        """the command starts only once both leases are `held`, each with its serial, server port and a live emulator (D16 "N leases, all or none … each started"; D8 "Then, under the lock, the lease becomes `held`"; D7 the lease's keys)"""
        process = self.start_run_android("--devices", "2", "--", *self.probe.command("--wait"))
        self.wait_until_command_started(process)

        self.assertEqual([(11, run_owner(process.pid), "held", "emulator-5600", 5701, True),
                          (12, run_owner(process.pid), "held", "emulator-5602", 5702, True)],
                         [(held["slot"], held["owner"], held["state"], held["serial"], held["adb_server_port"],
                           self.android.is_running(held["emulator"]["pid"])) for held in self.stored_run_leases()])


class AllOrNone(TwoAndroidRows):

    def test_exits_3_starting_no_emulator_and_never_the_command__for_devices_3_with_two_android_rows(self):
        """three emulators from a pool of two Android rows can never be met, and the simulator row does not count (D16 "N leases, all or none (002's D10)"; D3 "\\"can the pool ever meet it\\" … read those slots alone")"""
        result = self.run_android("--devices", "3", "--", *self.probe.command())

        self.assertEqual((3, False, []), (result.returncode, self.probe.has_started(), self.android.emulator_starts()),
                         result.stderr)

    def test_exits_3_starting_no_emulator_and_leaving_slot_11_free__for_devices_2_when_slot_12_is_held(self):
        """with one of two Android slots held by another owner the run takes neither and starts nothing (D16 "N leases, all or none (002's D10)")"""
        pid = self.given_running_emulator(AVD_2, 5602, 5702)
        theirs = android_lease(slot=12, name=AVD_2, console_port=5602, adb_server_port=5702,
                               emulator=emulator_record(pid), clock=now())
        self.given_store(theirs)

        result = self.run_android("--devices", "2", "--", *self.probe.command())

        self.assertEqual((3, False, [], [theirs]),
                         (result.returncode, self.probe.has_started(), self.android.emulator_starts(),
                          self.stored_leases()), result.stderr)


# MARK: - R3 · when the command ends, every emulator is stopped and every lease removed (D16, D11, D10)

class GivingBack(TwoAndroidRows):

    def test_saves_kills_and_kills_the_server_on_each_slots_own_server__after_the_command_exits(self):
        """each lease reached `held`, so each stop is D10's: save, `emu kill`, then `kill-server`, on its own server and serial (D11 "Every path that ends an Android lease stops its emulator … the end of a `run`"; D10 "`emu avd snapshot save default_boot`, then `emu kill` … Then `adb -P <S> kill-server`"; U3 "both emulators are stopped by D10")"""
        result = self.run_android("--devices", "2", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([(SNAPSHOT_SAVE, "5701", "emulator-5600"), (EMU_KILL, "5701", "emulator-5600"),
                           (KILL_SERVER, "5701", None)],
                          [(SNAPSHOT_SAVE, "5702", "emulator-5602"), (EMU_KILL, "5702", "emulator-5602"),
                           (KILL_SERVER, "5702", None)]),
                         (self.stop_calls_on("5701"), self.stop_calls_on("5702")))

    def test_ends_both_emulators_by_emu_kill__after_the_command_exits(self):
        """both emulators the run started have ended, each on its `emu kill` — an emulator left running holds 6 to 8 GB and blocks its slot's next start (D11 "An emulator lives as long as its lease"; U3 "both emulators are stopped")"""
        self.run_android("--devices", "2", "--", *self.probe.command())

        self.assertEqual([EMU_KILL, EMU_KILL], [self.android.ended_by(pid) for pid in self.android.launched_pids()])

    def test_leaves_no_lease__after_the_command_exits(self):
        """both leases are gone once the run has exited (D16; U3 "both leases are gone")"""
        result = self.run_android("--devices", "2", "--", *self.probe.command())

        self.assertEqual((0, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_exits_7__when_the_command_exits_7(self):
        """the run's exit status is the command's (U3 "the exit status is the probe's"; 002's D13)"""
        result = self.run_android("--devices", "2", "--", *self.probe.command("--exit", "7"))

        self.assertEqual(7, result.returncode, result.stderr)


# MARK: - R4 · --no-shutdown, --runtime and an unknown kind are refused before anything is taken (D11, D3)

class Refused(TwoAndroidRows):

    def test_exits_2_naming_the_flag_and_the_kind_on_standard_error__for_no_shutdown_with_devices_2(self):
        """`--no-shutdown` cannot be honoured for an emulator, so it is a usage error naming both (D11 "refused for an emulator, exit 2 with the flag and the kind named on standard error … on `run --kind android-emulator`"; U3 "With `--no-shutdown`: exit 2")"""
        result = self.run_android("--devices", "2", "--no-shutdown", "--", *self.probe.command())

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("--no-shutdown", result.stderr)
        self.assertIn("android-emulator", result.stderr)

    def test_never_starts_the_command_takes_no_lease_and_calls_no_sdk_tool__for_no_shutdown_with_devices_2(self):
        """the refusal comes before any lease and any `emulator` or `adb` call (D11 "before any lease is taken" and "the store unchanged"; U3 "the probe never started, no lease taken and no `emulator` or `adb` call recorded")"""
        self.run_android("--devices", "2", "--no-shutdown", "--", *self.probe.command())

        self.assertEqual((False, [], []), (self.probe.has_started(), self.stored_leases(), self.android.calls()))

    def test_exits_2_never_starting_the_command_and_calling_no_sdk_tool__for_no_shutdown_with_devices_0(self):
        """`--devices 0` does not lift the refusal (D11 "on `run --kind android-emulator`, whatever `--devices` says"; U3 "the same with `--devices 0`")"""
        result = self.run_android("--devices", "0", "--no-shutdown", "--", *self.probe.command())

        self.assertEqual((2, False, []), (result.returncode, self.probe.has_started(), self.android.calls()),
                         result.stderr)

    def test_exits_2_never_starting_the_command__for_runtime_with_kind_android_emulator(self):
        """a runtime means nothing for an AVD (D3 "`--runtime` with `--kind android-emulator` is exit 2"; D3 "`acquire` and `run` take `--kind`")"""
        result = self.run_android("--runtime", "iOS 27.2", "--", *self.probe.command())

        self.assertEqual((2, False, [], []),
                         (result.returncode, self.probe.has_started(), self.stored_leases(),
                          self.android.emulator_starts()), result.stderr)

    def test_exits_2_never_starting_the_command__for_kind_watch(self):
        """a kind outside the two is a usage error on `run` as on `acquire` (D3 "any other value is exit 2")"""
        result = self.robolease_run("--kind", "watch", "--", *self.probe.command())

        self.assertEqual((2, False), (result.returncode, self.probe.has_started()), result.stderr)


if __name__ == "__main__":
    unittest.main()
