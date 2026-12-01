"""`run --slot`, `status`, and the guard beside on-request slots (robolease-019 D4, D8, D9, D11; rows
33 to 37): `run --slot 12` hands the command slot 12 and gives it back as the base's `run` does;
`--slot` with `--devices` other than 1 is a usage error; `status` marks an on-request slot and
prints an ordinary one as the base does; the guard allows a held on-request simulator.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import json
import unittest

from tests.lease_harness import (
    CLOCK, OWNER, HookTestCase, LeaseTestCase, OnRequestPool, device_id, row, sim, status_report, status_slot,
)

# `status` of ordinary slots 1 and 2, both free, slot 2 booted.
BASE_JSON = (
    '{"schema": 1, "source": "simctl", "slots": [{"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", '
    '"model": "iPhone 17 Pro", "runtime": "iOS 27.2", "state": "free", "device_id": '
    '"00000000-0000-0000-0000-000000000001", "booted": false, "owner": null, "folder": null, "evidence": null, '
    '"note": null, "reserved_at": null, "serial": null, "adb_server_port": null}, {"slot": 2, "kind": "ios-simulator", "name": "Example Sim 2", '
    '"model": "iPhone 17 Pro", "runtime": "iOS 27.2", "state": "free", "device_id": '
    '"00000000-0000-0000-0000-000000000002", "booted": true, "owner": null, "folder": null, "evidence": null, '
    '"note": null, "reserved_at": null, "serial": null, "adb_server_port": null}], "reaped": [], "waiting": []}\n')
BASE_TEXT = ("slot 1  Example Sim 1  iPhone 17 Pro  iOS 27.2  free  shut down  00000000-0000-0000-0000-000000000001\n"
             "slot 2  Example Sim 2  iPhone 17 Pro  iOS 27.2  free  booted  00000000-0000-0000-0000-000000000002\n"
             "\n"
             "2 of 2 slots free\n")
BASE_SLOT_1_LINE = BASE_TEXT.splitlines()[0]


# MARK: - Rows 33, 34 · `run --slot 12` (D4, D8)

class RunBySlot(OnRequestPool, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_on_request_pool()
        self.probe = self.given_probe()

    def test_gives_the_command_slot_12s_device__for_run_slot_12(self):
        """the three variables name slot 12 and its device (D8 "sets the three variables as the base does"; row 33)"""
        result = self.robolease_run("--slot", "12", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ROBOLEASE_DEVICE_IDS": device_id(12), "ROBOLEASE_DEVICE_ID": device_id(12),
                          "ROBOLEASE_SLOTS": "12"}, self.probe.device_variables())

    def test_gives_slot_12_back_and_shuts_its_device_down_once__after_run_slot_12(self):
        """the lease is gone after the command and the device shut down once, as for any simulator (D8; row 33)"""
        result = self.robolease_run("--slot", "12", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], [device_id(12)]), (self.stored_leases(), self.shutdowns()))

    def test_gives_slot_12_back_and_shuts_nothing_down__after_run_slot_12_no_shutdown(self):
        """`--no-shutdown` leaves the device running (D8; row 33)"""
        result = self.robolease_run("--slot", "12", "--no-shutdown", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], []), (self.stored_leases(), self.shutdowns()))

    def test_exits_2_starting_nothing__for_run_slot_12_with_devices_2_or_0(self):
        """a slot is one device; `--devices 2` or `0` beside it is a usage error (D4 "on `run`, `--devices` other than 1"; row 34)"""
        for devices in ("2", "0"):
            with self.subTest(devices=devices):
                probe = self.given_probe("probe-%s" % devices)

                result = self.robolease_run("--slot", "12", "--devices", devices, "--", *probe.command())

                self.assertEqual((2, False), (result.returncode, probe.has_started()), result.stderr)


# MARK: - Rows 35, 36 · `status` (D9)

class StatusText(OnRequestPool, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)

    def test_says_on_request_on_slot_12s_line_and_not_on_slot_1s__for_status(self):
        """slot 12's line has the words `on request`; slot 1's line is the base's (D9; row 35)"""
        self.given_on_request_pool()

        result = self.status()

        lines = result.stdout.splitlines()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("on request", next(line for line in lines if line.startswith("slot 12 ")))
        self.assertEqual(BASE_SLOT_1_LINE, next(line for line in lines if line.startswith("slot 1 ")))

    def test_prints_the_bases_json_byte_for_byte__for_a_spec_with_no_on_request_row(self):
        """Declared guard where it passes at the base: an ordinary pool's `--json` is unchanged, so no reader of it breaks (D9 "prints what it prints at the base, byte for byte"; row 36)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))

        result = self.status("--json")

        self.assertEqual((0, BASE_JSON), (result.returncode, result.stdout), result.stderr)

    def test_prints_the_bases_text_byte_for_byte__for_a_spec_with_no_on_request_row(self):
        """Declared guard where it passes at the base: an ordinary pool's text is unchanged (D9; row 36)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))

        result = self.status()

        self.assertEqual((0, BASE_TEXT), (result.returncode, result.stdout), result.stderr)


# MARK: - Row 37 · the guard (D11)

class GuardBesideOnRequest(HookTestCase):
    """Declared guard: the guard script is unchanged by this unit (D11), so this passes at the base.
    It protects against a guard that drops a slot entry carrying a key it does not know."""

    def test_allows_boot_of_the_sessions_leased_on_request_simulator(self):
        """a held slot whose entry carries `"on_request": true` passes as any held simulator (D11; row 37)"""
        self.given_robolease_answering(json.dumps(status_report(dict(status_slot(12, 12, owner=OWNER), on_request=True))))

        self.assertAllowed(self.guard_command("xcrun simctl boot %s" % device_id(12)))


if __name__ == "__main__":
    unittest.main()
