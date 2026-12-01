"""A kind request never gets an on-request Android slot (robolease-021 D8; U2 rows 4 to 8):
`acquire` and `run` with `--kind android-emulator` and no `--slot` see only ordinary Android slots,
for selection, for whether the pool could ever meet them, for `run --devices N`, for the tickets
ahead and for the lines of a refusal. Whether the Android listing is known still reads every Android
slot (exit 4). A spec whose Android rows are all on request answers the kind with exit 3, at once
with `--wait` too, and starts nothing.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`, on `tests/three_kind_pool.py`'s pool
and the real clock. Waiters try every 0.1 s; the start, `adb`, stop and exit-wait limits are short."""
import json
import time
import unittest

from tests.fake_android import LIST_AVDS
from tests.lease_harness import ANDROID_KIND, STEP_WAIT, android_row, device_row, row
from tests.three_kind_pool import (
    A, AT_ONCE_SECONDS, AVD_4, B, LETTERED, LONG_WAIT, SHORT_WAIT, SIM_1, SIM_2, ThreeKindTestCase,
)


def rows_with_only_slot_14():
    """Row 6's spec: the pool without slots 11 and 12, so its only Android row is slot 14, on request."""
    return [row(1, SIM_1), row(2, SIM_2), android_row(14, AVD_4, 5606, 5704, on_request=True),
            device_row(udid=LETTERED)]


def timed(call):
    began = time.monotonic()
    result = call()
    return result, time.monotonic() - began


# MARK: - Row 4 · ordinary Android slots held: exit 3, slot 14 untouched and unnamed (D8)

class OrdinaryAndroidHeld(ThreeKindTestCase):
    """`b` holds slots 11 and 12, their emulators running; slot 14 is free."""

    def setUp(self):
        super().setUp()
        self.held = [self.held_android_lease(11, B), self.held_android_lease(12, B)]
        self.given_store(*self.held)

    def test_exits_3_and_leaves_slot_14_free__for_acquire_kind_android_emulator(self):
        """a free on-request Android slot is not granted to a kind request — that slot is for whoever names it (D8 "A kind request for `android-emulator` sees only ordinary Android slots: selection"; row 4)"""
        result = self.acquire(A, "--kind", ANDROID_KIND)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertIsNone(self.stored_lease_on(14))

    def test_makes_no_android_call__for_acquire_kind_android_emulator(self):
        """no `emulator -avd` and no `adb` call — a refused request starts nothing (D8 "starts nothing"; row 4 "no Android call")"""
        self.acquire(A, "--kind", ANDROID_KIND)

        self.assertEqual([], self.android_calls())

    def test_names_neither_example_avd_4_nor_slot_option__in_the_refusal(self):
        """the refusal lists no on-request slot and never offers `--slot` — an agent told of a free slot would lease it (D8 "A refusal of a kind request names no on-request slot and never offers `--slot`"; row 4). Declared guard: no compiling edit to the selection reddens it, since a grant prints no refusal; it protects a refusal that lists the on-request slot."""
        result = self.acquire(A, "--kind", ANDROID_KIND)

        self.assertNotIn(AVD_4, result.stderr)
        self.assertNotIn("--slot", result.stderr)


# MARK: - Row 5 · a kind waiter waits for an ordinary Android slot (D8, D10)

