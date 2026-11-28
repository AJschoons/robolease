"""No request is granted a reserved slot (006-reserve's D3, D7): `acquire` and `run` stand toward it
as toward a held slot. With too few free slots they exit 3, the refusal's line for the slot saying
`reserved` and never the note; another free slot is granted instead; and with `--wait` they queue
and are granted once `robolease-admin unreserve` frees it, or exit 3 when the wait runs out.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Suites that do not wait pin now to `CLOCK` (the clock seam);
suites that wait run on the real clock, their waiters trying every 0.1 s (the wait-poll seam)."""
import json
import time
import unittest

from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, QUICK_POLL, LeaseTestCase, contents_of, device_id, lease, reservation, row, sim,
    slot_lines_with,
)

AN_HOUR_AGO = CLOCK - 3600


class TwoSlotPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` and `<2>` listed and shut down."""

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))


class ClockedPool(TwoSlotPool):
    """`TwoSlotPool` with now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)


class WaitingPool(TwoSlotPool):
    """`TwoSlotPool` on the real clock; waiters try every 0.1 s."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)


# MARK: - R8 · a refusal shows a reserved slot as `reserved`, never its note (D3, D7)

class RefusedBesideAReservation(ClockedPool):
    """Slot 2 reserved with note `demo run`; slot 1 held by `session-def`, alive under a time limit."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK),
                         reservations=[reservation(2, "demo run", AN_HOUR_AGO)])

    def test_exits_3_showing_slot_2_as_reserved_on_its_line__for_acquire_on_a_full_pool(self):
        """the refused caller learns slot 2 is reserved, not free and not missing (row 14 "exit 3; standard error's line for slot 2 holds `reserved`"; D3 "the slot lines of a refusal"; D7 "`acquire` and `run` exit 3 when the free slots are too few")"""
        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(result.stderr, 2, "reserved"), result.stderr)

    def test_shows_neither_the_note_nor_held_by_for_slot_2__in_acquires_refusal(self):
        """the note is the maintainer's text, kept off a line every agent reads on a full pool, and the slot is not shown as an agent's (row 14 "standard error holds neither `demo run` nor a `held by` for slot 2"; D3 "A refusal's slot line carries `reserved` and never the note")"""
        result = self.acquire(OWNER)

        self.assertNotIn("demo run", result.stderr)
        self.assertEqual([], slot_lines_with(result.stderr, 2, "held by"), result.stderr)

    def test_leaves_the_store_as_it_was__when_acquire_is_refused_beside_a_reservation(self):
        """a refusal writes nothing — neither the reservation nor slot 1's lease moves (row 14 "the store unchanged")"""
        before = contents_of(self.store_path)

        self.acquire(OWNER)

        self.assertEqual(before, contents_of(self.store_path))


# MARK: - R8 · another free slot is granted instead, a booted reserved one notwithstanding (D7)

class GrantedBesideAReservation(ClockedPool):

    def test_grants_shut_down_slot_1__when_booted_slot_2_is_reserved(self):
        """the booted slot a request would prefer is passed over because it is reserved (row 15 "exit 0 with slot 1"; D7 "No request is granted a reserved slot")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(reservations=[reservation(2, "demo run", AN_HOUR_AGO)])

        result = self.acquire(OWNER)

        self.assertEqual((0, 1), (result.returncode, self.printed_lease(result)["slot"]), result.stderr)


class RunBesideAReservation(ClockedPool):
    """Slot 1 reserved; slot 2 free."""

    def setUp(self):
        super().setUp()
        self.given_store(reservations=[reservation(1, None, AN_HOUR_AGO)])

    def test_exits_3_and_never_starts_the_probe__for_run_devices_2(self):
        """two asked and one free: the reserved slot does not make up the second (row 16 "first: exit 3, the probe never started"; D7 "`acquire` and `run` exit 3 when the free slots are too few")"""
        probe = self.given_probe()

        result = self.robolease_run("--devices", "2", "--", *probe.command())

        self.assertEqual((3, False), (result.returncode, probe.has_started()), result.stderr)

    def test_hands_the_probe_slot_2s_device__for_run_devices_1(self):
        """a bare run is given the free slot 2, not reserved slot 1 (row 16 "second: the probe sees slot 2's id"; D7)"""
        probe = self.given_probe()

        result = self.robolease_run("--", *probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(device_id(2), probe.device_variables()["ROBOLEASE_DEVICE_ID"])


# MARK: - R8 · `--wait` waits for a reserved slot as for a held one (D7)

class WaitBehindReservations(WaitingPool):
    """Both slots reserved."""

    def setUp(self):
        super().setUp()
        self.given_store(reservations=[reservation(1), reservation(2)])

    def test_grants_slot_2_and_leaves_no_ticket_and_slot_1_reserved__when_unreserve_frees_slot_2(self):
        """a queued `acquire --wait` is granted the slot `unreserve` frees, and only that one (row 17 "the `acquire` exits 0 with slot 2; no ticket left; slot 1 still reserved"; D7 "with `--wait` they queue and are granted once `unreserve` frees it")"""
        waiter = self.start_acquire(OWNER, "--wait", "10")
        self.wait_until_queued(waiter, OWNER)

        self.assertEqual(0, self.unreserve("--slot", "2").returncode)

        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        printed = json.loads(self.output_of(waiter)[0])
        self.assertEqual((2, OWNER), (printed["slot"], printed["owner"]))
        self.assertEqual(([], [reservation(1)]), (self.stored_tickets(), self.stored_reservations()))

    def test_exits_3_after_the_wait_leaving_no_ticket_and_both_reservations__for_acquire_wait_1(self):
        """a reserved pool is waited on, not refused at once, and the wait's end touches no reservation (row 18 "exit 3 after the wait; no ticket left; both reservations unchanged"; D7 "Chosen over refusing at once, as a `missing` device is")"""
        started = time.monotonic()

        result = self.acquire(OWNER, "--wait", "1")

        waited = time.monotonic() - started
        self.assertEqual(3, result.returncode, result.stderr)
        self.assertGreaterEqual(waited, 1)
        self.assertEqual(([], [reservation(1), reservation(2)]), (self.stored_tickets(), self.stored_reservations()))


if __name__ == "__main__":
    unittest.main()
