"""The owner asks again (robolease-013 D14; U2 checks 3 and 5): `acquire --kind ios-device` by an
owner holding a device lease renews its lowest-slot one, usable or not; `acquire --slot M` renews
the owner's lease on M, or grants M beside the owner's other leases (robolease-019 D5); and the
kinds do not see each other, so a bare `acquire` by a device holder is a new simulator request
and a device request by a simulator holder a new device request.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`. A held lease was acquired and last renewed
at CLOCK - 60 from `/work/app` under the default time limit, which a request with `--cwd /work/app`
asks for again, so a renewal changes `renewed_at` alone (Q11)."""
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, PHONE_UDID, SECOND_PHONE_NAME, SECOND_PHONE_SLOT, SECOND_PHONE_UDID, LeaseTestCase,
    device_lease, device_row, lease, row, sim,
)

CWD = "/work/app"


class TwoPhonePool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed and free; slots 20 and 21 phones, both usable.
    `mine_20` and `mine_21` are `session-abc`'s (a) leases on them; each test stores what it needs.
    Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row(),
                         device_row(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_UDID)])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID), physical_device(SECOND_PHONE_UDID))
        self.mine_20 = device_lease(owner=OWNER, cwd=CWD, clock=CLOCK)
        self.mine_21 = device_lease(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_UDID, owner=OWNER, cwd=CWD,
                                    clock=CLOCK)

    def given_slot_20_disconnected(self):
        self.given_device_listing(physical_device(PHONE_UDID, connection_state="disconnected"),
                                  physical_device(SECOND_PHONE_UDID))


# MARK: - R14 · the holder asking again renews its lowest-slot device lease, usable or not (D14; checks 3, 5)

