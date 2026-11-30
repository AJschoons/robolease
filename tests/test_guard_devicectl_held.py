"""The guard on `devicectl device <subcommand>` other than `info` (robolease-013 D17; U3 checks 2
and 3): it runs only when `--device`, written `--device <UDID>` or `--device=<UDID>`, is followed
by the UDID of an `ios-device` the session holds, in either letter case, and no other `--device`
value appears. With no `--device`, a name, two values, `-d` or any other spelling of the option it
is refused, and so is every such command for a session that holds nothing, only a simulator, or
another phone. `xcodebuild -destination id=` a held phone runs by the base's rule.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's simulator `H`, slot 20's phone `P` and slot 21's phone `Q`, each leased as the class says."""
import unittest

from tests.lease_harness import DEVICE_KIND, OTHER_OWNER, OWNER, SECOND_PHONE_UDID, HookTestCase, device_id, status_slot

H = device_id(1)
# Slot 20's UDID, with hex letters in it so that its two letter cases differ.
P = "AAAAAAAA-BBBBBBBBBBBBBBBB"
Q = SECOND_PHONE_UDID
# U3 check 2's `devicectl` lines, aimed at P; the launch names it in lower case.
HELD_PHONE_DEVICECTL = (
    "xcrun devicectl device install app --device %s App.app" % P,
    "xcrun devicectl device process launch --device %s com.example.app" % P.lower(),
    "xcrun devicectl device reboot --device=%s" % P,
    "xcrun devicectl device uninstall app --device %s com.example.app" % P,
)
# U3 check 2's `xcodebuild` line, aimed at P.
HELD_PHONE_XCODEBUILD = "xcodebuild test -destination 'platform=iOS,id=%s'" % P


def phone_slot(slot, udid, owner=None):
    """A `status --json` entry for an `ios-device` slot (D13), with only the keys the guard reads
    beside `slot`; `owner` None is a free slot."""
    return dict(status_slot(slot, 0, owner=owner), kind=DEVICE_KIND, device_id=udid)


def simulator_slot(slot, n, owner=None):
    """A `status --json` entry for an `ios-simulator` slot, `kind` written as the real `status`
    writes it."""
    return dict(status_slot(slot, n, owner=owner), kind="ios-simulator")


