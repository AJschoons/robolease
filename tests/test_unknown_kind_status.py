"""`status` for a slot an unknown-kind lease holds (robolease-030 U2; R7, D9): with a spec row N of any
kind, where the base would show slot N `leased`, `releasing` or `starting` for a lease on it, `status`
shows it `leased`, with the lease's owner, folder and evidence, and one more key, `lease_kind`, the
lease's kind text, on that slot only; the text line says the same. `serial` and `adb_server_port` are
null, `booted` is what the slot shows with no lease, and no other value of the lease is printed or
read. A slot the base shows `reserved`, `missing` or `ambiguous` is as at the base, with no
`lease_kind`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.android_device_pool import PHONE_SERIAL, PHONE_SLOT, AndroidDeviceTestCase
from tests.lease_harness import (
    CLOCK, MODEL, OTHER_OWNER, RUNTIME, STARTED, THIRD_OWNER, AndroidTestCase, LeaseTestCase, device_id, lease,
    reservation, row, sim, slot_entry, slot_lines_with,
)

UNKNOWN_KIND = "tvos-simulator"
TV_DEVICE = 92  # `device_id(92)`, which no listing lists
# A mark in each lease value `status` may not print: the lease's own name and device id, and a field
# this version does not know.
UNSHOWN = "Zq4"
# `status --json`'s keys for every slot (docs/cli.md "Each of `slots` has …"), without `lease_kind`.
SLOT_KEYS = {"slot", "kind", "name", "model", "runtime", "state", "device_id", "booted", "owner", "folder",
             "evidence", "note", "reserved_at", "serial", "adb_server_port"}
TIME_LIMIT = {"type": "ttl", "seconds": 43200}


def unknown_lease(slot=2, owner=OTHER_OWNER, **fields):
    """The brief's Example lease: kind `tvos-simulator`, `runtime` null, `"tv": true`; held by
    `session-def` from `/Users/you/work/app` under a 43,200-second time limit renewed a minute before
    CLOCK; its device `<92>`. `fields` replace or add as given."""
    entry = lease(slot, "Example TV", TV_DEVICE, owner=owner, runtime=None, clock=CLOCK)
    entry.update(kind=UNKNOWN_KIND, tv=True)
    entry.update(fields)
    return entry


class TwoSimPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `Example Sim 1` and `Example Sim 2`, listed and shut down."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def entry_of(self, slot):
        """`status --json`'s entry for `slot`, once the command exited 0."""
        result, status = self.status_json()
        self.assertEqual(0, result.returncode, result.stderr)
        return slot_entry(status, slot)


# MARK: - R7, D9 · a simulator row: leased, with lease_kind, and nothing else of the lease

