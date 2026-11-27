"""An abandoned release beside other commands (P3, P6): the finishing command that finds it stamps it
`releasing` now and saves under the lock, shuts its device down outside the lock, then removes it,
so while it shuts down no one is granted the slot or starts a second shutdown, and the store stays
open to everyone else. An `acquire` or `run` refused as exhausted in that pass is decided once
more after the release is finished; one granted in it stays granted, its command started only
after. A `release` killed in its fetch leaves a lease that `status` leaves and the next finishing
command finishes.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`; a command at a later time gets
its own clock (`env_at`). No test sleeps to wait for another process: each waits on the fake's
block, a file, or the store."""
import signal
import unittest

from tests.fake_xcrun import shutdown_of
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, THIRD_OWNER, LeaseTestCase, device_id, lease, row, sim,
)

BLOCK_WAIT = 30
ABANDONED = 121
STALE = CLOCK - 3600


def releasing_since(slot, n, seconds, owner=OTHER_OWNER):
    """`owner`'s lease on slot `slot`, device `<n>`, marked `releasing` `seconds` before CLOCK."""
    return lease(slot, "Example Sim %d" % slot, n, owner=owner, state="releasing", releasing_at=CLOCK - seconds,
                 clock=CLOCK)


class OneSlotPool(LeaseTestCase):
    """Slot 1, `Example Sim 1` on `<1>`, listed and booted; now = CLOCK. `session-def`'s release of
    slot 1 was marked 121 seconds before CLOCK and never finished."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1")])
        self.devices = [sim("Example Sim 1", 1, state="Booted")]
        self.given_devices(*self.devices)
        self.listing_file = self.given_listing_file(self.devices)
        self.given_store(releasing_since(1, 1, ABANDONED))

    def hold_shutdowns(self):
        """Every `simctl shutdown` from now waits until the test lets it go, or until cleanup."""
        self.fake.block("shutdown")
        self.addCleanup(self.fake.release_block, "shutdown")


# MARK: - R4 · held, stamped now, while it shuts down: no grant and no second shutdown meanwhile (Ex. 4; P3)

class HeldWhileItShutsDown(OneSlotPool):
    """`robolease-admin reap` at CLOCK found the abandoned lease and is held inside its shutdown of
    `<1>`."""

    def setUp(self):
        super().setUp()
        self.hold_shutdowns()
        self.reaping = self.start_admin("reap", "--spec", str(self.spec_path))
        self.assertTrue(self.fake.wait_until_blocked("shutdown", BLOCK_WAIT),
                        "no shutdown started: reap did not finish the abandoned release")

    def test_stores_the_lease_releasing_since_now__while_reaps_shutdown_is_blocked(self):
        """while `<1>` shuts down the lease is stored `releasing` since CLOCK — an unstamped lease would be found abandoned again and shut down twice (Ex. 4 "the lease is stored `releasing` with `releasing_at` T"; P3 "it stamps `releasing_at` now and saves")"""
        stored = [entry for entry in self.stored_leases() if entry.get("slot") == 1]

        self.assertEqual([("releasing", CLOCK, OTHER_OWNER)],
                         [(entry.get("state"), entry.get("releasing_at"), entry.get("owner")) for entry in stored])

    def test_records_no_second_shutdown_and_leaves_the_lease__for_a_second_reap_meanwhile(self):
        """a second `reap` at CLOCK exits 0, starts no shutdown of its own and leaves the lease — two commands must not both stop one device (Ex. 4 "records no further `shutdown` and leaves the lease")"""
        result = self.reap("--listing", str(self.listing_file))

        self.assertEqual((0, [device_id(1)], 1),
                         (result.returncode, self.shutdowns(), len(self.stored_leases())), result.stderr)

    def test_refuses_another_owner_with_exit_3__for_acquire_meanwhile(self):
        """a third owner's `acquire` at CLOCK is exit 3 and holds nothing — no one is granted a device while it is shutting down (Ex. 4 "A third owner's `acquire --listing <file>` at T on a one-slot pool meanwhile is exit 3"; P3)"""
        result = self.acquire(THIRD_OWNER, "--listing", str(self.listing_file))

        self.assertEqual((3, None), (result.returncode, self.stored_lease_of(THIRD_OWNER)), result.stderr)

    def test_removes_the_lease_with_one_shutdown_in_all__once_unblocked_after_a_second_reap(self):
        """let go after a second `reap` ran, the first exits 0, the lease is gone and `<1>` was shut down once in all (Ex. 4 "Unblocked, the lease goes. One `shutdown` is recorded in all")"""
        self.reap("--listing", str(self.listing_file))

        self.fake.release_block("shutdown")
        code = self.wait_for_exit(self.reaping)

        self.assertEqual((0, [device_id(1)], []), (code, self.shutdowns(), self.stored_leases()))


