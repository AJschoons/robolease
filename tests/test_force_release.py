"""`robolease-admin release --force --slot N` (D13; C3): the lease on slot N is taken back whoever
holds it, `held` or `releasing`, read before this command reaps — marked `releasing`, the device the
lease records shut down outside the lock, the lease removed — and the slot and previous owner are
printed. `--no-shutdown` removes it at once; a slot with no lease is exit 0 with nothing done; with
no spec it acts on what the store records.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, LeaseTestCase, both_streams, device_id, lease,
    lines_naming, pid_evidence, row, sim, slot_entry,
)

SHUTDOWN_WAIT = 30


class ForceReleasePool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` and `<2>` listed and booted. `session-abc` holds slot 1 and
    `session-def` holds slot 2, both alive under a time limit: a release that took too much, or the
    wrong slot, shows."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.mine = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        self.theirs = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.mine, self.theirs)


# MARK: - R11 · slot N's lease is taken back, its device shut down, its owner named (D13; C3)

class ForceRelease(ForceReleasePool):

    def test_shuts_slot_2s_device_down_once_and_exits_0__for_force_release_of_slot_2(self):
        """one `simctl shutdown <2>` — a device handed back booted keeps the next session's app state and memory (D13 "the device shut down"; U3 "records one `shutdown` with slot 2's device id")"""
        result = self.force_release(2)

        self.assertEqual((0, [device_id(2)]), (result.returncode, self.shutdowns()), result.stderr)

    def test_removes_slot_2s_lease_and_keeps_slot_1s__for_force_release_of_slot_2(self):
        """slot 2's lease is gone and slot 1's is untouched — taking a second slot breaks a session that did nothing wrong (D13 "removes the lease on slot N"; U3 "slot 1's lease is untouched")"""
        self.force_release(2)

        self.assertEqual([self.mine], self.stored_leases())

    def test_prints_session_def_and_slot_2__for_force_release_of_slot_2(self):
        """the previous owner and the slot are printed — the maintainer must know whose work was interrupted (D13 "It prints the slot and the previous owner"; C3 "the previous owner named in the output")"""
        result = self.force_release(2)

        output = both_streams(result)
        self.assertIn(OTHER_OWNER, output)
        self.assertTrue(lines_naming(output, 2), output)

    def test_removes_the_lease_with_no_shutdown_call__for_no_shutdown(self):
        """`--no-shutdown` removes the lease at once and shuts nothing down — a device someone is still looking at stays up (D13 "`--no-shutdown` removes it at once"; U3 "With `--no-shutdown`: no `shutdown` call")"""
        result = self.force_release(2, "--no-shutdown")

        self.assertEqual((0, [], [self.mine]), (result.returncode, self.shutdowns(), self.stored_leases()), result.stderr)

    def test_takes_slot_2s_lease_back__for_force_release_with_a_listing_file(self):
        """`--listing` is on the line and works — the maintainer can force release without waiting on `simctl` (D2 "`release --force --slot N [--no-shutdown] [--spec PATH] [--listing PATH]`")"""
        listing = self.given_listing_file([sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted")])

        result = self.force_release(2, "--listing", str(listing))

        self.assertEqual((0, [self.mine]), (result.returncode, self.stored_leases()), result.stderr)


# MARK: - R11 · the slot reads `releasing` while its device shuts down, outside the lock (D13)

class WhileShuttingDown(ForceReleasePool):

    def test_shows_slot_2_releasing_in_status_json__while_its_shutdown_is_held(self):
        """slot 2 is `releasing`, and `status` can take the lock meanwhile — a free slot mid-shutdown is granted a device going down, and a lock held across it stalls every command (D13 "marked `releasing` under the lock, the device shut down outside it"; U3 "While the fake blocks the shutdown, `status --json` shows slot 2 `releasing`")"""
        self.fake.block("shutdown")
        self.start_force_release(2)
        self.addCleanup(self.fake.release_block, "shutdown")
        self.assertTrue(self.fake.wait_until_blocked("shutdown", SHUTDOWN_WAIT), "no shutdown call arrived")

        result, status = self.status_json()

        self.assertEqual((0, "releasing"), (result.returncode, (slot_entry(status or {"slots": []}, 2) or {}).get("state")),
                         result.stderr)


# MARK: - R12 · a slot with no lease: exit 0, nothing done, and it says so (D13)

class NoLeaseOnSlot(ForceReleasePool):
    """Only `session-abc`'s lease on slot 1 is stored."""

    def setUp(self):
        super().setUp()
        self.given_store(self.mine)

    def test_exits_0_with_no_shutdown_and_the_leases_unchanged__for_a_slot_with_no_lease(self):
        """nothing held, nothing done, and not an error — a second force release of the same slot must not fail a script (D13 "A slot with no lease: it says so, exit 0"; U3 "exit 0, no call, the store's leases unchanged")"""
        result = self.force_release(2)

        self.assertEqual((0, [], [self.mine]), (result.returncode, self.shutdowns(), self.stored_leases()), result.stderr)

    def test_names_slot_2__for_a_slot_with_no_lease(self):
        """it says which slot had no lease — silence reads as success to a maintainer who typed the wrong slot (D13 "it says so") (assumed Q2)"""
        result = self.force_release(2)

        self.assertTrue(lines_naming(both_streams(result), 2), both_streams(result))


# MARK: - R11 · whatever the lease's state or its owner's, read before this command reaps (D13)

class WhateverItsState(ForceReleasePool):

    def test_shuts_down_and_removes_the_lease__when_slot_2s_owner_is_gone(self):
        """a dead owner's lease still gets its shutdown — reaping first would drop the lease and leave its device booted (D13 "read under the lock before this command reaps so that a dead owner's lease still gets its shutdown"; U3 "one `shutdown`, the lease removed")"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result = self.force_release(2)

        self.assertEqual((0, [device_id(2)], [self.mine]), (result.returncode, self.shutdowns(), self.stored_leases()),
                         result.stderr)

    def test_prints_session_def__when_slot_2s_owner_is_gone(self):
        """the dead owner is still named — the maintainer learns whose session died holding the slot (D13; U3 "that owner printed")"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result = self.force_release(2)

        self.assertIn(OTHER_OWNER, both_streams(result))

    def test_shuts_down_removes_and_names_the_owner__when_slot_2s_lease_is_already_releasing(self):
        """a `releasing` lease is taken back like a held one — a release killed mid-shutdown would otherwise hold the slot until it is abandoned (D13 "`held` or `releasing`"; U3 "Slot 2's lease already `releasing`: the same")"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, state="releasing",
                                          releasing_at=CLOCK - 10, clock=CLOCK))

        result = self.force_release(2)

        self.assertEqual((0, [device_id(2)], [self.mine], True),
                         (result.returncode, self.shutdowns(), self.stored_leases(), OTHER_OWNER in both_streams(result)),
                         result.stderr)

    def test_shuts_down_and_removes_the_lease__when_slot_2s_release_was_abandoned_121_seconds_ago(self):
        """a `releasing` lease reaping would drop as abandoned (121 s > 120 s) still gets its shutdown — the abandoned release never shut its device down (D13 "read under the lock before this command reaps"; 001's D13 "greater than 120 seconds")"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, state="releasing",
                                          releasing_at=CLOCK - 121, clock=CLOCK))

        result = self.force_release(2)

        self.assertEqual((0, [device_id(2)], [self.mine]), (result.returncode, self.shutdowns(), self.stored_leases()),
                         result.stderr)

    def test_shuts_down_the_device_the_lease_records__when_it_is_not_the_device_slot_2_matches(self):
        """the lease's own device `<7>` is shut down, not the `<2>` slot 2 matches now — shutting `<2>` down would stop a device no lease gave out (D13 "The device shut down is the one the lease records"; Goal "the only device a verb shuts down is the one a lease records")"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 7, owner=OTHER_OWNER, clock=CLOCK))

        result = self.force_release(2)

        self.assertEqual((0, [device_id(7)], [self.mine]), (result.returncode, self.shutdowns(), self.stored_leases()),
                         result.stderr)


# MARK: - R16 · it reaps as every command does, and reaping shuts nothing down (D16, D13)

class ReapsAsItGoes(ForceReleasePool):

    def test_also_reaps_slot_1s_gone_owner_without_shutting_its_device_down__for_force_release_of_slot_2(self):
        """slot 1's dead owner is reaped by the same run, and only slot 2's device is shut down — a reap that shut devices down would stop ones a lease no longer names (D16 "reaps … first"; D13 "The device shut down is the one the lease records")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK), self.theirs)

        result = self.force_release(2)

        self.assertEqual((0, [], [device_id(2)]), (result.returncode, self.stored_leases(), self.shutdowns()), result.stderr)


