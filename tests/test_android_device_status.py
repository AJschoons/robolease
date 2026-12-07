"""`robolease status` with an `android-device` row (robolease-014 D4, D5, D8, D9, D11; U1 check 7):
slot 30's entry in "Formats"' shape, `free`, `leased` with its owner, `serial` and `adb_server_port`
5037, or `reserved`, a held or reserved slot carrying the reason when the phone is not usable;
exit 0 and no simulator listing for a spec of the phone alone; a stored phone lease outside D8's
shape, the base's unreadable-store error; and, for a spec with no `android-device` row, no
connection to the default server and the base's output byte for byte. The reasons themselves are
in `test_android_device_reasons`, the unreadable listing in `test_android_device_listing`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server. Now is the clock seam,
`CLOCK`."""
import unittest

from tests.android_device_pool import (
    FORMATS_ENTRY, FORMATS_FREE, NOT_CONNECTED, OFFLINE, PHONE_SERIAL, PHONE_SLOT, UNREACHABLE,
    AndroidDeviceTestCase, phone_lease, phone_row,
)
from tests.fake_adb_server import usb_line
from tests.lease_harness import (
    ADB_SERVER_PORT, ANDROID_SLOT, AVD_1, CLOCK, CONSOLE_PORT, OTHER_OWNER, SIM_NAME, android_row, contents_of,
    device_row, emulator_record, lease, reservation, row, sim, slot_entry,
)

# `status --json` and `status` at the base for `SimulatorOnlyPool`'s Given: `tests/test_device_status.py`'s
# `BASE_STATUS_JSON` and `BASE_STATUS_TEXT`, which that suite pins green at ab0831e for the same Given.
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
# Slot 30 held by `session-def` from `/Users/you/work/app` on the default time limit (D11).
HELD_ENTRY = dict(FORMATS_FREE, state="leased", owner="session-def", folder="app",
                  evidence={"type": "ttl", "seconds": 43200}, serial="EXAMPLE0SERIAL1", adb_server_port=5037)


class PhonePool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed shut down and free; slot 30 `Example Phone`, listed `device`.
    Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_phone_pool()


# MARK: - R9 · slot 30's entry is "Formats"' shape: free, leased with serial and 5037, or reserved (D11; check 7)

class PhoneSlotEntry(PhonePool):

    def test_shows_the_formats_entry_free_with_reason_null__when_the_phone_is_listed_and_unheld(self):
        """a usable unheld phone is "Formats"' entry with `free` and `reason` null, `serial` and `adb_server_port` null while unleased (D11; check 7 "Phone listed and free: slot 30's entry is \"Formats\" with `state` `free`, `reason` null")"""
        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_FREE, entry)

    def test_shows_slot_30_leased_with_its_owner_serial_and_port_5037__when_another_owner_holds_it(self):
        """a held phone is `leased` with owner, folder and evidence as any slot, and `serial` and `adb_server_port` 5037 — the guard reads those two of leased slots (D11 "`serial` and `adb_server_port` set only while the slot is leased"; check 7 "Held: `leased`, the owner, `serial` the serial and `adb_server_port` 5037")"""
        self.given_store(phone_lease(owner=OTHER_OWNER, clock=CLOCK))

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(HELD_ENTRY, entry)

    def test_shows_slot_30_reserved_with_its_note_and_reason_null__when_reserved_and_listed(self):
        """a reserved usable phone is `reserved`, its note and time shown, no reason and no serial (D11 "`state` one of `free`, `leased`, `reserved`, `unavailable`, `reason` null or D5's and D6's text")"""
        self.given_store(reservations=[reservation(30, "demo run", CLOCK)])

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_FREE, state="reserved", note="demo run", reserved_at=CLOCK), entry)


# MARK: - R9, R12 · a held or reserved phone that is not usable keeps its state and carries the reason (D5, D9, D11; check 7)

