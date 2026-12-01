"""A slot request reaches an Android slot (robolease-021 D7, D10, D11; U2 rows 9 to 18): `--slot N`
on an `android-emulator` slot, on request or not, takes the slot's kind, starts its emulator by
010's D8 and prints 010's Android lease. Its usage errors are exit 2 with the store unchanged and no
Android call. A slot held, starting or reserved is exit 3, and with `--wait` the request queues with
a ticket of kind `android-emulator`, slot N, runtime null, and is granted and started when the slot
frees. A slot whose AVD is not listed is exit 3 at once, and exit 4 when the Android listing is
unknown. A failed start is exit 6, not retried by `--wait`; a signal during the start is 128 + N.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
with the fake `xcrun`, the fake `ps` and the fake SDK, set up by `tests/lease_harness.py`, on
`tests/three_kind_pool.py`'s pool and the real clock. Waiters try every 0.1 s; D8's poll is 0.05 s."""
import json
import signal
import time
import unittest

from tests.fake_android import BOOT_COMPLETED, KILL_SERVER, LIST_AVDS, POLLS, START_SERVER
from tests.lease_harness import (
    ANDROID_KIND, ANDROID_LEASE_KEYS, STEP_WAIT, calls_in_short, lines_naming, reservation, slot_lines_with,
)
from tests.three_kind_pool import (
    A, AT_ONCE_SECONDS, AVD_1, AVD_2, AVD_4, B, LONG_WAIT, SHORT_WAIT, ThreeKindTestCase, emulator_arguments,
)


def timed(call):
    began = time.monotonic()
    result = call()
    return result, time.monotonic() - began


# MARK: - Row 9 · `--slot 14` starts slot 14's emulator and prints 010's lease (D7)

