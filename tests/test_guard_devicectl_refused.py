"""`devicectl` commands the guard refuses for every session, the holder of the phone included
(robolease-013 D17, ask A7; U3 check 3): `manage` (pairing), `diagnose`, a subcommand the guard
does not know, and an option before the subcommand; and `devicectl` as a judged tool in command
text, by the base guard's rules for text: `bash -c` and text the guard cannot split are refused when
they name it, every segment of a compound command is judged, and the tool's name is matched in
either letter case.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 20's phone `P` leased to this session, slot 21's phone `Q` to another."""
import unittest

from tests.lease_harness import (
    DEVICE_KIND, OTHER_OWNER, OWNER, PHONE_UDID, SECOND_PHONE_UDID, HookTestCase, status_slot,
)

P = PHONE_UDID
Q = SECOND_PHONE_UDID


def phone_slot(slot, udid, owner=None):
    """A `status --json` entry for an `ios-device` slot (D13), with only the keys the guard reads
    beside `slot`; `owner` None is a free slot."""
    return dict(status_slot(slot, 0, owner=owner), kind=DEVICE_KIND, device_id=udid)


class SessionHoldsP(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(phone_slot(20, P, owner=OWNER), phone_slot(21, Q, owner=OTHER_OWNER))


# MARK: - D17 · subcommands refused for every session (rows 19 to 23)

class RefusedForEverySession(SessionHoldsP):

    def test_denies_manage_pair_and_unpair__aimed_at_the_held_phone(self):
        """`devicectl manage pair` and `manage unpair` aimed at P are refused though P is held — pairing is the Owner's, never a holder's (D17 "Every other `devicectl` subcommand (`manage`, …) … refused"; ask A7 "pairing commands are refused for every session"; U3 check 3; row 19)"""
        for command in ("xcrun devicectl manage pair --device %s" % P, "xcrun devicectl manage unpair --device %s" % P):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_diagnose(self):
        """`devicectl diagnose` is refused — it is not a read the guard knows (D17 "`diagnose` … refused"; U3 check 3; row 20)"""
        self.denial_reason(self.guard_command("xcrun devicectl diagnose"))

    def test_denies_a_subcommand_the_guard_does_not_know__aimed_at_the_held_phone(self):
        """`devicectl example-subcommand --device P` is refused though P is held — a subcommand a later Xcode adds is judged unsafe until someone reads it (D17 "any the guard does not know … refused"; row 21)"""
        self.denial_reason(self.guard_command("xcrun devicectl example-subcommand --device %s" % P))

    def test_denies_an_option_before_the_subcommand__aimed_at_the_held_phone(self):
        """`devicectl --verbose device reboot --device P` is refused though P is held — the guard does not read what an option before the subcommand changes (D17 "and an option before the subcommand are refused"; U3 check 3; row 22)"""
        self.denial_reason(self.guard_command("xcrun devicectl --verbose device reboot --device %s" % P))

    def test_denies_help_written_as_an_option(self):
        """`devicectl --help` is refused — it is an option before any subcommand, though `devicectl` alone and `devicectl help` run (D17 "an option before the subcommand"; row 23) (assumed Q4)"""
        self.denial_reason(self.guard_command("xcrun devicectl --help"))


# MARK: - D17 · `devicectl` in command text (rows 24 to 27)

class InCommandText(SessionHoldsP):

    def test_denies_bash_c_and_sh_c_running_devicectl__aimed_at_the_held_phone(self):
        """`bash -c "devicectl device reboot --device P"` and `sh -c '…'` are refused though P is held — the guard cannot read text a shell runs (D17 "`devicectl` joins the judged tools"; the base's opaque-command rule; U3 check 3; row 24)"""
        for command in ('bash -c "devicectl device reboot --device %s"' % P,
                        "sh -c 'xcrun devicectl device reboot --device %s'" % P):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_devicectl__with_a_command_substitution_in_it(self):
        """`--device $(cat udid.txt)` and the same in backquotes are refused — the guard cannot tell which device the text names (D17 "joins the judged tools"; the base's rule for text it cannot split; row 25)"""
        for command in ("xcrun devicectl device reboot --device $(cat udid.txt)",
                        "xcrun devicectl device reboot --device `cat udid.txt`"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_a_compound_command__when_its_devicectl_segment_is_refused(self):
        """`ls && xcrun devicectl device reboot --device Q` and `xcrun devicectl list devices; xcrun devicectl device reboot --device Q` are refused — every segment is judged, and one refusal refuses the whole (D17 "joins the judged tools"; the base's segment rule; row 26)"""
        for command in ("ls && xcrun devicectl device reboot --device %s" % Q,
                        "xcrun devicectl list devices; xcrun devicectl device reboot --device %s" % Q):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_reboot_of_another_phone__with_the_tool_name_in_capitals(self):
        """`xcrun DEVICECTL device reboot --device Q` is refused — the judged tools are matched with letter case ignored, as `SIMCTL` is (D17 "joins the judged tools"; row 27)"""
        self.denial_reason(self.guard_command("xcrun DEVICECTL device reboot --device %s" % Q))


if __name__ == "__main__":
    unittest.main()
