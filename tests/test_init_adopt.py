"""`robolease-admin init --prefix TEXT` (D15): one row per available device named `TEXT <n>`, as
slot `n` with that device's model and runtime names, `runtime_id` only where two available
runtimes share the runtime's name; a name two devices carry gives no row; `default_runtime` is the
lowest slot's runtime; `"bloat_gb": 10`; and the file loads.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import runtime
from tests.lease_harness import (
    CLOCK, OTHER_MODEL, RUNTIME, RUNTIME_ID, SECOND_RUNTIME_ID, LeaseTestCase, row, sim,
)

PREFIX = "Example Sim"
OLDER_RUNTIME = "iOS 26.2"


class AdoptPool(LeaseTestCase):
    """No file at the scratch spec path. The fake lists `Example Sim 1` (`<1>`, iPhone 16e on
    iOS 26.2), `Example Sim 3` (`<3>`, iPhone 17 Pro on iOS 27.2), `Example Sim x` (`<4>`) and the
    human's `My Phone` (`<9>`): slot 1's model and runtime both differ from slot 3's, and the
    newest runtime is not slot 1's."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("Example Sim 1", 1, runtime=OLDER_RUNTIME, model=OTHER_MODEL),
                           sim("Example Sim 3", 3), sim("Example Sim x", 4), sim("My Phone", 9))


# MARK: - R4 · one row per available `TEXT <n>` device, as slot n (D15)

class Adopts(AdoptPool):

    def test_writes_rows_for_slots_1_and_3_with_their_devices_models_and_runtimes__for_prefix_example_sim(self):
        """slots 1 and 3 come from `Example Sim 1` and `Example Sim 3`, each with its own model and runtime; `Example Sim x` and `My Phone` give none — a crossed model or a human's device in the spec would be leased out (D15 "one row per available device named `TEXT <n>` … as slot `n` with that device's model and runtime names"; U3 `init --prefix`)"""
        result = self.init("--prefix", PREFIX)

        self.assertEqual((0, [row(1, "Example Sim 1", runtime=OLDER_RUNTIME, model=OTHER_MODEL),
                              row(3, "Example Sim 3")]),
                         (result.returncode, self.written_rows()), result.stderr)

    def test_names_slot_1s_runtime_the_default_runtime__for_prefix_example_sim(self):
        """`default_runtime` is the lowest slot's runtime, iOS 26.2, not the newest — the pool's default must be a runtime its devices are on (D15 "`default_runtime` is the lowest slot's runtime")"""
        self.init("--prefix", PREFIX)

        self.assertEqual(OLDER_RUNTIME, self.written("default_runtime"))

    def test_writes_bloat_gb_10__for_prefix_example_sim(self):
        """the written spec sets the size limit at 10 GB — without it no device is ever sized (D15 "It writes `\"bloat_gb\": 10`")"""
        self.init("--prefix", PREFIX)

        self.assertEqual(10, self.written("bloat_gb"))

    def test_writes_nothing_on_standard_error__for_prefix_example_sim(self):
        """adopted rows print no example row and need no line saying so — a line on every adopt would teach the maintainer to ignore standard error (D17)"""
        result = self.init("--prefix", PREFIX)

        self.assertEqual((0, ""), (result.returncode, result.stderr))

    def test_writes_only_schema_1_default_runtime_bloat_gb_and_devices__for_prefix_example_sim(self):
        """the prefix is not stored and no other key is added — a spec key the brief does not name is a schema change (Formats; Out of scope "a name prefix in the spec … no such key"; Decision authority "any spec key … that this brief does not name")"""
        self.init("--prefix", PREFIX)

        self.assertEqual((["bloat_gb", "default_runtime", "devices", "schema"], 1),
                         (sorted(self.written_spec() or {}), self.written("schema")))

    def test_shows_slots_1_and_3_free_in_status_json__on_the_spec_it_wrote(self):
        """`robolease status` reads the adopted pool with both slots free — a spec init writes but `robolease` cannot use is no start at all (D15 "The file it writes loads without error"; U3 "`robolease status --json` on it exits 0 with both slots `free`")"""
        self.init("--prefix", PREFIX)

        result, status = self.status_json()

        self.assertEqual((0, [(1, "free"), (3, "free")]),
                         (result.returncode, [(entry["slot"], entry["state"]) for entry in (status or {}).get("slots", [])]),
                         result.stderr)


# MARK: - R4 · `runtime_id` only where two available runtimes share the name (D15, D4)