class HeldOrReservedAndUnusable(PhonePool):

    def test_shows_slot_30_leased_with_reason_offline_and_reaps_nothing__when_the_held_phone_goes_offline(self):
        """a held phone that drops to `offline` stays `leased` to its holder, says why, and is not reaped — a reboot would otherwise hand it to another session mid-test (D9 "a held device that is no longer usable keeps its lease: its slot is `leased` and carries the reason"; check 7 "Held and then `offline`: `leased`, `reason` `offline`, nothing reaped")"""
        held = phone_lease(owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(held)
        self.given_phone_state("offline")

        result, status = self.status_json()

        self.assertEqual((0, []), (result.returncode, status["reaped"]), result.stderr)
        self.assertEqual(dict(HELD_ENTRY, reason=OFFLINE), slot_entry(status, PHONE_SLOT))
        self.assertEqual([held], self.stored_leases())

    def test_shows_slot_30_leased_with_reason_adb_server_unreachable__when_nothing_listens(self):
        """with the listing unreadable a held phone stays `leased` to its owner and carries `adb server unreachable` (D5 "a leased or reserved one carries that reason")"""
        self.given_store(phone_lease(owner=OTHER_OWNER, clock=CLOCK))
        self.adb_server.refuse()

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(HELD_ENTRY, reason=UNREACHABLE), entry)

    def test_shows_slot_30_reserved_with_reason_not_connected__when_reserved_and_not_listed(self):
        """`reserved` wins and the reason rides along, `serial` null as for any unleased slot (D11; check 7 "Reserved and not connected: `reserved`, `reason` `not connected`")"""
        self.given_store(reservations=[reservation(30, None, CLOCK)])
        self.given_listed()

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_ENTRY, state="reserved", reason=NOT_CONNECTED, reserved_at=CLOCK), entry)

    def test_shows_slot_30_reserved_with_reason_adb_server_unreachable__when_nothing_listens(self):
        """a reserved slot with the listing unreadable carries `adb server unreachable` (D5 "a leased or reserved one carries that reason")"""
        self.given_store(reservations=[reservation(30, None, CLOCK)])
        self.adb_server.refuse()

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("reserved", UNREACHABLE), (entry["state"], entry["reason"]))


# MARK: - R9 · a spec of the phone alone: exit 0 and no simulator listing (D11; check 7)

