"""The queue, in a pool of three kinds (robolease-021 D10, D3, D6; U2 rows 26 to 31): a slot ticket
holds back its own slot and no other; a kind ticket for `android-emulator` holds back the ordinary
Android slots only, from kind requests and from slot requests for one of them; kinds never hold each
other back. Every `waiting` entry carries `kind` and `slot`. A stored ticket's or lease's `runtime`
is text exactly when its kind is `ios-simulator`; otherwise the store is unreadable, exit 5.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`, on `tests/three_kind_pool.py`'s pool
and the real clock. `c`'s ticket is stored, polled now, with nobody waiting behind it: it stays in
the queue for 30 s, longer than any test here."""
import unittest

from tests.lease_harness import (
    ANDROID_KIND, DEVICE_KIND, GONE_PID, KIND, device_ticket, emulator_record, now, slot_ticket, ticket,
)
from tests.three_kind_pool import (
    A, B, C, ThreeKindTestCase, android_kind_ticket, android_lease_on, android_slot_ticket, live_ticket_times,
    phone_lease, simulator_lease_on,
)


class QueuePool(ThreeKindTestCase):

    def granted_slot(self, result):
        self.assertEqual(0, result.returncode, result.stderr)
        return self.printed_lease(result)["slot"]


# MARK: - Row 26 · a slot ticket for slot 14 holds back slot 14 alone (D10)

class CQueuedForSlot14(QueuePool):
    """`c`'s slot ticket for slot 14; every slot free."""

    def setUp(self):
        super().setUp()
        self.given_store(waiters=[android_slot_ticket("t1", C, 14, **live_ticket_times())])

    def test_exits_3_leasing_nothing__for_a_acquire_slot_14(self):
        """`c` asked for slot 14 first — `a` does not jump the queue (D10 "A slot ticket holds back its own slot"; row 26)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual((3, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_leases_slot_11__for_a_acquire_kind_android_emulator(self):
        """slot 14's ticket holds back no ordinary Android slot (D10 "and no other"; row 26)"""
        self.assertEqual(11, self.granted_slot(self.acquire(A, "--kind", ANDROID_KIND)))


# MARK: - Row 27 · an Android kind ticket holds back ordinary Android slots, never slot 14 (D10)

class CQueuedForTheAndroidKind(QueuePool):
    """`c`'s kind ticket for `android-emulator`; slot 11 free, slot 12 held by `b`, its emulator running."""

    def setUp(self):
        super().setUp()
        self.given_store(self.held_android_lease(12, B), waiters=[android_kind_ticket("t1", C, **live_ticket_times())])

    def test_exits_3_leasing_nothing_for_a__for_a_acquire_slot_11(self):
        """`c` waits for an ordinary Android slot, so slot 11 is `c`'s next, even asked for by number (D10 "A kind ticket for `android-emulator` holds back ordinary Android slots"; 019's D6 "and from a later slot request for one of them"; row 27)"""
        result = self.acquire_slot(A, 11)

        self.assertEqual((3, []), (result.returncode, self.stored_leases_of(A)), result.stderr)

    def test_leases_slot_14__for_a_acquire_slot_14(self):
        """the kind ticket never holds back an on-request slot (D10 "holds back ordinary Android slots only"; row 27)"""
        self.assertEqual(14, self.granted_slot(self.acquire_slot(A, 14)))


# MARK: - Row 28 · an Android kind ticket holds back no simulator and no device (D10)

class CQueuedForTheAndroidKindWithAndroidHeld(QueuePool):
    """`c`'s kind ticket for `android-emulator`; slots 11 and 12 held by `b`, their emulators running."""

    def setUp(self):
        super().setUp()
        self.given_store(self.held_android_lease(11, B), self.held_android_lease(12, B),
                         waiters=[android_kind_ticket("t1", C, **live_ticket_times())])

    def test_leases_slot_1__for_a_bare_acquire(self):
        """a simulator request is not held back by an Android ticket (D10 "Kinds never hold each other back"; row 28)"""
        self.assertEqual(1, self.granted_slot(self.acquire(A)))

    def test_leases_slot_20__for_acquire_kind_ios_device(self):
        """a device request is not held back by an Android ticket (D10 "Kinds never hold each other back"; row 28)"""
        self.assertEqual(20, self.granted_slot(self.acquire(A, "--kind", DEVICE_KIND)))


# MARK: - Row 29 · a device ticket and a simulator ticket hold back no Android slot (D10) (assumed Q4)

class CQueuedForDeviceSlot20(QueuePool):
    """`c`'s slot ticket for device slot 20, which `b` holds."""

    def setUp(self):
        super().setUp()
        self.given_store(phone_lease(B), waiters=[device_ticket("t1", C, slot=20, **live_ticket_times())])

    def test_leases_slot_11__for_a_acquire_kind_android_emulator(self):
        """a device ticket holds back no Android slot (D10 "Kinds never hold each other back"; row 29)"""
        self.assertEqual(11, self.granted_slot(self.acquire(A, "--kind", ANDROID_KIND)))

    def test_leases_slot_14__for_a_acquire_slot_14(self):
        """nor slot 14 by number (D10; row 29) (assumed Q4)"""
        self.assertEqual(14, self.granted_slot(self.acquire_slot(A, 14)))


