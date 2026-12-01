"""Membership (D5) and a failed listing (D6). An Android row's device is the AVD of its name when
`emulator -list-avds` prints that name on a line of its own; other lines are ignored; a simulator
never matches an Android row nor an AVD a simulator row; the AVD listing is fetched afresh by
each command, and not at all for a spec with no Android row. A listing that failed is unknown for
its own kind only: Android slots `missing` and no Android lease reaped, while simulators go on as
with no Android row, and the other way round.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_android import LIST_AVDS
from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, AVD_2, CLOCK, OTHER_OWNER, OWNER, SIM_NAME, AndroidTestCase, both_streams, device_id,
    emulator_record, android_lease, android_row, lease, row, sim, slot_entry,
)

IGNORED_LINE = "INFO    | fake-avd-listing-noise-Rt4"


class MembershipPool(AndroidTestCase):
    """The Formats pool: slot 1 `Example Sim 1` listed as `<1>`, slot 11 `Example_AVD_1`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()


# MARK: - R3 · an Android slot's device is the AVD `-list-avds` prints by its name (D5)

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

    def test_records_two_avd_listings__for_two_status_calls(self):
        """the AVD listing is fetched by each command, never cached (D5 "is fetched by every command that fetches a listing … and is not cached"; U1 "Two `status` calls record two `-list-avds` calls")"""
        self.status("--json")
        self.status("--json")

        self.assertEqual(2, len(self.android.avd_listings()))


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


# MARK: - R4 · a failed AVD listing is unknown for Android slots alone (D6)

class FailedAvdListing:
    """Mixed into a `MembershipPool`: `session-def` holds slot 11 on a running emulator, time
    limit renewed a minute ago, and the AVD listing fails as `given_failed_listing` says."""

    def setUp(self):
        super().setUp()
        pid = self.given_running_emulator()
        self.theirs = android_lease(owner=OTHER_OWNER, emulator=emulator_record(pid), clock=CLOCK)
        self.given_store(self.theirs)
        self.given_failed_listing()

    def test_keeps_the_android_lease__after_status(self):
        """an AVD listing that failed reaps no Android lease as vanished — an unknown listing is no proof the AVD is gone (D6 "no Android lease is reaped as `vanished`"; U1 "after `status` the lease is still there")"""
        self.status("--json")

        self.assertEqual([self.theirs], self.stored_leases())

    def test_shows_slot_11_missing__in_status_json(self):
        """every Android slot is `missing` while the AVD listing is unknown (D6 "every Android slot is `missing`"; U1 "slot 11 is `missing`")"""
        _, status = self.status_json()

        self.assertEqual("missing", slot_entry(status, ANDROID_SLOT)["state"])

    def test_shows_slot_1_free_on_its_device_as_with_no_android_row__in_status_json(self):
        """the simulator slot reads exactly as it would with no Android row in the spec (D6 "A listing that failed is unknown, per kind"; U1 "the simulator slots are as with no Android row")"""
        _, status = self.status_json()

        self.assertEqual({
            "slot": 1, "kind": "ios-simulator", "name": SIM_NAME, "model": "iPhone 17 Pro", "runtime": "iOS 27.2",
            "state": "free", "device_id": device_id(1), "booted": False, "owner": None, "folder": None,
            "evidence": None, "note": None, "reserved_at": None, "serial": None, "adb_server_port": None,
        }, slot_entry(status, 1))

    def test_exits_4_with_no_emulator_start__for_kind_android_emulator(self):
        """an Android request while the AVD listing is unknown can never be met now (D6 "an Android request is exit 4")"""
        self.given_store()

        result = self.acquire_android(OWNER)

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual(([], []), (self.android.emulator_starts(), self.android.adb_calls()))

    def test_grants_the_simulator__for_a_bare_acquire(self):
        """a failed AVD listing leaves simulator requests as they were (D6 "unknown, per kind"; D3)"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])


class AvdListingExits1(FailedAvdListing, MembershipPool):

    def given_failed_listing(self):
        """`-list-avds` exits 1 (U1 "The fake `emulator` exits 1 for `-list-avds`")."""
        self.android.set_exit(LIST_AVDS, 1)


class AvdListingRunsPastItsLimit(FailedAvdListing, MembershipPool):

    def given_failed_listing(self):
        """`-list-avds` blocks past its limit, 1 s through the seam, 60 s in use (U1 "and again
        blocks past the limit set short by its seam")."""
        self.given_avd_list_limit(1)
        self.android.block(LIST_AVDS)


class FailedSimulatorListing(MembershipPool):

    def test_keeps_the_simulator_lease__after_status_when_simctl_list_fails_with_no_cache_and_the_avd_is_listed(self):
        """a listed AVD does not make the simulator listing known: a simulator lease is not reaped as vanished (D6 "The same holds the other way: a lease is `vanished` only when some slot of its own kind has a device"; U1 "`simctl list` failing with no cache, AVDs listed, and a simulator lease in the store: that lease is still there after `status`")"""
        mine = lease(1, SIM_NAME, 1, owner=OWNER, clock=CLOCK)
        self.given_store(mine)
        self.fake.set_exit("list", 1)

        self.status("--json")

        self.assertEqual([mine], self.stored_leases())


# MARK: - R8 · the store's lock is never held across an AVD listing (D17)

class ListingOutsideTheLock(MembershipPool):

    def test_leaves_the_stores_lock_free__while_status_waits_on_the_avd_listing(self):
        """`status` holds no lock while `-list-avds` runs — a listing has a 60-second limit, and every command would wait it out (D17 "The lock is never held across a start, a stop or a listing"; Invariants "the store's lock is never held across `-list-avds`")"""
        self.given_store()
        self.android.block(LIST_AVDS)
        process = self.start_robolease("status", "--json", "--spec", str(self.spec_path))
        self.wait_until_sdk_blocked(LIST_AVDS, process)

        self.assertTrue(self.lock_is_free())


if __name__ == "__main__":
    unittest.main()
