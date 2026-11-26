"""Several held leases per owner (D2, D3, D4): the store accepts them while one lease per slot
stays; an owner's `acquire` acts on its lowest-slot lease that matches; `release` gives back every
lease the owner holds, one shutdown at a time in slot order, or the one `--slot` names.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Time is the clock seam, `CLOCK`, unless a class says otherwise."""
import unittest

from tests.lease_harness import (
    CLOCK, DEFAULT_TIME_LIMIT, OTHER_OWNER, OWNER, LeaseTestCase, device_id, lease, row, sim,
    slot_entry,
)

OLDER_RUNTIME = "iOS 26.4"


class SeveralLeasesPool(LeaseTestCase):
    """Slots 1 to 4 on iOS 27.2, all listed and shut down; now = CLOCK. `session-abc` holds slots
    2 and 1, stored in that order so store order and slot order differ; `session-def` holds slot
    3; slot 4 is free."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(n, "Example Sim %d" % n) for n in (1, 2, 3, 4)])
        self.given_devices(*[sim("Example Sim %d" % n, n) for n in (1, 2, 3, 4)])
        self.mine_1 = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        self.mine_2 = lease(2, "Example Sim 2", 2, owner=OWNER, clock=CLOCK)
        self.theirs = lease(3, "Example Sim 3", 3, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.mine_2, self.mine_1, self.theirs)


# MARK: - R3 · a store with two held leases for one owner is read by every verb (D2)

class TwoHeldLeasesRead(SeveralLeasesPool):

    def test_shows_slots_1_and_2_leased_to_the_owner__for_status_json(self):
        """`status --json` reads the store and shows both of the owner's slots — a run's own store would otherwise lock every command out (D2 "The store accepts them")"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([("leased", OWNER), ("leased", OWNER), ("leased", OTHER_OWNER), ("free", None)],
                         [(entry["state"], entry["owner"]) for entry in status["slots"]])

    def test_exits_0_and_gives_back_slot_4__for_a_run_beside_them(self):
        """a run reads the store, takes the free slot 4 and gives it back (D2 "read without error by every verb")"""
        result = self.robolease_run("--", "sh", "-c", "exit 0")

        self.assertEqual((0, [device_id(4)]), (result.returncode, self.shutdowns()), result.stderr)

    def test_exits_5_naming_the_store__when_one_owner_holds_slot_1_twice(self):
        """two leases on one slot stay D14's error when one owner holds both (D2 "one lease per slot stays"; U1 "A store with two leases on one slot is still exit 5")"""
        self.given_store(self.mine_1, lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))
        before = self.store_snapshot()

        result = self.status("--json")

        self.assertEqual((5, ""), (result.returncode, result.stdout), result.stderr)
        self.assertIn(str(self.store_path), result.stderr)
        self.assertEqual(before, self.store_snapshot())


# MARK: - R3 · a bare acquire by an owner holding several renews the lowest slot's (D3; 001's D7)

class AcquireByAnOwnerHoldingSeveral(SeveralLeasesPool):

    def test_prints_the_slot_1_lease__for_a_bare_acquire(self):
        """a bare `acquire` returns the owner's lowest-slot lease, slot 1, though slot 2's is first in the store (D3 "the lowest slot whose runtime matches"; Landmines `held_lease` "first match in store order")"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])

    def test_renews_slot_1_and_leaves_slot_2_as_it_was__for_a_bare_acquire(self):
        """slot 1's lease takes now and this call's evidence and folder; slot 2's is untouched and nothing new is granted (D3; 001's D7 "renewed_at becomes now, and evidence and cwd take this call's values")"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        renewed = dict(self.mine_1, renewed_at=CLOCK, evidence=DEFAULT_TIME_LIMIT, cwd=str(self.work))
        self.assertEqual([renewed, self.mine_2], self.stored_leases_of(OWNER))


