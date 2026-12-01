"""The maintainer's verbs and the guard in a pool of three kinds (robolease-021 D12, D14, D15; U2 rows
45 to 49): `reserve` and `unreserve` work on a slot of any kind; `release --force` ends each kind's
lease its own way — an emulator stopped, a device left alone, a simulator shut down — and its
`--no-shutdown` is exit 2 on an Android slot; `converge` reads simulator rows only; `reap` drops a
gone owner's lease of every kind and stops the emulator; the guard, unchanged (D15), still reads the
held ids out of `status --json` once every slot entry carries `serial` and `adb_server_port` (D5).

Every command runs as `bin/robolease-admin`, `bin/robolease` or `/usr/bin/python3 <guard script>`
under `tests.support.scratch_env`, with the fake `xcrun`, the fake `ps` and the fake SDK, set up by
`tests/lease_harness.py`, on `tests/three_kind_pool.py`'s pool and the real clock."""
import unittest

from tests.lease_harness import (
    AVD_1, AVD_2, CREATE_LINE, GONE_PID, PHONE_NAME, RUNTIME_ID, SECOND_PHONE_UDID, TYPE_ID, HookTestCase,
    both_streams, device_id, lines_with, pid_evidence, reservation, sim, slot_entry, slot_lines_with,
)
from tests.three_kind_pool import (
    A, AVD_4, LETTERED, SIM_1, SIM_2, ThreeKindTestCase, phone_lease, simulator_lease_on, stop_calls,
)


class AdminOnThePool(ThreeKindTestCase):

    def state_of(self, slot):
        """`state` of `slot`'s `status --json` entry."""
        result, status = self.status_json()
        self.assertEqual(0, result.returncode, result.stderr)
        return slot_entry(status, slot)["state"]


# MARK: - Row 45 · `reserve` and `unreserve` on a slot of each kind (D14)

class ReserveEachKind(AdminOnThePool):
    """The pool, all free."""

    def test_shows_slot_1_reserved__after_reserve_slot_1(self):
        """a simulator slot is reserved as at the base (D14 "`reserve`, `unreserve` … work on a slot of any kind"; row 45)"""
        result = self.reserve(1)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("reserved", self.state_of(1))

    def test_shows_slot_14_reserved__after_reserve_slot_14(self):
        """an on-request Android slot is reserved too — the maintainer's hold reaches every kind (D14; row 45)"""
        result = self.reserve(14)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("reserved", self.state_of(14))

    def test_shows_slot_20_reserved__after_reserve_slot_20(self):
        """a device slot is reserved too (D14; 013's D16; row 45)"""
        result = self.reserve(20)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("reserved", self.state_of(20))