class LaterLeaseGoneMeanwhile(LeaseTestCase):
    """Slots 1 and 2, `<1>` and `<2>` listed and booted; both `session-def`'s releases were marked 121
    seconds before CLOCK. `robolease-admin reap` at CLOCK is held inside its shutdown of `<1>`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(releasing_since(1, 1, ABANDONED), releasing_since(2, 2, ABANDONED))
        self.fake.block(shutdown_of(device_id(1)))
        self.addCleanup(self.fake.release_block, shutdown_of(device_id(1)))
        self.reaping = self.start_admin("reap", "--spec", str(self.spec_path))
        self.assertTrue(self.fake.wait_until_blocked(shutdown_of(device_id(1)), BLOCK_WAIT),
                        "no shutdown of <1> started: reap did not finish the abandoned releases")

    def test_does_not_shut_down_slot_2s_device__once_unblocked_after_slot_2_was_freed_and_granted_meanwhile(self):
        """slot 2's lease removed and the slot granted to a third owner while `<1>` shuts down: the `reap` exits 0 having shut down only `<1>`, and the new holder's lease stays held — a shutdown is started only for a lease just stamped or re-stamped under the lock (P3 "A command starts a shutdown only for a lease it has just stamped or re-stamped under the lock"; gate F1)"""
        def free_and_grant(document):
            document["leases"] = [entry for entry in document["leases"] if entry["slot"] != 2]
            document["leases"].append(lease(2, "Example Sim 2", 2, owner=THIRD_OWNER, clock=CLOCK))
        self.edit_under_lock(self.store_path, free_and_grant)

        self.fake.release_block(shutdown_of(device_id(1)))
        code = self.wait_for_exit(self.reaping)

        self.assertEqual((0, [device_id(1)], [(THIRD_OWNER, "held")]),
                         (code, self.shutdowns(), [(entry.get("owner"), entry.get("state"))
                                                   for entry in self.stored_leases() if entry.get("slot") == 2]))


# MARK: - R7 · an exhausted request is decided once more after the release is finished (Ex. 7; P6)

class DecidedOnceMore(OneSlotPool):

    def test_grants_slot_1_after_one_shutdown__for_another_owners_acquire_without_wait(self):
        """a third owner's `acquire`, no `--wait`, exits 0 with a lease on slot 1 after `<1>` is shut down once — the first session after a cut-short release would be told the pool is full while its slot is being freed (Ex. 7 "exits 0 and prints a lease on slot 1 after one `shutdown`")"""
        result = self.acquire(THIRD_OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((1, THIRD_OWNER, [device_id(1)]),
                         (printed.get("slot"), printed.get("owner"), self.shutdowns()))

    def test_stores_no_lease_of_the_new_owner__while_the_abandoned_shutdown_is_blocked(self):
        """while `<1>` is still shutting down the store holds no lease of `session-ghi` — a grant before the shutdown hands over a device that is stopping (Ex. 7 "the store holds no lease of that owner while it is blocked")"""
        self.hold_shutdowns()
        self.start_acquire(THIRD_OWNER)
        self.assertTrue(self.fake.wait_until_blocked("shutdown", BLOCK_WAIT),
                        "no shutdown started: acquire did not finish the abandoned release")

        self.assertIsNone(self.stored_lease_of(THIRD_OWNER), self.stored_leases())

    def test_grants_slot_1_and_leaves_no_ticket__for_acquire_with_wait(self):
        """with `--wait`, the request is granted slot 1 after `<1>` is shut down once, and leaves no ticket of `session-ghi` in the queue — a stale ticket would hold later requests behind one already served (P6 "before the command answers or waits"; P3; hotspot "with `--wait` its ticket must not be left in the queue")"""
        result = self.acquire(THIRD_OWNER, "--wait", "5")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, [device_id(1)], []),
                         (self.printed_lease(result).get("slot"), self.shutdowns(), self.stored_tickets_of(THIRD_OWNER)))

    def test_runs_its_command__for_run_on_a_one_slot_pool_whose_lease_is_abandoned(self):
        """`run` on the one abandoned slot runs its command and leaves no lease — `run` would otherwise exit 3 for a slot that is being freed (P6 "A request that `acquire` or `run` refused as exhausted … is decided once more")"""
        command, marker = self.given_never_started_command("ran")

        result = self.robolease_run("--", *command)

        self.assertEqual((0, True, []), (result.returncode, marker.exists(), self.stored_leases()), result.stderr)


