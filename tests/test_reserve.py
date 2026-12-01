"""`robolease-admin reserve --slot N [--note TEXT] [--spec PATH] [--listing PATH]` (006-reserve's D2,
D3, D5, D6, D9): it stores the maintainer's claim on slot N, `{"schema": 1, "slot": N, "note": TEXT
or null, "reserved_at": now}`, exit 0, and touches no device; `status` then shows the slot
`reserved`, which wins over every other state. A slot already reserved is exit 0, its reservation
as it was; a slot with a stored lease, by its number or on its device, held or releasing, is exit 3
naming the lease's owner, after the reap `status` would do, which is saved whatever `reserve`
answers. No spec is exit 4; a slot the spec has no row for is exit 2; a note outside 1 to 80
characters from space to `~` is exit 2, and so is any other line, the store untouched.

Every command runs as `bin/robolease-admin` or `bin/robolease` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import operation_of
from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, THIRD_OWNER, LeaseTestCase, contents_of, device_id, lease, lines_naming,
    pid_evidence, reservation, row, sim, slot_entry, slot_lines_with,
)

AN_HOUR_AGO = CLOCK - 3600


class ReservePool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` and `<2>` listed and shut down, no store; now = CLOCK; a
    listing that exits non-zero is retried with no wait."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def assertNothingReserved(self):
        """No reservation is stored: no store, no `reservations` key, or an empty list (D2 "A
        missing key reads as no reservations")."""
        self.assertIn(self.stored_reservations(), (None, []))


# MARK: - R1 · `reserve` stores slot N's reservation, its note and now, exit 0, and touches no device (D2, D5, D6)

class ReserveAFreeSlot(ReservePool):

    def test_stores_slot_2s_reservation_with_its_note_and_the_clock_and_exits_0__for_reserve_slot_2_note_demo_run(self):
        """the store holds one reservation in D2's shape: slot 2, `demo run`, `reserved_at` now — this entry is what keeps every agent off the slot (row 1; D2 "`{"schema": 1, "slot": N, "note": TEXT or null, "reserved_at": SECONDS}`"; D5 "the reservation is stored with `reserved_at` now, exit 0")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))

        result = self.reserve(2, "--note", "demo run")

        self.assertEqual((0, [reservation(2, "demo run", CLOCK)]), (result.returncode, self.stored_reservations()),
                         result.stderr)

    def test_makes_one_xcrun_call_and_it_is_the_listing__for_reserve_slot_2_on_a_booted_device(self):
        """the only `xcrun` call is the listing fetch: no shutdown, boot, erase, create or delete — the maintainer reserves a device to keep using it as it is (row 1 "the fake `xcrun` recorded no shutdown, boot, erase, create or delete"; D6 "`reserve`'s one `xcrun` call is the listing fetch")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))

        result = self.reserve(2, "--note", "demo run")

        self.assertEqual((0, ["list"]), (result.returncode, [operation_of(call["argv"]) for call in self.fake.calls()]),
                         result.stderr)

    def test_stores_a_null_note__for_reserve_slot_2_without_note(self):
        """with no `--note` the entry's `note` is null, not an empty or made-up text (row 2 "the reservation's `note` is null"; D2 "`note`: TEXT or null")"""
        result = self.reserve(2)

        self.assertEqual((0, [reservation(2, None, CLOCK)]), (result.returncode, self.stored_reservations()),
                         result.stderr)

    def test_accepts_an_80_character_note__for_reserve_slot_2(self):
        """a note of exactly 80 characters is the form's upper edge, and is stored whole (row 12 "A note of 80 characters is exit 0"; D9 "The note is 1 to 80 characters")"""
        note = "x" * 80

        result = self.reserve(2, "--note", note)

        self.assertEqual((0, [reservation(2, note, CLOCK)]), (result.returncode, self.stored_reservations()),
                         result.stderr)

    def test_accepts_a_note_of_a_space_and_a_tilde__the_two_ends_of_its_range(self):
        """space (0x20) and `~` (0x7E) are inside the note's range and are stored as given — a range cut one short refuses a plain sentence (D9 "each from space to `~` (ASCII 0x20 to 0x7E)")"""
        result = self.reserve(2, "--note", " ~")

        self.assertEqual((0, [reservation(2, " ~", CLOCK)]), (result.returncode, self.stored_reservations()),
                         result.stderr)


