"""`robolease run` with a physical device (robolease-013 D3, D5, D8, D10, D11, D15; U2 check 6):
`run --kind ios-device` and `run --slot N` lease usable devices and give the command the three
variables with UDIDs and slot numbers, and give the lease back when the command ends with no
`devicectl` call and no `simctl shutdown`; `--devices N` is all or none over usable devices and
`--devices 0` runs the command with no lease; D3's usage errors are exit 2 with nothing started;
and a killed wrapper's device lease is reaped `owner-gone`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, on the real clock. A run's command is `tests/run_probe.py`, which reports
what it saw."""
import signal
import unittest

from tests.fake_xcrun import DEVICE_LIST, physical_device
from tests.lease_harness import (
    PHONE_UDID, SECOND_PHONE_NAME, SECOND_PHONE_SLOT, SECOND_PHONE_UDID, STARTED, LeaseTestCase, device_lease, device_row,
    reaped_by_slot, row, run_owner, sim, slot_lines_with,
)

NONE_OF_THE_THREE = {"ROBOLEASE_DEVICE_IDS": None, "ROBOLEASE_DEVICE_ID": None, "ROBOLEASE_SLOTS": None}
THE_PHONE = {"ROBOLEASE_DEVICE_IDS": "00000000-1111111111111111", "ROBOLEASE_DEVICE_ID": "00000000-1111111111111111",
             "ROBOLEASE_SLOTS": "20"}


class RunPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed and free; slot 20 `Example Phone`, its phone
    usable. No store until a run writes one."""

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))
        self.probe = self.given_probe()

    def given_second_phone(self, **state):
        """Slot 21 `Example Phone 2` in the spec too, its phone listed with `state` beside slot 20's
        usable one."""
        self.given_spec([row(1, "Example Sim 1"), device_row(),
                         device_row(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_UDID)])
        self.given_device_listing(physical_device(PHONE_UDID), physical_device(SECOND_PHONE_UDID, **state))


# MARK: - R17 · `run --kind ios-device` and `run --slot 20` lease the phone, set the three variables, give it back untouched (D3, D11, D15; check 6)

class RunByKindOrSlot(RunPool):

    def test_gives_the_command_the_phones_udid_and_slot_20__for_run_kind_ios_device(self):
        """the command sees the UDID in both id variables and slot 20 — the UDID is what `xcodebuild -destination id=` and `devicectl --device` take (D15; check 6 "sets the three variables to its UDID and slot")"""
        result = self.robolease_run("--kind", "ios-device", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(THE_PHONE, self.probe.device_variables())

    def test_gives_the_command_the_phones_udid_and_slot_20__for_run_slot_20(self):
        """`run --slot 20` the same, for that slot (D3, D15; check 6 "`run --slot 20 -- cmd` the same for slot 20")"""
        result = self.robolease_run("--slot", "20", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(THE_PHONE, self.probe.device_variables())

    def test_holds_slot_20_as_an_ios_device_lease_of_the_run__while_the_command_runs(self):
        """while the command runs the store holds the run's lease on slot 20 in D9's shape — the guard and every other session read it (D9; check 6 "leases one usable device")"""
        self.given_wrapper_start_readable(STARTED)
        process = self.start_robolease_run("--slot", "20", "--", *self.probe.command("--wait"))
        self.wait_until_started(self.probe)

        held = self.stored_run_leases()

        self.assertEqual([(20, "ios-device", PHONE_UDID, None, run_owner(process.pid))],
                         [(entry["slot"], entry["kind"], entry["device_id"], entry["runtime"], entry["owner"])
                          for entry in held])
        self.probe.let_go()
        self.assertEqual(0, self.wait_for_exit(process))

    def test_removes_its_lease_with_no_devicectl_or_shutdown_after_the_command__for_run_kind_ios_device(self):
        """the lease is gone after the command, and the only `devicectl` call was the listing before it — nothing is done to the device on the way out (D11; check 6 "with no `devicectl` and no `simctl shutdown` after the command")"""
        result = self.robolease_run("--kind", "ios-device", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], [DEVICE_LIST], []),
                         (self.stored_run_leases(), self.devicectl_operations(), self.shutdowns()))

    def test_removes_its_lease_and_shuts_nothing_down__for_run_slot_20_no_shutdown(self):
        """`--no-shutdown` is accepted and changes nothing for a device lease (D11 "`--no-shutdown` is accepted and changes nothing for a device lease")"""
        result = self.robolease_run("--slot", "20", "--no-shutdown", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], [DEVICE_LIST], []),
                         (self.stored_run_leases(), self.devicectl_operations(), self.shutdowns()))


# MARK: - R18 · `--devices N --kind ios-device` is all or none over usable devices (D8; check 6)

class RunAllOrNone(RunPool):

    def test_exits_3_starting_nothing__for_run_devices_2_kind_ios_device_with_one_usable_phone(self):
        """one usable phone cannot meet a request for two: exit 3, no command, no lease (D8 "all or none over usable devices"; check 6 "with one usable device is exit 3 and leases nothing")"""
        self.given_second_phone(connection_state="disconnected")

        result = self.robolease_run("--devices", "2", "--kind", "ios-device", "--", *self.probe.command())

        self.assertEqual((3, False, []), (result.returncode, self.probe.has_started(), self.stored_run_leases()),
                         result.stderr)

    def test_says_too_few_are_usable__for_run_devices_2_kind_ios_device_with_one_usable_phone(self):
        """with one of two phones usable, the refusal's first line says too few are usable — "no usable" would be false while a phone is free (finish review, polish 3)"""
        self.given_second_phone(connection_state="disconnected")

        result = self.robolease_run("--devices", "2", "--kind", "ios-device", "--", *self.probe.command())

        first_line = result.stderr.splitlines()[0].lower() if result.stderr else ""
        self.assertEqual((True, False), ("too few usable" in first_line, "no usable" in first_line), result.stderr)

    def test_gives_the_command_both_udids_in_slot_order__for_run_devices_2_kind_ios_device_with_two_usable_phones(self):
        """two usable phones: both, in slot order, the first in `ROBOLEASE_DEVICE_ID` (D15 "as the base does"; check 6 "with two, both")"""
        self.given_second_phone()

        result = self.robolease_run("--devices", "2", "--kind", "ios-device", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_DEVICE_IDS": "00000000-1111111111111111,22222222-3333333333333333",
                          "ROBOLEASE_DEVICE_ID": "00000000-1111111111111111",
                          "ROBOLEASE_SLOTS": "20,21"},
                         self.probe.device_variables())

    def test_exits_3_starting_nothing_and_leaving_slot_20_free__for_run_devices_2_kind_ios_device_when_slot_21_is_held(self):
        """two usable phones, one held by another owner — one free cannot meet two, so nothing is leased (D8 "all or none over usable devices")"""
        self.given_second_phone()
        self.given_store(device_lease(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_UDID))

        result = self.robolease_run("--devices", "2", "--kind", "ios-device", "--", *self.probe.command())

        self.assertEqual((3, False, []), (result.returncode, self.probe.has_started(), self.stored_run_leases()),
                         result.stderr)



# MARK: - R18 · `--kind ios-device --devices 0` runs the command with no lease, as the base does (check 6)

