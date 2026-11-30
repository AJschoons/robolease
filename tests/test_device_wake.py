"""The wake call (robolease-013 D7; U2 check 2): in an `acquire` or `run` of kind `ios-device`,
after the first device listing, one `devicectl device info lockState --device <UDID>` for each slot
the request could be granted that is neither leased nor reserved and whose device is listed, paired
and Developer Mode on but not connected, in slot order, its result ignored and given up after 5
seconds; then exactly one more listing, which decides. No such slot, no wake call and no second
listing; `status` never wakes.

The fake `xcrun` lists a device `connected` once a `lockState` call naming it is recorded when the
test says so (`given_wake_on_lock_state`). Every command runs as `bin/robolease` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`,
except in `WakeCallInRun`, where a run renews on the real clock."""
import time
import unittest

from tests.fake_xcrun import DEVICE_LIST, LOCK_STATE, physical_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, PHONE_UDID, SECOND_PHONE_NAME, SECOND_PHONE_SLOT, SECOND_PHONE_UDID, LeaseTestCase,
    device_lease, device_row, reservation, row, sim, slot_entry, slot_lines_with,
)

LIST_WAKE_LIST = [DEVICE_LIST, LOCK_STATE, DEVICE_LIST]
ONE_LISTING = [DEVICE_LIST]
STALLED_SECONDS = 30
WITHIN_THE_LIMIT_AND_MORE = 15


def disconnected(udid):
    """A listed, paired, Developer Mode on phone whose connection reads `disconnected`."""
    return physical_device(udid, connection_state="disconnected")


class WakePool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed and free; slot 20 `Example Phone`, its phone
    disconnected. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(disconnected(PHONE_UDID))

    def given_two_phones(self, *entries):
        """Slots 21 and 20 in the spec, in that order, and the device listing holding `entries`."""
        self.given_spec([row(1, "Example Sim 1"), device_row(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_UDID),
                         device_row()])
        self.given_device_listing(*entries)

    def assertWokeOnce(self, udid):
        """One wake call, naming `udid` with one `--device` (Q6: other options are not pinned)."""
        calls = [argv for argv in self.devicectl_calls() if argv[:4] == ["devicectl", "device", "info", "lockState"]]
        self.assertEqual(1, len(calls), self.devicectl_calls())
        self.assertEqual((1, [udid]), (calls[0].count("--device"), self.wake_targets()))


# MARK: - R5 · a disconnected candidate gets one wake call, then one more listing decides (D7; check 2)

class WakeCall(WakePool):

    def test_grants_slot_20__when_the_wake_call_brings_the_disconnected_phone_back(self):
        """an idle wired phone reads `disconnected` until something talks to it; the wake call and the second listing turn that into a grant (D7; check 2 "`acquire --slot 20` exits 0")"""
        self.given_wake_on_lock_state(PHONE_UDID)

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((20, PHONE_UDID), (self.printed_lease(result)["slot"], self.printed_lease(result)["device_id"]))

    def test_lists_wakes_the_phone_and_lists_once_more__for_acquire_slot_20_when_the_phone_is_disconnected(self):
        """exactly one listing, one `lockState --device <UDID>`, one listing — any other `devicectl` call is outside the only two the tool may make (D7, D11; check 2 "the call log is one listing, one `device info lockState --device <UDID>`, one listing")"""
        self.given_wake_on_lock_state(PHONE_UDID)

        self.acquire(OWNER, "--slot", "20")

        self.assertEqual(LIST_WAKE_LIST, self.devicectl_operations())
        self.assertWokeOnce(PHONE_UDID)

    def test_exits_3_not_connected__when_the_phone_is_still_disconnected_after_the_wake_call(self):
        """the second listing decides: still `disconnected` is exit 3 `not connected` (D7 "which decides"; check 2 "Still `disconnected` after: exit 3 `not connected`")"""
        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr.lower(), 20, "not connected"), result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_makes_the_same_three_calls__when_the_phone_is_still_disconnected_after_the_wake_call(self):
        """one wake call, not a retry loop — a phone that will not wake must not hold the request up (check 2 "same three calls")"""
        self.acquire(OWNER, "--slot", "20")

        self.assertEqual(LIST_WAKE_LIST, self.devicectl_operations())

    def test_wakes_slot_20_then_slot_21_and_lists_once_more__for_kind_ios_device_with_two_disconnected_phones(self):
        """two candidates, two wake calls in slot order — not spec order or listing order — then one listing (D7 "in slot order"; check 2 "two wake calls in slot order, then one listing")"""
        self.given_two_phones(disconnected(SECOND_PHONE_UDID), disconnected(PHONE_UDID))
        self.given_wake_on_lock_state(PHONE_UDID, SECOND_PHONE_UDID)

        result = self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([DEVICE_LIST, LOCK_STATE, LOCK_STATE, DEVICE_LIST], [PHONE_UDID, SECOND_PHONE_UDID]),
                         (self.devicectl_operations(), self.wake_targets()))

    def test_wakes_slot_21_alone__for_kind_ios_device_when_slot_20_is_connected_and_21_is_not(self):
        """every candidate that is not connected is woken, the connected one is not (D7 "for each slot the request could be granted … not `connected`, one … `lockState`") (Q5)"""
        self.given_two_phones(physical_device(PHONE_UDID), disconnected(SECOND_PHONE_UDID))

        self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual((LIST_WAKE_LIST, [SECOND_PHONE_UDID]), (self.devicectl_operations(), self.wake_targets()))


