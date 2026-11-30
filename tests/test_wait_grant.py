"""Waiting that ends in a grant (D16, D17; RW8): a request that finds the pool full joins the queue
with a ticket in the Formats shape, tries again about once a second without holding the lock
between tries, and is granted once its request can be met: `acquire` prints its lease, `run`
starts its command with every device. Its ticket is then gone.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, on the real clock. Waiters try every 0.1 s (the wait-poll seam) except
where a test observes the real one-second poll."""
import json
import time
import unittest

from tests.lease_harness import (
    OTHER_OWNER, OWNER, QUICK_POLL, STARTED, TICKET_FORM, TICKET_KEYS, LeaseTestCase, device_id, lease, now,
    pid_evidence, row, run_owner, sim, waiting_entry,
)

AT_ONCE_SECONDS = 5
ONE_POLL_AND_A_TRY_SECONDS = 3


class OneHeldSlot(LeaseTestCase):
    """Slot 1 on iOS 27.2, listed and held by session-def; waiters try every 0.1 s."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(lease(1, "Example Sim 1", 1))


class TwoHeldSlots(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed and both held by session-def; waiters try every 0.1 s."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_store(lease(1, "Example Sim 1", 1), lease(2, "Example Sim 2", 2))


# MARK: - R4 · a waiter holds a ticket in the Formats shape while it waits (D16, D17)

class TicketWhileWaiting(OneHeldSlot):

    def test_holds_a_ticket_for_one_device_on_the_default_runtime__while_a_bare_acquire_wait_10_waits(self):
        """the ticket is the queue's record of the waiter: its owner, 1 device, the wanted runtime, its kind, stamped now (D17 Formats; U2 "the store holds its ticket with `devices` 1 and the wanted runtime"; robolease-013 D12 "A stored ticket gains `kind`", and `slot` only when the request named one)"""
        before = now()

        waiter = self.start_acquire(OWNER, "--wait", "10")

        held = self.wait_until_queued(waiter, OWNER)
        after = now()
        self.assertEqual(TICKET_KEYS | {"kind"}, set(held) - {"slot"})
        self.assertEqual((1, OWNER, 1, "iOS 27.2", "ios-simulator", None),
                         (held["schema"], held["owner"], held["devices"], held["runtime"], held["kind"],
                          held.get("slot")))
        self.assertRegex(held["ticket"], TICKET_FORM)
        self.assertIsNow(held["queued_at"], before, after)
        self.assertIsNow(held["polled_at"], before, after)

    def test_holds_a_ticket_whose_runtime_is_the_runtime_text__while_acquire_runtime_27_2_wait_10_waits(self):
        """the ticket carries `--runtime`'s text, not the slot's runtime: another runtime's request must be able to tell it apart (Language "Wanted runtime: `--runtime`'s text"; Formats "`runtime` is the wanted runtime")"""
        waiter = self.start_acquire(OWNER, "--runtime", "27.2", "--wait", "10")

        held = self.wait_until_queued(waiter, OWNER)

        self.assertEqual("27.2", held["runtime"])


class RunTicketWhileWaiting(TwoHeldSlots):

    def test_holds_a_ticket_for_two_devices_owned_by_the_run_and_starts_nothing__while_run_devices_2_wait_10_waits(self):
        """a run waits as `run-<pid>` for all N; it takes no device and starts no command until all N are granted (Formats "`owner` ... `run-<pid>`"; D10 "All or none"; U2 "the command starts only then")"""
        probe = self.given_probe()

        process = self.start_robolease_run("--devices", "2", "--wait", "10", "--", *probe.command("--wait"))

        held = self.wait_until_queued(process, run_owner(process.pid))
        self.assertEqual((2, "iOS 27.2"), (held["devices"], held["runtime"]))
        self.assertEqual((False, []), (probe.has_started(), self.stored_run_leases()))


# MARK: - R4 · a waiter is granted once its request can be met, and its ticket is gone (D16, D18; RW8)

class WaiterGranted(OneHeldSlot):

    def test_exits_0_printing_its_lease_on_slot_1_and_leaves_no_ticket__when_the_holder_releases(self):
        """the freed slot goes to the waiter — its own ticket, the only one, must not hold it back (U2 "the waiter exits 0 with the lease on one line, and the store holds no ticket"; hotspot "must not be starved by its own ticket")"""
        waiter = self.start_acquire(OWNER, "--wait", "10")
        self.wait_until_queued(waiter, OWNER)

        self.assertEqual(0, self.release(OTHER_OWNER).returncode)

        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        stdout = self.output_of(waiter)[0]
        self.assertEqual(1, stdout.count("\n"), stdout)
        printed = json.loads(stdout)
        self.assertEqual((1, OWNER), (printed["slot"], printed["owner"]))
        self.assertEqual(([printed], []), (self.stored_leases(), self.stored_waiters()))


