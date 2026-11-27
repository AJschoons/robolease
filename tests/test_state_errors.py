"""Unreadable state (D14): a lease store, a listing cache or a spec that cannot be read or is
malformed is exit 5, with the file's path on standard error, no traceback, the file left as it was,
and nothing on standard output from `status --json`; and the spec's rows are validated (D4).

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import json
import os
import re
import unittest

from tests.fake_xcrun import simctl_listing
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, STARTED, THIRD_OWNER, LeaseTestCase, contents_of, device_id, lease, pid_evidence,
    row, sim,
)

NOT_JSON = b"this is not JSON\n"


def with_a_latin_1_byte(document):
    """`document` as JSON bytes with one more field whose value holds the Latin-1 byte 0xE9: JSON
    in every other respect, but not UTF-8."""
    return json.dumps(document)[:-1].encode("utf-8") + b', "note": "caf\xe9"}'


class StatePool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed as <1> and <2>; now = CLOCK; a listing that exits
    non-zero is retried with no wait (the seam)."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def assertRefusedWithNothingPrinted(self, result, path, before):
        """D14's error, and nothing on standard output."""
        self.assertUnreadableStateError(result, path, before)
        self.assertEqual("", result.stdout)


# MARK: - R38 · a store that cannot be read or is malformed is exit 5 (D14; ST2, ST3, ST4, ST9) — cause H