# MARK: - R6 · no candidate to wake: no wake call and no second listing; status never wakes (D7; check 2)

class NoWakeCall(WakePool):

    def test_makes_no_wake_call__for_acquire_slot_21_when_only_slot_20_is_disconnected(self):
        """a slot request's only candidate is its slot — waking another phone would touch a device the request cannot get (D7 "for each slot the request could be granted")"""
        self.given_two_phones(disconnected(PHONE_UDID), physical_device(SECOND_PHONE_UDID))

        result = self.acquire(OWNER, "--slot", "21")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((21, ONE_LISTING), (self.printed_lease(result)["slot"], self.devicectl_operations()))

    def test_makes_one_listing_and_no_wake_call__for_acquire_kind_ios_device_by_the_holder_of_slot_20_when_slot_21_is_disconnected(self):
        """a holder's kind request renews its own lease, so it could be granted no other slot — no wake call for the disconnected slot 21 (D7 "for each slot the request could be granted"; D14 "renews its lowest-slot one")"""
        self.given_two_phones(physical_device(PHONE_UDID), disconnected(SECOND_PHONE_UDID))
        self.given_store(device_lease(owner=OWNER, clock=CLOCK))

        result = self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((20, ONE_LISTING), (self.printed_lease(result)["slot"], self.devicectl_operations()))

    def test_makes_one_listing_and_no_wake_call__when_the_phone_is_not_listed(self):
        """nothing to wake when no physical entry has the UDID (D7 "whose device is listed"; check 2 "No wake call for a phone that is not listed")"""
        self.given_device_listing()

        self.acquire(OWNER, "--slot", "20")

        self.assertEqual(ONE_LISTING, self.devicectl_operations())

    def test_makes_one_listing_and_no_wake_call__when_the_phone_is_unpaired_and_disconnected(self):
        """an unpaired phone is not woken (D7 "paired"; check 2 "not paired")"""
        self.given_device_listing(physical_device(PHONE_UDID, pairing_state="unpaired", connection_state="disconnected"))

        self.acquire(OWNER, "--slot", "20")

        self.assertEqual(ONE_LISTING, self.devicectl_operations())

    def test_makes_one_listing_and_no_wake_call__when_developer_mode_is_off_and_the_phone_is_disconnected(self):
        """a phone with Developer Mode off is not woken (D7 "paired and Developer Mode on but not `connected`")"""
        self.given_device_listing(physical_device(PHONE_UDID, developer_mode=False, connection_state="disconnected"))

        self.acquire(OWNER, "--slot", "20")

        self.assertEqual(ONE_LISTING, self.devicectl_operations())

    def test_makes_one_listing_and_no_wake_call__when_another_owner_holds_the_disconnected_phone(self):
        """a phone another session holds is never woken by someone else's request, and the request is refused (D7 "not leased"; check 2 "leased")"""
        self.given_store(device_lease(owner=OTHER_OWNER, clock=CLOCK))

        result = self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual((3, ONE_LISTING), (result.returncode, self.devicectl_operations()), result.stderr)

    def test_makes_one_listing_and_no_wake_call__when_the_requester_holds_the_disconnected_phone(self):
        """the holder asking again renews rather than wakes (D7 "not leased"; D14 "usable or not")"""
        self.given_store(device_lease(owner=OWNER, clock=CLOCK))

        self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual(ONE_LISTING, self.devicectl_operations())

    def test_makes_one_listing_and_no_wake_call__when_the_disconnected_phone_is_reserved(self):
        """a reserved phone is the maintainer's; it is not woken and not granted (D7 "not reserved"; check 2 "reserved")"""
        self.given_store(reservations=[reservation(20)])

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((3, ONE_LISTING), (result.returncode, self.devicectl_operations()), result.stderr)

    def test_makes_one_listing_and_no_wake_call__when_the_phone_is_connected(self):
        """a connected phone needs no wake call (check 2 "none when every candidate is `connected`")"""
        self.given_device_listing(physical_device(PHONE_UDID))

        self.acquire(OWNER, "--slot", "20")

        self.assertEqual(ONE_LISTING, self.devicectl_operations())

    def test_makes_one_listing_and_no_wake_call_and_shows_not_connected__for_status_when_the_phone_is_disconnected(self):
        """`status` stays one listing — the guard runs it under its own 10-second limit — and so shows `not connected` (D7 "`status` never makes a wake call"; check 2 "none from `status`")"""
        self.given_wake_on_lock_state(PHONE_UDID)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((ONE_LISTING, "not connected"), (self.devicectl_operations(), slot_entry(status, 20)["reason"]))


