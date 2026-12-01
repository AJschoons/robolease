"""`status` on an Android slot (D14): every slot entry gains `serial` and `adb_server_port`, null
unless its lease is `held` or `releasing` on an emulator; an Android slot's `model` and `runtime`
are null, its `device_id` the AVD name, `booted` true only for a `held` lease whose emulator is not
provably gone; `status` never calls `adb`; the text form shows the same facts. And a stored
Android lease outside D7's shape is 001's D14 error, with nothing of it echoed (D18).

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, CLOCK, GONE_PID, OTHER_OWNER, SERIAL, SIM_NAME, AndroidTestCase, android_lease, device_id,
    emulator_record, slot_entry, slot_lines_with,
)

FREE_SLOT_11 = {
    "slot": 11, "kind": "android-emulator", "name": "Example_AVD_1", "model": None, "runtime": None,
    "state": "free", "device_id": "Example_AVD_1", "booted": False, "owner": None, "folder": None,
    "evidence": None, "note": None, "reserved_at": None, "serial": None, "adb_server_port": None,
}
# Stays out of every output: D18's attacker-reachable text, planted in a stored serial.
PLANTED = "planted-serial-text-Mn2"


class StatusPool(AndroidTestCase):
    """The Formats pool, both listed, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_formats_pool()


# MARK: - R11 · status shows an Android slot's serial, port, booted and AVD (D14)

