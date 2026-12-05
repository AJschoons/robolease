"""The adapter's two texts carry the guard's Android rules (robolease-011 U2: "Texts:
`adapters/claude-code/README.md` and the skill gain the Android rules"), asserted by fixed tokens
from the contract, not sentences (assumed Q10): the held form, `adb -P <port> -s <serial>` with any
port and serial written (A5, D13), and the line that leases an emulator,
`robolease acquire --kind android-emulator` (A4). Each text is read from the checkout with
Markdown's backticks dropped and every run of white space made one space, so a line break or code
span does not hide a token."""
import re
import unittest

from tests.lease_harness import ROOT

PLUGIN = ROOT / "adapters" / "claude-code"
TEXTS = {"README.md": PLUGIN / "README.md", "SKILL.md": PLUGIN / "skills" / "robolease" / "SKILL.md"}
HELD_FORM = re.compile(r"\badb -P \S+ -s \S+")
ACQUIRE_AN_EMULATOR = "robolease acquire --kind android-emulator"


def flattened(text):
    """`text` with backticks dropped and every run of white space one space."""
    return re.sub(r"\s+", " ", text.replace("`", ""))


class AndroidRulesInTheTexts(unittest.TestCase):

    def test_writes_the_held_form_adb_P_and_s__in_the_readme_and_the_skill(self):
        """each text holds `adb -P <port> -s <serial>` — the one `adb` form the guard lets reach an emulator (U2 "Texts: … gain the Android rules"; A5 "`adb` runs when it is written `adb -P <port> -s <serial> <subcommand> …`") (assumed Q10)"""
        for name, path in TEXTS.items():
            with self.subTest(text=name):
                self.assertRegex(flattened(path.read_text(encoding="utf-8")), HELD_FORM)

    def test_names_the_acquire_line_for_an_emulator__in_the_readme_and_the_skill(self):
        """each text holds `robolease acquire --kind android-emulator` — how a session that holds no emulator gets one, since the guard leases none (U2 "Texts: … gain the Android rules"; A4) (assumed Q10)"""
        for name, path in TEXTS.items():
            with self.subTest(text=name):
                self.assertIn(ACQUIRE_AN_EMULATOR, flattened(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
