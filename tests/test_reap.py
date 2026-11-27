"""`robolease-admin reap` (D14; RC1, RC2): it reaps as every command does, prints one line per
dropped lease with its slot, owner and reason, or that there was nothing to reap, and exits 0. It
shuts down no device of a lease it reaps as `owner-gone`, `expired` or `vanished`; a release
abandoned for more than 120 seconds it finishes, shutting its device down (004-polish P3, P5).
Its spec and listing come as `status`'s do, the cache included; with no spec it reaps from the
store alone.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import re
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, LeaseTestCase, both_streams, device_id, lease, pid_evidence, row,
    sim, slot_lines_with,
)

NOTHING = re.compile(r"\bnothing\b", re.IGNORECASE)


class ReapPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` and `<2>` listed and booted; `session-abc` holds slot 1,
    alive under a time limit. Each class seeds slot 2's lease."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.mine = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)


# MARK: - R14 · one line per dropped lease, exit 0, nothing shut down (D14; RC1)

class ReapsAGoneOwner(ReapPool):
    """Slot 2 is `session-def`'s, whose pid is gone."""

    def setUp(self):
        super().setUp()
        self.gone = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK)
        self.given_store(self.mine, self.gone)

    def test_prints_slot_2_session_def_and_owner_gone_on_one_line_and_exits_0(self):
        """the dropped lease's slot, owner and reason stand on one line — the maintainer learns what was taken and why (D14 "prints one line per dropped lease with its slot, owner and reason … exit 0"; RC1)"""
        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(both_streams(result), 2, OTHER_OWNER, "owner-gone"), both_streams(result))

    def test_removes_the_gone_owners_lease_and_keeps_slot_1s(self):
        """only the dead owner's lease leaves the store — reaping a live one breaks a running session (D14 "reaps as every command does"; U3 "the store no longer holds it")"""
        self.reap()

        self.assertEqual([self.mine], self.stored_leases())

    def test_shuts_nothing_down__when_it_reaps_a_gone_owners_lease(self):
        """no `simctl shutdown` — reaping is bookkeeping, and the device may already be someone else's (D14 "It shuts nothing down"; U3 "no `shutdown` call")"""
        self.reap()

        self.assertEqual([], self.shutdowns())


# MARK: - R14 · nothing to reap: it says so, exit 0, leases unchanged (D14; RC2)

class NothingToReap(ReapPool):
    """Slot 2 is `session-def`'s, alive under a time limit."""

    def setUp(self):
        super().setUp()
        self.theirs = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.mine, self.theirs)

    def test_exits_0_with_the_leases_unchanged__when_no_lease_qualifies(self):
        """live leases stay and the run is not an error (D14 "or that there was nothing to reap; exit 0"; RC2; U3 "the store's leases unchanged")"""
        result = self.reap()

        self.assertEqual((0, [self.mine, self.theirs]), (result.returncode, self.stored_leases()), result.stderr)

    def test_says_there_is_nothing_to_reap__when_no_lease_qualifies(self):
        """an empty reap says so — silence cannot be told from a reap that did not run (D14 "or that there was nothing to reap"; RC2 `nothing to reap`) (assumed Q3)"""
        result = self.reap()

        self.assertRegex(both_streams(result), NOTHING)


# MARK: - R14 · every reason is printed; only `release-abandoned` shuts a device down (D14; 001's D13; 004-polish P3, P5)

