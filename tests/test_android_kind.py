"""A request has one kind (D3): `acquire --kind ios-simulator | android-emulator`, `ios-simulator`
when absent, any other value exit 2; a request sees only slots of its kind, for selection and for
the exit-4 test; `--runtime` with `--kind android-emulator` is exit 2. A request with no kind is
granted or refused as for any simulator request, and its lease has a simulator lease's keys.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ANDROID_KIND, ANDROID_SLOT, AVD_1, BASE_LEASE_KEYS, CLOCK, OTHER_OWNER, OWNER, SIM_NAME, AndroidTestCase,
    android_lease, device_id, emulator_record, lease, row, slot_entry,
)

# A bare request, and the same request naming the default kind (U1 "`--kind ios-simulator` is the same").
SIMULATOR_REQUESTS = (("no --kind", ()), ("--kind ios-simulator", ("--kind", "ios-simulator")))


class KindPool(AndroidTestCase):
    """The Formats pool: slot 1 `Example Sim 1` listed as `<1>`, slot 11 `Example_AVD_1` listed,
    both free."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_formats_pool()

    def assertNoEmulatorStartedAndNoAdbCall(self):
        self.assertEqual(([], []), (self.android.emulator_starts(), self.android.adb_calls()))


# MARK: - R2 · a request with no kind is a simulator request, whatever Android rows the spec holds (D3)

class NoKindIsAsBefore(KindPool):

    def test_grants_the_simulator_with_exactly_the_base_lease_keys__for_acquire_with_no_kind_or_ios_simulator(self):
        """slot 1 is granted and printed and stored with exactly 001's lease keys — a bare `acquire` getting an emulator, or a simulator lease with new keys, breaks every existing caller (D3 "a bare `acquire` … never get an emulator"; D7 "A simulator lease is stored and printed exactly as at the base"; U1 "its lease has exactly the base's keys")"""
        for label, kind in SIMULATOR_REQUESTS:
            with self.subTest(label):
                self.given_store()

                result = self.acquire(OWNER, *kind)

                self.assertEqual(0, result.returncode, result.stderr)
                printed = self.printed_lease(result)
                self.assertEqual((1, "ios-simulator", device_id(1), BASE_LEASE_KEYS, BASE_LEASE_KEYS),
                                 (printed["slot"], printed["kind"], printed["device_id"], set(printed),
                                  set(self.stored_lease_of(OWNER))))

    def test_exits_3_leaving_the_android_slot_free_with_no_start_and_no_adb_call__when_the_simulator_is_held(self):
        """with slot 1 held by another owner, the request is refused, slot 11 stays free and no emulator is started — a bare request must never fall through to an emulator (D3 "A request sees only slots of its kind"; U1 "it is exit 3, the Android slot stays free and no `emulator -avd` or `adb` call is recorded")"""
        for label, kind in SIMULATOR_REQUESTS:
            with self.subTest(label):
                theirs = lease(1, SIM_NAME, 1, owner=OTHER_OWNER, clock=CLOCK)
                self.given_store(theirs)

                result = self.acquire(OWNER, *kind)

                self.assertEqual(3, result.returncode, result.stderr)
                self.assertEqual([theirs], self.stored_leases())
                self.assertNoEmulatorStartedAndNoAdbCall()
                self.assertEqual("free", slot_entry(self.status_json()[1], ANDROID_SLOT)["state"])

    def test_exits_4__for_a_bare_acquire_when_the_simulator_is_missing_and_the_avd_is_listed(self):
        """with no simulator listed, a listed AVD does not make the pool usable to a bare request — the exit-4 test reads the request's own kind alone (D3 "selection, the default runtime, "can the pool ever meet it" … read those slots alone")"""
        self.given_devices()

        result = self.acquire(OWNER)

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertNoEmulatorStartedAndNoAdbCall()


# MARK: - R2 · --kind takes two values, and an Android request sees Android slots alone (D3)

class KindValues(KindPool):

    def test_exits_2_storing_nothing__for_acquire_kind_watch(self):
        """a kind that is neither of the two is a usage error, and nothing is leased (D3 "any other value is exit 2"; U1 "`--kind watch` is exit 2")"""
        result = self.acquire(OWNER, "--kind", "watch")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertNoEmulatorStartedAndNoAdbCall()

    def test_exits_2_with_the_store_unchanged__for_runtime_with_kind_android_emulator(self):
        """`--runtime` means nothing for an AVD, so the request is refused before the store is touched (D3 "`--runtime` with `--kind android-emulator` is exit 2"; U1 "`--runtime` with Android (D3) is exit 2, the store unchanged")"""
        self.given_store(lease(1, SIM_NAME, 1, owner=OTHER_OWNER, clock=CLOCK))
        before = self.store_snapshot()

        result = self.acquire_android(OWNER, "--runtime", "iOS 27.2")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual(before, self.store_snapshot())
        self.assertNoEmulatorStartedAndNoAdbCall()

    def test_exits_4_with_no_emulator_call__for_kind_android_emulator_on_a_spec_of_simulator_rows_only(self):
        """with no Android row the pool can never meet the request: exit 4, and `emulator` is never run (D3 "can the pool ever meet it … read those slots alone"; D5 "A spec with no Android row makes no `emulator` call")"""
        self.given_spec([row(1, SIM_NAME)])

        result = self.acquire_android(OWNER)

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual(([], []), (self.android.emulator_calls(), self.android.adb_calls()))

    def test_exits_3_with_no_start_and_no_adb_call__for_kind_android_emulator_when_slot_11_is_held(self):
        """another owner holding the only Android slot refuses the request even with the simulator free — an Android request never takes a simulator (D3 "A request sees only slots of its kind: selection … read those slots alone")"""
        pid = self.given_running_emulator()
        theirs = android_lease(owner=OTHER_OWNER, emulator=emulator_record(pid), clock=CLOCK)
        self.given_store(theirs)

        result = self.acquire_android(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual([theirs], self.stored_leases())
        self.assertNoEmulatorStartedAndNoAdbCall()

    def test_grants_slot_11_not_the_free_simulator__for_kind_android_emulator(self):
        """with both slots free, `--kind android-emulator` gets slot 11 and its AVD (D3 "A request sees only slots of its kind")"""
        result = self.acquire_android(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((ANDROID_SLOT, ANDROID_KIND, AVD_1), (printed["slot"], printed["kind"], printed["device_id"]))


if __name__ == "__main__":
    unittest.main()
