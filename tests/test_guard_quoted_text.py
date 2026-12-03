"""The guard on a quoted `grep` pattern (026's P1 to P16; D2, D3, D5 to D8): when D3's five
conditions hold, the guard decides a command as the base decides the replaced command, each
pattern word of a `grep`, `egrep`, `fgrep` or `rg` segment replaced by `x`. So a tool named in
the pattern refuses nothing and leases nothing, and the rest of the command is judged as any
command, a first-need lease included. When any condition fails, the command is decided as at the
base: the unreadable rule, with the base's reason, and no `acquire`. A command with no backslash
before punctuation is decided as at the base. "The base" is the guard's decision with no exception,
the `BASE_*` reasons of `tests/lease_harness.py`.

The commands are the brief's code blocks, character for character, as Python literals: `\\|` in
a literal is the two characters backslash and pipe, `\\n` a newline, `B` is
`xcrun simctl shutdown all`. Each P9 to P14 group's first command (`P<n>_TARGET`) names the tool
only where that group's condition keeps it refused, and has a test of its own.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. `SessionHoldsH`: a recording `robolease` first on PATH answers
`status --json`, slot 1's device `H` leased to this session and slot 2's `X` to another.
`SessionHoldsNothing`: the recording `robolease` runs the checkout's `bin/robolease` on a scratch
spec and store in which slot 1 (`H`) is free and slot 2 (`X`) is leased to another session, so an
`acquire` would lease `H`. A session that holds nothing is on demand unless a test says otherwise
(assumed Qa)."""
import unittest

from tests.lease_harness import (
    AUTO_VARIABLE, BASE_HELD_ONE, BASE_OPAQUE, BASE_SIMCTL_DEVICE, BASE_XCODEBUILD_DESTINATION, OTHER_OWNER, OWNER,
    HookTestCase, base_refusal, base_refusal_holding_nothing, device_id, lease, on_request_row, options_of, row, sim,
    status_slot,
)

H = device_id(1)
X = device_id(2)
B = "xcrun simctl shutdown all"

# The reasons, all the base's, to the character.
SIMCTL_REASON_HOLDING_H = base_refusal(BASE_SIMCTL_DEVICE, BASE_HELD_ONE % (H, H))
UNREADABLE_REASON_HOLDING_H = base_refusal(BASE_OPAQUE, BASE_HELD_ONE % (H, H))
UNREADABLE_REASON_HOLDING_NOTHING = base_refusal_holding_nothing(BASE_OPAQUE, OWNER)

# MARK: - The P rows' commands (BRIEF.md, "U1 rules — the P rows")

P1_COMMANDS = [
    "grep -n 'simctl\\|xcodebuild' t.md",
    'grep -n "simctl\\|xcodebuild" t.md',
    "egrep -n 'simctl\\|xcodebuild' t.md",
    "fgrep -n 'simctl\\|xcodebuild' t.md",
    "rg -n 'simctl\\|xcodebuild' .",
]
P2_COMMAND = ("grep -n 'normalize)\\|spawn \"\\$UDID\"\\|\"\\$SIM_ID\"' a.md b.md; "
              "grep -n 'simctl\\|xcodebuild' t.md | head -30")
P3_COMMANDS = [
    "grep -n 'simctl \\(boot\\)' t.md",
    "xcrun simctl list devices | grep -E '\\(Booted\\)'",
]
P4_COMMAND = "cat >> f.md <<'EOF'\nxcrun simctl shutdown all $X\nEOF\ngrep -n 'simctl\\|xcodebuild' f.md"
P5_COMMANDS = [
    "grep -n 'a\\|b' t.md; xcrun simctl boot " + X,
    "grep 'a\\|b' f && " + B,
    "grep 'a\\|b' f > >(" + B + ")",
]
P6_COMMAND = "grep -n 'a\\|b' t.md; xcrun simctl boot " + H
P8_COMMAND = "grep 'a\\|b' f | xargs xcrun simctl shutdown"

