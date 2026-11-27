"""A spec row's `runtime_id` (D4, D18): its form, checked by every verb of both commands; and the
membership it decides, the same for `status`, `acquire`, reaping and `converge` — a row with it is
matched only by a device on that runtime identifier, and the lease and `status` keep the runtime's
name.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import re
import unittest

from tests.fake_xcrun import runtime
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, RUNTIME, RUNTIME_ID, SECOND_RUNTIME_ID, TYPE_ID, LeaseTestCase, device_id,
    lease, row, sim, slot_entry,
)

# Outside D4's form: empty, one character too long, and holding a space.
OUTSIDE_THE_FORM = ("", "a" * 129, "com.apple.CoreSimulator.SimRuntime.iOS 27-2")


class RuntimeIdPool(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)


# MARK: - R17 · a runtime_id outside its form is exit 5 naming the row, from every verb (D4)

class RuntimeIdForm(RuntimeIdPool):
    """Slot 1 matched by `<1>`; slot 7, `Example Sim 7`, is the row under test and has no device."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim("Example Sim 1", 1))

    def given_row_7(self, runtime_id):
        self.given_spec([row(1, "Example Sim 1"), row(7, "Example Sim 7", runtime_id=runtime_id)])

    def assertNamesRow7(self, result):
        """Exit 5 and the row identified on standard error by its slot or its name, as 001's D14
        errors do (001's assumed Q47)."""
        self.assertEqual(5, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        slot = re.compile(r"(?<![\w.-])7(?![\w.])")
        self.assertTrue(slot.search(result.stderr) is not None or "Example Sim 7" in result.stderr, result.stderr)

    def test_exits_5_naming_the_row__for_status_with_a_runtime_id_outside_its_form(self):
        """`status` refuses a `runtime_id` outside its form — the identifier reaches `simctl create`'s arguments (D4)"""
        for runtime_id in OUTSIDE_THE_FORM:
            with self.subTest(runtime_id=runtime_id):
                self.given_row_7(runtime_id)

                self.assertNamesRow7(self.status("--json"))

    def test_exits_5_naming_the_row_and_grants_nothing__for_acquire_with_a_runtime_id_outside_its_form(self):
        """`acquire` refuses it and leases nothing — a spec `converge` refuses must not lease either (D4; U1 "from every verb of both commands")"""
        for runtime_id in OUTSIDE_THE_FORM:
            with self.subTest(runtime_id=runtime_id):
                self.given_row_7(runtime_id)

                result = self.acquire(OWNER)

                self.assertNamesRow7(result)
                self.assertEqual([], self.stored_leases())

    def test_exits_5_naming_the_row__for_release_with_a_runtime_id_outside_its_form(self):
        """`release` refuses it (D4; U1 "from every verb of both commands")"""
        for runtime_id in OUTSIDE_THE_FORM:
            with self.subTest(runtime_id=runtime_id):
                self.given_row_7(runtime_id)

                self.assertNamesRow7(self.release(OWNER))

    def test_exits_5_naming_the_row_and_starts_nothing__for_run_with_a_runtime_id_outside_its_form(self):
        """`run` refuses it before the command starts (D4; U1 "from every verb of both commands")"""
        command, marker = self.given_never_started_command()
        for runtime_id in OUTSIDE_THE_FORM:
            with self.subTest(runtime_id=runtime_id):
                self.given_row_7(runtime_id)

                result = self.robolease_run("--", *command)

                self.assertNamesRow7(result)
                self.assertFalse(marker.exists())

    def test_exits_5_naming_the_row_and_creates_nothing__for_converge_apply_with_a_runtime_id_outside_its_form(self):
        """`converge --apply` refuses it and creates nothing — slot 7 would otherwise be made on a runtime nobody named (D4; D5 "An unreadable spec … exit 5")"""
        for runtime_id in OUTSIDE_THE_FORM:
            with self.subTest(runtime_id=runtime_id):
                self.given_row_7(runtime_id)

                result = self.converge("--apply")

                self.assertNamesRow7(result)
                self.assertEqual([], self.changes())

    def test_exits_5_naming_the_row__for_status_and_converge_when_runtime_id_is_a_number(self):
        """a `runtime_id` that is not text is refused like one outside the form (D4 "as is a `runtime_id` that is not text")"""
        self.given_row_7(5)

        self.assertNamesRow7(self.status("--json"))
        self.assertNamesRow7(self.converge())

    def test_reads_the_spec__for_status_when_runtime_id_is_128_allowed_characters(self):
        """128 characters is inside the form — the bound must not refuse a spec at its edge (D4 "1 to 128 characters")"""
        self.given_row_7("a" * 128)

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)


