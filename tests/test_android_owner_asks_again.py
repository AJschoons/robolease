"""The owner asks again (D13), and two owners for one slot (D8). `acquire --kind android-emulator`
by an owner that holds an Android lease renews it; a `held` lease whose emulator is provably gone is
started again on the same slot; a `starting` one not abandoned is exit 3 saying the slot is
starting. While one owner's start runs, another owner's request for the slot is exit 3.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK, set up
by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`; D8's poll is 0.05 s through its seam."""
import re
import unittest

from tests.fake_android import BOOT_COMPLETED
from tests.lease_harness import (
    ANDROID_SLOT, CLOCK, GONE_PID, OTHER_OWNER, OWNER, AndroidTestCase, android_lease, android_row,
    emulator_record, formats_rows, lines_naming,
)

EMULATOR_ARGUMENTS = ["-avd", "Example_AVD_1", "-port", "5600", "-no-window", "-no-audio"]
# `android_lease` and `given_held_android_lease` stamp `acquired_at` a minute before CLOCK.
ACQUIRED_AT = CLOCK - 60
STARTING = re.compile(r"start", re.IGNORECASE)


class AsksAgainPool(AndroidTestCase):
    """The Formats pool, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()


# MARK: - R9 · the holder's acquire renews its lease, and starts its emulator again only when it is gone (D13)

class HolderAsksAgainWithItsEmulatorRunning(AsksAgainPool):
    """`session-abc` holds slot 11, its emulator `self.pid` running."""

    def setUp(self):
        super().setUp()
        self.mine, self.pid = self.given_held_android_lease(OWNER)
        self.given_store(self.mine)

    def test_starts_no_emulator_and_prints_the_running_one__for_the_holders_acquire_again(self):
        """exit 0, no `emulator -avd` call, and the printed lease records the running emulator — a second start of one AVD is fatal (D13 "renews it (001's D7)"; findings Q1; U2 "records no `emulator -avd` call")"""
        result = self.acquire_android(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], self.pid), (self.android.emulator_starts(), self.printed_lease(result)["emulator"]["pid"]))

    def test_prints_the_same_acquired_at_renewed_now__for_the_holders_acquire_again(self):
        """the printed lease keeps `acquired_at` and is renewed at CLOCK (D13 "renews it (001's D7)"; U2 "prints the same `acquired_at`") Declared guard: against a renewal of an emulator lease re-stamping `acquired_at`."""
        result = self.acquire_android(OWNER)

        printed = self.printed_lease(result)
        self.assertEqual((ACQUIRED_AT, CLOCK), (printed["acquired_at"], printed["renewed_at"]))


class HolderAsksAgainWithItsEmulatorGone(AsksAgainPool):
    """`session-abc` holds slot 11; its recorded emulator pid, 999999, is gone."""

    def setUp(self):
        super().setUp()
        self.given_store(android_lease(owner=OWNER, emulator=emulator_record(GONE_PID), clock=CLOCK))

    def test_starts_slot_11s_emulator_once_more__for_the_holders_acquire_when_its_emulator_is_gone(self):
        """exit 0 and exactly one `emulator -avd Example_AVD_1 -port 5600 -no-window -no-audio` — the owner keeps its slot after a crash (D13 "the same call starts it again, on the same slot, by D8"; A8; U2 "one new `emulator -avd` call on the same slot")"""
        result = self.acquire_android(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([EMULATOR_ARGUMENTS], [call["argv"] for call in self.android.emulator_starts()])

    def test_prints_slot_11_held_with_the_new_emulators_pid_and_the_same_acquired_at__when_its_emulator_was_gone(self):
        """the printed lease is slot 11, `held`, records the pid of the emulator just started and keeps `acquired_at` (D13; D8 "Then … the lease becomes `held` and is printed"; U2 "a new `emulator.pid` in the printed lease, the same `acquired_at`")"""
        result = self.acquire_android(OWNER)

        printed = self.printed_lease(result)
        self.assertEqual((ANDROID_SLOT, "held", self.started_emulator_pid(), ACQUIRED_AT),
                         (printed["slot"], printed["state"], printed["emulator"]["pid"], printed["acquired_at"]))


class HolderAsksAgainWhileItsLeaseStarts(AsksAgainPool):
    """`session-abc`'s lease on slot 11 is `starting`, 10 s old, its emulator `self.pid` running."""

    def setUp(self):
        super().setUp()
        self.pid = self.given_running_emulator()
        self.given_store(android_lease(owner=OWNER, state="starting", starting_at=CLOCK - 10, acquired_at=CLOCK - 10,
                                       renewed_at=CLOCK - 10, emulator=emulator_record(self.pid)))

    def test_exits_3_naming_slot_11_and_that_it_is_starting__for_the_holders_acquire_again(self):
        """exit 3, standard error carrying slot 11 and that it is starting — the owner's other start is still under way (D13 "If it is `starting` and not abandoned, the call is exit 3 saying the slot is starting"; U2 "exit 3, standard error carries slot 11")"""
        result = self.acquire_android(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertTrue(lines_naming(result.stderr, ANDROID_SLOT), result.stderr)
        self.assertRegex(result.stderr, STARTING)

    def test_starts_nothing_calls_no_adb_and_leaves_the_lease_starting__for_the_holders_acquire_again(self):
        """no `emulator -avd` and no `adb` call, and the lease is still `starting` on its running emulator (D13; U2 "no call")"""
        self.acquire_android(OWNER)

        stored = self.stored_lease_of(OWNER)
        self.assertEqual(([], [], "starting", self.pid, True),
                         (self.android.emulator_starts(), self.android.adb_calls(), stored["state"],
                          stored["emulator"]["pid"], self.android.is_running(self.pid)))


class HolderAsksAgainWhileItsLeaseStartsBesideAFreeSlot(AsksAgainPool):
    """As `HolderAsksAgainWhileItsLeaseStarts`, with a second Android row, slot 12, `Example_AVD_2`
    on 5602 behind 5702, listed and free."""

    def setUp(self):
        super().setUp()
        self.given_spec(formats_rows() + [android_row(12, "Example_AVD_2", 5602, 5702)])
        self.given_avds("Example_AVD_1", "Example_AVD_2")
        self.pid = self.given_running_emulator()
        self.given_store(android_lease(owner=OWNER, state="starting", starting_at=CLOCK - 10, acquired_at=CLOCK - 10,
                                       renewed_at=CLOCK - 10, emulator=emulator_record(self.pid)))

    def test_exits_3_naming_slot_11_and_that_it_is_starting__for_the_holders_acquire_again(self):
        """exit 3 naming slot 11 and that it is starting, though slot 12 is free — the owner asks for its lease again, not for another (D13 "If it is `starting` and not abandoned, the call is exit 3 saying the slot is starting")"""
        result = self.acquire_android(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertTrue(lines_naming(result.stderr, ANDROID_SLOT), result.stderr)
        self.assertRegex(result.stderr, STARTING)

    def test_takes_no_second_slot_and_starts_nothing__for_the_holders_acquire_again(self):
        """the owner still holds only its starting lease on slot 11, and no emulator is started (D13; U2 "no call")"""
        self.acquire_android(OWNER)

        self.assertEqual(([ANDROID_SLOT], []),
                         ([lease["slot"] for lease in self.stored_leases_of(OWNER)], self.android.emulator_starts()))


# MARK: - R10 · while one owner's start runs, another owner's request for the slot is exit 3 (D8)

class TwoOwnersOneSlot(AsksAgainPool):
    """`session-abc`'s `acquire --kind android-emulator` is blocked in its boot poll on slot 11, the
    only Android slot."""

    def setUp(self):
        super().setUp()
        self.android.block(BOOT_COMPLETED)
        self.first = self.start_acquire_android(OWNER)
        self.wait_until_sdk_blocked(BOOT_COMPLETED, self.first)

    def test_exits_3_with_no_start_and_no_adb_call__for_another_owner_while_the_first_start_runs(self):
        """`session-def`'s `acquire --kind android-emulator` exits 3, starts no emulator and calls no `adb` — a second start of one AVD is fatal (D8 "A granted Android lease is saved `starting` … under the lock"; findings Q1; U2 "the second is exit 3 and records no call") Declared guard: against selection counting a starting lease as free."""
        adb_calls_before = len(self.android.adb_calls())

        result = self.acquire_android(OTHER_OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual((1, adb_calls_before), (len(self.android.emulator_starts()), len(self.android.adb_calls())))


if __name__ == "__main__":
    unittest.main()