class OnASimulatorRow(TwoSimPool):

    def test_shows_slot_2_leased_with_its_owner_folder_evidence_and_lease_kind__in_status_json(self):
        """the whole entry: the slot's row, `leased`, the lease's owner, folder and evidence, `serial` and `adb_server_port` null, and `lease_kind` — the one key D9 adds (R7; D9 "gains one key, `lease_kind` … No other key changes")"""
        self.given_store(unknown_lease())

        entry = self.entry_of(2)

        self.assertEqual({"slot": 2, "kind": "ios-simulator", "name": "Example Sim 2", "model": MODEL,
                          "runtime": RUNTIME, "state": "leased", "device_id": device_id(2), "booted": False,
                          "owner": OTHER_OWNER, "folder": "app", "evidence": TIME_LIMIT, "note": None,
                          "reserved_at": None, "serial": None, "adb_server_port": None,
                          "lease_kind": UNKNOWN_KIND}, entry)

    def test_shows_slot_2_leased_not_releasing__when_the_lease_is_releasing(self):
        """a `releasing` unknown-kind lease is shown `leased` — this version is not giving it back (R7 "where the base would show slot N … `releasing` … `status` shows it `leased`")"""
        self.given_store(unknown_lease(state="releasing", releasing_at=CLOCK - 10))

        entry = self.entry_of(2)

        self.assertEqual(("leased", UNKNOWN_KIND), (entry["state"], entry.get("lease_kind")))

    def test_shows_slot_2_leased_not_starting__when_the_lease_is_starting(self):
        """a `starting` unknown-kind lease is shown `leased` — this version is starting nothing (R7 "… or `starting` …")"""
        self.given_store(unknown_lease(state="starting", starting_at=CLOCK - 10))

        entry = self.entry_of(2)

        self.assertEqual(("leased", UNKNOWN_KIND), (entry["state"], entry.get("lease_kind")))

    def test_shows_serial_and_adb_server_port_null__when_the_lease_records_both(self):
        """a newer kind's `serial` and `adb_server_port` are not printed — an agent would aim `adb` at them (R7 "`serial` and `adb_server_port` are null")"""
        self.given_store(unknown_lease(serial="tv-serial-1", adb_server_port=5801))

        entry = self.entry_of(2)

        self.assertEqual((None, None, UNKNOWN_KIND), (entry["serial"], entry["adb_server_port"], entry.get("lease_kind")))

    def test_shows_booted_true__when_slot_2s_simulator_is_listed_booted(self):
        """`booted` is the slot's own, as with no lease (R7 "`booted` is what the slot shows with no lease")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(unknown_lease())

        entry = self.entry_of(2)

        self.assertEqual((True, UNKNOWN_KIND), (entry["booted"], entry.get("lease_kind")))

    def test_has_no_lease_kind__on_slot_1_held_by_a_simulator_lease(self):
        """`lease_kind` is on the unknown-kind lease's slot and only there (D9 "on a slot an unknown-kind lease holds, and only there")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=THIRD_OWNER, clock=CLOCK), unknown_lease())

        entry = self.entry_of(1)

        self.assertEqual(("leased", False), (entry["state"], "lease_kind" in entry))

    def test_prints_none_of_the_leases_other_values__in_status_json(self):
        """the lease's own name, device id and unknown fields stay off standard output: their text has no form this version checks (R7 "no other value of the lease is printed or read"; Invariants)"""
        self.given_store(unknown_lease(name="Example-TV-" + UNSHOWN, device_id="tv-device-" + UNSHOWN,
                                       tv_note="tv-note-" + UNSHOWN))

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn(UNSHOWN, result.stdout)

    def test_prints_none_of_the_leases_other_values__in_status_text(self):
        """the text line leaves them out too (R7; Invariants)"""
        self.given_store(unknown_lease(name="Example-TV-" + UNSHOWN, device_id="tv-device-" + UNSHOWN,
                                       tv_note="tv-note-" + UNSHOWN))

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn(UNSHOWN, result.stdout)

    def test_shows_slot_2_leased_with_owner_folder_and_kind__in_status_text(self):
        """the text line says what `--json` says: leased, the holder and folder, and the kind (D9 "the text line says the same")"""
        self.given_store(unknown_lease())

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(result.stdout, 2, "leased", "%s (app)" % OTHER_OWNER, UNKNOWN_KIND),
                        result.stdout)


# MARK: - R7 · reserved, missing and ambiguous slots show as for any slot, with no lease_kind

