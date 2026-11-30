"""The owner asks again (robolease-019 D5; rows 21 and 23 to 27): a slot request for a slot its owner
holds renews that lease; a slot request never removes another lease; a bare request never renews,
moves or counts a lease on an on-request slot. Row 22, the device slot, is in
`tests/test_device_owner_again.py`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`. A held lease was acquired and last renewed
at CLOCK - 60 from `/work/app` under the default time limit, which each request asks for again
with `--cwd /work/app`, so a renewal changes `renewed_at` alone."""
import unittest

from tests.lease_harness import CLOCK, OWNER, LeaseTestCase, OnRequestPool, lease, on_request_row, row, sim

CWD = "/work/app"
LATER = CLOCK + 10


def mine(slot):
    return lease(slot, "Example Sim %d" % slot, slot, owner=OWNER, cwd=CWD, clock=CLOCK)


class OwnerPool(OnRequestPool, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_on_request_pool()

    def held_slots(self):
        return [entry["slot"] for entry in self.stored_leases_of(OWNER)]


# MARK: - Rows 21, 24 · a slot request is granted beside what the owner holds (D5, A1)

class GrantedBeside(OwnerPool):

    def test_holds_slots_1_and_12__for_acquire_slot_12_by_the_holder_of_slot_1(self):
        """slot 12 is granted and slot 1 kept — a slot request never removes another lease (D5; A1 (a); row 21)"""
        self.given_store(mine(1))

        result = self.acquire(OWNER, "--slot", "12", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((12, [1, 12]), (self.printed_lease(result)["slot"], self.held_slots()))

    def test_holds_slots_12_and_13__for_acquire_slot_13_by_the_holder_of_slot_12(self):
        """slot 13 is granted beside slot 12 (D5; A1 (a); row 24)"""
        self.given_store(mine(12))

        result = self.acquire(OWNER, "--slot", "13", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((13, [12, 13]), (self.printed_lease(result)["slot"], self.held_slots()))


# MARK: - Rows 23, 26 · asking for a held slot renews it (D5)

class Renews(OwnerPool):

    def test_prints_and_stores_slot_12s_lease_with_renewed_at_now__for_acquire_slot_12_by_its_holder(self):
        """the same grant with a later `renewed_at`, and no second lease (D5 "renews that lease"; row 23)"""
        self.given_store(mine(12))
        renewed = dict(mine(12), renewed_at=CLOCK)

        result = self.acquire(OWNER, "--slot", "12", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((renewed, [renewed]), (self.printed_lease(result), self.stored_leases()))

    def test_renews_slot_1_both_times__for_acquire_slot_1_then_a_bare_acquire_by_its_holder(self):
        """a bare-taken lease is renewed by `--slot 1`, and that lease by a bare `acquire` again: one lease throughout (D5; row 26)"""
        self.given_store(mine(1))

        by_slot = self.acquire(OWNER, "--slot", "1", "--cwd", CWD)
        bare = self.acquire(OWNER, "--cwd", CWD, env=self.env_at(LATER))

        self.assertEqual((0, 0), (by_slot.returncode, bare.returncode), by_slot.stderr + bare.stderr)
        self.assertEqual(((1, CLOCK), (1, LATER)),
                         ((self.printed_lease(by_slot)["slot"], self.printed_lease(by_slot)["renewed_at"]),
                          (self.printed_lease(bare)["slot"], self.printed_lease(bare)["renewed_at"])))
        self.assertEqual([dict(mine(1), renewed_at=LATER)], self.stored_leases())


# MARK: - Rows 25, 27 · a bare request does not see an on-request lease (D5)

class BareIgnoresOnRequestLeases(OwnerPool):

    def test_grants_slot_1_and_leaves_slot_12_unrenewed__for_a_bare_acquire_by_the_holder_of_slot_12(self):
        """renewing slot 12 would print it to a bare request; a new ordinary lease is made instead (D5 "A bare request never renews … a lease on an on-request slot"; row 25)"""
        self.given_store(mine(12))

        result = self.acquire(OWNER, "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, [1, 12]), (self.printed_lease(result)["slot"], self.held_slots()))
        self.assertEqual(mine(12), self.stored_leases_of(OWNER)[1])

    def test_moves_slot_1_to_slot_3_and_keeps_slot_12__for_runtime_ios_26_5_by_the_holder_of_1_and_12(self):
        """the move for another runtime removes the ordinary lease only (D5 "removes only a lease on an ordinary slot"; row 27)"""
        self.given_spec(list(self.POOL_ROWS) + [row(3, "Example Sim 3", runtime="iOS 26.5")])
        self.given_devices(*[sim(entry["name"], entry["slot"]) for entry in self.POOL_ROWS],
                           sim("Example Sim 3", 3, runtime="iOS 26.5"))
        self.given_store(mine(1), mine(12))

        result = self.acquire(OWNER, "--runtime", "iOS 26.5", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((3, [3, 12]), (self.printed_lease(result)["slot"], self.held_slots()))

    def test_moves_slot_2_to_slot_3_and_keeps_slot_1__when_the_on_request_slot_is_the_owners_lowest(self):
        """held-out: with on-request slot 1 the owner's lowest lease, the move still removes the ordinary one (D5 "removes only a lease on an ordinary slot")"""
        self.given_spec([on_request_row(1, "Example Sim 1"), row(2, "Example Sim 2"),
                         row(3, "Example Sim 3", runtime="iOS 26.5")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3, runtime="iOS 26.5"))
        self.given_store(mine(1), mine(2))

        result = self.acquire(OWNER, "--runtime", "iOS 26.5", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((3, [1, 3]), (self.printed_lease(result)["slot"], self.held_slots()))


if __name__ == "__main__":
    unittest.main()
