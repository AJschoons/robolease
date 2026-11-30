"""Held-out examples for robolease-013's guard and instructions, one per rule of its U3 behavior
table (G1 to G10): cases the spec's tests do not name, each from the brief's own words.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's simulator `H`, slot 20's phone `P` and slot 21's phone `Q`, leased as each test says.
`rules` runs as `bin/robolease`; the adapter's README is read from the checkout."""
import unittest

from tests.lease_harness import (
    DEVICE_KIND, OTHER_OWNER, OWNER, PHONE_UDID, ROOT, SECOND_PHONE_UDID, HookTestCase, LeaseTestCase, device_id,
    status_slot,
)
from tests.test_device_instructions import blocks_holding

H = device_id(1)
P = PHONE_UDID
Q = SECOND_PHONE_UDID
# A fixture UDID with letters, so that its lower-case spelling differs from its own.
LETTERED = "AAAAAAAA-BBBBBBBBBBBBBBBB"
README = ROOT / "adapters" / "claude-code" / "README.md"


def phone_slot(slot, udid, owner=None):
    """A `status --json` entry for an `ios-device` slot, with only the keys the guard reads."""
    return dict(status_slot(slot, 0, owner=owner), kind=DEVICE_KIND, device_id=udid)


def simulator_slot(slot, n, owner=None):
    """A `status --json` entry for an `ios-simulator` slot."""
    return dict(status_slot(slot, n, owner=owner), kind="ios-simulator")


class GuardHeldOut(HookTestCase):

    def test_allows_another_list_subcommand__when_nothing_is_held(self):
        """G1: `xcrun devicectl list preferredDDI` runs with nothing held — D17 "Allowed for any session: … `list …`\""""
        self.given_status_answer(phone_slot(20, P, owner=OTHER_OWNER))

        self.assertAllowed(self.guard_command("xcrun devicectl list preferredDDI"))

    def test_allows_process_terminate_at_the_held_phone__joined_and_in_lower_case(self):
        """G2: `device process terminate --device=<p lower> --pid 1` runs for P's holder — D17 "in either letter case, or written `--device=<UDID>`"; A7 every `device` subcommand"""
        self.given_status_answer(phone_slot(20, LETTERED, owner=OWNER))

        self.assertAllowed(self.guard_command(
            "xcrun devicectl device process terminate --device=%s --pid 1" % LETTERED.lower()))

    def test_denies_reboot__with_an_empty_joined_value(self):
        """G3: `device reboot --device=` is refused for P's holder — no held UDID follows the option (D17)"""
        self.given_status_answer(phone_slot(20, P, owner=OWNER))

        self.denial_reason(self.guard_command("xcrun devicectl device reboot --device="))

    def test_denies_a_manage_subcommand_other_than_pairing(self):
        """G4: `devicectl manage ddis update` is refused for P's holder — D17 "Every other `devicectl` subcommand (`manage`, …) … refused\""""
        self.given_status_answer(phone_slot(20, P, owner=OWNER))

        self.denial_reason(self.guard_command("xcrun devicectl manage ddis update"))

    def test_denies_reboot_of_another_phone__after_a_pipe(self):
        """G5: `echo x | xcrun devicectl device reboot --device Q` is refused for P's holder — every segment is judged (D17 "joins the judged tools"; the base's segment rule)"""
        self.given_status_answer(phone_slot(20, P, owner=OWNER), phone_slot(21, Q, owner=OTHER_OWNER))

        self.denial_reason(self.guard_command("echo x | xcrun devicectl device reboot --device %s" % Q))

    def test_allows_simctl_at_the_device_variable__when_a_simulator_and_a_phone_are_held(self):
        """G6: `xcrun simctl boot $ROBOLEASE_DEVICE_ID` runs while H and P are held — the variable counts for `simctl` while a simulator is held (the base's rule, D17 "`simctl` rules count held simulators only")"""
        self.given_status_answer(simulator_slot(1, 1, owner=OWNER), phone_slot(20, P, owner=OWNER))

        self.assertAllowed(self.guard_command("xcrun simctl boot $ROBOLEASE_DEVICE_ID"))

    def test_names_both_held_phones_with_device_advice(self):
        """G7: holding P and Q, `xcrun simctl shutdown all` is refused naming P, Q and `--device` — D17 "a refusal names what the session holds by kind\""""
        self.given_status_answer(phone_slot(20, P, owner=OWNER), phone_slot(21, Q, owner=OWNER))

        reason = self.denial_reason(self.guard_command("xcrun simctl shutdown all"))

        self.assertEqual((True, True, True), (P in reason, Q in reason, "--device" in reason), reason)

    def test_denies_reboot_of_the_phone__from_a_payload_with_no_session(self):
        """G8: a payload with no `session_id` holds nothing, so `device reboot --device P` is refused though P is leased to `session-abc` — D17 "The session is the payload's `session_id`, as at the base\""""
        self.given_status_answer(phone_slot(20, P, owner=OWNER))

        self.denial_reason(self.guard(self.bash_payload("xcrun devicectl device reboot --device %s" % P, owner=None)))


