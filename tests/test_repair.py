"""`robolease-admin repair`, and the exit-5 line that names it (robolease-030 U3; R11 to R14, D2, D5,
D12 to D15). When the store's own read fails, every verb that reaches the store, `repair` aside, exits
5 and leaves the file. The line names `robolease-admin repair` when, and only when, everything wrong
with the store is something `repair --apply` sets aside. `repair` takes `--apply` and no other
option. Without it, `repair` prints one line per entry it would set aside: the list, the entry's place
in it counted from 1, its slot when that is a whole number of 1 or more, and why. It then changes
nothing and exits 5. With `--apply` it copies `leases.json` byte for byte to
`leases.json.before-repair-<now>` and saves the store without the entries that fail. It prints the
copy's path and each entry set aside, touches no device, reads no spec, and exits 0. Of two
reservations on one slot it keeps the lowest `reserved_at`, and the first when they tie. Two leases on
one slot, or two tickets with one value, are both set aside. A file or a list it cannot read at all is
set aside whole. A `schema` that is an integer other than 1 is left alone. An unknown-kind lease or
ticket, and an unknown top-level key, are kept. With nothing wrong, or no store, `repair` says so,
exits 0 and writes nothing.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`, set
up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK` (1795000000). Which stream one of
`repair`'s lines is on is not pinned (assumed Q1). "No device command" is read from what the fake
`xcrun`, `adb` and `emulator` recorded."""
import contextlib
import errno
import io
import json
import os
import re
import tempfile
import unittest
from unittest import mock

from robolease import admin, cli
from tests.fake_xcrun import DEVICE_LIST, operation_of
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, SPEC_VARIABLE, THIRD_OWNER, AndroidTestCase, LeaseTestCase, android_lease,
    both_streams, contents_of, emulator_record, lease, lines_naming, lines_with, reservation, row, sim, ticket,
    time_limit,
)

REPAIR = "repair"
APPLY = "--apply"
REPAIR_COMMAND = "robolease-admin repair"
# D13: `leases.json.before-repair-<seconds>`, `<seconds>` from `cli.now()`, which is CLOCK.
COPY_NAME = "leases.json.before-repair-1795000000"
COPY_PREFIX = "leases.json.before-repair"
NOT_JSON = b"this is not JSON\n"
NEWER = re.compile(r"(?i)\bnewer\b")
STORE_KEYS = {"schema", "leases", "waiters", "reservations"}
UNKNOWN_KIND = "tvos-simulator"
NEW_KEY = "history"
NEW_VALUE = {"moved": [{"slot": 2, "at": CLOCK - 3600}], "by": "a newer version"}
# Text a broken entry carries outside every form: none of it may be printed (brief, Invariants).
PLANTED_KIND = "TV Simulator"
PLANTED_OWNER = "planted owner Qx7"
PLANTED_NAME = "Planted Name Kw2"
PLANTED_CWD = "/planted/cwd/Zn5"
PLANTED_TICKET = "planted ticket Vb3"
PLANTED_TICKET_OWNER = "planted owner Lm4"
PLANTED_TEXT = "planted-text-Hj3"
# R13c's whole-file cases: each is set aside whole.
WHOLE_FILE_CASES = (
    ("not UTF-8", b'{"schema": 1, "leases": [], "note": "caf\xe9"}'),
    ("not JSON", NOT_JSON),
    ("a JSON array", b"[]"),
    ("no schema", b'{"leases": []}'),
    ("schema as text", b'{"schema": "1", "leases": []}'),
    ("schema 1.0", b'{"schema": 1.0, "leases": []}'),
    ("schema true", b'{"schema": true, "leases": []}'),
    ("schema null", b'{"schema": null, "leases": []}'),
)


def sound_lease(slot, owner=OTHER_OWNER):
    """A live lease of `owner` on `slot`'s simulator, `Example Sim <slot>`, device `<slot>`."""
    return lease(slot, "Example Sim %d" % slot, slot, owner=owner, clock=CLOCK)


def without_device_id(slot, owner=THIRD_OWNER):
    """A lease of `owner` on `slot` in the version-1 shape except that it has no `device_id`: the
    brief's Example of a broken entry."""
    entry = lease(slot, "Example Sim %s" % (slot,), 5, owner=owner, clock=CLOCK)
    del entry["device_id"]
    return entry


def unknown_kind_lease(slot=2):
    """U2's Example: a `tvos-simulator` lease, `runtime` null, with a field `"tv": true`."""
    entry = lease(slot, "Example TV", 92, owner=THIRD_OWNER, runtime=None, clock=CLOCK)
    entry.update(kind=UNKNOWN_KIND, tv=True)
    return entry


def unknown_kind_ticket():
    entry = ticket("tv-ticket-1", THIRD_OWNER, runtime=None, kind=UNKNOWN_KIND, queued_at=CLOCK - 100)
    entry["tv"] = True
    return entry


def list_lines(text, name):
    """The lines of `text` naming the store's list `name` as a whole word, `leases.json` aside: the
    lines about that list (assumed Q2)."""
    pattern = re.compile(r"\b%s\b(?!\.json)" % name)
    return [line for line in text.splitlines() if pattern.search(line)]


def names_slot(line, slot):
    """`line` names `slot` as `slot N` (assumed Q3)."""
    return re.search(r"(?i)\bslot\W{0,3}%d(?!\w|\.\d)" % slot, line) is not None


def entry_lines(text, name, place, slot=None):
    """The lines about list `name` naming `place` as a whole number and, when given, `slot N`."""
    return [line for line in list_lines(text, name)
            if lines_naming(line, place) and (slot is None or names_slot(line, slot))]


class RepairSteps:
    """What every suite here asks of the scratch state directory."""

    @property
    def copy_path(self):
        return self.state_dir / COPY_NAME

    def repair(self, *args, env=None):
        """`robolease-admin repair <args>`, waited for."""
        return self.admin(REPAIR, *args, env=env)

    def copies(self):
        """The names in the state directory that begin `leases.json.before-repair`."""
        if not self.state_dir.is_dir():
            return []
        return sorted(path.name for path in self.state_dir.iterdir() if path.name.startswith(COPY_PREFIX))

    def forget_copies(self):
        """Removes every copy, so the next `--apply` at CLOCK finds its name free."""
        for name in self.copies():
            (self.state_dir / name).unlink()

    def device_commands(self):
        """Every `xcrun` call the fake recorded but a listing (assumed Q10)."""
        return [call["argv"] for call in self.fake.calls() if operation_of(call["argv"]) not in ("list", DEVICE_LIST)]

    def assertLeftAlone(self, result, snapshot):
        """Exit 5, the store not rewritten (bytes, inode, mtime) and no copy."""
        self.assertEqual((5, snapshot, []), (result.returncode, self.store_snapshot(), self.copies()),
                         both_streams(result))

    def assertNamesRepair(self, result, before):
        """001's exit 5 naming the store, and that one line names `robolease-admin repair` (D15)."""
        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual(1, len(lines_with(result.stderr, str(self.store_path), REPAIR_COMMAND)), result.stderr)

    def assertDoesNotNameRepair(self, result, path, before):
        """001's exit 5 naming `path`, and no word `repair` (D15)."""
        self.assertUnreadableStateError(result, path, before)
        self.assertNotIn(REPAIR, result.stderr)