class OtherReasons(ReapPool):

    def test_prints_slot_2_session_def_and_vanished_and_drops_the_lease__when_its_device_matches_no_slot(self):
        """a lease on `<7>`, which matches no row while the pool is known, is dropped as `vanished` and said so (D14 "with its slot, owner and reason"; 001's Formats `reason` `vanished`; Landmines `broker.py:202-204`)"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 7, owner=OTHER_OWNER, clock=CLOCK))

        result = self.reap()

        self.assertTrue(slot_lines_with(both_streams(result), 2, OTHER_OWNER, "vanished"), both_streams(result))
        self.assertEqual([self.mine], self.stored_leases())

    def test_prints_release_abandoned_and_shuts_its_device_down__for_a_release_abandoned_121_seconds_ago(self):
        """a `releasing` lease past 120 s is finished: `<2>` shut down once, the lease removed, and the line names slot 2, `session-def` and `release-abandoned` — the release that died never shut its device down (004-polish P3 "the reaper of a `releasing` lease shuts its device down", P5 "prints its `reaped slot N (owner): release-abandoned` line for a release it finished"; 001's D13 "greater than 120 seconds")"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, state="releasing",
                                          releasing_at=CLOCK - 121, clock=CLOCK))

        result = self.reap()

        self.assertTrue(slot_lines_with(both_streams(result), 2, OTHER_OWNER, "release-abandoned"), both_streams(result))
        self.assertEqual(([self.mine], [device_id(2)]), (self.stored_leases(), self.shutdowns()))


# MARK: - R15 · its spec and listing come as `status`'s do; with no spec, the store alone (D14)

class ReapSources(ReapPool):

    def test_reaps_the_gone_owners_lease_and_exits_0__with_no_spec_file(self):
        """with no spec a dead owner's lease is still reaped — the store alone proves the owner gone (D14 "with no spec it reaps from the store alone … and still exits 0"; U3 "With no spec file … reaped, exit 0")"""
        self.spec_path.unlink()
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result = self.reap()

        self.assertEqual((0, [self.mine]), (result.returncode, self.stored_leases()), result.stderr)

    def test_keeps_a_live_lease_on_an_unlisted_device__with_no_spec_file(self):
        """with no spec no lease is `vanished` — with no pool there is nothing for its device to have left (D14 "where nothing can be `vanished`")"""
        self.spec_path.unlink()
        seventh = lease(2, "Example Sim 2", 7, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.mine, seventh)

        result = self.reap()

        self.assertEqual((0, [self.mine, seventh]), (result.returncode, self.stored_leases()), result.stderr)

    def test_reaps_and_exits_0__when_simctl_list_fails_beside_a_listing_cache(self):
        """a failed fetch falls back to the cache, as for `status` — reap must still work while `simctl` is down (D14 "Its spec and listing come as `status`'s do, the cache included"; U3 "With `simctl list` failing and a listing cache present: exit 0")"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))
        self.given_cache([sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted")], CLOCK - 10)
        self.fake.set_exit("list", 1)

        result = self.reap()

        self.assertEqual((0, [self.mine]), (result.returncode, self.stored_leases()), result.stderr)

    def test_reaps_slot_2_as_vanished_from_the_listing_file__for_reap_with_a_listing_that_lacks_its_device(self):
        """`--listing` is the listing reap works from — the fake still lists `<2>`, so a reap that fetched instead would keep the lease (D2 "`reap [--spec PATH] [--listing PATH]`"; D14 "as `status`'s do")"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK))
        listing = self.given_listing_file([sim("Example Sim 1", 1, state="Booted")])

        result = self.reap("--listing", str(listing))

        self.assertTrue(slot_lines_with(both_streams(result), 2, OTHER_OWNER, "vanished"), both_streams(result))
        self.assertEqual([self.mine], self.stored_leases())


# MARK: - R17 · an unreadable store is 001's D14 error (D3; 001's D14)

class UnreadableStore(ReapPool):

    def test_exits_5_naming_the_store_and_leaves_it__when_the_store_is_not_json(self):
        """a store that cannot be read is left as it was — a reap that rewrote it would lose every lease in it (D3 "5 keep[s] 001's D2 meaning"; 001's D14)"""
        before = self.given_bytes(self.store_path, b"not json\n").read_bytes()

        result = self.reap()

        self.assertUnreadableStateError(result, self.store_path, before)


if __name__ == "__main__":
    unittest.main()