class StatusJsonAndroidEntries(StatusPool):

    def test_shows_slot_11_leased_on_emulator_5600_and_port_5701_booted_with_null_model_and_runtime__for_a_held_lease(self):
        """a held slot 11 whose emulator runs shows the AVD, `serial` `emulator-5600`, `adb_server_port` 5701, `booted` true, `model` and `runtime` null — the caller reaches the device by these two (D14; Formats "`status --json`'s slot entry is 001's with `"serial"` and `"adb_server_port"`"; U1 "Held: `serial` `emulator-5600`, `adb_server_port` 5701, `booted` true, `model` and `runtime` null")"""
        pid = self.given_running_emulator()
        self.given_store(android_lease(owner=OTHER_OWNER, emulator=emulator_record(pid), clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({
            "slot": 11, "kind": "android-emulator", "name": "Example_AVD_1", "model": None, "runtime": None,
            "state": "leased", "device_id": "Example_AVD_1", "booted": True, "owner": "session-def",
            "folder": "app", "evidence": {"type": "ttl", "seconds": 43200}, "note": None, "reserved_at": None,
            "serial": "emulator-5600", "adb_server_port": 5701,
        }, slot_entry(status, ANDROID_SLOT))

    def test_shows_slot_11_free_not_booted_with_null_serial_and_port__with_no_lease(self):
        """a free Android slot has no serial and no port, and is not booted (D14; U1 "Free: both null, `booted` false")"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FREE_SLOT_11, slot_entry(status, ANDROID_SLOT))

    def test_shows_the_simulator_slot_with_serial_and_adb_server_port_present_and_null(self):
        """a simulator entry gains both keys, null — a reader finds every key on every entry (D14 "Every slot entry gains `serial` and `adb_server_port`"; U1 "A simulator slot: both keys present and null")"""
        _, status = self.status_json()

        self.assertEqual({
            "slot": 1, "kind": "ios-simulator", "name": SIM_NAME, "model": "iPhone 17 Pro", "runtime": "iOS 27.2",
            "state": "free", "device_id": device_id(1), "booted": False, "owner": None, "folder": None,
            "evidence": None, "note": None, "reserved_at": None, "serial": None, "adb_server_port": None,
        }, slot_entry(status, 1))

    def test_shows_slot_11_not_booted_still_on_its_serial__for_a_held_lease_whose_emulator_is_gone(self):
        """a held lease whose recorded emulator is provably gone reads `booted` false, still `leased` on `emulator-5600` — the device is not usable, the lease still the owner's (D14 "its `booted` true only when its lease is `held` and records an emulator that is not provably gone"; Language "Provably gone")"""
        self.given_store(android_lease(owner=OTHER_OWNER, emulator=emulator_record(GONE_PID), clock=CLOCK))

        _, status = self.status_json()

        entry = slot_entry(status, ANDROID_SLOT)
        self.assertEqual(("leased", False, SERIAL), (entry["state"], entry["booted"], entry["serial"]))

    def test_shows_slot_11_starting__for_a_stored_starting_lease(self):
        """a `starting` lease is a valid stored lease and its slot reads `starting` (D7 "`state` gains `starting`"; D14 "A slot's `state` may be `starting`")"""
        self.given_store(android_lease(owner=OTHER_OWNER, state="starting", starting_at=CLOCK - 10, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("starting", OTHER_OWNER), (slot_entry(status, ANDROID_SLOT)["state"],
                                                     slot_entry(status, ANDROID_SLOT)["owner"]))

    def test_records_no_adb_call__for_status_and_status_json_with_slot_11_held(self):
        """`status` reads `-list-avds` and `ps` only — an `adb` call can start a server or reach the device (D14 "`status` calls `emulator -list-avds` and `ps`, and never `adb`"; U1 "No `adb` call is recorded by `status`")"""
        pid = self.given_running_emulator()
        self.given_store(android_lease(owner=OTHER_OWNER, emulator=emulator_record(pid), clock=CLOCK))

        self.status()
        self.status("--json")

        self.assertEqual([], self.android.adb_calls())


class StatusTextAndroidLine(StatusPool):

    def test_prints_the_avd_name_leased_the_serial_and_the_port_on_slot_11s_line__for_a_held_lease(self):
        """the text line for slot 11 carries `Example_AVD_1`, its state, `emulator-5600` and 5701 — a person reads the same facts as `--json` (D14 "The text form shows the same facts"; U1 "The text form's line for slot 11 carries the AVD name, the state and, when held, the serial and the port"; the state word as `--json` shows it (assumed Q2))"""
        pid = self.given_running_emulator()
        self.given_store(android_lease(owner=OTHER_OWNER, emulator=emulator_record(pid), clock=CLOCK))

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, len(slot_lines_with(result.stdout, ANDROID_SLOT, AVD_1, "leased", SERIAL, "5701")),
                         result.stdout)

    def test_prints_the_avd_name_and_free_with_no_serial_on_slot_11s_line__with_no_lease(self):
        """a free slot 11's line carries its AVD and `free`, and no serial (D14; U1 "and, when held, the serial and the port")"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, len(slot_lines_with(result.stdout, ANDROID_SLOT, AVD_1, "free")), result.stdout)
        self.assertNotIn(SERIAL, result.stdout)


# MARK: - R5 · a stored Android lease outside D7's shape is 001's D14 error (D7, D18)

class StoredAndroidLeaseShape(StatusPool):

    def test_exits_5_with_the_store_untouched__for_a_stored_android_lease_outside_d7s_shape(self):
        """a serial or a port that is not its row's, a runtime, a missing key, a pid that is not a number or an unknown state each make the store unreadable — a lease naming another serial would send the next stop to another device (D7 "`serial` is `emulator-<P>` and `adb_server_port` is `S`, both from the row; a stored Android lease outside this shape is 001's D14 error"; U1 "A lease in the store whose `serial` is not `emulator-<its row's port>` is exit 5")"""
        pid_text = {"pid": "4242", "started": "Sun Nov 29 10:00:00 2026"}
        cases = (
            ("serial of another port", {"serial": "emulator-5602"}),
            ("serial outside its form", {"serial": "emulator-5600 " + PLANTED}),
            ("adb_server_port not the row's", {"adb_server_port": 5702}),
            ("adb_server_port as text", {"adb_server_port": "5701"}),
            ("a runtime", {"runtime": "iOS 27.2"}),
            ("a pid as text", {"emulator": pid_text}),
            ("state booting", {"state": "booting"}),
        )
        for label, change in cases:
            with self.subTest(label):
                stored = android_lease(owner=OTHER_OWNER, emulator=emulator_record(GONE_PID), clock=CLOCK)
                stored.update(change)
                self.given_store(stored)
                before = self.store_path.read_bytes()

                result = self.status("--json")

                self.assertEqual(5, result.returncode, result.stderr)
                self.assertIn(str(self.store_path), result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(before, self.store_path.read_bytes())
        for missing in ("serial", "adb_server_port", "emulator", "starting_at"):
            with self.subTest(missing=missing):
                stored = android_lease(owner=OTHER_OWNER, emulator=emulator_record(GONE_PID), clock=CLOCK)
                del stored[missing]
                self.given_store(stored)

                result = self.status("--json")

                self.assertEqual(5, result.returncode, result.stderr)

    def test_prints_nothing_of_a_stored_serial_outside_its_form__for_status(self):
        """the refusal does not echo the stored serial — a serial is printed only in its form (D18 "an AVD name and a serial only in their forms")"""
        stored = android_lease(owner=OTHER_OWNER, emulator=emulator_record(GONE_PID), clock=CLOCK)
        stored["serial"] = "emulator-5600 " + PLANTED
        self.given_store(stored)

        result = self.status()

        self.assertNotIn(PLANTED, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
