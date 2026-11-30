"""The device listing (robolease-013 D4, D5; U1 check 6): `xcrun devicectl list devices` with
`--json-output <a file the command makes and removes>` and `--omit-deprecated-fields-in-json`. It
is unreadable when `xcrun` cannot run, exits non-zero, runs past 5 seconds, writes anything but
JSON, or its `info.jsonVersion` is not 5; an `ios-device` request then is exit 4 naming the device
service and a sandbox, and leases nothing. It is never cached, and `--listing` does not replace it.

The fake writes the listing to the `--json-output` path whatever its exit code, so a test of a
non-zero exit passes only when the exit status is read.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import os
import unittest

from tests.fake_xcrun import DEVICE_LIST, json_output_of, physical_device
from tests.lease_harness import (
    CLOCK, OWNER, PHONE_SLOT, PHONE_UDID, LeaseTestCase, device_row, row, sim,
)

# Past D4's limit with the seam at 1 second; a call never waited for this long passes the test.
STALL_SECONDS = 10
QUICK_LIMIT_SECONDS = 1
# Either side of D4's 5 seconds, with the seam unset: 3 is answered, 7 is given up.
WITHIN_FIVE_SECONDS = 3
PAST_FIVE_SECONDS = 7


class ListingPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed; slot 20 `Example Phone`, its device listed
    paired, Developer Mode on and connected, so any refusal comes from the listing's failure alone."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))

    def assertDeviceServiceUnreachable(self, result):
        """Exit 4, nothing on standard output, standard error naming the device service and a
        sandbox, and no lease stored (D5; check 6)."""
        self.assertEqual((4, ""), (result.returncode, result.stdout), result.stderr)
        self.assertIn("device service", result.stderr.lower())
        self.assertIn("sandbox", result.stderr.lower())
        self.assertEqual([], self.stored_leases())


# MARK: - R10 · a listing that cannot be read is unknown: an ios-device request is exit 4 naming the device service and a sandbox (D4, D5; check 6)

class UnreadableListing(ListingPool):

    def test_exits_4_naming_the_device_service_and_a_sandbox__when_xcrun_cannot_run(self):
        """no `xcrun` to run is an unreadable listing, not "no device" — the agent in a sandbox must learn why (D4 "when `xcrun` cannot run"; D5; check 6)"""
        self.fake.remove()

        self.assertDeviceServiceUnreachable(self.acquire(OWNER, "--slot", "20"))

    def test_exits_4_naming_the_device_service_and_a_sandbox__when_devicectl_exits_non_zero(self):
        """a non-zero exit is unreadable even though a listing was written — trusting it would lease a phone the service never vouched for (D4 "exits non-zero"; check 6)"""
        self.fake.set_exit(DEVICE_LIST, 1)

        self.assertDeviceServiceUnreachable(self.acquire(OWNER, "--slot", "20"))

    def test_exits_4_naming_the_device_service_and_a_sandbox__when_devicectl_stalls_past_the_limit(self):
        """a call still running at the limit is given up and unreadable — in a sandbox `devicectl` hangs, and the caller must not hang with it (D4 "runs past 5 seconds"; findings P7; check 6)"""
        self.given_device_list_limit(QUICK_LIMIT_SECONDS)
        self.fake.set_delay(DEVICE_LIST, STALL_SECONDS)

        self.assertDeviceServiceUnreachable(self.acquire(OWNER, "--slot", "20"))

    def test_exits_4_naming_the_device_service_and_a_sandbox__when_devicectl_writes_text_that_is_not_json(self):
        """a listing that is not JSON is unreadable (D4 "writes anything but JSON"; check 6)"""
        self.fake.set_device_listing_text("Devices:\nExample Device Name   connected\n")

        self.assertDeviceServiceUnreachable(self.acquire(OWNER, "--slot", "20"))

    def test_exits_4_naming_the_device_service_and_a_sandbox__for_json_version_4(self):
        """a listing of another JSON version is unreadable, even one that lists the phone usable — its fields may mean something else (D4 "its `info.jsonVersion` is not 5"; check 6)"""
        self.given_device_listing(physical_device(PHONE_UDID), json_version=4)

        self.assertDeviceServiceUnreachable(self.acquire(OWNER, "--slot", "20"))

    def test_exits_4_naming_the_device_service_and_a_sandbox__for_kind_ios_device_when_devicectl_exits_non_zero(self):
        """a kind request meets the same unreadable listing with the same exit 4 (D5 "an `ios-device` request is exit 4")"""
        self.fake.set_exit(DEVICE_LIST, 1)

        self.assertDeviceServiceUnreachable(self.acquire(OWNER, "--kind", "ios-device"))


# MARK: - R11 · the listing's limit is 5 seconds (D4)

class FiveSecondLimit(ListingPool):

    def test_grants_slot_20__when_devicectl_answers_after_3_seconds(self):
        """a listing that takes 3 seconds is inside D4's 5 — a shorter limit refuses a phone that answered (D4 "runs past 5 seconds")"""
        self.fake.set_delay(DEVICE_LIST, WITHIN_FIVE_SECONDS)

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(PHONE_SLOT, self.printed_lease(result).get("slot"))

    def test_exits_4__when_devicectl_would_answer_only_after_7_seconds(self):
        """a listing still running past 5 seconds is given up — a longer limit, with the guard's 10 seconds over `status`, lets the guard time out first (D4; D7 "D4's 5 seconds … stay under the guard's")"""
        self.fake.set_delay(DEVICE_LIST, PAST_FIVE_SECONDS)

        self.assertDeviceServiceUnreachable(self.acquire(OWNER, "--slot", "20"))


