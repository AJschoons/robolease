"""`status` for a spec with simulator rows is byte for byte as at the base, `source` included (011's
D10, Goal; U3 rule L6). Each expected output below is derived from the base's code at `7e9b87b`
(`cli.status`, `cli.status_text`, `cli.status_line`, `broker.report`, `broker.slot_entry`,
`listing.obtain`): a simulator-only pool, a pool of a simulator and an emulator, the same with
`simctl list` failing and no cache (the base reports `source` `"none"`, prints "No pool device found
in the listing (listing source: none).", and exits 0, its Android slot being known), and a
simulator-only pool read from the cache.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`; the
`simctl list` retry wait is 0 through its seam. `Example Sim 1` is listed as device `<1>`, shut down,
on `iPhone 17 Pro` and `iOS 27.2`; `Example_AVD_1` is in the AVD home."""
import unittest

from tests.lease_harness import (
    AVD_1, CLOCK, SIM_NAME, SIM_SLOT, AndroidTestCase, formats_rows, row, sim,
)

SIM_LINE = "slot 1  Example Sim 1  iPhone 17 Pro  iOS 27.2  free  shut down  00000000-0000-0000-0000-000000000001"
AVD_LINE = "slot 11  Example_AVD_1  free  shut down  Example_AVD_1"
FREE_SIM_ENTRY = ('{"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro", '
                  '"runtime": "iOS 27.2", "state": "free", "device_id": "00000000-0000-0000-0000-000000000001", '
                  '"booted": false, "owner": null, "folder": null, "evidence": null, "note": null, '
                  '"reserved_at": null, "serial": null, "adb_server_port": null}')
MISSING_SIM_ENTRY = ('{"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro", '
                     '"runtime": "iOS 27.2", "state": "missing", "device_id": null, "booted": null, "owner": null, '
                     '"folder": null, "evidence": null, "note": null, "reserved_at": null, "serial": null, '
                     '"adb_server_port": null}')
FREE_AVD_ENTRY = ('{"slot": 11, "kind": "android-emulator", "name": "Example_AVD_1", "model": null, '
                  '"runtime": null, "state": "free", "device_id": "Example_AVD_1", "booted": false, "owner": null, '
                  '"folder": null, "evidence": null, "note": null, "reserved_at": null, "serial": null, '
                  '"adb_server_port": null}')

SIMULATOR_ONLY_TEXT = SIM_LINE + "\n\n1 of 1 slots free\n"
SIMULATOR_ONLY_JSON = ('{"schema": 1, "source": "simctl", "slots": [' + FREE_SIM_ENTRY
                       + '], "reaped": [], "waiting": []}\n')
MIXED_TEXT = SIM_LINE + "\n" + AVD_LINE + "\n\n2 of 2 slots free\n"
MIXED_JSON = ('{"schema": 1, "source": "simctl", "slots": [' + FREE_SIM_ENTRY + ", " + FREE_AVD_ENTRY
              + '], "reaped": [], "waiting": []}\n')
MIXED_LISTING_FAILED_TEXT = "No pool device found in the listing (listing source: none).\n"
MIXED_LISTING_FAILED_JSON = ('{"schema": 1, "source": "none", "slots": [' + MISSING_SIM_ENTRY + ", " + FREE_AVD_ENTRY
                             + '], "reaped": [], "waiting": []}\n')
SIMULATOR_ONLY_FROM_CACHE_TEXT = (SIM_LINE + "\n\n1 of 1 slots free\n"
                                  "Device states are from the listing cache: xcrun simctl list failed.\n")


