"""The guard on `simctl` (D9, D10, D17; rows 1 to 11): the subcommands that only read are allowed
with no device; those that change which devices make up the pool are refused whatever follows;
any other is allowed only when a word names a device the session holds, and none names `booted`,
`all`, or a simulator id the session does not hold.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's device `H` leased to this session, slot 2's `X` to another."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER, HookTestCase, device_id, status_slot

H = device_id(1)
X = device_id(2)
# A fixture id with a hex letter in it, so its two letter cases differ.
LETTERED_ID = "00000000-0000-0000-0000-00000000000a"


class SessionHoldsH(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER), status_slot(2, 2, owner=OTHER_OWNER))


# MARK: - D10 · a subcommand aimed at the held device (rows 1, 5, 11)

class AimedAtTheHeldDevice(SessionHoldsH):

    def test_allows_boot_install_io_and_getenv__aimed_at_the_held_id(self):
        """`boot`, `install`, `io … screenshot` and `getenv` naming `H` run — the session's own device is its to use (D10; row 1)"""
        for command in ("xcrun simctl boot %s" % H, "xcrun simctl install %s App.app" % H,
                        "xcrun simctl io %s screenshot out.png" % H, "xcrun simctl getenv %s HOME" % H):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_shutdown__of_the_held_id(self):
        """`shutdown H` runs — only `shutdown all` reaches other devices (D10; row 5)"""
        self.assertAllowed(self.guard_command("xcrun simctl shutdown %s" % H))

    def test_allows_the_held_id__written_in_the_other_letter_case(self):
        """`boot` naming a held id in the other letter case runs, either way round — held ids are compared with letter case ignored (D10; row 11)"""
        for held, written in ((LETTERED_ID, LETTERED_ID.upper()), (LETTERED_ID.upper(), LETTERED_ID)):
            with self.subTest(held=held, written=written):
                self.given_status_answer(dict(status_slot(1, 1, owner=OWNER), device_id=held))

                self.assertAllowed(self.guard_command("xcrun simctl boot %s" % written))


# MARK: - D10, D17 · a subcommand aimed at another device (rows 2, 3, 8)

class AimedAtAnotherDevice(SessionHoldsH):

    def test_denies_boot_of_another_pool_device__and_the_reason_names_the_held_id_not_the_other(self):
        """`boot X` is refused, and the reason carries `H` and not `X` — the agent learns which device is its own, and the reason carries no command text (D10, D17; row 2)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot %s" % X))

        self.assertEqual((True, False), (H.lower() in reason.lower(), X.lower() in reason.lower()), reason)

    def test_denies_boot__by_device_name(self):
        """`boot "iPhone 17 Pro"` is refused — a name is not a held id (D10; row 3)"""
        self.denial_reason(self.guard_command('xcrun simctl boot "iPhone 17 Pro"'))

    def test_denies_a_subcommand_naming_the_held_id__when_another_word_is_another_devices_id(self):
        """`pair X H` is refused: one word is a simulator id the session does not hold (D10; row 8)"""
        self.denial_reason(self.guard_command("xcrun simctl pair %s %s" % (X, H)))


# MARK: - D10 · `booted` and `all` (row 4)

class BootedAndAll(SessionHoldsH):

    def test_denies_shutdown_all_shutdown_booted_and_io_booted(self):
        """`shutdown all`, `shutdown booted` and `io booted screenshot` are refused — each reaches devices other sessions use (D10; row 4)"""
        for command in ("xcrun simctl shutdown all", "xcrun simctl shutdown booted",
                        "xcrun simctl io booted screenshot out.png"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_booted__beside_the_held_id(self):
        """a word `booted` refuses the command even when another word is `H` (D10 "none is `booted` or `all`")"""
        self.denial_reason(self.guard_command("xcrun simctl openurl booted %s" % H))


# MARK: - D10 · subcommands that change the pool (row 6)

class ChangesThePool(SessionHoldsH):

    def test_denies_erase_delete_create_and_rename__whatever_follows(self):
        """`erase H`, `delete unavailable`, `create "Example Sim 9" …` and `rename H other` are refused, the held device included — they change which devices match a pool row (D10; row 6)"""
        for command in ("xcrun simctl erase %s" % H, "xcrun simctl delete unavailable",
                        'xcrun simctl create "Example Sim 9" "iPhone 17 Pro" "iOS 27.2"',
                        "xcrun simctl rename %s other" % H):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_clone_upgrade_and_runtime__aimed_at_the_held_id(self):
        """`clone H copy`, `upgrade H <runtime>` and `runtime delete <image>` are refused (D10, ask 4)"""
        for command in ("xcrun simctl clone %s copy" % H,
                        "xcrun simctl upgrade %s com.apple.CoreSimulator.SimRuntime.iOS-27-2" % H,
                        "xcrun simctl runtime delete %s" % H):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


    def test_denies_a_pool_subcommand__behind_a_simctl_option(self):
        """`xcrun simctl --set /tmp/devices delete H` and `… erase H` are refused: an option before the subcommand does not hide it (D10 "whatever follows"; review finding 3)"""
        for command in ("xcrun simctl --set /tmp/devices delete %s" % H, "xcrun simctl --set /tmp/devices erase %s" % H):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

# MARK: - D10 · subcommands that only read (row 7)

class OnlyReads(SessionHoldsH):

    def test_allows_list_help_and_no_subcommand(self):
        """`list devices --json`, `help` and a bare `simctl` run — they touch no device (D10; row 7)"""
        for command in ("xcrun simctl list devices --json", "xcrun simctl help", "xcrun simctl"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))


# MARK: - D9 · the device variable (rows 9, 10)

class DeviceVariable(SessionHoldsH):

    def test_allows_the_device_variable__bare_and_braced_in_quotes(self):
        """`boot $ROBOLEASE_DEVICE_ID` and `boot "${ROBOLEASE_DEVICE_ID}"` run — the context block tells the agent to use that variable (D9; row 9)"""
        for command in ("xcrun simctl boot $ROBOLEASE_DEVICE_ID", 'xcrun simctl boot "${ROBOLEASE_DEVICE_ID}"'):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_denies_any_other_variable(self):
        """`boot $UDID` is refused — no other `$` word counts as held (D9; row 10)"""
        self.denial_reason(self.guard_command("xcrun simctl boot $UDID"))

    def test_denies_the_device_variable__when_the_session_holds_nothing(self):
        """`boot $ROBOLEASE_DEVICE_ID` is refused when no slot is leased to the session — it counts only while one is (D9)"""
        self.given_status_answer(status_slot(2, 2, owner=OTHER_OWNER))

        self.denial_reason(self.guard_command("xcrun simctl boot $ROBOLEASE_DEVICE_ID"))


    def test_denies_ansi_c_quoting(self):
        """`xcrun simctl io $'X' screenshot H` is refused: the shell passes `X`, which the guard cannot read through `$'…'` (D14; review finding 4)"""
        self.denial_reason(self.guard_command("xcrun simctl io $'%s' screenshot %s" % (X, H)))

if __name__ == "__main__":
    unittest.main()