class ShortOptionSpellings(HookTestCase):
    """`devicectl` reads `-d` as `--device`, and a group of short options such as `-qd`
    as `-q -d`, so a second device can follow a held one in either spelling (D17 "any other
    spelling of the option, `-d` included, is refused")."""

    def setUp(self):
        super().setUp()
        self.given_status_answer(phone_slot(20, P, owner=OWNER), phone_slot(21, Q, owner=OTHER_OWNER))

    def test_denies_reboot__with_the_held_phone_then_another_after_a_short_option(self):
        """`--device P -d Q` and `--device P -qd Q` are refused for P's holder — the second spelling names Q"""
        for command in ("xcrun devicectl device reboot --device %s -d %s" % (P, Q),
                        "xcrun devicectl device reboot --device %s -qd %s" % (P, Q)):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_names_the_single_dash_refusal__in_the_reason(self):
        """the refusal of `--device P -qd Q` says a single-dash word holding `d` is refused, so a holder who named its own phone learns why (finish review, polish 1)"""
        reason = self.denial_reason(self.guard_command("xcrun devicectl device reboot --device %s -qd %s" % (P, Q)))

        self.assertIn("single-dash", reason)


class TextsHeldOut(LeaseTestCase):

    def test_rules_name_rename_and_the_id_destination(self):
        """G9: `rules` names `rename` (I7 "never pair, unpair, rename or erase") and `-destination id=` (I2) — D19"""
        text = self.robolease("rules").stdout

        self.assertEqual((True, True), ("rename" in text.lower(), "-destination id=" in text), text)

    def test_readme_says_the_sandbox_grants_are_untested__beside_devicectl(self):
        """G10: one block of the adapter README holds `devicectl`, `sandbox` and `untested` — D19 "`adapters/claude-code/README.md` I5, and that grants for a sandboxed `devicectl` are untested\""""
        text = README.read_text(encoding="utf-8")

        self.assertTrue(blocks_holding(text, "devicectl", "sandbox", "untested"), text)

    def test_readme_names_the_single_dash_refusal__beside_devicectl_device(self):
        """one block of the adapter README holds `devicectl device` and `single-dash`: the guard's short-option refusal is documented where its `devicectl` rule is (finish review, polish 2)"""
        text = README.read_text(encoding="utf-8")

        self.assertTrue(blocks_holding(text, "devicectl device", "single-dash"), text)

    def test_readme_says_a_reserved_device_keeps_its_state__beside_the_sandbox(self):
        """the README's sandbox block names `reserved`: only a device neither leased nor reserved shows `unavailable` there (finish review, polish 2)"""
        text = README.read_text(encoding="utf-8")

        self.assertTrue(blocks_holding(text, "devicectl", "sandbox", "reserved"), text)

    def test_rules_exit_3_lists_the_slots_it_considered(self):
        """the rules' exit-3 block says it lists the slots it considered: every device slot for `--kind ios-device`, only slot N for `--slot N` — "each slot asked for" was false for the first (finish review, polish 3)"""
        text = self.robolease("rules").stdout

        self.assertEqual((True, False), (bool(blocks_holding(text, "exit 3", "the slots it considered")),
                                         "each slot asked for" in text), text)


if __name__ == "__main__":
    unittest.main()