# (e) a backslash-punctuation that is not inside a quoted span of a pattern word
P9_TARGET = "sed -n '/simctl\\|x/p' t.md"
P9_OTHERS = [
    "grep 'simctl\\|x' f; echo a\\|b",
    "grep 'a\\|b' f; echo 'simctl\\|x'",
    "sh -c 'grep \"a\\|b\" f; " + B + "'",
    "bash -c 'grep \"a\\|b\" f; " + B + "'",
    "zsh -c 'grep \"a\\|b\" f; " + B + "'",
    "dash -c 'grep \"a\\|b\" f; " + B + "'",
    "eval '" + B + "; echo \"a\\|b\"'",
    "env '\\|'= " + B,
    "env grep 'a\\|b' f; echo simctl",
    "find . -name '*.md' -exec grep -n 'simctl\\|x' {} +",
    "grep a\\|b f; " + B,
    "echo simctl \\; ls",
    "find . -name x -exec " + B + " \\;",
    "python3 - <<'EOF'\nprint('simctl\\|x')\nEOF",
    "bash -s '\\|' cat <<'EOF'\n" + B + "\nEOF",
]
# (c) a match of LITERAL_PUNCTUATION's first alternative
P10_TARGET = "grep 'simctl\\|x' f; tr -d '()' < f"
P10_OTHERS = [
    "grep 'a\\|b' f; tr -d '()' < f; echo simctl",
    "tr -d '()' < t.md; echo simctl",
    "xcrun simctl list devices | tr -d '()'",
    "grep -c '|' t.md; echo simctl",
    "env '|'= " + B,
    "find . -name x -exec " + B + " ';'",
    "find . -name x -exec " + B + " ';;'",
]
# (b) a mark or `${`, quoted or not; (a) a << the base finds no here-document for
P11_TARGET = "grep -n '`simctl`\\|x' t.md"
P11_OTHERS = [
    "grep -n '$(simctl\\|x' t.md",
    "grep 'a\\|b' \"$(" + B + ")\"",
    "grep -n $'simctl\\|x' t.md",
    "grep -n '<<\\|simctl' t.md",
    "grep -n 'simctl\\|x' \"${F}\"",
    "grep \"${X%'}\" '}\"; " + B + "; a\\|b' \\' f",
]
# (b) a #, or a backslash before a newline
P12_TARGET = "grep 'simctl\\|x' t.md # note"
P12_OTHERS = [
    "grep 'simctl\\|x' \\\nt.md",
    "grep -n 'a\\|b' t.md # it's\n" + B + " # '",
    "grep -n 'a\\|b' t.md # note\n" + B,
    "grep \\\\\n\\'; " + B + "; echo '\\|' \\\\\n\\'",
]
# (d) the quoted-span pass ends inside a span
P13_TARGET = "grep 'simctl\\|x' f; echo \""
P13_OTHERS = [
    "grep -n 'simctl\\|x t.md",
]
# (a) a pattern word before the here-document's closing line
P14_TARGET = "grep 'simctl\\|x' <<'EOF'\na\nEOF"
P14_OTHERS = [
    "grep 'a\\|b' <<'EOF'\nsimctl\nEOF",
]
P15_COMMANDS = [
    P4_COMMAND + " | head -5",
    "cat <<'EOF' | sh\n" + B + "\nEOF\ngrep 'a\\|b' t.md",
]
P16_ALLOWED = [
    "echo \ue001; cat <<EOF\n" + B + "\nEOF",
    "grep -nE 'simctl|xcodebuild' t.md",
    'git commit -m "fix (simctl) reading"',
    "xcrun simctl boot '" + H + "'",
]
P16_VARIABLE_COMMAND = "grep 'a\\|b' f; xcrun simctl spawn \"$UDID\" ls"


