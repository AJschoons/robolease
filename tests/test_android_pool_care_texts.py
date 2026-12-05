"""The texts a reader learns the Android pool from (011's U3 rule L7; D3, D4, D6, D9, D19): `robolease
rules`, which prints `RULES` from `robolease/cli.py`, and `AGENTS.md` state the row key
`system_image`, that converge creates an Android row's AVD from its image and never deletes or edits
one, and the `adb -P <port> -s <serial>` form the guard wants; `AGENTS.md` also says a reserved
Android slot reads `reserved`, not `missing`, and that `ANDROID_EMULATOR_HOME` and `ANDROID_SDK_HOME`
are not read (`reviews/doc-gate-U1-AGENTS.md`). The core names no harness (D19).

The words are the Worker's: each test holds key tokens found together in one block of text (a run
of lines between blank lines), never a sentence. `tests/test_packaging.py`'s one-paragraph README pin
is not repeated here; it runs unchanged.

`robolease rules` runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`; `AGENTS.md` and the core's files are read from the checkout."""
import os
import re
import unittest

from tests.lease_harness import ROOT, LeaseTestCase

ROW_KEY = "system_image"
CONVERGE = r"(?i)\bconverge\b"
AVD = r"\bAVDs?\b"
CREATES = r"(?i)\bcreat"
IMAGE = r"(?i)\bimage\b|system_image"
NEVER = r"(?i)\bnever\b"
DELETES = r"(?i)\bdelet"
EDITS = r"(?i)\b(edit|chang|modif|overwrit)"
# The contract's form, `adb -P <port> -s <serial>`; the placeholders' words are the Worker's.
ADB_FORM = r"adb -P <[^<>\s]+> -s <[^<>\s]+>"
GUARD = r"(?i)\bguard\b"
RESERVED = r"`reserved`"
MISSING = r"`missing`"
ANDROID = r"(?i)\bandroid\b|\bAVD\b"
NOT_READ = r"(?i)\b(not|never|ignor)"
UNREAD_VARIABLES = ("ANDROID_EMULATOR_HOME", "ANDROID_SDK_HOME")
# Joined from parts: `tests/test_packaging.py` lets only the project hook spell the second name.
HARNESS_NAMES = (b"claude", b"robo" + b"wright")


def blocks_with(text, *patterns):
    """The blocks of `text` (runs of lines between blank lines) each of `patterns` is found in."""
    blocks = [block for block in re.split(r"\n\s*\n", text) if block.strip()]
    return [block for block in blocks if all(re.search(pattern, block) for pattern in patterns)]


class TextChecks:
    """Mixed into a case whose `self.text` is the text under test."""

    def test_names_the_system_image_row_key(self):
        """the text names the row key `system_image` — a person writing a spec must know what to call the image an AVD is made from (L7 "They state the row key"; D3 "An `android-emulator` row may carry `system_image`"; L7.1, L7.5)"""
        self.assertIn(ROW_KEY, self.text)

    def test_says_converge_creates_an_android_rows_avd_from_its_image(self):
        """one block names converge, an AVD, creating and the image — the person learns converge makes the AVD the row declares (L7 "what converge does for Android"; D5 "Converge creates an AVD"; D3; L7.2, L7.6)"""
        self.assertTrue(blocks_with(self.text, CONVERGE, AVD, CREATES, IMAGE))

    def test_says_converge_never_deletes_or_edits_an_avd(self):
        """one block names converge, an AVD, `never`, deleting and editing — an AVD holds the person's apps and sign-ins, and they must know converge will not touch one (L7 "what converge does for Android"; D6 "Converge never deletes or edits an existing AVD"; L7.3, L7.7)"""
        self.assertTrue(blocks_with(self.text, CONVERGE, AVD, NEVER, DELETES, EDITS))


# MARK: - L7 · `robolease rules` (`RULES`)

class RulesText(TextChecks, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.text = self.robolease("rules").stdout

    def test_gives_the_adb_dash_p_dash_s_form(self):
        """the rules give `adb -P <port> -s <serial>` — the only form the guard lets through for a held emulator (L7 "the guard wants `adb -P <port> -s <serial>`"; D12; L7.4)"""
        self.assertRegex(self.text, ADB_FORM)


# MARK: - L7 · `AGENTS.md`

class AgentsText(TextChecks, unittest.TestCase):

    def setUp(self):
        self.text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")

    def test_says_the_guard_wants_the_adb_dash_p_dash_s_form(self):
        """one block names the guard and the form `adb -P <port> -s <serial>` — an agent working on the guard learns what it lets through (L7 "that the guard wants `adb -P <port> -s <serial>`"; D11, D12; L7.8)"""
        self.assertTrue(blocks_with(self.text, GUARD, ADB_FORM))

    def test_says_a_reserved_android_slot_reads_reserved_not_missing(self):
        """one block names an Android slot or AVD with `reserved` and `missing` — "every Android slot `missing`" is not true of a reserved one (L7 "a reserved Android slot reads `reserved`, not `missing`"; `reviews/doc-gate-U1-AGENTS.md` claim 8; L7.9)"""
        self.assertTrue(blocks_with(self.text, ANDROID, RESERVED, MISSING))

    def test_says_android_emulator_home_and_android_sdk_home_are_not_read(self):
        """one block names `ANDROID_EMULATOR_HOME` and `ANDROID_SDK_HOME` and says they are not read — a person who sets them would otherwise expect their AVDs to be found (L7; D4 "`ANDROID_EMULATOR_HOME` and `ANDROID_SDK_HOME` are not read"; `reviews/doc-gate-U1-AGENTS.md` Trim; L7.10)"""
        self.assertTrue(blocks_with(self.text, NOT_READ, *(re.escape(name) for name in UNREAD_VARIABLES)))


# MARK: - D19 · the core names no harness

class CoreNamesNoHarness(unittest.TestCase):

    def test_no_file_under_robolease_or_bin_names_a_harness(self):
        """no file under `robolease/` or `bin/` holds either name in `HARNESS_NAMES`, in any case — the core is the harness-free product (D19: a case-blind `git grep` for both names over `robolease` and `bin` prints nothing; L7.11)"""
        naming = []
        for top in ("robolease", "bin"):
            for folder, folders, files in os.walk(str(ROOT / top)):
                folders[:] = [name for name in folders if name != "__pycache__"]
                for name in files:
                    path = os.path.join(folder, name)
                    with open(path, "rb") as handle:
                        data = handle.read().lower()
                    if any(word in data for word in HARNESS_NAMES):
                        naming.append(os.path.relpath(path, str(ROOT)))

        self.assertEqual([], naming)


if __name__ == "__main__":
    unittest.main()