class UnreadableStore(StatePool):

    def test_exits_5_naming_the_store_and_leaves_it__when_it_is_not_json(self):
        """a store that is not JSON is exit 5 naming leases.json, kept byte for byte — reading it as empty would write `[]` over every live lease (ST2, D14)"""
        self.given_bytes(self.store_path, NOT_JSON)
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_it_is_not_utf_8(self):
        """a store holding a byte that is not UTF-8 is exit 5, not a traceback (ST9, D14; U3 "is not UTF-8")"""
        self.given_bytes(self.store_path, with_a_latin_1_byte({"schema": 1, "leases": []}))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_it_is_an_object_with_no_leases(self):
        """a JSON object of the wrong shape is exit 5, not an `AttributeError` traceback (ST3, D14)"""
        self.given_bytes(self.store_path, b'{"schema": 1}')
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_it_is_json_null(self):
        """JSON `null` is the wrong shape: exit 5 (ST9, D14)"""
        self.given_bytes(self.store_path, b"null")
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_it_is_a_json_number(self):
        """a JSON number is the wrong shape: exit 5 (ST9, D14)"""
        self.given_bytes(self.store_path, b"42")
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_it_is_a_json_array(self):
        """a store that is a bare array is the wrong shape: exit 5, not read as an empty store (ST2, D14; Formats store `{"schema": 1, "leases": [...]}`)"""
        self.given_bytes(self.store_path, b"[]")
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_its_schema_is_2(self):
        """a store of another schema is exit 5 — reading it as version 1 could drop fields a newer tool relies on (Formats "A `schema` other than 1, in … a store … is D14's error")"""
        self.given_json(self.store_path, {"schema": 2, "leases": []})
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_a_lease_has_no_device_id(self):
        """a lease missing a required field is exit 5 — filling in defaults would reap or keep it by accident (U3 "holds a lease missing a required field"; Dropped on purpose: the defensive defaults)"""
        held = lease(1, "Example Sim 1", 1, clock=CLOCK)
        del held["device_id"]
        self.given_json(self.store_path, {"schema": 1, "leases": [held]})
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_a_lease_has_schema_2(self):
        """a lease of another schema is exit 5 (Formats "A `schema` other than 1, in … a lease, is D14's error")"""
        held = lease(1, "Example Sim 1", 1, clock=CLOCK)
        held["schema"] = 2
        self.given_json(self.store_path, {"schema": 1, "leases": [held]})
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_it_cannot_be_opened(self):
        """a store that may not be opened is exit 5 naming it, not a `PermissionError` traceback (ST4 changed by D14)"""
        self.given_store(lease(1, "Example Sim 1", 1, clock=CLOCK))
        self.given_unopenable(self.store_path)
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_it_is_a_directory(self):
        """a directory where leases.json should be cannot be opened as the store: exit 5, left in place (ST4, D14; U3 "cannot be opened")"""
        self.store_path.mkdir(parents=True)
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__for_acquire_when_it_is_not_json(self):
        """acquire refuses a store that is not JSON with exit 5 and no lease — granting over it would erase the leases it holds (ST4 "any command that reaches the store"; D14)"""
        self.given_bytes(self.store_path, NOT_JSON)
        before = contents_of(self.store_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_shuts_nothing_down__for_release_when_it_is_not_json(self):
        """release refuses a store that is not JSON with exit 5 and no shutdown — its usual exit 0 would hide that nothing was released (ST4; D14 "one error")"""
        self.given_bytes(self.store_path, NOT_JSON)
        before = contents_of(self.store_path)

        result = self.release(OWNER)

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual([], self.shutdowns())


# MARK: - R38 · a store that parses but is outside its shape is exit 5 (D14)

class StoreOutsideItsShape(StatePool):
    """Stores that parse, or nearly, yet could crash a command with a traceback instead of exit 5."""

    def test_exits_5_naming_the_store_and_leaves_it__when_it_nests_deeper_than_the_parser_allows(self):
        """JSON nested 100,000 deep is not a store the tool can read: exit 5, not a RecursionError traceback (U3 "JSON of the wrong shape"; D14)"""
        self.given_bytes(self.store_path, b'{"schema": 1, "leases": ' + b"[" * 100000 + b"]" * 100000 + b"}")
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_a_lease_pid_is_too_large_for_a_pid(self):
        """a pid of 2**64 is no process id: exit 5, not an OverflowError from the liveness check (U3 "holds a lease … wrong shape"; D20)"""
        self.given_store(lease(1, "Example Sim 1", 1, evidence={"type": "pid", "pid": 2 ** 64, "started": STARTED},
                               clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_a_lease_pid_is_0(self):
        """pid evidence needs a pid of 1 or more; a stored 0 could never read as gone and would hold its slot for good (D20 "`n` ≥ 1")"""
        self.given_store(lease(1, "Example Sim 1", 1, evidence={"type": "pid", "pid": 0, "started": STARTED},
                               clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_state_directory__for_release_when_it_is_a_file(self):
        """a state directory path that holds a file cannot hold the store or its lock: exit 5 naming it, not a traceback. `release` with no spec reads no listing, so the store is the first file it opens (U3 "or cannot be opened"; D14)"""
        self.given_bytes(self.state_dir, NOT_JSON)
        before = contents_of(self.state_dir)

        result = self.robolease("release", "--owner", OWNER, "--spec", str(self.scratch / "no-spec.json"))

        self.assertRefusedWithNothingPrinted(result, self.state_dir, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_a_lease_time_limit_is_0_seconds(self):
        """a time limit is 1 second or more (D18 "an integer of 1 or more"); a stored 0 is the wrong shape: exit 5"""
        self.given_store(lease(1, "Example Sim 1", 1, evidence={"type": "ttl", "seconds": 0}, clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)


class DuplicateLeases(StatePool):
    """Formats "one per slot"; "Dropped on purpose" "AQ17: hand-edited stores, now D14's error".
    An owner may hold several leases: `tests/test_several_leases.py`."""

    def test_exits_5_naming_the_store_and_leaves_it__when_two_owners_hold_slot_1(self):
        """two held leases on one slot are exit 5 — status would show one and hide the other (Formats "one per slot"; AQ17; D14)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK),
                         lease(1, "Example Sim 1", 1, owner=THIRD_OWNER, clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_naming_the_store_and_leaves_it__when_slot_1_is_held_and_releasing_for_two_owners(self):
        """a releasing lease keeps its slot (D13 "the slot is not free"), so a held lease beside it on that slot is a second lease the tool never writes: exit 5 (Formats "one per slot"; D14)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK),
                         lease(1, "Example Sim 1", 1, owner=THIRD_OWNER, state="releasing",
                               releasing_at=CLOCK - 10, clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_shows_both_leases__when_one_owner_has_a_releasing_lease_and_a_held_one(self):
        """the pair `acquire` itself writes while its owner's earlier lease is still releasing (U2-H5, Q26) stays a store the tool can read. Guards against counting releasing leases toward "one per owner"."""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, state="releasing",
                               releasing_at=CLOCK - 10, clock=CLOCK),
                         lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([("releasing", OTHER_OWNER), ("leased", OTHER_OWNER)],
                         [(slot["state"], slot["owner"]) for slot in status["slots"]])

    def test_shows_both_leases__when_one_owner_has_two_releasing_leases(self):
        """releasing the held lease of U2-H5's pair while the first is still releasing leaves two releasing leases for one owner, a store the tool itself writes: still readable. Guards against counting releasing leases toward "one per owner"."""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, state="releasing",
                               releasing_at=CLOCK - 10, clock=CLOCK),
                         lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, state="releasing",
                               releasing_at=CLOCK - 10, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([("releasing", OTHER_OWNER), ("releasing", OTHER_OWNER)],
                         [(slot["state"], slot["owner"]) for slot in status["slots"]])


class StoredTextOutsideItsForm(StatePool):
    """A stored owner or start time is printed to other agents, so it must have the form the tool
    itself writes: the owner the command line's rule, the start time what `ps -o lstart=` prints."""

    def test_exits_5_naming_the_store_and_leaves_it__for_status_when_a_lease_owner_holds_a_space(self):
        """an owner of `a b` is one the command line refuses, so no command wrote it: exit 5 (D14; owner rule `[A-Za-z0-9._:-]`)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner="a b", clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_grants_nothing_and_leaves_the_store__for_acquire_when_a_lease_owner_holds_a_newline(self):
        """an owner holding a newline would forge a line in `status` text: exit 5 and no lease (D14; owner rule)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner="session\nslot 2  free", clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_and_shuts_nothing_down__for_release_when_a_lease_owner_is_empty(self):
        """an empty owner is under the rule's 1 character: exit 5, and nothing is released (D14; owner rule "1 to 128")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner="", clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.release(OWNER)

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual([], self.shutdowns())

    def test_shows_the_owner__for_status_when_a_lease_owner_is_128_allowed_characters(self):
        """128 characters is inside the rule. Guards against an exclusive upper bound."""
        long_owner = "a.b_c:d-" * 16
        self.given_store(lease(1, "Example Sim 1", 1, owner=long_owner, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(long_owner, status["slots"][0]["owner"])

    def test_exits_5_naming_the_store_and_leaves_it__for_status_when_a_start_time_holds_a_semicolon(self):
        """`ps -o lstart=` prints letters, digits, spaces and colons; a semicolon means no command wrote it: exit 5 (D14)"""
        self.given_store(lease(1, "Example Sim 1", 1, evidence=pid_evidence(os.getpid(), STARTED + "; rm"),
                               clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_grants_nothing_and_leaves_the_store__for_acquire_when_a_start_time_holds_a_newline(self):
        """a start time holding a newline is not what `ps -o lstart=` prints: exit 5 and no lease (D14)"""
        self.given_store(lease(1, "Example Sim 1", 1, evidence=pid_evidence(os.getpid(), STARTED + "\nx"),
                               clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.store_path, before)

    def test_exits_5_and_shuts_nothing_down__for_release_of_its_own_lease_when_its_start_time_holds_a_semicolon(self):
        """the caller's own lease with a start time outside the `ps` form is exit 5, and its device is not shut down (D14)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER,
                               evidence=pid_evidence(os.getpid(), STARTED + "; rm"), clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.release(OWNER)

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual([], self.shutdowns())


# MARK: - R38 · a listing cache that cannot be read or is malformed is exit 5 (D14; LS13, LS18, LS19) — cause H

class UnreadableCache(StatePool):

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_a_device_type_is_not_text(self):
        """a cached device whose `deviceTypeIdentifier` is a list is not a `simctl list -j` document: exit 5, not a TypeError on every later command (U3 "a cache in any of those conditions")"""
        listing = simctl_listing([sim("Example Sim 1", 1), sim("Example Sim 2", 2)])
        for entries in listing["devices"].values():
            for entry in entries:
                entry["deviceTypeIdentifier"] = [entry["deviceTypeIdentifier"]]
        self.given_json(self.cache_path, {"schema": 1, "fetched_at": CLOCK - 60, "listing": listing})
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_it_is_not_json(self):
        """a cache that is not JSON is exit 5 naming listing.json, kept byte for byte (LS18's not-JSON arm, changed by D14)"""
        self.given_bytes(self.cache_path, NOT_JSON)
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_it_is_not_utf_8(self):
        """a cache holding a byte that is not UTF-8 is exit 5, not a traceback (LS19 changed by D14)"""
        self.given_bytes(self.cache_path, with_a_latin_1_byte(
            {"schema": 1, "fetched_at": CLOCK - 60, "listing": simctl_listing([sim("Example Sim 1", 1)])}))
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_it_is_an_empty_object(self):
        """a cache of the wrong shape is exit 5 — fetching past `{}` and crashing on a non-empty one is the failure it prevents (LS13; D14)"""
        self.given_bytes(self.cache_path, b"{}")
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_it_is_a_json_array(self):
        """a cache that is a bare array is the wrong shape: exit 5 (LS18; Formats cache `{"schema": 1, "fetched_at": …, "listing": …}`; D14)"""
        self.given_bytes(self.cache_path, b"[]")
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_its_schema_is_2(self):
        """a cache of another schema is exit 5 (Formats "A `schema` other than 1, in … a cache … is D14's error")"""
        self.given_json(self.cache_path, {"schema": 2, "fetched_at": CLOCK - 60,
                                          "listing": simctl_listing([sim("Example Sim 1", 1)])})
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_its_listing_is_not_a_simctl_document(self):
        """a cache whose `listing` is an array, not a `simctl list -j` document, is malformed: exit 5 (D14 "malformed"; Formats cache)"""
        self.given_json(self.cache_path, {"schema": 1, "fetched_at": CLOCK - 60, "listing": []})
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_it_cannot_be_opened(self):
        """a cache that may not be opened is exit 5 naming it, not a traceback (LS19 "permission denied", changed by D14)"""
        self.given_cache([sim("Example Sim 1", 1)], fetched_at=CLOCK - 60)
        self.given_unopenable(self.cache_path)
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_when_it_is_a_directory(self):
        """a directory where listing.json should be is exit 5, left in place (LS19 "a directory", changed by D14)"""
        self.cache_path.mkdir(parents=True)
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_leaves_it__for_status_when_simctl_exits_non_zero_and_the_cache_is_not_json(self):
        """status falling back to a cache that is not JSON is exit 5 with nothing on stdout (U3 "`status --json` prints nothing on standard output"; LS18, D14)"""
        self.given_bytes(self.cache_path, NOT_JSON)
        self.fake.set_exit("list", 1)
        before = contents_of(self.cache_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.cache_path, before)

    def test_exits_5_naming_the_cache_and_shuts_nothing_down__for_release_when_the_cache_is_not_json(self):
        """release meeting a cache that is not JSON is exit 5, the caller's lease kept and nothing shut down — its usual exit 0 would hide that nothing was released (D14 "one error"; U3)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))
        self.given_bytes(self.cache_path, NOT_JSON)
        before = contents_of(self.cache_path)

        result = self.release(OWNER)

        self.assertUnreadableStateError(result, self.cache_path, before)
        self.assertEqual(([], device_id(1)), (self.shutdowns(), self.stored_lease_of(OWNER).get("device_id")))


# MARK: - R38 · a spec that cannot be read or is malformed is exit 5 (D14) — cause H

class UnreadableSpec(StatePool):

    def test_exits_5_naming_the_spec_and_leaves_it__when_it_is_not_json(self):
        """a spec that is not JSON is exit 5 naming it, kept byte for byte (D14)"""
        self.given_bytes(self.spec_path, NOT_JSON)
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_leaves_it__when_it_is_not_utf_8(self):
        """a spec holding a byte that is not UTF-8 is exit 5 (U3 "a spec in any of them")"""
        self.given_bytes(self.spec_path, with_a_latin_1_byte(
            {"schema": 1, "default_runtime": "iOS 27.2", "devices": [row(1, "Example Sim 1")]}))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_leaves_it__when_it_is_a_json_array(self):
        """a spec of the wrong shape is exit 5 (D14 "malformed")"""
        self.given_bytes(self.spec_path, b"[]")
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_leaves_it__when_it_has_no_devices(self):
        """a spec object with no `devices` is the wrong shape: exit 5 (D4 spec; D14)"""
        self.given_json(self.spec_path, {"schema": 1, "default_runtime": "iOS 27.2"})
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_leaves_it__when_its_schema_is_2(self):
        """a spec of another schema is exit 5 (Formats "A `schema` other than 1, in a spec … is D14's error")"""
        self.given_json(self.spec_path, {"schema": 2, "default_runtime": "iOS 27.2",
                                         "devices": [row(1, "Example Sim 1")]})
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_leaves_it__when_it_cannot_be_opened(self):
        """a spec that may not be opened is exit 5 naming it — not exit 4, which means no spec (D14; U1 Q8)"""
        self.given_unopenable(self.spec_path)
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_leaves_it__when_it_is_a_directory(self):
        """a directory at the spec path is exit 5 naming it, left in place (D14 "cannot be read")"""
        self.spec_path.unlink()
        self.spec_path.mkdir()
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_leaves_it__for_acquire_when_it_is_not_json(self):
        """acquire refuses a spec that is not JSON with exit 5 and no lease (D14)"""
        self.given_bytes(self.spec_path, NOT_JSON)
        before = contents_of(self.spec_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)


# MARK: - R39 · the spec is validated: exit 5 naming the file and the row (D4, D14)

def spec_with(*rows, **fields):
    """A version-1 spec document holding `rows`; `fields` replace or, set to None, remove top-level keys."""
    document = {"schema": 1, "default_runtime": "iOS 27.2", "devices": list(rows)}
    for key, value in fields.items():
        if value is None:
            document.pop(key)
        else:
            document[key] = value
    return document


def without(entry, key):
    """A copy of the spec row `entry` with `key` removed."""
    changed = dict(entry)
    del changed[key]
    return changed


def with_field(entry, key, value):
    """A copy of the spec row `entry` with `key` set to `value`."""
    changed = dict(entry)
    changed[key] = value
    return changed


class SpecValidation(StatePool):
    """Each spec holds a good row and one offending row, `Example Sim 7`. Beside a `true` slot the
    good row is slot 2, so that only the offending row can be read as slot 1."""

    def assertNamesTheRow(self, stderr, slot_text, name):
        """The message identifies the offending row by its slot as the file writes it, or by its
        name (assumed Q47)."""
        slot = re.compile(r"(?<![\w.-])%s(?![\w.])" % re.escape(slot_text), re.IGNORECASE)
        named = slot.search(stderr) is not None or (name is not None and name in stderr)
        self.assertTrue(named, "neither slot %s nor %r on stderr: %r" % (slot_text, name, stderr))

    def test_exits_5_naming_the_spec_and_slot_7__when_two_rows_share_slot_7(self):
        """a duplicate slot is exit 5 naming slot 7 — two rows on one slot would make a lease's slot mean two devices (D4 "`slot` … unique in the file"; U3; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), row(7, "Example Sim 7"),
                                                  row(7, "Example Sim 8")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_the_row__when_a_slot_is_0(self):
        """slot 0 is not a positive integer: exit 5 naming the row (D4 "`slot` is a positive integer"; U3 "zero"; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), row(0, "Example Sim 7")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "0", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_the_row__when_a_slot_is_negative(self):
        """slot -7 is exit 5 naming the row (D4; U3 "negative"; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), row(-7, "Example Sim 7")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "-7", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_the_row__when_a_slot_is_a_string(self):
        """slot "7", a string, is not an integer: exit 5 naming the row (D4; U3 "not an integer"; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), row("7", "Example Sim 7")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_the_row__when_a_slot_is_a_fraction(self):
        """slot 7.5 is not an integer: exit 5 naming the row (D4; U3 "not an integer"; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), row(7.5, "Example Sim 7")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7.5", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_the_row__when_a_slot_is_true(self):
        """JSON `true` is a boolean, not an integer, though Python counts it as 1: exit 5 naming the row (D4; U3 "not an integer"; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(2, "Example Sim 2"), row(True, "Example Sim 7")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "true", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_slot_7__when_a_row_has_no_kind(self):
        """a row with no `kind` is exit 5 naming slot 7 (D4 "`kind` is required on every row"; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), without(row(7, "Example Sim 7"), "kind")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_slot_7__when_a_rows_kind_is_ios_device(self):
        """`ios-device` is not built here: exit 5 naming slot 7 (Out of scope "Here an `ios-device` row is a validation error"; U3 "a `kind` other than `ios-simulator`"; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"),
                                                  with_field(row(7, "Example Sim 7"), "kind", "ios-device")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_slot_7__when_a_row_has_no_name(self):
        """a row with no `name` is exit 5 naming slot 7 (D4 membership needs name, model and runtime; U3; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), without(row(7, "Example Sim 7"), "name")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7", None)

    def test_exits_5_naming_the_spec_and_slot_7__when_a_row_has_no_model(self):
        """a row with no `model` is exit 5 naming slot 7 (D4; U3; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), without(row(7, "Example Sim 7"), "model")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7", "Example Sim 7")

    def test_exits_5_naming_the_spec_and_slot_7__when_a_row_has_no_runtime(self):
        """a row with no `runtime` is exit 5 naming slot 7 (D4; U3; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), without(row(7, "Example Sim 7"), "runtime")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7", "Example Sim 7")

    def test_exits_5_naming_the_spec__when_it_has_no_default_runtime(self):
        """a spec with no `default_runtime` is exit 5 naming it — a bare acquire would have no runtime to want (D4; U3 "no `default_runtime`")"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), default_runtime=None))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_slot_7__for_acquire_when_two_rows_share_slot_7(self):
        """acquire refuses a spec with a duplicate slot: exit 5 naming slot 7, no lease (D4; U3; assumed Q47)"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), row(7, "Example Sim 7"),
                                                  row(7, "Example Sim 8")))
        before = contents_of(self.spec_path)

        result = self.acquire(OWNER)

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertNamesTheRow(result.stderr, "7", "Example Sim 7")


# MARK: - a row's name is unique in the spec: two rows with one name are exit 5 naming the name and every slot

class SharedRowName(StatePool):
    """`Example Sim 1` and `Example Sim 2` are listed, as `<1>` and `<2>`."""

    def slots_carried(self, stderr, name, *slots):
        """The slots of `slots` that stand as a whole number on standard error once the spec's
        path and `name` are taken out of it — `Example Sim 1` holds a 1 of its own."""
        rest = stderr.replace(str(self.spec_path), " ").replace(name, " ")
        return [slot for slot in slots if re.search(r"(?<![\w.-])%d(?![\w.])" % slot, rest)]

    def assertRefusesNamingSlots(self, document, name, *slots):
        """`status --json` on `document` is exit 5 with nothing on standard output, the spec kept,
        and the path, `name` and each of `slots` on standard error. Returns the result."""
        self.given_json(self.spec_path, document)
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertIn(name, result.stderr)
        self.assertEqual(list(slots), self.slots_carried(result.stderr, name, *slots), result.stderr)
        return result

    def test_exits_5_naming_the_name_and_slots_1_and_2__when_two_rows_share_name_model_and_runtime(self):
        """two identical rows but for the slot are refused — the one device both match could be leased through neither"""
        self.assertRefusesNamingSlots(spec_with(row(1, "Example Sim 1"), row(2, "Example Sim 1")),
                                      "Example Sim 1", 1, 2)

    def test_exits_5_naming_the_name_and_slots_1_and_2__when_two_rows_share_a_name_on_different_models(self):
        """rows that differ only in model are refused too — `converge --apply` would make two devices of one name, or read as converged with row 2's never made"""
        self.assertRefusesNamingSlots(spec_with(row(1, "Example Sim 1"), row(2, "Example Sim 1", model="iPhone 17")),
                                      "Example Sim 1", 1, 2)

    def test_exits_5_naming_the_name_and_slots_1_and_2__when_two_rows_share_a_name_on_different_runtimes(self):
        """rows that differ only in runtime are refused too — names are compared whatever else the rows hold"""
        self.assertRefusesNamingSlots(spec_with(row(1, "Example Sim 1"), row(2, "Example Sim 1", runtime="iOS 26.2")),
                                      "Example Sim 1", 1, 2)

    def test_exits_5_naming_slots_1_4_and_9_and_not_slot_2s_name__when_three_rows_share_a_name(self):
        """every row carrying the name is named, and the row that does not is left out — the maintainer fixes all three at once"""
        result = self.assertRefusesNamingSlots(
            spec_with(row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(4, "Example Sim 1"), row(9, "Example Sim 1")),
            "Example Sim 1", 1, 4, 9)

        self.assertNotIn("Example Sim 2", result.stderr)

    def test_loads_both_slots__when_two_names_differ_only_in_case(self):
        """names are compared as exact strings, so `example sim 1` is another name — simctl keeps them apart too"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), row(2, "example sim 1")))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2], [entry["slot"] for entry in status["slots"]])

    def test_exits_5_naming_slot_7_and_not_the_name__when_two_rows_share_slot_7_and_a_name(self):
        """the slot check still comes first, with its own message — the existing rules keep their order"""
        self.given_json(self.spec_path, spec_with(row(1, "Example Sim 1"), row(7, "Example Sim 7"),
                                                  row(7, "Example Sim 7")))
        before = contents_of(self.spec_path)

        result = self.status("--json")

        self.assertRefusedWithNothingPrinted(result, self.spec_path, before)
        self.assertEqual(([7], False), (self.slots_carried(result.stderr, "Example Sim 7", 7),
                                        "Example Sim 7" in result.stderr), result.stderr)


if __name__ == "__main__":
    unittest.main()
