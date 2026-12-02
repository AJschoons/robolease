"""What the session holds, read from the store through `robolease status --json` (D3, D7, D17;
rows 26 to 30, 38): a refusal is one JSON object in the shape the harness reads; the held ids are
the slots leased to the session's id, a `releasing` slot excluded; the reason names the held id,
or, when there is none, the device a first-need lease just took (G1), and holds no
word of the command.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`: a recording `robolease` first on PATH runs the checkout's `bin/robolease`
against a scratch spec and store, with the fake `xcrun` listing `Example Sim 1` (`H`) and
`Example Sim 2` (`X`)."""
import unittest

from tests.lease_harness import BASE_SIMCTL_DEVICE, OTHER_OWNER, OWNER, HookTestCase, device_id, lease, now, row, sim

H = device_id(1)
X = device_id(2)


class TwoDevicePool(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))


# MARK: - D3 · the refusal's shape (rows 26, 27)

class RefusalShape(TwoDevicePool):

    def setUp(self):
        super().setUp()
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER))

    def test_prints_one_deny_object_and_exits_0__for_shutdown_all(self):
        """`xcrun simctl shutdown all` prints one object, `hookSpecificOutput` with `PreToolUse`, `deny` and a reason, and exits 0 — the harness blocks only on that shape (D3; row 26)"""
        self.denial_reason(self.guard_command("xcrun simctl shutdown all"))

    def test_prints_nothing_and_exits_0__for_boot_of_the_held_device(self):
        """`xcrun simctl boot H` prints nothing and exits 0: allowing is saying nothing (D3, D7; row 27)"""
        self.assertAllowed(self.guard_command("xcrun simctl boot %s" % H))

    def test_calls_status_with_no_owner_flag(self):
        """the one `robolease` call is `status --json` — there is no `status --owner` (D7)"""
        self.guard_command("xcrun simctl boot %s" % H)

        self.assertEqual([["status", "--json"]], self.robolease_calls())


# MARK: - D7 · whose slot counts (rows 28, 30)

class WhoseSlot(TwoDevicePool):

    def test_denies_boot_of_H__when_another_owner_holds_it(self):
        """`boot H` is refused when `H` is leased to another session (D7; row 28)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER))

        self.denial_reason(self.guard_command("xcrun simctl boot %s" % H))

    def test_denies_boot_of_H__when_the_sessions_lease_on_it_is_releasing(self):
        """`boot H` is refused when the session's lease on `H` is `releasing` — the device is on its way back to the pool (D7; row 28)"""
        moment = now()
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, state="releasing", releasing_at=moment - 10))

        self.denial_reason(self.guard_command("xcrun simctl boot %s" % H))

    def test_allows_boot_of_X__when_the_session_holds_H_and_X(self):
        """`boot X` runs when the session holds both — the held ids are a set (D7; row 30)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER), lease(2, "Example Sim 2", 2, owner=OWNER))

        self.assertAllowed(self.guard_command("xcrun simctl boot %s" % X))

    def test_names_both_held_ids_in_the_reason__when_the_session_holds_H_and_X(self):
        """with `H` and `X` both held, `shutdown all` is refused and the reason names both ids (D17 "With a held id, it carries that id")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER), lease(2, "Example Sim 2", 2, owner=OWNER))

        reason = self.denial_reason(self.guard_command("xcrun simctl shutdown all"))

        self.assertEqual((True, True), (H in reason, X in reason), reason)


# MARK: - D17 · the reason (rows 29, 38)

class Reason(TwoDevicePool):

    def test_leases_H_and_carries_it_in_the_reason__when_the_session_holds_nothing_and_slot_1_is_free(self):
        """with nothing held and slot 1 free, `boot X` leases `H` to the session and is refused with C2 naming `H` — what to aim at instead (G1)"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

        reason = self.denial_reason(self.guard_command("xcrun simctl boot %s" % X))

        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)
        self.assertEqual(H, self.lease_held_by(OWNER)["device_id"])

    def test_holds_no_word_of_the_command(self):
        """`xcrun simctl boot X; echo 'zebra quokka marmot'` is refused, and the printed object holds none of those three words — the reason never carries the command (D17; row 38)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER))

        result = self.guard_command("xcrun simctl boot %s; echo 'zebra quokka marmot'" % X)

        self.denial_reason(result)
        self.assertEqual([], [word for word in ("zebra", "quokka", "marmot") if word in result.stdout])


if __name__ == "__main__":
    unittest.main()
