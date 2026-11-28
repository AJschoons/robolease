"""Reservations in the store (006-reserve's D2, D9): `reservations` is an optional key of the version-1
store, beside `leases` and `waiters`. Absent, it reads as none; every save writes it, an empty list
included; each entry is `{"schema": 1, "slot": N, "note": TEXT or null, "reserved_at": SECONDS}`,
`slot` an integer of 1 or more, `reserved_at` an integer of 0 or more, `note` null or 1 to 80
characters from space to `~`. A list outside that shape, or two entries on one slot, is 001's D14
error for every command that opens the store: exit 5, the store's path on standard error, no
traceback, the file byte for byte as it was.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, LeaseTestCase, contents_of, lease, reservation, row, sim, slot_entry,
)

AN_HOUR_AGO = CLOCK - 3600


class ReservationStorePool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` and `<2>` listed and shut down; now = CLOCK; a listing that
    exits non-zero is retried with no wait."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))


# MARK: - R13 · a `reservations` list outside D2's shape is exit 5 for every command, the file as it was (D2, D9)

class UnreadableReservations(ReservationStorePool):
    """Each test writes one malformed `reservations` value and runs, each as its own subtest on a
    freshly written file, the four commands row 32 names: `status`, `acquire --owner
    session-abc`, `robolease-admin reserve --slot 1` and `robolease-admin unreserve --slot 2`."""

    def assertEveryCommandRefuses(self, reservations):
        """Each command, against a store whose `reservations` is `reservations`, is D14's error:
        exit 5, the path on standard error, no traceback, the file as it was."""
        commands = (
            ("status", lambda: self.status()),
            ("acquire --owner session-abc", lambda: self.acquire(OWNER)),
            ("robolease-admin reserve --slot 1", lambda: self.reserve(1)),
            ("robolease-admin unreserve --slot 2", lambda: self.unreserve("--slot", "2")),
        )
        for label, command in commands:
            with self.subTest(label):
                self.given_json(self.store_path, {"schema": 1, "leases": [], "reservations": reservations})
                before = contents_of(self.store_path)

                result = command()

                self.assertUnreadableStateError(result, self.store_path, before)

    def test_exits_5_leaving_the_store__when_reservations_is_an_object(self):
        """`reservations` must be a list; an object is not read as none (row 32 "A store whose `reservations` is an object"; D2 "a list that is not this shape … is exit 5 and the file is left as it was")"""
        self.assertEveryCommandRefuses({})

    def test_exits_5_leaving_the_store__when_an_entry_has_no_reserved_at(self):
        """every entry carries `reserved_at` (row 32 "holds an entry with no `reserved_at`"; D2's entry)"""
        self.assertEveryCommandRefuses([{"schema": 1, "slot": 2, "note": "demo run"}])

    def test_exits_5_leaving_the_store__when_an_entry_is_on_slot_0(self):
        """slots start at 1 (row 32 "with `slot` 0"; D2 "`slot` an integer of 1 or more")"""
        self.assertEveryCommandRefuses([reservation(0, "demo run", AN_HOUR_AGO)])

    def test_exits_5_leaving_the_store__when_an_entrys_slot_is_a_string(self):
        """`"2"` is not the integer 2 (row 32 "with `slot` … a string"; D2 "`slot` an integer")"""
        self.assertEveryCommandRefuses([reservation("2", "demo run", AN_HOUR_AGO)])

    def test_exits_5_leaving_the_store__when_an_entrys_reserved_at_is_a_string(self):
        """`reserved_at` is a number of seconds, not text (row 32 "with … `reserved_at` a string"; D2 "`reserved_at` an integer")"""
        self.assertEveryCommandRefuses([reservation(2, "demo run", str(AN_HOUR_AGO))])

    def test_exits_5_leaving_the_store__when_an_entry_was_reserved_at_minus_1(self):
        """`reserved_at` is 0 or more (row 32 "with `reserved_at` -1"; D2 "`reserved_at` an integer of 0 or more")"""
        self.assertEveryCommandRefuses([reservation(2, "demo run", -1)])

    def test_exits_5_leaving_the_store__when_an_entrys_note_is_a_number(self):
        """a note is text or null (row 32 "with a note that is a number"; D2 "`note` in D9's form")"""
        self.assertEveryCommandRefuses([reservation(2, 42, AN_HOUR_AGO)])

    def test_exits_5_leaving_the_store__when_an_entrys_note_holds_a_newline(self):
        """a stored note is checked against the form too — `status` would print it where agents read (row 32 "with a note holding a newline"; D9 "anything else in the store is exit 5")"""
        self.assertEveryCommandRefuses([reservation(2, "demo\nrun", AN_HOUR_AGO)])

    def test_exits_5_leaving_the_store__when_an_entrys_note_is_81_characters(self):
        """one past the form's 80 characters (row 32 "with a note of 81 characters"; D9 "1 to 80 characters … anything else in the store is exit 5")"""
        self.assertEveryCommandRefuses([reservation(2, "x" * 81, AN_HOUR_AGO)])

    def test_exits_5_leaving_the_store__when_an_entrys_own_schema_is_2(self):
        """an entry of another version is not read as this one (row 32 "holds an entry whose own `schema` is 2"; D2 "`{"schema": 1, …}`")"""
        self.assertEveryCommandRefuses([{"schema": 2, "slot": 2, "note": "demo run", "reserved_at": AN_HOUR_AGO}])

    def test_exits_5_leaving_the_store__when_two_entries_are_on_slot_2(self):
        """one slot has at most one reservation; two cannot say whose note stands (row 32 "holds two entries on slot 2"; D2 "or two entries on one slot, is exit 5")"""
        self.assertEveryCommandRefuses([reservation(2, "demo run", AN_HOUR_AGO), reservation(2, "other", CLOCK)])


# MARK: - R9 · a missing key reads as none; every save writes the list, empty included; the form's edges read (D2, D9)

class ReadableReservations(ReservationStorePool):

    def test_writes_an_empty_reservations_list__when_acquire_saves_a_store_that_had_no_reservations_key(self):
        """a store from before this change reads as having no reservations, and its first save writes `[]` (D2 "A missing key reads as no reservations … Every save writes it back, an empty list included")"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK))

        result = self.acquire(OWNER)

        self.assertEqual((0, 1, []), (result.returncode, self.printed_lease(result)["slot"], self.stored_reservations()),
                         result.stderr)

    def test_shows_slot_2_reserved__for_an_entry_at_the_forms_edges(self):
        """`reserved_at` 0 and a note of 80 characters running from space to `~` are inside the form and read (D2 "`reserved_at` an integer of 0 or more"; D9 "1 to 80 characters, each from space to `~`")"""
        edge_note = " " + "x" * 78 + "~"
        self.given_store(reservations=[reservation(2, edge_note, 0)])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("reserved", edge_note, 0),
                         (slot_entry(status, 2)["state"], slot_entry(status, 2)["note"], slot_entry(status, 2)["reserved_at"]))


if __name__ == "__main__":
    unittest.main()
