"""`robolease-admin converge` with an `ios-device` row (robolease-013 D16; U1 check 10): it reads
simulator rows only, so with slot 20 in the spec it plans, creates, deletes, sizes and counts
exactly what it does for the same spec without slot 20, runs no `devicectl`, and never creates,
deletes or sizes anything for the device row: a simulator that happens to carry the device row's
name is a device no row names, and is left alone.

What converge does for a spec with no device row is the base's, pinned by `test_converge_*`; these
tests compare with it, or with the base's documented plan.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    CLOCK, CREATE_LINE, PHONE_NAME, PHONE_UDID, RUNTIME_ID, TYPE_ID, LeaseTestCase, device_row, lines_with, row,
    sim,
)

# 0.000001 × 10⁹ = 1,000 bytes: slot 1's 5,000-byte folder is over it (`test_converge_size`).
THOUSAND_BYTES_GB = 0.000001
SLOT_1_BYTES = 5000


class DriftedPool(LeaseTestCase):
    """Slot 1 `Example Sim 1` listed, its folder over `bloat_gb`; slot 2 `Example Sim 2` missing,
    so there is one row to create and one oversized device; a simulator named `Example Phone`, the
    device row's label, listed on the pool's model and runtime; the phone listed paired, Developer
    Mode on and connected. `given_spec_with_phone` and `given_spec_without_phone` write the two
    specs the tests compare."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        data = self.given_device_folder(1, SLOT_1_BYTES)
        self.given_devices(sim("Example Sim 1", 1, data_path=data), sim(PHONE_NAME, 7))
        self.given_device_listing(physical_device(PHONE_UDID))

    def given_spec_without_phone(self):
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")], bloat_gb=THOUSAND_BYTES_GB)

    def given_spec_with_phone(self):
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), device_row()], bloat_gb=THOUSAND_BYTES_GB)

    def outcome(self, result):
        return result.returncode, result.stdout, result.stderr


# MARK: - R22 · converge reads simulator rows only: slot 20 changes nothing it plans, does or counts, and runs no devicectl (D16; check 10)

class ConvergeIgnoresTheDeviceRow(DriftedPool):

    def test_prints_and_exits_as_for_the_spec_without_slot_20__for_a_dry_run(self):
        """the dry run's plan, sizes and exit status are the same with slot 20 as without it, and no `devicectl` runs — at the base a device row plans a `simctl create` (D16; check 10; assumed Q1)"""
        self.given_spec_without_phone()
        without_phone = self.converge()
        self.assertTrue(lines_with(without_phone.stdout, "Example Sim 2", kind=CREATE_LINE), without_phone.stdout)
        self.given_spec_with_phone()

        with_phone = self.converge()

        self.assertEqual(self.outcome(without_phone), self.outcome(with_phone))
        self.assertEqual([], self.devicectl_calls())

    def test_prints_and_exits_as_for_the_spec_without_slot_20__for_check(self):
        """`--check` counts the same drift with slot 20 as without it — a device row is never drift (D16 "counted as drift"; check 10; assumed Q1)"""
        self.given_spec_without_phone()
        without_phone = self.converge("--check")
        self.assertEqual(1, without_phone.returncode, without_phone.stdout)
        self.given_spec_with_phone()

        with_phone = self.converge("--check")

        self.assertEqual(self.outcome(without_phone), self.outcome(with_phone))
        self.assertEqual([], self.devicectl_calls())

    def test_creates_only_example_sim_2_and_deletes_nothing__for_apply_with_slot_20(self):
        """`--apply` creates the missing simulator row alone: no `simctl create` for slot 20, and the simulator carrying its label is not deleted — it carries no simulator row's name (D16 "never created, deleted"; AGENTS.md "A device whose name is no row's name is never touched"; check 10)"""
        self.given_spec_with_phone()

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([["Example Sim 2", TYPE_ID, RUNTIME_ID]], self.creates())
        self.assertEqual([], self.deletes())
        self.assertEqual([], self.devicectl_calls())


class ConvergedPool(LeaseTestCase):

    def test_prints_nothing_and_exits_0__for_check_on_converged_simulators_with_slot_20(self):
        """a converged simulator pool is silent under `--check` with slot 20 in the spec, and no `devicectl` runs — a device row that read as drift would nag on every session start (D16; base D10 "prints nothing and exits 0 when there is no drift"; check 10) Declared guard: a device row that reached the plan today would be a skipped row, which `--check` ignores, so dropping converge's row filter leaves it green; it catches a device row counted as drift."""
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), device_row()])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_device_listing(physical_device(PHONE_UDID))

        result = self.converge("--check")

        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))
        self.assertEqual([], self.devicectl_calls())


if __name__ == "__main__":
    unittest.main()