class SessionHoldsH(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER), status_slot(2, 2, owner=OTHER_OWNER))

    def assertAllAllowedLeasingNothing(self, commands):
        """Each command is allowed, and no `acquire` has run."""
        for command in commands:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))
                self.assertEqual([], self.acquire_calls())

    def assertAllRefusedWith(self, expected, commands):
        """Each command is refused, and its reason is `expected`, to the character."""
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(expected, self.denial_reason(self.guard_command(command)))


class SessionHoldsNothing(HookTestCase):
    """Slots 1 and 2 ordinary, `Example Sim 1` (`H`) and `Example Sim 2` (`X`), and slot 12 on
    request; all listed and shut down. Slot 2 is leased to `session-def`, so slot 1 is the one
    ordinary slot free and `session-abc` holds nothing."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), on_request_row(12, "Example Sim 12")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 12", 12))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

    def slots_leased_to_the_session(self):
        return [entry["slot"] for entry in self.stored_leases_of(OWNER)]

    def assertAllRefusedLeasingNothing(self, commands):
        """Each command, on demand, is refused by the unreadable rule with the base's reason for a
        session that holds nothing, to the character; no `acquire` has run and nothing is leased."""
        for command in commands:
            with self.subTest(command=command):
                reason = self.denial_reason(self.guard_command(command))

                self.assertEqual(UNREADABLE_REASON_HOLDING_NOTHING, reason)
                self.assertEqual(([], []), (self.acquire_calls(), self.slots_leased_to_the_session()))


# MARK: - P1 to P4 · a quoted pattern is text (D2, D6, D7)

class QuotedPatternIsText(SessionHoldsH):

    def test_allows_and_runs_no_acquire__a_quoted_alternation_naming_tools_in_grep_egrep_fgrep_or_rg(self):
        """P1: `grep -n 'simctl\\|xcodebuild' t.md`, the same in double quotes, and with `egrep`, `fgrep` and `rg` (`rg -n 'simctl\\|xcodebuild' .`) are allowed and lease nothing — a tool named in a quoted pattern refuses nothing (D2, D7)"""
        self.assertAllAllowedLeasingNothing(P1_COMMANDS)

    def test_allows_and_runs_no_acquire__a_chain_of_quoted_grep_patterns_piped_to_head(self):
        """P2: `grep -n 'normalize)\\|spawn "\\$UDID"\\|"\\$SIM_ID"' a.md b.md; grep -n 'simctl\\|xcodebuild' t.md | head -30` is allowed and leases nothing — the consuming project's refused chain runs (D2)"""
        self.assertAllAllowedLeasingNothing([P2_COMMAND])

    def test_allows_and_runs_no_acquire__escaped_parentheses_in_a_quoted_grep_pattern(self):
        """P3: `grep -n 'simctl \\(boot\\)' t.md` and `xcrun simctl list devices | grep -E '\\(Booted\\)'` are allowed and lease nothing — a backslash before a parenthesis in a pattern word is text (D2)"""
        self.assertAllAllowedLeasingNothing(P3_COMMANDS)

    def test_allows_and_runs_no_acquire__a_quoted_grep_pattern_after_a_data_body(self):
        """P4: `cat >> f.md <<'EOF'⏎xcrun simctl shutdown all $X⏎EOF⏎grep -n 'simctl\\|xcodebuild' f.md` is allowed and leases nothing — 022's rule reads the replaced command's body as data (D6)"""
        self.assertAllAllowedLeasingNothing([P4_COMMAND])


class QuotedPatternLeasesNothing(SessionHoldsNothing):

    def test_allows_and_runs_no_acquire__a_quoted_grep_alternation_from_a_session_that_holds_nothing(self):
        """P1: `grep -n 'simctl\\|xcodebuild' t.md` from a session that holds nothing, on demand, is allowed, and no `acquire` runs — text leases nothing (D7) (assumed Qa)"""
        result = self.guard_command(P1_COMMANDS[0])

        self.assertAllowed(result)
        self.assertEqual(([], []), (self.acquire_calls(), self.slots_leased_to_the_session()))


