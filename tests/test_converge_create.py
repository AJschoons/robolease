"""What `robolease-admin converge` creates (D8, D9): a row no available device carries the name
of, with its device type and runtime identifiers, in slot order; a row this Xcode cannot build is
skipped; a row whose runtime cannot be told apart is not created; a failed create is reported.

Every command runs as `bin/robolease-admin` (and `bin/robolease`) under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import runtime
from tests.lease_harness import (
    CLOCK, CREATE_LINE, FAILED_LINE, MODEL, OTHER_OWNER, OWNER, RUNTIME, RUNTIME_ID, SECOND_RUNTIME_ID,
    SKIPPED_LINE, TYPE_ID, LeaseTestCase, device_id, lease, lines_with, row, sim,
)


class CreatePool(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)

    def all_output(self, result):
        """Both streams: the brief does not say which one a failed call is reported on (assumed Q4)."""
        return result.stdout + "\n" + result.stderr


# MARK: - R5 · a row no available device carries the name of is created (D8; M1.1)

class MissingRow(CreatePool):
    """Slots 1 and 2 on iOS 27.2; only slot 1's device `<1>` is listed."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1))

    def test_names_example_sim_2_as_a_create_and_no_other_device__for_a_dry_run(self):
        """the dry run names only the missing row, calls nothing, exits 0 — a plan that lists matched devices hides the one change among them (M1.1; D9; assumed Q1)"""
        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, "Example Sim 2", kind=CREATE_LINE), result.stdout)
        self.assertNotIn("Example Sim 1", result.stdout)
        self.assertNotIn(device_id(1), result.stdout)
        self.assertEqual([], self.changes())

    def test_says_would_on_the_create_line__for_a_dry_run(self):
        """a dry run's create says "would" — the maintainer must not read the plan as done (D9 "Dry run: \\"would\\""; assumed Q1)"""
        result = self.converge()

        self.assertTrue(lines_with(result.stdout, "Example Sim 2", "would", kind=CREATE_LINE), result.stdout)

    def test_creates_example_sim_2_with_its_device_type_and_runtime_identifiers__for_apply(self):
        """apply runs one `simctl create` with the row's name and the listing's identifiers for its model and runtime — a display name there makes `simctl` refuse (D8)"""
        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["Example Sim 2", TYPE_ID, RUNTIME_ID]], self.creates())
        self.assertEqual([], self.deletes())

    def test_grants_slot_2_on_the_created_device__to_an_acquire_after_the_apply(self):
        """the next `acquire` can lease what apply created — a stale 300-second cache would refuse it as missing (U1 Create; D5)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))
        self.converge("--apply")
        created = self.fake.ids_named("Example Sim 2")

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        granted = self.printed_lease(result)
        self.assertEqual([2], [granted["slot"]])
        self.assertEqual(created, [granted["device_id"]])


class CreateOrder(CreatePool):
    """Slots 1 and 2, written slot 2 first; no device of either name; their model and runtime are
    listed with no device on them."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(2, "Example Sim 2"), row(1, "Example Sim 1")])
        self.given_devices(runtimes=[runtime(RUNTIME)], device_types=[MODEL])

    def test_creates_rows_in_slot_order__when_the_spec_lists_slot_2_first(self):
        """creates run in slot order, not file order — the order a person reads in the plan is the order things happen (D8 "rows in slot order")"""
        self.converge("--apply")

        self.assertEqual(["Example Sim 1", "Example Sim 2"], [arguments[0] for arguments in self.creates()])

    def test_still_creates_row_2_exits_1_and_names_row_1_failed__when_row_1s_create_fails(self):
        """one failed create neither stops the others nor exits 0 — the maintainer would believe the pool whole (D9 "a call that fails is reported and the other rows' calls still run"; assumed Q1, Q4)"""
        self.fake.set_exits("create", [1, 0])

        result = self.converge("--apply")

        self.assertEqual(["Example Sim 1", "Example Sim 2"], [arguments[0] for arguments in self.creates()])
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertTrue(lines_with(self.all_output(result), "Example Sim 1", kind=FAILED_LINE), self.all_output(result))


# MARK: - R6 · a row this Xcode cannot build is skipped, and is not a failure (D8; D1.2)
# MARK: - R7 · a row whose runtime_id names a runtime of another name is not created (D8)