class UnreserveEachKind(AdminOnThePool):
    """Row 45's second step, set up directly: the slot the test names is reserved in the store."""

    def test_shows_slot_1_free__after_unreserve_slot_1(self):
        """the reservation is gone and the slot free again (D14; row 45)"""
        self.given_store(reservations=[reservation(1)])

        result = self.unreserve("--slot", "1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("free", self.state_of(1))

    def test_shows_slot_14_free__after_unreserve_slot_14(self):
        """an on-request Android slot is given back to `--slot` requests (D14; row 45)"""
        self.given_store(reservations=[reservation(14)])

        result = self.unreserve("--slot", "14")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("free", self.state_of(14))

    def test_shows_slot_20_free__after_unreserve_slot_20(self):
        """a device slot is free again (D14; row 45)"""
        self.given_store(reservations=[reservation(20)])

        result = self.unreserve("--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("free", self.state_of(20))


# MARK: - Row 46 · `release --force` on a slot of each kind (D12, D14)

class ForceReleaseEachKind(AdminOnThePool):
    """`a` holds slot 1, slot 14 with its emulator `self.pid` running, and slot 20."""

    def setUp(self):
        super().setUp()
        self.fourteen = self.held_android_lease(14, A)
        self.pid = self.fourteen["emulator"]["pid"]
        self.given_store(simulator_lease_on(1, A), self.fourteen, phone_lease(A))

    def test_stops_slot_14_and_removes_its_lease__for_release_force_slot_14(self):
        """the save, `emu kill` and `kill-server` on slot 14's own server, and the lease gone — an emulator left running would hold the slot with no lease (D12 "An emulator is stopped by 010's D10 and D11 … on every path (… `release --force` …)"; D14; row 46)"""
        result = self.force_release(14)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((stop_calls(14), None), (self.stop_calls_on("5704"), self.stored_lease_on(14)))

    def test_names_slot_14s_previous_owner__for_release_force_slot_14(self):
        """the output carries `a` on a line naming slot 14 — the maintainer must know whose work was cut off (row 46 "the previous owner printed"; base D13)"""
        result = self.force_release(14)

        self.assertTrue(slot_lines_with(both_streams(result), 14, A), both_streams(result))

    def test_removes_slot_20s_lease_with_no_call_carrying_its_udid__for_release_force_slot_20(self):
        """the device lease is taken back and no `xcrun` call but a listing names its UDID — a force release never touches hardware (D12 "A device is left alone: no `simctl` call ever takes a device row's UDID"; row 46)"""
        result = self.force_release(20)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((None, []), (self.stored_lease_on(20), self.xcrun_calls_naming(LETTERED)))

    def test_shuts_slot_1s_device_down_once__for_release_force_slot_1(self):
        """one `simctl shutdown`, of slot 1's device (D12 "A simulator is shut down unless `--no-shutdown` is given"; row 46)"""
        result = self.force_release(1)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([device_id(1)], self.shutdowns())

    def test_exits_2__for_release_force_slot_14_no_shutdown(self):
        """`--no-shutdown` would leave an emulator running with no lease (D12 "`--no-shutdown` is exit 2 for the whole call when any lease the call would give back is Android"; 010's D11; row 46)"""
        result = self.force_release(14, "--no-shutdown")

        self.assertEqual(2, result.returncode, result.stderr)

    def test_changes_nothing_and_calls_nothing__for_release_force_slot_14_no_shutdown(self):
        """the store as it was, no `adb` call, no shutdown, and the emulator still running (row 46 "no call, the lease as it was"; 010's D11 "and the store unchanged")"""
        before = self.store_snapshot()

        self.force_release(14, "--no-shutdown")

        self.assertEqual((before, [], [], True),
                         (self.store_snapshot(), self.android.adb_calls(), self.shutdowns(),
                          self.android.is_running(self.pid)))


# MARK: - Row 47 · `converge` reads simulator rows only (D14)

class ConvergeWithSlot2Missing(AdminOnThePool):
    """The pool, but `Example Sim 2` is not listed: one simulator row to create."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim(SIM_1, 1))

    def assertNoLineForTheOtherKinds(self, result):
        output = both_streams(result)
        self.assertEqual(([], [], [], []), (lines_with(output, AVD_1), lines_with(output, AVD_2),
                                            lines_with(output, AVD_4), lines_with(output, PHONE_NAME)), output)

    def test_plans_one_create_for_example_sim_2__for_converge(self):
        """the dry run's one create line is `Example Sim 2`'s — an Android or device row read as a simulator would plan a create of its own (D14 "an Android or device row, on request or not, is never created"; row 47)"""
        result = self.converge()

        creates = lines_with(result.stdout, kind=CREATE_LINE)
        self.assertEqual(1, len(creates), result.stdout + result.stderr)
        self.assertIn(SIM_2, creates[0])

    def test_names_no_android_or_device_row_and_creates_nothing__for_converge(self):
        """no line names slot 11's, 12's, 14's or 20's device, and the dry run runs no `simctl create` (D14; row 47 "no line and no `simctl create` for slots 11, 12, 14 or 20")"""
        result = self.converge()

        self.assertNoLineForTheOtherKinds(result)
        self.assertEqual([], self.creates())

    def test_creates_example_sim_2_alone__for_converge_apply(self):
        """`--apply` runs one `simctl create`, of `Example Sim 2` (D14; row 47 "the same")"""
        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual([[SIM_2, TYPE_ID, RUNTIME_ID]], self.creates())

    def test_names_no_android_or_device_row__for_converge_apply(self):
        """`--apply` prints no line for slots 11, 12, 14 or 20 (D14; row 47 "the same")"""
        result = self.converge("--apply")

        self.assertNoLineForTheOtherKinds(result)


class ConvergeCheckOnMatchingSimulators(AdminOnThePool):
    """The pool, both simulators listed."""

    def test_prints_nothing_and_exits_0__for_converge_check(self):
        """no Android or device row, on request or not, is drift (D14 "never … counted as drift"; row 47)"""
        result = self.converge("--check")

        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))


# MARK: - Row 48 · `reap` of a gone owner holding each kind (D12, D13, D14)

class ReapAGoneOwnerOfEachKind(AdminOnThePool):
    """`a`'s pid, 999999, is gone; `a` holds slot 1, slot 14 with its emulator running, and slot 20."""

    def setUp(self):
        super().setUp()
        gone = pid_evidence(GONE_PID)
        self.given_store(simulator_lease_on(1, A, evidence=gone), self.held_android_lease(14, A, evidence=gone),
                         phone_lease(A, evidence=gone))

    def test_prints_three_owner_gone_lines_for_slots_1_14_and_20__for_reap(self):
        """one line per reaped lease, each with its slot, `a` and `owner-gone` — the maintainer sees every kind it dropped (D14 "`reap` … work on a slot of any kind"; row 48)"""
        result = self.reap()

        output = both_streams(result)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(3, len(lines_with(output, A, "owner-gone")), output)
        self.assertTrue(slot_lines_with(output, 1, A, "owner-gone"), output)
        self.assertTrue(slot_lines_with(output, 14, A, "owner-gone"), output)
        self.assertTrue(slot_lines_with(output, 20, A, "owner-gone"), output)

    def test_stops_slot_14__for_reap(self):
        """the save, `emu kill` and `kill-server` on slot 14's server — a reaped emulator is stopped, never dropped running (D12; D13 "an Android lease whose emulator may be alive is stopped …, never dropped"; row 48)"""
        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(stop_calls(14), self.stop_calls_on("5704"))


# MARK: - Row 49 · the guard reads the held ids from a three-kind `status` (D15, D5)

class GuardOnThePool(HookTestCase, ThreeKindTestCase):
    """Declared guard (row 49): D5's two `status` keys, `serial` and `adb_server_port` on every slot
    entry, must not break the guard's reading of `status`: the `status` answer the guard reads is the real
    `bin/robolease status --json` of this store, run through the recording `robolease` with nothing
    fixed. `a` holds slot 1 and slot 20 in the pool; the payload is session `a`'s."""

    def setUp(self):
        super().setUp()
        self.given_store(simulator_lease_on(1, A), phone_lease(A))

    def test_allows_simctl_boot__of_slot_1s_held_simulator(self):
        """the session's own simulator is reachable (D15; row 49 "the first two allowed")"""
        self.assertAllowed(self.guard_command("xcrun simctl boot %s" % device_id(1), owner=A))

    def test_allows_devicectl_reboot__of_slot_20s_held_device(self):
        """the session's own device is reachable (D15; 013's D17; row 49 "the first two allowed")"""
        self.assertAllowed(self.guard_command("xcrun devicectl device reboot --device %s" % LETTERED, owner=A))

    def test_refuses_simctl_boot__of_slot_2s_simulator_which_a_does_not_hold(self):
        """a simulator the session does not hold is refused (D15; row 49 "the others refused")"""
        self.denial_reason(self.guard_command("xcrun simctl boot %s" % device_id(2), owner=A))

    def test_refuses_devicectl_reboot__of_a_device_a_does_not_hold(self):
        """a device id the session does not hold is refused (D15; 013's D17; row 49 "the others refused")"""
        self.denial_reason(self.guard_command("xcrun devicectl device reboot --device %s" % SECOND_PHONE_UDID,
                                              owner=A))


if __name__ == "__main__":
    unittest.main()