class GrantedInTheSamePass(LeaseTestCase):
    """Slots 1 and 2, `<1>` and `<2>` listed and booted; `session-def`'s release of slot 1 was marked 121
    seconds before CLOCK and never finished; slot 2 is free."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(releasing_since(1, 1, ABANDONED))

    def test_grants_slot_2_and_finishes_slot_1__for_acquire(self):
        """a third owner's `acquire` is granted the free slot 2, and slot 1's `<1>` is shut down and its lease gone (Ex. 7 "the `acquire` exits 0 with a lease on slot 2, and slot 1's device is shut down and its lease gone")"""
        result = self.acquire(THIRD_OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, [device_id(1)], []),
                         (self.printed_lease(result).get("slot"), self.shutdowns(),
                          [entry for entry in self.stored_leases() if entry.get("slot") == 1]))

    def test_has_not_started_its_command__while_the_abandoned_shutdown_is_blocked(self):
        """`run`, granted slot 2, has not started its command while `<1>` is still shutting down — the release is finished first (P6 "the abandoned release is finished before the command … starts its command")"""
        self.fake.block("shutdown")
        self.addCleanup(self.fake.release_block, "shutdown")
        command, marker = self.given_never_started_command("ran")
        self.start_robolease_run("--", *command)
        self.assertTrue(self.fake.wait_until_blocked("shutdown", BLOCK_WAIT), "no shutdown started")

        self.assertFalse(marker.exists())


# MARK: - R8 · a release killed in its fetch is left by `status` and finished by the next finishing command (Ex. 8; P3, P4)

class ReleaseThatDied(LeaseTestCase):
    """Slot 1 on `<1>`, listed and booted, held by `session-abc`; the listing cache is an hour old, so
    `release` fetches. `session-abc`'s `release` at CLOCK was killed with SIGKILL while the fake held
    its `simctl list`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1")])
        devices = [sim("Example Sim 1", 1, state="Booted")]
        self.given_devices(*devices)
        self.given_cache(devices, fetched_at=STALE)
        self.listing_file = self.given_listing_file(devices)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))
        self.fake.block("list")
        self.addCleanup(self.fake.release_block, "list")
        process = self.start_release(OWNER)
        self.assertTrue(self.fake.wait_until_blocked("list", BLOCK_WAIT), "no list call arrived")
        self.send(process, signal.SIGKILL)
        self.wait_for_exit(process)

    def later_env(self):
        return self.env_at(CLOCK + ABANDONED)

    def test_stores_the_lease_releasing__after_release_is_killed_in_its_fetch(self):
        """the killed release leaves the lease stored `releasing` — the record a later command finishes it from (Ex. 8 "the lease is stored `releasing`")"""
        stored = self.stored_lease_of(OWNER)

        self.assertEqual("releasing", None if stored is None else stored.get("state"), self.stored_leases())

    def test_leaves_the_lease_and_shuts_nothing_down__for_status_121_seconds_later(self):
        """`status` 121 s later shuts nothing down and leaves the lease `releasing` since CLOCK — dropping it would leave `<1>` booted with no record (Ex. 8 "A `status --listing <file>` 121 seconds later leaves it"; P4)"""
        result = self.status("--listing", str(self.listing_file), env=self.later_env())

        stored = self.stored_lease_of(OWNER) or {}
        self.assertEqual((0, [], "releasing", CLOCK),
                         (result.returncode, self.shutdowns(), stored.get("state"), stored.get("releasing_at")),
                         result.stderr)

    def test_shuts_the_device_down_once_and_grants_the_slot__for_another_owners_acquire_after_that_status(self):
        """after that `status`, a third owner's `acquire` shuts `<1>` down once and is granted slot 1 (Ex. 8 "A third owner's `acquire --listing <file>` then records one `shutdown` for the device and is granted the slot")"""
        self.status("--listing", str(self.listing_file), env=self.later_env())

        result = self.acquire(THIRD_OWNER, "--listing", str(self.listing_file), env=self.later_env())

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((1, THIRD_OWNER, [device_id(1)]),
                         (printed.get("slot"), printed.get("owner"), self.shutdowns()))


