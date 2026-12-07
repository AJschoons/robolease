"""The owner asks again (robolease-014 D13, by 013's D14; U1 check 10): `acquire --kind
android-device` by an owner holding a phone lease renews its lowest-slot one, usable or not, and
`acquire --slot 30` by its holder renews that lease; the kinds do not see each other, so a bare
`acquire` by a phone holder is a new simulator lease beside it.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server. Now is the clock seam,
`CLOCK`. A held lease was acquired and last renewed at CLOCK - 60 from `/work/app` under the default
time limit, which a request with `--cwd /work/app` asks for again, so a renewal changes `renewed_at`
alone."""
import unittest

from tests.android_device_pool import (
    PHONE_KIND, PHONE_SERIAL, SECOND_PHONE_NAME, SECOND_PHONE_SERIAL, SECOND_PHONE_SLOT, AndroidDeviceTestCase,
    phone_lease, phone_row,
)
from tests.fake_adb_server import usb_line
from tests.lease_harness import CLOCK, OWNER, SIM_NAME, lease, row, sim

CWD = "/work/app"


class TwoPhonePool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed and free; slots 30 and 31 phones, both listed `device`.
    `mine_30` and `mine_31` are `session-abc`'s (a) leases on them; each test stores what it needs.
    Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, SIM_NAME), phone_row(),
                         phone_row(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_SERIAL)])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_listed(usb_line(PHONE_SERIAL), usb_line(SECOND_PHONE_SERIAL))
        self.mine_30 = phone_lease(owner=OWNER, cwd=CWD, clock=CLOCK)
        self.mine_31 = phone_lease(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_SERIAL, owner=OWNER, cwd=CWD,
                                   clock=CLOCK)


# MARK: - R14 · the holder asking again renews its lowest-slot phone lease, usable or not (D13; check 10)

class RenewsTheHeldPhone(TwoPhonePool):

    def test_prints_and_stores_the_same_grant_with_renewed_at_now__for_acquire_kind_android_device_by_its_holder(self):
        """the same grant, `renewed_at` now, printed and stored — a second lease or a new `acquired_at` would make one owner two holders (D13 "013's D14 … with this kind"; check 10 "`a` holding slot 30 and asking `--kind android-device` again gets the same grant with a later `renewed_at`")"""
        self.given_store(self.mine_30)
        renewed = dict(self.mine_30, renewed_at=CLOCK)

        result = self.acquire_phone(OWNER, "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((renewed, [renewed]), (self.printed_lease(result), self.stored_leases()))

    def test_prints_and_stores_the_same_grant_with_renewed_at_now__for_acquire_slot_30_by_its_holder(self):
        """asking by slot renews the same lease (013's D14 "`acquire --slot M` renews a lease the owner holds on M", by D13)"""
        self.given_store(self.mine_30)
        renewed = dict(self.mine_30, renewed_at=CLOCK)

        result = self.acquire(OWNER, "--slot", "30", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((renewed, [renewed]), (self.printed_lease(result), self.stored_leases()))

    def test_renews_slot_30__for_acquire_kind_android_device_by_its_holder_when_the_phone_is_offline(self):
        """a holder keeps renewing through a reboot — an unusable held phone is still its phone (013's D14 "renews its lowest-slot one, usable or not", by D13)"""
        self.given_store(self.mine_30)
        self.given_listed(usb_line(PHONE_SERIAL, "offline"), usb_line(SECOND_PHONE_SERIAL))

        result = self.acquire_phone(OWNER, "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((30, CLOCK), (self.printed_lease(result)["slot"], self.printed_lease(result)["renewed_at"]))

    def test_renews_slot_30_and_leaves_slot_31__for_acquire_kind_android_device_by_the_holder_of_both(self):
        """the lowest slot is the one renewed; the other lease is untouched (013's D14 "renews its lowest-slot one", by D13)"""
        self.given_store(self.mine_31, self.mine_30)

        result = self.acquire_phone(OWNER, "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(30, self.printed_lease(result)["slot"])
        self.assertEqual([dict(self.mine_30, renewed_at=CLOCK), self.mine_31], self.stored_leases_of(OWNER))


# MARK: - R14 · the kinds do not see each other (D13; check 10)

class KindsDoNotSeeEachOther(TwoPhonePool):

    def test_grants_slot_1_beside_slot_30__for_a_bare_acquire_by_the_phone_holder(self):
        """a bare `acquire` by a phone holder is a simulator request: a new simulator lease, the phone's untouched (013's D14 "a bare `acquire` by an owner holding only a device lease is a new simulator request", by D13; check 10 "a bare `acquire` by `a` is a simulator lease beside it")"""
        self.given_store(self.mine_30)

        result = self.acquire(OWNER, "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, "ios-simulator"), (self.printed_lease(result)["slot"], self.printed_lease(result)["kind"]))
        self.assertEqual([1, 30], [entry["slot"] for entry in self.stored_leases_of(OWNER)])
        self.assertEqual(self.mine_30, self.stored_leases_of(OWNER)[1])

    def test_grants_slot_30_beside_slot_1__for_acquire_kind_android_device_by_the_simulator_holder(self):
        """a simulator holder's phone request is a new phone lease, the simulator's untouched (013's D14 "Kinds do not see each other", by D13)"""
        mine_1 = lease(1, SIM_NAME, 1, owner=OWNER, cwd=CWD, clock=CLOCK)
        self.given_store(mine_1)

        result = self.acquire_phone(OWNER, "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((30, PHONE_KIND), (self.printed_lease(result)["slot"], self.printed_lease(result)["kind"]))
        self.assertEqual([1, 30], [entry["slot"] for entry in self.stored_leases_of(OWNER)])
        self.assertEqual(mine_1, self.stored_leases_of(OWNER)[0])


if __name__ == "__main__":
    unittest.main()
