"""Every run that is not an Android run with leases (D16, with D3): `ROBOLEASE_SERIALS` and
`ROBOLEASE_ADB_SERVER_PORTS` are removed from its command's environment, and the caller's
`ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT` reach the command as they were. A run with no
`--kind` takes simulators only, whatever Android rows the spec holds.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK, set up
by `tests/lease_harness.py`, on the real clock. The start, `adb`, stop and exit-wait limits are short
through their seams. The pool is the Formats spec: slot 1 `Example Sim 1` and slot 11
`Example_AVD_1` on console port 5600 behind adb server 5701, both listed and free."""
import unittest

from tests.lease_harness import ANDROID_KIND, AndroidRunTestCase, device_id

# What the caller's shell holds when it starts the run.
CALLERS_VARIABLES = {"ANDROID_SERIAL": "x", "ANDROID_ADB_SERVER_PORT": "6001",
                     "ROBOLEASE_SERIALS": "y", "ROBOLEASE_ADB_SERVER_PORTS": "z"}
ANDROID_VARIABLES = ("ANDROID_SERIAL", "ANDROID_ADB_SERVER_PORT")
SERIAL_VARIABLES = ("ROBOLEASE_SERIALS", "ROBOLEASE_ADB_SERVER_PORTS")


class FormatsPool(AndroidRunTestCase):

    def setUp(self):
        super().setUp()
        self.given_formats_pool()

    def run_from_callers_shell(self, *args):
        """`robolease run <args> -- probe` with `CALLERS_VARIABLES` in the wrapper's environment."""
        return self.robolease_run(*args, "--", *self.probe.command(), env=self.env(**CALLERS_VARIABLES))


# MARK: - R7 · a simulator run leaves ANDROID_ as it was and removes the two ROBOLEASE_ names (D16)

class SimulatorRun(FormatsPool):

    def test_sees_the_callers_android_serial_and_adb_server_port__for_a_run_with_no_kind(self):
        """the caller's `ANDROID_SERIAL` `x` and `ANDROID_ADB_SERVER_PORT` `6001` reach a simulator run's command untouched (D16 "a simulator run and `--devices 0` leave the caller's `ANDROID_` variables as they were"; U3 "the probe sees `ANDROID_SERIAL` `x`")"""
        result = self.run_from_callers_shell()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ANDROID_SERIAL": "x", "ANDROID_ADB_SERVER_PORT": "6001"},
                         self.probe.variables(*ANDROID_VARIABLES))

    def test_sees_neither_robolease_serials_nor_robolease_adb_server_ports__for_a_run_with_no_kind(self):
        """the two names are removed, so a command never mistakes an outer run's emulators for its own (D16 "The two `ROBOLEASE_` names are removed from the environment of every other run"; U3 "and no `ROBOLEASE_SERIALS`")"""
        result = self.run_from_callers_shell()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_SERIALS": None, "ROBOLEASE_ADB_SERVER_PORTS": None},
                         self.probe.variables(*SERIAL_VARIABLES))

    def test_runs_on_the_simulator_in_slot_1_and_starts_no_emulator__for_a_run_with_no_kind(self):
        """a bare run takes the simulator, never the Android slot (D3 "So a bare `acquire`, a bare `run` and the session-start hook never get an emulator")"""
        result = self.robolease_run("--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(({"ROBOLEASE_DEVICE_IDS": device_id(1), "ROBOLEASE_DEVICE_ID": device_id(1),
                           "ROBOLEASE_SLOTS": "1"}, []),
                         (self.probe.device_variables(), self.android.emulator_starts()))

    def test_exits_3_never_starting_the_command__for_a_run_with_no_kind_and_devices_2(self):
        """two simulators from a pool of one simulator row cannot be met: the Android row does not count (D3 "A request sees only slots of its kind: … \\"can the pool ever meet it\\" … read those slots alone")"""
        result = self.robolease_run("--devices", "2", "--", *self.probe.command())

        self.assertEqual((3, False, []), (result.returncode, self.probe.has_started(), self.android.emulator_starts()),
                         result.stderr)


# MARK: - R7 · --devices 0 leaves ANDROID_ as it was and removes the two ROBOLEASE_ names (D16)

class NoDevices(FormatsPool):

    def test_sees_the_callers_android_serial_and_adb_server_port__for_devices_0(self):
        """a run with no device leaves the caller's `ANDROID_` variables as they were (D16 "a simulator run and `--devices 0` leave the caller's `ANDROID_` variables as they were"; U3 "The same for `--devices 0`")"""
        result = self.run_from_callers_shell("--devices", "0")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ANDROID_SERIAL": "x", "ANDROID_ADB_SERVER_PORT": "6001"},
                         self.probe.variables(*ANDROID_VARIABLES))

    def test_sees_neither_robolease_serials_nor_robolease_adb_server_ports__for_devices_0(self):
        """a run with no device removes the two names (D16 "removed from the environment of every other run"; U3 "The same for `--devices 0`")"""
        result = self.run_from_callers_shell("--devices", "0")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_SERIALS": None, "ROBOLEASE_ADB_SERVER_PORTS": None},
                         self.probe.variables(*SERIAL_VARIABLES))

    def test_passes_android_through_removes_the_two_names_and_calls_no_sdk_tool__for_kind_android_emulator_devices_0(self):
        """`--kind android-emulator --devices 0` leases nothing, so it is one of the other runs: `ANDROID_` as it was, the two names gone, no `emulator` or `adb` call (D16 "`--devices 0` leave the caller's `ANDROID_` variables as they were"; 002's `--devices 0` "leases none")"""
        result = self.run_from_callers_shell("--kind", ANDROID_KIND, "--devices", "0")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(({"ANDROID_SERIAL": "x", "ANDROID_ADB_SERVER_PORT": "6001",
                           "ROBOLEASE_SERIALS": None, "ROBOLEASE_ADB_SERVER_PORTS": None}, []),
                         (self.probe.variables(*(ANDROID_VARIABLES + SERIAL_VARIABLES)), self.android.calls()))


if __name__ == "__main__":
    unittest.main()
