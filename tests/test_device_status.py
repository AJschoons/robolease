"""`robolease status` with an `ios-device` row (robolease-013 D5, D6, D9, D13; U1 check 7): the
device's slot entry in "Formats"' shape, `free`, `unavailable` with `not connected` or `device
service unreachable`, or `leased` with its owner; exit 0 whenever the spec has a device row; the
`device_id` as the listing writes it, else the row's; the text form; a stored device lease outside
D9's shape; and, for a spec with no device row, no `devicectl` and the base's output byte for byte.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import DEVICE_LIST, physical_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, PHONE_SLOT, PHONE_UDID, LeaseTestCase, contents_of, device_lease, device_row, lease,
    row, sim, slot_entry, slot_lines_with,
)

# Slot 20's entry of "Formats" (D13), unavailable and not connected.
FORMATS_UNAVAILABLE = {"slot": 20, "kind": "ios-device", "name": "Example Phone", "model": None, "runtime": None,
                       "state": "unavailable", "reason": "not connected", "device_id": "00000000-1111111111111111",
                       "booted": None, "owner": None, "folder": None, "evidence": None, "note": None,
                       "reserved_at": None, "serial": None, "adb_server_port": None}
# The same entry for a usable device no one holds: `state` `free`, `reason` null (check 7).
FORMATS_FREE = dict(FORMATS_UNAVAILABLE, state="free", reason=None)
# Slot 1's entry at the base, 8e3fa4f (`broker.slot_entry`): a listed, shut-down, free simulator.
BASE_SLOT_1 = {"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro",
               "runtime": "iOS 27.2", "state": "free", "device_id": "00000000-0000-0000-0000-000000000001",
               "booted": False, "owner": None, "folder": None, "evidence": None, "note": None, "reserved_at": None,
               "serial": None, "adb_server_port": None}

# `status --json` and `status` at the base, 8e3fa4f, for `SimulatorOnlyPool`'s Given: `broker.report`
# and `cli.status_text`, with the key order `json.dumps` keeps.
BASE_STATUS_JSON = (
    '{"schema": 1, "source": "simctl", "slots": ['
    '{"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro", "runtime": "iOS 27.2", '
    '"state": "free", "device_id": "00000000-0000-0000-0000-000000000001", "booted": true, "owner": null, '
    '"folder": null, "evidence": null, "note": null, "reserved_at": null, "serial": null, "adb_server_port": null}, '
    '{"slot": 2, "kind": "ios-simulator", "name": "Example Sim 2", "model": "iPhone 17 Pro", "runtime": "iOS 27.2", '
    '"state": "leased", "device_id": "00000000-0000-0000-0000-000000000002", "booted": false, '
    '"owner": "session-def", "folder": "app", "evidence": {"type": "ttl", "seconds": 43200}, "note": null, '
    '"reserved_at": null, "serial": null, "adb_server_port": null}], "reaped": [], "waiting": []}\n'
)
BASE_STATUS_TEXT = (
    "slot 1  Example Sim 1  iPhone 17 Pro  iOS 27.2  free  booted  00000000-0000-0000-0000-000000000001\n"
    "slot 2  Example Sim 2  iPhone 17 Pro  iOS 27.2  leased  shut down  00000000-0000-0000-0000-000000000002"
    "  session-def (app)  time limit 43200s\n"
    "\n"
    "1 of 2 slots free\n"
)


class PhoneAndSimPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed, shut down and free; slot 20 `Example Phone`,
    its device listed paired, Developer Mode on and connected. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))


# MARK: - R14 · a device slot's entry is "Formats"' shape: free, unavailable with a reason, or leased (D13; check 7)

class DeviceSlotEntry(PhoneAndSimPool):

    def test_shows_slot_20_free_with_reason_null_and_exits_0__when_the_phone_is_listed_and_unheld(self):
        """a usable unheld phone is "Formats"' entry with `free` and `reason` null — the guard and agents read these keys (D13; check 7)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_FREE, slot_entry(status, PHONE_SLOT))

    def test_shows_slot_20_unavailable_not_connected_with_the_rows_udid__when_no_physical_entry_has_it(self):
        """a phone not in the listing is "Formats"' entry exactly: `unavailable`, `not connected`, `device_id` the row's (D6, D13 "the listing's, else the row's"; check 7)"""
        self.given_device_listing()

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_UNAVAILABLE, slot_entry(status, PHONE_SLOT))

    def test_shows_slot_20_unavailable_device_service_unreachable_and_slot_1_as_at_the_base__when_the_listing_fails(self):
        """an unreadable listing is unknown, not "no device": slot 20 says so, `status` still exits 0, and slot 1 is untouched — exit 4 would make the guard allow everything (D5, D13; check 7)"""
        self.fake.set_exit(DEVICE_LIST, 1)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_UNAVAILABLE, reason="device service unreachable"),
                         slot_entry(status, PHONE_SLOT))
        self.assertEqual(BASE_SLOT_1, slot_entry(status, 1))

    def test_shows_slot_20_leased_with_its_owner_folder_and_evidence__when_another_owner_holds_it(self):
        """a held usable phone is `leased` with the owner, folder and evidence as a simulator's, `reason` null — the guard reads `owner` and `device_id` of leased slots (D13; check 7)"""
        self.given_store(device_lease(owner=OTHER_OWNER, cwd="/Users/you/work/app", clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_FREE, state="leased", owner=OTHER_OWNER, folder="app",
                              evidence={"type": "ttl", "seconds": 43200}),
                         slot_entry(status, PHONE_SLOT))

    def test_shows_the_udid_as_the_listing_writes_it__for_a_lower_case_row_and_an_upper_case_listing(self):
        """`device_id` is the listing's spelling when the device is listed — the one `devicectl` and the guard compare with (D13 "the listing's, else the row's")"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="aaaaaaaa-bbbbbbbbbbbbbbbb")])
        self.given_device_listing(physical_device("AAAAAAAA-BBBBBBBBBBBBBBBB"))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("free", "AAAAAAAA-BBBBBBBBBBBBBBBB"),
                         (slot_entry(status, PHONE_SLOT).get("state"), slot_entry(status, PHONE_SLOT).get("device_id")))

    def test_shows_the_udid_as_the_listing_writes_it__for_a_listed_phone_that_is_not_connected(self):
        """a listed phone that is not usable still shows the listing's spelling — the idle wired phone of findings P4 is the common case (D13 "the listing's, else the row's")"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="aaaaaaaa-bbbbbbbbbbbbbbbb")])
        self.given_device_listing(physical_device("AAAAAAAA-BBBBBBBBBBBBBBBB", connection_state="disconnected"))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("unavailable", "not connected", "AAAAAAAA-BBBBBBBBBBBBBBBB"),
                         tuple(slot_entry(status, PHONE_SLOT).get(key) for key in ("state", "reason", "device_id")))



