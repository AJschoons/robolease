"""The instructions' bound for a physical Android device (robolease-014 D18; U2 check 7), asserted by
fixed tokens, never sentences. `robolease rules` states I1 to I7 and `AGENTS.md` D2's row and I1, I2,
I4 and I5: both carry `--kind android-device` (I1), the request with `serial` and
`adb_server_port` in one block (I1, I2), and `5037` with `kill-server` and `start-server` in one
block (I5); `rules` names `tcpip` and `connect` (I7); `AGENTS.md` shows D2's row as JSON. The
adapter's `SKILL.md` carries I1, I2, I5 (with exit 4 and the adb server) and I6 (exit 3 beside
Android). The adapter's `README.md` carries D16's rules: `usb`, `tcpip`, `attach` and `detach` in
one block, and the held form `-P 5037 -s`. `rules` still reads nothing with a phone row in the spec.

A block is a run of lines between blank lines; tokens are matched with letter case ignored unless a
test says otherwise. Which statement's tokens share a block is assumed (Q7). Statements I3, I4, I6
in `rules`, and the rest of each text's wording, are the evidence matrix's
(`evidence/U2-instructions.md`), not these tests'.

`rules` runs as `bin/robolease` under `tests.support.scratch_env`, set up by `tests/lease_harness.py`;
the reads-nothing case adds the fake SDK and a fake default adb server
(`tests/android_device_pool.py`). The other texts are read from the checkout."""
import re
import unittest

from tests.android_device_pool import AndroidDeviceTestCase
from tests.lease_harness import ROOT, LeaseTestCase, lines_naming
from tests.test_device_instructions import blocks, blocks_holding

AGENTS = ROOT / "AGENTS.md"
PLUGIN = ROOT / "adapters" / "claude-code"
SKILL = PLUGIN / "skills" / "robolease" / "SKILL.md"
README = PLUGIN / "README.md"

PHONE_REQUEST = "--kind android-device"
# D2's row as JSON writes it: the kind, and the `serial` key.
ROW_KIND = r'"kind":\s*"android-device"'
ROW_SERIAL = r'"serial":'
# D16's transport subcommands, each a whole word.
TRANSPORT_WORDS = (r"(?i)\busb\b", r"(?i)\btcpip\b", r"(?i)\battach\b", r"(?i)\bdetach\b")


def blocks_matching(text, *patterns):
    """The blocks of `text` each of `patterns` (regular expressions) is found in."""
    return [block for block in blocks(text) if all(re.search(pattern, block) for pattern in patterns)]


def blocks_naming_exit_and(text, number, word):
    """The blocks of `text` naming `number` as a whole number and holding `word`, letter case ignored."""
    return [block for block in blocks_holding(text, word) if lines_naming(block, number)]


class StatementChecks:
    """I1, I2 and I5 by their tokens; mixed into a case whose `self.text` is the text under test."""

    def test_names_kind_android_device(self):
        """the text names `--kind android-device` — I1: a phone is leased only by asking for its kind or its slot (D18 I1; U2 check 7 "`--kind android-device`")"""
        self.assertIn(PHONE_REQUEST, self.text)

    def test_holds_the_request_with_serial_and_adb_server_port__in_one_block(self):
        """one block holds `--kind android-device`, `serial` and `adb_server_port` — I2: the phone is reached as `adb -P <adb_server_port> -s <serial>`, both from the lease it asked for (D18 I1, I2; U2 check 7 "`serial`, `adb_server_port`") (assumed Q7)"""
        self.assertTrue(blocks_holding(self.text, PHONE_REQUEST, "serial", "adb_server_port"), self.text)

    def test_holds_5037_with_kill_server_and_start_server__in_one_block(self):
        """one block holds `5037`, `kill-server` and `start-server` — I5: the phone is on the default server, which no agent stops or starts (D18 I5 "never run `adb kill-server` or `adb start-server`"; U2 check 7 "`5037`") (assumed Q7)"""
        self.assertTrue(blocks_holding(self.text, "5037", "kill-server", "start-server"), self.text)


# MARK: - R8 · check 7 · `robolease rules` (D18 "`rules` … states all seven")

