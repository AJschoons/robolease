"""The instructions' bound for physical devices (robolease-013 D19; U3 check 6), asserted by fixed
tokens, not sentences: `robolease rules` carries I1 (`--kind ios-device`, `--slot`), I2
(`--device`), I5 (`devicectl` and the sandbox in one block), I6 (exit 3 and `unavailable` in one
block) and I7 (`unpair`), and still runs no `devicectl` and no `simctl list` with a device row in the
spec; the adapter's `SKILL.md` carries I1, I2 (`--device`, `-destination id=`), I5 and I6; the
adapter's `README.md` carries I5. A block is text between blank lines; tokens are matched with
letter case ignored where the docstring says so. Exits 3 and 4 in `rules` are pinned by
`tests/test_rules.py`'s `test_names_exit_3_and_exit_4`, and its no-spec, no-store reads by that
suite's `PrintedFromNothing`.

`rules` runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with the fake `xcrun` and the fake `ps` first on PATH. The two adapter
texts are read from the checkout."""
import re
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import PHONE_UDID, ROOT, LeaseTestCase, device_row, lines_naming, row, sim

PLUGIN = ROOT / "adapters" / "claude-code"
SKILL = PLUGIN / "skills" / "robolease" / "SKILL.md"
README = PLUGIN / "README.md"


def blocks(text):
    """The blocks of `text`: its runs of lines between blank lines."""
    return [block for block in re.split(r"\n[ \t]*\n", text) if block.strip()]


def blocks_holding(text, *words):
    """The blocks of `text` holding every one of `words`, letter case ignored."""
    return [block for block in blocks(text) if all(word.lower() in block.lower() for word in words)]


def blocks_naming_exit_3_and(text, word):
    """The blocks of `text` naming 3 as a whole number and holding `word`, letter case ignored."""
    return [block for block in blocks_holding(text, word) if lines_naming(block, 3)]


# MARK: - D19 · `robolease rules` (rows 48 to 53)

class RulesText(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.text = self.robolease("rules").stdout

    def test_names_kind_ios_device_and_slot(self):
        """the rules name `--kind ios-device` and `--slot` — I1: a physical device is leased only by asking for it (D19 I1; U3 check 6; row 48)"""
        for token in ("--kind ios-device", "--slot"):
            with self.subTest(token=token):
                self.assertIn(token, self.text)

    def test_names_the_device_option(self):
        """the rules name `--device` — I2: a held phone is named to `devicectl` as `--device <id>` (D19 I2; U3 check 6; row 49)"""
        self.assertIn("--device", self.text)

    def test_names_devicectl_and_the_sandbox_in_one_block(self):
        """one block of the rules holds `devicectl` and `sandbox` — I5: the device tools were seen not to run in a sandboxed shell (D19 I5; row 50) (assumed Q7)"""
        self.assertTrue(blocks_holding(self.text, "devicectl", "sandbox"), self.text)

    def test_names_exit_3_and_unavailable_in_one_block(self):
        """one block of the rules names exit 3 and holds `unavailable` — I6: exit 3 says why a device is unavailable (D19 I6; U3 check 6 "exit 3 and 4"; row 51) (assumed Q7)"""
        self.assertTrue(blocks_naming_exit_3_and(self.text, "unavailable"), self.text)

    def test_names_unpair(self):
        """the rules name `unpair` — I7: never pair, unpair, rename or erase a device (D19 I7; row 52) (assumed Q7)"""
        self.assertIn("unpair", self.text.lower())


class RulesReadNothing(LeaseTestCase):

    def test_runs_no_devicectl_and_no_simctl_list__with_a_device_row_in_the_spec(self):
        """with a spec holding a device row and a listed phone, `rules` exits 0 having run no `devicectl` and no `simctl list` — the rules print from nothing, and only D4's three commands list devices (D4 "No other command … runs `devicectl`"; D19 "`rules`"; U3 check 6; row 53)"""
        spec = self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))

        result = self.robolease("rules", env=self.env(ROBOLEASE_SPEC=str(spec)))

        self.assertEqual((0, [], 0), (result.returncode, self.devicectl_calls(), self.list_calls()), result.stderr)


# MARK: - D19 · the adapter's skill (rows 54 to 57)

class SkillText(unittest.TestCase):

    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def test_names_kind_ios_device_and_slot(self):
        """`SKILL.md` names `--kind ios-device` and `--slot` — I1 (D19 "`SKILL.md` I1, I2, I5 and I6"; row 54)"""
        for token in ("--kind ios-device", "--slot"):
            with self.subTest(token=token):
                self.assertIn(token, self.text)

    def test_names_the_device_option_and_an_id_destination(self):
        """`SKILL.md` names `--device` and `-destination id=` — I2: a held device is named by its `device_id` to `devicectl` and `xcodebuild` (D19 I2; row 55)"""
        for token in ("--device", "-destination id="):
            with self.subTest(token=token):
                self.assertIn(token, self.text)

    def test_names_devicectl_and_the_sandbox_in_one_block(self):
        """one block of `SKILL.md` holds `devicectl` and `sandbox` — I5 (D19 I5; row 56) (assumed Q7)"""
        self.assertTrue(blocks_holding(self.text, "devicectl", "sandbox"), self.text)

    def test_names_exit_3_and_unavailable_in_one_block(self):
        """one block of `SKILL.md` names exit 3 and holds `unavailable` — I6: tell the person why (D19 I6; row 57) (assumed Q7)"""
        self.assertTrue(blocks_naming_exit_3_and(self.text, "unavailable"), self.text)


# MARK: - D19 · the adapter's README (row 58)

class ReadmeText(unittest.TestCase):

    def test_names_devicectl_and_the_sandbox_in_one_block(self):
        """one block of the adapter's `README.md` holds `devicectl` and `sandbox` — I5, for whoever sets up the harness (D19 "`adapters/claude-code/README.md` I5"; row 58) (assumed Q7)"""
        text = README.read_text(encoding="utf-8")

        self.assertTrue(blocks_holding(text, "devicectl", "sandbox"), text)


if __name__ == "__main__":
    unittest.main()
