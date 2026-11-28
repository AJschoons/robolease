"""A reservation stays (006-reserve's D1, D2, D8): it is the maintainer's claim on a slot number, so
no command but `robolease-admin unreserve` removes it. Every command that saves the store writes it
back; nothing reaps it, not when its device leaves the listing nor when the spec loses its slot;
`robolease release` leaves it, and `robolease-admin release --force` on a reserved slot with no
lease exits 0, changes nothing, shuts nothing down and points at `unreserve`.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Suites that do not wait pin now to `CLOCK` (the clock seam);
the one that waits runs on the real clock, its waiter trying every 0.1 s (the wait-poll seam)."""
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, QUICK_POLL, LeaseTestCase, contents_of, device_id, lease, pid_evidence,
    reservation, row, sim, slot_entry,
)

AN_HOUR_AGO = CLOCK - 3600
THIRTEEN_HOURS_AGO = CLOCK - 13 * 3600


class StaysPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` and `<2>` listed and shut down; now = CLOCK; a listing that
    exits non-zero is retried with no wait."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def dead_lease_on_slot_1(self):
        """`session-def`'s lease on slot 1, recording a pid that is gone: every command reaps it and
        so saves the store."""
        return lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK)


# MARK: - R9 · every command that saves the store writes the reservation back as it was (D1, D2)

class SavedBesideADeadLease(StaysPool):
    """Slot 2 reserved 13 hours ago, longer than any lease's default time limit, with note
    `demo run`; `session-def`'s dead lease on slot 1 makes each command save."""

    def setUp(self):
        super().setUp()
        self.reserved = reservation(2, "demo run", THIRTEEN_HOURS_AGO)
        self.given_store(self.dead_lease_on_slot_1(), reservations=[self.reserved])

    def assertReapedAndKept(self):
        """Slot 1's dead lease is gone, so the store was saved, and the reservation is as it was."""
        self.assertEqual(([], [self.reserved]), (self.stored_leases_of(OTHER_OWNER), self.stored_reservations()))

    def test_keeps_the_reservation__when_status_saves_its_reap(self):
        """`status` saves the reap and writes the reservation back (row 19 "`status` … slot 1's dead lease is gone; the reservation unchanged"; D2 "Every save writes it back"; D1 "nothing reaps it")"""
        self.status()

        self.assertReapedAndKept()

    def test_keeps_the_reservation__when_acquire_saves_its_grant(self):
        """`acquire` saves its reap and its grant of slot 1, and keeps the reservation (row 19 "`acquire --owner session-abc`"; D2 "Every save writes it back")"""
        self.acquire(OWNER)

        self.assertReapedAndKept()

    def test_keeps_the_reservation__when_release_saves_its_reap(self):
        """`release` of an owner with no lease still reaps, and saves the reservation with it (row 19 "`release --owner session-abc`"; D2 "Every save writes it back"; D8 "`robolease release` … leave a reservation as it is")"""
        self.release(OWNER)

        self.assertReapedAndKept()

    def test_keeps_the_reservation__when_a_run_saves_its_grant_and_its_give_back(self):
        """a run saves on its reap, its grant and its give-back, and keeps the reservation each time (row 19 "`run -- <probe>`"; D2 "Every save writes it back")"""
        probe = self.given_probe()

        self.robolease_run("--", *probe.command())

        self.assertReapedAndKept()

    def test_keeps_the_reservation__when_robolease_admin_reap_saves(self):
        """`reap` drops the dead lease and never the reservation (row 19 "`robolease-admin reap`"; D1 "nothing reaps it")"""
        self.reap()

        self.assertReapedAndKept()

    def test_keeps_the_reservation__when_robolease_admin_converge_saves_its_reap(self):
        """`converge`'s dry run saves its reap and keeps the reservation (row 19 "`robolease-admin converge`"; D2 "Every save writes it back")"""
        self.converge()

        self.assertReapedAndKept()

    def test_keeps_the_reservation__when_release_force_of_slot_1_saves(self):
        """taking slot 1 back by force leaves slot 2's reservation (row 19 "`robolease-admin release --force --slot 1`"; D8 "`robolease-admin release --force` leave a reservation as it is")"""
        self.force_release(1)

        self.assertReapedAndKept()

    def test_keeps_the_reservation_through_an_acquire_and_its_release_and_ends_with_no_lease(self):
        """an `acquire` then its `release`, each saving, leave the reservation as it was after each and no lease at the end (row 20 "after each: the reservation unchanged; at the end no lease is stored"; D2) — two Whens, as the row states it"""
        self.acquire(OWNER)
        after_acquire = self.stored_reservations()

        self.release(OWNER)

        self.assertEqual(([self.reserved], [self.reserved], []),
                         (after_acquire, self.stored_reservations(), self.stored_leases()))


# MARK: - R10 · `robolease release` gives back the owner's leases and leaves the reservation (D2, D8)

class ReleaseBesideAReservation(StaysPool):
    """Slot 2 reserved; `session-abc` holds slot 1, `<1>` booted; no other lease."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2))
        self.reserved = reservation(2, "demo run", AN_HOUR_AGO)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), reservations=[self.reserved])

    def test_gives_back_slot_1_shutting_down_its_device_once_and_keeps_the_reservation__for_release_owner_session_abc(self):
        """the owner's lease goes and its device is shut down once; the reservation is no lease of theirs (row 21 "slot 1's lease gone, one shutdown, of slot 1's device; the reservation unchanged"; D8 "a reservation is none")"""
        result = self.release(OWNER)

        self.assertEqual((0, [], [device_id(1)], [self.reserved]),
                         (result.returncode, self.stored_leases(), self.shutdowns(), self.stored_reservations()),
                         result.stderr)

    def test_exits_0_changing_nothing_and_shutting_nothing_down__for_release_owner_session_abc_slot_2(self):
        """asking to release reserved slot 2 as `session-abc` finds no lease of theirs there and does nothing (row 22 "`release --owner session-abc --slot 2` … exit 0; the store unchanged; no shutdown"; D8 "it exits as it does today for an owner with nothing on that slot")"""
        before = contents_of(self.store_path)

        result = self.release(OWNER, "--slot", "2")

        self.assertEqual((0, before, []), (result.returncode, contents_of(self.store_path), self.shutdowns()),
                         result.stderr)

    def test_exits_0_changing_nothing_and_shutting_nothing_down__for_release_by_another_owner_slot_2(self):
        """an owner with nothing anywhere releasing reserved slot 2 does nothing (row 22 "`release --owner other-owner --slot 2` … exit 0; the store unchanged; no shutdown"; D8)"""
        before = contents_of(self.store_path)

        result = self.release(OTHER_OWNER, "--slot", "2")

        self.assertEqual((0, before, []), (result.returncode, contents_of(self.store_path), self.shutdowns()),
                         result.stderr)


# MARK: - R7 · a reservation outlives its device and its spec row (D1)

class DeviceLeftTheListing(StaysPool):
    """Slot 2 reserved; only `<1>` is listed now."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim("Example Sim 1", 1))
        self.reserved = reservation(2, "demo run", AN_HOUR_AGO)
        self.given_store(reservations=[self.reserved])

    def test_keeps_the_reservation__for_status_after_its_device_leaves_the_listing(self):
        """a reservation is not reaped as `vanished` — it is on the slot number, not the device (row 23 "`status` … the reservation unchanged"; D1 "It stands whatever the slot's device does: missing from the listing")"""
        self.status()

        self.assertEqual([self.reserved], self.stored_reservations())

    def test_keeps_the_reservation__for_acquire_after_its_device_leaves_the_listing(self):
        """`acquire`, which saves its grant of slot 1, keeps the reservation of the unlisted slot 2 (row 23 "`acquire --owner session-abc`"; D1 "nothing reaps it")"""
        self.acquire(OWNER)

        self.assertEqual([self.reserved], self.stored_reservations())

    def test_keeps_the_reservation__for_robolease_admin_reap_after_its_device_leaves_the_listing(self):
        """`reap` never takes a reservation for a missing device (row 23 "`robolease-admin reap`"; D1 "nothing reaps it")"""
        self.reap()

        self.assertEqual([self.reserved], self.stored_reservations())

    def test_shows_slot_2_reserved_with_no_device__in_status_json_after_its_device_leaves_the_listing(self):
        """the slot still reads `reserved`, with the listing's null device — not `missing` (row 23 and row 11 "`status --json` shows slot 2 `reserved` with null `device_id`"; D3 "it wins over every other state … its `device_id` and `booted` are the listing's")"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("reserved", None, None, "demo run", AN_HOUR_AGO),
                         (slot_entry(status, 2)["state"], slot_entry(status, 2)["device_id"],
                          slot_entry(status, 2)["booted"], slot_entry(status, 2)["note"],
                          slot_entry(status, 2)["reserved_at"]))


class SpecLostTheSlot(StaysPool):
    """Slot 2 reserved; the spec now has slot 1 only; `session-def`'s dead lease on slot 1 makes
    each command save."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.reserved = reservation(2, "demo run", AN_HOUR_AGO)
        self.given_store(self.dead_lease_on_slot_1(), reservations=[self.reserved])

    def test_shows_only_slot_1_and_keeps_the_reservation__for_status_json(self):
        """`status --json` shows the spec's one slot, reaps the dead lease, and keeps the reservation of the slot the spec lost (row 24 "exit 0; slot 1's dead lease is gone; `status --json` shows one slot; the reservation still stored"; A5 "stays stored, unshown by `status`, until `unreserve`")"""
        result, status = self.status_json()

        self.assertEqual((0, [1], [], [self.reserved]),
                         (result.returncode, [entry["slot"] for entry in status["slots"]], self.stored_leases(),
                          self.stored_reservations()), result.stderr)

    def test_reaps_the_dead_lease_and_keeps_the_reservation__for_robolease_admin_reap(self):
        """`reap` against the smaller spec keeps the reservation of the slot it lost (row 24 "`robolease-admin reap` … exit 0; slot 1's dead lease is gone; … the reservation still stored"; D1 "nothing reaps it")"""
        result = self.reap()

        self.assertEqual((0, [], [self.reserved]),
                         (result.returncode, self.stored_leases(), self.stored_reservations()), result.stderr)


# MARK: - R10 · `release --force` on a reserved slot with no lease changes nothing and names `unreserve` (D8)

class ForceReleaseOfAReservedSlot(StaysPool):
    """Slot 2 reserved, `<2>` booted, no lease anywhere."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(reservations=[reservation(2, "demo run", AN_HOUR_AGO)])
        self.store_before = contents_of(self.store_path)

    def assertLeftForUnreserve(self, result):
        """Exit 0, the store byte for byte as it was, no shutdown, and `unreserve` on standard
        output."""
        self.assertEqual((0, self.store_before, []), (result.returncode, contents_of(self.store_path), self.shutdowns()),
                         result.stderr)
        self.assertIn("unreserve", result.stdout)

    def test_changes_nothing_shuts_nothing_down_and_names_unreserve__for_release_force_slot_2(self):
        """a force release leaves the reservation and its running device, and says which verb takes it back (row 25 "exit 0; the reservation unchanged; no shutdown; standard output holds `unreserve`"; D8 "exits 0, changes nothing, shuts nothing down, and its output names `robolease-admin unreserve`")"""
        self.assertLeftForUnreserve(self.force_release(2))

    def test_changes_nothing_shuts_nothing_down_and_names_unreserve__for_release_force_slot_2_no_shutdown(self):
        """with `--no-shutdown` too (row 25 "the same with `--no-shutdown`"; D8)"""
        self.assertLeftForUnreserve(self.force_release(2, "--no-shutdown"))


# MARK: - R9 · a queued ticket is stored beside the reservation (D2)

class TicketBesideAReservation(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed; slot 1 held by `session-def`, alive under a time limit;
    slot 2 reserved; on the real clock, waiters trying every 0.1 s."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.reserved = reservation(2, "demo run", AN_HOUR_AGO)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER), reservations=[self.reserved])

    def test_stores_the_ticket_and_the_reservation__while_acquire_wait_10_is_queued(self):
        """joining the queue saves the store, and that save keeps the reservation (row 26 "the stored file holds the ticket and the reservation"; D2 "Every save writes it back")"""
        waiter = self.start_acquire(OWNER, "--wait", "10")

        self.wait_until_queued(waiter, OWNER)

        document = self.stored()
        self.assertEqual(([OWNER], [self.reserved]),
                         ([entry["owner"] for entry in document["waiters"]], document.get("reservations")))


if __name__ == "__main__":
    unittest.main()