class RulesText(StatementChecks, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.text = self.robolease("rules").stdout

    def test_names_tcpip_and_connect(self):
        """the rules name `tcpip` and `connect` as words — I7: never pair, connect or switch a phone to `tcpip` (D18 I7) (assumed Q7)"""
        for pattern in (r"(?i)\btcpip\b", r"(?i)\bconnect\b"):
            with self.subTest(pattern=pattern):
                self.assertRegex(self.text, pattern)


class RulesReadNothing(AndroidDeviceTestCase):

    def test_reads_no_listing_and_runs_no_adb__with_a_phone_row_in_the_spec(self):
        """with slot 30's phone in the spec and listed, `rules` exits 0 with no connection to the default server, no `adb` call and no `simctl list` — the rules print from nothing (D4 "It is fetched only when the spec has an `android-device` row, by `status` and by an `acquire` or `run` of kind `android-device`") Declared guard: `rules` reading the spec or fetching the listing (U1's behaviour)."""
        self.given_phone_pool()

        result = self.robolease("rules", env=self.env(ROBOLEASE_SPEC=str(self.spec_path)))

        self.assertEqual((0, 0, [], 0), (result.returncode, self.connections(), self.adb_calls(), self.list_calls()),
                         result.stderr)


# MARK: - R8 · check 7 · `AGENTS.md` (D18 "`AGENTS.md` the row of D2 and I1, I2, I4 and I5")

class AgentsText(StatementChecks, unittest.TestCase):

    def setUp(self):
        self.text = AGENTS.read_text(encoding="utf-8")

    def test_shows_the_phone_row_with_its_serial__in_one_block(self):
        """one block holds `"kind": "android-device"` and the key `"serial":` — D2's row, shown as the file shows the other kinds' rows (D18 "`AGENTS.md` the row of D2"; D2 `{"slot": N, "kind": "android-device", "name": <label>, "serial": <serial>}`) (assumed Q7)"""
        self.assertTrue(blocks_matching(self.text, ROW_KIND, ROW_SERIAL), self.text)


# MARK: - R8 · check 7 · the adapter's skill (D18 "`SKILL.md` I1, I2, I5 and I6")

class SkillText(unittest.TestCase):

    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def test_names_kind_android_device(self):
        """`SKILL.md` names `--kind android-device` — I1 (D18 I1)"""
        self.assertIn(PHONE_REQUEST, self.text)

    def test_holds_the_request_with_serial_and_adb_server_port__in_one_block(self):
        """one block of `SKILL.md` holds `--kind android-device`, `serial` and `adb_server_port` — I2 (D18 I1, I2) (assumed Q7)"""
        self.assertTrue(blocks_holding(self.text, PHONE_REQUEST, "serial", "adb_server_port"), self.text)

    def test_holds_5037_with_kill_server_and_start_server__in_one_block(self):
        """one block of `SKILL.md` holds `5037`, `kill-server` and `start-server` — I5: the default server is no agent's to stop or start (D18 I5) (assumed Q7)"""
        self.assertTrue(blocks_holding(self.text, "5037", "kill-server", "start-server"), self.text)

    def test_names_exit_4_and_the_adb_server__in_one_block(self):
        """one block of `SKILL.md` names exit 4 and holds `adb server` — I5: exit 4 naming the adb server means tell the person (D18 I5 "exit 4 naming the adb server means: tell the person") (assumed Q7)"""
        self.assertTrue(blocks_naming_exit_and(self.text, 4, "adb server"), self.text)

    def test_names_exit_3_and_android__in_one_block(self):
        """one block of `SKILL.md` names exit 3 and holds `android` — I6: exit 3 names why a phone is unavailable; tell the person (D18 I6) (assumed Q7)"""
        self.assertTrue(blocks_naming_exit_and(self.text, 3, "android"), self.text)


# MARK: - R8 · check 7 · the adapter's README (D18 "`adapters/claude-code/README.md` D16's rules")

class ReadmeText(unittest.TestCase):

    def setUp(self):
        self.text = README.read_text(encoding="utf-8")

    def test_names_usb_tcpip_attach_and_detach__in_one_block(self):
        """one block of the README holds `usb`, `tcpip`, `attach` and `detach` as words — D16's transport refusals for a phone (D18 "README.md D16's rules"; D16 "`usb`, `tcpip`, `attach` and `detach` are refused") (assumed Q7)"""
        self.assertTrue(blocks_matching(self.text, *TRANSPORT_WORDS), self.text)

    def test_names_the_phones_held_form(self):
        """the README holds `-P 5037 -s` — D16: a session reaches a held phone as `adb -P 5037 -s <serial> <subcommand>`, letter case kept (D16; D18 "README.md D16's rules") (assumed Q7)"""
        self.assertIn("-P 5037 -s", self.text)


if __name__ == "__main__":
    unittest.main()
