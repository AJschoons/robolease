"""What a phone's holder may do to its phone and to the default server (robolease-014 D16; U2
check 3): in the held form, `reboot` alone runs (`test_guard_android_device_held`), and these are
refused: `reboot` with any further word and `shell reboot`, since `reboot -p` and the bootloader
need hands; `usb`, `tcpip`, `attach` and `detach`, since each re-points a transport; and the base's
`kill-server`, `start-server`, `reconnect`, `connect`, `disconnect` and `pair`, which act on the
server every tool shares. For an emulator's pair every decision is the base's: `reboot` refused,
`tcpip 5555` allowed.

The words of each refusal are the implementer's; these tests assert the decision only.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`
with U2's machine (`u2_slots`): slot 1's simulator free; slot 11 the emulator `emulator-5600` behind
5701; slot 30 the phone `EXAMPLE0SERIAL1`; each leased as the class says."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER
from tests.test_guard_android_device_held import U2Machine

PHONE_HELD_TEXT = "adb -P 5037 -s EXAMPLE0SERIAL1"
EMULATOR_HELD_TEXT = "adb -P 5701 -s emulator-5600"
# D16: a reboot into another mode, or from the shell.
REBOOTS_THAT_NEED_HANDS = ("reboot bootloader", "reboot -p", "reboot recovery", "shell reboot", "shell reboot -p")
# D16: the base's commands that act on the server every tool shares.
ACTS_ON_THE_SERVER = ("kill-server", "start-server", "reconnect", "connect 10.0.0.2", "disconnect",
                      "pair 10.0.0.2:5555")
# D16: what re-points the phone's transport.
REPOINTS_THE_TRANSPORT = ("usb", "tcpip 5555", "attach", "detach")


# MARK: - R3 · check 3 · refused for the phone's holder

class ThePhonesHolder(U2Machine):

    def setUp(self):
        super().setUp()
        self.given_machine(phone=OWNER)

    def test_denies_reboot_with_a_further_word_and_shell_reboot__in_the_held_form(self):
        """`reboot bootloader`, `reboot -p`, `reboot recovery`, `shell reboot` and `shell reboot -p` after `adb -P 5037 -s EXAMPLE0SERIAL1` are refused — the phone would not come back by itself (U2 check 3; D16 "`reboot <any word>` and `shell reboot` are refused, since `reboot -p` and the bootloader need hands")"""
        for subcommand in REBOOTS_THAT_NEED_HANDS:
            with self.subTest(subcommand=subcommand):
                self.denial_reason(self.guard_command("%s %s" % (PHONE_HELD_TEXT, subcommand)))

    def test_denies_the_one_word_reboots_into_another_mode__in_the_held_form(self):
        """`reboot-bootloader` and `reboot-fastboot` after `adb -P 5037 -s EXAMPLE0SERIAL1` are refused — each is adb's one-word spelling of a reboot into the bootloader, which needs hands (D16 "`reboot <any word>` … refused, since `reboot -p` and the bootloader need hands"; U2 gate attempt 1, F1)"""
        for subcommand in ("reboot-bootloader", "reboot-fastboot"):
            with self.subTest(subcommand=subcommand):
                self.denial_reason(self.guard_command("%s %s" % (PHONE_HELD_TEXT, subcommand)))

    def test_denies_each_server_command__in_the_held_form(self):
        """`kill-server`, `start-server`, `reconnect`, `connect 10.0.0.2`, `disconnect` and `pair 10.0.0.2:5555` after `adb -P 5037 -s EXAMPLE0SERIAL1` are refused — the default server is every tool's (U2 check 3; D16 "the base's `kill-server`, `start-server`, `reconnect`, `connect`, `disconnect` and `pair`"; D18 I5)"""
        for subcommand in ACTS_ON_THE_SERVER:
            with self.subTest(subcommand=subcommand):
                self.denial_reason(self.guard_command("%s %s" % (PHONE_HELD_TEXT, subcommand)))

    def test_denies_each_transport_command__in_the_held_form(self):
        """`usb`, `tcpip 5555`, `attach` and `detach` after `adb -P 5037 -s EXAMPLE0SERIAL1` are refused — each re-points the phone's transport (U2 check 3; D16 "`usb`, `tcpip`, `attach` and `detach` are refused … since each re-points a transport")"""
        for subcommand in REPOINTS_THE_TRANSPORT:
            with self.subTest(subcommand=subcommand):
                self.denial_reason(self.guard_command("%s %s" % (PHONE_HELD_TEXT, subcommand)))

    def test_denies_tcpip__with_the_serial_before_the_port(self):
        """`adb -s EXAMPLE0SERIAL1 -P 5037 tcpip 5555` is refused — the options' order changes nothing (D16 "`tcpip` … refused"; the held form "in either order", the base's)"""
        self.denial_reason(self.guard_command("adb -s EXAMPLE0SERIAL1 -P 5037 tcpip 5555"))


