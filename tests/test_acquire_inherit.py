"""`robolease acquire --inherit` (D2; rows 1 to 10): before the request is decided, under the same
hold of the store's lock, every held lease whose evidence is pid evidence equal to the caller's own,
the same pid and the same start time, and whose owner is another, becomes the caller's: its `owner`
is rewritten and nothing else. `acquire` then goes on as for any owner. Time-limit evidence for the
caller inherits nothing. `--inherit` with no `--owner-pid`, or with `--owner-pid 0`, is exit 2 with
the store untouched. A rewrite is saved whatever `acquire` then answers.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Time is the clock seam, `CLOCK`. The caller's pid is this test's own
process, alive, whose start time the fake `ps` gives as `STARTED`; another live pid is this test's
parent, whose start time it gives as `RESTARTED`."""
import os
import unittest

from robolease import broker
from tests.lease_harness import (
    CLOCK, OWNER, RESTARTED, STARTED, THIRD_OWNER, LeaseTestCase, device_id, lease, pid_evidence, row, sim,
    ticket,
)

OLD_OWNER = "session-old"
OLD_ACQUIRED_AT = CLOCK - 3600
UNLISTED_RUNTIME = "iOS 99.9"


class OldSessionHoldsSlot2(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed; slot 1 shut down and free, slot 2 booted and held by
    `session-old` with the caller's pid evidence, acquired an hour before now."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))
        self.pid = self.given_live_owner(STARTED)
        self.other_pid = os.getppid()
        self.ps.set_start(self.other_pid, RESTARTED)
        self.old = lease(2, "Example Sim 2", 2, owner=OLD_OWNER, evidence=pid_evidence(self.pid, STARTED),
                         acquired_at=OLD_ACQUIRED_AT, clock=CLOCK)

    def inherit(self, *args):
        return self.acquire(OWNER, "--owner-pid", str(self.pid), "--inherit", *args)


# MARK: - D2 · the caller takes over the lease that carries its own pid evidence (rows 1, 2)

class Inherits(OldSessionHoldsSlot2):

    def setUp(self):
        super().setUp()
        self.given_store(self.old)

    def test_prints_slot_2_owned_by_the_caller_with_its_first_acquired_at__for_inherit(self):
        """the printed lease is slot 2's, now `session-abc`'s, `acquired_at` as stored — a new slot would be a cold device after `/clear` (D2; row 1)"""
        result = self.inherit()

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((2, device_id(2), OWNER, OLD_ACQUIRED_AT),
                         (printed.get("slot"), printed.get("device_id"), printed.get("owner"),
                          printed.get("acquired_at")))

    def test_stores_one_lease_slot_2_owned_by_the_caller_and_shuts_nothing_down__for_inherit(self):
        """the store holds that one lease and no shutdown is recorded — two leases would hold two devices for one session (D2; row 1)"""
        self.inherit()

        leases = self.stored_leases()
        self.assertEqual([(2, OWNER)], [(entry["slot"], entry["owner"]) for entry in leases])
        self.assertEqual([], self.shutdowns())

    def test_grants_slot_1_and_leaves_slot_2_with_session_old__without_inherit(self):
        """with no `--inherit` the same caller is granted free slot 1 and `session-old` keeps slot 2 — a plain `acquire` must never take another owner's lease (D2; row 2)"""
        result = self.acquire(OWNER, "--owner-pid", str(self.pid))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result).get("slot"))
        self.assertEqual([self.old], self.stored_leases_of(OLD_OWNER))


# MARK: - D2 · only a held lease with equal pid evidence is inherited (rows 3, 4, 5)

class InheritsNothingElse(OldSessionHoldsSlot2):

    def assertGrantedSlot1AndSlot2Untouched(self, result, untouched):
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result).get("slot"))
        self.assertEqual([untouched], [entry for entry in self.stored_leases() if entry["slot"] == 2])

    def test_grants_slot_1_and_leaves_slot_2__when_its_pid_evidence_names_another_live_pid(self):
        """slot 2's lease names another live pid, so it is not the caller's to take — that would take a device from a live session (D2; row 3)"""
        other = dict(self.old, evidence=pid_evidence(self.other_pid, RESTARTED))
        self.given_store(other)

        self.assertGrantedSlot1AndSlot2Untouched(self.inherit(), other)

    def test_grants_slot_1_and_leaves_slot_2__when_slot_2_has_time_limit_evidence(self):
        """a lease with time-limit evidence proves no process, so it is never inherited (D2; row 4)"""
        other = dict(self.old, evidence={"type": "ttl", "seconds": 43200})
        self.given_store(other)

        self.assertGrantedSlot1AndSlot2Untouched(self.inherit(), other)

    def test_grants_slot_1_and_leaves_slot_2__when_slot_2_is_releasing(self):
        """a releasing lease is on its way to a shutdown and is not held, so it is not inherited (D2 "every held lease"; row 5)"""
        other = dict(self.old, state="releasing", releasing_at=CLOCK - 5)
        self.given_store(other)

        self.assertGrantedSlot1AndSlot2Untouched(self.inherit(), other)


# MARK: - D2 · the inherit decides before anyone else is served (rows 6, 7, 8)

