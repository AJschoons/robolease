"""What `robolease-admin converge` deletes, and what waits instead (D6, D7, D9): only the one
available device carrying a row's name that does not match the row, only when no lease names it,
it is not booted and its row can be made again; never a device carrying no row's name; never one of
several carrying the same name; deletes before creates; and the store's lock is not held across a
delete.

Every command runs as `bin/robolease-admin` (and `bin/robolease`) under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import runtime
from tests.lease_harness import (
    CLOCK, CREATE_LINE, DELETE_LINE, FAILED_LINE, GONE_PID, MODEL, OTHER_MODEL, OTHER_OWNER,
    RUN_STEP_TIMEOUT, RUNTIME, RUNTIME_ID, SECOND_RUNTIME_ID, TYPE_ID, WAITING_LINE, LeaseTestCase,
    device_id, lease, lines_with, pid_evidence, row, sim,
)


class OffSpecPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2. Slot 1's name is on `<5>`, of another model, shut down; slot 2
    is matched by `<2>`, so the pool is known. A test adds the lease or state it is about."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL), sim("Example Sim 2", 2))

    def all_output(self, result):
        """Both streams: the brief does not say which one a failed call is reported on (assumed Q4)."""
        return result.stdout + "\n" + result.stderr

    def assertWaits(self, result, *facts):
        """Exit 1, no create or delete, and a waiting line carrying `<5>` and `facts`."""
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertEqual([], self.changes())
        self.assertTrue(lines_with(result.stdout, device_id(5), *facts, kind=WAITING_LINE), result.stdout)


# MARK: - R8 · an off-spec device that is free is deleted and its row made again (D6, D7, D8; D17)
# MARK: - R12 · deletes first in slot order, then creates; a failed delete stops its row's create (D9)

class OffSpecFree(OffSpecPool):

    def test_names_the_device_by_id_as_a_delete_and_row_1_as_a_create_with_no_call__for_a_dry_run(self):
        """the dry run shows `<5>`'s delete and row 1's create, calls nothing, exits 0 — the maintainer sees what apply would remove before it does (D6, D7, D9, D17; assumed Q1)"""
        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, device_id(5), kind=DELETE_LINE), result.stdout)
        self.assertTrue(lines_with(result.stdout, "Example Sim 1", kind=CREATE_LINE, without=(device_id(5),)),
                        result.stdout)
        self.assertEqual([], self.changes())

    def test_deletes_the_device_then_creates_row_1_and_exits_0__for_apply(self):
        """apply deletes `<5>` and then creates row 1 — created first, two devices would carry the name (D8 "is created in this run"; D9 "deletes first")"""
        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["delete", device_id(5)], ["create", "Example Sim 1", TYPE_ID, RUNTIME_ID]],
                         self.changes())

    def test_deletes_in_slot_order_before_any_create__when_rows_1_and_2_each_have_an_off_spec_device(self):
        """both deletes run, in slot order, before either create — whatever order the listing has them in (D9 "deletes first, in the slot order of the rows whose names they carry, then creates")"""
        self.given_devices(sim("Example Sim 2", 6, model=OTHER_MODEL), sim("Example Sim 1", 5, model=OTHER_MODEL),
                           device_types=[MODEL])

        self.converge("--apply")

        self.assertEqual([["delete", device_id(5)], ["delete", device_id(6)],
                          ["create", "Example Sim 1", TYPE_ID, RUNTIME_ID],
                          ["create", "Example Sim 2", TYPE_ID, RUNTIME_ID]], self.changes())

    def test_creates_only_row_2_and_exits_1_naming_the_device_failed__when_the_delete_of_row_1s_device_fails(self):
        """a failed delete keeps its row from being created and is reported, exit 1, while row 2 is still made — two devices of one name would follow (D9 "a row whose delete failed is not created"; assumed Q1, Q4)"""
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL), device_types=[MODEL])
        self.fake.set_exit("delete", 1)

        result = self.converge("--apply")

        self.assertEqual([[device_id(5)]], self.deletes())
        self.assertEqual([["Example Sim 2", TYPE_ID, RUNTIME_ID]], self.creates())
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertTrue(lines_with(self.all_output(result), device_id(5), kind=FAILED_LINE), self.all_output(result))


# MARK: - R9 · a leased or booted off-spec device waits, and so does its row (D7, D8; C4)

class OffSpecHeld(OffSpecPool):

    def assertRowWaitsToo(self, result):
        """A second waiting line, and one naming row 1 (assumed Q2)."""
        self.assertGreaterEqual(len(lines_with(result.stdout, kind=WAITING_LINE)), 2, result.stdout)
        self.assertTrue(lines_with(result.stdout, "Example Sim 1", kind=WAITING_LINE), result.stdout)

    def test_names_the_device_waiting_with_its_owner_and_row_1_waiting_and_exits_1_with_no_call__for_a_dry_run_when_a_live_owners_lease_names_it(self):
        """a device a lease names waits, with its holder, and its row waits too — deleting it would pull a simulator out from under a session (D7, D8; C4; assumed Q1, Q2)"""
        self.given_store(lease(1, "Example Sim 1", 5, owner=OTHER_OWNER, clock=CLOCK))

        result = self.converge()

        self.assertWaits(result, OTHER_OWNER)
        self.assertRowWaitsToo(result)

    def test_names_the_device_waiting_with_its_owner_and_row_1_waiting_and_exits_1_with_no_call__for_apply_when_a_live_owners_lease_names_it(self):
        """apply deletes and creates nothing while a lease names the device, though the same run reaps that lease as `vanished` (D7 "read under the lock before this command reaps"; assumed Q1, Q2)"""
        self.given_store(lease(1, "Example Sim 1", 5, owner=OTHER_OWNER, clock=CLOCK))

        result = self.converge("--apply")

        self.assertWaits(result, OTHER_OWNER)
        self.assertRowWaitsToo(result)

    def test_names_the_owner_on_the_waiting_line__when_the_owner_is_named_like_a_reason_to_wait(self):
        """an owner is any text in the owner form, `booted` and `off-spec-waits` included, and it is still printed as the holder — an owner read as a reason sends the maintainer looking for the wrong cause (D7 "with the owner"; gate U1 F1)"""
        for owner in ("booted", "off-spec-waits"):
            with self.subTest(owner):
                self.given_store(lease(1, "Example Sim 1", 5, owner=owner, clock=CLOCK))

                result = self.converge()

                self.assertWaits(result, owner, "lease")

    def test_waits_naming_the_owner_exits_1_and_reaps_the_lease__for_apply_when_the_owner_is_gone(self):
        """a dead owner's lease still keeps the device this run and is reaped by it — the holder is read before the reap (D7 "whatever that lease's state or its owner's"; U1; assumed Q1)"""
        self.given_store(lease(1, "Example Sim 1", 5, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result = self.converge("--apply")

        self.assertWaits(result, OTHER_OWNER)
        self.assertEqual([], self.stored_leases())

    def test_waits_and_exits_1_with_no_call__for_apply_when_a_releasing_lease_names_it(self):
        """a `releasing` lease keeps the device too — its shutdown may still be running (D7 "whatever that lease's state"; assumed Q1)"""
        self.given_store(lease(1, "Example Sim 1", 5, owner=OTHER_OWNER, state="releasing", releasing_at=CLOCK - 10,
                               clock=CLOCK))

        result = self.converge("--apply")

        self.assertWaits(result)

    def test_waits_naming_booted_and_exits_1_with_no_call__for_apply_when_the_device_is_booted_with_no_lease(self):
        """a booted device waits, saying so, whatever the store says — someone is using it (D7 "it is not booted … Otherwise it is `waiting`, with … `booted`"; assumed Q1)"""
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL, state="Booted"), sim("Example Sim 2", 2))

        result = self.converge("--apply")

        self.assertWaits(result)
        self.assertTrue(lines_with(result.stdout.lower(), device_id(5), "boot", kind=WAITING_LINE), result.stdout)