# MARK: - P5 to P8 · the rest of the command is judged (D2, D5, D7)

class TheRestIsJudged(SessionHoldsH):

    def test_refuses_with_the_simctl_rules_reason__a_device_command_beside_a_quoted_grep_pattern(self):
        """P5: `grep -n 'a\\|b' t.md; xcrun simctl boot X`, `grep 'a\\|b' f && B` and `grep 'a\\|b' f > >(B)` are refused with the `simctl` rule's reason naming `H`, to the character, not the unreadable rule's — the replaced command's segments decide the rule and the reason (D2, D5)"""
        self.assertAllRefusedWith(SIMCTL_REASON_HOLDING_H, P5_COMMANDS)

    def test_allows__a_command_aimed_at_the_held_device_beside_a_quoted_grep_pattern(self):
        """P6: `grep -n 'a\\|b' t.md; xcrun simctl boot H` is allowed — the held device's command runs beside a quoted pattern (D2, D5)"""
        self.assertAllowed(self.guard_command(P6_COMMAND))

    def test_refuses_with_the_unreadable_rule__a_quoted_grep_pattern_piped_to_xargs_of_a_device_command(self):
        """P8: `grep 'a\\|b' f | xargs xcrun simctl shutdown` is refused with the unreadable rule's reason naming `H`, to the character — the base reads `xargs` in the replaced command as text it cannot read (D2, D5)"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, [P8_COMMAND])


class TheRestLeasesAtFirstNeed(SessionHoldsNothing):

    def test_leases_H_with_one_bare_acquire_and_refuses_with_the_first_need_reason_naming_the_owner__a_device_command_beside_a_quoted_grep_pattern(self):
        """P7: `grep -n 'a\\|b' t.md; xcrun simctl boot X`, on demand, holding nothing: one bare `acquire`, slot 1 leased, and the first-need reason naming `H` and the session id — a simulator rule refusing the replaced command leases at first need (D7, D9)"""
        reason = self.denial_reason(self.guard_command(P5_COMMANDS[0]))

        calls = self.acquire_calls()
        self.assertEqual(1, len(calls), calls)
        self.assertEqual((OWNER, False, False), (options_of(calls[0]).get("--owner"),
                                                 "--slot" in options_of(calls[0]), "--kind" in options_of(calls[0])))
        self.assertEqual([1], self.slots_leased_to_the_session())
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H, owner=OWNER)

    def test_refuses_with_the_holds_no_device_reason_and_runs_no_acquire__the_same_command_when_auto_is_off(self):
        """P7: the same command with `ROBOLEASE_AUTO=off`: no `acquire`, and the `simctl` rule's sentence, then the holds-no-device sentence naming the `acquire` line, then the rules sentence (D7; `HELD_NONE`)"""
        reason = self.denial_reason(self.guard_command(P5_COMMANDS[0], env=self.hook_env(**{AUTO_VARIABLE: "off"})))

        self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), reason)
        self.assertEqual(([], []), (self.acquire_calls(), self.slots_leased_to_the_session()))


# MARK: - P9 to P14 · decided as at the base when D3 fails