class InheritsBesideOthers(OldSessionHoldsSlot2):

    def test_prints_slot_2_and_leaves_slot_1s_lease__when_a_third_owner_holds_slot_1(self):
        """with slot 1 held by a live third owner the caller still gets slot 2, and slot 1's lease is as it was (D2; row 6)"""
        third = lease(1, "Example Sim 1", 1, owner=THIRD_OWNER, evidence=pid_evidence(self.other_pid, RESTARTED),
                      clock=CLOCK)
        self.given_store(third, self.old)

        result = self.inherit()

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((2, OWNER), (printed.get("slot"), printed.get("owner")))
        self.assertEqual([third], self.stored_leases_of(THIRD_OWNER))

    def test_prints_slot_2_and_leaves_slot_1_free_and_the_ticket_queued__when_a_ticket_is_ahead(self):
        """a queued request for the default runtime does not stop the inherit, which takes no free slot — the queue would otherwise refuse the session its own device (D2; row 7)"""
        waiting = ticket("4242-1a2b3c", "run-4242", queued_at=CLOCK - 5, polled_at=CLOCK)
        self.given_store(self.old, waiters=[waiting])

        result = self.inherit()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(2, self.printed_lease(result).get("slot"))
        self.assertEqual([2], [entry["slot"] for entry in self.stored_leases()])
        self.assertEqual([waiting], self.stored_tickets())

    def test_prints_slot_1_and_stores_both_leases_as_the_callers__when_session_old_holds_both(self):
        """`session-old` holding slots 1 and 2 on the caller's evidence: both become `session-abc`'s and `acquire` prints the lowest — a lease left behind stays with a session id no one uses (D2; row 8)"""
        first = lease(1, "Example Sim 1", 1, owner=OLD_OWNER, evidence=pid_evidence(self.pid, STARTED),
                      acquired_at=OLD_ACQUIRED_AT, clock=CLOCK)
        self.given_store(first, self.old)

        result = self.inherit()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result).get("slot"))
        self.assertEqual([(1, OWNER), (2, OWNER)],
                         sorted((entry["slot"], entry["owner"]) for entry in self.stored_leases()))


# MARK: - D2 · time-limit evidence inherits nothing; a rewrite is saved whatever acquire answers (rows 9, 9a)

class InheritEdges(OldSessionHoldsSlot2):

    def setUp(self):
        super().setUp()
        self.given_store(self.old)

    def test_grants_slot_1_on_a_time_limit_and_leaves_slot_2__when_ps_cannot_give_the_callers_start_time(self):
        """with no readable start time the caller has time-limit evidence and inherits nothing (D2 "when that is time-limit evidence, nothing is inherited"; row 9)"""
        self.ps.set_unreadable(self.pid)

        result = self.inherit()

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((1, "ttl"), (printed.get("slot"), printed.get("evidence", {}).get("type")))
        self.assertEqual([self.old], self.stored_leases_of(OLD_OWNER))

    def test_exits_3_and_stores_slot_2_as_the_callers__for_a_runtime_no_row_has(self):
        """`--runtime iOS 99.9` is refused, exit 3, yet slot 2's lease is saved as `session-abc`'s — the rewrite happened under the lock and is not undone (D2 "A rewrite is saved whatever `acquire` then answers"; row 9a)"""
        result = self.inherit("--runtime", UNLISTED_RUNTIME)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual([(2, OWNER)], [(entry["slot"], entry["owner"]) for entry in self.stored_leases()])


# MARK: - D2 · one process is one pid with one start time (row 3's cause)

class SameProcess(unittest.TestCase):
    """`broker.inherit` in this process: through the command, a lease whose pid lives with another
    start time is reaped as gone before any inherit, so the match is read here."""

    def test_inherits_nothing__when_the_pid_matches_but_the_start_time_differs(self):
        """pid evidence with the caller's pid and another start time is another process: nothing is rewritten — a reused pid would take a stranger's lease (D2 "the same pid and the same start time")"""
        stored = lease(2, "Example Sim 2", 2, owner=OLD_OWNER, evidence=pid_evidence(4242, RESTARTED), clock=CLOCK)
        leases = [dict(stored)]

        inherited = broker.inherit(leases, OWNER, pid_evidence(4242, STARTED))

        self.assertEqual(([], [stored]), (inherited, leases))

    def test_inherits_the_lease__when_pid_and_start_time_both_match(self):
        """the positive control for the case above: the same pid and start time rewrites the owner and nothing else (D2)"""
        stored = lease(2, "Example Sim 2", 2, owner=OLD_OWNER, evidence=pid_evidence(4242, STARTED), clock=CLOCK)
        leases = [dict(stored)]

        broker.inherit(leases, OWNER, pid_evidence(4242, STARTED))

        self.assertEqual([dict(stored, owner=OWNER)], leases)


# MARK: - D2 · --inherit needs a pid (row 10)

class InheritUsage(OldSessionHoldsSlot2):

    def setUp(self):
        super().setUp()
        self.given_store(self.old)

    def test_exits_2_printing_nothing_and_leaving_the_store__for_inherit_without_a_pid(self):
        """`--inherit` with no `--owner-pid`, or with `--owner-pid 0`, is a usage error that touches nothing — with no pid there is nothing to match (D2; row 10)"""
        for extra in ([], ["--owner-pid", "0"]):
            with self.subTest(extra=extra):
                before = self.store_snapshot()

                result = self.acquire(OWNER, *(extra + ["--inherit"]))

                self.assertEqual((2, ""), (result.returncode, result.stdout), result.stderr)
                self.assertEqual(before, self.store_snapshot())


if __name__ == "__main__":
    unittest.main()