class AcquireAcrossRuntimes(LeaseTestCase):
    """Slot 1 on iOS 27.2, slots 2 and 3 on iOS 26.4, all listed; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2", runtime=OLDER_RUNTIME),
                         row(3, "Example Sim 3", runtime=OLDER_RUNTIME)])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, runtime=OLDER_RUNTIME),
                           sim("Example Sim 3", 3, runtime=OLDER_RUNTIME))

    def test_renews_slot_2_only__for_runtime_26_when_the_owner_holds_slots_1_and_2(self):
        """`--runtime 26.4` acts on the owner's lowest slot whose runtime matches, slot 2, and grants nothing new (D3 "the lowest slot whose runtime matches the request")"""
        mine_1 = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        mine_2 = lease(2, "Example Sim 2", 2, owner=OWNER, runtime=OLDER_RUNTIME, clock=CLOCK)
        self.given_store(mine_1, mine_2)

        result = self.acquire(OWNER, "--runtime", "26.4")

        self.assertEqual(0, result.returncode, result.stderr)
        renewed = dict(mine_2, renewed_at=CLOCK, evidence=DEFAULT_TIME_LIMIT, cwd=str(self.work))
        self.assertEqual([mine_1, renewed], self.stored_leases_of(OWNER))

    def test_grants_slot_1_in_place_of_slot_2_keeping_slot_3__for_runtime_27_when_the_owner_holds_slots_2_and_3(self):
        """with no held lease on iOS 27.2, the grant of slot 1 replaces the owner's lowest-slot lease, slot 2; slot 3 stays (D3 "the move in 001's D8 replaces the owner's lowest-slot held lease")"""
        mine_2 = lease(2, "Example Sim 2", 2, owner=OWNER, runtime=OLDER_RUNTIME, clock=CLOCK)
        mine_3 = lease(3, "Example Sim 3", 3, owner=OWNER, runtime=OLDER_RUNTIME, clock=CLOCK)
        self.given_store(mine_2, mine_3)

        result = self.acquire(OWNER, "--runtime", "27.2")

        self.assertEqual(0, result.returncode, result.stderr)
        leases = self.stored_leases_of(OWNER)
        self.assertEqual(([1, 3], mine_3), ([entry["slot"] for entry in leases], leases[-1]))

    def test_shuts_nothing_down__when_the_move_replaces_slot_2(self):
        """the replaced lease's device is not shut down (001's D8 "its device is not shut down"; D3)"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OWNER, runtime=OLDER_RUNTIME, clock=CLOCK),
                         lease(3, "Example Sim 3", 3, owner=OWNER, runtime=OLDER_RUNTIME, clock=CLOCK))

        result = self.acquire(OWNER, "--runtime", "27.2")

        self.assertEqual((0, []), (result.returncode, self.shutdowns()), result.stderr)


# MARK: - R3 · release gives back every lease the owner holds, one shutdown at a time in slot order (D4)

class ReleaseOfSeveral(SeveralLeasesPool):

    def test_removes_both_of_the_owners_leases_and_keeps_the_others__for_a_bare_release(self):
        """a bare `release` removes slots 1 and 2 and leaves `session-def`'s slot 3 (D4 "gives back every lease the owner holds")"""
        result = self.release(OWNER)

        self.assertEqual((0, [self.theirs]), (result.returncode, self.stored_leases()), result.stderr)

    def test_shuts_down_device_1_then_device_2__for_a_bare_release(self):
        """one shutdown per device, in slot order though the store holds slot 2 first (D4 "shut down one at a time outside the lock in slot order"; U1 "one `shutdown` per device, in slot order")"""
        result = self.release(OWNER)

        self.assertEqual((0, [device_id(1), device_id(2)]), (result.returncode, self.shutdowns()), result.stderr)

    def test_removes_and_shuts_down_slot_2_only__for_slot_2(self):
        """`release --slot 2` gives back that one lease (D4 "`--slot <n>` gives back that one")"""
        result = self.release(OWNER, "--slot", "2")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.mine_1, self.theirs], [device_id(2)]), (self.stored_leases(), self.shutdowns()))

    def test_removes_both_and_shuts_nothing_down__for_no_shutdown(self):
        """`--no-shutdown` removes every lease of the owner and stops no device (D4; 001's D13 "otherwise unchanged")"""
        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual((0, [self.theirs], []), (result.returncode, self.stored_leases(), self.shutdowns()),
                         result.stderr)

    def test_shows_slots_1_and_2_releasing__while_the_first_shutdown_is_still_running(self):
        """both leases are marked in one locked step before any shutdown, so neither slot can be granted while the first device stops (D4 "all marked `releasing` in one locked step"; U1 "`status` shows both slots `releasing`")"""
        self.fake.block("shutdown")
        self.addCleanup(self.fake.release_block, "shutdown")
        process = self.start_release(OWNER)
        self.assertTrue(self.fake.wait_until_blocked("shutdown", 30))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["releasing", "releasing"], [slot_entry(status, n)["state"] for n in (1, 2)])
        self.fake.release_block("shutdown")
        self.wait_for_exit(process)


class ReleaseOfSeveralOnTheRealClock(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed; the real clock, so a later step stamps a later time. Each
    shutdown takes 1.5 seconds."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER), lease(2, "Example Sim 2", 2, owner=OWNER))
        self.fake.set_delay("shutdown", 1.5)

    def leases_by_slot(self):
        return {entry["slot"]: entry for entry in self.stored_leases()}

    def wait_until_marked(self):
        """The store as first read with both leases `releasing`, by slot."""
        seen = []
        self.wait_until(lambda: seen.append(self.leases_by_slot()) or
                        [entry["state"] for entry in seen[-1].values()] == ["releasing", "releasing"],
                        "both leases marked releasing")
        return seen[-1]

    def test_stamps_slot_2_releasing_at_later__once_slot_1_is_shut_down_and_removed(self):
        """after the first shutdown, the lease still to shut down gets `releasing_at` now, so a slow shutdown cannot get it reaped as `release-abandoned` while its device is up (D4 "`releasing_at` is set to now on the ones still to shut down")"""
        process = self.start_release(OWNER)
        marked_at = self.wait_until_marked()[2]["releasing_at"]

        self.wait_until(lambda: list(self.leases_by_slot()) == [2], "slot 1's lease removed")

        self.assertGreater(self.leases_by_slot()[2]["releasing_at"], marked_at)
        self.wait_for_exit(process)


if __name__ == "__main__":
    unittest.main()
