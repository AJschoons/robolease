"""A top-level key, and a ticket of a kind, this version does not know (robolease-030 U2; R10, R10a,
D11): a key beside `schema`, `leases`, `waiters` and `reservations` is written back with its value by
every verb that saves. A ticket whose `kind` is in the kind form and is none of the four device kinds
is read and kept: it holds back no request, it is dropped when unpolled for more than 30 seconds as
any ticket is, and `status` lists it with its kind text.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`, set
up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    CLOCK, OWNER, THIRD_OWNER, LeaseTestCase, contents_of, lease, lines_with, reservation, row, sim, ticket,
    time_limit, waiting_entry,
)

UNKNOWN_KIND = "tvos-simulator"
# A top-level key a newer version might write, with a value that is not flat.
NEW_KEY = "history"
NEW_VALUE = {"moved": [{"slot": 2, "at": CLOCK - 3600}], "by": "a newer version"}


def unknown_ticket(polled_at=CLOCK, **fields):
    """`session-ghi`'s ticket for one `tvos-simulator`, a kind this version does not know: `runtime`
    null, queued 100 seconds before CLOCK, ahead of any request this test makes, with a field
    `"tv": true`. `fields` replace or add as given."""
    entry = ticket("tv-ticket-1", THIRD_OWNER, runtime=None, kind=UNKNOWN_KIND, queued_at=CLOCK - 100,
                   polled_at=polled_at)
    entry["tv"] = True
    entry.update(fields)
    return entry


class SimPool(LeaseTestCase):
    """Slots 1 to 3 on iOS 27.2, listed and shut down; now is CLOCK; a listing that exits non-zero is
    retried with no wait."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(n, "Example Sim %d" % n) for n in (1, 2, 3)])
        self.given_devices(*(sim("Example Sim %d" % n, n) for n in (1, 2, 3)))


# MARK: - R10 · a top-level key this version does not know is written back by every verb that saves

class UnknownTopLevelKey(SimPool):
    """The store holds `session-ghi`'s live lease on slot 1, what the test adds, no tickets, the
    reservations the test gives, and `history`, a key this version does not know."""

    def given_store_with_new_key(self, *more, reservations=()):
        self.given_json(self.store_path, {
            "schema": 1, "leases": [lease(1, "Example Sim 1", 1, owner=THIRD_OWNER, clock=CLOCK)] + list(more),
            "waiters": [], "reservations": list(reservations), NEW_KEY: NEW_VALUE})

    @staticmethod
    def expired_on_slot_2():
        """`session-abc`'s lease on slot 2 whose 60-second time limit ran out a second ago: the reap
        that drops it makes the command save."""
        return lease(2, "Example Sim 2", 2, owner=OWNER, evidence=time_limit(60), renewed_at=CLOCK - 61, clock=CLOCK)

    def held_slots(self):
        return sorted(entry["slot"] for entry in self.stored_leases())

    def test_writes_history_back__for_acquire(self):
        """`acquire`'s grant keeps the key and its value — a newer version's bookkeeping lost on the next request (R10 "written back with its value by every verb that saves")"""
        self.given_store_with_new_key()

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2], self.held_slots())
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))

    def test_writes_history_back__for_release(self):
        """`release` keeps the key (R10)"""
        self.given_store_with_new_key(lease(2, "Example Sim 2", 2, owner=OWNER, clock=CLOCK))

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1], self.held_slots())
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))

    def test_writes_history_back__for_run(self):
        """`run`'s grant and give-back keep the key (R10)"""
        self.given_store_with_new_key()
        probe = self.given_probe()

        result = self.robolease_run("--", *probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("2", probe.device_variables()["ROBOLEASE_SLOTS"])
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))

    def test_writes_history_back__for_status_that_reaps(self):
        """`status`, saving after a reap, keeps the key (R10)"""
        self.given_store_with_new_key(self.expired_on_slot_2())

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1], self.held_slots())
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))

    def test_writes_history_back__for_admin_reap(self):
        """`robolease-admin reap` keeps the key (R10)"""
        self.given_store_with_new_key(self.expired_on_slot_2())

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1], self.held_slots())
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))

    def test_writes_history_back__for_admin_release_force(self):
        """`robolease-admin release --force` keeps the key (R10)"""
        self.given_store_with_new_key(lease(2, "Example Sim 2", 2, owner=OWNER, clock=CLOCK))

        result = self.force_release(2)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1], self.held_slots())
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))

    def test_writes_history_back__for_admin_reserve(self):
        """`robolease-admin reserve` keeps the key (R10)"""
        self.given_store_with_new_key()

        result = self.reserve(3)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([3], [one["slot"] for one in self.stored_reservations()])
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))

    def test_writes_history_back__for_admin_unreserve(self):
        """`robolease-admin unreserve` keeps the key (R10)"""
        self.given_store_with_new_key(reservations=[reservation(3)])

        result = self.unreserve("--slot", "3")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_reservations())
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))

    def test_writes_history_back__for_admin_converge_that_reaps(self):
        """`robolease-admin converge`, saving after a reap, keeps the key (R10)"""
        self.given_store_with_new_key(self.expired_on_slot_2())

        self.converge()

        self.assertEqual([1], self.held_slots())
        self.assertEqual(NEW_VALUE, self.stored().get(NEW_KEY))


# MARK: - R10a · a ticket of a kind this version does not know is read and kept (D11)

class UnknownKindTicket(SimPool):

    def test_lists_it_with_its_kind__in_status_json_waiting(self):
        """`status --json` lists the ticket under `waiting` with its kind text and the keys every entry has (R10a "`status` lists the ticket with its kind text"; D9 "No other key changes")"""
        queued = unknown_ticket()
        self.given_store(waiters=[queued])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([waiting_entry(queued)], status["waiting"])

    def test_names_its_owner_and_kind__in_a_status_text_waiting_line(self):
        """the text lists it too, with its owner and kind (R10a)"""
        self.given_store(waiters=[unknown_ticket()])

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, "waiting", THIRD_OWNER, UNKNOWN_KIND), result.stdout)

    def test_grants_slot_1__for_acquire_queued_behind_it_when_it_names_slot_1(self):
        """a ticket of a kind this version does not know holds back no request, even on the slot it names (D11 "It holds back no request")"""
        self.given_store(waiters=[unknown_ticket(slot=1)])

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result).get("slot"))

    def test_keeps_it_unchanged__after_acquire_saves_when_it_was_polled_30_seconds_ago(self):
        """at exactly 30 s unpolled it stays, every field kept, through a save (D11 "read and kept … dropped when unpolled for 30 seconds as any ticket is"; `broker.TICKET_KEPT_UNPOLLED_SECONDS`, "more than")"""
        queued = unknown_ticket(polled_at=CLOCK - 30)
        self.given_store(waiters=[queued])

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([queued], self.stored_tickets())

    def test_drops_it__for_status_when_it_was_polled_31_seconds_ago(self):
        """past 30 s unpolled it is dropped as any ticket is — no waiter of that kind is behind it (D11 "dropped when unpolled for 30 seconds as any ticket is")"""
        self.given_store(waiters=[unknown_ticket(polled_at=CLOCK - 31)])

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_tickets())

    def test_exits_5_and_leaves_the_store__when_a_tickets_kind_is_outside_the_kind_form(self):
        """a ticket's kind with an uppercase letter is malformed: exit 5 (D8 "A `kind` that is text outside it makes the entry malformed: exit 5")"""
        self.given_store(waiters=[unknown_ticket(kind="TVOS-simulator")])
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual("", result.stdout)


if __name__ == "__main__":
    unittest.main()
