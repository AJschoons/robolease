"""The instructions' bound for a pool of three kinds (robolease-021 D4, D16): `robolease rules` says
that `--slot N` leases a slot of any kind, an Android emulator included (T1), and that an Android
row may be on request and then only `--slot` leases it (T2); no text says that `acquire` and `run`
lease a simulator unless given `--kind android-emulator`, or that a pool has two kinds (T3); and the
`--kind` help line of `acquire` and `run` names the three kinds (D4, D16).

The tests hold facts, not sentences: which words share a sentence, or appear at all. The wording is
copy for the maintainer, set against the commands by U2's matrix and scratch run.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. `AGENTS.md` and `README.md` are read as files at the checkout's root."""
import re
import unittest

from tests.lease_harness import ROOT, LeaseTestCase

ANDROID_WORD = re.compile(r"(?i)android")
ON_REQUEST_WORD = re.compile(r"(?i)on[ _-]request")
KINDS = ("ios-simulator", "ios-device", "android-emulator")
# The wording no text may carry: it makes simulators the default for both kinds.
UNLESS_GIVEN = "unless given --kind android-emulator"
TWO_KINDS = "two kinds"


def flattened(text):
    """`text` with Markdown's backticks dropped, every run of white space one space, in lower case:
    a phrase is found however a line wraps it."""
    return re.sub(r"\s+", " ", text.replace("`", "")).lower()


def blocks_of(text):
    """The blank-line separated blocks of `text`, each flattened to one line."""
    return [re.sub(r"\s+", " ", block).strip() for block in re.split(r"\n\s*\n", text) if block.strip()]


def sentences_of(block):
    """The sentences of one flattened block: split after a full stop followed by a space."""
    return [sentence for sentence in re.split(r"(?<=\.)\s+", block) if sentence]


def option_help(help_text, option):
    """The help of `option` in a `--help`: its line, and the lines after it that are not another
    option's, flattened."""
    lines = help_text.splitlines()
    starts = [index for index, line in enumerate(lines) if line.strip().startswith(option)]
    if not starts:
        return ""
    held = [lines[starts[0]]]
    for line in lines[starts[0] + 1:]:
        if not line.strip() or line.strip().startswith("-"):
            break
        held.append(line)
    return re.sub(r"\s+", " ", " ".join(held))


class RulesText(LeaseTestCase):

    def setUp(self):
        super().setUp()
        result = self.robolease("rules")
        self.assertEqual(0, result.returncode, result.stderr)
        self.text = result.stdout


# MARK: - T1 · `--slot` leases a slot of any kind, an Android emulator included (D16)

class SlotReachesAnyKind(RulesText):

    def test_says_slot_reaches_an_android_emulator__in_a_sentence_apart_from_on_request(self):
        """a sentence holds `--slot` and names Android, and is not the on-request sentence — 019's "a simulator or a physical device" would keep an agent from naming an Android slot (D16 "T1, `--slot N` leases slot N of any kind, an Android emulator included"; D7)"""
        sentences = [sentence for block in blocks_of(self.text) for sentence in sentences_of(block)
                     if "--slot" in sentence and ANDROID_WORD.search(sentence) and not ON_REQUEST_WORD.search(sentence)]

        self.assertTrue(sentences, self.text)


# MARK: - T2 · an Android row may be on request, and then only `--slot` leases it (D16)

class AndroidRowOnRequest(RulesText):

    def test_says_an_android_slot_may_be_on_request__beside_slot(self):
        """a sentence names Android and on request, in a block that names `--slot` — an agent must learn that a kind request never gets such a slot (D16 "T2, an Android row may be marked on request, and then only `--slot` leases it"; D8)"""
        blocks = [block for block in blocks_of(self.text) if "--slot" in block
                  and [sentence for sentence in sentences_of(block)
                       if ANDROID_WORD.search(sentence) and ON_REQUEST_WORD.search(sentence)]]

        self.assertTrue(blocks, self.text)


# MARK: - T3 · no text says a simulator unless `--kind android-emulator`, or two kinds (D16)

class NoTwoKindSentenceInTheRules(RulesText):

    def test_holds_no_unless_given_kind_android_emulator(self):
        """010's "Both lease simulators unless given --kind android-emulator" is false beside `--slot` on any kind and `--kind ios-device` (D16 "T3 … no sentence says … that `acquire` and `run` lease a simulator unless given `--kind android-emulator`"; `X cli.py:44`)"""
        self.assertNotIn(UNLESS_GIVEN, flattened(self.text))

    def test_holds_no_two_kinds(self):
        """Declared guard where it passes at U1's tip: a pool holds three kinds, and a merge that carried 010's or 013's count would say two (D16 "T3 … no sentence says a pool has two kinds only")"""
        self.assertNotIn(TWO_KINDS, flattened(self.text))


class NoTwoKindSentenceInTheDocs(unittest.TestCase):

    def assertNoTwoKindSentence(self, name):
        text = flattened((ROOT / name).read_text(encoding="utf-8"))

        self.assertEqual((False, False), (UNLESS_GIVEN in text, TWO_KINDS in text))

    def test_holds_neither_phrase__in_agents_md(self):
        """`AGENTS.md` says neither "unless given `--kind android-emulator`" nor "two kinds" (D16 "T3, in all three texts"; `U AGENTS.md:90`)"""
        self.assertNoTwoKindSentence("AGENTS.md")

    def test_holds_neither_phrase__in_readme_md(self):
        """Declared guard where it passes at U1's tip: `README.md` says neither (D16 "T3, in all three texts")"""
        self.assertNoTwoKindSentence("README.md")


# MARK: - D4, D16 · the `--kind` help line names the three kinds

class KindHelpNamesThreeKinds(LeaseTestCase):

    def assertKindHelpNamesThreeKinds(self, verb):
        result = self.robolease(verb, "--help")

        self.assertEqual(0, result.returncode, result.stderr)
        line = option_help(result.stdout, "--kind")
        self.assertEqual(KINDS, tuple(kind for kind in KINDS if kind in line), result.stdout)

    def test_names_ios_simulator_ios_device_and_android_emulator__in_acquire_help(self):
        """Declared guard where it passes at U1's tip: `acquire --help`'s `--kind` line names all three kinds (D4 "`--kind` takes three values"; D16 "The `--kind` help line names all three kinds")"""
        self.assertKindHelpNamesThreeKinds("acquire")

    def test_names_ios_simulator_ios_device_and_android_emulator__in_run_help(self):
        """Declared guard where it passes at U1's tip: `run --help`'s `--kind` line the same (D4; D16)"""
        self.assertKindHelpNamesThreeKinds("run")


if __name__ == "__main__":
    unittest.main()