# MARK: - R4 · the lock is not held across the abandoned release's shutdown (Ex. 13; Invariant "never held across a fetch or a shutdown")

class LockNotHeld(LeaseTestCase):
    """Slots 1 and 2, `<1>` and `<2>` listed and booted; `session-def`'s release of slot 2 was marked
    121 seconds before CLOCK and never finished. The fake holds the shutdown of `<2>` alone, so a
    command is held in the abandoned release's shutdown whichever device it shuts down first."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        devices = [sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted")]
        self.given_devices(*devices)
        self.listing_file = self.given_listing_file(devices)
        self.abandoned = releasing_since(2, 2, ABANDONED)
        self.given_store(self.abandoned)
        self.fake.block(shutdown_of(device_id(2)))
        self.addCleanup(self.fake.release_block, shutdown_of(device_id(2)))

    def given_held_in_the_abandoned_shutdown(self):
        self.assertTrue(self.fake.wait_until_blocked(shutdown_of(device_id(2)), BLOCK_WAIT),
                        "no shutdown of <2> started: the abandoned release was not finished")

    def status_exit(self):
        """`status --listing <file>` from another process, waited for at most 30 s."""
        return self.wait_for_exit(self.start_robolease("status", "--spec", str(self.spec_path),
                                                       "--listing", str(self.listing_file)))

    def test_status_returns__while_acquire_is_in_the_abandoned_shutdown(self):
        """`status` answers while `acquire` shuts `<2>` down — a lock held across a shutdown stalls every command for up to a minute (Ex. 13)"""
        self.start_acquire(THIRD_OWNER)
        self.given_held_in_the_abandoned_shutdown()

        self.assertEqual(0, self.status_exit())

    def test_status_returns__while_run_is_in_the_abandoned_shutdown(self):
        """`status` answers while `run` shuts `<2>` down (Ex. 13)"""
        command, _ = self.given_never_started_command("ran")
        self.start_robolease_run("--", *command)
        self.given_held_in_the_abandoned_shutdown()

        self.assertEqual(0, self.status_exit())

    def test_status_returns__while_reap_is_in_the_abandoned_shutdown(self):
        """`status` answers while `robolease-admin reap` shuts `<2>` down (Ex. 13)"""
        self.start_admin("reap", "--spec", str(self.spec_path))
        self.given_held_in_the_abandoned_shutdown()

        self.assertEqual(0, self.status_exit())

    def test_status_returns__while_release_is_in_the_abandoned_shutdown(self):
        """`status` answers while `session-abc`'s `release` shuts `<2>` down (Ex. 13)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), self.abandoned)
        self.start_release(OWNER)
        self.given_held_in_the_abandoned_shutdown()

        self.assertEqual(0, self.status_exit())

    def test_status_returns__while_force_release_is_in_the_abandoned_shutdown(self):
        """`status` answers while `release --force --slot 1` shuts `<2>` down (Ex. 13)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), self.abandoned)
        self.start_force_release(1)
        self.given_held_in_the_abandoned_shutdown()

        self.assertEqual(0, self.status_exit())


if __name__ == "__main__":
    unittest.main()
