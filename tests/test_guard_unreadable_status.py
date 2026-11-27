"""When the guard cannot read what the session holds, and when the machine has no pool (D8;
rows 31 to 32): `robolease status` exiting 4 lets everything run; any other failure, or a
session id it cannot use, means nothing is held, so every device-touching command is refused and
a command that touches no device still runs.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH; `H` is slot 1's device."""
import unittest

from tests.lease_harness import GUARD_STATUS_LIMIT_SEAM, OWNER, SPEC_VARIABLE, HookTestCase, device_id, status_slot

H = device_id(1)
FAILURES = ("exit 5", "not JSON", "not on PATH", "too slow")
DEVICE_TOUCHING_IN_A_POOL = ("xcrun simctl boot %s" % device_id(2), "xcrun simctl shutdown all",
                             "robolease-admin converge --apply", "bash -c 'xcrun simctl shutdown all'")


class StatusFailures(HookTestCase):

    def guard_after(self, failure, command):
        """The guard on `command`, with `robolease status` failing as `failure` names."""
        env = None
        if failure == "exit 5":
            self.given_robolease_answering("", exit_code=5, stderr="robolease: the store is malformed\n")
        elif failure == "not JSON":
            self.given_robolease_answering("slot 1 leased\n", exit_code=0)
        elif failure == "not on PATH":
            env = self.hook_env_without_robolease()
        else:
            self.given_status_limit(0.5)
            self.given_slow_robolease(5)
        return self.guard_command(command, env=env)

    # MARK: D8 · the held ids cannot be read (rows 31, 32)

    def test_denies_boot_of_H__when_status_fails(self):
        """`boot H` is refused when `status` exits 5, prints text that is not JSON, is not on PATH, or outlasts the limit — nothing is held (D8; row 31)"""
        for failure in FAILURES:
            with self.subTest(failure=failure):
                self.denial_reason(self.guard_after(failure, "xcrun simctl boot %s" % H))

    def test_allows_commands_that_touch_no_device__when_status_fails(self):
        """`xcrun simctl list` and `xcodebuild build -scheme App` still run when `status` fails (D10, D11; row 32)"""
        for failure in FAILURES:
            for command in ("xcrun simctl list", "xcodebuild build -scheme App"):
                with self.subTest(failure=failure, command=command):
                    self.assertAllowed(self.guard_after(failure, command))


# MARK: - D8 · the session id (rows 31c)

class UnusableSessionId(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER))

    def test_denies_boot_of_H__with_no_session_id_or_one_outside_the_owner_form(self):
        """`boot H` is refused, though `H` is leased to `session-abc`, when the payload has no `session_id` or one outside the owner form — the guard cannot say whose lease it is (D8; row 31c)"""
        for owner in (None, "session abc"):
            with self.subTest(owner=owner):
                self.denial_reason(self.guard_command("xcrun simctl boot %s" % H, owner=owner))

    def test_denies_boot_of_H__when_its_lease_is_to_the_out_of_form_session_id_itself(self):
        """`boot H` is refused when `status` shows `H` leased to `session abc` and the payload's `session_id` is that same text — an id outside the owner form names no owner, whatever the store says (D8; row 31c)"""
        self.given_status_answer(status_slot(1, 1, owner="session abc"))

        self.denial_reason(self.guard_command("xcrun simctl boot %s" % H, owner="session abc"))


    def test_names_no_acquire_line__when_the_session_id_is_outside_the_owner_form(self):
        """with a `session_id` outside the owner form, the refusal carries no `robolease acquire --owner` line: it would carry text the guard has not checked (D17)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot %s" % device_id(2), owner="session abc"))

        self.assertNotIn("acquire --owner", reason)


# MARK: - D4 · a failure inside the guard

class FailureInside(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER))
        self.seams[GUARD_STATUS_LIMIT_SEAM] = "not-a-number"

    def test_denies_a_command_naming_a_judged_tool__when_the_guard_fails(self):
        """`xcrun simctl list`, which it would allow, is refused when the guard fails while judging it (here, a status limit that is not a number) — a guard that crashed would let the call through (D4)"""
        self.denial_reason(self.guard_command("xcrun simctl list"))

# MARK: - D8 · no pool on this machine (rows 31a, 31b, 31d)

class NoPool(HookTestCase):

    def test_allows_every_command__when_status_exits_4(self):
        """`status` exiting 4 lets `boot X`, `shutdown all`, `robolease-admin converge --apply` and `bash -c '… shutdown all'` run — there is no pool to protect (D8, ask 3; row 31a)"""
        self.given_status_answer(exit_code=4)
        for command in DEVICE_TOUCHING_IN_A_POOL:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_the_simulator_tool_naming_a_device__when_status_exits_4(self):
        """the simulator tool with `{"device": "iPhone 17 Pro"}` runs when `status` exits 4 (D8; row 31a)"""
        self.given_status_answer(exit_code=4)

        self.assertAllowed(self.guard(self.tool_payload({"device": "iPhone 17 Pro"})))

    def test_allows_shutdown_all__with_no_spec_file_and_the_real_robolease(self):
        """with no spec at `ROBOLEASE_SPEC` and the checkout's `robolease` behind the recorder, `shutdown all` runs — the real `status` exits 4 there (D8; row 31b)"""
        env = self.hook_env(**{SPEC_VARIABLE: str(self.scratch / "no-such-pool.json")})

        self.assertAllowed(self.guard_command("xcrun simctl shutdown all", env=env))
        self.assertEqual([["status", "--json"]], self.robolease_calls())

    def test_allows_shutdown_all__when_status_exits_4_and_the_payload_has_no_session_id(self):
        """exit 4 wins over a missing `session_id`: `shutdown all` runs (D8; row 31d)"""
        self.given_status_answer(exit_code=4)

        self.assertAllowed(self.guard_command("xcrun simctl shutdown all", owner=None))


if __name__ == "__main__":
    unittest.main()