class RepairCase(RepairSteps, LeaseTestCase):
    """Slots 1, 2 and 5 on iOS 27.2, `Example Sim <n>` as `<n>`, listed and shut down; now is CLOCK; a
    listing that exits non-zero is retried with no wait."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(n, "Example Sim %d" % n) for n in (1, 2, 5)])
        self.given_devices(*(sim("Example Sim %d" % n, n) for n in (1, 2, 5)))

    def given_example_store(self):
        """The Example: `session-abc`'s lease on slot 1, a lease with no `device_id` on slot 5 at
        place 2, and `session-def`'s lease on slot 2. Returns the file's bytes."""
        self.given_store(sound_lease(1, OWNER), without_device_id(5), sound_lease(2))
        return contents_of(self.store_path)

    def given_document(self, document):
        """The store holding exactly `document`. Returns the file's bytes."""
        self.given_json(self.store_path, document)
        return contents_of(self.store_path)


# MARK: - The brief's Examples

class TheExample(RepairCase):
    """A store of two sound leases and one with no `device_id` (U3 Example)."""

    def setUp(self):
        super().setUp()
        self.before = self.given_example_store()

    def test_exits_5_naming_robolease_admin_repair__for_status(self):
        """`status` exits 5 and its line names `robolease-admin repair` — the maintainer learns the cure from the failure (U3 Example "`status` exits 5 naming `repair`"; D15)"""
        result = self.status()

        self.assertNamesRepair(result, self.before)

    def test_names_the_list_place_2_and_slot_5_and_exits_5__for_repair(self):
        """the dry run names the broken lease by list, place and slot — a line with no place cannot be checked against the file (U3 Example "`repair` names slot and list and exits 5"; R12) (assumed Q1, Q2, Q3)"""
        result = self.repair()

        self.assertEqual(5, result.returncode, both_streams(result))
        self.assertEqual(1, len(entry_lines(both_streams(result), "leases", 2, 5)), both_streams(result))
        self.assertEqual(1, len(list_lines(both_streams(result), "leases")), both_streams(result))

    def test_leaves_the_store_and_makes_no_copy__for_repair(self):
        """the dry run writes nothing — a dry run that saved would be `--apply` without the copy (U3 Example "the file byte for byte as before"; R12 "it changes nothing")"""
        snapshot = self.store_snapshot()

        result = self.repair()

        self.assertLeftAlone(result, snapshot)

    def test_exits_0_with_a_copy_equal_to_the_old_bytes__for_repair_apply(self):
        """`--apply` copies the old bytes to `leases.json.before-repair-1795000000` — what is set aside is kept there, never lost (U3 Example "`repair --apply` exits 0, the copy equals the old bytes"; D5; D13)"""
        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual(self.before, contents_of(self.copy_path))

    def test_saves_the_two_sound_leases_in_their_order__for_repair_apply(self):
        """the store keeps the sound leases unchanged and in their order, without the broken one (R13 "saves the store without the entries that fail")"""
        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual([sound_lease(1, OWNER), sound_lease(2)], self.stored_leases())

    def test_prints_the_copys_path_and_the_entry_set_aside__for_repair_apply(self):
        """`--apply` says where the copy is and what it set aside (R13 "prints the copy's path and each entry set aside") (assumed Q1, Q2, Q3)"""
        result = self.repair(APPLY)

        self.assertIn(str(self.copy_path), both_streams(result))
        self.assertEqual(1, len(entry_lines(both_streams(result), "leases", 2, 5)), both_streams(result))

    def test_shows_slots_1_and_2_leased__for_status_after_repair_apply(self):
        """after `--apply` the tool works again, with the two leases (U3 Example "and `status` then exits 0 with two leases")"""
        repaired = self.repair(APPLY)
        self.assertEqual(0, repaired.returncode, both_streams(repaired))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2], sorted(entry["slot"] for entry in status["slots"] if entry["state"] == "leased"))


class TheSchema2Example(RepairCase):
    """A store whose `schema` is 2 (U3 Example)."""

    def setUp(self):
        super().setUp()
        self.given_document({"schema": 2, "leases": [], "future": True})
        self.snapshot = self.store_snapshot()

    def test_exits_5_and_makes_no_before_repair_file__for_repair_apply(self):
        """a newer version's store is left alone — setting it aside would drop what a newer version needs (U3 Example "`repair --apply` exits 5 and no `before-repair` file exists"; D12)"""
        result = self.repair(APPLY)

        self.assertLeftAlone(result, self.snapshot)

    def test_says_a_newer_version_wrote_it__for_repair_apply(self):
        """the line says why: a newer version wrote it (R13d "a line saying a newer version wrote it")"""
        result = self.repair(APPLY)

        self.assertRegex(both_streams(result), NEWER)

    def test_exits_5_saying_a_newer_version_wrote_it__for_repair_without_apply(self):
        """the dry run says the same and writes nothing (R13d "with or without `--apply`")"""
        result = self.repair()

        self.assertLeftAlone(result, self.snapshot)
        self.assertRegex(both_streams(result), NEWER)


# MARK: - R11 · every verb but repair exits 5 and leaves the file; repair takes --apply only

class OtherVerbs(RepairCase):

    def test_exits_5_naming_repair_and_leaves_the_store__for_every_verb_that_reaches_it(self):
        """each verb that reads the store refuses it, exit 5, and names the cure (R11 "every verb but `repair` exits 5 as at the base and leaves the file"; D15) (assumed Q6, Q12)"""
        command, _ = self.given_never_started_command()
        verbs = (
            ("robolease status", lambda: self.status()),
            ("robolease acquire", lambda: self.acquire(OWNER)),
            ("robolease release", lambda: self.release(OWNER)),
            ("robolease run", lambda: self.robolease_run("--", *command)),
            ("robolease-admin converge", lambda: self.converge()),
            ("robolease-admin release --force", lambda: self.force_release(1)),
            ("robolease-admin reap", lambda: self.reap()),
            ("robolease-admin reserve", lambda: self.reserve(5)),
            ("robolease-admin unreserve", lambda: self.unreserve("--slot", "5")),
        )
        for verb, run in verbs:
            with self.subTest(verb=verb):
                before = self.given_example_store()

                result = run()

                self.assertNamesRepair(result, before)


class RepairLine(RepairCase):

    def test_exits_2_leaving_the_store_and_making_no_copy__for_spec_or_listing(self):
        """`repair` reads no spec and no listing, so it takes neither option (R11 "`repair` takes `--apply` and no other option: no `--spec`, no `--listing`")"""
        self.given_example_store()
        snapshot = self.store_snapshot()
        listing = self.given_listing_file([sim("Example Sim 1", 1)])
        for args in (("--spec", str(self.spec_path)), ("--listing", str(listing)),
                     (APPLY, "--spec", str(self.spec_path)), (APPLY, "--listing", str(listing))):
            with self.subTest(args=args):
                result = self.repair(*args)

                self.assertEqual((2, snapshot, []), (result.returncode, self.store_snapshot(), self.copies()),
                                 both_streams(result))


# MARK: - D15 · the exit-5 line names repair when, and only when, repair --apply cures the store