# MARK: - R9 · an off-spec device whose row cannot be made again waits (D7, D8)

class NotReplaceable(OffSpecPool):

    def test_waits_and_exits_1_with_no_delete__when_row_1s_model_is_no_device_type(self):
        """a device whose row this Xcode cannot build is kept — deleting it would leave the slot with nothing (D7 "the row whose name it carries is one D8 can create"; assumed Q1)"""
        self.given_spec([row(1, "Example Sim 1", model="iPhone 99")])
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL))

        result = self.converge("--apply")

        self.assertEqual((1, []), (result.returncode, self.deletes()), result.stderr)
        self.assertTrue(lines_with(result.stdout, device_id(5), kind=WAITING_LINE), result.stdout)

    def test_waits_and_exits_1_with_no_delete__when_two_available_runtimes_share_row_1s_runtime_name(self):
        """a device whose row has no runtime to be made on is kept — two runtimes of one name pick none (D7; D8; assumed Q1)"""
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL, runtime_id=RUNTIME_ID),
                           runtimes=[runtime(RUNTIME, SECOND_RUNTIME_ID)], device_types=[MODEL])

        result = self.converge("--apply")

        self.assertWaits(result)


# MARK: - R10 · several available devices with a row's name: all printed, none deleted (D6)

class SeveralWithRowName(OffSpecPool):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])

    def assertPrintedAndKept(self, result, first, second):
        """Both ids on standard output, no delete, exit 1."""
        self.assertIn(device_id(first), result.stdout)
        self.assertIn(device_id(second), result.stdout)
        self.assertEqual((1, []), (result.returncode, self.deletes()), result.stderr)

    def test_prints_both_ids_deletes_nothing_and_exits_1__when_a_second_device_of_row_1s_name_has_another_model(self):
        """a second device with row 1's name is printed, not deleted — which one the person wants is theirs to say (D6 "whenever more than one available device carries a row's name, matching or not")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 1", 5, model=OTHER_MODEL))

        self.assertPrintedAndKept(self.converge("--apply"), 1, 5)

    def test_prints_both_ids_deletes_and_creates_nothing_and_exits_1__when_two_devices_of_row_1s_name_match_neither(self):
        """two off-spec devices of one name are both kept, and the row is not made beside them (D6; D8 "A row is created when no available device carries its name")"""
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL), sim("Example Sim 1", 6, model=OTHER_MODEL),
                           device_types=[MODEL])

        result = self.converge("--apply")

        self.assertPrintedAndKept(result, 5, 6)
        self.assertEqual([], self.creates())

    def test_prints_both_ids_deletes_nothing_and_exits_1__when_two_devices_both_match_row_1(self):
        """duplicates are printed and never deleted — either may hold someone's state (D6 "Duplicates are never deleted: both ids are printed")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 1", 3))

        result = self.converge("--apply")

        self.assertPrintedAndKept(result, 1, 3)
        self.assertEqual([], self.creates())


