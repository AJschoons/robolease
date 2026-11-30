"""A bare request never gets an on-request slot (robolease-019 D3, D11; rows 4 to 12): `acquire`
and `run` with no `--slot` see only ordinary slots, for selection, for whether the pool could ever
meet them, for `run --devices N`, for the tickets ahead and for the lines of a refusal. A bare
request waits for a held ordinary slot and is refused at once when no ordinary slot could ever
meet it. The session-start hook's `acquire` is one.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Live waiters run on the real clock and try every 0.1 s."""
import json
import time
import unittest

from tests.lease_harness import (
    OTHER_OWNER, OWNER, QUICK_POLL, SPEC_VARIABLE, THIRD_OWNER, LeaseTestCase, OnRequestPool,
    lease, load_hook_script, on_request_row, row, sim,
)

AT_ONCE_SECONDS = 4
SHORT_WAIT = "5"
LONG_WAIT = "30"


class BarePool(OnRequestPool, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_wait_poll(QUICK_POLL)

    def held_by_b(self, *slots):
        return [lease(slot, "Example Sim %d" % slot, slot, owner=OTHER_OWNER) for slot in slots]

    def given_only_on_request_rows(self):
        """A spec of slots 12 and 13 alone, both on request and free (row 7's spec)."""
        self.given_spec([on_request_row(12, "Example Sim 12"), on_request_row(13, "Example Sim 13")])
        self.given_devices(sim("Example Sim 12", 12), sim("Example Sim 13", 13))

    def timed(self, call):
        began = time.monotonic()
        result = call()
        return result, time.monotonic() - began


# MARK: - Row 4 · ordinary slots held: exit 3, the on-request slots untouched and unnamed (D3)

class OrdinaryHeld(BarePool):

    def setUp(self):
        super().setUp()
        self.given_on_request_pool(booted=(12,))
        self.held = self.held_by_b(1, 2)
        self.given_store(*self.held)

    def test_exits_3_and_leases_nothing__for_a_bare_acquire_with_slot_12_free_and_booted(self):
        """a free on-request slot is not granted to a bare request — that slot is for whoever names it (D3; row 4)"""
        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual(self.held, self.stored_leases())

    def test_names_neither_example_sim_12_nor_slot_option__in_the_refusal(self):
        """the refusal lists no on-request slot and never suggests `--slot` — an agent told of a free slot would lease it (D3 "names no on-request slot and never offers `--slot`"; row 4)"""
        result = self.acquire(OWNER)

        self.assertNotIn("Example Sim 12", result.stderr)
        self.assertNotIn("--slot", result.stderr)


# MARK: - Row 5 · an ordinary free slot is granted over a booted on-request one (D3)

class OrdinaryOverBooted(BarePool):

    def test_leases_slot_1__when_slot_12_is_free_and_booted(self):
        """the base prefers a booted device, and still slot 1 is granted — the preference reads ordinary slots alone (D3 "Selection … read[s] ordinary slots alone"; row 5)"""
        self.given_on_request_pool(booted=(12,))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])


# MARK: - Row 6 · a bare waiter waits for the held ordinary slot (D3, A3)