class ExitFiveLine(RepairCase):

    def test_names_repair__for_a_store_that_is_not_json(self):
        """a file that is not JSON is one `repair --apply` sets aside whole, so the line names it (D15; R13c)"""
        self.given_bytes(self.store_path, NOT_JSON)
        before = contents_of(self.store_path)

        result = self.status()

        self.assertNamesRepair(result, before)

    def test_names_repair__for_a_ticket_that_fails(self):
        """a broken ticket is set aside as a broken lease is (D15; R12 "per entry")"""
        broken = ticket("t-1", OWNER)
        del broken["owner"]
        before = self.given_document({"schema": 1, "leases": [sound_lease(1)], "waiters": [broken]})

        result = self.status()

        self.assertNamesRepair(result, before)

    def test_does_not_name_repair__for_status_on_a_schema_2_store(self):
        """`repair` leaves a newer store alone, so naming it would send the maintainer to a verb that cannot help (D15 "a `schema` other than 1"; D12)"""
        before = self.given_document({"schema": 2, "leases": []})

        result = self.status()

        self.assertDoesNotNameRepair(result, self.store_path, before)

    def test_does_not_name_repair__for_reap_on_a_schema_2_store(self):
        """the same through `robolease-admin`'s line (D15)"""
        before = self.given_document({"schema": 2, "leases": []})

        result = self.reap()

        self.assertDoesNotNameRepair(result, self.store_path, before)

    def test_does_not_name_repair__for_a_lease_whose_schema_is_2(self):
        """an entry whose `schema` is 2 is left alone, so the line does not name `repair` (D15; D12 "or any entry's `schema`")"""
        newer = dict(sound_lease(5), schema=2)
        before = self.given_document({"schema": 1, "leases": [sound_lease(1), newer]})

        result = self.status()

        self.assertDoesNotNameRepair(result, self.store_path, before)

    def test_does_not_name_repair__for_a_failing_lease_beside_a_schema_2_reservation(self):
        """when only part of what is wrong is curable, the line does not name `repair` (D15 "and everything wrong with the store is something `repair --apply` sets aside")"""
        before = self.given_document({"schema": 1, "leases": [sound_lease(1), without_device_id(5)],
                                      "reservations": [dict(reservation(2), schema=2)]})

        result = self.status()

        self.assertDoesNotNameRepair(result, self.store_path, before)

    def test_does_not_name_repair__for_a_store_that_is_a_directory(self):
        """a directory is no store `repair` can copy (D15; R13e "a directory is exit 5 as at the base")"""
        self.store_path.mkdir(parents=True)
        (self.store_path / "inside.txt").write_text("x", encoding="utf-8")
        before = contents_of(self.store_path)

        result = self.status()

        self.assertDoesNotNameRepair(result, self.store_path, before)

    def test_does_not_name_repair__for_a_store_that_cannot_be_opened(self):
        """a store that cannot be opened is no store `repair` can read (D15; R13e "cannot be opened")"""
        before = self.given_example_store()
        self.given_unopenable(self.store_path)

        result = self.status()

        self.assertDoesNotNameRepair(result, self.store_path, before)

    def test_does_not_name_repair__for_a_spec_that_is_not_json(self):
        """a broken spec is not the store's own read failing (D15 "the failure is `store._read`'s")"""
        self.given_bytes(self.spec_path, NOT_JSON)
        before = contents_of(self.spec_path)

        result = self.status()

        self.assertDoesNotNameRepair(result, self.spec_path, before)


class ExitFiveProblem(RepairCase):
    """With more than one fault, the exit-5 line names the first problem a read finds: the file, then
    each list in turn, its shape before its repeats (R11)."""

    def assertProblem(self, document, problem, names_repair):
        before = self.given_document(document)

        result = self.status()

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual((1, names_repair), (len(lines_with(result.stderr, problem)), REPAIR_COMMAND in result.stderr),
                         result.stderr)

    def test_names_the_lease_shape__for_a_repeat_before_a_broken_lease(self):
        """two sound leases on slot 5 ahead of a broken one: the line names the shape before the repeat"""
        self.assertProblem({"schema": 1, "leases": [sound_lease(5), sound_lease(5, THIRD_OWNER), without_device_id(7)]},
                           "holds a lease that is not the version 1 shape", True)

    def test_names_the_reservation_shape__for_a_repeat_before_a_broken_reservation(self):
        """two reservations on slot 3 ahead of a broken one: the shape before the repeat"""
        self.assertProblem({"schema": 1, "leases": [], "reservations": [
            reservation(3, reserved_at=10), reservation(3, reserved_at=5), reservation(4, note="n" * 81)]},
            "holds a reservation that is not the version 1 shape", True)

    def test_names_the_lease_shape__for_a_broken_lease_beside_a_newer_ticket(self):
        """a broken lease and a `schema` 2 ticket: the line names the lease and no repair (D15)"""
        self.assertProblem({"schema": 1, "leases": [without_device_id(5)],
                            "waiters": [dict(ticket("t-1", OWNER), schema=2)]},
                           "holds a lease that is not the version 1 shape", False)

    def test_names_no_lease_store__for_leases_not_a_list_beside_a_newer_ticket(self):
        """a `leases` that is not a list and a `schema` 2 ticket: the line names the store (D15)"""
        self.assertProblem({"schema": 1, "leases": {}, "waiters": [dict(ticket("t-1", OWNER), schema=2)]},
                           "not a version 1 lease store", False)


# MARK: - R12 · the dry run: one line per entry, from validated fields only, nothing changed, exit 5

class DryRun(RepairCase):

    def test_prints_one_line_per_failing_lease_with_its_place_and_slot(self):
        """two broken leases give two lines, each with its own place and slot (R12 "one line per entry … the entry's place in that list counted from 1, its slot") (assumed Q2, Q3)"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), without_device_id(5), sound_lease(2),
                                                     without_device_id(7)]})

        result = self.repair()

        text = both_streams(result)
        self.assertEqual(5, result.returncode, text)
        self.assertEqual((2, 1, 1), (len(list_lines(text, "leases")), len(entry_lines(text, "leases", 2, 5)),
                                     len(entry_lines(text, "leases", 4, 7))), text)

    def test_names_slot_1__for_a_failing_lease_on_slot_1(self):
        """slot 1 is a whole number of 1 or more, so it is named (R12 "its slot when that is a whole number of 1 or more") (assumed Q3)"""
        self.given_document({"schema": 1, "leases": [sound_lease(2), sound_lease(5), without_device_id(1)]})

        result = self.repair()

        self.assertEqual(1, len(entry_lines(both_streams(result), "leases", 3, 1)), both_streams(result))

    def test_names_no_slot__for_a_failing_lease_on_slot_0(self):
        """slot 0 is not 1 or more, so the line names the place and no slot (R12)"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), without_device_id(0)]})

        result = self.repair()

        lines = entry_lines(both_streams(result), "leases", 2)
        self.assertEqual(1, len(lines), both_streams(result))
        self.assertEqual(([], False), (lines_naming(lines[0], 0), names_slot(lines[0], 0)))

    def test_names_no_slot__for_a_lease_whose_slot_is_text(self):
        """a slot stored as text is no whole number and is not echoed (R12; Invariant "built from validated fields")"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), dict(sound_lease(5), slot="8642")]})

        result = self.repair()

        lines = entry_lines(both_streams(result), "leases", 2)
        self.assertEqual(1, len(lines), both_streams(result))
        self.assertNotIn("8642", both_streams(result))

    def test_names_waiters_and_place_1__for_a_ticket_that_fails(self):
        """a broken ticket is named by its list, `waiters`, and its place (R12 "which list, the entry's place in that list counted from 1")"""
        broken = ticket("t-1", OWNER)
        del broken["owner"]
        self.given_document({"schema": 1, "leases": [sound_lease(2)], "waiters": [broken]})

        result = self.repair()

        self.assertEqual(5, result.returncode, both_streams(result))
        self.assertEqual(1, len(entry_lines(both_streams(result), "waiters", 1)), both_streams(result))

    def test_names_reservations_place_2_and_slot_4__for_a_reservation_that_fails(self):
        """a reservation whose note is 81 characters is named by list, place and slot (R12)"""
        self.given_document({"schema": 1, "leases": [], "reservations": [reservation(2, note="bench"),
                                                                         reservation(4, note="n" * 81)]})

        result = self.repair()

        self.assertEqual(5, result.returncode, both_streams(result))
        self.assertEqual(1, len(entry_lines(both_streams(result), "reservations", 2, 4)), both_streams(result))

    def given_planted_lease(self):
        """A lease on slot 5 whose kind is outside the kind form (D8), with its owner, name and cwd
        holding planted text."""
        planted = lease(5, PLANTED_NAME, 5, owner=PLANTED_OWNER, cwd=PLANTED_CWD, clock=CLOCK)
        planted["kind"] = PLANTED_KIND
        self.given_document({"schema": 1, "leases": [sound_lease(1), planted]})

    def test_prints_no_stored_text_outside_a_form__for_a_lease_that_fails(self):
        """a broken lease's kind, owner, name and cwd are not echoed — stored text reaching a terminal or an agent is the attack the forms exist for (Invariants "No stored text outside a form reaches standard output or standard error")"""
        self.given_planted_lease()

        text = both_streams(self.repair())

        self.assertEqual([], [planted for planted in (PLANTED_KIND, PLANTED_OWNER, PLANTED_NAME, PLANTED_CWD)
                              if planted in text], text)

    def test_prints_no_stored_text_outside_a_form__for_repair_apply(self):
        """`--apply`'s lines are held to the same (Invariants)"""
        self.given_planted_lease()

        text = both_streams(self.repair(APPLY))

        self.assertEqual([], [planted for planted in (PLANTED_KIND, PLANTED_OWNER, PLANTED_NAME, PLANTED_CWD)
                              if planted in text], text)

    def test_prints_no_stored_text_outside_a_form__for_a_ticket_that_fails(self):
        """a broken ticket's value and owner are not echoed (Invariants)"""
        self.given_document({"schema": 1, "leases": [], "waiters": [ticket(PLANTED_TICKET, PLANTED_TICKET_OWNER)]})

        text = both_streams(self.repair())

        self.assertEqual([], [planted for planted in (PLANTED_TICKET, PLANTED_TICKET_OWNER) if planted in text], text)

    def test_prints_no_stored_text__for_a_store_that_is_not_json(self):
        """a file that is not JSON is not echoed (Invariants)"""
        self.given_bytes(self.store_path, PLANTED_TEXT.encode("utf-8") + b" is not JSON\n")

        result = self.repair()

        self.assertNotIn(PLANTED_TEXT, both_streams(result))