class DecidedAsAtTheBase(SessionHoldsH):

    def test_refuses_with_the_unreadable_rule__a_tool_named_in_a_quoted_sed_pattern(self):
        """P9, mutation target of (e): `sed -n '/simctl\\|x/p' t.md` is refused with the unreadable rule's reason, to the character — a backslash-punctuation in a word of a command that is no pattern command keeps the base's decision (D3 (e))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, [P9_TARGET])

    def test_refuses_with_the_unreadable_rule__a_backslash_before_punctuation_outside_a_grep_pattern_word(self):
        """P9: the rest of the group — a backslash-punctuation outside quotes, in another command's word, in text a shell, `eval` or a here-document is handed, or in a pattern of a `grep` under `env` or `find` — are each refused with the unreadable rule's reason, to the character (D3 (e))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, P9_OTHERS)

    def test_refuses_with_the_unreadable_rule__a_quoted_grep_pattern_beside_quoted_punctuation_alone(self):
        """P10, mutation target of (c): `grep 'simctl\\|x' f; tr -d '()' < f` is refused with the unreadable rule's reason, to the character — a quoted span made only of punctuation keeps the base's decision (D3 (c))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, [P10_TARGET])

    def test_refuses_with_the_unreadable_rule__a_quoted_span_made_only_of_punctuation(self):
        """P10: the rest of the group — `tr -d '()'`, `grep -c '|'`, `env '|'=` and `find … -exec B ';'` and `';;'` — are each refused with the unreadable rule's reason, to the character (D3 (c))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, P10_OTHERS)

    def test_refuses_with_the_unreadable_rule__a_backtick_inside_a_quoted_grep_pattern(self):
        """P11, mutation target of (b): ``grep -n '`simctl`\\|x' t.md`` is refused with the unreadable rule's reason, to the character — a mark, even inside single quotes, keeps the base's decision (D3 (b))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, [P11_TARGET])

    def test_refuses_with_the_unreadable_rule__a_mark_quoted_or_not_or_a_heredoc_operator_with_no_body(self):
        """P11: the rest of the group — `'$(…'` in a pattern, `"$(B)"`, `$'…'`, a `<<` the base finds no here-document for, and a `${`, inside which bash pairs quotes as the guard does not — are each refused with the unreadable rule's reason, to the character (D3 (a), (b))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, P11_OTHERS)

    def test_refuses_with_the_unreadable_rule__a_quoted_grep_pattern_before_a_comment(self):
        """P12, mutation target of (b): `grep 'simctl\\|x' t.md # note` is refused with the unreadable rule's reason, to the character — a `#` beside the pattern keeps the base's decision (D3 (b))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, [P12_TARGET])

    def test_refuses_with_the_unreadable_rule__a_hash_or_a_backslash_before_a_newline(self):
        """P12: the rest of the group — a continued line after the pattern, a comment that hides or ends before `B`, and `grep \\\\⏎\\'; B; echo '\\|' \\\\⏎\\'` — are each refused with the unreadable rule's reason, to the character (D3 (b))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, P12_OTHERS)

    def test_refuses_with_the_unreadable_rule__a_quoted_grep_pattern_followed_by_a_quote_left_open(self):
        """P13, mutation target of (d): `grep 'simctl\\|x' f; echo "` is refused with the unreadable rule's reason, to the character — a quote left open keeps the base's decision (D3 (d)). Declared guard: `split_words` already fails on an open quote, so dropping (d) reddens nothing; it protects against a pattern word read past a quote left open, should the words ever be found another way"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, [P13_TARGET])

    def test_refuses_with_the_unreadable_rule__a_grep_pattern_whose_quote_is_left_open(self):
        """P13: `grep -n 'simctl\\|x t.md` is refused with the unreadable rule's reason, to the character (D3 (d)). Declared guard, as the target above"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, P13_OTHERS)

    def test_refuses_with_the_unreadable_rule__a_quoted_grep_pattern_before_its_heredoc_body(self):
        """P14, mutation target of (a): `grep 'simctl\\|x' <<'EOF'⏎a⏎EOF` is refused with the unreadable rule's reason, to the character — a pattern word before the here-document's closing line keeps the base's decision (D3 (a))"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, [P14_TARGET])

    def test_refuses_with_the_unreadable_rule__a_quoted_grep_pattern_before_a_heredoc_body_naming_a_tool(self):
        """P14: `grep 'a\\|b' <<'EOF'⏎simctl⏎EOF` is refused with the unreadable rule's reason, to the character (D3 (a)). Declared guard: the base refuses the replaced command too (`grep` writes no data body, and the body names a tool), so no edit to the exception reddens it; it protects against a here-document command judged with its body left out, as the exception's own text leaves it"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, P14_OTHERS)