class RenewsTheHeldDevice(TwoPhonePool):

    def test_renews_slot_20_with_a_later_renewed_at__for_acquire_kind_ios_device_by_its_holder(self):
        """the same grant, `renewed_at` now, printed and stored — a second lease or a new `acquired_at` would make one owner two holders (D14; check 5 "print the same grant with a later `renewed_at`")"""
        self.given_store(self.mine_20)
        renewed = dict(self.mine_20, renewed_at=CLOCK)

        result = self.acquire(OWNER, "--kind", "ios-device", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((renewed, [renewed]), (self.printed_lease(result), self.stored_leases()))

    def test_renews_slot_20_with_a_later_renewed_at__for_acquire_slot_20_by_its_holder(self):
        """asking by slot renews the same lease (D14 "`acquire --slot M` renews a lease the owner holds on M"; check 5)"""
        self.given_store(self.mine_20)
        renewed = dict(self.mine_20, renewed_at=CLOCK)

        result = self.acquire(OWNER, "--slot", "20", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((renewed, [renewed]), (self.printed_lease(result), self.stored_leases()))

    def test_renews_slot_20__for_acquire_kind_ios_device_by_its_holder_when_the_phone_is_disconnected(self):
        """a holder keeps renewing through a reboot — an unusable held phone is still its phone (D14 "usable or not"; check 3 "`acquire --kind ios-device --owner a` renews and exits 0")"""
        self.given_store(self.mine_20)
        self.given_slot_20_disconnected()

        result = self.acquire(OWNER, "--kind", "ios-device", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((20, CLOCK), (self.printed_lease(result)["slot"], self.printed_lease(result)["renewed_at"]))

    def test_renews_slot_20__for_acquire_slot_20_by_its_holder_when_the_phone_is_disconnected(self):
        """the slot form renews the holder's lease whatever the phone reads (D14 "`acquire --slot M` renews a lease the owner holds on M") (Q9)"""
        self.given_store(self.mine_20)
        self.given_slot_20_disconnected()

        result = self.acquire(OWNER, "--slot", "20", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((20, CLOCK), (self.printed_lease(result)["slot"], self.printed_lease(result)["renewed_at"]))

    def test_renews_slot_20_and_leaves_slot_21__for_acquire_kind_ios_device_by_the_holder_of_both(self):
        """the lowest slot is the one renewed; the other lease is untouched (D14 "renews its lowest-slot one")"""
        self.given_store(self.mine_21, self.mine_20)

        result = self.acquire(OWNER, "--kind", "ios-device", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(20, self.printed_lease(result)["slot"])
        self.assertEqual([dict(self.mine_20, renewed_at=CLOCK), self.mine_21], self.stored_leases_of(OWNER))

    def test_renews_slot_21_and_takes_no_second_device__for_acquire_kind_ios_device_when_slot_20_is_free(self):
        """a holder asking by kind renews what it holds rather than taking the free phone too (D14 "renews its lowest-slot one")"""
        self.given_store(self.mine_21)

        result = self.acquire(OWNER, "--kind", "ios-device", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(21, self.printed_lease(result)["slot"])
        self.assertEqual([dict(self.mine_21, renewed_at=CLOCK)], self.stored_leases_of(OWNER))


# MARK: - R15 · `--slot M` by the holder of another device slot is granted beside it; a refusal costs nothing (D14, robolease-019 D5; check 5)

class MovesToAnotherSlot(TwoPhonePool):

    def test_grants_slot_21_and_a_keeps_slot_20__for_acquire_slot_21(self):
        """the owner ends holding 20 and 21 — a slot request never removes another lease (robolease-019 D5, A1 (a), row 22)"""
        self.given_store(self.mine_20)

        result = self.acquire(OWNER, "--slot", "21", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((21, SECOND_PHONE_UDID), (self.printed_lease(result)["slot"],
                                                   self.printed_lease(result)["device_id"]))
        self.assertEqual([20, 21], [entry["slot"] for entry in self.stored_leases_of(OWNER)])
        self.assertEqual(self.mine_20, self.stored_leases_of(OWNER)[0])

    def test_exits_3_and_a_keeps_slot_20__for_acquire_slot_21_held_by_b(self):
        """a refused move costs nothing: the owner keeps 20 (D14 "the old lease removed only once M is granted"; check 5 "Slot 21 held by `b`: exit 3 and `a` keeps 20")"""
        theirs_21 = device_lease(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_UDID, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.mine_20, theirs_21)

        result = self.acquire(OWNER, "--slot", "21", "--cwd", CWD)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual(([self.mine_20], [theirs_21]), (self.stored_leases_of(OWNER), self.stored_leases_of(OTHER_OWNER)))

    def test_exits_3_and_a_keeps_slot_20__for_acquire_slot_21_when_its_phone_is_disconnected(self):
        """a move to a phone that is not usable is refused and the owner keeps 20 (D14 "the old lease removed only once M is granted"; D8)"""
        self.given_store(self.mine_20)
        self.given_device_listing(physical_device(PHONE_UDID),
                                  physical_device(SECOND_PHONE_UDID, connection_state="disconnected"))

        result = self.acquire(OWNER, "--slot", "21", "--cwd", CWD)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([self.mine_20], self.stored_leases())


# MARK: - R16 · the kinds do not see each other (D14; check 5)

class KindsDoNotSeeEachOther(TwoPhonePool):

    def test_grants_slot_1_beside_slot_20__for_a_bare_acquire_by_the_device_holder(self):
        """a bare `acquire` by a phone holder is a simulator request: a new simulator lease, the phone's lease untouched (D14 "a bare `acquire` by an owner holding only a device lease is a new simulator request"; check 5)"""
        self.given_store(self.mine_20)

        result = self.acquire(OWNER, "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, "ios-simulator"), (self.printed_lease(result)["slot"], self.printed_lease(result)["kind"]))
        self.assertEqual([1, 20], [entry["slot"] for entry in self.stored_leases_of(OWNER)])
        self.assertEqual(self.mine_20, self.stored_leases_of(OWNER)[1])

    def test_exits_3_and_leaves_slot_20_unrenewed__for_a_bare_acquire_by_the_device_holder_when_slot_1_is_held(self):
        """with no simulator free the bare request is refused — renewing the phone instead would answer a request that never asked for it (D14 "Kinds do not see each other")"""
        theirs_1 = lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.mine_20, theirs_1)

        result = self.acquire(OWNER, "--cwd", CWD)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual(([self.mine_20], [theirs_1]), (self.stored_leases_of(OWNER), self.stored_leases_of(OTHER_OWNER)))

    def test_grants_slot_20_beside_slot_1__for_acquire_kind_ios_device_by_the_simulator_holder(self):
        """a simulator holder's device request is a new device lease, the simulator lease untouched (D14 "Kinds do not see each other")"""
        mine_1 = lease(1, "Example Sim 1", 1, owner=OWNER, cwd=CWD, clock=CLOCK)
        self.given_store(mine_1)

        result = self.acquire(OWNER, "--kind", "ios-device", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(20, self.printed_lease(result)["slot"])
        self.assertEqual([1, 20], [entry["slot"] for entry in self.stored_leases_of(OWNER)])
        self.assertEqual(mine_1, self.stored_leases_of(OWNER)[0])


if __name__ == "__main__":
    unittest.main()