# MARK: - R13 · --apply: the copy, the save, no device, no spec, exit 0

class Apply(RepairCase):

    def test_runs_no_device_command__for_a_simulator_lease_set_aside(self):
        """setting aside a booted simulator's lease leaves the simulator as it is — someone may be using it (R13 "touches no device"; D5) (assumed Q10)"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"), sim("Example Sim 5", 5))
        self.given_document({"schema": 1, "leases": [sound_lease(1), sound_lease(2, owner="bad owner!")]})

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual(([sound_lease(1)], []), (self.stored_leases(), self.device_commands()))

    def test_exits_0__with_a_spec_that_is_not_json(self):
        """`repair` reads no spec, so a broken one does not stop it (R13 "reads no spec")"""
        self.given_example_store()
        self.given_bytes(self.spec_path, NOT_JSON)

        result = self.repair(APPLY, env=self.env(**{SPEC_VARIABLE: str(self.spec_path)}))

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual([sound_lease(1, OWNER), sound_lease(2)], self.stored_leases())

    def test_exits_0__with_no_spec(self):
        """a machine with no spec can still repair its store (R13 "reads no spec")"""
        self.given_example_store()
        self.spec_path.unlink()

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))

    def test_keeps_the_sound_ticket_and_reservation__beside_a_lease_set_aside(self):
        """the other lists' sound entries are saved as they were, under `schema` 1 (R13 "saves the store without the entries that fail")"""
        waiting = ticket("t-1", OWNER)
        held_back = reservation(2, note="bench")
        self.given_document({"schema": 1, "leases": [sound_lease(1), without_device_id(5)],
                             "waiters": [waiting], "reservations": [held_back]})

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        document = self.stored()
        self.assertEqual((1, [sound_lease(1)], [waiting], [held_back]),
                         (document["schema"], document["leases"], document["waiters"], document["reservations"]))


# MARK: - R13a, R13b · two entries on one slot or with one value (D14)