class RunWithoutALease(RunPool):

    def test_runs_the_command_with_no_device_variables_and_no_devicectl__for_run_kind_ios_device_devices_0(self):
        """`--devices 0` is the base's no-lease run whatever the kind: the command runs, none of the three is set, and nothing is listed (check 6 "runs the command with no lease, as the base's `--devices 0` does")"""
        result = self.robolease_run("--kind", "ios-device", "--devices", "0", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((NONE_OF_THE_THREE, []), (self.probe.device_variables(), self.devicectl_calls()))


# MARK: - R9, R17 · a run with no usable device, or the device service unreachable, starts nothing (D5, D8)

class RunRefused(RunPool):

    def test_exits_3_naming_not_connected_and_starts_nothing__for_run_slot_20_when_the_phone_is_disconnected(self):
        """a run for a phone that is not usable is exit 3 naming why, and its command never starts (D8 "each slot of the request on a line with its state and reason")"""
        self.given_device_listing(physical_device(PHONE_UDID, connection_state="disconnected"))

        result = self.robolease_run("--slot", "20", "--", *self.probe.command())

        self.assertEqual((3, False), (result.returncode, self.probe.has_started()), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr.lower(), 20, "not connected"), result.stderr)

    def test_exits_4_naming_the_device_service_and_starts_nothing__for_run_kind_ios_device_when_the_listing_fails(self):
        """an unreadable listing is unknown, never "no device": exit 4 naming the device service and a sandbox (D5)"""
        self.fake.set_exit(DEVICE_LIST, 1)

        result = self.robolease_run("--kind", "ios-device", "--", *self.probe.command())

        self.assertEqual((4, False), (result.returncode, self.probe.has_started()), result.stderr)
        self.assertIn("device service", result.stderr.lower())
        self.assertIn("sandbox", result.stderr.lower())


# MARK: - R19 · D3's lines on `run` are exit 2, nothing started, no store (D3; check 6)

class RunUsage(RunPool):

    def assertRefusedUsage(self, result, probe):
        self.assertEqual((2, False, False), (result.returncode, probe.has_started(), self.store_path.exists()),
                         result.stderr)

    def test_exits_2_starting_nothing__for_run_slot_20_devices_2(self):
        """a slot is one device; asking it for two is a usage error (D3 "on `run` with `--devices` other than 1, it is exit 2"; check 6)"""
        result = self.robolease_run("--slot", "20", "--devices", "2", "--", *self.probe.command())

        self.assertRefusedUsage(result, self.probe)

    def test_exits_2_starting_nothing__for_run_slot_20_devices_0(self):
        """naming a slot and asking for no device contradict each other (D3; check 6 "`run --slot 20 --devices 0`")"""
        result = self.robolease_run("--slot", "20", "--devices", "0", "--", *self.probe.command())

        self.assertRefusedUsage(result, self.probe)

    def test_exits_2_starting_nothing__for_each_run_line_d3_refuses(self):
        """`run` refuses what `acquire` refuses — a wrong kind or slot quietly read as another would hand the command the wrong device (D3 "`acquire` and `run` take `--kind` … `--slot N` …")"""
        lines = (
            ("kind-tv", ("--kind", "tv")),
            ("slot-0", ("--slot", "0")),
            ("slot-x", ("--slot", "x")),
            ("slot-1", ("--slot", "1")),
            ("slot-99", ("--slot", "99")),
            ("simulator-slot-20", ("--kind", "ios-simulator", "--slot", "20")),
            ("slot-20-runtime", ("--slot", "20", "--runtime", "iOS 27.2")),
            ("device-runtime", ("--kind", "ios-device", "--runtime", "iOS 27.2")),
        )
        for name, line in lines:
            with self.subTest(line=line):
                probe = self.given_probe(name)

                result = self.robolease_run(*line, "--", *probe.command())

                self.assertRefusedUsage(result, probe)


# MARK: - R20 · a killed wrapper's device lease is reaped owner-gone (D10; check 6)

class KilledRun(RunPool):

    def test_reports_slot_20_reaped_owner_gone__for_status_json_after_the_wrapper_is_killed(self):
        """a wrapper killed with SIGKILL gives nothing back; its phone is not stranded, the next command reaps it `owner-gone` (D10 "Owner-gone and expired reap it as any lease"; check 6)"""
        self.given_wrapper_start_readable(STARTED)
        process = self.start_robolease_run("--slot", "20", "--", *self.probe.command("--wait"))
        self.wait_until_started(self.probe)
        self.send(process, signal.SIGKILL)
        self.wait_for_exit(process)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 20, "owner": run_owner(process.pid), "reason": "owner-gone"}], reaped_by_slot(status))


if __name__ == "__main__":
    unittest.main()