# MARK: - R15 · status exits 0 whenever the spec has a device row, whatever the listings say (D13; check 7)

class DeviceOnlySpec(LeaseTestCase):

    def test_exits_0_with_slot_20_unavailable_device_service_unreachable__for_a_device_only_spec_and_a_failed_listing(self):
        """with only slot 20 and an unreadable listing `status` is exit 0 and prints the slot — at the base no known slot is exit 4 (D13 "exits 0 whenever … the spec has an `ios-device` row"; check 7)"""
        self.given_clock(CLOCK)
        self.given_spec([device_row()])
        self.fake.set_exit(DEVICE_LIST, 1)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([dict(FORMATS_UNAVAILABLE, reason="device service unreachable")], status["slots"])


# MARK: - R16 · the text form shows a device slot's facts (D13)

class DeviceSlotText(PhoneAndSimPool):

    def test_prints_slot_20s_name_state_reason_and_udid_on_its_line__when_the_phone_is_not_listed(self):
        """text `status` carries what JSON does for the phone: its label, `unavailable`, `not connected` and the udid on slot 20's line (D13 "The text form shows the same facts"; assumed Q6)"""
        self.given_device_listing()

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(result.stdout, PHONE_SLOT, "Example Phone", "unavailable", "not connected",
                                        PHONE_UDID), result.stdout)

    def test_prints_slot_20s_holder_on_its_line__when_another_owner_holds_it(self):
        """text `status` names who holds the phone on its line, as for a simulator (D13; assumed Q6)"""
        self.given_store(device_lease(owner=OTHER_OWNER, clock=CLOCK))

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(result.stdout, PHONE_SLOT, "Example Phone", "leased", OTHER_OWNER),
                        result.stdout)


# MARK: - R17 · a stored device lease outside D9's shape is the base's unreadable-store error (D9)

class StoredDeviceLeaseShape(PhoneAndSimPool):

    def test_exits_5_naming_the_store__for_a_stored_device_lease_with_a_runtime(self):
        """a device lease's `runtime` is null — one carrying a runtime is not D9's shape and the store is refused, left as it was (D9 "`runtime` null … outside this shape is the base's unreadable-store error")"""
        self.given_store(device_lease(owner=OTHER_OWNER, runtime="iOS 27.2", clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertUnreadableStateError(result, self.store_path, before)

    def test_exits_5_naming_the_store__for_a_stored_device_lease_marked_releasing(self):
        """a device lease is only ever `held` — a releasing one would wait on a shutdown nothing runs (D9 "Its `state` is only ever `held`"; assumed Q7)"""
        self.given_store(device_lease(owner=OTHER_OWNER, state="releasing", releasing_at=CLOCK - 10, clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertUnreadableStateError(result, self.store_path, before)


# MARK: - R18 · a spec with no device row runs no devicectl and prints the base's status byte for byte (D4, D13; check 7)

class SimulatorOnlyPool(LeaseTestCase):
    """Slots 1 and 2, the base's simulators: slot 1 listed booted and free, slot 2 listed shut down
    and held by `session-def` from `/Users/you/work/app` on a time limit. No waiter, no device row."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2))
        self.given_device_listing(physical_device(PHONE_UDID))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, cwd="/Users/you/work/app", clock=CLOCK))

    def test_prints_the_bases_json_byte_for_byte_and_runs_no_devicectl__for_status_json(self):
        """with no device row `status --json` is the base's output exactly, `reason` nowhere, and no `devicectl` runs — every reader of the base's status keeps working (D13 "A simulator slot entry is exactly the base's"; D4; check 7)"""
        result = self.status("--json")

        self.assertEqual((0, BASE_STATUS_JSON, ""), (result.returncode, result.stdout, result.stderr))
        self.assertEqual([], self.devicectl_calls())

    def test_prints_the_bases_text_byte_for_byte_and_runs_no_devicectl__for_text_status(self):
        """with no device row text `status` is the base's output exactly, and no `devicectl` runs (D13; D4; check 7)"""
        result = self.status()

        self.assertEqual((0, BASE_STATUS_TEXT, ""), (result.returncode, result.stdout, result.stderr))
        self.assertEqual([], self.devicectl_calls())


if __name__ == "__main__":
    unittest.main()