class TwoOnOneSlot(RepairCase):

    def test_keeps_the_lowest_reserved_at__for_two_reservations_on_one_slot(self):
        """the earlier reservation is kept — dropping both would hand the person's slot to the next request (D14 "keeps the one with the lowest `reserved_at`")"""
        later, earlier, other = (reservation(5, note="later", reserved_at=CLOCK - 100),
                                 reservation(5, note="earlier", reserved_at=CLOCK - 500), reservation(2, note="other"))
        self.given_document({"schema": 1, "leases": [], "reservations": [later, earlier, other]})

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual([earlier, other], self.stored_reservations())

    def test_keeps_the_first__for_two_reservations_on_one_slot_at_one_time(self):
        """on a tie the first in the list is kept (D14 "the first in the list on a tie")"""
        first, second = (reservation(5, note="first", reserved_at=CLOCK - 100),
                         reservation(5, note="second", reserved_at=CLOCK - 100))
        self.given_document({"schema": 1, "leases": [], "reservations": [first, second]})

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual([first], self.stored_reservations())

    def test_names_only_the_later_reservation__for_repair_without_apply(self):
        """the dry run names the one it would set aside, place 1 on slot 5, and not the one it keeps (R12; D14) (assumed Q2, Q3)"""
        self.given_document({"schema": 1, "leases": [], "reservations": [
            reservation(5, note="later", reserved_at=CLOCK - 100), reservation(5, note="earlier", reserved_at=CLOCK - 500),
            reservation(2, note="other")]})

        result = self.repair()

        text = both_streams(result)
        self.assertEqual(5, result.returncode, text)
        self.assertEqual((1, 1), (len(list_lines(text, "reservations")), len(entry_lines(text, "reservations", 1, 5))),
                         text)

    def test_sets_both_aside__for_two_leases_on_one_slot(self):
        """two leases name two holders and nothing says which is right, so both go (D14 "of two leases on one slot … it sets both aside")"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), sound_lease(5), sound_lease(5, owner=THIRD_OWNER)]})

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual([sound_lease(1)], self.stored_leases())

    def test_names_both_leases__for_repair_without_apply(self):
        """the dry run names each, places 2 and 3 on slot 5 (R12; D14) (assumed Q2, Q3)"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), sound_lease(5), sound_lease(5, owner=THIRD_OWNER)]})

        result = self.repair()

        text = both_streams(result)
        self.assertEqual((5, 1, 1), (result.returncode, len(entry_lines(text, "leases", 2, 5)),
                                     len(entry_lines(text, "leases", 3, 5))), text)

    def test_sets_both_aside__for_two_tickets_with_one_value(self):
        """two tickets with one value are both set aside, a third kept (D14 "or two tickets with one `ticket` value, it sets both aside")"""
        kept = ticket("t-1", OWNER)
        self.given_document({"schema": 1, "leases": [], "waiters": [
            kept, ticket("t-2", OTHER_OWNER), ticket("t-2", THIRD_OWNER)]})

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual([kept], self.stored_waiters())

    def test_sets_both_aside__for_a_known_and_an_unknown_kind_lease_on_one_slot(self):
        """an unknown-kind lease counts as a lease on its slot (D14; U2 R9 "two leases on one slot with an unknown-kind lease counted")"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), sound_lease(2), unknown_kind_lease(2)]})

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual([sound_lease(1)], self.stored_leases())


# MARK: - R13c · a file, or a list, that cannot be read at all is set aside whole

class WholeFile(RepairCase):

    def test_sets_the_file_aside_and_starts_empty__for_repair_apply(self):
        """a file it cannot read as a store goes to the copy whole, and the store starts empty (R13c "set aside whole and the store starts empty"; D12 "`2.0` or `"2"` is a broken value") (assumed Q5)"""
        for label, data in WHOLE_FILE_CASES:
            with self.subTest(label):
                self.forget_copies()
                self.given_bytes(self.store_path, data)

                result = self.repair(APPLY)

                self.assertEqual(0, result.returncode, both_streams(result))
                self.assertEqual(data, contents_of(self.copy_path))
                document = self.stored()
                self.assertEqual((1, [], [], [], set()),
                                 (document.get("schema"), document.get("leases"), document.get("waiters", []),
                                  document.get("reservations", []), set(document) - STORE_KEYS))

    def test_exits_5_changing_nothing__for_repair_without_apply(self):
        """the dry run on such a file changes nothing (R12 "it changes nothing and exits 5")"""
        for label, data in WHOLE_FILE_CASES:
            with self.subTest(label):
                self.given_bytes(self.store_path, data)
                snapshot = self.store_snapshot()

                result = self.repair()

                self.assertLeftAlone(result, snapshot)


class WholeList(RepairCase):
    """Beside the broken list: a sound ticket `t-1`, a reservation on slot 5, and sound leases on
    slots 1 and 2, whichever the test does not break."""

    def setUp(self):
        super().setUp()
        self.leases = [sound_lease(1), sound_lease(2)]
        self.waiting = [ticket("t-1", OWNER)]
        self.held_back = [reservation(5, note="bench")]

    def assertSaved(self, result, leases, waiters, reservations):
        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual((leases, waiters, reservations),
                         (self.stored_leases(), self.stored_waiters(), self.stored_reservations()))

    def test_starts_leases_empty_and_keeps_the_other_lists__for_leases_absent_or_not_a_list(self):
        """no `leases` list, or one that is not a list, is set aside whole, and the queue and the reservations stay (R13c "a `leases` that is absent or not a list … is set aside whole and the other lists' sound entries are kept")"""
        for label, document in (("absent", {"schema": 1, "waiters": self.waiting, "reservations": self.held_back}),
                                ("an object", {"schema": 1, "leases": {"1": sound_lease(1)}, "waiters": self.waiting,
                                               "reservations": self.held_back})):
            with self.subTest(label):
                self.forget_copies()
                self.given_document(document)

                result = self.repair(APPLY)

                self.assertSaved(result, [], self.waiting, self.held_back)

    def test_starts_waiters_empty_and_keeps_the_other_lists__for_waiters_not_a_list(self):
        """a `waiters` that is there and is not a list, `null` included, is set aside whole (R13c "a `waiters` … that is present and not a list")"""
        for value in ("none", None):
            with self.subTest(waiters=value):
                self.forget_copies()
                self.given_document({"schema": 1, "leases": self.leases, "waiters": value, "reservations": self.held_back})

                result = self.repair(APPLY)

                self.assertSaved(result, self.leases, [], self.held_back)

    def test_starts_reservations_empty_and_keeps_the_other_lists__for_reservations_not_a_list(self):
        """a `reservations` that is there and is not a list is set aside whole (R13c "or `reservations` that is present and not a list")"""
        for value in (5, {}):
            with self.subTest(reservations=value):
                self.forget_copies()
                self.given_document({"schema": 1, "leases": self.leases, "waiters": self.waiting, "reservations": value})

                result = self.repair(APPLY)

                self.assertSaved(result, self.leases, self.waiting, [])

    def test_names_waiters__for_repair_without_apply_on_waiters_null(self):
        """the dry run names the list it would set aside and writes nothing (R12; R13c) (assumed Q2)"""
        self.given_document({"schema": 1, "leases": self.leases, "waiters": None})
        snapshot = self.store_snapshot()

        result = self.repair()

        self.assertLeftAlone(result, snapshot)
        self.assertNotEqual([], list_lines(both_streams(result), "waiters"), both_streams(result))


# MARK: - R13d · a schema that is an integer other than 1 is left alone (D12)

class NewerSchema(RepairCase):

    def test_leaves_the_store_alone__for_a_lease_whose_schema_is_2_beside_a_failing_lease(self):
        """one entry a newer version wrote keeps the whole store as it is, the broken lease too (R13d "an entry whose `schema` is an integer other than 1 is left alone … no copy, nothing set aside"; D12)"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), without_device_id(5),
                                                     dict(sound_lease(2), schema=2)]})
        snapshot = self.store_snapshot()

        result = self.repair(APPLY)

        self.assertLeftAlone(result, snapshot)
        self.assertRegex(both_streams(result), NEWER)

    def test_leaves_the_store_alone__for_a_ticket_whose_schema_is_2(self):
        """a newer ticket is left alone (R13d)"""
        self.given_document({"schema": 1, "leases": [], "waiters": [dict(ticket("t-1", OWNER), schema=2)]})
        snapshot = self.store_snapshot()

        result = self.repair(APPLY)

        self.assertLeftAlone(result, snapshot)

    def test_leaves_the_store_alone__for_a_reservation_whose_schema_is_3(self):
        """a newer reservation is left alone (R13d)"""
        self.given_document({"schema": 1, "leases": [], "reservations": [dict(reservation(5), schema=3)]})
        snapshot = self.store_snapshot()

        result = self.repair(APPLY)

        self.assertLeftAlone(result, snapshot)

    def test_leaves_the_store_alone__for_a_lease_whose_schema_is_0(self):
        """0 is an integer other than 1, so it is left alone too (D12 "an integer other than 1") (Q9)"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), dict(sound_lease(2), schema=0)]})
        snapshot = self.store_snapshot()

        result = self.repair(APPLY)

        self.assertLeftAlone(result, snapshot)

    def test_sets_aside__a_lease_whose_schema_is_2_as_text_or_2_0(self):
        """`"2"` and `2.0` are not integers, so the lease is broken and set aside (D12 "a `schema` of `2.0` or `"2"` is a broken value and is set aside")"""
        for value in ("2", 2.0):
            with self.subTest(schema=value):
                self.forget_copies()
                self.given_document({"schema": 1, "leases": [sound_lease(1), dict(sound_lease(2), schema=value)]})

                result = self.repair(APPLY)

                self.assertEqual(0, result.returncode, both_streams(result))
                self.assertEqual([sound_lease(1)], self.stored_leases())


# MARK: - R13e · the copy cannot be made; a store that cannot be opened or is a directory

class CopyCannotBeMade(RepairCase):

    def test_exits_5_naming_the_copy_and_changing_nothing__when_the_copys_name_is_taken(self):
        """an earlier copy is never overwritten, and the store is not saved without one (R13e; D13 "A name already taken is exit 5 and nothing is changed")"""
        self.given_example_store()
        earlier = b"an earlier copy\n"
        self.given_bytes(self.copy_path, earlier)
        snapshot = self.store_snapshot()

        result = self.repair(APPLY)

        self.assertEqual((5, snapshot, earlier, [COPY_NAME]),
                         (result.returncode, self.store_snapshot(), contents_of(self.copy_path), self.copies()),
                         both_streams(result))
        self.assertIn(str(self.copy_path), result.stderr)

    def test_exits_5_naming_the_copy__when_the_state_directory_cannot_be_written(self):
        """no copy, no save — saving without the copy would lose what was set aside (R13e "when the copy cannot be made, exit 5 naming its path, the store unchanged"; D5)"""
        before = self.given_example_store()
        self.lock_path.touch()
        self.given_unwritable(self.state_dir)

        result = self.repair(APPLY)

        self.assertEqual((5, before, []), (result.returncode, contents_of(self.store_path), self.copies()),
                         both_streams(result))
        self.assertIn(str(self.copy_path), result.stderr)

    def test_exits_5_doing_nothing__when_the_store_is_a_directory(self):
        """a directory where the store goes is exit 5, and nothing is copied (R13e "a `leases.json` that … is a directory is exit 5 as at the base, with nothing done")"""
        self.store_path.mkdir(parents=True)
        (self.store_path / "inside.txt").write_text("x", encoding="utf-8")
        before = contents_of(self.store_path)

        result = self.repair(APPLY)

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual([], self.copies())

    def test_exits_5_doing_nothing__when_the_store_cannot_be_opened(self):
        """a store that cannot be opened is exit 5, and nothing is copied (R13e "a `leases.json` that cannot be opened")"""
        before = self.given_example_store()
        self.given_unopenable(self.store_path)

        result = self.repair(APPLY)

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual([], self.copies())

    def test_exits_5_doing_nothing__for_repair_without_apply_on_a_directory(self):
        """the dry run on a directory is the same exit 5 (R13e)"""
        self.store_path.mkdir(parents=True)
        before = contents_of(self.store_path)

        result = self.repair()

        self.assertUnreadableStateError(result, self.store_path, before)


# MARK: - R13f · what this version does not know is kept

class KeptWhatItDoesNotKnow(RepairCase):
    """`session-def`'s lease on slot 1, U2's `tvos-simulator` lease on slot 2, a lease with no
    `device_id` on slot 5 at place 3, a `tvos-simulator` ticket, and the top-level key `history`."""

    def setUp(self):
        super().setUp()
        self.tv = unknown_kind_lease(2)
        self.tv_ticket = unknown_kind_ticket()
        self.given_document({"schema": 1, "leases": [sound_lease(1), self.tv, without_device_id(5)],
                             "waiters": [self.tv_ticket], NEW_KEY: NEW_VALUE})

    def test_keeps_the_unknown_kind_lease_ticket_and_key__for_repair_apply(self):
        """a newer version's lease, ticket and key are saved back unchanged, in their places (R13f "an unknown-kind lease or ticket and an unknown top-level key are kept")"""
        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual(([sound_lease(1), self.tv], [self.tv_ticket], NEW_VALUE),
                         (self.stored_leases(), self.stored_waiters(), self.stored().get(NEW_KEY)))

    def test_names_only_the_failing_lease__for_repair_without_apply(self):
        """the dry run names the broken lease at place 3 and nothing it does not know (R12; R13f) (assumed Q2)"""
        result = self.repair()

        text = both_streams(result)
        self.assertEqual((5, 1, 1, []), (result.returncode, len(list_lines(text, "leases")),
                                         len(entry_lines(text, "leases", 3, 5)), list_lines(text, "waiters")), text)


