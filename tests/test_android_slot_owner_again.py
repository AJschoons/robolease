"""The owner asks again, on Android (robolease-021 D9; U2 rows 19 to 25): a slot request for an
Android slot its owner holds renews that lease, and 010's D13 then applies: an emulator provably
gone is started again on the same slot; a `starting` lease not abandoned is exit 3 naming the slot,
with `--wait` too and with no ticket. A slot request never removes another lease, of any kind. A
kind request never renews, moves or counts a lease on an on-request slot.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`, on `tests/three_kind_pool.py`'s
pool. Now is the clock seam, `CLOCK`, and every stored lease was renewed a minute before it, so a
renewal is seen as `renewed_at` moving from `CLOCK - 60` to `CLOCK`."""
import time
import unittest

from tests.fake_android import EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE
from tests.fake_xcrun import DEVICE_LIST
from tests.lease_harness import ANDROID_KIND, CLOCK, GONE_PID, emulator_record, lines_naming
from tests.three_kind_pool import (
    A, AT_ONCE_SECONDS, SHORT_WAIT, ThreeKindTestCase, android_lease_on, emulator_arguments, phone_lease,
    simulator_lease_on,
)

# Every stored lease's `acquired_at` and `renewed_at`: a minute before now.
EARLIER = CLOCK - 60
STOPS = (SNAPSHOT_SAVE, EMU_KILL, KILL_SERVER)


class AsksAgainPool(ThreeKindTestCase):
    """The pool, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)

    def held_on(self, slot, owner=A):
        """`owner`'s held lease on Android slot `slot`, its emulator running, renewed at `EARLIER`."""
        return self.held_android_lease(slot, owner, clock=CLOCK)

    def stop_calls(self):
        """Every save, `emu kill` and `kill-server` the tool sent."""
        return [call for call in self.android.adb_calls() if call["operation"] in STOPS]


# MARK: - Row 19 · the holder's slot request renews its lease and starts nothing (D9)

