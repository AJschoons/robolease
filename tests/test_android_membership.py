"""Membership (D5) and a failed listing (D6). An Android row's device is the AVD of its name when
the AVD home holds `<name>.ini`; a file whose stem is not in the name form is ignored; a simulator
never matches an Android row nor an AVD a simulator row; no SDK tool runs for a spec with no
Android row. A simulator listing that failed leaves a simulator lease as it was while AVDs are
listed. The AVD home's own reading, an absent or unreadable one included, is
`tests/test_avd_home_listing.py`'s.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, AVD_2, CLOCK, OTHER_OWNER, OWNER, SIM_NAME, AndroidTestCase, both_streams, device_id,
    android_row, lease, row, sim, slot_entry,
)

IGNORED_LINE = "INFO    | fake-avd-listing-noise-Rt4"


class MembershipPool(AndroidTestCase):
    """The Formats pool: slot 1 `Example Sim 1` listed as `<1>`, slot 11 `Example_AVD_1`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()


# MARK: - R3 · an Android slot's device is the AVD the AVD home lists by its name (D5)

class AvdMembership(MembershipPool):

    def test_shows_slot_11_free_with_device_id_example_avd_1__when_the_listing_prints_it_beside_another_line(self):
        """the AVD's own line makes slot 11 its device and the `INFO |` line is ignored — the device id is the AVD name (D5 "when `emulator -list-avds` prints that name on a line of its own; lines that are not a name in D2's form are ignored. The device id is the AVD name"; U1 "slot 11 is `free` with `device_id` `Example_AVD_1`")"""
        self.given_avds(AVD_1, IGNORED_LINE)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("free", AVD_1), (slot_entry(status, ANDROID_SLOT)["state"],
                                           slot_entry(status, ANDROID_SLOT)["device_id"]))

    def test_prints_nothing_of_the_ignored_line__in_status_and_status_json(self):
        """a listing line that is not a name is never echoed — what the emulator prints is not text other agents should read (D5 "lines that are not a name … are ignored"; D18 "Nothing the emulator or `adb` printed is echoed")

        Declared guard: status prints rows, never listed lines, so no single edit echoes one; it
        protects against a change that prints the raw listing, for instance in a missing slot's line."""
        self.given_avds(AVD_1, IGNORED_LINE)

        printed = [both_streams(self.status()), both_streams(self.status("--json"))]

        self.assertEqual([], [text for text in printed if "fake-avd-listing-noise" in text])

    def test_shows_slot_11_missing_with_no_device__when_the_listing_does_not_print_its_name(self):
        """an AVD the emulator does not list is no device: `missing`, `device_id` null (D5; U1 "It does not print the name: `missing`")"""
        self.given_avds(AVD_2)

        _, status = self.status_json()

        self.assertEqual(("missing", None), (slot_entry(status, ANDROID_SLOT)["state"],
                                             slot_entry(status, ANDROID_SLOT)["device_id"]))

    def test_exits_4_with_no_emulator_start__for_kind_android_emulator_when_the_only_android_row_is_missing(self):
        """the only Android row having no device, an Android request can never be met (D3, D5; U1 "`acquire --kind android-emulator` is exit 4, the only Android row having no device")"""
        self.given_avds(AVD_2)

        result = self.acquire_android(OWNER)

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual(([], []), (self.android.emulator_starts(), self.android.adb_calls()))

    def test_leaves_slot_11_missing__when_a_simulator_named_example_avd_1_is_listed(self):
        """a simulator never matches an Android row, whatever its name (D5 "A simulator never matches an Android row … whatever their names"; U1 "A simulator named `Example_AVD_1` leaves it `missing`")"""
        self.given_devices(sim(SIM_NAME, 1), sim(AVD_1, 2))
        self.given_avds()

        _, status = self.status_json()

        self.assertEqual("missing", slot_entry(status, ANDROID_SLOT)["state"])

    def test_leaves_a_simulator_row_missing__when_an_avd_of_its_name_is_listed(self):
        """an AVD never matches a simulator row, whatever its name (D5 "an AVD never matches a simulator row, whatever their names")"""
        self.given_spec([row(1, SIM_NAME), row(2, AVD_2), android_row(ANDROID_SLOT, AVD_1, 5600, 5701)])
        self.given_avds(AVD_1, AVD_2)

        _, status = self.status_json()

        self.assertEqual(("missing", None), (slot_entry(status, 2)["state"], slot_entry(status, 2)["device_id"]))


class SimulatorRowsOnly(AndroidTestCase):
    """A spec of simulator rows only, `<1>` and `<2>` listed, `session-abc` holding slot 2."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, SIM_NAME), row(2, "Example Sim 2")])
        self.given_devices(sim(SIM_NAME, 1), sim("Example Sim 2", 2))
        self.given_avds(AVD_1)
        self.given_store(lease(2, "Example Sim 2", 2, owner=OWNER, clock=CLOCK))

    def test_records_no_emulator_and_no_adb_call__for_status_acquire_release_and_reap(self):
        """with no Android row nothing runs the SDK's tools — a simulator-only machine may have no SDK at all (D5 "A spec with no Android row makes no `emulator` call"; U1 "With a spec of simulator rows only, no command records an `emulator` call")"""
        for label, command in (("status", lambda: self.status("--json")), ("acquire", lambda: self.acquire(OTHER_OWNER)),
                               ("release", lambda: self.release(OWNER)), ("reap", lambda: self.reap())):
            with self.subTest(label):
                result = command()

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual([], self.android.calls())


class FailedSimulatorListing(MembershipPool):

    def test_keeps_the_simulator_lease__after_status_when_simctl_list_fails_with_no_cache_and_the_avd_is_listed(self):
        """a listed AVD does not make the simulator listing known: a simulator lease is not reaped as vanished (D6 "The same holds the other way: a lease is `vanished` only when some slot of its own kind has a device"; U1 "`simctl list` failing with no cache, AVDs listed, and a simulator lease in the store: that lease is still there after `status`")"""
        mine = lease(1, SIM_NAME, 1, owner=OWNER, clock=CLOCK)
        self.given_store(mine)
        self.fake.set_exit("list", 1)

        self.status("--json")

        self.assertEqual([mine], self.stored_leases())


if __name__ == "__main__":
    unittest.main()