# MARK: - R14 · nothing wrong, or no store: say so, exit 0, write nothing

class NothingWrong(RepairCase):

    def test_exits_0_writing_nothing__with_no_store(self):
        """a machine with no store has nothing to repair (R14 "or no store, `repair` says so with or without `--apply`, exits 0, does not write `leases.json` and makes no copy") (assumed Q13)"""
        for args in ((), (APPLY,)):
            with self.subTest(args=args):
                result = self.repair(*args)

                self.assertEqual((0, False, []), (result.returncode, self.store_path.exists(), self.copies()),
                                 both_streams(result))
                self.assertNotEqual("", both_streams(result).strip())

    def test_exits_0_without_rewriting__for_a_sound_store(self):
        """a sound store, with what this version does not know in it, is not rewritten and gets no copy (R14; R13f) (assumed Q13)"""
        self.given_document({"schema": 1, "leases": [sound_lease(1), unknown_kind_lease(2)],
                             "waiters": [ticket("t-1", OWNER)], "reservations": [reservation(5, note="bench")],
                             NEW_KEY: NEW_VALUE})
        snapshot = self.store_snapshot()
        for args in ((), (APPLY,)):
            with self.subTest(args=args):
                result = self.repair(*args)

                self.assertEqual((0, snapshot, []), (result.returncode, self.store_snapshot(), self.copies()),
                                 both_streams(result))
                self.assertNotEqual("", both_streams(result).strip())

    def test_exits_0_without_rewriting__for_a_store_with_no_waiters_or_reservations_key(self):
        """an absent `waiters` or `reservations` reads as empty: nothing is wrong (R13c "present and not a list"; R14)"""
        self.given_store(sound_lease(1))
        snapshot = self.store_snapshot()

        result = self.repair(APPLY)

        self.assertEqual((0, snapshot, []), (result.returncode, self.store_snapshot(), self.copies()),
                         both_streams(result))

    def test_exits_0_without_reaping__for_an_expired_lease_and_an_unpolled_ticket(self):
        """`repair` reaps nothing: a lease past its time and a ticket 31 s unpolled stay (R14 "does not write `leases.json`")"""
        expired = lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=time_limit(60), renewed_at=CLOCK - 61,
                        clock=CLOCK)
        self.given_store(expired, waiters=[ticket("t-1", OWNER, polled_at=CLOCK - 31)])
        snapshot = self.store_snapshot()

        result = self.repair(APPLY)

        self.assertEqual((0, snapshot, []), (result.returncode, self.store_snapshot(), self.copies()),
                         both_streams(result))


# MARK: - Android · a misplaced emulator lease (D15), and no adb or emulator call (R13)

class AndroidRepair(RepairSteps, AndroidTestCase):
    """The Formats pool: slot 1, `Example Sim 1`, and slot 11, `Example_AVD_1` on console port 5600
    behind adb server 5701; now is CLOCK. A misplaced lease is slot 11's on console port 5602."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_formats_pool()

    @staticmethod
    def misplaced():
        return android_lease(console_port=5602, owner=OTHER_OWNER, clock=CLOCK)

    def test_does_not_name_repair__for_a_misplaced_emulator_lease(self):
        """`repair` does not cure a lease whose serial is not its row's, so the line does not name it (D15 "`cli.refuse_misplaced` … raises the same error for a cause `repair` does not cure"; Out of scope)"""
        self.given_store(self.misplaced())
        before = contents_of(self.store_path)

        result = self.status()

        self.assertDoesNotNameRepair(result, self.store_path, before)

    def test_names_repair__for_a_failing_lease_beside_a_misplaced_emulator_lease(self):
        """the store's own read fails first, and the line names `repair` (D15 "Known gap: a store with a broken entry and a misplaced emulator lease names `repair`")"""
        self.given_store(without_device_id(1), self.misplaced())
        before = contents_of(self.store_path)

        result = self.status()

        self.assertNamesRepair(result, before)

    def test_exits_0_writing_nothing__for_repair_apply_on_a_misplaced_emulator_lease_alone(self):
        """`repair` reads no spec, so a misplaced lease is nothing it can see or set aside (R14; D15 "a cause `repair` does not cure") (assumed Q11)"""
        self.given_store(self.misplaced())
        snapshot = self.store_snapshot()

        result = self.repair(APPLY)

        self.assertEqual((0, snapshot, []), (result.returncode, self.store_snapshot(), self.copies()),
                         both_streams(result))

    def test_runs_no_adb_or_emulator_command__for_an_emulator_lease_set_aside(self):
        """setting aside a running emulator's broken lease leaves the emulator running (R13 "touches no device"; brief "asserted on what the fake `xcrun`, `adb` and `emulator` recorded")"""
        broken = android_lease(owner=OTHER_OWNER, emulator=emulator_record(self.given_running_emulator()), clock=CLOCK)
        broken["adb_server_port"] = "5701"
        self.given_store(broken)
        adb_before, emulator_before = self.android.adb_calls(), self.android.emulator_calls()

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual(([], adb_before, emulator_before, []),
                         (self.stored_leases(), self.android.adb_calls(), self.android.emulator_calls(),
                          self.device_commands()))