class HolderOfSlot14AsksAgain(AsksAgainPool):
    """`a` holds slot 14, its emulator running."""

    def setUp(self):
        super().setUp()
        self.given_store(self.held_on(14))

    def test_prints_the_same_acquired_at_and_renewed_at_now__for_acquire_slot_14(self):
        """the printed lease keeps `acquired_at` and is renewed now — a slot request for a held slot renews it (D9 "A slot request for a slot its owner holds renews that lease"; row 19)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((14, EARLIER, CLOCK), (printed["slot"], printed["acquired_at"], printed["renewed_at"]))

    def test_starts_no_emulator__for_acquire_slot_14(self):
        """no `emulator -avd` call — a second start of one AVD is fatal (010's D13; row 19)"""
        self.acquire_slot(A, 14)

        self.assertEqual([], self.android.emulator_starts())


# MARK: - Row 20 · its emulator provably gone: started again on the same slot (D9, 010's D13)

class HolderOfSlot14WhoseEmulatorIsGone(AsksAgainPool):
    """`a` holds slot 14; its recorded emulator pid, 999999, is gone."""

    def setUp(self):
        super().setUp()
        self.given_store(android_lease_on(14, A, emulator=emulator_record(GONE_PID), clock=CLOCK))

    def test_starts_slot_14s_emulator_once__for_acquire_slot_14(self):
        """exactly one start, `-avd Example_AVD_4 -port 5606` — the owner keeps its slot after a crash (D9 "emulator provably gone → started again on the same slot"; row 20)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([emulator_arguments(14)], [call["argv"] for call in self.android.emulator_starts()])

    def test_prints_the_new_emulators_pid_and_the_same_acquired_at__for_acquire_slot_14(self):
        """the printed lease records the emulator just started and keeps `acquired_at` (D9; 010's D13 "renews it"; row 20)"""
        result = self.acquire_slot(A, 14)

        printed = self.printed_lease(result)
        self.assertEqual((14, self.started_emulator_pid(), EARLIER),
                         (printed["slot"], printed["emulator"]["pid"], printed["acquired_at"]))


# MARK: - Row 21 · its own start under way: exit 3, never a ticket (D9)

class HolderOfSlot14WhileItStarts(AsksAgainPool):
    """`a`'s lease on slot 14 is `starting`, 10 s old, its emulator running."""

    def setUp(self):
        super().setUp()
        pid = self.given_emulator_on(14)
        self.given_store(android_lease_on(14, A, emulator=emulator_record(pid), state="starting",
                                          starting_at=CLOCK - 10, acquired_at=CLOCK - 10, renewed_at=CLOCK - 10))

    def test_exits_3_naming_slot_14_with_no_ticket_and_no_android_call__for_acquire_slot_14(self):
        """exit 3, standard error naming slot 14, nothing queued and nothing started — the owner's other start is still under way (D9 "`starting` and not abandoned → exit 3 naming the slot"; row 21). Declared guard: without the still-starting check the starting slot is refused as exhausted, also exit 3; it protects against the owner being granted or starting its own starting slot again."""
        result = self.acquire_slot(A, 14)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertTrue(lines_naming(result.stderr, 14), result.stderr)
        self.assertEqual(([], []), (self.stored_tickets(), self.android_calls()))

    def test_exits_3_at_once_with_no_ticket_and_no_android_call__for_acquire_slot_14_wait_5(self):
        """`--wait` does not queue the owner behind its own start (D9 "with `--wait` too and with no ticket: an owner never queues behind its own start"; row 21)"""
        began = time.monotonic()
        result = self.acquire_slot(A, 14, "--wait", SHORT_WAIT)
        seconds = time.monotonic() - began

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertTrue(lines_naming(result.stderr, 14), result.stderr)
        self.assertEqual(([], []), (self.stored_tickets(), self.android_calls()))


# MARK: - Rows 22, 24 · a slot request never removes another lease, of any kind (D9)

class HolderOfSlot11AsksForSlot14(AsksAgainPool):
    """`a` holds slot 11, taken by a kind request, its emulator `self.pid` running."""

    def setUp(self):
        super().setUp()
        self.mine = self.held_on(11)
        self.pid = self.mine["emulator"]["pid"]
        self.given_store(self.mine)

    def test_holds_slots_11_and_14__after_acquire_slot_14(self):
        """slot 14 is granted beside slot 11 (D9 "slot N is granted beside whatever the owner holds, of any kind"; row 22)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([11, 14], self.stored_slots_of(A))

    def test_leaves_slot_11s_emulator_running_with_no_stop_call__for_acquire_slot_14(self):
        """no save, `emu kill` or `kill-server` is sent and slot 11's emulator still runs — a move would end the owner's device (D9 "A slot request never removes another lease"; row 22). Declared guard against a slot request that gives the owner's other Android lease back, stopping its emulator."""
        self.acquire_slot(A, 14)

        self.assertEqual(([], True), (self.stop_calls(), self.android.is_running(self.pid)))


class HolderOfASimulatorAndADeviceAsksForSlot14(AsksAgainPool):
    """`a` holds slot 1 and slot 20."""

    def setUp(self):
        super().setUp()
        self.given_store(simulator_lease_on(1, A, clock=CLOCK), phone_lease(A, clock=CLOCK))

    def test_holds_slots_1_14_and_20__after_acquire_slot_14(self):
        """slot 14 is granted beside a simulator and a device (D9 "of any kind"; row 24)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 14, 20], self.stored_slots_of(A))

    def test_shuts_nothing_down_and_calls_devicectl_only_to_list__for_acquire_slot_14(self):
        """no `simctl shutdown`, and no `devicectl` call but a listing — nothing of the other two leases is ended (D9; D12 "the only `devicectl` argument lists are 013's D4 and D7"; row 24). Declared guard against a slot request that gives the owner's simulator or device lease back."""
        self.acquire_slot(A, 14)

        self.assertEqual([], self.shutdowns())
        self.assertEqual([], [operation for operation in self.devicectl_operations() if operation != DEVICE_LIST])


# MARK: - Row 23 · a kind request never renews or counts a lease on an on-request slot (D9)

class HolderOfSlot14OnlyMakesAKindRequest(AsksAgainPool):
    """`a` holds slot 14 only, its emulator running."""

    def setUp(self):
        super().setUp()
        self.given_store(self.held_on(14))

    def test_leases_and_starts_slot_11__for_acquire_kind_android_emulator(self):
        """the kind request is a new request among the ordinary slots: slot 11, started (D9 "an owner holding only such a lease makes a new request among the ordinary slots"; row 23)"""
        result = self.acquire(A, "--kind", ANDROID_KIND)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((11, [emulator_arguments(11)]),
                         (self.printed_lease(result)["slot"], [call["argv"] for call in self.android.emulator_starts()]))

    def test_holds_11_and_14_with_slot_14_not_renewed__after_acquire_kind_android_emulator(self):
        """`a` holds both, and slot 14's `renewed_at` is as it was — renewing it would hand an on-request lease to a request that named no slot (D9 "A kind request never renews, moves or counts a lease on an on-request slot"; row 23)"""
        self.acquire(A, "--kind", ANDROID_KIND)

        self.assertEqual([11, 14], self.stored_slots_of(A))
        self.assertEqual(EARLIER, self.stored_lease_on(14)["renewed_at"])


# MARK: - Row 25 · the holder of slot 11 asks again, by slot and by kind (D9)

class HolderOfSlot11AsksAgain(AsksAgainPool):
    """`a` holds slot 11, taken by a kind request, its emulator running."""

    def setUp(self):
        super().setUp()
        self.given_store(self.held_on(11))

    def assertRenewedSlot11(self, result):
        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((11, EARLIER, CLOCK), (printed["slot"], printed["acquired_at"], printed["renewed_at"]))
        self.assertEqual(([11], []), ([entry["slot"] for entry in self.stored_leases()], self.android.emulator_starts()))

    def test_prints_slot_11_renewed_with_one_lease_and_no_start__for_acquire_slot_11(self):
        """a slot request for the slot it holds renews that one lease (D9 "A slot request for a slot its owner holds renews that lease"; row 25)"""
        self.assertRenewedSlot11(self.acquire_slot(A, 11))

    def test_prints_slot_11_renewed_with_one_lease_and_no_start__for_acquire_kind_android_emulator(self):
        """a kind request renews the ordinary Android lease the owner holds, as 010 built (010's D13; row 25)"""
        self.assertRenewedSlot11(self.acquire(A, "--kind", ANDROID_KIND))


if __name__ == "__main__":
    unittest.main()
