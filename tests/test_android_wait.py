"""Tickets have a kind (D15, with D14): an Android request with `--wait` joins the queue with a ticket
whose `kind` is `android-emulator` and whose `runtime` is null, `status` shows the kind on its
`waiting` entry, and the waiter is granted and started once a slot of its kind frees. A ticket holds
back only slots of its kind; a stored ticket without `kind` is a simulator's.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK, set up
by `tests/lease_harness.py`. Waiters try every 0.1 s (the wait-poll seam); the start, `adb`, stop
and exit-wait limits are short through theirs. The pool is the Formats spec: slot 1 `Example Sim 1`
and slot 11 `Example_AVD_1` on console port 5600 behind adb server 5701, both listed."""
import json
import unittest

from tests.lease_harness import (
    ANDROID_KIND, ANDROID_SLOT, CLOCK, OTHER_OWNER, OWNER, QUICK_POLL, SIM_NAME, SIM_SLOT, STEP_WAIT, THIRD_OWNER,
    TICKET_KEYS, WAITING_LINE, AndroidRunTestCase, lease, lines_with, now, run_owner, ticket,
)


class WaitPool(AndroidRunTestCase):

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_formats_pool()


class AndroidSlotHeld(WaitPool):
    """`session-abc` holds slot 11 with its emulator running, on the real clock; slot 1 is free."""

    def setUp(self):
        super().setUp()
        held, self.holders_pid = self.given_held_android_lease(owner=OWNER, clock=now())
        self.given_store(held)

    def start_android_waiter(self):
        """`session-def`'s `acquire --kind android-emulator --wait 30`, started and not waited for."""
        return self.start_acquire_android(OTHER_OWNER, "--wait", "30")


# MARK: - R9 · an Android request waits with a ticket of its kind (D15, D14)

class AndroidWaiter(AndroidSlotHeld):

    def test_holds_a_ticket_of_kind_android_emulator_with_null_runtime_for_one_device__while_acquire_wait_30_waits(self):
        """the ticket has the Formats keys with `kind` `android-emulator`, `runtime` null and one device (D15 "A ticket gains `kind`", "An Android ticket's `runtime` is null"; U3 "`acquire --kind android-emulator --wait 30` by another owner queues")"""
        waiter = self.start_android_waiter()

        held = self.wait_until_queued(waiter, OTHER_OWNER)
        self.assertEqual((TICKET_KEYS, "android-emulator", None, 1),
                         (set(held), held["kind"], held["runtime"], held["devices"]))

    def test_lists_the_waiter_with_kind_android_emulator_and_null_runtime__for_status_json_while_it_waits(self):
        """the `waiting` entry carries the kind, so a reader can tell an emulator waiter from a simulator one (D14 "Each `waiting` entry gains `kind`"; U3 "`status --json`'s `waiting` entry carries `\\"kind\\": \\"android-emulator\\"`")"""
        waiter = self.start_android_waiter()
        queued = self.wait_until_queued(waiter, OTHER_OWNER)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"owner": OTHER_OWNER, "devices": 1, "runtime": None, "queued_at": queued["queued_at"],
                           "kind": "android-emulator", "slot": None}], status["waiting"])

    def test_names_android_emulator_on_the_waiters_line__for_status_text_while_it_waits(self):
        """the text form's waiting line carries the kind too (D14 "Each `waiting` entry gains `kind`. … The text form shows the same facts")"""
        waiter = self.start_android_waiter()
        self.wait_until_queued(waiter, OTHER_OWNER)

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, OTHER_OWNER, "android-emulator", kind=WAITING_LINE), result.stdout)

    def test_grants_and_starts_slot_11_for_the_waiter__once_the_holder_releases(self):
        """the waiter is granted slot 11 `held`, on an emulator it started itself, once `session-abc` gives it back (D15; D8; U3 "it is granted and started once the holder releases")"""
        waiter = self.start_android_waiter()
        self.wait_until_queued(waiter, OTHER_OWNER)

        released = self.release(OWNER)

        self.assertEqual(0, released.returncode, released.stderr)
        self.assertEqual(0, self.wait_for_exit(waiter, timeout=STEP_WAIT), self.output_of(waiter))
        granted = json.loads(self.output_of(waiter)[0])
        self.assertEqual((ANDROID_SLOT, OTHER_OWNER, "held", 1, True),
                         (granted["slot"], granted["owner"], granted["state"], len(self.android.emulator_starts()),
                          self.android.is_running(granted["emulator"]["pid"])))

    def test_queues_a_run_with_a_ticket_of_kind_android_emulator_and_null_runtime__for_run_kind_android_emulator_wait_30(self):
        """a run waits as `acquire` does, its ticket of the kind (D15 "A ticket gains `kind`"; D16; 002's `run --wait`)"""
        process = self.start_run_android("--wait", "30", "--", *self.probe.command())

        held = self.wait_until_queued(process, run_owner(process.pid))
        self.assertEqual(("android-emulator", None, 1), (held["kind"], held["runtime"], held["devices"]))


