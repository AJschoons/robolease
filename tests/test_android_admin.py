"""`robolease-admin` and an Android row (D19): `converge`, `converge --apply`, `converge --check`
and `init` read simulator rows only, so an Android row is never created, deleted, counted as drift
or adopted; `reserve` and `unreserve` work on an Android slot as on any other.

Every command runs as `bin/robolease-admin` or `bin/robolease` under `tests.support.scratch_env`,
with the fake SDK, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ANDROID_KIND, ANDROID_SLOT, AVD_1, CLOCK, CREATE_LINE, DELETE_LINE, OWNER, AndroidTestCase, lines_with,
    reservation, row, sim, slot_entry,
)


class AdminPool(AndroidTestCase):
    """The Formats pool, both listed, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()


# MARK: - R13 · converge and init never plan, count or adopt an Android row (D19)

class ConvergeIgnoresAndroidRows(AdminPool):

    def test_names_no_create_or_delete_for_slot_11_and_runs_no_simctl_create__for_converge(self):
        """the dry run plans nothing for `Example_AVD_1` and exits 0 on a pool whose simulator matches — an Android row read as a simulator would plan a `simctl create` (D19 "an Android row is never created, deleted, sized, counted as drift or adopted"; U1 "`converge` and `converge --apply` name no create and no delete for slot 11 and record no `simctl create`")"""
        result = self.converge()

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual(([], [], []), (lines_with(result.stdout, AVD_1, kind=CREATE_LINE),
                                        lines_with(result.stdout, AVD_1, kind=DELETE_LINE), self.creates()))

    def test_creates_and_deletes_nothing_and_exits_0__for_converge_apply(self):
        """`--apply` makes no `simctl create` or `delete` for an Android row (D19; U1 "and record no `simctl create`")"""
        result = self.converge("--apply")

        self.assertEqual((0, []), (result.returncode, self.changes()), result.stdout + result.stderr)

    def test_prints_nothing_and_exits_0__for_converge_check_on_a_pool_whose_simulators_match(self):
        """`--check` is silent and exit 0: an Android row is not drift (D19 "never … counted as drift"; U1 "`converge --check` is silent, exit 0, on a pool whose simulators match")"""
        result = self.converge("--check")

        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))

    def test_prints_nothing_and_exits_0__for_converge_check_when_the_avd_is_not_listed(self):
        """a missing AVD is not drift until Android converge exists (D19; A10 "a missing AVD is not drift")"""
        self.given_avds()

        result = self.converge("--check")

        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))


class InitAdoptsNoAvd(AndroidTestCase):
    """No spec file; simulators `Example 2` and `Example 3` listed, and an AVD listed as `Example 1`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("Example 2", 2), sim("Example 3", 3))
        self.given_avds("Example 1")

    def test_writes_rows_for_the_two_simulators_only__for_init_prefix_example(self):
        """`init --prefix Example` writes slots 2 and 3 from the simulators and nothing for the AVD (D19 "an Android row is never … adopted"; U1 "With an AVD named `Example 1` listed beside simulators of that prefix, `init --prefix Example` writes no Android row")

        Declared guard: an AVD name has no space, so `list_avds` drops `Example 1` before the prefix
        form sees it; it protects against init adopting AVDs once the name form or the listing changes."""
        result = self.init("--prefix", "Example")

        self.assertEqual((0, [row(2, "Example 2"), row(3, "Example 3")]), (result.returncode, self.written_rows()),
                         result.stderr)


# MARK: - R13 · reserve and unreserve work on an Android slot (D19)

class ReserveAndroidSlot(AdminPool):

    def test_stores_slot_11s_reservation_and_exits_0__for_reserve_slot_11(self):
        """`reserve --slot 11` holds the Android slot for the maintainer (D19 "`reserve`, `unreserve` … work on an Android slot"; U1 "`reserve --slot 11`")"""
        result = self.reserve(ANDROID_SLOT)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([ANDROID_SLOT], [entry["slot"] for entry in self.stored_reservations()])

    def test_exits_3_with_no_start_and_no_adb_call__for_kind_android_emulator_on_a_reserved_slot_11(self):
        """a reserved slot 11 is never granted, and no emulator is started for it (D19; U1 "`reserve --slot 11` then `acquire --kind android-emulator` is exit 3")"""
        self.given_store(reservations=[reservation(ANDROID_SLOT)])

        result = self.acquire_android(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(([], []), (self.android.emulator_starts(), self.android.adb_calls()))

    def test_shows_slot_11_free__after_unreserve_slot_11(self):
        """`unreserve --slot 11` frees the Android slot (D19; U1 "`unreserve --slot 11` frees it")"""
        self.given_store(reservations=[reservation(ANDROID_SLOT)])

        result = self.unreserve("--slot", str(ANDROID_SLOT))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("free", slot_entry(self.status_json()[1], ANDROID_SLOT)["state"])

    def test_shows_slot_11_reserved_on_its_avd__for_a_reserved_slot_11(self):
        """`status` shows slot 11 `reserved`, still an Android slot on its AVD (D19; base: "A reserved slot's state is `reserved` in `status`, whatever its device does")"""
        self.given_store(reservations=[reservation(ANDROID_SLOT)])

        _, status = self.status_json()

        entry = slot_entry(status, ANDROID_SLOT)
        self.assertEqual(("reserved", ANDROID_KIND, AVD_1), (entry["state"], entry["kind"], entry["device_id"]))


if __name__ == "__main__":
    unittest.main()
