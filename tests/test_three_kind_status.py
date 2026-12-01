"""`status` on a pool of three kinds (robolease-021 D5, D13; U2 rows 38 to 41): every slot entry
carries `serial` and `adb_server_port`, null unless the slot's lease is `held` or `releasing` on an
emulator; a device entry keeps `reason`, an on-request entry keeps `"on_request": true`; the text
form has a line per slot and never the word `None`. One kind's listing, failed, makes that kind's
slots `missing` and says nothing of another kind's slots or leases.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`, on `tests/three_kind_pool.py`'s pool
and the real clock."""
import re
import unittest

from tests.fake_android import LIST_AVDS
from tests.lease_harness import device_id, lines_naming, slot_entry
from tests.three_kind_pool import (
    A, ALL_SLOTS, AVD_1, AVD_2, AVD_4, LETTERED, ThreeKindTestCase, entry_named, phone_lease, simulator_lease_on,
)

NONE_WORD = re.compile(r"\bNone\b")


def facts_of(entry):
    """What row 40 and row 41 compare of a slot entry: its state, owner, device id, serial and port."""
    return (entry["state"], entry["owner"], entry["device_id"], entry.get("serial"), entry.get("adb_server_port"))


# MARK: - Row 38 · the pool all free (D5)

class AllFree(ThreeKindTestCase):

    def test_gives_six_entries_serial_and_adb_server_port_both_null__for_status_json(self):
        """each of the six entries carries both keys, null — a simulator, a device and an on-request entry included (D5 "Every `status` slot entry carries `serial` and `adb_server_port`, null unless …"; row 38)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([(slot, True, None, True, None) for slot in ALL_SLOTS],
                         sorted((entry["slot"], "serial" in entry, entry.get("serial"), "adb_server_port" in entry,
                                 entry.get("adb_server_port")) for entry in status["slots"]))

    def test_keeps_reason_on_slot_20s_entry__for_status_json(self):
        """the device entry keeps its `reason` key beside the two new ones (D5 "A device entry keeps `reason`"; row 38)"""
        _, status = self.status_json()

        self.assertIn("reason", slot_entry(status, 20))

    def test_shows_all_six_slots_free__for_status_json(self):
        """the free count is six: every slot is free, the on-request one included (D5; 019's D9 "The free count stays the base's: every free slot"; row 38)"""
        _, status = self.status_json()

        self.assertEqual(["free"] * 6, [entry["state"] for entry in status["slots"]])

    def test_prints_a_line_per_slot_with_its_name__for_status(self):
        """the text form has a line for each of the six slots, carrying the slot's name (D5 "The text form shows the same facts", 010's D14; row 38)"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], [slot for slot in ALL_SLOTS if not entry_named(result.stdout, slot)], result.stdout)

    def test_says_example_avd_4_and_on_request_on_slot_14s_line__for_status(self):
        """slot 14's line has its AVD and the words `on request` (019's D9 "The text form's line for an on-request slot has the words `on request`"; row 38)"""
        result = self.status()

        self.assertTrue([line for line in lines_naming(result.stdout, 14) if AVD_4 in line and "on request" in line],
                        result.stdout)

    def test_prints_no_none__for_status(self):
        """no line has the word `None` — a null serial printed raw (D5; row 38)"""
        result = self.status()

        self.assertNotRegex(result.stdout, NONE_WORD)


# MARK: - Row 39 · `a` holds slots 1, 14 and 20 (D5)

class HoldsOneOfEachKind(ThreeKindTestCase):
    """`a` holds slot 1, slot 14 with its emulator running, and slot 20."""

    def setUp(self):
        super().setUp()
        self.given_store(simulator_lease_on(1, A), self.held_android_lease(14, A), phone_lease(A))

    def test_shows_slot_14_on_emulator_5606_port_5704_booted_with_null_model_and_runtime__for_status_json(self):
        """slot 14's entry gives the caller its serial and server port, booted, with no model or runtime (D5; 010's D14; row 39)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        entry = slot_entry(status, 14)
        self.assertEqual(("emulator-5606", 5704, True, None, None),
                         (entry["serial"], entry["adb_server_port"], entry["booted"], entry["model"], entry["runtime"]))

    def test_shows_serial_and_adb_server_port_null_on_slots_1_and_20__for_status_json(self):
        """a leased simulator and a leased device have both keys, null (D5 "null unless the slot's lease is `held` or `releasing` on an emulator"; row 39)"""
        _, status = self.status_json()

        self.assertEqual([(None, None), (None, None)],
                         [(slot_entry(status, slot)["serial"], slot_entry(status, slot)["adb_server_port"])
                          for slot in (1, 20)])

    def test_shows_the_serial_and_the_port_on_slot_14s_line_and_no_none__for_status(self):
        """the text line for slot 14 carries `emulator-5606` and `5704`, and no line says `None` (D5; 010's D14 "The text form shows the same facts"; row 39)"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue([line for line in lines_naming(result.stdout, 14) if "emulator-5606" in line and "5704" in line],
                        result.stdout)
        self.assertNotRegex(result.stdout, NONE_WORD)


# MARK: - Rows 40, 41 · one kind's listing failed (D13) (assumed Q5)

class OneListingFails(ThreeKindTestCase):
    """`a` holds slot 1, slot 11 with its emulator running, and slot 20, each alive."""

    def setUp(self):
        super().setUp()
        self.given_store(simulator_lease_on(1, A), self.held_android_lease(11, A), phone_lease(A))

    def stored_slots(self):
        return sorted(entry["slot"] for entry in self.stored_leases())


class SimulatorListingFails(OneListingFails):
    """`simctl list` exits 1 and there is no listing cache."""

    def setUp(self):
        super().setUp()
        self.fake.set_exit("list", 1)

    def test_keeps_all_three_leases__for_status_json(self):
        """a failed simulator listing reaps nothing, of any kind (D13 "One kind's listing, known or failed, says nothing of another kind's leases"; row 40)"""
        result, _ = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 11, 20], self.stored_slots())

    def test_shows_slots_1_and_2_missing__for_status_json(self):
        """both simulator slots are `missing` (row 40)"""
        _, status = self.status_json()

        self.assertEqual(["missing", "missing"], [slot_entry(status, slot)["state"] for slot in (1, 2)])

    def test_shows_slots_11_12_14_and_20_as_with_the_listing_working__for_status_json(self):
        """the Android and device slots read as they would with the simulator listing working: 11 leased on its emulator, 12 and 14 free, 20 leased (D13; D5; 013's D13; row 40) (assumed Q5)"""
        _, status = self.status_json()

        self.assertEqual([("leased", A, AVD_1, "emulator-5600", 5701), ("free", None, AVD_2, None, None),
                          ("free", None, AVD_4, None, None), ("leased", A, LETTERED, None, None)],
                         [facts_of(slot_entry(status, slot)) for slot in (11, 12, 14, 20)])


class AvdListingFails(OneListingFails):
    """`emulator -list-avds` exits 1."""

    def setUp(self):
        super().setUp()
        self.android.set_exit(LIST_AVDS, 1)

    def test_keeps_all_three_leases__for_status_json(self):
        """a failed AVD listing reaps nothing, of any kind (D13; 010's D6 "no Android lease is reaped as `vanished`"; row 41)"""
        result, _ = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 11, 20], self.stored_slots())

    def test_shows_slots_11_12_and_14_missing__for_status_json(self):
        """every Android slot is `missing` (010's D6 "every Android slot is `missing`"; row 41)"""
        _, status = self.status_json()

        self.assertEqual(["missing"] * 3, [slot_entry(status, slot)["state"] for slot in (11, 12, 14)])

    def test_shows_slots_1_2_and_20_as_with_the_listing_working__for_status_json(self):
        """the simulator and device slots read as they would with the AVD listing working: 1 leased, 2 free, 20 leased (D13; row 41) (assumed Q5)"""
        _, status = self.status_json()

        self.assertEqual([("leased", A, device_id(1), None, None), ("free", None, device_id(2), None, None),
                          ("leased", A, LETTERED, None, None)],
                         [facts_of(slot_entry(status, slot)) for slot in (1, 2, 20)])


if __name__ == "__main__":
    unittest.main()
