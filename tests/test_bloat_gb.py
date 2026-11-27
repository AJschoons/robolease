"""The spec's `bloat_gb` key (D11): optional, and when present a finite JSON number greater than 0;
any other value is 001's D14 error, exit 5 naming the key, from every verb of both commands —
`robolease acquire`, `release`, `status` and `run`, and `robolease-admin converge` in all three
modes.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import CLOCK, OWNER, LeaseTestCase, row, sim

# Outside D11's form: zero, negative, text, a boolean, and the two non-finite numbers Python's JSON
# reader accepts (`NaN`, `Infinity`).
OUTSIDE_THE_FORM = (0, -1, "10", True, float("nan"), float("inf"))


class BloatGbPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2; only slot 1's device `<1>` is listed, so a converge that read the
    spec would have slot 2 to create. A test writes the spec with the `bloat_gb` it is about."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("Example Sim 1", 1))

    def given_bloat_gb(self, value):
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")], bloat_gb=value)

    def assertNamesBloatGb(self, result):
        """Exit 5, the key named on standard error, and no traceback (001's D14)."""
        self.assertEqual(5, result.returncode, result.stderr)
        self.assertIn("bloat_gb", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


# MARK: - R6 · `bloat_gb` outside its form is exit 5 naming the key, from every verb (D11)

class BloatGbForm(BloatGbPool):

    def test_exits_5_naming_bloat_gb__for_status_with_a_bloat_gb_outside_its_form(self):
        """`status` refuses a `bloat_gb` that is not a finite number above 0 — the one spec must read the same everywhere (D11 "a finite JSON number greater than 0, else 001's D14 error"; U2 "from every verb of both commands")"""
        for value in OUTSIDE_THE_FORM:
            with self.subTest(bloat_gb=value):
                self.given_bloat_gb(value)

                self.assertNamesBloatGb(self.status("--json"))

    def test_exits_5_naming_bloat_gb_and_grants_nothing__for_acquire_with_a_bloat_gb_outside_its_form(self):
        """`acquire` refuses it and leases nothing — a spec converge refuses must not lease either (D11; U2 "from every verb of both commands")"""
        for value in OUTSIDE_THE_FORM:
            with self.subTest(bloat_gb=value):
                self.given_bloat_gb(value)

                result = self.acquire(OWNER)

                self.assertNamesBloatGb(result)
                self.assertEqual([], self.stored_leases())

    def test_exits_5_naming_bloat_gb__for_release_with_a_bloat_gb_outside_its_form(self):
        """`release` refuses it (D11; U2 "from every verb of both commands")"""
        for value in OUTSIDE_THE_FORM:
            with self.subTest(bloat_gb=value):
                self.given_bloat_gb(value)

                self.assertNamesBloatGb(self.release(OWNER))

    def test_exits_5_naming_bloat_gb_and_starts_nothing__for_run_with_a_bloat_gb_outside_its_form(self):
        """`run` refuses it before the command starts (D11; U2 "from every verb of both commands")"""
        command, marker = self.given_never_started_command()
        for value in OUTSIDE_THE_FORM:
            with self.subTest(bloat_gb=value):
                self.given_bloat_gb(value)

                result = self.robolease_run("--", *command)

                self.assertNamesBloatGb(result)
                self.assertFalse(marker.exists())

    def test_exits_5_naming_bloat_gb__for_converge_with_a_bloat_gb_outside_its_form(self):
        """the dry run refuses it — a limit it cannot read would size nothing, or everything (D11; D5 "An unreadable spec … exit 5")"""
        for value in OUTSIDE_THE_FORM:
            with self.subTest(bloat_gb=value):
                self.given_bloat_gb(value)

                self.assertNamesBloatGb(self.converge())

    def test_exits_5_naming_bloat_gb_and_creates_nothing__for_converge_apply_with_a_bloat_gb_outside_its_form(self):
        """apply refuses it and creates nothing, though slot 2 is missing — the spec is refused whole (D11; D5 "An unreadable spec … exit 5")"""
        for value in OUTSIDE_THE_FORM:
            with self.subTest(bloat_gb=value):
                self.given_bloat_gb(value)

                result = self.converge("--apply")

                self.assertNamesBloatGb(result)
                self.assertEqual([], self.changes())

    def test_exits_5_naming_bloat_gb__for_converge_check_with_a_bloat_gb_outside_its_form(self):
        """the check refuses it with exit 5, not 1 — a broken spec is not drift (D11; D5 "All of this holds for `--check` too")"""
        for value in OUTSIDE_THE_FORM:
            with self.subTest(bloat_gb=value):
                self.given_bloat_gb(value)

                self.assertNamesBloatGb(self.converge("--check"))

    def test_reads_the_spec__for_status_with_a_bloat_gb_of_10_or_of_0_000001(self):
        """a whole number and a small fraction above 0 are both inside the form — the bound must not refuse the 10 `init` writes, nor a tiny limit (D11 "a finite JSON number greater than 0"; Formats `"bloat_gb": 10`)"""
        for value in (10, 0.000001):
            with self.subTest(bloat_gb=value):
                self.given_bloat_gb(value)

                result = self.status("--json")

                self.assertEqual(0, result.returncode, result.stderr)


if __name__ == "__main__":
    unittest.main()