class BareWaiter(BarePool):

    def setUp(self):
        super().setUp()
        self.given_on_request_pool()
        self.given_store(*self.held_by_b(1, 2))

    def test_holds_a_simulator_ticket_with_a_runtime_and_no_slot__while_a_bare_acquire_wait_waits(self):
        """the waiter queues as the base's bare request does: `ios-simulator`, a text runtime, no slot (D3, A3 (a); row 6)"""
        waiter = self.start_acquire(OWNER, "--wait", LONG_WAIT)

        held = self.wait_until_queued(waiter, OWNER)

        self.assertEqual(("ios-simulator", "iOS 27.2", False), (held.get("kind"), held.get("runtime"), "slot" in held))

    def test_is_granted_slot_1__when_b_releases_slot_1(self):
        """the waiter gets the ordinary slot once it is free (A3 (a) "It waits for the held ordinary slot"; row 6)"""
        waiter = self.start_acquire(OWNER, "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, OWNER)

        self.release(OTHER_OWNER, "--slot", "1")

        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        self.assertEqual(1, json.loads(self.output_of(waiter)[0])["slot"])


# MARK: - Rows 7, 8 · no ordinary slot could ever meet it: exit 3 at once, `--wait` or not (D3)

class NeverMet(BarePool):

    def test_exits_3_storing_nothing__for_a_bare_acquire_on_a_spec_of_on_request_slots_only(self):
        """a pool whose simulators are all on request answers a bare request with exit 3 — not 4, as the slots are listed (D3; row 7)"""
        self.given_only_on_request_rows()

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual(([], []), (self.stored_leases(), self.stored_tickets()))

    def test_exits_3_without_waiting_or_queueing__for_a_bare_acquire_wait_on_a_spec_of_on_request_slots_only(self):
        """waiting is pointless when no ordinary slot exists, so it returns at once with no ticket (D3 "at once with `--wait` too"; A3 (a); row 7)"""
        self.given_only_on_request_rows()

        result, seconds = self.timed(lambda: self.acquire(OWNER, "--wait", SHORT_WAIT))

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertEqual(([], []), (self.stored_leases(), self.stored_tickets()))

    def test_exits_3_without_waiting__for_runtime_ios_27_2_when_only_slot_12_carries_it(self):
        """a runtime only an on-request slot carries cannot be met by a bare request (D3 "can the pool ever meet it"; row 8)"""
        self.given_spec([row(1, "Example Sim 1", runtime="iOS 26.5"), on_request_row(12, "Example Sim 12")],
                        default_runtime="iOS 26.5")
        self.given_devices(sim("Example Sim 1", 1, runtime="iOS 26.5"), sim("Example Sim 12", 12))

        result, seconds = self.timed(lambda: self.acquire(OWNER, "--runtime", "iOS 27.2", "--wait", SHORT_WAIT))

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertEqual([], self.stored_leases())


# MARK: - Rows 9, 10 · `run` (D3)

class BareRun(BarePool):

    def test_exits_3_and_runs_nothing__for_run_with_ordinary_slots_held_and_on_request_free(self):
        """`run` is a bare request: with slots 1 and 2 held it is refused, slots 12 and 13 free (D3; row 9)"""
        self.given_on_request_pool()
        self.given_store(*self.held_by_b(1, 2))

        result = self.robolease_run("--", "/bin/echo", "ran")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertNotIn("ran", result.stdout)

    def test_runs_with_slots_1_and_2__for_run_devices_2_with_all_four_free(self):
        """two devices come from the two ordinary slots (D3 "the count for `run --devices N`"; row 10)"""
        self.given_on_request_pool()
        probe = self.given_probe()

        result = self.robolease_run("--devices", "2", "--", *probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("1,2", probe.device_variables()["ROBOLEASE_SLOTS"])

    def test_exits_3_at_once_leasing_nothing__for_run_devices_3_wait_with_all_four_free(self):
        """three devices are more than the two ordinary slots can ever give, so it does not wait (D3; row 10)"""
        self.given_on_request_pool()
        probe = self.given_probe()

        result, seconds = self.timed(lambda: self.robolease_run("--devices", "3", "--wait", SHORT_WAIT, "--",
                                                                *probe.command()))

        self.assertEqual((3, False), (result.returncode, probe.has_started()), result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertEqual([], self.stored_leases())


# MARK: - Row 11 · queued bare requests are served in order from ordinary slots (D3, D6)

class QueuedBare(BarePool):

    def test_grants_c_first_and_slot_12_to_neither__when_one_ordinary_slot_frees(self):
        """`c`, queued first, gets the freed ordinary slot; `a` keeps waiting and slot 12 stays free (D6 "a bare ticket … never holds back an on-request slot", D3; row 11)"""
        self.given_on_request_pool()
        self.given_store(*self.held_by_b(1, 2))
        first = self.start_acquire(THIRD_OWNER, "--wait", LONG_WAIT)
        self.wait_until_queued(first, THIRD_OWNER)
        second = self.start_acquire(OWNER, "--wait", SHORT_WAIT)
        self.wait_until_queued(second, OWNER)

        self.release(OTHER_OWNER, "--slot", "1")

        self.assertEqual(0, self.wait_for_exit(first), self.output_of(first)[1])
        self.assertEqual(1, json.loads(self.output_of(first)[0])["slot"])
        self.assertEqual(3, self.wait_for_exit(second), self.output_of(second)[1])
        self.assertEqual([], [entry for entry in self.stored_leases() if entry["slot"] in (12, 13)])


# MARK: - Row 12 · the session-start hook's acquire is a bare request (D11)

class HookLine(BarePool):

    def test_exits_3_storing_no_lease__for_the_hooks_acquire_line_on_a_spec_of_on_request_slots_only(self):
        """the line session start runs gets no on-request slot (D11 "The session-start hook's `acquire` is a bare request"; row 12)"""
        self.given_only_on_request_rows()
        argv = load_hook_script().acquire_line(OWNER, str(self.work), None, False)

        result = self.robolease(*argv[1:], env=self.env(**{SPEC_VARIABLE: str(self.spec_path)}))

        self.assertEqual((3, "acquire", []), (result.returncode, argv[1], self.stored_leases()), result.stderr)


if __name__ == "__main__":
    unittest.main()