class GrantBySlot14(ThreeKindTestCase):

    def position_of(self, predicate):
        """The index in the SDK's call record of the first call the tool made that `predicate` holds for."""
        calls = self.android.calls()
        found = [index for index, call in enumerate(calls) if not call.get("given") and predicate(call)]
        self.assertTrue(found, calls)
        return found[0]

    def test_starts_server_5704_first_then_the_emulator_then_the_polls__for_acquire_slot_14(self):
        """the first `adb` call is `-P 5704 start-server`, before the emulator, and every poll comes after the emulator — the slot's own server, then its device, then usable (D7 "It starts the emulator by 010's D8"; 010's D8 "in this order"; row 9)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual(0, result.returncode, result.stderr)
        first = self.android.adb_calls()[0]
        self.assertEqual((START_SERVER, "5704", None), (first["operation"], first["port"], first["serial"]))
        started_at = self.position_of(lambda call: call["operation"] == "start")
        self.assertLess(self.position_of(lambda call: call["tool"] == "adb"), started_at)
        self.assertTrue(all(index > started_at for index, call in enumerate(self.android.calls())
                            if call["tool"] == "adb" and call["operation"] in POLLS), self.android.calls())

    def test_starts_example_avd_4_on_port_5606_with_adb_server_port_5704__for_acquire_slot_14(self):
        """one start, `-avd Example_AVD_4 -port 5606 -no-window -no-audio` with `ANDROID_ADB_SERVER_PORT=5704` — another port or server would collide with another slot (010's D8; row 9)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual(0, result.returncode, result.stderr)
        starts = self.android.emulator_starts()
        self.assertEqual([(emulator_arguments(14), "5704")],
                         [(call["argv"], call["env"]["ANDROID_ADB_SERVER_PORT"]) for call in starts])

    def test_prints_010s_android_lease_keys_on_slot_14_serial_emulator_5606__for_acquire_slot_14(self):
        """the printed lease has exactly 010's Android lease keys, `slot` 14, `kind` `android-emulator`, `serial` `emulator-5606`, `held` — a simulator lease here would hide the serial (D7 "prints 010's Android lease"; 010's D7; row 9)"""
        result = self.acquire_slot(A, 14)

        printed = self.printed_lease(result)
        self.assertEqual((ANDROID_LEASE_KEYS, 14, ANDROID_KIND, "emulator-5606", 5704, "held"),
                         (set(printed), printed["slot"], printed["kind"], printed["serial"], printed["adb_server_port"],
                          printed["state"]))

    def test_stores_the_printed_lease_held__for_acquire_slot_14(self):
        """the store holds the lease it printed, `held` (010's D8 "the lease becomes `held` and is printed"; row 9)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual([self.printed_lease(result)], self.stored_leases())


# MARK: - Row 10 · an ordinary Android slot by number, and `--kind android-emulator` beside `--slot` (D7)

class GrantByAndroidSlot(ThreeKindTestCase):

    def test_leases_and_starts_slot_11__for_acquire_slot_11(self):
        """an ordinary Android slot can be named too (D7 "`--slot N` reaches an Android slot"; row 10)"""
        result = self.acquire_slot(A, 11)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((11, [emulator_arguments(11)]),
                         (self.printed_lease(result)["slot"], [call["argv"] for call in self.android.emulator_starts()]))

    def test_leases_and_starts_slot_14__for_acquire_kind_android_emulator_slot_14(self):
        """`--kind` naming the slot's own kind is allowed (D7 "`--kind android-emulator` beside `--slot` on an Android slot is allowed"; row 10)"""
        result = self.acquire(B, "--kind", ANDROID_KIND, "--slot", "14")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((14, [emulator_arguments(14)]),
                         (self.printed_lease(result)["slot"], [call["argv"] for call in self.android.emulator_starts()]))


# MARK: - Row 11 · the usage errors of `--slot` on an Android slot (D7)

class SlotUsage(ThreeKindTestCase):
    """An empty store, all free."""

    def setUp(self):
        super().setUp()
        self.given_store()

    def assertUsageError(self, *arguments):
        before = self.store_snapshot()

        result = self.acquire(A, *arguments)

        self.assertEqual((2, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual(before, self.store_snapshot())
        self.assertEqual([], self.android_calls())

    def test_exits_2_changing_nothing__for_slot_14_with_runtime(self):
        """`--runtime` means nothing for an AVD (D7 "Exit 2 … with `--runtime`"; row 11)"""
        self.assertUsageError("--slot", "14", "--runtime", "iOS 27.2")

    def test_exits_2_changing_nothing__for_kind_ios_simulator_slot_14(self):
        """`--kind` naming another kind than the slot's (D7 "with `--kind` naming another kind than the slot's"; row 11)"""
        self.assertUsageError("--kind", "ios-simulator", "--slot", "14")

    def test_exits_2_changing_nothing__for_kind_ios_device_slot_14(self):
        """`--kind ios-device` on an Android slot (D7; row 11)"""
        self.assertUsageError("--kind", "ios-device", "--slot", "14")

    def test_exits_2_changing_nothing__for_kind_android_emulator_slot_1(self):
        """`--kind android-emulator` on a simulator slot (D7; row 11)"""
        self.assertUsageError("--kind", ANDROID_KIND, "--slot", "1")

    def test_exits_2_changing_nothing__for_kind_android_emulator_slot_20(self):
        """`--kind android-emulator` on a device slot (D7; row 11)"""
        self.assertUsageError("--kind", ANDROID_KIND, "--slot", "20")


# MARK: - Row 12 · slot 14 held by another owner: exit 3, and queued under `--wait` (D7, D10)

class Slot14HeldByB(ThreeKindTestCase):
    """`b` holds slot 14, its emulator running."""

    def setUp(self):
        super().setUp()
        self.theirs = self.held_android_lease(14, B)
        self.given_store(self.theirs)

    def test_exits_3_naming_b_on_slot_14s_line__for_acquire_slot_14(self):
        """the refusal says who holds slot 14 (D10 "held … is exit 3"; 019's D6; row 12)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr, 14, B), result.stderr)

    def test_stores_a_ticket_of_kind_android_emulator_slot_14_runtime_null__while_acquire_slot_14_waits(self):
        """the waiter's ticket names the kind and the slot, its runtime null — a text runtime would make the store unreadable (D10 "Its ticket has `kind` `android-emulator`, `slot` N and a null `runtime`"; D3; row 12)"""
        waiter = self.start_acquire_slot(A, 14, "--wait", LONG_WAIT)

        held = self.wait_until_queued(waiter, A)

        self.assertEqual((ANDROID_KIND, 14, None), (held.get("kind"), held.get("slot"), held.get("runtime")))

    def test_lists_the_waiter_with_kind_and_slot_14__for_status_json_while_it_waits(self):
        """`status --json` lists the waiter under `waiting` with `kind` `android-emulator` and `slot` 14 (D6 "Every `waiting` entry … carries `slot`"; 010's D14 `kind`; row 12)"""
        waiter = self.start_acquire_slot(A, 14, "--wait", LONG_WAIT)
        queued = self.wait_until_queued(waiter, A)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"owner": A, "devices": 1, "runtime": None, "queued_at": queued["queued_at"],
                           "kind": ANDROID_KIND, "slot": 14}], status["waiting"])

    def test_grants_and_starts_slot_14_for_the_waiter__once_b_releases(self):
        """the waiter is granted slot 14 `held` on an emulator it started, once `b` gives it back (D10 "with `--wait` it queues and is granted and started when the slot frees"; row 12) (assumed Q3)"""
        waiter = self.start_acquire_slot(A, 14, "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, A)

        released = self.release(B)

        self.assertEqual(0, released.returncode, released.stderr)
        self.assertEqual(0, self.wait_for_exit(waiter, timeout=STEP_WAIT), self.output_of(waiter))
        granted = json.loads(self.output_of(waiter)[0])
        self.assertEqual((14, A, "held", 1), (granted["slot"], granted["owner"], granted["state"], len(self.starts_of(14))))
        self.assertTrue(self.android.is_running(granted["emulator"]["pid"]))


# MARK: - Rows 13, 14 · an Android slot that cannot be granted now or later (D11)

class Slot14NotListed(ThreeKindTestCase):

    def test_exits_3_at_once_naming_slot_14_with_no_ticket__for_acquire_slot_14_wait_5_when_example_avd_4_is_not_listed(self):
        """waiting for an AVD to exist is not waiting for a busy pool (D11 "exit 3 at once, `--wait` or not, with no ticket; its message has `slot N`"; row 13)"""
        self.given_avds(AVD_1, AVD_2)

        result, seconds = timed(lambda: self.acquire_slot(A, 14, "--wait", SHORT_WAIT))

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertIn("slot 14", result.stderr)
        self.assertEqual([], self.stored_tickets())

    def test_exits_4__for_acquire_slot_14_when_list_avds_exits_1(self):
        """with the Android listing unknown the answer is exit 4, not 3 (D11 "With the Android listing unknown it is exit 4"; 010's D6; row 14)"""
        self.android.set_exit(LIST_AVDS, 1)

        result = self.acquire_slot(A, 14)

        self.assertEqual(4, result.returncode, result.stderr)


# MARK: - Row 15 · a reserved slot 14: exit 3, and waited for under `--wait` (D10)

class Slot14Reserved(ThreeKindTestCase):

    def setUp(self):
        super().setUp()
        self.given_store(reservations=[reservation(14)])

    def test_exits_3_leasing_nothing__for_acquire_slot_14(self):
        """a reservation keeps slot 14 from a slot request too (D10 "held, `starting`, `releasing` or reserved is exit 3"; row 15)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual((3, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_grants_and_starts_slot_14__when_unreserve_frees_it_during_a_wait(self):
        """`--wait` queues for the reserved slot and is granted and started once it is unreserved (D10; row 15) (assumed Q3)"""
        waiter = self.start_acquire_slot(A, 14, "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, A)

        self.unreserve("--slot", "14")

        self.assertEqual(0, self.wait_for_exit(waiter, timeout=STEP_WAIT), self.output_of(waiter))
        granted = json.loads(self.output_of(waiter)[0])
        self.assertEqual((14, "held", 1), (granted["slot"], granted["state"], len(self.starts_of(14))))


# MARK: - Row 16 · another owner's start of slot 14 is under way (D10)

class Slot14StartingForB(ThreeKindTestCase):
    """`b`'s `acquire --slot 14` is blocked in its boot poll."""

    def setUp(self):
        super().setUp()
        self.given_starts_block_in_the_boot_poll()
        self.first = self.start_acquire_slot(B, 14)
        self.wait_until_sdk_blocked(BOOT_COMPLETED, self.first)

    def test_exits_3_making_no_android_call__for_a_acquire_slot_14(self):
        """`a` is refused and starts nothing — a second start of one AVD is fatal (D10 "`starting` … is exit 3"; 010's findings Q1; row 16)"""
        calls_before = len(self.android_calls())

        result = self.acquire_slot(A, 14)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(calls_before, len(self.android_calls()))


# MARK: - Row 17 · a start that fails is exit 6, and `--wait` does not retry it (D7)

class Slot14StartFails(ThreeKindTestCase):
    """The fake emulator on console port 5606 exits 1 at once."""

    def setUp(self):
        super().setUp()
        self.android.exit_at_once_on(5606, 1)

    def test_exits_6_naming_slot_14_its_avd_and_its_log__for_acquire_slot_14(self):
        """exit 6, standard error carrying slot 14, `Example_AVD_4` and `emulator-slot-14.log`'s path — a device that did not start is not a busy pool (D7 "A failed start is exit 6"; 010's D9 "with the slot, the AVD name and the log's path on standard error"; row 17)"""
        result = self.acquire_slot(A, 14)

        self.assertEqual(6, result.returncode, result.stderr)
        self.assertTrue(lines_naming(result.stderr, 14), result.stderr)
        self.assertIn(AVD_4, result.stderr)
        self.assertIn(str(self.emulator_log(14)), result.stderr)

    def test_leaves_no_lease_no_ticket_and_kills_server_5704__for_acquire_slot_14(self):
        """no lease and no ticket are left, and `adb -P 5704 kill-server` is recorded — the slot is free for the next request (010's D9 "the lease is removed and the slot's adb server killed"; row 17)"""
        self.acquire_slot(A, 14)

        self.assertEqual(([], []), (self.stored_leases(), self.stored_tickets()))
        self.assertEqual([(KILL_SERVER, "5704", None)], calls_in_short(self.android.adb_calls(KILL_SERVER)))

    def test_exits_6_after_one_start_with_no_ticket_and_no_lease__for_acquire_slot_14_wait_5(self):
        """`--wait 5` does not retry a failed start: exit 6 after one start, nothing left behind (D7 "`--wait` does not retry it"; row 17)"""
        result = self.acquire_slot(A, 14, "--wait", SHORT_WAIT)

        self.assertEqual(6, result.returncode, result.stderr)
        self.assertEqual((1, [], [], [(KILL_SERVER, "5704", None)]),
                         (len(self.android.emulator_starts()), self.stored_leases(), self.stored_tickets(),
                          calls_in_short(self.android.adb_calls(KILL_SERVER))))


# MARK: - Row 18 · a signal during the start of slot 14 (D7)

class SigtermDuringSlot14Start(ThreeKindTestCase):
    """`a`'s `acquire --slot 14` is blocked in its boot poll, its emulator `self.pid` up."""

    def setUp(self):
        super().setUp()
        self.given_starts_block_in_the_boot_poll()
        self.first = self.start_acquire_slot(A, 14)
        self.wait_until_sdk_blocked(BOOT_COMPLETED, self.first)
        self.pid = self.started_emulator_pid()

    def test_exits_143__for_sigterm_during_the_boot_poll(self):
        """the slot request takes signals, `--wait` or not: SIGTERM is 128 + 15 (D7 "A slot request arms the signal handling whenever its slot is Android"; "a signal during the start is 128 + N"; row 18)"""
        self.send(self.first, signal.SIGTERM)

        self.assertEqual(143, self.wait_for_exit(self.first))

    def test_ends_the_emulator_and_leaves_no_lease__for_sigterm_during_the_boot_poll(self):
        """the emulator it launched has ended and no lease is left — an interrupted start must not leave an emulator holding the slot (010's D9 "does the same"; row 18)"""
        self.send(self.first, signal.SIGTERM)
        self.wait_for_exit(self.first)

        self.assertEqual((True, []), (self.has_ended(self.pid), self.stored_leases()))


if __name__ == "__main__":
    unittest.main()
