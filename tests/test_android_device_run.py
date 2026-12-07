"""`robolease run` with a physical Android device (robolease-014 D3, D7, D10, D13; U1 check 11):
`run --kind android-device` and `run --slot 30` lease the phone, give the command D13's seven
variables with its serial, slot and port 5037, and remove the lease when the command ends with no
`adb` call; `--devices 2` is all or none over usable phones; `--runtime` with the kind is exit 2; and
a killed wrapper's phone lease is reaped `owner-gone`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server and the fake SDK, on the real
clock. A run's command is `tests/run_probe.py`, which reports what it saw."""
import signal
import unittest

from tests.android_device_pool import (
    PHONE_KIND, PHONE_SERIAL, RUN_VARIABLES, SECOND_PHONE_NAME, SECOND_PHONE_SERIAL, SECOND_PHONE_SLOT,
    AndroidDeviceTestCase, phone_row,
)
from tests.fake_adb_server import usb_line
from tests.lease_harness import STARTED, SIM_NAME, reaped_by_slot, row, run_owner

# D13: the base's three with the serial and slot, and the emulator's four with the serial and 5037.
THE_PHONE = {"ROBOLEASE_DEVICE_IDS": "EXAMPLE0SERIAL1", "ROBOLEASE_DEVICE_ID": "EXAMPLE0SERIAL1",
             "ROBOLEASE_SLOTS": "30", "ROBOLEASE_SERIALS": "EXAMPLE0SERIAL1", "ROBOLEASE_ADB_SERVER_PORTS": "5037",
             "ANDROID_SERIAL": "EXAMPLE0SERIAL1", "ANDROID_ADB_SERVER_PORT": "5037"}


class RunPool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed and free; slot 30 `Example Phone`, listed `device`. No store
    until a run writes one. `self.probe` is the command."""

    def setUp(self):
        super().setUp()
        self.given_phone_pool()

    def given_second_phone(self, state=None):
        """Slot 31 `Example Phone 2` in the spec too; its serial listed in `state` beside slot 30's
        usable line, or not listed at all when `state` is None."""
        self.given_spec([row(1, SIM_NAME), phone_row(), phone_row(SECOND_PHONE_SLOT, SECOND_PHONE_NAME,
                                                                 SECOND_PHONE_SERIAL)])
        lines = [usb_line(PHONE_SERIAL)]
        if state is not None:
            lines.append(usb_line(SECOND_PHONE_SERIAL, state))
        self.given_listed(*lines)


# MARK: - R15 · `run --kind android-device` and `run --slot 30` lease the phone and set D13's seven variables (D3, D13; check 11)

class RunByKindOrSlot(RunPool):

    def test_gives_the_command_the_seven_variables_of_the_phone__for_run_kind_android_device(self):
        """the command sees the serial, slot 30 and port 5037 in D13's seven variables — a bare `adb` in it then reaches the held phone on the default server (D13 "sets `ROBOLEASE_DEVICE_ID`, `ROBOLEASE_DEVICE_IDS` and `ROBOLEASE_SLOTS` …, and `ROBOLEASE_SERIALS`, `ROBOLEASE_ADB_SERVER_PORTS`, `ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT`"; check 11 "set the seven variables of D13 to its serial, slot and 5037")"""
        result = self.robolease_run("--kind", PHONE_KIND, "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(THE_PHONE, self.probe.variables(*RUN_VARIABLES))

    def test_gives_the_command_the_seven_variables_of_the_phone__for_run_slot_30(self):
        """`run --slot 30` the same, for that slot (D3, D13; check 11 "`run --slot 30 -- cmd`")"""
        result = self.robolease_run("--slot", "30", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(THE_PHONE, self.probe.variables(*RUN_VARIABLES))

    def test_holds_slot_30_as_a_phone_lease_of_the_run__while_the_command_runs(self):
        """while the command runs the store holds the run's lease on slot 30 in D8's shape — the guard and every other session read it (D8; check 11 "lease the phone")"""
        self.given_wrapper_start_readable(STARTED)
        process = self.start_robolease_run("--slot", "30", "--", *self.probe.command("--wait"))
        self.wait_until_command_started(process)

        held = self.stored_run_leases()

        self.assertEqual([(30, PHONE_KIND, PHONE_SERIAL, PHONE_SERIAL, 5037, None, run_owner(process.pid))],
                         [(entry["slot"], entry["kind"], entry["device_id"], entry["serial"], entry["adb_server_port"],
                           entry["runtime"], entry["owner"]) for entry in held])
        self.probe.let_go()
        self.assertEqual(0, self.wait_for_exit(process))

    def test_removes_its_lease_with_no_adb_call_after_the_command__for_run_kind_android_device(self):
        """the lease is gone after the command, and no `adb` was run on the way in or out (D10 "Ending a device lease by … the end of a `run` … removes it under the lock and runs nothing"; check 11 "remove the lease when the command ends, with no `adb` call")"""
        result = self.robolease_run("--kind", PHONE_KIND, "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], [], [], []), (self.stored_run_leases(), self.adb_calls(), self.android.emulator_calls(),
                                            self.shutdowns()))

    def test_removes_its_lease_with_no_adb_call__for_run_slot_30_no_shutdown(self):
        """`--no-shutdown` is accepted and changes nothing for a phone lease (D10 "`--no-shutdown` is accepted and changes nothing for it")"""
        result = self.robolease_run("--slot", "30", "--no-shutdown", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], []), (self.stored_run_leases(), self.adb_calls()))