class KindWaiter(ThreeKindTestCase):
    """Row 4's pool: `b` holds slots 11 and 12, their emulators running; slot 14 is free."""

    def setUp(self):
        super().setUp()
        self.given_store(self.held_android_lease(11, B), self.held_android_lease(12, B))

    def test_holds_an_android_ticket_with_null_runtime_and_no_slot__while_acquire_kind_android_emulator_waits(self):
        """the ticket is `android-emulator`, runtime null, slot null — a ticket naming slot 14 would hold back its own slot only (D10 "A kind ticket for `android-emulator`"; D3 "A … ticket's `runtime` is … null for … `android-emulator`"; D6 "null for a kind request"; row 5) (assumed Q2)"""
        waiter = self.start_acquire(A, "--kind", ANDROID_KIND, "--wait", LONG_WAIT)

        held = self.wait_until_queued(waiter, A)

        self.assertEqual((ANDROID_KIND, None, None), (held.get("kind"), held.get("runtime"), held.get("slot")))

    def test_grants_and_starts_slot_11__when_b_releases_slot_11(self):
        """the waiter is granted slot 11, held on an emulator it started, once `b` gives it back — slot 14 free all along is not its to take (D8; D10 "granted and started when the slot frees"; 010's D8; row 5) (assumed Q3)"""
        waiter = self.start_acquire(A, "--kind", ANDROID_KIND, "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, A)

        released = self.release(B, "--slot", "11")

        self.assertEqual(0, released.returncode, released.stderr)
        self.assertEqual(0, self.wait_for_exit(waiter, timeout=STEP_WAIT), self.output_of(waiter))
        granted = json.loads(self.output_of(waiter)[0])
        self.assertEqual((11, A, "held", 1), (granted["slot"], granted["owner"], granted["state"], len(self.starts_of(11))))
        self.assertTrue(self.android.is_running(granted["emulator"]["pid"]))


# MARK: - Rows 6, 7 · no ordinary Android slot: exit 3 at once, or 4 when the listing is unknown (D8)

class OnlyAnOnRequestAndroidRow(ThreeKindTestCase):
    """Row 6's spec: slots 1, 2, 14 (on request) and 20; `Example_AVD_4` listed."""

    def setUp(self):
        super().setUp()
        self.given_three_kind_pool(rows=rows_with_only_slot_14(), avds=(AVD_4,))

    def test_exits_3_with_no_ticket_no_lease_and_no_android_call__for_acquire_kind_android_emulator(self):
        """a pool whose Android rows are all on request can never meet the kind (D8 "a spec whose Android rows are all on request answers `--kind android-emulator` with exit 3 … and starts nothing"; row 6)"""
        result = self.acquire(A, "--kind", ANDROID_KIND)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(([], [], []), (self.stored_tickets(), self.stored_leases(), self.android_calls()))

    def test_exits_3_at_once_with_no_ticket_no_lease_and_no_android_call__for_acquire_kind_android_emulator_wait_5(self):
        """`--wait 5` does not wait for what can never come (D8 "at once with `--wait` too"; row 6)"""
        result, seconds = timed(lambda: self.acquire(A, "--kind", ANDROID_KIND, "--wait", SHORT_WAIT))

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertEqual(([], [], []), (self.stored_tickets(), self.stored_leases(), self.android_calls()))

    def test_exits_4__for_acquire_kind_android_emulator_when_list_avds_exits_1(self):
        """with the Android listing unknown it is exit 4 — whether the listing is known still reads every Android slot (D8 "One thing still reads every Android slot: whether the Android listing is known (010's D6, exit 4)"; row 7)"""
        self.android.set_exit(LIST_AVDS, 1)

        result = self.acquire(A, "--kind", ANDROID_KIND)

        self.assertEqual(4, result.returncode, result.stderr)


# MARK: - Row 8 · `run --devices N` counts ordinary Android slots alone (D8)

class RunCountsOrdinarySlots(ThreeKindTestCase):

    def test_runs_with_slots_11_and_12__for_run_kind_android_emulator_devices_2(self):
        """two devices are the two ordinary Android slots (D8 "the count for `run --devices N`"; row 8)"""
        result = self.robolease_run("--kind", ANDROID_KIND, "--devices", "2", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("11,12", self.probe.device_variables()["ROBOLEASE_SLOTS"])

    def test_exits_3_at_once_starting_nothing__for_run_kind_android_emulator_devices_3_wait_5(self):
        """three devices are more than the ordinary Android slots, so the run is refused at once, its command never run and no emulator started — slot 14 is no third (D8 "the count for `run --devices N`", "can the pool ever meet it"; row 8)"""
        result, seconds = timed(lambda: self.robolease_run("--kind", ANDROID_KIND, "--devices", "3", "--wait", SHORT_WAIT,
                                                           "--", *self.probe.command()))

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertEqual((False, [], []), (self.probe.has_started(), self.android.emulator_starts(), self.stored_leases()))


if __name__ == "__main__":
    unittest.main()
