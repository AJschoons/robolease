"""`robolease-admin unreserve --slot N` (006-reserve's D4, D6): it removes slot N's reservation, exit 0,
and when there is none says so, exit 0, the store untouched. It reads no spec and no listing, reaps
nothing, makes no `xcrun` call and so touches no device; once it has run, the slot is free to
lease as it stands. Its line takes `--slot N` and nothing else.

Every command runs as `bin/robolease-admin` or `bin/robolease` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, LeaseTestCase, contents_of, lease, pid_evidence, reservation, row, sim,
    slot_entry,
)

AN_HOUR_AGO = CLOCK - 3600


class UnreservePool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` shut down and `<2>` booted, both listed; now = CLOCK; a
    listing that exits non-zero is retried with no wait."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))


# MARK: - R11 · `unreserve` removes slot N's reservation, exit 0, and touches no device (D4, D6)

class UnreserveAReservedSlot(UnreservePool):
    """Slot 2 reserved with note `demo run` an hour ago."""

    def setUp(self):
        super().setUp()
        self.given_store(reservations=[reservation(2, "demo run", AN_HOUR_AGO)])

    def test_removes_slot_2s_reservation_and_exits_0__for_unreserve_slot_2(self):
        """the claim is gone and the store's list is written empty (row 27 "exit 0; no reservation stored"; D4 "removes slot N's reservation, exit 0"; D2 "Every save writes it back, an empty list included")"""
        result = self.unreserve("--slot", "2")

        self.assertEqual((0, []), (result.returncode, self.stored_reservations()), result.stderr)

    def test_makes_no_xcrun_call__for_unreserve_slot_2(self):
        """no `simctl` call at all, so no shutdown or erase of the device the maintainer was using (row 27 "no shutdown or erase recorded"; D4 "makes no `xcrun` call"; D6 "Neither verb touches a device")"""
        result = self.unreserve("--slot", "2")

        self.assertEqual((0, []), (result.returncode, self.fake.calls()), result.stderr)

    def test_shows_slot_2_free_and_still_booted__in_status_json_after_unreserve(self):
        """once unreserved, the slot is `free` with its device as it was, booted (row 27 "`status --json` shows slot 2 `free`, `booted` true"; D6 "No boot, shutdown") — a When then the reading of it, as the row states it"""
        self.unreserve("--slot", "2")

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("free", True, None, None),
                         (slot_entry(status, 2)["state"], slot_entry(status, 2)["booted"],
                          slot_entry(status, 2)["note"], slot_entry(status, 2)["reserved_at"]))

    def test_grants_slot_2__to_an_acquire_after_unreserve(self):
        """the freed slot can be leased again at once (row 27 "an `acquire` after it is granted slot 2"; D4) — a When then the request it frees the slot for, as the row states it"""
        self.unreserve("--slot", "2")

        result = self.acquire(OWNER)

        self.assertEqual((0, 2), (result.returncode, self.printed_lease(result)["slot"]), result.stderr)


# MARK: - R11 · no reservation on the slot: exit 0, the store untouched (D4)