class Skipped(CreatePool):
    """Slot 1 matched by `<1>`; slot 2, the row under test, has no device."""

    def given_row_2(self, **fields):
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2", **fields)])

    def assertSkipped(self, result):
        """Exit 0, no create, and a line naming slot 2's row as skipped."""
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.creates())
        self.assertTrue(lines_with(result.stdout, "Example Sim 2", kind=SKIPPED_LINE), result.stdout)

    def test_names_the_row_skipped_and_exits_0_with_no_create__when_its_model_is_no_device_type(self):
        """a model this Xcode lacks is skipped, exit 0 — a row waiting for a newer Xcode is not the pool's fault (D8; D1.2; assumed Q1)"""
        self.given_row_2(model="iPhone 99")
        self.given_devices(sim("Example Sim 1", 1))

        self.assertSkipped(self.converge("--apply"))

    def test_names_the_row_skipped_and_exits_0_with_no_create__when_its_runtime_is_not_listed(self):
        """a runtime this Xcode lacks is skipped, exit 0 (D8 "A row whose `model` or `runtime` this Xcode does not have is `skipped`"; assumed Q1)"""
        self.given_row_2(runtime="iOS 99.0")
        self.given_devices(sim("Example Sim 1", 1))

        self.assertSkipped(self.converge("--apply"))

    def test_names_the_row_skipped_and_exits_0_with_no_create__when_its_runtime_is_listed_unavailable(self):
        """a runtime the listing marks unavailable is as absent — `simctl create` on it fails (D8 "A runtime is available when the listing's `isAvailable` for it is true"; assumed Q1)"""
        self.given_row_2(runtime="iOS 26.2")
        self.given_devices(sim("Example Sim 1", 1), runtimes=[runtime("iOS 26.2", available=False)])

        self.assertSkipped(self.converge("--apply"))

    def test_names_the_row_skipped_and_exits_0_with_no_create__when_its_runtime_id_is_no_listed_runtime(self):
        """a `runtime_id` no available runtime has is skipped, exit 0 (D8 "so is a row whose `runtime_id` no available runtime has"; assumed Q1)"""
        self.given_row_2(runtime_id="com.apple.CoreSimulator.SimRuntime.iOS-99-0")
        self.given_devices(sim("Example Sim 1", 1))

        self.assertSkipped(self.converge("--apply"))

    def test_creates_nothing_and_exits_1_naming_the_row__when_its_runtime_id_is_a_runtime_with_another_name(self):
        """a `runtime_id` whose runtime is named otherwise than the row's `runtime` is not created and is not converged — the device made would never match its row (D8)"""
        self.given_row_2(runtime_id="com.apple.CoreSimulator.SimRuntime.iOS-26-2")
        self.given_devices(sim("Example Sim 1", 1), runtimes=[runtime("iOS 26.2")])

        result = self.converge("--apply")

        self.assertEqual((1, []), (result.returncode, self.creates()), result.stderr)
        self.assertIn("Example Sim 2", result.stdout)


# MARK: - R7 · a runtime name two available runtimes share picks no runtime (D8; C1)

class SharedRuntimeName(CreatePool):
    """Slot 1 alone, with no device; its model is listed with no device on it."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])

    def given_runtimes(self, *runtimes):
        self.given_devices(runtimes=list(runtimes), device_types=[MODEL])

    def test_prints_both_identifiers_on_the_rows_one_line_and_exits_1__for_a_dry_run_when_two_available_runtimes_share_its_runtime_name(self):
        """two runtimes named `iOS 27.2` give one line for the row, carrying both identifiers, and no create — the person must pick one with `runtime_id` (D8, D9; C1)"""
        self.given_runtimes(runtime(RUNTIME, RUNTIME_ID), runtime(RUNTIME, SECOND_RUNTIME_ID))

        result = self.converge()

        self.assertEqual(1, result.returncode, result.stderr)
        lines = lines_with(result.stdout, "Example Sim 1")
        self.assertEqual(1, len(lines), result.stdout)
        self.assertIn(RUNTIME_ID, lines[0])
        self.assertIn(SECOND_RUNTIME_ID, lines[0])

    def test_creates_nothing_and_exits_1__for_apply_when_two_available_runtimes_share_its_runtime_name(self):
        """apply does not pick between two runtimes of one name — either could be the wrong build (D8; U1 Ambiguous runtime)"""
        self.given_runtimes(runtime(RUNTIME, RUNTIME_ID), runtime(RUNTIME, SECOND_RUNTIME_ID))

        result = self.converge("--apply")

        self.assertEqual((1, []), (result.returncode, self.creates()), result.stderr)

    def test_creates_on_that_runtimes_identifier__when_one_available_runtime_has_the_rows_runtime_name(self):
        """the create's runtime argument is the listing's identifier for that name, whatever it is — an identifier built from the name breaks on any other (U1 "the create's third argument is that runtime's identifier")"""
        self.given_runtimes(runtime(RUNTIME, SECOND_RUNTIME_ID))

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["Example Sim 1", TYPE_ID, SECOND_RUNTIME_ID]], self.creates())

    def test_creates_on_the_available_runtime__when_another_of_its_name_is_unavailable(self):
        """an unavailable runtime does not make the name ambiguous — it is treated as absent (D8; U1 "A runtime the listing marks not available is treated as absent")"""
        self.given_runtimes(runtime(RUNTIME, RUNTIME_ID, available=False), runtime(RUNTIME, SECOND_RUNTIME_ID))

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["Example Sim 1", TYPE_ID, SECOND_RUNTIME_ID]], self.creates())

    def test_creates_on_the_rows_runtime_id__when_two_available_runtimes_share_its_runtime_name(self):
        """a row with `runtime_id` is not ambiguous — that key is how the person picks between two runtimes of one name (D4; D8 "A row with no `runtime_id` …")"""
        self.given_spec([row(1, "Example Sim 1", runtime_id=SECOND_RUNTIME_ID)])
        self.given_runtimes(runtime(RUNTIME, RUNTIME_ID), runtime(RUNTIME, SECOND_RUNTIME_ID))

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["Example Sim 1", TYPE_ID, SECOND_RUNTIME_ID]], self.creates())

    def test_leaves_out_an_identifier_holding_a_space_and_prints_the_other__for_a_dry_run(self):
        """an identifier outside its form is not printed — text another agent reads is attacker-reachable (D17)"""
        self.given_runtimes(runtime(RUNTIME, RUNTIME_ID), runtime(RUNTIME, "com.example.runtime spaced"))

        result = self.converge()

        self.assertEqual(1, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, "Example Sim 1", RUNTIME_ID), result.stdout)
        self.assertNotIn("spaced", result.stdout)


if __name__ == "__main__":
    unittest.main()
