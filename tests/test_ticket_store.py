"""The queue in the store (D17, D21): `waiters` is an optional key of the version-1 store. Absent, it
reads as empty; every save writes it and keeps every ticket, whichever verb saves; a ticket
outside its shape, or two with one `ticket` value, is 001's D14 error: exit 5, the store's path on
standard error, the file byte for byte as it was.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. A ticket the test writes has no waiter behind it."""
import unittest

from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, THIRD_OWNER, LeaseTestCase, contents_of, lease, now, row, sim, ticket,
    time_limit, waiting_entry,
)


def broken(**changes):
    """A live ticket for one iOS 27.2 device with `changes` applied; a change to None removes that
    field."""
    entry = ticket("4242-1a2b3c", "run-4242")
    for field, value in changes.items():
        if value is None:
            entry.pop(field)
        else:
            entry[field] = value
    return entry


class TicketPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed and free; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def assertRefusedForQueue(self, waiters):
        """`acquire` against a store whose `waiters` is `waiters` is D14's error, the store kept."""
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.given_json(self.store_path, {"schema": 1, "leases": [], "waiters": waiters})
        before = contents_of(self.store_path)

        result = self.acquire(OWNER)

        self.assertUnreadableStateError(result, self.store_path, before)


# MARK: - R9 · a queue outside its shape is exit 5, the store as it was (D17, D21)

class UnreadableQueue(TicketPool):

    def test_exits_5_leaving_the_store__when_waiters_is_an_object(self):
        """`waiters` must be a list (U2 "A store whose `waiters` is not a list ... exit 5, the store's bytes unchanged")"""
        self.assertRefusedForQueue({})

    def test_exits_5_leaving_the_store__when_waiters_is_null(self):
        """null is not a list, and not absent: only a missing key reads as empty (U2 "whose `waiters` is not a list"; D17 "absent reads as empty")"""
        self.assertRefusedForQueue(None)

    def test_exits_5_leaving_the_store__when_a_ticket_is_a_string(self):
        """a ticket is an object (Formats)"""
        self.assertRefusedForQueue(["4242-1a2b3c"])

    def test_exits_5_leaving_the_store__when_a_ticket_has_no_polled_at(self):
        """a ticket missing a field cannot be aged and would never leave the queue (U2 "holds a ticket missing a field")"""
        self.assertRefusedForQueue([broken(polled_at=None)])

    def test_exits_5_leaving_the_store__when_a_ticket_has_no_owner(self):
        """a ticket with no owner cannot be shown (U2 "holds a ticket missing a field"; D20)"""
        self.assertRefusedForQueue([broken(owner=None)])

    def test_exits_5_leaving_the_store__when_a_ticket_has_schema_2(self):
        """a schema other than 1 is D14's error, as for a lease (001's Formats "A `schema` other than 1 ... is D14's error"; Formats ticket `"schema": 1`)"""
        self.assertRefusedForQueue([broken(schema=2)])

    def test_exits_5_leaving_the_store__when_a_ticket_value_is_empty(self):
        """`ticket` is 1 to 64 characters (Formats)"""
        self.assertRefusedForQueue([broken(ticket="")])

    def test_exits_5_leaving_the_store__when_a_ticket_value_is_65_characters(self):
        """65 is one past the form's 64 (Formats "`ticket` is 1 to 64 characters")"""
        self.assertRefusedForQueue([broken(ticket="a" * 65)])

    def test_exits_5_leaving_the_store__when_a_ticket_value_holds_an_underscore(self):
        """`_` is outside `[A-Za-z0-9-]` (Formats; U2 "outside its form")"""
        self.assertRefusedForQueue([broken(ticket="4242_1a2b3c")])

    def test_exits_5_leaving_the_store__when_a_ticket_owner_holds_a_space(self):
        """the owner is held to `broker.OWNER_FORM` and printed to other callers (Formats "`owner` is held to `broker.OWNER_FORM`")"""
        self.assertRefusedForQueue([broken(owner="run 4242")])

    def test_exits_5_leaving_the_store__when_a_ticket_wants_0_devices(self):
        """0 is one below the least a ticket can want (Formats "`devices` is a whole number of 1 or more")"""
        self.assertRefusedForQueue([broken(devices=0)])

    def test_exits_5_leaving_the_store__when_a_tickets_devices_is_text(self):
        """`"2"` is not a whole number (Formats; U2 "a field of the wrong type")"""
        self.assertRefusedForQueue([broken(devices="2")])

    def test_exits_5_leaving_the_store__when_a_tickets_devices_is_true(self):
        """JSON `true` is not a number, though Python reads it as 1 (Formats "a whole number")"""
        self.assertRefusedForQueue([broken(devices=True)])

    def test_exits_5_leaving_the_store__when_a_ticket_runtime_holds_a_semicolon(self):
        """a stored runtime is held to D21's form (D21 "a stored ticket's `runtime` is held to the same form")"""
        self.assertRefusedForQueue([broken(runtime="x;y")])

    def test_exits_5_leaving_the_store__when_a_ticket_runtime_is_65_characters(self):
        """65 is one past D21's 64 (D21 "1 to 64 characters")"""
        self.assertRefusedForQueue([broken(runtime="A" * 65)])

    def test_exits_5_leaving_the_store__when_a_ticket_was_queued_at_minus_1(self):
        """times are whole numbers of 0 or more (Formats "`queued_at` and `polled_at` are whole numbers of 0 or more")"""
        self.assertRefusedForQueue([broken(queued_at=-1)])

    def test_exits_5_leaving_the_store__when_a_ticket_was_polled_at_a_fraction(self):
        """a fractional time is not a whole number (Formats)"""
        self.assertRefusedForQueue([broken(polled_at=CLOCK + 0.5)])

    def test_exits_5_leaving_the_store__when_two_tickets_share_one_ticket_value(self):
        """the ticket is the tie-break and the waiter's handle; two with one value cannot be told apart (D17 "two with one `ticket` value, is 001's D14 error")"""
        self.assertRefusedForQueue([ticket("4242-1a2b3c", "run-4242"), ticket("4242-1a2b3c", "session-ghi")])


