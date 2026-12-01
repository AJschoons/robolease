"""Why a physical device is unavailable (robolease-013 D5, D6, D10, D13; U2 checks 1 and 3): `not
paired`, `developer mode off` and `not connected`, tried in D6's order, in `status` and in an
`acquire` refusal; a device slot that is leased or reserved keeps its state and carries the reason
when its device is not usable, and nothing is reaped for it.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import DEVICE_LIST, physical_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, PHONE_UDID, LeaseTestCase, device_lease, device_row, reservation, row, sim,
    slot_entry, slot_lines_with,
)

# Slot 20's entry of "Formats" (D13): unavailable, not connected, no holder, no reservation.
FORMATS_UNAVAILABLE = {"slot": 20, "kind": "ios-device", "name": "Example Phone", "model": None, "runtime": None,
                       "state": "unavailable", "reason": "not connected", "device_id": "00000000-1111111111111111",
                       "booted": None, "owner": None, "folder": None, "evidence": None, "note": None,
                       "reserved_at": None, "serial": None, "adb_server_port": None}


class PhoneAndSimPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed and free; slot 20 `Example Phone`, whose
    device each test lists as it needs. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))

    def given_phone(self, **state):
        """The device listing holds slot 20's phone with `state` (`physical_device`'s keywords)."""
        self.given_device_listing(physical_device(PHONE_UDID, **state))

    def slot_20(self):
        """`status --json`'s exit status and slot 20's entry."""
        result, status = self.status_json()
        return result, (None if status is None else slot_entry(status, 20))


# MARK: - R1 · a listed device that is not paired is unavailable, not paired (D6; check 1)

class NotPaired(PhoneAndSimPool):

    def setUp(self):
        super().setUp()
        self.given_phone(pairing_state="unpaired")

    def test_shows_slot_20_unavailable_not_paired__for_status_json_when_the_phone_is_unpaired(self):
        """an unpaired phone is `unavailable` with `not paired` — a person told only "unavailable" cannot tell a trust prompt from a cable (D6; check 1 "`status` shows `unavailable`, `not paired`")"""
        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_UNAVAILABLE, reason="not paired"), entry)

    def test_exits_3_naming_slot_20_and_not_paired__for_acquire_slot_20_when_the_phone_is_unpaired(self):
        """the refusal names the slot and why — exit 3 alone would send the agent to retry a phone that needs a person (D6, D8 "each slot of the request on a line with its state and reason"; check 1)"""
        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr.lower(), 20, "not paired"), result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_prints_not_paired_on_slot_20s_line__for_text_status_when_the_phone_is_unpaired(self):
        """the text form carries the same facts as the JSON — a person reading `status` sees why the phone is out (D13 "The text form shows the same facts") (assumed Q3)"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(result.stdout, 20, "Example Phone", "unavailable", "not paired"), result.stdout)


# MARK: - R2 · a paired device whose Developer Mode has no `enabled` key is developer mode off (D6; check 1)

class DeveloperModeOff(PhoneAndSimPool):

    def test_shows_slot_20_unavailable_developer_mode_off__for_status_json_when_developer_mode_is_disabled(self):
        """`developerModeStatus` `{"disabled": {}}` is `developer mode off` — a test run on it fails to launch, so it must not look usable (D6; check 1)"""
        self.given_phone(developer_mode=False)

        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_UNAVAILABLE, reason="developer mode off"), entry)

    def test_exits_3_naming_slot_20_and_developer_mode_off__for_acquire_slot_20(self):
        """the refusal names `developer mode off` on slot 20's line (D6, D8; check 1)"""
        self.given_phone(developer_mode=False)

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr.lower(), 20, "developer mode off"), result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_shows_developer_mode_off__when_the_entry_has_no_developer_mode_status(self):
        """an entry with no `developerModeStatus` has no `enabled` key, so it is `developer mode off`, not a failure (D6 "has no `enabled` key") (assumed Q4)"""
        entry = physical_device(PHONE_UDID)
        del entry["properties"]["state"]["developerModeStatus"]
        self.given_device_listing(entry)

        result, slot = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(("unavailable", "developer mode off"), (slot["state"], slot["reason"]))


# MARK: - R3 · the first reason that applies, in D6's order (D6; check 1)

class ReasonOrder(PhoneAndSimPool):

    def reason(self):
        result, entry = self.slot_20()
        self.assertEqual(0, result.returncode, result.stderr)
        return entry["reason"]

    def test_says_not_paired__when_the_phone_is_unpaired_and_developer_mode_is_off(self):
        """`not paired` comes before `developer mode off` — pairing is the step a person must take first (D6 "by the first that applies"; check 1 "Both wrong: `not paired`")"""
        self.given_phone(pairing_state="unpaired", developer_mode=False)

        self.assertEqual("not paired", self.reason())

    def test_says_not_paired__when_the_phone_is_unpaired_and_disconnected(self):
        """`not paired` comes before the connection test (D6's order)"""
        self.given_phone(pairing_state="unpaired", connection_state="disconnected")

        self.assertEqual("not paired", self.reason())

    def test_says_developer_mode_off__when_developer_mode_is_off_and_the_phone_is_disconnected(self):
        """`developer mode off` comes before the connection test — reconnecting would not make the phone usable (D6's order)"""
        self.given_phone(developer_mode=False, connection_state="disconnected")

        self.assertEqual("developer mode off", self.reason())


# MARK: - R4 · paired, Developer Mode on, not connected: not connected, whatever keys are missing (D6; check 1)