# MARK: - robolease-035 U1 · D6: a save that fails after the copy was made removes that copy

# `files.replace_whole` writes `leases.json.tmp` first; a directory of that name fails the save and
# not the copy, which is written under another name (brief, "What is true at the base", (a)).
SAVE_PARTIAL = "leases.json.tmp"
# A copy an earlier `repair --apply` made, an hour before CLOCK.
EARLIER_COPY_NAME = "leases.json.before-repair-1794996400"
# D6 "says it was left as it was": the words are the session's (assumed Q2).
AS_IT_WAS = re.compile(r"(?i)\bas it was\b|\bunchanged\b|\buntouched\b")


class SaveFails(RepairCase):
    """The Example's store (a lease with no `device_id` on slot 5 between two sound leases), and a
    directory named `leases.json.tmp` in the state directory, so `--apply`'s save fails."""

    def setUp(self):
        super().setUp()
        self.before = self.given_example_store()
        (self.state_dir / SAVE_PARTIAL).mkdir()

    def test_exits_5_with_the_store_byte_for_byte_as_before__when_the_save_fails(self):
        """a failed save leaves `leases.json` as it was — a half-done repair must not change the store (U1 Example "exit 5, the store's bytes unchanged"; D6 "exit 5; `leases.json` byte for byte as before")"""
        result = self.repair(APPLY)

        self.assertEqual((5, self.before), (result.returncode, contents_of(self.store_path)), both_streams(result))

    def test_leaves_no_before_repair_file__when_the_save_fails(self):
        """the copy this call made is removed — a copy beside an unchanged store says a repair happened that did not (U1 Example "no `before-repair` file"; D6 "no `leases.json.before-repair-*` file left")"""
        result = self.repair(APPLY)

        self.assertEqual((5, []), (result.returncode, self.copies()), both_streams(result))

    def test_prints_one_line_naming_the_store_and_saying_it_was_left_as_it_was__when_the_save_fails(self):
        """standard error is one line, naming the store's path and saying it was left as it was, with no traceback (D6 "one line on standard error that names the store's path and says it was left as it was") (assumed Q2, Q3)"""
        result = self.repair(APPLY)

        lines = [line for line in result.stderr.splitlines() if line.strip()]
        self.assertEqual(1, len(lines), result.stderr)
        self.assertIn(str(self.store_path), lines[0])
        self.assertRegex(lines[0], AS_IT_WAS)
        self.assertNotIn("Traceback", result.stderr)

    def test_keeps_an_earlier_copy_byte_for_byte__when_the_save_fails(self):
        """an earlier repair's copy is not this call's and stays — it may be the only record of what that repair set aside (D6 "Only the copy this call created is ever removed")"""
        earlier = b"an earlier copy\n"
        self.given_bytes(self.state_dir / EARLIER_COPY_NAME, earlier)

        result = self.repair(APPLY)

        self.assertEqual((5, [EARLIER_COPY_NAME], earlier),
                         (result.returncode, self.copies(), contents_of(self.state_dir / EARLIER_COPY_NAME)),
                         both_streams(result))


class CopyCannotBeRemoved(unittest.TestCase):
    """In process: the Example's store, a directory named `leases.json.tmp` so the save fails, and
    `os.remove` failing for the copy's path alone, as a folder that allows adding but not removing would."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.state_dir = os.path.join(os.path.realpath(scratch.name), "state")
        os.makedirs(os.path.join(self.state_dir, SAVE_PARTIAL))
        self.store_path = os.path.join(self.state_dir, "leases.json")
        self.copy_path = os.path.join(self.state_dir, COPY_NAME)
        self.before = json.dumps({"schema": 1, "leases": [sound_lease(1, OWNER), without_device_id(5),
                                                           sound_lease(2)]}).encode("utf-8")
        with open(self.store_path, "wb") as f:
            f.write(self.before)

    def repair_apply(self):
        """`robolease-admin repair --apply` in process, now CLOCK; returns (exit status, standard error)."""
        real_remove = os.remove

        def remove(path, *args, **kwargs):
            if os.fspath(path) == self.copy_path:
                raise PermissionError(errno.EPERM, "fake", path)
            return real_remove(path, *args, **kwargs)
        err = io.StringIO()
        variables = {cli.STATE_VARIABLE: self.state_dir, cli.CLOCK_SEAM: str(CLOCK)}
        with mock.patch.dict(os.environ, variables), mock.patch.object(os, "remove", remove), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            status = admin.main([REPAIR, APPLY])
        return status, err.getvalue()

    def test_exits_5_naming_the_copy_as_left_behind_with_the_store_as_before__when_the_copy_cannot_be_removed(self):
        """a copy it could not remove is named, so the maintainer knows the file beside the store is not a repair that happened (D6 "If the copy cannot be removed, the line names the copy's path as left behind, exit 5")"""
        status, err = self.repair_apply()

        lines = [line for line in err.splitlines() if line.strip()]
        self.assertEqual((5, 1), (status, len(lines)), err)
        self.assertIn(self.copy_path, lines[0])
        self.assertIn(self.store_path, lines[0])
        self.assertRegex(lines[0], r"(?i)\bleft behind\b")
        self.assertEqual(self.before, contents_of(self.store_path))


# MARK: - robolease-035 U1 · D8: the newer-version line only for a schema above 1

NOT_A_STORE_PROBLEM = "not a version 1 lease store"
LEASE_SHAPE_PROBLEM = "holds a lease that is not the version 1 shape"
SCHEMA_WORD = re.compile(r"\bschema\b")
# R7's examples: a store whose `schema` is 0 or -3, and a lease whose `schema` is 0, each with and
# without `--apply`.
BELOW_ONE = (
    ("a store whose schema is 0", {"schema": 0, "leases": [sound_lease(1)]}),
    ("a store whose schema is -3", {"schema": -3, "leases": [sound_lease(1)]}),
    ("a lease whose schema is 0", {"schema": 1, "leases": [sound_lease(1), dict(sound_lease(2), schema=0)]}),
)
# R6's examples: a store whose `schema` is 2, a lease and a ticket whose `schema` is 2.
ABOVE_ONE = (
    ("a store whose schema is 2", {"schema": 2, "leases": [sound_lease(1)]}),
    ("a lease whose schema is 2", {"schema": 1, "leases": [sound_lease(1), dict(sound_lease(2), schema=2)]}),
    ("a ticket whose schema is 2", {"schema": 1, "leases": [sound_lease(1)],
                                    "waiters": [dict(ticket("t-1", OWNER), schema=2)]}),
)
# R8's examples: both a schema below 1 and one above it in one store, the one below found first.
BOTH_SIDES = (
    ("a lease at 0 ahead of a lease at 2",
     {"schema": 1, "leases": [dict(sound_lease(1), schema=0), dict(sound_lease(2), schema=2)]}),
    ("a lease at 0 and a ticket at 2",
     {"schema": 1, "leases": [dict(sound_lease(1), schema=0)], "waiters": [dict(ticket("t-1", OWNER), schema=2)]}),
    ("a store at 2 holding a lease at 0", {"schema": 2, "leases": [dict(sound_lease(1), schema=0)]}),
)
WITH_AND_WITHOUT_APPLY = ((), (APPLY,))


class SchemaBelowOne(RepairCase):
    """R7: a `schema` that is an integer below 1 is not one a newer version wrote."""

    def test_exits_5_leaving_the_store_and_making_no_copy__for_a_schema_below_1(self):
        """such a store is left alone, as U30's D12 leaves it: no copy, nothing set aside (D8 R7 "is also left alone with or without `--apply`, exit 5, no copy, nothing set aside") — green on arrival"""
        for label, document in BELOW_ONE:
            for args in WITH_AND_WITHOUT_APPLY:
                with self.subTest(label, args=args):
                    self.given_document(document)
                    snapshot = self.store_snapshot()

                    result = self.repair(*args)

                    self.assertLeftAlone(result, snapshot)

    def test_says_the_schema_is_not_one_it_reads_without_saying_newer__for_a_schema_below_1(self):
        """a line names the store and its `schema`, and no line says "newer" — no version of RoboLease writes a schema below 1, so "newer" sends the maintainer looking for an upgrade that does not exist (U1 Example "a line without 'newer'"; D8 R7 "its line says the `schema` is not one this version reads and does not hold the word 'newer'") (assumed Q6)"""
        for label, document in BELOW_ONE:
            for args in WITH_AND_WITHOUT_APPLY:
                with self.subTest(label, args=args):
                    self.given_document(document)

                    result = self.repair(*args)

                    text = both_streams(result)
                    self.assertEqual(5, result.returncode, text)
                    self.assertNotRegex(text, NEWER)
                    self.assertEqual(1, len([line for line in lines_with(text, str(self.store_path))
                                             if SCHEMA_WORD.search(line)]), text)