class RunWaiterGranted(TwoHeldSlots):

    def test_starts_the_command_with_both_device_ids_and_leaves_no_ticket__when_both_slots_free(self):
        """the run's command starts only once both are granted, and sees both (U2 "The same for `run --devices 2 --wait 10` when two slots free: the command starts only then, with both ids"; D12)"""
        probe = self.given_probe()
        process = self.start_robolease_run("--devices", "2", "--wait", "10", "--", *probe.command("--wait"))
        self.wait_until_queued(process, run_owner(process.pid))

        self.assertEqual(0, self.release(OTHER_OWNER).returncode)

        self.wait_until_started(probe)
        self.assertEqual("%s,%s" % (device_id(1), device_id(2)), probe.device_variables()["ROBOLEASE_DEVICE_IDS"])
        self.assertEqual([], self.stored_waiters())
        probe.let_go()
        self.assertEqual(0, self.wait_for_exit(process))


# MARK: - R4 · with the real poll, a waiter tries about once a second (D16; RW8)

class RealPoll(OneHeldSlot):

    def setUp(self):
        super().setUp()
        self.given_real_wait_poll()

    def test_is_granted_within_3_seconds_of_the_release__with_the_real_poll(self):
        """a waiter notices a freed slot within about one poll of a second (RW8 "a lease, within about one poll interval of the release"; D16 "about once a second")"""
        waiter = self.start_acquire(OWNER, "--wait", "10")
        self.wait_until_queued(waiter, OWNER)

        self.assertEqual(0, self.release(OTHER_OWNER).returncode)

        released = time.monotonic()
        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        self.assertLess(time.monotonic() - released, ONE_POLL_AND_A_TRY_SECONDS)


class RealPollRate(LeaseTestCase):
    """Slot 1 on iOS 27.2, held by session-def with pid evidence naming the test's own process, so
    each try's reaping asks the fake `ps` about that pid once; the real poll."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.holder_pid = self.given_live_owner()
        self.given_store(lease(1, "Example Sim 1", 1, evidence=pid_evidence(self.holder_pid, STARTED)))

    def test_tries_3_to_5_times__in_a_3_second_wait_with_the_real_poll(self):
        """about once a second, neither a busy loop nor a slow one: tries at about 0, 1, 2 and 3 s (D16 "tries again about once a second until ... SECONDS have passed"; Landmines "A waiter reaps on every try")"""
        result = self.acquire(OWNER, "--wait", "3")

        self.assertEqual(3, result.returncode, result.stderr)
        tries = [call for call in self.ps.calls() if call["argv"][-1] == str(self.holder_pid)]
        self.assertTrue(3 <= len(tries) <= 5, "%d tries" % len(tries))


# MARK: - R4 · the lock is free while a waiter sleeps (D16)

class LockFreeWhileWaiting(OneHeldSlot):
    """A waiter that sleeps 30 s between tries (the seam): a lock held across its sleep would hold
    another command for 30 s."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(30)
        self.waiter = self.start_acquire(OWNER, "--wait", "60")
        self.queued = self.wait_until_queued(self.waiter, OWNER)

    def test_lists_the_waiter_under_waiting_within_5_seconds__for_status_json_while_a_waiter_sleeps(self):
        """`status` is not held behind a sleeping waiter, and shows it (D16 "The lock is never held across a sleep"; U2 "`status --json` lists the waiter under `waiting`")"""
        started = time.monotonic()

        result, status = self.status_json()

        self.assertLess(time.monotonic() - started, AT_ONCE_SECONDS)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([waiting_entry(self.queued)], status.get("waiting"))

    def test_gives_back_its_lease_within_5_seconds__for_release_while_a_waiter_sleeps(self):
        """the holder can give back while someone waits — a lock held across the sleep would stall the very release the waiter waits for (D16 "The lock is never held across a sleep"; U2 "another owner's ... `release` each finish")"""
        started = time.monotonic()

        result = self.release(OTHER_OWNER)

        self.assertLess(time.monotonic() - started, AT_ONCE_SECONDS)
        self.assertEqual((0, []), (result.returncode, self.stored_leases_of(OTHER_OWNER)))


if __name__ == "__main__":
    unittest.main()