class QueueAtTheFormsEdges(TicketPool):

    def test_lists_the_ticket__for_status_json_when_its_ticket_and_runtime_are_64_characters_and_it_was_queued_at_0(self):
        """the form's longest values and its least time are inside it (Formats "1 to 64 characters", "0 or more"; D21)"""
        edge = ticket("a" * 64, "waiter-a", runtime="A" * 64, queued_at=0, polled_at=CLOCK)
        self.given_store(waiters=[edge])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([waiting_entry(edge)], status.get("waiting"))


# MARK: - R9 · a store with no waiters key reads as before, and every save writes the queue (D17)

class StoreWithoutWaiters(TicketPool):

    def test_grants_slot_1__for_acquire_on_a_store_with_no_waiters_key(self):
        """a store with no `waiters` key still reads (D17 "absent reads as empty"; U2 "A store with no `waiters` key reads as before")"""
        self.given_store(lease(2, "Example Sim 2", 2, clock=CLOCK))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])

    def test_writes_an_empty_waiters_list__when_acquire_saves_a_store_that_had_no_waiters_key(self):
        """every save writes the key, `[]` for an empty queue (D17 "every save writes it, `[]` when the queue is empty")"""
        self.given_store(lease(2, "Example Sim 2", 2, clock=CLOCK))

        result = self.acquire(OWNER)

        self.assertEqual((0, []), (result.returncode, self.stored_waiters()), result.stderr)


class QueueSurvivesSaves(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2 and slot 3 on iOS 26.5, listed; session-ghi holds slot 3; a live
    ticket wants iOS 26.5, so it blocks nothing on 27.2; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3", runtime="iOS 26.5")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3, runtime="iOS 26.5"))
        self.third = lease(3, "Example Sim 3", 3, owner=THIRD_OWNER, runtime="iOS 26.5", clock=CLOCK)
        self.queued = ticket("4242-1a2b3c", "run-4242", runtime="iOS 26.5", queued_at=CLOCK - 5, polled_at=CLOCK)

    def test_keeps_the_ticket__when_acquire_saves_a_grant(self):
        """a verb that knows nothing of the ticket must not drop it when it saves (hotspot "`waiters` must survive every verb's save"; D17 "every save writes it")"""
        self.given_store(self.third, waiters=[self.queued])

        result = self.acquire(OWNER)

        self.assertEqual((0, [self.queued]), (result.returncode, self.stored_waiters()), result.stderr)

    def test_keeps_the_ticket__when_release_saves(self):
        """`release` saves twice — marking and removing — and keeps the queue both times (hotspot "`waiters` must survive every verb's save")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), self.third, waiters=[self.queued])

        result = self.release(OWNER)

        self.assertEqual((0, [self.queued]), (result.returncode, self.stored_waiters()), result.stderr)

    def test_keeps_the_ticket__when_status_saves_a_reap(self):
        """`status` saves only when it reaps; the queue survives that save (hotspot "the ones that know nothing of waiting included")"""
        expired = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=time_limit(60), renewed_at=CLOCK - 61,
                        acquired_at=CLOCK - 61)
        self.given_store(expired, self.third, waiters=[self.queued])

        result = self.status("--json")

        self.assertEqual((0, [self.queued]), (result.returncode, self.stored_waiters()), result.stderr)

    def test_keeps_the_ticket__when_a_run_saves_its_grant_and_its_give_back(self):
        """a run saves on its grant and on its give-back (hotspot "`waiters` must survive every verb's save")"""
        self.given_store(self.third, waiters=[self.queued])

        result = self.robolease_run("--", "sh", "-c", "exit 0")

        self.assertEqual((0, [self.queued]), (result.returncode, self.stored_waiters()), result.stderr)


class QueueSurvivesRenewal(LeaseTestCase):
    """Slot 1 on iOS 27.2 and slot 3 on iOS 26.5, listed; session-ghi holds slot 3; a live ticket,
    polled now, wants iOS 26.5; the real clock, so a run's renewal shows."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(3, "Example Sim 3", runtime="iOS 26.5")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 3", 3, runtime="iOS 26.5"))
        moment = now()
        self.queued = ticket("4242-1a2b3c", "run-4242", runtime="iOS 26.5", queued_at=moment, polled_at=moment)
        self.given_store(lease(3, "Example Sim 3", 3, owner=THIRD_OWNER, runtime="iOS 26.5"), waiters=[self.queued])

    def test_keeps_the_ticket__when_a_run_on_a_3_second_limit_saves_a_renewal(self):
        """a renewal is a save that knows nothing of waiting (hotspot "`waiters` must survive every verb's save"; D9)"""
        probe = self.given_probe()
        process = self.start_robolease_run("--ttl", "3", "--", *probe.command("--wait"))
        self.wait_until_started(probe)

        self.wait_until(lambda: any(entry["renewed_at"] > entry["acquired_at"] for entry in self.stored_run_leases()),
                        "the run's lease to be renewed")

        self.assertEqual([self.queued], self.stored_waiters())
        probe.let_go()
        self.assertEqual(0, self.wait_for_exit(process))


if __name__ == "__main__":
    unittest.main()