class PhoneOnlySpec(AndroidDeviceTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([phone_row()])
        self.given_listed(usb_line(PHONE_SERIAL))

    def test_shows_slot_30_free_exits_0_and_calls_no_xcrun__for_a_spec_of_slot_30_alone(self):
        """with no simulator row `status` asks no `xcrun` and still prints the phone, exit 0 (D11 "A spec whose rows are all Android kinds reads no simulator listing in `status`"; check 7 "A spec of slot 30 alone: exit 0 and no `xcrun` call recorded")"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([FORMATS_FREE], status["slots"])
        self.assertEqual([], self.fake.calls())

    def test_shows_slot_30_unreachable_and_exits_0__for_a_spec_of_slot_30_alone_when_nothing_listens(self):
        """no known slot at all is still exit 0 when the spec has a phone row — at the base it would be exit 4 (D11 "`status` exits 0 whenever the spec has an `android-device` row, the listing read or not")"""
        self.adb_server.refuse()

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([dict(FORMATS_ENTRY, reason=UNREACHABLE)], status["slots"])


# MARK: - R10 · a stored phone lease outside D8's shape is the base's unreadable-store error (D8)

class StoredPhoneLeaseShape(PhonePool):

    def assertRefusesTheStoreHolding(self, stored):
        self.given_store(stored)
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertUnreadableStateError(result, self.store_path, before)

    def test_exits_5_naming_the_store__for_a_stored_phone_lease_whose_adb_server_port_is_not_5037(self):
        """a phone lease names the default server, 5037; one naming 5701 would send its holder to an emulator's server (D8 "`adb_server_port`, 5037", "A stored lease of the kind outside this shape is the base's unreadable-store error")"""
        self.assertRefusesTheStoreHolding(dict(phone_lease(clock=CLOCK), adb_server_port=5701))

    def test_exits_5_naming_the_store__for_a_stored_phone_lease_with_no_serial(self):
        """`serial` is one of D8's keys (D8 "two keys the emulator lease already has: `serial`, the same serial, and `adb_server_port`")"""
        stored = phone_lease(clock=CLOCK)
        del stored["serial"]

        self.assertRefusesTheStoreHolding(stored)

    def test_exits_5_naming_the_store__for_a_stored_phone_lease_marked_releasing(self):
        """a phone lease is only ever `held` — a releasing one would wait on a stop nothing runs (D8 "Its `state` is only ever `held`")"""
        self.assertRefusesTheStoreHolding(dict(phone_lease(clock=CLOCK), state="releasing", releasing_at=CLOCK - 10))

    def test_exits_5_naming_the_store__for_a_stored_phone_lease_with_an_emulator(self):
        """a phone lease has no `emulator` — one with a pid would have a reaper stop a process for it (D8 "it has no `emulator` and no `starting_at`")"""
        self.assertRefusesTheStoreHolding(dict(phone_lease(clock=CLOCK), emulator=emulator_record(4242)))

    def test_exits_5_naming_the_store__for_a_stored_phone_lease_with_starting_at(self):
        """a phone lease has no `starting_at` (D8 "it has no `emulator` and no `starting_at`")"""
        self.assertRefusesTheStoreHolding(dict(phone_lease(clock=CLOCK), starting_at=None))

    def test_exits_5_naming_the_store__for_a_stored_phone_lease_with_a_runtime(self):
        """a phone lease's `runtime` is null (D8 "`runtime` null")"""
        self.assertRefusesTheStoreHolding(dict(phone_lease(clock=CLOCK), runtime="iOS 27.2"))


# MARK: - R18 · a spec with no `android-device` row is as at the base, and connects to no adb server (Goal, D4; check 7)

class SimulatorOnlyPool(AndroidDeviceTestCase):
    """Slots 1 and 2, the base's simulators: slot 1 listed booted and free, slot 2 listed shut down
    and held by `session-def` from `/Users/you/work/app` on a time limit. The fake server lists the
    phone. No `android-device` row. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, SIM_NAME), row(2, "Example Sim 2")])
        self.given_devices(sim(SIM_NAME, 1, state="Booted"), sim("Example Sim 2", 2))
        self.given_listed(usb_line(PHONE_SERIAL))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, cwd="/Users/you/work/app", clock=CLOCK))

    def test_prints_the_bases_json_byte_for_byte_and_connects_to_no_adb_server__for_status_json(self):
        """with no phone row `status --json` is the base's output exactly and the default server is not asked — every reader of the base's status keeps working (Goal "every … `status` entry … is as at the base"; D4 "fetched only when the spec has an `android-device` row"; check 7)"""
        result = self.status("--json")

        self.assertEqual((0, BASE_STATUS_JSON, ""), (result.returncode, result.stdout, result.stderr))
        self.assertEqual(0, self.connections())

    def test_prints_the_bases_text_byte_for_byte_and_connects_to_no_adb_server__for_text_status(self):
        """with no phone row text `status` is the base's output exactly, and no connection is made (Goal; D4; check 7)"""
        result = self.status()

        self.assertEqual((0, BASE_STATUS_TEXT, ""), (result.returncode, result.stdout, result.stderr))
        self.assertEqual(0, self.connections())


class EmulatorPoolWithoutPhone(AndroidDeviceTestCase):

    def test_connects_to_no_adb_server__for_status_json_on_the_emulator_formats_pool(self):
        """an `android-emulator` row is not a phone row: its slots have their own servers, and the default server is not read for them (D4 "fetched only when the spec has an `android-device` row"; Invariants "with no `android-device` row in the spec, no command connects to port 5037")"""
        self.given_clock(CLOCK)
        self.given_formats_pool()
        self.given_listed(usb_line(PHONE_SERIAL))

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(0, self.connections())


class EmulatorAndIosDevicePool(AndroidDeviceTestCase):
    """Slot 11 `Example_AVD_1`, its AVD in the AVD home, and slot 20 an `ios-device` row; no
    simulator row and no phone row; the fake `xcrun` would list `Example Sim 1` if asked."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([android_row(ANDROID_SLOT, AVD_1, CONSOLE_PORT, ADB_SERVER_PORT), device_row()])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1)

    def test_reports_source_none_and_runs_no_simctl__for_status_json(self):
        """a spec with an emulator row and no simulator row reads no simulator listing, an `ios-device` row beside it or not, as at the base, whose rule is "an emulator row and no simulator row" (`ab0831e:robolease/cli.py:1043-1046`); Goal "For a spec with no `android-device` row, every … `status` entry … is as at the base"; D11 "as an emulators-only one does at the base"; gate U1 F1"""
        result, status = self.status_json()

        self.assertEqual((0, "none"), (result.returncode, status["source"]), result.stderr)
        self.assertEqual([], [call for call in self.fake.calls() if call["argv"][:1] == ["simctl"]])
        self.assertEqual(0, self.connections())


class IosDeviceAndPhonePool(AndroidDeviceTestCase):
    """Slot 20 an `ios-device` row and slot 30 the phone, listed on the default server; no simulator
    row and no emulator row; the fake `xcrun` would list `Example Sim 1` if asked."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([device_row(name="Example iPad"), phone_row()])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_listed(usb_line(PHONE_SERIAL))

    def test_shows_both_slots_exits_0_and_runs_no_simctl__for_status_json(self):
        """robolease-029 row 14: a spec of an `ios-device` row and an `android-device` row, no simulator row: `status --json` exits 0, prints slots 20 and 30, and the fake `xcrun` records no `simctl` call (`wants_no_simulator_listing`, "an Android row of either kind and no simulator row"; gate U1 §10)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([20, PHONE_SLOT], [entry["slot"] for entry in status["slots"]])
        self.assertEqual([], [call for call in self.fake.calls() if call["argv"][:1] == ["simctl"]])


if __name__ == "__main__":
    unittest.main()