class NotConnected(PhoneAndSimPool):

    def test_shows_slot_20_unavailable_not_connected__for_status_json_when_the_phone_is_disconnected(self):
        """a listed, paired, Developer Mode on phone that is `disconnected` is `not connected` (D6; check 1)"""
        self.given_phone(connection_state="disconnected")

        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_UNAVAILABLE, entry)

    def test_shows_not_connected_and_fails_nothing__for_status_json_when_a_rebooting_entry_has_no_transport_type(self):
        """a rebooting phone reads `unavailable` with no `transportType`: `not connected`, and the missing key breaks nothing (check 1 "nothing fails on the missing key")"""
        self.given_phone(connection_state="unavailable", transport_type=None)

        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(("unavailable", "not connected"), (entry["state"], entry["reason"]))

    def test_exits_3_naming_not_connected_and_fails_nothing__for_acquire_slot_20_when_a_rebooting_entry_has_no_transport_type(self):
        """a request for the rebooting phone is refused `not connected`, with no traceback (D6, D8; check 1)"""
        self.given_phone(connection_state="unavailable", transport_type=None)

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertTrue(slot_lines_with(result.stderr.lower(), 20, "not connected"), result.stderr)


# MARK: - R8 · a held device that is not usable stays leased, carries the reason, and is not reaped (D10, D13; check 3)

class HeldAndUnavailable(PhoneAndSimPool):
    """`session-abc` holds slot 20, alive under a time limit."""

    def setUp(self):
        super().setUp()
        self.mine = device_lease(owner=OWNER, clock=CLOCK)
        self.given_store(self.mine)

    def test_shows_slot_20_leased_to_a_with_reason_not_connected__when_the_held_phone_is_disconnected(self):
        """the slot stays `leased` to its holder and says why the phone is out — `unavailable` would hide the holder from the guard (D10, D13; check 3)"""
        self.given_phone(connection_state="disconnected")

        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("leased", OWNER, "not connected", PHONE_UDID),
                         (entry["state"], entry["owner"], entry["reason"], entry["device_id"]))

    def test_reaps_nothing_and_keeps_as_lease__when_the_held_phone_is_disconnected(self):
        """a phone that drops off for a reboot keeps its lease — reaping it would hand the device to another session mid-test (D10 "A held device that is no longer usable keeps its lease"; check 3 "nothing is reaped")"""
        self.given_phone(connection_state="disconnected")

        result, status = self.status_json()

        self.assertEqual((0, []), (result.returncode, status["reaped"]), result.stderr)
        self.assertEqual([self.mine], self.stored_leases())

    def test_exits_3_naming_not_connected_and_keeps_as_lease__for_bs_acquire_slot_20(self):
        """another owner asking for the held, disconnected phone is refused at once with the reason, and the holder keeps it (D8; check 3 "`acquire --slot 20 --owner b` is exit 3")"""
        self.given_phone(connection_state="disconnected")

        result = self.acquire(OTHER_OWNER, "--slot", "20")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr.lower(), 20, "not connected"), result.stderr)
        self.assertEqual([self.mine], self.stored_leases())

    def test_shows_slot_20_leased_to_a_with_reason_device_service_unreachable__when_the_listing_fails(self):
        """with the device service unreachable a held slot stays `leased` to its owner and says so (D5 "a leased slot stays `leased` with its owner … carrying that reason"; check 3)"""
        self.fake.set_exit(DEVICE_LIST, 1)

        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("leased", OWNER, "device service unreachable"),
                         (entry["state"], entry["owner"], entry["reason"]))


# MARK: - R8, R23 · a reserved device slot stays reserved and carries the reason when not usable (D5, D13; check 3)

class ReservedAndUnavailable(PhoneAndSimPool):
    """Slot 20 reserved with the note `demo run` at CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_store(reservations=[reservation(20, "demo run", CLOCK)])

    def test_shows_slot_20_reserved_with_reason_not_connected__when_the_reserved_phone_is_disconnected(self):
        """`reserved` wins and the reason rides along — the maintainer sees the reserved phone has dropped off (D13 "`reserved` wins as at the base, and a reserved … slot whose device is not usable carries the reason"; check 3)"""
        self.given_phone(connection_state="disconnected")

        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_UNAVAILABLE, state="reserved", note="demo run", reserved_at=CLOCK), entry)

    def test_shows_slot_20_reserved_with_reason_null__when_the_reserved_phone_is_usable(self):
        """a usable reserved phone carries no reason — a stale reason would send someone to fix nothing (D13 "`reason`: null, or D5's and D6's text")"""
        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("reserved", None), (entry["state"], entry["reason"]))

    def test_shows_slot_20_reserved_with_reason_device_service_unreachable__when_the_listing_fails(self):
        """a reserved slot with the listing unreadable is `reserved` carrying `device service unreachable` (D5 "a reserved one `reserved`, each carrying that reason")"""
        self.fake.set_exit(DEVICE_LIST, 1)

        result, entry = self.slot_20()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("reserved", "device service unreachable"), (entry["state"], entry["reason"]))

    def test_prints_reserved_its_note_and_not_connected_on_slot_20s_line__for_text_status(self):
        """the text line of a reserved device slot shows the reservation and the reason (D13 "The text form shows the same facts") (assumed Q3)"""
        self.given_phone(connection_state="disconnected")

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(result.stdout, 20, "Example Phone", "reserved", "demo run", "not connected"),
                        result.stdout)


if __name__ == "__main__":
    unittest.main()