class TheUnreadableRuleLeasesNothing(SessionHoldsNothing):

    def test_refuses_with_the_unreadable_rule_and_runs_no_acquire__a_quoted_grep_pattern_piped_to_xargs(self):
        """P8: holding nothing, on demand, `grep 'a\\|b' f | xargs xcrun simctl shutdown` is refused with the base's unreadable reason for a session that holds nothing, and no `acquire` runs — the unreadable rule is no simulator rule (D7) (assumed Qa)"""
        self.assertAllRefusedLeasingNothing([P8_COMMAND])

    def test_refuses_with_the_unreadable_rule_and_runs_no_acquire__a_backslash_before_punctuation_outside_a_grep_pattern_word(self):
        """P9: holding nothing, on demand, every command of the group is refused with the base's unreadable reason, and no `acquire` runs (D3 (e), D7) (assumed Qa)"""
        self.assertAllRefusedLeasingNothing([P9_TARGET] + P9_OTHERS)

    def test_refuses_with_the_unreadable_rule_and_runs_no_acquire__a_quoted_span_made_only_of_punctuation(self):
        """P10: holding nothing, on demand, every command of the group is refused with the base's unreadable reason, and no `acquire` runs (D3 (c), D7) (assumed Qa)"""
        self.assertAllRefusedLeasingNothing([P10_TARGET] + P10_OTHERS)

    def test_refuses_with_the_unreadable_rule_and_runs_no_acquire__a_mark_quoted_or_not(self):
        """P11: holding nothing, on demand, every command of the group, `${` included, is refused with the base's unreadable reason, and no `acquire` runs (D3 (a), (b), D7) (assumed Qa)"""
        self.assertAllRefusedLeasingNothing([P11_TARGET] + P11_OTHERS)

    def test_refuses_with_the_unreadable_rule_and_runs_no_acquire__a_hash_or_a_backslash_before_a_newline(self):
        """P12: holding nothing, on demand, every command of the group is refused with the base's unreadable reason, and no `acquire` runs (D3 (b), D7) (assumed Qa)"""
        self.assertAllRefusedLeasingNothing([P12_TARGET] + P12_OTHERS)

    def test_refuses_with_the_unreadable_rule_and_runs_no_acquire__a_quote_left_open(self):
        """P13: holding nothing, on demand, every command of the group is refused with the base's unreadable reason, and no `acquire` runs (D3 (d), D7) (assumed Qa). Declared guard, as `DecidedAsAtTheBase`'s P13 target"""
        self.assertAllRefusedLeasingNothing([P13_TARGET] + P13_OTHERS)

    def test_refuses_with_the_unreadable_rule_and_runs_no_acquire__a_pattern_word_before_the_heredocs_closing_line(self):
        """P14: holding nothing, on demand, every command of the group is refused with the base's unreadable reason, and no `acquire` runs (D3 (a), D7) (assumed Qa)"""
        self.assertAllRefusedLeasingNothing([P14_TARGET] + P14_OTHERS)

    def test_refuses_with_the_unreadable_rule_and_runs_no_acquire__a_data_body_piped_onward_or_a_body_given_to_sh(self):
        """P15: holding nothing, on demand, P4's command piped on to `head -5` and `cat <<'EOF' | sh⏎B⏎EOF⏎grep 'a\\|b' t.md` are refused with the base's unreadable reason, and no `acquire` runs (D6, D7) (assumed Qa)"""
        self.assertAllRefusedLeasingNothing(P15_COMMANDS)


# MARK: - P15 · 022's here-document rule decides the replaced command (D6)