class CQueuedForASimulator(QueuePool):
    """`c`'s simulator kind ticket; slots 1 and 2 held by `b`."""

    def setUp(self):
        super().setUp()
        self.given_store(simulator_lease_on(1, B), simulator_lease_on(2, B),
                         waiters=[ticket("t1", C, **live_ticket_times())])

    def test_leases_slot_11__for_a_acquire_kind_android_emulator(self):
        """a simulator ticket holds back no Android slot (D10 "Kinds never hold each other back"; row 29) (assumed Q4)"""
        self.assertEqual(11, self.granted_slot(self.acquire(A, "--kind", ANDROID_KIND)))

    def test_leases_slot_14__for_a_acquire_slot_14(self):
        """nor slot 14 by number (D10; row 29)"""
        self.assertEqual(14, self.granted_slot(self.acquire_slot(A, 14)))


# MARK: - Row 30 · six tickets of three kinds beside four leases of three kinds (D3, D6)

class SixTicketsFourLeases(QueuePool):
    """Tickets, oldest first: a simulator kind ticket, a simulator slot ticket for slot 2, a device
    kind ticket, a device slot ticket for slot 20, an Android kind ticket and an Android slot ticket
    for slot 14, each its own owner's. Leases: slot 1 `held` by `b`, slot 20 `held` by `b`, slot 11
    `starting` 10 s ago by `b` with no emulator yet, slot 12 `releasing` 10 s ago by `c`, its emulator
    running."""

    def setUp(self):
        super().setUp()
        self.stamp = now()
        times = [{"queued_at": self.stamp - 6 + index, "polled_at": self.stamp} for index in range(6)]
        self.tickets = [
            ticket("t1", "waiter-1", **times[0]),
            slot_ticket("t2", "waiter-2", 2, **times[1]),
            device_ticket("t3", "waiter-3", **times[2]),
            device_ticket("t4", "waiter-4", slot=20, **times[3]),
            android_kind_ticket("t5", "waiter-5", **times[4]),
            android_slot_ticket("t6", "waiter-6", 14, **times[5]),
        ]
        self.given_store(
            simulator_lease_on(1, B), phone_lease(B),
            android_lease_on(11, B, state="starting", starting_at=self.stamp - 10),
            self.held_android_lease(12, C, state="releasing", releasing_at=self.stamp - 10),
            waiters=self.tickets)

    def test_lists_six_waiting_entries_each_with_its_kind_and_slot__for_status_json(self):
        """exit 0 and one `waiting` entry per ticket, each with `kind` and `slot` — null for a kind request (D6 "Every `waiting` entry … carries `slot`, null for a kind request"; D3; row 30)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        stamp = self.stamp
        self.assertEqual([
            {"owner": "waiter-1", "devices": 1, "runtime": "iOS 27.2", "queued_at": stamp - 6, "kind": KIND, "slot": None},
            {"owner": "waiter-2", "devices": 1, "runtime": "iOS 27.2", "queued_at": stamp - 5, "kind": KIND, "slot": 2},
            {"owner": "waiter-3", "devices": 1, "runtime": None, "queued_at": stamp - 4, "kind": DEVICE_KIND, "slot": None},
            {"owner": "waiter-4", "devices": 1, "runtime": None, "queued_at": stamp - 3, "kind": DEVICE_KIND, "slot": 20},
            {"owner": "waiter-5", "devices": 1, "runtime": None, "queued_at": stamp - 2, "kind": ANDROID_KIND, "slot": None},
            {"owner": "waiter-6", "devices": 1, "runtime": None, "queued_at": stamp - 1, "kind": ANDROID_KIND, "slot": 14},
        ], sorted(status["waiting"], key=lambda entry: entry["queued_at"]))


# MARK: - Row 31 · a runtime outside its kind makes the store unreadable (D3)

class RuntimeOutsideItsKind(QueuePool):

    def assertUnreadable(self, *leases, waiters=None):
        self.given_store(*leases, waiters=waiters)
        before = self.store_path.read_bytes()

        result = self.status()

        self.assertUnreadableStateError(result, self.store_path, before)

    def test_exits_5__for_a_stored_android_ticket_with_a_text_runtime(self):
        """an Android ticket's runtime is null — read loosely, a text runtime would be compared with simulator rows (D3 "A … ticket's `runtime` is text exactly when its kind is `ios-simulator` … outside that is the unreadable-store error, exit 5"; row 31)"""
        self.assertUnreadable(waiters=[ticket("t1", C, runtime="iOS 27.2", kind=ANDROID_KIND, **live_ticket_times())])

    def test_exits_5__for_a_stored_simulator_ticket_with_a_null_runtime(self):
        """a simulator ticket's runtime is text — a null one would read as some other kind (D3 "A kind is read from `kind`, never from a null `runtime`"; row 31)"""
        self.assertUnreadable(waiters=[ticket("t1", C, runtime=None, kind=KIND, **live_ticket_times())])

    def test_exits_5__for_a_stored_android_lease_with_a_text_runtime(self):
        """an Android lease's runtime is null (D3 "A lease's … `runtime` is text exactly when its kind is `ios-simulator`"; 010's D7; row 31)"""
        held = android_lease_on(11, B, emulator=emulator_record(GONE_PID))
        held["runtime"] = "iOS 27.2"

        self.assertUnreadable(held)


if __name__ == "__main__":
    unittest.main()