# MARK: - R13 · with no spec it acts on what the store records (D13; Landmines `cli.py:358-360`)

class NoSpec(ForceReleasePool):
    """No spec file; the store as `ForceReleasePool` seeds it."""

    def setUp(self):
        super().setUp()
        self.spec_path.unlink()

    def test_shuts_down_and_removes_slot_2s_lease__with_no_spec_file(self):
        """with no spec, the store still says who holds slot 2 and on which device — a missing spec must not trap a lease (D13 "With no spec it acts on what the store records, as `release` does"; U3 "the same removal from what the store records")"""
        result = self.force_release(2)

        self.assertEqual((0, [device_id(2)], [self.mine]), (result.returncode, self.shutdowns(), self.stored_leases()),
                         result.stderr)

    def test_makes_no_list_call__with_no_spec_file(self):
        """with no spec there is no pool to list — a fetch would only add a minute's wait when `simctl` hangs (Landmines "`cli.py:358-360`: `release` with no spec skips the listing. `release --force` follows it")"""
        self.force_release(2)

        self.assertEqual(0, self.list_calls())


# MARK: - R17 · an unreadable store is 001's D14 error (D3; 001's D14)

class UnreadableStore(ForceReleasePool):

    def test_exits_5_naming_the_store_and_shuts_nothing_down__when_the_store_is_not_json(self):
        """a store that cannot be read is left as it was and no device is shut down — guessing at it could stop a device someone holds (D3 "5 keep[s] 001's D2 meaning"; 001's D14 "exit 5, the file's path in the message, no traceback, and the file left byte for byte as it was")"""
        before = self.given_bytes(self.store_path, b"not json\n").read_bytes()

        result = self.force_release(2)

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual([], self.shutdowns())


if __name__ == "__main__":
    unittest.main()