# MARK: - R2 · a reserved slot is `reserved` in `status`, with its note and time and no holder (D3)

class ReservedSlotInStatus(ReservePool):
    """Slot 2 reserved with note `demo run` an hour ago; `<2>` booted."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(reservations=[reservation(2, "demo run", AN_HOUR_AGO)])

    def test_shows_slot_2_reserved_with_its_note_and_time_its_device_and_no_holder__in_status_json(self):
        """slot 2's entry is `reserved`, carries the note and `reserved_at`, the listing's device and `booted`, and null holder fields, in a report still of schema 1 (row 1; D3 "Every `slots` entry of `status --json` gains `note` and `reserved_at` … a reserved slot's `owner`, `folder` and `evidence` are null, and its `device_id` and `booted` are the listing's … `REPORT_SCHEMA` stays 1")"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, {
            "slot": 2, "kind": "ios-simulator", "name": "Example Sim 2", "model": "iPhone 17 Pro",
            "runtime": "iOS 27.2", "state": "reserved", "device_id": device_id(2), "booted": True,
            "owner": None, "folder": None, "evidence": None, "note": "demo run", "reserved_at": AN_HOUR_AGO,
            "serial": None, "adb_server_port": None,
        }), (status["schema"], slot_entry(status, 2)))

    def test_shows_slot_1_free_with_null_note_and_reserved_at__beside_a_reserved_slot_2(self):
        """an unreserved slot gains `note` and `reserved_at` as null — a reader can tell a reservation's absence from a missing key (row 1 "slot 1 `free` with null `note` and `reserved_at`"; D3 "null when the slot is not reserved")"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({
            "slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro",
            "runtime": "iOS 27.2", "state": "free", "device_id": device_id(1), "booted": False,
            "owner": None, "folder": None, "evidence": None, "note": None, "reserved_at": None,
            "serial": None, "adb_server_port": None,
        }, slot_entry(status, 1))

    def test_prints_reserved_the_note_and_the_local_minute_it_was_reserved_on_slot_2s_line__in_status(self):
        """slot 2's text line holds `reserved`, `demo run` and `reserved at YYYY-MM-DD HH:MM` in the machine's local time, never the epoch seconds — a person reads when the slot was taken at a glance (row 3; D3 "`status`'s text line for the slot carries `reserved`, the note when there is one, and `reserved_at`"; Owner, robolease-006-reserve intake asks: "local time, `reserved at YYYY-MM-DD HH:MM` (minute precision), not epoch seconds"). `AN_HOUR_AGO` is 2026-11-18 10:06:40 UTC"""
        for zone, shown in (("UTC", "reserved at 2026-11-18 10:06"), ("Asia/Tokyo", "reserved at 2026-11-18 19:06")):
            with self.subTest(TZ=zone):
                result = self.status(env=self.env(TZ=zone))

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertTrue(slot_lines_with(result.stdout, 2, "reserved", "demo run", shown), result.stdout)
                self.assertNotIn(str(AN_HOUR_AGO), result.stdout)

    def test_counts_1_of_2_slots_free__when_slot_2_is_reserved(self):
        """a reserved slot is not counted free — the count is what a caller reads before asking (row 3 "the count line reads 1 of 2 slots free"; D3 "`reserved` is not `free`, so `status`'s count … needs no change")"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("1 of 2 slots free", result.stdout)