class SchemaAboveOne(RepairCase):
    """R6: a `schema` that is an integer above 1 is as at the base."""

    def test_exits_5_leaving_the_store_and_saying_a_newer_version_wrote_it__for_a_schema_above_1(self):
        """left alone, exit 5, no copy, and a line saying a newer version wrote it, naming the store (U1 Example "`\"schema\": 2` → as at the base"; D8 R6) — green on arrival"""
        for label, document in ABOVE_ONE:
            for args in WITH_AND_WITHOUT_APPLY:
                with self.subTest(label, args=args):
                    self.given_document(document)
                    snapshot = self.store_snapshot()

                    result = self.repair(*args)

                    self.assertLeftAlone(result, snapshot)
                    self.assertEqual(1, len(lines_with(both_streams(result), str(self.store_path), kind=NEWER)),
                                     both_streams(result))


class SchemaBothSides(RepairCase):
    """R8: a store with a `schema` below 1 and one above 1 gets R6's line."""

    def test_says_a_newer_version_wrote_it__for_a_schema_below_1_beside_one_above_1(self):
        """the newer-version line wins, whichever is found first: a store a newer version touched may need that version (D8 R8 "where a store has both, R6's line is printed") — green on arrival"""
        for label, document in BOTH_SIDES:
            for args in WITH_AND_WITHOUT_APPLY:
                with self.subTest(label, args=args):
                    self.given_document(document)
                    snapshot = self.store_snapshot()

                    result = self.repair(*args)

                    self.assertLeftAlone(result, snapshot)
                    self.assertEqual(1, len(lines_with(both_streams(result), str(self.store_path), kind=NEWER)),
                                     both_streams(result))


class OtherVerbsOnASchemaBelowOne(RepairCase):
    """D8: every other verb's exit-5 line for such a store is as at the base."""

    def test_says_not_a_version_1_lease_store_and_names_no_repair__for_status_on_a_store_whose_schema_is_0(self):
        """`status`'s line is the base's, and never says "newer" nor names `repair` (D8 "Every other verb's exit-5 line for these stores is as at the base"; base (c) "not a version 1 lease store") — green on arrival"""
        before = self.given_document({"schema": 0, "leases": [sound_lease(1)]})

        result = self.status()

        self.assertDoesNotNameRepair(result, self.store_path, before)
        self.assertEqual(1, len(lines_with(result.stderr, NOT_A_STORE_PROBLEM)), result.stderr)
        self.assertNotRegex(result.stderr, NEWER)

    def test_says_not_a_version_1_lease_store_and_names_no_repair__for_reap_on_a_store_whose_schema_is_minus_3(self):
        """the same through `robolease-admin`'s line (D8; base (c)) — green on arrival"""
        before = self.given_document({"schema": -3, "leases": [sound_lease(1)]})

        result = self.reap()

        self.assertDoesNotNameRepair(result, self.store_path, before)
        self.assertEqual(1, len(lines_with(result.stderr, NOT_A_STORE_PROBLEM)), result.stderr)

    def test_says_it_holds_a_lease_not_the_version_1_shape__for_status_on_a_lease_whose_schema_is_0(self):
        """an entry at 0 gives the base's entry line, with no `repair` (D8; base (c) "holds a … that is not the version 1 shape") — green on arrival"""
        before = self.given_document({"schema": 1, "leases": [sound_lease(1), dict(sound_lease(2), schema=0)]})

        result = self.status()

        self.assertDoesNotNameRepair(result, self.store_path, before)
        self.assertEqual(1, len(lines_with(result.stderr, LEASE_SHAPE_PROBLEM)), result.stderr)


# MARK: - robolease-035 U1 · D9: the whole-file and whole-list lines, pinned and not reworded

# Each list set aside whole, beside sound entries in the others.
WHOLE_LISTS = (
    ("leases", {"schema": 1, "leases": {"1": sound_lease(1)}, "waiters": [ticket("t-1", OWNER)]}),
    ("waiters", {"schema": 1, "leases": [sound_lease(1)], "waiters": None}),
    ("reservations", {"schema": 1, "leases": [sound_lease(1)], "reservations": 5}),
)


class WholeLines(RepairCase):
    """D9's pinned words. Green on arrival by design: they pin text the base already prints, and
    each owes its kill by an edit to `print_set_aside`."""

    def test_says_the_whole_file__for_repair_without_apply_on_a_file_that_is_not_json(self):
        """the dry run's line for a file set aside whole says `the whole file` (D9 "A test asserts `the whole file` on the line for a file set aside whole … on the dry run") — green on arrival"""
        self.given_bytes(self.store_path, NOT_JSON)

        result = self.repair()

        self.assertEqual(5, result.returncode, both_streams(result))
        self.assertEqual(1, len(lines_with(both_streams(result), "the whole file")), both_streams(result))

    def test_says_the_whole_file__for_repair_apply_on_a_file_that_is_not_json(self):
        """`--apply`'s line for it says `the whole file` (D9 "… and after `--apply`") — green on arrival"""
        self.given_bytes(self.store_path, NOT_JSON)

        result = self.repair(APPLY)

        self.assertEqual(0, result.returncode, both_streams(result))
        self.assertEqual(1, len(lines_with(both_streams(result), "the whole file")), both_streams(result))

    def test_says_list_the_whole_list__for_repair_without_apply_on_each_list_that_is_not_a_list(self):
        """the dry run's line says `<list>, the whole list` for `leases`, `waiters` and `reservations` (D9 "`<list>, the whole list` for each of the three lists, on the dry run") — green on arrival"""
        for name, document in WHOLE_LISTS:
            with self.subTest(name):
                self.given_document(document)

                result = self.repair()

                self.assertEqual(5, result.returncode, both_streams(result))
                self.assertEqual(1, len(lines_with(both_streams(result), "%s, the whole list" % name)),
                                 both_streams(result))

    def test_says_list_the_whole_list__for_repair_apply_on_each_list_that_is_not_a_list(self):
        """`--apply`'s line says `<list>, the whole list` for each of the three (D9 "… and after `--apply`") — green on arrival"""
        for name, document in WHOLE_LISTS:
            with self.subTest(name):
                self.forget_copies()
                self.given_document(document)

                result = self.repair(APPLY)

                self.assertEqual(0, result.returncode, both_streams(result))
                self.assertEqual(1, len(lines_with(both_streams(result), "%s, the whole list" % name)),
                                 both_streams(result))


if __name__ == "__main__":
    unittest.main()