# MARK: - R15 · `--devices N --kind android-device` is all or none over usable phones (D7; check 11)

class RunAllOrNone(RunPool):

    def test_exits_3_starting_nothing_and_leasing_nothing__for_run_devices_2_with_one_usable_phone(self):
        """one usable phone cannot meet a request for two: exit 3, no command, no lease (D7 "`run --devices N --kind android-device` is all or none"; check 11 "with one usable phone is exit 3 and leases nothing")"""
        self.given_second_phone(state=None)

        result = self.robolease_run("--devices", "2", "--kind", PHONE_KIND, "--", *self.probe.command())

        self.assertEqual((3, False, []), (result.returncode, self.probe.has_started(), self.stored_leases()),
                         result.stderr)

    def test_gives_the_command_both_serials_in_slot_order__for_run_devices_2_with_two_usable_phones(self):
        """two usable phones: both, in slot order, the first in the single-device variables (D13 "as it does for emulators")"""
        self.given_second_phone(state="device")

        result = self.robolease_run("--devices", "2", "--kind", PHONE_KIND, "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_DEVICE_IDS": "EXAMPLE0SERIAL1,EXAMPLE0SERIAL2",
                          "ROBOLEASE_DEVICE_ID": "EXAMPLE0SERIAL1", "ROBOLEASE_SLOTS": "30,31",
                          "ROBOLEASE_SERIALS": "EXAMPLE0SERIAL1,EXAMPLE0SERIAL2",
                          "ROBOLEASE_ADB_SERVER_PORTS": "5037,5037", "ANDROID_SERIAL": "EXAMPLE0SERIAL1",
                          "ANDROID_ADB_SERVER_PORT": "5037"},
                         self.probe.variables(*RUN_VARIABLES))


# MARK: - R6, R7, R15 · a run with no usable phone, or no readable listing, starts nothing (D5, D7)

class RunRefused(RunPool):

    def test_exits_3_naming_not_authorized_and_starts_nothing__for_run_slot_30_when_the_phone_is_unauthorized(self):
        """a run for a phone that is not usable is exit 3 naming why, and its command never starts (D7 "each slot of the request on a line with its state and reason"; D6)"""
        self.given_phone_state("unauthorized")

        result = self.robolease_run("--slot", "30", "--", *self.probe.command())

        self.assertRefusedWithReason(result, "not authorized")
        self.assertFalse(self.probe.has_started())

    def test_exits_4_naming_the_adb_server_and_starts_nothing__for_run_kind_android_device_when_nothing_listens(self):
        """an unreadable listing is unknown, never "no device": exit 4 naming the adb server and 5037 (D5)"""
        self.adb_server.refuse()

        result = self.robolease_run("--kind", PHONE_KIND, "--", *self.probe.command())

        self.assertAdbServerUnreachable(result)
        self.assertFalse(self.probe.has_started())


# MARK: - R4 · `--runtime` with the kind is exit 2 on `run` too (D3)

class RunUsage(RunPool):

    def test_exits_2_starting_nothing_and_writing_no_store__for_run_kind_android_device_runtime(self):
        """a phone has no runtime: asking for one is a usage error, nothing started (D3 "`--kind android-device` joins `acquire` and `run`", "`--runtime` with `--kind android-device` is exit 2")"""
        result = self.robolease_run("--kind", PHONE_KIND, "--runtime", "iOS 27.2", "--", *self.probe.command())

        self.assertEqual((2, False, False), (result.returncode, self.probe.has_started(), self.store_path.exists()),
                         result.stderr)


# MARK: - R12, R15 · a killed wrapper's phone lease is reaped owner-gone (D9; check 11)

class KilledRun(RunPool):

    def test_reports_slot_30_reaped_owner_gone__for_status_json_after_the_wrapper_is_killed(self):
        """a wrapper killed with SIGKILL gives nothing back; its phone is not stranded, the next `status` reaps it `owner-gone` (D9 "Owner-gone and expired reap it as any lease"; check 11 "A killed wrapper's lease is reaped `owner-gone`")"""
        self.given_wrapper_start_readable(STARTED)
        process = self.start_robolease_run("--slot", "30", "--", *self.probe.command("--wait"))
        self.wait_until_command_started(process)
        self.send(process, signal.SIGKILL)
        self.wait_for_exit(process)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 30, "owner": run_owner(process.pid), "reason": "owner-gone"}],
                         reaped_by_slot(status))


if __name__ == "__main__":
    unittest.main()