class ReservedWinsTheState(ReservePool):

    def test_shows_slot_2_reserved_with_no_owner__beside_a_releasing_lease_on_slot_2_and_two_matching_devices(self):
        """`reserved` wins over `releasing` and `ambiguous` both, and no holder is shown — a reserved slot never reads as an agent's (row 3a; D3 "it wins over every other state … a reserved slot's `owner` … null"; D1 "It stands whatever the slot's device does: … ambiguous")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 2", 3))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, state="releasing", releasing_at=CLOCK - 10,
                               clock=CLOCK),
                         reservations=[reservation(2, "demo run", AN_HOUR_AGO)])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("reserved", None), (slot_entry(status, 2)["state"], slot_entry(status, 2)["owner"]))


# MARK: - R3 · a slot already reserved: exit 0, its reservation as it was (D5)

class ReserveAReservedSlot(ReservePool):

    def test_leaves_the_reservation_as_it_was_and_exits_0__for_reserve_slot_2_note_other_on_a_reserved_slot_2(self):
        """reserving again neither renames nor restamps the claim — its note and time are the maintainer's first word (row 4; D5 "a slot already reserved is exit 0, says so, and its reservation is left as it was, note included")"""
        self.given_store(reservations=[reservation(2, "demo run", AN_HOUR_AGO)])

        result = self.reserve(2, "--note", "other")

        self.assertEqual((0, [reservation(2, "demo run", AN_HOUR_AGO)]), (result.returncode, self.stored_reservations()),
                         result.stderr)


# MARK: - R4 · a slot with a stored lease is exit 3 naming its owner, nothing reserved, after a saved reap (D5)

