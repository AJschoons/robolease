"""`status` for a spec with an `android-emulator` row and no `ios-simulator` row (011's A7, D10; U3
rule L5): no simulator listing is fetched, so `xcrun` never runs; `source` is `"none"`; the exit is
0 when at least one Android slot's AVD is listed, the base's rule for a pool, and 4 when none is;
the text form prints the slots.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`. The
spec has one row, slot 11 `Example_AVD_1` on console port 5600 behind adb server 5701; the fake
`xcrun` would list `Example Sim 1` if it were asked."""
import unittest

from tests.lease_harness import (
    ADB_SERVER_PORT, ANDROID_SLOT, AVD_1, CLOCK, CONSOLE_PORT, OWNER, SERIAL, SIM_NAME, AndroidTestCase, android_row,
    sim, slot_entry, slot_lines_with,
)

NO_POOL_DEVICE = "No pool device found"


class AndroidOnlyPool(AndroidTestCase):
    """Slot 11 alone, its AVD in the AVD home; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([android_row(ANDROID_SLOT, AVD_1, CONSOLE_PORT, ADB_SERVER_PORT)])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1)


# MARK: - L5 · an Android-only spec: source "none", exit 0 with its AVD listed, no xcrun (A7, D10)

class AndroidOnlyStatusJson(AndroidOnlyPool):

    def test_reports_source_none_and_exits_0__for_status_json(self):
        """`source` is `"none"` and the exit is 0 — no simulator listing was read, and the pool is known by its AVD (L5 "`source` is `"none"`, exit 0"; A7 (a) "`status`'s `source` is `"none"`, its exit is 0 when at least one Android slot's AVD is listed"; L5.1)"""
        result, status = self.status_json()

        self.assertEqual((0, "none"), (result.returncode, status["source"]), result.stderr)

    def test_runs_no_xcrun__for_status_json(self):
        """the fake `xcrun` receives no call — a Mac with no Xcode, or a sandbox that refuses `simctl`, still shows its emulators (L5 "`xcrun` never runs (A7)"; D10 "fetch no simulator listing"; L5.2)"""
        self.status_json()

        self.assertEqual([], self.fake.calls())

    def test_shows_slot_11_free_on_example_avd_1__for_status_json(self):
        """slot 11's entry reads `free` on `Example_AVD_1` (L5 "its AVDs listed"; A7; L5.3)"""
        _, status = self.status_json()

        entry = slot_entry(status, ANDROID_SLOT)
        self.assertEqual(("free", AVD_1), (entry["state"], entry["device_id"]))


class AndroidOnlyStatusText(AndroidOnlyPool):

    def test_prints_slot_11_free_on_example_avd_1_and_exits_0__for_status(self):
        """the text form has slot 11's line with `Example_AVD_1` and `free`, says no "No pool device found", and exits 0 (L5 "the text form prints the slots"; A7 (a) "and the text form prints the slots"; L5.4)"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(slot_lines_with(result.stdout, ANDROID_SLOT, AVD_1, "free"), result.stdout)
        self.assertNotIn(NO_POOL_DEVICE, result.stdout)

    def test_runs_no_xcrun__for_status(self):
        """the text form runs no `xcrun` either (L5 "`status`, `status --json` … `xcrun` never runs"; L5.5)"""
        self.status()

        self.assertEqual([], self.fake.calls())


class AndroidOnlyBesideAListingCache(AndroidOnlyPool):
    """A listing cache from an earlier simulator pool is in the state directory."""

    def setUp(self):
        super().setUp()
        self.given_cache([sim(SIM_NAME, 1)], CLOCK - 10)

    def test_reports_source_none_and_runs_no_xcrun__for_status_json_beside_a_listing_cache(self):
        """`source` stays `"none"`, not `"cache"`, and `xcrun` is not run — the cache is a simulator listing, and this spec reads none (A7 (a) "Neither fetches a `simctl` listing; `status`'s `source` is `"none"`"; L5.6) (assumed Q7)"""
        _, status = self.status_json()

        self.assertEqual(("none", []), (status["source"], self.fake.calls()))


class AndroidOnlyHeldLease(AndroidOnlyPool):
    """`session-abc` holds slot 11, its emulator running."""

    def setUp(self):
        super().setUp()
        held, _ = self.given_held_android_lease(owner=OWNER)
        self.given_store(held)

    def test_shows_slot_11_leased_to_session_abc_on_emulator_5600_and_5701__for_status_json(self):
        """slot 11 reads `leased` to `session-abc` with `emulator-5600` and 5701, and nothing is reaped — a `source` of `"none"` does not make the pool unknown to the reaper (L5; A7 "the base's rule for a pool"; 010's D6; L5.7)"""
        _, status = self.status_json()

        entry = slot_entry(status, ANDROID_SLOT)
        self.assertEqual(("leased", OWNER, SERIAL, ADB_SERVER_PORT, []),
                         (entry["state"], entry["owner"], entry["serial"], entry["adb_server_port"], status["reaped"]))


class AndroidOnlyNoAvdListed(AndroidOnlyPool):
    """The AVD home is there and empty."""

    def setUp(self):
        super().setUp()
        self.given_avds()

    def test_exits_4_with_source_none_and_no_xcrun__for_status_json_when_no_avd_is_listed(self):
        """exit 4, `source` `"none"`, and no `xcrun` call — with no Android slot's AVD listed the pool is unknown, as at the base (A7 (a) "its exit is 0 when at least one Android slot's AVD is listed, the base's rule for a pool (`broker.py:116-117`)"; D10; L5.8)"""
        result, status = self.status_json()

        self.assertEqual((4, "none", []), (result.returncode, status["source"], self.fake.calls()), result.stderr)


if __name__ == "__main__":
    unittest.main()
