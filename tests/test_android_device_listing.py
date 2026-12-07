"""The device listing (robolease-014 D4, D5, D11; U1 checks 6 and 7): a socket read of the default
adb server's answer to `host:devices-l`. It is unreadable when nothing listens, the reply is not
`OKAY`, it is not in D4's frame, or it runs past 5 seconds; a request of kind `android-device` is
then exit 4 naming the adb server and port 5037, and leases nothing, while `status` shows every
unheld, unreserved phone slot `unavailable`, `adb server unreachable`, and exits 0. It is never
cached, `ANDROID_ADB_SERVER_PORT` is not read, and no `adb` process is run.

The fake server stands in for the default server through D4's port seam. Every command runs as
`bin/robolease` under `tests.support.scratch_env`, set up by `tests/android_device_pool.py`. Now
is the clock seam, `CLOCK`."""
import time
import unittest

from tests.android_device_pool import (
    ADB_LIST_LIMIT_SEAM, FORMATS_ENTRY, FORMATS_FREE, NOT_AUTHORIZED, PHONE_SERIAL, PHONE_SLOT, UNREACHABLE,
    AndroidDeviceTestCase,
)
from tests.fake_adb_server import FakeAdbServer, usb_line
from tests.lease_harness import CLOCK, OWNER, slot_entry

# Slot 1's entry at the base (`tests/test_device_status.py`'s `BASE_SLOT_1`, green at ab0831e): a
# listed, shut-down, free simulator.
BASE_SLOT_1 = {"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro",
               "runtime": "iOS 27.2", "state": "free", "device_id": "00000000-0000-0000-0000-000000000001",
               "booted": False, "owner": None, "folder": None, "evidence": None, "note": None, "reserved_at": None,
               "serial": None, "adb_server_port": None}
# The seam's limit for a stall: a command still waiting past AT_ONCE_SECONDS did not give up.
QUICK_LIMIT_SECONDS = 1
AT_ONCE_SECONDS = 8
# Either side of D4's 5 seconds, with the seam unset: 3 is answered, 7 is given up.
WITHIN_FIVE_SECONDS = 3
PAST_FIVE_SECONDS = 7


class ListingPool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed and free; slot 30 `Example Phone`, listed `device`, so any
    refusal comes from the listing's failure alone. No store. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_phone_pool()


# MARK: - R7 · an unreadable listing: a phone request is exit 4 naming the adb server and 5037, and leases nothing (D4, D5; check 6)

class RequestWithUnreadableListing(ListingPool):

    def test_exits_4_naming_the_adb_server_on_5037_and_leasing_nothing__when_nothing_listens(self):
        """with no server listening the answer is unknown, never "no device": exit 4, not exit 3 (D5 "An unreadable listing is unknown, never \"no device\""; D4 "unreadable when nothing listens"; check 6)"""
        self.adb_server.refuse()

        result = self.acquire_phone(OWNER)

        self.assertAdbServerUnreachable(result)
        self.assertEqual([], self.stored_leases())

    def test_says_to_run_adb_start_server_outside_a_sandbox__when_nothing_listens(self):
        """the message tells the person what to do — RoboLease never starts the server itself (D5 "says to start it outside a sandbox with `adb start-server`")"""
        self.adb_server.refuse()

        result = self.acquire(OWNER, "--slot", "30")

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertIn("adb start-server", result.stderr)
        self.assertIn("sandbox", result.stderr.lower())

    def test_exits_4_naming_the_adb_server_on_5037_and_leasing_nothing__for_a_fail_reply(self):
        """a reply that is not `OKAY` is unreadable (D4 "the reply is not `OKAY`"; check 6 "a `FAIL` reply")"""
        self.adb_server.answer_fail("device unavailable")

        result = self.acquire(OWNER, "--slot", "30")

        self.assertAdbServerUnreachable(result)
        self.assertEqual([], self.stored_leases())

    def test_exits_4_and_leases_nothing__for_a_reply_that_is_neither_okay_nor_fail(self):
        """a stranger on the port answering its own protocol is not the adb server (D4 "the reply is not `OKAY`")"""
        self.adb_server.answer_bytes(b"HTTP/1.1 400 Bad Request\r\n\r\n")

        result = self.acquire_phone(OWNER)

        self.assertAdbServerUnreachable(result)
        self.assertEqual([], self.stored_leases())

    def test_exits_4_and_leases_nothing__for_okay_followed_by_a_length_that_is_not_four_hex_digits(self):
        """`OKAY` then `zz1f` is out of frame — read as a listing it could grant a phone the server never listed (D4 "it is not in that frame"; check 6 "a reply out of frame")"""
        self.adb_server.answer_bytes(b"OKAYzz1f" + (PHONE_SERIAL + "\tdevice\n").encode("ascii"))

        result = self.acquire_phone(OWNER)

        self.assertAdbServerUnreachable(result)
        self.assertEqual([], self.stored_leases())

    def test_exits_4_and_leases_nothing__for_okay_and_a_body_shorter_than_its_length(self):
        """a body that ends before the length it announced is not "that many bytes" (D4 "read `OKAY`, four hex digits of length, and that many bytes") (assumed Q2)"""
        body = (PHONE_SERIAL + "\tdevice\n").encode("ascii")
        self.adb_server.answer_bytes(b"OKAY" + ("%04x" % (len(body) + 40)).encode("ascii") + body)

        result = self.acquire_phone(OWNER)

        self.assertAdbServerUnreachable(result)
        self.assertEqual([], self.stored_leases())

    def test_exits_4_within_a_few_seconds_and_leases_nothing__for_a_server_that_never_answers(self):
        """a server that reads the request and never answers is given up at the limit — the guard runs `status` on every command and must not hang (D4 "it runs past 5 seconds"; check 6 "a stall past the limit")"""
        self.given_adb_list_limit(QUICK_LIMIT_SECONDS)
        self.adb_server.stall()
        started = time.monotonic()

        result = self.acquire_phone(OWNER)

        self.assertLess(time.monotonic() - started, AT_ONCE_SECONDS)
        self.assertAdbServerUnreachable(result)
        self.assertEqual([], self.stored_leases())

    def test_runs_no_adb__when_nothing_listens(self):
        """with no server the command does not run `adb` to start one — a client finding no server starts it, maybe inside a sandbox that cannot see USB (D4 "RoboLease runs no `adb` process for this kind"; D5 "RoboLease never starts, stops or restarts it")"""
        self.adb_server.refuse()

        self.acquire_phone(OWNER)

        self.assertEqual([], self.adb_calls())


