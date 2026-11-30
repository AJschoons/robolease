"""The guard on `devicectl` reads (robolease-013 D17; U3 check 1): `devicectl` alone, `help`,
`list …` and `device info …` run for any session, whatever it holds, with any `--device` value or
none, `-d` included.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's simulator `H`, slot 20's phone `P` and slot 21's phone `Q`, each leased as the class says."""
import unittest

from tests.lease_harness import (
    DEVICE_KIND, OTHER_OWNER, OWNER, PHONE_UDID, SECOND_PHONE_UDID, HookTestCase, device_id, status_slot,
)

H = device_id(1)
P = PHONE_UDID
Q = SECOND_PHONE_UDID
# U3 check 1's reads, and `devicectl list devices` written the way robolease itself runs it.
PLAIN_READS = ("devicectl", "devicectl help", "xcrun devicectl list devices",
               "xcrun devicectl list devices --json-output out.json --omit-deprecated-fields-in-json")
# `device info …` aimed at another session's phone, a name, `-d`, and no device at all.
INFO_READS = ("xcrun devicectl device info lockState --device %s" % P,
              "xcrun devicectl device info processes --device %s" % Q,
              'xcrun devicectl device info details --device "Example Phone"',
              "xcrun devicectl device info lockState -d %s" % P,
              "devicectl device info processes")


def phone_slot(slot, udid, owner=None):
    """A `status --json` entry for an `ios-device` slot (D13), with only the keys the guard reads
    beside `slot`; `owner` None is a free slot."""
    return dict(status_slot(slot, 0, owner=owner), kind=DEVICE_KIND, device_id=udid)


def simulator_slot(slot, n, owner=None):
    """A `status --json` entry for an `ios-simulator` slot, `kind` written as the real `status`
    writes it."""
    return dict(status_slot(slot, n, owner=owner), kind="ios-simulator")


# What the session holds, by the `status --json` slots that say so: nothing (P is another session's),
# only the simulator H, or the phone P.
HOLDINGS = (
    ("nothing", (simulator_slot(1, 1, owner=OTHER_OWNER), phone_slot(20, P, owner=OTHER_OWNER), phone_slot(21, Q))),
    ("only a simulator", (simulator_slot(1, 1, owner=OWNER), phone_slot(20, P, owner=OTHER_OWNER), phone_slot(21, Q))),
    ("a phone", (simulator_slot(1, 1, owner=OTHER_OWNER), phone_slot(20, P, owner=OWNER), phone_slot(21, Q))),
)


# MARK: - D17 · reads run for any session (rows 1 to 3)

class ReadsForAnySession(HookTestCase):

    def test_allows_devicectl_alone_help_and_list__whatever_the_session_holds(self):
        """`devicectl`, `devicectl help` and `xcrun devicectl list devices` run whether the session holds nothing, a simulator or a phone — a read reaches no device, and an agent needs the listing to find its own (D17 "Allowed for any session: `devicectl` alone, `help`, `list …`"; U3 check 1; row 1)"""
        for holding, slots in HOLDINGS:
            for command in PLAIN_READS:
                with self.subTest(holding=holding, command=command):
                    self.given_status_answer(*slots)

                    self.assertAllowed(self.guard_command(command))

    def test_allows_device_info__with_any_device_value_or_none__whatever_the_session_holds(self):
        """`device info lockState` and `processes` run aimed at another session's phone, a name, `-d` or no device — `info` only reads, so the `--device` rule does not apply to it (D17 "and `device info …`"; U3 check 1; row 2)"""
        for holding, slots in HOLDINGS:
            for command in INFO_READS:
                with self.subTest(holding=holding, command=command):
                    self.given_status_answer(*slots)

                    self.assertAllowed(self.guard_command(command))

    def test_allows_help_with_a_topic__when_the_session_holds_nothing(self):
        """`devicectl help device reboot` runs for a session holding nothing — help prints text and reaches no device (D17 "`help`"; row 3) (assumed Q1)"""
        self.given_status_answer(*HOLDINGS[0][1])

        self.assertAllowed(self.guard_command("xcrun devicectl help device reboot"))


if __name__ == "__main__":
    unittest.main()