# MARK: - R10 · a ticket holds back only slots of its kind (D15)

class AndroidTicketHoldsBackNoSimulator(AndroidSlotHeld):

    def test_grants_a_bare_acquire_the_free_simulator_at_once__while_an_android_waiter_waits(self):
        """slot 1 goes to `session-ghi` at once: the Android ticket holds back no simulator (D15 "A ticket holds back only slots of its kind"; U3 "a bare `acquire` for a free simulator is granted at once")"""
        waiter = self.start_android_waiter()
        self.wait_until_queued(waiter, OTHER_OWNER)

        result = self.acquire(THIRD_OWNER)

        self.assertEqual((0, SIM_SLOT), (result.returncode, self.printed_lease(result)["slot"]), result.stderr)


class StoredTickets(WaitPool):
    """Now = CLOCK, so a ticket the test stores with `polled_at` CLOCK stays live; nobody waits behind it."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)

    def test_grants_slot_11_to_acquire_kind_android_emulator__behind_a_simulator_ticket(self):
        """a simulator ticket ahead holds back no Android slot (D15 "A ticket holds back only slots of its kind"; U3 "A simulator ticket ahead holds back no Android slot")"""
        self.given_store(lease(SIM_SLOT, SIM_NAME, 1, clock=CLOCK),
                         waiters=[ticket("4242-1a2b3c", "run-4242", kind="ios-simulator", queued_at=CLOCK - 5)])

        result = self.acquire_android(THIRD_OWNER)

        self.assertEqual((0, ANDROID_SLOT), (result.returncode, self.printed_lease(result)["slot"]), result.stderr)

    def test_exits_3_starting_no_emulator__for_acquire_kind_android_emulator_behind_an_android_ticket(self):
        """an Android ticket ahead holds back the free Android slot, as a simulator ticket holds back a simulator (D15 "A ticket holds back only slots of its kind"; 002's D18: a free slot a ticket ahead wants goes to it first)"""
        self.given_store(waiters=[ticket("4242-1a2b3c", "run-4242", runtime=None, kind=ANDROID_KIND,
                                         queued_at=CLOCK - 5)])

        result = self.acquire_android(THIRD_OWNER)

        self.assertEqual((3, []), (result.returncode, self.android.emulator_starts()), result.stderr)

    def test_lists_a_ticket_stored_without_kind_as_ios_simulator__for_status_json(self):
        """a ticket written before tickets had a kind reads as a simulator's (D15 "a stored ticket without it is `ios-simulator`"; D14 "Each `waiting` entry gains `kind`"; U3 "A stored ticket with no `kind` reads as `ios-simulator`")"""
        self.given_store(lease(SIM_SLOT, SIM_NAME, 1, clock=CLOCK), waiters=[ticket("4242-1a2b3c", "run-4242",
                                                                                  queued_at=CLOCK - 5)])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"owner": "run-4242", "devices": 1, "runtime": "iOS 27.2", "queued_at": CLOCK - 5,
                           "kind": "ios-simulator", "slot": None}], status["waiting"])

    def test_grants_slot_11_to_acquire_kind_android_emulator__behind_a_ticket_stored_without_kind(self):
        """a ticket with no `kind` is a simulator's, so it holds back no Android slot (D15 "a stored ticket without it is `ios-simulator`", "A ticket holds back only slots of its kind")"""
        self.given_store(lease(SIM_SLOT, SIM_NAME, 1, clock=CLOCK), waiters=[ticket("4242-1a2b3c", "run-4242",
                                                                                  queued_at=CLOCK - 5)])

        result = self.acquire_android(THIRD_OWNER)

        self.assertEqual((0, ANDROID_SLOT), (result.returncode, self.printed_lease(result)["slot"]), result.stderr)

    def test_exits_3__for_a_bare_acquire_behind_a_ticket_stored_without_kind_that_wants_the_free_simulator(self):
        """read as a simulator's, the ticket still holds back the free simulator it wants (D15 "a stored ticket without it is `ios-simulator`"; 002's D18)"""
        self.given_store(waiters=[ticket("4242-1a2b3c", "run-4242", queued_at=CLOCK - 5)])

        result = self.acquire(THIRD_OWNER)

        self.assertEqual(3, result.returncode, result.stderr)


class SimulatorWaiter(WaitPool):
    """`session-abc` holds slot 1, on the real clock; slot 11 is free."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(SIM_SLOT, SIM_NAME, 1, owner=OWNER, clock=now()))

    def test_holds_a_ticket_of_kind_ios_simulator_on_the_default_runtime__while_a_bare_acquire_wait_30_waits(self):
        """a simulator waiter's ticket carries `kind` `ios-simulator` (D15 "A ticket gains `kind`")"""
        waiter = self.start_acquire(OTHER_OWNER, "--wait", "30")

        held = self.wait_until_queued(waiter, OTHER_OWNER)
        self.assertEqual(("ios-simulator", "iOS 27.2"), (held["kind"], held["runtime"]))


if __name__ == "__main__":
    unittest.main()
