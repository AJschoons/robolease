"""`status` shows the queue (D20): `status --json` gains `waiting`, one entry per ticket in queue
order with `owner`, `devices`, `runtime` and `queued_at`; the text form gains one line per ticket
carrying the same four facts; a waiter changes no slot's `state`; with no spec, `waiting` is `[]`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with now pinned to CLOCK by the clock seam so the tickets the test
writes stay live. A ticket the test writes has no waiter behind it."""
import json
import unittest

from tests.lease_harness import CLOCK, LeaseTestCase, contents_of, lease, lines_naming, row, sim, ticket

# Written in this order; the queue's order, by `queued_at` then `ticket`, is RUN_WAITER, ABC_WAITER,
# GHI_WAITER: CLOCK - 20 first, then at CLOCK - 10 `a-0` before `b-2`.
GHI_WAITER = ticket("b-2", "session-ghi", devices=1, runtime="iOS 26.5", queued_at=CLOCK - 10)
RUN_WAITER = ticket("a-1", "run-4242", devices=2, runtime="iOS 27.2", queued_at=CLOCK - 20)
ABC_WAITER = ticket("a-0", "session-abc", devices=1, runtime="iOS 27.2", queued_at=CLOCK - 10)


class WaitingPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2 and slot 3 on iOS 26.5, listed; session-def holds slot 1; now =
    CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3", runtime="iOS 26.5")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3, runtime="iOS 26.5"))
        self.held = lease(1, "Example Sim 1", 1, clock=CLOCK)


# MARK: - R10 · status --json lists the queue under waiting, in queue order (D20)

class WaitingJson(WaitingPool):

    def test_shows_waiting_empty__for_status_json_with_no_ticket(self):
        """`waiting` is always there, `[]` for an empty queue (D20 "`status --json` gains `waiting`"; U2 "`waiting` is `[]` with no ticket")"""
        self.given_store(self.held)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], status.get("waiting"))

    def test_lists_owner_devices_runtime_and_queued_at_in_queue_order__for_three_tickets_stored_out_of_order(self):
        """the queue's order, not the file's, is who goes next; each entry carries exactly the four facts, with `kind` and `slot` — `ios-simulator` and null for a ticket stored without them (D20 "one entry per ticket in queue order with `owner`, `devices`, `runtime`, `queued_at`"; D18 "ordered by `queued_at`, then `ticket`"; robolease-013 D12, D13) (assumed Q3)"""
        self.given_store(self.held, waiters=[GHI_WAITER, RUN_WAITER, ABC_WAITER])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([
            {"owner": "run-4242", "devices": 2, "runtime": "iOS 27.2", "queued_at": CLOCK - 20,
             "kind": "ios-simulator", "slot": None},
            {"owner": "session-abc", "devices": 1, "runtime": "iOS 27.2", "queued_at": CLOCK - 10,
             "kind": "ios-simulator", "slot": None},
            {"owner": "session-ghi", "devices": 1, "runtime": "iOS 26.5", "queued_at": CLOCK - 10,
             "kind": "ios-simulator", "slot": None},
        ], status.get("waiting"))

    def test_shows_slot_2_free__while_a_ticket_wants_its_runtime(self):
        """a waiter is not a holder: the slot it speaks for is still `free`, and `waiting` explains a refusal (D20 "A waiter changes no slot's `state`")"""
        self.given_store(self.held, waiters=[ABC_WAITER])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["leased", "free", "free"], [entry["state"] for entry in status["slots"]])

    def test_prints_waiting_empty_and_exits_4_leaving_the_store__for_status_json_with_no_spec(self):
        """with no spec, status still stops before the store and prints the key empty (D20 "With no spec, `status` still stops before the store and prints `"waiting": []`")"""
        self.given_store(self.held, waiters=[ABC_WAITER])
        before = contents_of(self.store_path)

        result = self.robolease("status", "--json", "--spec", str(self.scratch / "absent.json"))

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual({"schema": 1, "source": "none", "slots": [], "reaped": [], "waiting": []},
                         json.loads(result.stdout))
        self.assertEqual(before, contents_of(self.store_path))


# MARK: - R10 · the text form has one line per ticket with the same four facts (D20)

class WaitingText(WaitingPool):

    def setUp(self):
        super().setUp()
        self.given_store(self.held, waiters=[GHI_WAITER, RUN_WAITER, ABC_WAITER])

    def line_of(self, text, owner):
        """The one line of `text` naming `owner`; fails when it is not exactly one."""
        lines = [line for line in text.splitlines() if owner in line]
        self.assertEqual(1, len(lines), text)
        return lines[0]

    def test_prints_one_line_with_2_devices_ios_27_2_and_its_queued_at__for_the_run_4242_ticket(self):
        """a person reading `status` sees who waits, for how many, on what, since when (D20 "The text form gains one line per ticket"; U2 "carrying the same four facts")"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        line = self.line_of(result.stdout, "run-4242")
        self.assertIn("iOS 27.2", line)
        self.assertIn(str(CLOCK - 20), line)
        self.assertNotEqual([], lines_naming(line, 2), line)

    def test_prints_one_line_with_1_device_ios_26_5_and_its_queued_at__for_the_session_ghi_ticket(self):
        """each ticket has its own line with its own facts (D20 "one line per ticket")"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        line = self.line_of(result.stdout, "session-ghi")
        self.assertIn("iOS 26.5", line)
        self.assertIn(str(CLOCK - 10), line)
        self.assertNotEqual([], lines_naming(line, 1), line)


if __name__ == "__main__":
    unittest.main()