# MARK: - R4 · check 3 · an emulator's pair is judged as at the base

class TheEmulatorsHolder(U2Machine):

    def setUp(self):
        super().setUp()
        self.given_machine(phone=OTHER_OWNER, emulator=OWNER)

    def test_denies_reboot__in_the_emulators_held_form(self):
        """`adb -P 5701 -s emulator-5600 reboot` stays refused (U2 check 3 "For the emulator's holder, `adb -P 5701 -s emulator-5600 reboot` stays refused"; D16 "For a pair that is an emulator every decision is the base's")"""
        self.denial_reason(self.guard_command("adb -P 5701 -s emulator-5600 reboot"))

    def test_allows_tcpip__in_the_emulators_held_form(self):
        """`adb -P 5701 -s emulator-5600 tcpip 5555` stays allowed (U2 check 3 "and `adb -P 5701 -s emulator-5600 tcpip 5555` stays allowed, as at the base"; D16)"""
        self.assertAllowed(self.guard_command("adb -P 5701 -s emulator-5600 tcpip 5555"))

    def test_allows_usb_attach_and_detach__in_the_emulators_held_form(self):
        """`usb`, `attach` and `detach` after `adb -P 5701 -s emulator-5600` stay allowed — the phone's transport list is not the emulator's (D16 "For a pair that is an emulator every decision is the base's"; pre-change behavior at f07784a: none is in the base's refused list)"""
        for subcommand in ("usb", "attach", "detach"):
            with self.subTest(subcommand=subcommand):
                self.assertAllowed(self.guard_command("%s %s" % (EMULATOR_HELD_TEXT, subcommand)))


# MARK: - R3 × R4 · one session holding both: each pair by its own kind

class HoldingBoth(U2Machine):

    def setUp(self):
        super().setUp()
        self.given_machine(phone=OWNER, emulator=OWNER)

    def test_denies_tcpip_on_the_phone__while_tcpip_on_the_emulator_runs(self):
        """holding both, `adb -P 5037 -s EXAMPLE0SERIAL1 tcpip 5555` is refused — the phone's list applies to the phone's pair whatever else is held (D16 "For a pair that is a phone … `tcpip` … refused")"""
        self.denial_reason(self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL1 tcpip 5555"))

    def test_allows_tcpip_on_the_emulator__while_the_phone_is_held(self):
        """holding both, `adb -P 5701 -s emulator-5600 tcpip 5555` runs (D16 "For a pair that is an emulator every decision is the base's")"""
        self.assertAllowed(self.guard_command("adb -P 5701 -s emulator-5600 tcpip 5555"))

    def test_allows_reboot_on_the_phone__while_the_emulator_is_held(self):
        """holding both, `adb -P 5037 -s EXAMPLE0SERIAL1 reboot` runs (D16 "For a pair that is a phone: `reboot` with no further word is allowed")"""
        self.assertAllowed(self.guard_command("adb -P 5037 -s EXAMPLE0SERIAL1 reboot"))

    def test_denies_reboot_on_the_emulator__while_the_phone_is_held(self):
        """holding both, `adb -P 5701 -s emulator-5600 reboot` is refused — the phone's allowance is not the emulator's (D16 "For a pair that is an emulator every decision is the base's")"""
        self.denial_reason(self.guard_command("adb -P 5701 -s emulator-5600 reboot"))


if __name__ == "__main__":
    unittest.main()