class RuntimeIdOnAdoptedRows(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)

    def test_gives_row_1_its_runtime_id_and_row_3_none__when_a_second_available_runtime_shares_row_1s_runtime_name(self):
        """row 1 carries its device's runtime identifier and row 3, alone on its name, does not — without it row 1 would match devices on either iOS 27.2 (D15 "with `runtime_id` when two available runtimes share the runtime's name"; D4; U3 "A row carries `runtime_id` only when two available runtimes share its runtime's name")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 3", 3, runtime=OLDER_RUNTIME),
                           runtimes=[runtime(RUNTIME, SECOND_RUNTIME_ID)])

        result = self.init("--prefix", PREFIX)

        self.assertEqual((0, [row(1, "Example Sim 1", runtime_id=RUNTIME_ID), row(3, "Example Sim 3", runtime=OLDER_RUNTIME)]),
                         (result.returncode, self.written_rows()), result.stderr)

    def test_gives_no_runtime_id__when_the_other_runtime_of_that_name_is_unavailable(self):
        """an unavailable runtime does not count as sharing the name — a needless `runtime_id` pins the row to one runtime build (D15 "two available runtimes"; D8 "A runtime is available when the listing's `isAvailable` for it is true")"""
        self.given_devices(sim("Example Sim 1", 1), runtimes=[runtime(RUNTIME, SECOND_RUNTIME_ID, available=False)])

        result = self.init("--prefix", PREFIX)

        self.assertEqual((0, [row(1, "Example Sim 1")]), (result.returncode, self.written_rows()), result.stderr)

    def test_writes_no_row_for_a_device_whose_runtime_identifier_a_spec_refuses__and_the_spec_loads(self):
        """a runtime identifier outside the spec's `runtime_id` form gives its device no row — copied in, every verb would exit 5 on the spec init wrote (D15 "The file it writes loads without error"; D4 "1 to 128 characters of `[A-Za-z0-9._-]`") (gate F2)"""
        self.given_devices(sim("Example Sim 1", 1, runtime_id="bad id"), sim("Example Sim 3", 3, runtime=OLDER_RUNTIME),
                           runtimes=[runtime(RUNTIME, "bad id"), runtime(RUNTIME, SECOND_RUNTIME_ID)])

        result = self.init("--prefix", PREFIX)
        status = self.status("--json")

        self.assertEqual((0, [row(3, "Example Sim 3", runtime=OLDER_RUNTIME)], 0),
                         (result.returncode, self.written_rows(), status.returncode), result.stderr + status.stderr)


# MARK: - R5 · a name two devices carry gives no row and is named on standard error (D15)

class SharedAdoptedName(LeaseTestCase):
    """`<1>` and `<5>` are both `Example Sim 1` on iOS 27.2; `<3>` is `Example Sim 3`, iPhone 16e
    on iOS 26.2."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 1", 5),
                           sim("Example Sim 3", 3, runtime=OLDER_RUNTIME, model=OTHER_MODEL))

    def test_writes_no_row_for_example_sim_1_and_names_it_on_standard_error__when_two_devices_carry_it(self):
        """two devices with one name give no row, and the maintainer is told which name — a row there would be `ambiguous` forever, and picking one may pick the human's (D15 "Two devices with one such name give no row and are named on standard error"; 001's D22)"""
        result = self.init("--prefix", PREFIX)

        self.assertEqual([row(3, "Example Sim 3", runtime=OLDER_RUNTIME, model=OTHER_MODEL)], self.written_rows())
        self.assertIn("Example Sim 1", result.stderr)

    def test_exits_0__when_two_devices_carry_one_adopted_name(self):
        """the spec is still written, so init succeeded — exit 1 is "not converged" and belongs to converge alone (D3 "1 is new: what D9 and D10 call not converged"; 001's D2 "0 done")"""
        result = self.init("--prefix", PREFIX)

        self.assertEqual(0, result.returncode, result.stderr)

    def test_names_slot_3s_runtime_the_default_runtime__when_slot_1_has_no_row(self):
        """the lowest slot is the lowest one written, here 3 on iOS 26.2 — taking it from the unwritten slot 1 would name a runtime no row is on (D15 "`default_runtime` is the lowest slot's runtime")"""
        self.init("--prefix", PREFIX)

        self.assertEqual(OLDER_RUNTIME, self.written("default_runtime"))


# MARK: - R4 · `n` is a whole number of 1 or more with no leading zero, on an available device (D15)

class AdoptedNameForm(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)

    def test_writes_no_row__for_example_sim_01(self):
        """a leading zero is not the form — `Example Sim 01` and `Example Sim 1` would both claim slot 1 (D15 "a whole number of 1 or more with no leading zero"; U3 "`Example Sim 01` gives no row")"""
        self.given_devices(sim("Example Sim 01", 1))

        result = self.init("--prefix", PREFIX)

        self.assertEqual((0, []), (result.returncode, self.written_rows()), result.stderr)

    def test_writes_no_row__for_example_sim_0(self):
        """0 is not a slot — a row with slot 0 makes every verb exit 5 (D15 "a whole number of 1 or more"; 001's Formats "`slot` is a positive integer")"""
        self.given_devices(sim("Example Sim 0", 1))

        result = self.init("--prefix", PREFIX)

        self.assertEqual((0, []), (result.returncode, self.written_rows()), result.stderr)

    def test_writes_slot_10__for_example_sim_10(self):
        """a number of two digits, one of them 0, is slot 10 — reading only one digit, or refusing any 0, loses the device (D15 "`n` a whole number of 1 or more with no leading zero, as slot `n`")"""
        self.given_devices(sim("Example Sim 10", 10))

        result = self.init("--prefix", PREFIX)

        self.assertEqual((0, [row(10, "Example Sim 10")]), (result.returncode, self.written_rows()), result.stderr)

    def test_writes_no_row__for_an_unavailable_example_sim_2(self):
        """an unavailable device is not adopted — its row would be `missing` from the first `status` (D15 "one row per available device"; 001's D16)"""
        self.given_devices(sim("Example Sim 2", 2, available=False))

        result = self.init("--prefix", PREFIX)

        self.assertEqual((0, []), (result.returncode, self.written_rows()), result.stderr)


if __name__ == "__main__":
    unittest.main()