class SessionHoldsP(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(simulator_slot(1, 1, owner=OTHER_OWNER), phone_slot(20, P, owner=OWNER),
                                 phone_slot(21, Q, owner=OTHER_OWNER))


# MARK: - D17 · a command aimed at the held phone (rows 4 to 8)

class AimedAtTheHeldPhone(SessionHoldsP):

    def test_allows_install_launch_reboot_and_uninstall__aimed_at_the_held_phone(self):
        """`device install app`, `process launch` (UDID in lower case), `reboot --device=<UDID>` and `uninstall app` aimed at P run — a holder may run every `device` subcommand on its own phone (D17, ask A7; U3 check 2; row 4)"""
        for command in HELD_PHONE_DEVICECTL:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_the_held_udid__written_in_the_other_letter_case_in_either_spelling(self):
        """a held UDID written in the other letter case runs, either way round, after `--device ` or `--device=` — a UDID is compared without letter case (D2, D17 "in either letter case, or written `--device=<UDID>`"; row 5)"""
        for held, written in ((P, P.lower()), (P.lower(), P)):
            for command in ("xcrun devicectl device reboot --device %s" % written,
                            "xcrun devicectl device reboot --device=%s" % written):
                with self.subTest(held=held, command=command):
                    self.given_status_answer(phone_slot(20, held, owner=OWNER))

                    self.assertAllowed(self.guard_command(command))

    def test_allows_bare_devicectl__aimed_at_the_held_phone(self):
        """`devicectl device reboot --device P`, with no `xcrun`, runs as the `xcrun` form does — both forms are the same tool (D17; row 6)"""
        self.assertAllowed(self.guard_command("devicectl device reboot --device %s" % P))

    def test_allows_the_second_held_phone__when_the_session_holds_two(self):
        """`device reboot --device Q` runs when the session holds both P and Q — the held phones are a set (D17 "the UDID of an `ios-device` the session holds"; row 7)"""
        self.given_status_answer(phone_slot(20, P, owner=OWNER), phone_slot(21, Q, owner=OWNER))

        self.assertAllowed(self.guard_command("xcrun devicectl device reboot --device %s" % Q))

    def test_allows_xcodebuild_test__with_an_id_destination_of_the_held_phone(self):
        """`xcodebuild test -destination 'platform=iOS,id=P'` runs — an id destination of a held device is the base's allowed form (D17 "`xcodebuild -destination` with `id=` a held device is allowed by the base's rule"; U3 check 2; row 8)"""
        self.assertAllowed(self.guard_command(HELD_PHONE_XCODEBUILD))


# MARK: - D17 · the same commands, P not held (rows 9 to 11)

class PNotHeld(HookTestCase):

    def assertEveryHeldPhoneCommandDenied(self):
        for command in HELD_PHONE_DEVICECTL + (HELD_PHONE_XCODEBUILD,):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_each_held_phone_command__when_the_session_holds_nothing(self):
        """U3 check 2's five lines are refused when P is another session's and this one holds nothing — the guard blocks everything except the caller's own lease (D17; U3 check 3; row 9)"""
        self.given_status_answer(simulator_slot(1, 1, owner=OTHER_OWNER), phone_slot(20, P, owner=OTHER_OWNER),
                                 phone_slot(21, Q))

        self.assertEveryHeldPhoneCommandDenied()

    def test_denies_each_held_phone_command__when_the_session_holds_only_a_simulator(self):
        """U3 check 2's five lines are refused when the session holds only the simulator H — a simulator lease is not a phone lease (D17; U3 check 3; row 10)"""
        self.given_status_answer(simulator_slot(1, 1, owner=OWNER), phone_slot(20, P), phone_slot(21, Q))

        self.assertEveryHeldPhoneCommandDenied()

    def test_denies_each_held_phone_command__when_the_session_holds_another_phone(self):
        """U3 check 2's five lines are refused when the session holds Q and P is another session's — holding one phone is not holding every phone (D17; U3 check 3; row 11)"""
        self.given_status_answer(phone_slot(20, P, owner=OTHER_OWNER), phone_slot(21, Q, owner=OWNER))

        self.assertEveryHeldPhoneCommandDenied()


# MARK: - D17 · exactly one `--device` value, in one of two spellings (rows 12 to 18)

class HowTheDeviceIsNamed(SessionHoldsP):

    def test_denies_reboot__with_no_device_value(self):
        """`device reboot` with no `--device`, and with `--device` as its last word, is refused — `devicectl` would pick a device itself (D17 "only when `--device` is followed by the UDID"; U3 check 3; row 12)"""
        for command in ("xcrun devicectl device reboot", "xcrun devicectl device reboot --device"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_reboot__by_device_name(self):
        """`device reboot --device "Example Phone"` is refused — a name is not what the lease carries, and a name can be anyone's phone (D17 "a name, serial, ECID or CoreDevice identifier … is refused"; U3 check 3; row 13)"""
        self.denial_reason(self.guard_command('xcrun devicectl device reboot --device "Example Phone"'))

    def test_denies_reboot__with_two_device_values_one_of_them_held(self):
        """`--device P --device Q`, either way round and in either spelling, is refused — `devicectl` may act on the one the session does not hold (D17 "and no other `--device` value appears"; U3 check 3; row 14)"""
        for command in ("xcrun devicectl device reboot --device %s --device %s" % (P, Q),
                        "xcrun devicectl device reboot --device %s --device %s" % (Q, P),
                        "xcrun devicectl device reboot --device=%s --device=%s" % (Q, P)):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_reboot__with_the_held_udid_after_any_other_spelling_of_the_option(self):
        """`-d P` and `--Device P` are refused though P is held — the guard checks only the one spelling it can read (D17 "any other spelling of the option, `-d` included, is refused"; U3 check 3; row 15)"""
        for command in ("xcrun devicectl device reboot -d %s" % P, "xcrun devicectl device reboot --Device %s" % P):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_reboot_help__with_no_device_value(self):
        """`device reboot --help` is refused — help on a `device` subcommand earns no exception (D17 "and `--help` earns no exception"; row 16)"""
        self.denial_reason(self.guard_command("xcrun devicectl device reboot --help"))

    def test_denies_reboot__with_the_held_udid_given_twice(self):
        """`--device P --device P` is refused — the rule allows one `--device` value, not one distinct value (D17 "no other `--device` value appears"; row 17) (assumed Q2)"""
        self.denial_reason(self.guard_command("xcrun devicectl device reboot --device %s --device %s" % (P, P)))

    def test_denies_reboot__aimed_at_the_device_variable(self):
        """`--device $ROBOLEASE_DEVICE_ID` is refused though P is held — the variable is not a UDID, and in a session's shell it names the session-start simulator (D17 "followed by the UDID"; D3; row 18) (assumed Q3)"""
        self.denial_reason(self.guard_command("xcrun devicectl device reboot --device $ROBOLEASE_DEVICE_ID"))


if __name__ == "__main__":
    unittest.main()
