"""The base guard's paths, taken by a `devicectl` command (robolease-013 D17; U3 check 5): the
off switch lets everything run and reads nothing; `robolease status` exiting 4 lets everything run;
any other `status` failure means nothing is held, so a `devicectl device` command is refused and a
read still runs; a failure inside the guard refuses; and the guard reads what is held from one
`robolease status --json` and runs no `devicectl` itself. Every path exits 0.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH and the fake `xcrun`, which
records every `devicectl` call, on PATH too. Unless a test says otherwise it answers `status --json`
with slot 20's phone `P` leased to this session and slot 21's phone `Q` to another."""
import unittest

from tests.lease_harness import (
    DEVICE_KIND, GUARD_STATUS_LIMIT_SEAM, GUARD_VARIABLE, OTHER_OWNER, OWNER, PHONE_UDID, SECOND_PHONE_UDID,
    HookTestCase, status_slot,
)

P = PHONE_UDID
Q = SECOND_PHONE_UDID
REBOOT_P = "xcrun devicectl device reboot --device %s" % P


def phone_slot(slot, udid, owner=None):
    """A `status --json` entry for an `ios-device` slot (D13), with only the keys the guard reads
    beside `slot`; `owner` None is a free slot."""
    return dict(status_slot(slot, 0, owner=owner), kind=DEVICE_KIND, device_id=udid)


class SessionHoldsP(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(phone_slot(20, P, owner=OWNER), phone_slot(21, Q, owner=OTHER_OWNER))


# MARK: - the off switch (row 42)

class OffSwitch(SessionHoldsP):

    def test_allows_manage_unpair_and_calls_nothing__with_the_switch_off(self):
        """`ROBOLEASE_GUARD=off` lets `devicectl manage unpair --device P` run with no `robolease` call — the switch turns the whole guard off, new tool included (base guard's off switch; U3 check 5 "the off switch"; row 42)"""
        result = self.guard_command("xcrun devicectl manage unpair --device %s" % P,
                                    env=self.hook_env(**{GUARD_VARIABLE: "off"}))

        self.assertAllowed(result)
        self.assertEqual([], self.robolease_calls())


# MARK: - no pool on this machine (row 43)

class NoPool(HookTestCase):

    def test_allows_every_devicectl_command__when_status_exits_4(self):
        """`status` exiting 4 lets `manage pair`, `device reboot` of another phone and `bash -c '… devicectl …'` run — there is no pool to protect (base guard's exit-4 rule; U3 check 5 "exit 4 from `status` allowing everything"; row 43)"""
        self.given_status_answer(exit_code=4)
        for command in ("xcrun devicectl manage pair --device %s" % P, "xcrun devicectl device reboot --device %s" % Q,
                        "bash -c 'xcrun devicectl device reboot --device %s'" % Q):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))


# MARK: - `status` cannot be read (rows 44, 45)

class StatusFails(HookTestCase):

    def guard_after(self, failure, command):
        """The guard on `command`, with `robolease status` exiting 5 or missing from PATH."""
        env = None
        if failure == "exit 5":
            self.given_robolease_answering("", exit_code=5, stderr="robolease: the store is malformed\n")
        else:
            env = self.hook_env_without_robolease()
        return self.guard_command(command, env=env)

    def test_denies_reboot_of_P__when_status_fails(self):
        """`device reboot --device P` is refused when `status` exits 5 or is not on PATH — nothing can be shown held (base guard's rule for a failed `status`; row 44)"""
        for failure in ("exit 5", "not on PATH"):
            with self.subTest(failure=failure):
                self.denial_reason(self.guard_after(failure, REBOOT_P))

    def test_allows_the_device_listing__when_status_fails(self):
        """`xcrun devicectl list devices` still runs when `status` exits 5 or is not on PATH — a read needs no lease (D17 reads; base guard's rule for a failed `status`; row 45)"""
        for failure in ("exit 5", "not on PATH"):
            with self.subTest(failure=failure):
                self.assertAllowed(self.guard_after(failure, "xcrun devicectl list devices"))


# MARK: - a failure inside the guard (row 46)

class FailureInside(SessionHoldsP):

    def test_denies_reboot_of_the_held_phone__when_the_guard_fails(self):
        """`device reboot --device P`, which it would allow, is refused when the guard fails while judging it (a status limit that is not a number) — a guard that crashed would let the call through (base guard's failure rule; U3 check 5 "exit 0 on every path"; row 46)"""
        self.seams[GUARD_STATUS_LIMIT_SEAM] = "not-a-number"

        self.denial_reason(self.guard_command(REBOOT_P))


# MARK: - what the guard runs (row 47)

class WhatTheGuardRuns(SessionHoldsP):

    def test_calls_status_json_once_and_runs_no_devicectl__for_reboot_of_the_held_phone(self):
        """judging `device reboot --device P` takes one `robolease status --json` and no `devicectl` call — the guard reads leases, never the device (D7 "the guard runs `status` … with a 10-second limit"; D11; row 47)"""
        self.guard_command(REBOOT_P)

        self.assertEqual(([["status", "--json"]], []), (self.robolease_calls(), self.devicectl_calls()))


if __name__ == "__main__":
    unittest.main()