# MARK: - R7 · D4's limit is 5 seconds (D4)

class FiveSecondLimit(ListingPool):

    def setUp(self):
        super().setUp()
        self.seams.pop(ADB_LIST_LIMIT_SEAM, None)

    def test_grants_slot_30__when_the_server_answers_after_3_seconds(self):
        """an answer inside 5 seconds is read (D4 "It is unreadable when … it runs past 5 seconds")"""
        self.adb_server.answer_after(WITHIN_FIVE_SECONDS)

        result = self.acquire_phone(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(PHONE_SLOT, self.printed_lease(result).get("slot"))

    def test_exits_4__when_the_server_answers_after_7_seconds(self):
        """an answer past 5 seconds is not waited for (D4 "runs past 5 seconds")"""
        self.adb_server.answer_after(PAST_FIVE_SECONDS)

        result = self.acquire_phone(OWNER)

        self.assertAdbServerUnreachable(result)


# MARK: - R7 · with an unreadable listing `status` exits 0 and shows the phone unreachable (D5, D11; check 7)

class StatusWithUnreadableListing(ListingPool):

    def assertUnreachableEntry(self):
        result, entry = self.slot_30()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_ENTRY, reason=UNREACHABLE), entry)

    def test_shows_slot_30_unreachable_slot_1_as_at_the_base_and_exits_0__when_nothing_listens(self):
        """`status` still exits 0, slot 30 is `unavailable`, `adb server unreachable`, and slot 1 is untouched — exit 4 here would leave the guard blind (D5, D11 "`status` exits 0 whenever the spec has an `android-device` row, the listing read or not"; check 7 "Listing unreadable: `unavailable`, `adb server unreachable`, exit 0, slot 1 as at the base")"""
        self.adb_server.refuse()

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_ENTRY, reason=UNREACHABLE), slot_entry(status, PHONE_SLOT))
        self.assertEqual(BASE_SLOT_1, slot_entry(status, 1))

    def test_shows_slot_30_adb_server_unreachable__for_a_fail_reply(self):
        """a `FAIL` reply reads as unreachable in `status` too (D4, D5; check 7)"""
        self.adb_server.answer_fail("device unavailable")

        self.assertUnreachableEntry()

    def test_shows_slot_30_adb_server_unreachable__for_a_reply_out_of_frame(self):
        """a reply out of frame reads as unreachable (D4, D5; check 7)"""
        self.adb_server.answer_bytes(b"OKAYzz1f" + (PHONE_SERIAL + "\tdevice\n").encode("ascii"))

        self.assertUnreachableEntry()

    def test_shows_slot_30_adb_server_unreachable__for_a_server_that_never_answers(self):
        """a stalled server reads as unreachable once the limit passes (D4, D5; check 7)"""
        self.given_adb_list_limit(QUICK_LIMIT_SECONDS)
        self.adb_server.stall()

        self.assertUnreachableEntry()


# MARK: - R7 · the listing is never cached, and only the seam moves where it is read (D4)

class ReadEachTime(ListingPool):

    def test_shows_not_authorized__for_a_status_after_the_phone_turned_unauthorized(self):
        """each command reads the listing afresh — a cached `device` would grant a phone that has since asked for authorization (D4 "is never cached")"""
        first, entry = self.slot_30()
        self.assertEqual((0, FORMATS_FREE), (first.returncode, entry), first.stderr)
        self.given_phone_state("unauthorized")

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(NOT_AUTHORIZED, entry["reason"])

    def test_grants_slot_30_and_connects_nothing_to_its_port__when_android_adb_server_port_names_another_server(self):
        """`ANDROID_ADB_SERVER_PORT` does not move the read: a second server named there, listing the phone unauthorized, is never asked (D4 "`ANDROID_ADB_SERVER_PORT` is not read")"""
        other = FakeAdbServer()
        self.addCleanup(other.stop)
        other.set_devices(usb_line(PHONE_SERIAL, "unauthorized"))

        result = self.acquire_phone(OWNER, env=self.env(ANDROID_ADB_SERVER_PORT=str(other.port)))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((PHONE_SLOT, 0), (self.printed_lease(result).get("slot"), other.connection_count()))


if __name__ == "__main__":
    unittest.main()