class AsAtTheBase(TwoSimPool):

    def test_shows_slot_2_reserved_with_no_owner_and_no_lease_kind__when_it_is_reserved_too(self):
        """a reservation wins (R7 "A slot the base shows `reserved` … is as at the base, with no `lease_kind`")"""
        self.given_store(unknown_lease(), reservations=[reservation(2)])

        entry = self.entry_of(2)

        self.assertEqual(("reserved", None, False), (entry["state"], entry["owner"], "lease_kind" in entry))

    def test_shows_slot_2_missing_with_no_owner_and_no_lease_kind__when_its_simulator_is_not_listed(self):
        """a slot with no listed device is `missing` (R7 "… `missing` … with no `lease_kind`")"""
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(unknown_lease())

        entry = self.entry_of(2)

        self.assertEqual(("missing", None, False), (entry["state"], entry["owner"], "lease_kind" in entry))

    def test_shows_slot_2_ambiguous_with_no_owner_and_no_lease_kind__when_two_simulators_match_it(self):
        """a slot two devices match is `ambiguous` (R7 "… or `ambiguous` … with no `lease_kind`")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 2", 3))
        self.given_store(unknown_lease())

        entry = self.entry_of(2)

        self.assertEqual(("ambiguous", None, False), (entry["state"], entry["owner"], "lease_kind" in entry))

    def test_does_not_name_the_kind__in_the_text_line_of_a_reserved_slot_2(self):
        """the reserved slot's text line carries no kind text (R7 "with no `lease_kind`"; D9 "the text line says the same")"""
        self.given_store(unknown_lease(), reservations=[reservation(2)])

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(result.stdout, 2, "reserved"), result.stdout)
        self.assertFalse(slot_lines_with(result.stdout, 2, UNKNOWN_KIND), result.stdout)


# MARK: - R7 · an emulator row: nothing of the lease's emulator is read

class OnAnEmulatorRow(AndroidTestCase):
    """The Formats pool: slot 1 `Example Sim 1`, slot 11 `Example_AVD_1` (console 5600, adb server
    5701), its AVD listed."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()

    def entry_of_slot_11(self):
        result, status = self.status_json()
        self.assertEqual(0, result.returncode, result.stderr)
        return slot_entry(status, 11)

    def test_shows_slot_11_leased_not_booted_with_no_serial__when_the_lease_records_a_live_emulator(self):
        """an emulator recorded by the lease is not read: `booted` false as with no lease, `serial` and `adb_server_port` null, and the keys D9 allows (R7 "`booted` is what the slot shows with no lease, and no other value of the lease is printed or read (`broker.py:586`)"; D9)"""
        pid = self.given_live_owner(STARTED)
        self.given_store(unknown_lease(slot=11, serial="emulator-5600", adb_server_port=5701,
                                       emulator={"pid": pid, "started": STARTED}))

        entry = self.entry_of_slot_11()

        self.assertEqual(("leased", False, None, None, OTHER_OWNER, UNKNOWN_KIND),
                         (entry["state"], entry["booted"], entry["serial"], entry["adb_server_port"],
                          entry["owner"], entry.get("lease_kind")))
        self.assertEqual(SLOT_KEYS | {"lease_kind"}, set(entry))

    def test_shows_slot_11_leased__when_the_lease_has_no_emulator_field(self):
        """a lease with no `emulator` key is shown, not a crash on reading it (R7 "no other value of the lease is … read (`broker.py:586` reads `lease["emulator"]` on an emulator row)")"""
        self.given_store(unknown_lease(slot=11))

        entry = self.entry_of_slot_11()

        self.assertEqual(("leased", UNKNOWN_KIND), (entry["state"], entry.get("lease_kind")))


# MARK: - R7 · an android-device row: no serial, no adb server

class OnAnAndroidDeviceRow(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`; slot 30 `Example Phone`, serial `EXAMPLE0SERIAL1`, listed usable."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_phone_pool()

    def test_shows_slot_30_leased_with_serial_and_adb_server_port_null__when_the_lease_records_both(self):
        """a hardware row shows the lease's holder and kind, never its `serial` or `adb_server_port` (R7 "with a spec row N of any kind … `serial` and `adb_server_port` are null"; D9)"""
        self.given_store(unknown_lease(slot=PHONE_SLOT, serial=PHONE_SERIAL, adb_server_port=5037))

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("leased", None, None, None, OTHER_OWNER, UNKNOWN_KIND),
                         (entry["state"], entry["booted"], entry["serial"], entry["adb_server_port"],
                          entry["owner"], entry.get("lease_kind")))
        self.assertEqual(SLOT_KEYS | {"reason", "lease_kind"}, set(entry))


if __name__ == "__main__":
    unittest.main()