# MARK: - R7 · the wake call's result is ignored and given up at its limit; the second listing still decides (D5, D7; check 2)

class WakeCallLimits(WakePool):

    def test_gives_up_a_stalled_wake_call_and_lists_once_more__within_15_seconds(self):
        """a wake call that hangs is given up within its 5 seconds and the second listing still runs — a hung `devicectl` must not hang the request (D7 "each within 5 seconds"; check 2 "A wake call that stalls is given up within its limit and the second listing still runs")"""
        self.given_wake_on_lock_state(PHONE_UDID)
        self.fake.set_delay(LOCK_STATE, STALLED_SECONDS)
        started = time.monotonic()

        result = self.acquire(OWNER, "--slot", "20")

        self.assertLess(time.monotonic() - started, WITHIN_THE_LIMIT_AND_MORE)
        self.assertEqual((0, LIST_WAKE_LIST), (result.returncode, self.devicectl_operations()), result.stderr)

    def test_grants_slot_20__when_the_wake_call_exits_1_and_the_second_listing_shows_it_connected(self):
        """the wake call's exit status is ignored; the second listing decides (D7 "its result ignored … then exactly one more listing, which decides")"""
        self.given_wake_on_lock_state(PHONE_UDID)
        self.fake.set_exit(LOCK_STATE, 1)

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(20, self.printed_lease(result)["slot"])

    def test_exits_4_naming_the_device_service__when_the_second_listing_fails(self):
        """the deciding listing failing is an unreadable listing, exit 4 — never a grant on the first listing's word (D7 "which decides"; D5)"""
        self.given_wake_on_lock_state(PHONE_UDID)
        self.fake.set_exits(DEVICE_LIST, [0, 1])

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((4, ""), (result.returncode, result.stdout), result.stderr)
        self.assertIn("device service", result.stderr.lower())
        self.assertIn("sandbox", result.stderr.lower())
        self.assertEqual([], self.stored_leases())


# MARK: - R5 · `run` wakes as `acquire` does (D7)

class WakeCallInRun(LeaseTestCase):
    """Slot 20's phone disconnected and woken by a wake call; the real clock."""

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(disconnected(PHONE_UDID))
        self.given_wake_on_lock_state(PHONE_UDID)

    def test_runs_the_command_with_the_woken_phone__for_run_slot_20(self):
        """`run` of kind `ios-device` makes the same wake call and second listing, and the command gets the phone (D7 "In an `acquire` or `run` of kind `ios-device`")"""
        probe = self.given_probe()

        result = self.robolease_run("--slot", "20", "--", *probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(PHONE_UDID, probe.device_variables()["ROBOLEASE_DEVICE_ID"])
        self.assertEqual(LIST_WAKE_LIST, self.devicectl_operations())


if __name__ == "__main__":
    unittest.main()