class UnreserveAnUnreservedSlot(UnreservePool):

    def test_exits_0_leaving_the_store_as_it_was__when_slot_2_has_no_reservation(self):
        """nothing to remove is not an error, and the store is not rewritten (row 28 "exit 0; the store unchanged"; D4 "when there is none says so, exit 0, the store untouched")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.unreserve("--slot", "2")

        self.assertEqual((0, before), (result.returncode, contents_of(self.store_path)), result.stderr)

    def test_exits_0_writing_no_store__when_there_is_no_store_file(self):
        """with no store there is nothing to remove and nothing is written (row 28 "· no store file … still no store file"; D4 "the store untouched")"""
        result = self.unreserve("--slot", "2")

        self.assertEqual((0, None), (result.returncode, contents_of(self.store_path)), result.stderr)


# MARK: - R11 · it reads no spec and no listing, and reaps nothing (D4)

class UnreserveWithoutThePool(UnreservePool):

    def test_removes_the_reservation_with_no_xcrun_call__with_no_spec_and_every_xcrun_call_failing(self):
        """`unreserve` works when the pool cannot be read: no spec, `simctl` broken (row 29 "exit 0; no reservation stored; no `list` call recorded"; D4 "It reads no spec and no listing … and makes no `xcrun` call")"""
        self.spec_path.unlink()
        for operation in ("list", "shutdown", "create", "delete", "runtime-list"):
            self.fake.set_exit(operation, 1)
        self.given_store(reservations=[reservation(2, "demo run", AN_HOUR_AGO)])

        result = self.unreserve("--slot", "2")

        self.assertEqual((0, [], []), (result.returncode, self.stored_reservations(), self.fake.calls()), result.stderr)

    def test_leaves_a_dead_owners_lease_stored__for_unreserve_slot_2(self):
        """`unreserve` reaps nothing — it has no listing to reap by, and taking a lease is not its job (row 30 "the dead lease still stored"; D4 "reaps nothing")"""
        dead = lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK)
        self.given_store(dead, reservations=[reservation(2, "demo run", AN_HOUR_AGO)])

        self.unreserve("--slot", "2")

        self.assertEqual([dead], self.stored_leases())


# MARK: - R12 · an `unreserve` line other than `--slot N` is exit 2, the reservation as it was (D4)

class UnreserveLines(UnreservePool):
    """Slot 2 reserved: a line that got as far as the store would remove it."""

    def setUp(self):
        super().setUp()
        self.given_store(reservations=[reservation(2, "demo run", AN_HOUR_AGO)])
        self.store_before = contents_of(self.store_path)

    def assertRefused(self, result):
        """Exit 2, the store byte for byte as it was."""
        self.assertEqual((2, self.store_before), (result.returncode, contents_of(self.store_path)), result.stderr)

    def test_exits_2_leaving_the_reservation__for_unreserve_without_slot(self):
        """`unreserve` with no `--slot` is refused — it never means every slot (row 31 "`unreserve` … exit 2 each; the reservation unchanged"; D4 "its line takes `--slot N`")"""
        self.assertRefused(self.unreserve())

    def test_exits_2_leaving_the_reservation__for_unreserve_slot_0(self):
        """slots start at 1 (row 31 "`unreserve --slot 0`"; D2 "`slot` an integer of 1 or more")"""
        self.assertRefused(self.unreserve("--slot", "0"))

    def test_exits_2_leaving_the_reservation__for_unreserve_with_an_extra_word(self):
        """a word `unreserve` does not take is refused (row 31 "`unreserve --slot 2 extra`"; D4 "and nothing else")"""
        self.assertRefused(self.unreserve("--slot", "2", "extra"))

    def test_exits_2_leaving_the_reservation__for_unreserve_spec(self):
        """`unreserve` reads no spec, so `--spec` is not on its line (row 31 "`unreserve --slot 2 --spec <path>`"; D4 "It reads no spec … its line takes `--slot N` and nothing else")"""
        self.assertRefused(self.unreserve("--slot", "2", "--spec", str(self.spec_path)))

    def test_exits_2_leaving_the_reservation__for_unreserve_listing(self):
        """`unreserve` reads no listing, so `--listing` is not on its line (row 31 "`… --listing <path>`"; D4 "It reads no spec and no listing")"""
        listing = self.given_listing_file([sim("Example Sim 1", 1), sim("Example Sim 2", 2)])

        self.assertRefused(self.unreserve("--slot", "2", "--listing", str(listing)))

    def test_exits_2_leaving_the_reservation__for_unreserve_note(self):
        """`--note` belongs to `reserve` only (row 31 "`… --note x`"; D4 "and nothing else")"""
        self.assertRefused(self.unreserve("--slot", "2", "--note", "x"))


if __name__ == "__main__":
    unittest.main()