class ReserveALeasedSlot(ReservePool):

    def test_exits_3_naming_session_def__when_a_live_owner_holds_slot_2(self):
        """a held slot is refused and its holder named — there is no `--force`; the maintainer learns whom to `release --force` (row 5 "exit 3; standard error names that owner"; D5 "a slot with a stored lease … is exit 3, standard error naming the lease's owner through `owner_text`")"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(self.given_live_owner()),
                               clock=CLOCK))

        result = self.reserve(2)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertIn(OTHER_OWNER, result.stderr)

    def test_reserves_nothing_and_keeps_the_lease__when_a_live_owner_holds_slot_2(self):
        """the refusal stores no reservation and leaves the holder's lease as it was — a reservation under a live lease would take a running session's device (row 5 "no reservation; the lease unchanged"; D5 "nothing reserved")"""
        held = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(self.given_live_owner()), clock=CLOCK)
        self.given_store(held)

        self.reserve(2)

        self.assertNothingReserved()
        self.assertEqual([held], self.stored_leases())

    def test_exits_3_keeping_the_lease_and_shutting_nothing_down__when_slot_2s_lease_is_releasing_10_seconds(self):
        """a release in progress still holds the slot (row 6 "exit 3; no reservation; the lease unchanged; no shutdown"; D5 "held or releasing, is exit 3")"""
        releasing = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, state="releasing", releasing_at=CLOCK - 10, clock=CLOCK)
        self.given_store(releasing)

        result = self.reserve(2)

        self.assertEqual((3, [releasing], []), (result.returncode, self.stored_leases(), self.shutdowns()), result.stderr)
        self.assertNothingReserved()

    def test_exits_3_keeping_the_lease_and_shutting_nothing_down__when_slot_2s_lease_is_releasing_121_seconds(self):
        """an abandoned release is left for the commands that finish one — `reserve` reaps as `status` does, which finishes none (row 6 "· 121 seconds ago … exit 3; … the lease unchanged; no shutdown"; D5 "reaps as `status` does (`tidy` with no spared owner, finishing no abandoned release)")"""
        releasing = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, state="releasing", releasing_at=CLOCK - 121, clock=CLOCK)
        self.given_store(releasing)

        result = self.reserve(2)

        self.assertEqual((3, [releasing], []), (result.returncode, self.stored_leases(), self.shutdowns()), result.stderr)
        self.assertNothingReserved()

    def test_reaps_the_gone_owners_lease_and_reserves_slot_2__when_slot_2s_holder_pid_is_gone(self):
        """a lease whose owner is gone is reaped first, then the slot is reserved (row 7 "exit 0; the lease gone; slot 2 reserved"; D5 "then, under the store's lock, it reaps as `status` does")"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result = self.reserve(2)

        self.assertEqual((0, [], [reservation(2, None, CLOCK)]),
                         (result.returncode, self.stored_leases(), self.stored_reservations()), result.stderr)

    def test_saves_the_reap_of_slot_1_and_keeps_slot_2s_lease__when_it_refuses_slot_2(self):
        """the reap of slot 1's dead lease is saved though slot 2 is refused (row 8 "exit 3; slot 1's lease gone from the store; slot 2's unchanged"; D5 "A reap is saved whatever `reserve` then answers")"""
        live = lease(2, "Example Sim 2", 2, owner=THIRD_OWNER, clock=CLOCK)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK), live)

        result = self.reserve(2)

        self.assertEqual((3, [live]), (result.returncode, self.stored_leases()), result.stderr)
        self.assertNothingReserved()

    def test_exits_3_reserving_nothing__when_a_lease_stored_on_slot_3_records_slot_2s_device(self):
        """a lease is found on the slot's device as well as by its number — a spec edited under a lease must not let the device be reserved from its holder (row 8a "exit 3; no reservation; the lease unchanged"; D5 "a slot with a stored lease, by its number or on its device (`broker.lease_of`)")"""
        moved = lease(3, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(moved)

        result = self.reserve(2)

        self.assertEqual((3, [moved]), (result.returncode, self.stored_leases()), result.stderr)
        self.assertNothingReserved()

    def test_exits_3_reserving_nothing__when_a_lease_on_slot_3_records_one_of_two_devices_named_for_slot_2(self):
        """an ambiguous slot has no one device, yet a lease on any device that matches it still holds it — once the duplicate goes, the reservation would stand on a device an agent is using (row 8a "exit 3; no reservation; the lease unchanged"; D5 "a slot with a stored lease … on its device"; review finding 1, S1)"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 2", 3))
        moved = lease(3, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(moved)

        result = self.reserve(2)

        self.assertEqual((3, [moved]), (result.returncode, self.stored_leases()), result.stderr)
        self.assertNothingReserved()

    def test_reaps_from_the_listing_file_with_no_list_call__for_reserve_slot_2_listing(self):
        """with `--listing` the reap reads that file, not `simctl`: slot 1's lease, on a device the file leaves out, is dropped and slot 2 reserved (row 8b "exit 0; slot 1's lease gone; slot 2 reserved; no `list` call recorded"; D5 "from the listing `robolease-admin reap` would use")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))
        supplied = self.given_listing_file([sim("Example Sim 2", 2)])

        result = self.reserve(2, "--listing", str(supplied))

        self.assertEqual((0, [], [reservation(2, None, CLOCK)], 0),
                         (result.returncode, self.stored_leases(), self.stored_reservations(), self.list_calls()),
                         result.stderr)


# MARK: - R5 · no spec is exit 4; a slot the spec lacks is exit 2 naming it and the spec (D5)

class ReserveOutsideThePool(ReservePool):

    def test_exits_2_naming_slot_9_and_the_spec_and_writes_no_store__for_reserve_slot_9(self):
        """a slot with no spec row is refused before the store is opened, the slot and the spec named — a typo must not claim a slot nobody can lease (row 9 "exit 2; standard error holds `9` and the spec's path; no store file"; D5 "a slot the spec has no row for is exit 2, standard error naming the slot and the spec's path")"""
        result = self.reserve(9)

        self.assertEqual((2, None), (result.returncode, contents_of(self.store_path)), result.stderr)
        self.assertIn(str(self.spec_path), result.stderr)
        self.assertTrue(lines_naming(result.stderr.replace(str(self.spec_path), ""), 9), result.stderr)

    def test_exits_4_and_writes_no_store__with_no_spec_file(self):
        """with no spec there is no pool to reserve from, and nothing is written (row 10 "exit 4; no store file"; D5 "no spec is exit 4, as `converge`")"""
        self.spec_path.unlink()

        result = self.reserve(2)

        self.assertEqual((4, None), (result.returncode, contents_of(self.store_path)), result.stderr)

    def test_reserves_slot_2_and_exits_0__when_slot_2s_device_is_not_listed(self):
        """a slot whose device is missing can still be reserved — the claim is on the slot number, not the device (row 11 "exit 0"; D1 "A reservation is a claim on a slot number, not on a device. It stands whatever the slot's device does: missing from the listing")"""
        self.given_devices(sim("Example Sim 1", 1))

        result = self.reserve(2)

        self.assertEqual((0, [reservation(2, None, CLOCK)]), (result.returncode, self.stored_reservations()),
                         result.stderr)


# MARK: - R6 · a note outside 1 to 80 characters from space to `~` is exit 2, nothing written (D9)

class NoteForm(ReservePool):
    """No store: a note that got past its check would write one."""

    def assertRefusedNote(self, note):
        """`reserve --slot 2 --note <note>` is exit 2 and leaves no store file."""
        result = self.reserve(2, "--note", note)

        self.assertEqual((2, None), (result.returncode, contents_of(self.store_path)), result.stderr)

    def test_exits_2_writing_no_store__for_a_note_of_81_characters(self):
        """one past the form's 80 characters is refused — `status` prints the note where agents read it (row 12 "`--note` of 81 characters … exit 2 each; no store file"; D9 "1 to 80 characters")"""
        self.assertRefusedNote("x" * 81)

    def test_exits_2_writing_no_store__for_a_note_holding_a_tab(self):
        """a tab is below space and refused (row 12 "holding a tab"; D9 "each from space to `~`")"""
        self.assertRefusedNote("demo\trun")

    def test_exits_2_writing_no_store__for_a_note_holding_a_newline(self):
        """a newline is refused — a note that breaks `status`'s line could forge a slot line an agent trusts (row 12 "a newline"; D9; the exploration doc's risk 2)"""
        self.assertRefusedNote("demo\nrun")

    def test_exits_2_writing_no_store__for_a_note_holding_an_escape_character(self):
        """an escape character is refused — it could rewrite the terminal `status` prints to (row 12 "an escape character"; D9)"""
        self.assertRefusedNote("demo\x1b[2Jrun")

    def test_exits_2_writing_no_store__for_a_note_holding_e_acute(self):
        """`é` is above `~` and refused (row 12 "`é`"; D9 "ASCII 0x20 to 0x7E")"""
        self.assertRefusedNote("café")

    def test_exits_2_writing_no_store__for_a_note_holding_delete(self):
        """DEL (0x7F), one past `~`, is refused (D9 "ASCII 0x20 to 0x7E")"""
        self.assertRefusedNote("demo\x7frun")

    def test_exits_2_writing_no_store__for_an_empty_note(self):
        """an empty note is refused, not stored as a note of nothing (row 12 "empty"; D9 "1 to 80 characters")"""
        self.assertRefusedNote("")


# MARK: - R5 · a `reserve` line outside D5 is exit 2 and touches the store not at all (D5)

class ReserveLines(ReservePool):
    """`session-def`'s lease on slot 1 records a pid that is gone: a line that got as far as the
    store would reap it and rewrite the file."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))
        self.store_before = contents_of(self.store_path)

    def assertRefused(self, result):
        """Exit 2, the store byte for byte as it was."""
        self.assertEqual((2, self.store_before), (result.returncode, contents_of(self.store_path)), result.stderr)

    def test_exits_2_leaving_the_store__for_reserve_without_slot(self):
        """`reserve` with no `--slot` is refused — there is no slot it could mean (row 13 "`reserve` … exit 2 each; the store untouched"; D5 "`reserve --slot N`")"""
        self.assertRefused(self.admin("reserve", "--spec", str(self.spec_path)))

    def test_exits_2_leaving_the_store__for_reserve_slot_0(self):
        """slots start at 1, and a 0 read as "none" or "all" would claim the wrong thing (row 13 "`reserve --slot 0`"; D2 "`slot` an integer of 1 or more") — a declared guard: no spec row has slot 0, so the row check refuses it too, and this guards the store against a slot 0 should that check move after the store opens"""
        self.assertRefused(self.reserve(0))

    def test_exits_2_leaving_the_store__for_reserve_with_an_extra_word(self):
        """a word `reserve` does not take is refused — a mistyped note must not run as a reservation without one (row 13 "`reserve --slot 2 extra`")"""
        self.assertRefused(self.reserve(2, "extra"))

    def test_exits_2_leaving_the_store__for_reserve_force(self):
        """there is no `--force`: a held slot is taken back with `release --force` first (row 13 "`reserve --slot 2 --force`"; D5 "There is no `--force`")"""
        self.assertRefused(self.reserve(2, "--force"))

    def test_exits_2_leaving_the_store__for_reserve_with_owner(self):
        """a reservation has no owner, so `--owner` is not on the line (row 13 "`reserve --slot 2 --owner session-abc`"; D5's line)"""
        self.assertRefused(self.reserve(2, "--owner", OWNER))


if __name__ == "__main__":
    unittest.main()
