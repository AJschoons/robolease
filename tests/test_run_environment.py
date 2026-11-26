"""What `robolease run`'s command sees (D12): the granted devices in three variables, in slot
order, and everything else of the wrapper's untouched — environment, standard input, output and
error, working folder — with nothing of the wrapper's own on standard output. With `--devices 0`
the three are removed and the wrapper reads no spec, store or listing.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, on the real clock. A run's command is `tests/run_probe.py`, which
reports what it saw."""
import unittest

from tests.lease_harness import LeaseTestCase, contents_of, device_id, row, sim

STALE = {"ROBOLEASE_DEVICE_IDS": device_id(9), "ROBOLEASE_DEVICE_ID": device_id(9), "ROBOLEASE_SLOTS": "9"}
NONE_OF_THE_THREE = {"ROBOLEASE_DEVICE_IDS": None, "ROBOLEASE_DEVICE_ID": None, "ROBOLEASE_SLOTS": None}


class EnvironmentPool(LeaseTestCase):
    """Slots 1 to 3 on iOS 27.2, listed and free, slot 3's device booted: selection takes slot 3
    first, so slot order and the order of choosing differ."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3, state="Booted"))
        self.probe = self.given_probe()


# MARK: - R6 · the command sees its devices in slot order (D12; RW1)

class DeviceVariables(EnvironmentPool):

    def test_sees_devices_1_and_3_in_slot_order__for_devices_2(self):
        """`ROBOLEASE_DEVICE_IDS` and `ROBOLEASE_SLOTS` list slots 1 and 3 in slot order, `ROBOLEASE_DEVICE_ID` the first — the command would boot the wrong device for slot 1 (D12 "joined by commas, in slot order ... the first of them")"""
        result = self.robolease_run("--devices", "2", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_DEVICE_IDS": "%s,%s" % (device_id(1), device_id(3)),
                          "ROBOLEASE_DEVICE_ID": device_id(1),
                          "ROBOLEASE_SLOTS": "1,3"},
                         self.probe.device_variables())

    def test_sees_its_granted_device_not_the_inherited_one__for_devices_1_when_the_wrapper_held_stale_values(self):
        """values the wrapper inherited are replaced by the grant's (D12 "`ROBOLEASE_DEVICE_IDS`: the device ids ... `ROBOLEASE_SLOTS`: the slot numbers")"""
        result = self.robolease_run("--", *self.probe.command(), env=self.env(**STALE))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_DEVICE_IDS": device_id(3), "ROBOLEASE_DEVICE_ID": device_id(3),
                          "ROBOLEASE_SLOTS": "3"},
                         self.probe.device_variables())


# MARK: - R6 · everything else passes through to the command (D12; RW7)

class PassesThrough(EnvironmentPool):

    def test_hands_the_command_its_standard_input_unread(self):
        """the caller's standard input reaches the command whole (D12 "Everything else passes through: ... standard input"; Invariant "`run` hands its standard input to the command unread")"""
        result = self.robolease_run("--", *self.probe.command("--read-stdin"), input="a line for the command\n")

        self.assertEqual((0, "a line for the command\n"), (result.returncode, self.probe.report()["stdin"]),
                         result.stderr)

    def test_prints_only_what_the_command_prints__on_standard_output(self):
        """the command's standard output is the run's, with nothing of the wrapper's — a caller parsing the command's output would choke on it (D12 "The wrapper prints nothing on standard output")"""
        result = self.robolease_run("--", *self.probe.command("--say", "output of the command"))

        self.assertEqual((0, "output of the command\n"), (result.returncode, result.stdout), result.stderr)

    def test_passes_the_commands_standard_error_through(self):
        """the command's standard error reaches the caller (D12 "standard input, output and error")"""
        result = self.robolease_run("--", *self.probe.command("--say", "output of the command"))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("output of the command\n", result.stderr)

    def test_runs_the_command_in_the_wrappers_working_folder(self):
        """the command starts where the run was started (D12 "the working folder")"""
        folder = self.given_folder("app")

        result = self.robolease_run("--", *self.probe.command(), cwd=folder)

        self.assertEqual((0, str(folder)), (result.returncode, self.probe.report()["cwd"]), result.stderr)

    def test_passes_the_rest_of_the_environment_to_the_command(self):
        """a variable the wrapper had reaches the command unchanged (D12 "the rest of the environment")"""
        result = self.robolease_run("--", *self.probe.command(), env=self.env(EXAMPLE_SETTING="kept as given"))

        self.assertEqual((0, "kept as given"), (result.returncode, self.probe.report()["env"].get("EXAMPLE_SETTING")),
                         result.stderr)


# MARK: - R6 · --devices 0 runs the command with none of the three and touches no state (D12; RW7)

class NoDevices(EnvironmentPool):

    def test_runs_the_command_without_any_of_the_three__when_the_wrapper_held_them(self):
        """`--devices 0` removes all three — a stale id is worse than none (D12 "With `--devices 0` all three are removed from the command's environment")"""
        result = self.robolease_run("--devices", "0", "--", *self.probe.command(), env=self.env(**STALE))

        self.assertEqual((0, NONE_OF_THE_THREE), (result.returncode, self.probe.device_variables()), result.stderr)

    def test_runs_the_command__when_no_spec_file_exists(self):
        """`--devices 0` reads no spec, so a machine with no pool still runs the command (D12 "the wrapper reads no spec"; U1 "with no spec file present at all")"""
        self.spec_path.unlink()

        result = self.robolease_run("--devices", "0", "--", *self.probe.command())

        self.assertEqual((0, True), (result.returncode, self.probe.has_started()), result.stderr)

    def test_calls_no_xcrun__for_devices_0(self):
        """`--devices 0` fetches no listing and shuts nothing down: the fake records no call (D12 "reads no ... listing"; U1 "the fake records no call")"""
        result = self.robolease_run("--devices", "0", "--", *self.probe.command())

        self.assertEqual((0, []), (result.returncode, self.fake.calls()), result.stderr)

    def test_runs_the_command_and_leaves_the_store__when_the_store_is_not_json(self):
        """`--devices 0` reads no store, so a store it could not read does not stop the command, and is left as it was (D12 "the wrapper reads no ... store")"""
        self.given_bytes(self.store_path, b"this is not JSON\n")
        before = contents_of(self.store_path)

        result = self.robolease_run("--devices", "0", "--", *self.probe.command())

        self.assertEqual((0, True, before), (result.returncode, self.probe.has_started(), contents_of(self.store_path)),
                         result.stderr)


if __name__ == "__main__":
    unittest.main()