class BasePool(AndroidTestCase):
    """Now = CLOCK, the retry wait 0; `Example Sim 1` listed and `Example_AVD_1` in the AVD home."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1)


# MARK: - L6 · a spec with simulator rows reads byte for byte as at the base (D10)

class SimulatorOnly(BasePool):
    """The spec's one row is slot 1, `Example Sim 1`."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(SIM_SLOT, SIM_NAME)])

    def test_prints_the_bases_text_and_exits_0__for_status(self):
        """the text and exit are the base's, byte for byte (L6 "Byte for byte as at the base"; D10 "Every other spec is read as at the base"; base `7e9b87b` `status_text`; L6.1)"""
        result = self.status()

        self.assertEqual((0, SIMULATOR_ONLY_TEXT), (result.returncode, result.stdout))

    def test_prints_the_bases_json_with_source_simctl_and_exits_0__for_status_json(self):
        """the JSON, `source` `"simctl"` included, and the exit are the base's, byte for byte (L6 "`source` included"; base `7e9b87b` `broker.report`; L6.2)"""
        result = self.status("--json")

        self.assertEqual((0, SIMULATOR_ONLY_JSON), (result.returncode, result.stdout))


class SimulatorAndEmulator(BasePool):
    """The Formats spec: slot 1 `Example Sim 1` and slot 11 `Example_AVD_1`."""

    def setUp(self):
        super().setUp()
        self.given_spec(formats_rows())

    def test_prints_the_bases_text_and_exits_0__for_status(self):
        """both slots' lines and the count are the base's, byte for byte (L6; D10 — this spec has an `ios-simulator` row, so it is read as at the base; L6.3)"""
        result = self.status()

        self.assertEqual((0, MIXED_TEXT), (result.returncode, result.stdout))

    def test_prints_the_bases_json_with_source_simctl_and_exits_0__for_status_json(self):
        """the JSON, `source` `"simctl"` included, is the base's, byte for byte (L6 "`source` included"; L6.4)"""
        result = self.status("--json")

        self.assertEqual((0, MIXED_JSON), (result.returncode, result.stdout))


class SimulatorAndEmulatorListingFailed(SimulatorAndEmulator):
    """And `simctl list` exits 1, with no listing cache."""

    def setUp(self):
        super().setUp()
        self.fake.set_exit("list", 1)

    def test_prints_the_bases_no_pool_device_line_and_exits_0__for_status(self):
        """the base's one line, "No pool device found in the listing (listing source: none).", and exit 0, its Android slot being known — an Android-only spec's new text form must not leak into a spec with a simulator row (L6; D10 "Every other spec is read as at the base"; hotspot "`devices_of` and `status` — the source change must not alter a simulator pool's `source` or exit"; L6.5)"""
        result = self.status()

        self.assertEqual((0, MIXED_LISTING_FAILED_TEXT), (result.returncode, result.stdout))

    def test_prints_the_bases_json_with_source_none_and_exits_0__for_status_json(self):
        """the JSON is the base's, `source` `"none"`, slot 1 `missing` and slot 11 `free` (L6 "`source` included"; L6.6)"""
        result = self.status("--json")

        self.assertEqual((0, MIXED_LISTING_FAILED_JSON), (result.returncode, result.stdout))

    # Inherited from SimulatorAndEmulator, these two would assert a working listing.
    test_prints_the_bases_text_and_exits_0__for_status = None
    test_prints_the_bases_json_with_source_simctl_and_exits_0__for_status_json = None


class SimulatorOnlyFromTheCache(BasePool):
    """The spec's one row is slot 1, `Example Sim 1`; `simctl list` exits 1, and a listing cache
    fetched 1,000 seconds ago lists `Example Sim 1`."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(SIM_SLOT, SIM_NAME)])
        self.given_cache([sim(SIM_NAME, 1)], CLOCK - 1000)
        self.fake.set_exit("list", 1)

    def test_prints_the_bases_text_with_its_cache_line_and_exits_0__for_status(self):
        """the slot line, the count and the base's cache line, byte for byte (L6 "`source` included": the cache's; base `7e9b87b` `status_text`; L6.7)"""
        result = self.status()

        self.assertEqual((0, SIMULATOR_ONLY_FROM_CACHE_TEXT), (result.returncode, result.stdout))


if __name__ == "__main__":
    unittest.main()