# MARK: - R18 · a row with runtime_id is matched only on that runtime, wherever a slot is resolved (D4, D18; C1)

class RuntimeIdMembership(RuntimeIdPool):
    """`<1>` and `<2>` are both `Example Sim 1`, iPhone 17 Pro, on runtimes both named `iOS 27.2`:
    `<1>` on `RUNTIME_ID`, `<2>` on `SECOND_RUNTIME_ID`. Row 1 picks the second by `runtime_id`."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1", runtime_id=SECOND_RUNTIME_ID)])
        self.given_devices(sim("Example Sim 1", 1, runtime_id=RUNTIME_ID),
                           sim("Example Sim 1", 2, runtime_id=SECOND_RUNTIME_ID))

    def test_shows_slot_1_free_on_the_device_of_that_runtime__for_status_json(self):
        """slot 1 is `free` on `<2>` with the runtime's name — read by name alone it would be `ambiguous` and unleasable (D4; U1 "`status --json` shows the slot `free`, not `ambiguous`")"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        entry = slot_entry(status, 1)
        self.assertEqual(("free", device_id(2), RUNTIME),
                         (entry["state"], entry["device_id"], entry["runtime"]))

    def test_shows_slot_1_ambiguous__for_status_json_when_the_row_has_no_runtime_id(self):
        """without `runtime_id` the row is matched as before, by name: two devices make it `ambiguous` (D4 "A row without it is matched as today")"""
        self.given_spec([row(1, "Example Sim 1")])

        result, status = self.status_json()

        self.assertEqual("ambiguous", slot_entry(status, 1)["state"], result.stdout)

    def test_grants_the_device_of_that_runtime_with_the_runtime_name_in_the_lease__for_acquire(self):
        """`acquire` leases `<2>` and the lease carries `iOS 27.2`, not the identifier — the lease format does not change (D4, D18)"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        granted = self.printed_lease(result)
        self.assertEqual((1, device_id(2), RUNTIME), (granted["slot"], granted["device_id"], granted["runtime"]))

    def test_grants_the_device_of_that_runtime__for_acquire_with_runtime_given_by_its_name(self):
        """`--runtime 'iOS 27.2'` still finds the row — `--runtime` keeps the runtime's name (D4)"""
        result = self.acquire(OWNER, "--runtime", RUNTIME)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(device_id(2), self.printed_lease(result)["device_id"])

    def test_reaps_as_vanished_a_lease_on_the_device_of_the_other_runtime__for_status_json(self):
        """a lease on `<1>`, which no row matches once row 1 names its runtime, is reaped as `vanished` like any lease off the pool (D18 "membership follows D4 everywhere a slot is resolved")"""
        self.given_spec([row(1, "Example Sim 1", runtime_id=SECOND_RUNTIME_ID), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, runtime_id=RUNTIME_ID),
                           sim("Example Sim 1", 2, runtime_id=SECOND_RUNTIME_ID), sim("Example Sim 2", 3))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 1, "owner": OTHER_OWNER, "reason": "vanished"}], status["reaped"])


class RuntimeIdConverge(RuntimeIdPool):
    """Row 1 picks `SECOND_RUNTIME_ID` by `runtime_id`; both runtimes are named `iOS 27.2`."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1", runtime_id=SECOND_RUNTIME_ID)])

    def test_deletes_the_device_on_the_other_runtime_and_creates_on_the_rows_runtime_id__for_apply(self):
        """`Example Sim 1` on the other `iOS 27.2` is off-spec: deleted, and row 1 made on its `runtime_id` — converge and `status` agree on what matches (D4, D6, D8; Invariant "one definition of membership")"""
        self.given_devices(sim("Example Sim 1", 1, runtime_id=RUNTIME_ID), runtimes=[runtime(RUNTIME, SECOND_RUNTIME_ID)])

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["delete", device_id(1)], ["create", "Example Sim 1", TYPE_ID, SECOND_RUNTIME_ID]],
                         self.changes())

    def test_prints_both_ids_and_changes_nothing__for_apply_when_the_row_is_matched_and_another_runtimes_device_shares_its_name(self):
        """with `<2>` matching and `<1>` off-spec, two devices carry the name: both printed, neither deleted, exit 1 (D4; D6 "every id is printed, none is deleted")"""
        self.given_devices(sim("Example Sim 1", 1, runtime_id=RUNTIME_ID),
                           sim("Example Sim 1", 2, runtime_id=SECOND_RUNTIME_ID))

        result = self.converge("--apply")

        self.assertIn(device_id(1), result.stdout)
        self.assertIn(device_id(2), result.stdout)
        self.assertEqual((1, []), (result.returncode, self.changes()), result.stderr)


if __name__ == "__main__":
    unittest.main()