# MARK: - R11 · a device carrying no row's name, or unavailable, is never touched or named (D6, D17)

class NeverTheHumans(OffSpecPool):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])

    def assertUntouchedAndUnnamed(self, result, name, n):
        """Exit 0, no create or delete, and neither the device's name nor its id on either stream."""
        self.assertEqual((0, []), (result.returncode, self.changes()), result.stderr)
        self.assertNotIn(name, result.stdout + result.stderr)
        self.assertNotIn(device_id(n), result.stdout + result.stderr)

    def test_never_names_or_touches_a_device_with_no_rows_name__on_a_rows_model_and_runtime(self):
        """a device whose name is no row's is the human's: not deleted, not named — every other simulator belongs to the person (D6)"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 9", 9))

        self.assertUntouchedAndUnnamed(self.converge("--apply"), "Example Sim 9", 9)

    def test_never_names_or_touches_a_device_whose_name_only_begins_with_a_rows_name(self):
        """`Example Sim 12` is not row 1's `Example Sim 1` — a prefix match would delete the human's device (D6; Hotspot "shares only a prefix of a row's name")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 12", 12, model=OTHER_MODEL))

        self.assertUntouchedAndUnnamed(self.converge("--apply"), "Example Sim 12", 12)

    def test_creates_row_1_and_never_names_the_device__when_its_only_device_is_unavailable(self):
        """an unavailable device is not seen: row 1 is created and the device neither deleted nor named (D6 "A device that is not available is not seen at all")"""
        self.given_devices(sim("Example Sim 1", 5, available=False))

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["create", "Example Sim 1", TYPE_ID, RUNTIME_ID]], self.changes())
        self.assertNotIn(device_id(5), result.stdout)


# MARK: - R16 · the store's lock is not held across a delete (D7)

class DeleteOutsideTheLock(OffSpecPool):

    def test_lets_status_json_finish__while_a_delete_is_held(self):
        """`status` answers while converge's delete runs — the lock held through a slow `simctl delete` would stall every session (D7 "The store's lock is not held across the delete")"""
        self.fake.block("delete")
        self.start_converge("--apply")
        self.addCleanup(self.fake.release_block, "delete")
        self.assertTrue(self.fake.wait_until_blocked("delete", RUN_STEP_TIMEOUT), "no delete call arrived")

        status = self.start_robolease("status", "--spec", str(self.spec_path), "--json")

        self.assertEqual(0, self.wait_for_exit(status))


if __name__ == "__main__":
    unittest.main()