# MARK: - R12 · the listing is `list devices` with --json-output to a file the command removes, and --omit-deprecated-fields-in-json (D4)

class ListingCommand(ListingPool):

    def test_asks_for_the_json_without_deprecated_fields_in_a_file__for_an_ios_device_request(self):
        """one `devicectl list devices` carrying `--omit-deprecated-fields-in-json` and `--json-output` followed by a file, not `-` — without the flag every field comes twice, host names included (D4; findings P1)"""
        self.acquire(OWNER, "--slot", "20")

        calls = self.device_list_calls()
        self.assertEqual(1, len(calls), calls)
        self.assertIn("--omit-deprecated-fields-in-json", calls[0])
        self.assertNotIn(json_output_of(calls[0]), (None, "-"), calls[0])

    def test_leaves_no_file_at_the_json_output_path__after_the_command(self):
        """the file the listing went to is removed — a listing left behind keeps the device's name and host names on disk (D4 "a file the command makes and removes")"""
        self.acquire(OWNER, "--slot", "20")

        calls = self.device_list_calls()
        self.assertEqual(1, len(calls), calls)
        self.assertFalse(os.path.lexists(os.path.join(str(self.work), json_output_of(calls[0]))), calls[0])


# MARK: - R13 · the listing is never cached and not replaced by --listing (D4)

class NeverCached(ListingPool):

    def test_fetches_the_listing_twice__for_two_status_calls(self):
        """each `status` reads the device anew — a cached listing shows a phone unplugged a minute ago as free (D4 "never cached")"""
        self.status("--json")
        self.status("--json")

        self.assertEqual(2, len(self.device_list_calls()))

    def test_fetches_the_listing_and_grants_slot_20__for_slot_20_with_a_supplied_simulator_listing(self):
        """`--listing` supplies simulators only; the device listing is still fetched (D4 "not replaced by `--listing`, which supplies simulators")"""
        supplied = self.given_listing_file([sim("Example Sim 1", 1)])

        result = self.acquire(OWNER, "--slot", "20", "--listing", str(supplied))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(PHONE_SLOT, self.printed_lease(result).get("slot"))
        self.assertEqual(1, len(self.device_list_calls()))


if __name__ == "__main__":
    unittest.main()