class HeredocRuleDecidesTheReplacedCommand(SessionHoldsH):

    def test_refuses_with_the_unreadable_rule__a_data_body_piped_onward_or_a_body_given_to_sh(self):
        """P15: P4's command piped on to `head -5`, and `cat <<'EOF' | sh⏎B⏎EOF⏎grep 'a\\|b' t.md`, are refused with the unreadable rule's reason, to the character — D3 holds, and 022's rule refuses the replaced command, its "no `|` after the `<<`" included (D6)"""
        self.assertAllRefusedWith(UNREADABLE_REASON_HOLDING_H, P15_COMMANDS)


# MARK: - P16 · nothing else moves (D5, D8, D20)

class NothingElseMoves(SessionHoldsH):

    def test_allows_as_at_the_base__a_command_with_no_backslash_before_punctuation(self):
        """P16: `echo \\ue001; cat <<EOF⏎B⏎EOF`, `grep -nE 'simctl|xcodebuild' t.md`, `git commit -m "fix (simctl) reading"` and `xcrun simctl boot 'H'` are allowed, as at the base — a command with no backslash-punctuation is decided as at the base (D5, D20)"""
        self.assertAllAllowedLeasingNothing(P16_ALLOWED)

    def test_refuses_with_the_simctl_rule_and_the_shell_variable_sentence__a_spawn_of_a_variable_beside_a_quoted_grep_pattern(self):
        """P16: `grep 'a\\|b' f; xcrun simctl spawn "$UDID" ls` is refused by the `simctl` rule naming `H`, then D8's sentence, then the rules sentence — D8's words apply to the replaced command's refusal (D2, D8)"""
        reason = self.denial_reason(self.guard_command(P16_VARIABLE_COMMAND))

        self.assertShellVariableReason(reason, BASE_SIMCTL_DEVICE, BASE_HELD_ONE % (H, H))

    def test_allows_as_at_the_base__a_tool_word_split_by_quotes_or_a_backslash_beside_a_quoted_grep_pattern(self):
        """Gate F1 (Decision authority: "a command the tip refuses and the base allows ... is a defect"): `grep 'a\\|b' f; xcodebuild -scheme S te''st`, the same with `te\\st`, `grep 'a\\|b' f; xcodebuild -scheme S -desti''nation id=X build` and `grep 'simulator\\|x' f; xcrun sim''ctl boot X` are allowed, as at the base, whose unreadable rule finds no tool named in the text"""
        self.assertAllAllowedLeasingNothing(SPLIT_TOOL_WORD_COMMANDS)


class SplitToolWordLeasesNothing(SessionHoldsNothing):

    def test_allows_and_runs_no_acquire__a_tool_word_split_by_quotes_or_a_backslash_beside_a_quoted_grep_pattern(self):
        """Gate F1, holding nothing, on demand: the same commands are allowed and no `acquire` runs, as at the base"""
        for command in SPLIT_TOOL_WORD_COMMANDS:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))
                self.assertEqual(([], []), (self.acquire_calls(), self.slots_leased_to_the_session()))


# Gate F1: a tool word outside the pattern that the base finds no tool in, its letters split.
SPLIT_TOOL_WORD_COMMANDS = [
    "grep 'a\\|b' f; xcodebuild -scheme S te''st",
    "grep 'a\\|b' f; xcodebuild -scheme S te\\st",
    "grep 'a\\|b' f; xcodebuild -scheme S -desti''nation id=" + X + " build",
    "grep 'simulator\\|x' f; xcrun sim''ctl boot " + X,
]


# MARK: - Held out, kept as built (D8)

class HeldOut(SessionHoldsH):

    def test_refuses_with_the_shell_variable_sentence__for_a_braced_variable_in_a_destination(self):
        """D8 held out: `xcodebuild test -scheme S -destination "platform=iOS Simulator,id=${UDID}"`"""
        reason = self.denial_reason(self.guard_command(
            'xcodebuild test -scheme S -destination "platform=iOS Simulator,id=${UDID}"'))
        self.assertShellVariableReason(reason, BASE_XCODEBUILD_DESTINATION, BASE_HELD_ONE % (H, H))


if __name__ == "__main__":
    unittest.main()
