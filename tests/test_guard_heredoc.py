"""The guard on a here-document (rows 1 to 24 of the here-document rules): a body that `cat` or
`tee` only writes to a file or the terminal is data, and what it names is not judged; the command
around it is judged as any command; a body that anything could run stays refused as text the guard
cannot read.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's device `H` leased to this session, slot 2's `X` to another."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER, HookTestCase, device_id, status_slot

H = device_id(1)
X = device_id(2)
B = "xcrun simctl shutdown all"

# The base's refusal sentences, as `robolease_guard.py` words them.
SIMCTL_RULE = "an `xcrun simctl` command must name a device this session holds"
UNREADABLE_RULE = "the command runs text the guard cannot read"
ADMIN_RULE = "`robolease-admin` is the maintainer's command."
KILL_RULE = "killing a simulator process stops the devices of every session on this machine."


class SessionHoldsH(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER), status_slot(2, 2, owner=OTHER_OWNER))

    def assertAllAllowed(self, commands):
        for command in commands:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def assertAllRefusedBy(self, rule, commands):
        """Each command is refused, and its reason carries `rule` and no other rule named here."""
        others = [text for text in (SIMCTL_RULE, UNREADABLE_RULE, ADMIN_RULE, KILL_RULE) if text != rule]
        for command in commands:
            with self.subTest(command=command):
                reason = self.denial_reason(self.guard_command(command))
                self.assertEqual((True, []), (rule in reason, [text for text in others if text in reason]), reason)


# MARK: - A data body runs (D2, D3)

class DataBodyRuns(SessionHoldsH):

    def test_allows_cat_writing_a_body__to_a_file(self):
        """`cat >> notes.md <<'EOF'⏎B⏎EOF`, with `>`, with `<<"EOF"` and with `<< 'EOF'` run (row 1; H1)"""
        self.assertAllAllowed(["cat >> notes.md <<'EOF'\n%s\nEOF" % B, "cat > notes.md <<'EOF'\n%s\nEOF" % B,
                               'cat >> notes.md <<"EOF"\n%s\nEOF' % B, "cat >> notes.md << 'EOF'\n%s\nEOF" % B])

    def test_allows_tee_writing_a_body(self):
        """`tee notes.md <<'EOF'⏎B⏎EOF` and `tee -a notes.md <<'EOF'⏎B⏎EOF` run (row 2; H2)"""
        self.assertAllAllowed(["tee notes.md <<'EOF'\n%s\nEOF" % B, "tee -a notes.md <<'EOF'\n%s\nEOF" % B])

    def test_allows_a_body_between_other_commands(self):
        """`cd docs; cat >> notes.md <<'EOF'⏎B⏎EOF⏎cd ..; git log -1 >/dev/null 2>&1` runs (row 3)"""
        self.assertAllAllowed(["cd docs; cat >> notes.md <<'EOF'\n%s\nEOF\ncd ..; git log -1 >/dev/null 2>&1" % B])

    def test_allows_a_body_between_other_commands__from_a_session_that_holds_no_device(self):
        """the same command runs for a session that holds no device: the body names nothing the guard judges (row 3)"""
        self.given_status_answer(status_slot(2, 2, owner=OTHER_OWNER))
        self.assertAllAllowed(["cd docs; cat >> notes.md <<'EOF'\n%s\nEOF\ncd ..; git log -1 >/dev/null 2>&1" % B])

    def test_allows_cat_writing_a_body__to_the_terminal(self):
        """`cat <<'EOF'⏎B⏎EOF` runs: output to the terminal (row 4)"""
        self.assertAllAllowed(["cat <<'EOF'\n%s\nEOF" % B])

    def test_allows_a_bare_delimiter__when_the_body_holds_no_dollar_backtick_or_backslash(self):
        """`cat > notes.md <<EOF⏎B⏎EOF` runs: the shell expands nothing in that body (row 5; H5)"""
        self.assertAllAllowed(["cat > notes.md <<EOF\n%s\nEOF" % B])

    def test_allows_a_quoted_delimiter__whatever_the_body_holds(self):
        """under `<<'EOF'`, a body of `$(B)`, of B in backticks and of `B \\` runs: the shell expands nothing in it (D2 (e) binds only a bare delimiter)"""
        self.assertAllAllowed(["cat > notes.md <<'EOF'\n$(%s)\nEOF" % B, "cat > notes.md <<'EOF'\n`%s`\nEOF" % B,
                               "cat > notes.md <<'EOF'\n%s \\\nEOF" % B])

    def test_allows_a_quoted_path__before_the_operator(self):
        """`cat > 'my notes.md' <<'EOF'⏎B⏎EOF` and the same with `"my notes.md"` run: the `<<` is outside the quotes (D2 (b))"""
        self.assertAllAllowed(["cat > 'my notes.md' <<'EOF'\n%s\nEOF" % B, "cat > \"my notes.md\" <<'EOF'\n%s\nEOF" % B])

    def test_allows_a_held_device_command__after_the_body(self):
        """`cat > notes.md <<'EOF'⏎B⏎EOF⏎xcrun simctl boot H` runs: the rest holds a command the base allows (row 6; D3)"""
        self.assertAllAllowed(["cat > notes.md <<'EOF'\n%s\nEOF\nxcrun simctl boot %s" % (B, H)])

    def test_allows_a_pipe__before_the_operator(self):
        """`ls | wc -l; cat > notes.md <<'EOF'⏎B⏎EOF` runs (row 7; D2 (g))"""
        self.assertAllAllowed(["ls | wc -l; cat > notes.md <<'EOF'\n%s\nEOF" % B])

    def test_allows_a_body_that_names_no_judged_tool__as_at_the_base(self):
        """`cat > notes.md <<'EOF'⏎hello⏎EOF` and `bash <<'EOF'⏎ls⏎EOF` run (row 8; H8). Declared guard: neither names a judged tool, so the guard's quick exit allows both before the here-document is read and no one compiling edit of the change reddens it; it protects against a here-document rule that refuses what the base allows"""
        self.assertAllAllowed(["cat > notes.md <<'EOF'\nhello\nEOF", "bash <<'EOF'\nls\nEOF"])

    def test_allows_a_line_that_is_the_delimiter_with_a_space_a_tab_or_a_carriage_return(self):
        """a line `EOF `, a line `⇥EOF` and a line `EOF␍` do not close the body in either shell, so `B` after them is body (row 16; D2 (d))"""
        self.assertAllAllowed(["cat > notes.md <<'EOF'\nEOF \n%s\nEOF" % B, "cat > notes.md <<'EOF'\n\tEOF\n%s\nEOF" % B,
                               "cat > notes.md <<'EOF'\nEOF\r\n%s\nEOF" % B])

    def test_allows_a_body_naming_every_judged_tool(self):
        """a body of `devicectl device uninstall`, `robolease-admin reap`, `killall Simulator` and `xcodebuild test` runs (row 23; D3)"""
        self.assertAllAllowed(["cat > notes.md <<'EOF'\nxcrun devicectl device uninstall app\nrobolease-admin reap\n"
                               "killall Simulator\nxcodebuild test\nEOF"])

    def test_allows_a_here_document_operator__inside_the_body(self):
        """`cat > notes.md <<'EOF'⏎a here-document is written <<'X'⏎B⏎EOF` runs: a `<<` in the body is body (row 24; D2 (a))"""
        self.assertAllAllowed(["cat > notes.md <<'EOF'\na here-document is written <<'X'\n%s\nEOF" % B])


# MARK: - A body that can run stays refused (D2)

class RunnableBodyRefused(SessionHoldsH):

    def test_refuses_a_body_piped_to_a_shell(self):
        """`cat <<EOF | sh`, `cat <<'EOF' | sh` and `tee notes.md <<'EOF' | sh`, each with body B, are refused (row 9; H3)"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat <<EOF | sh\n%s\nEOF" % B, "cat <<'EOF' | sh\n%s\nEOF" % B,
                                                  "tee notes.md <<'EOF' | sh\n%s\nEOF" % B])

    def test_refuses_a_pipe__after_the_operator(self):
        """`( cat <<'EOF'⏎B⏎EOF⏎) | sh`, `{ cat <<'EOF'⏎B⏎EOF⏎} | sh` and `cat > notes.md <<'EOF'⏎B⏎EOF⏎ls | wc -l` are refused (row 10; D2 (g))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["( cat <<'EOF'\n%s\nEOF\n) | sh" % B, "{ cat <<'EOF'\n%s\nEOF\n} | sh" % B,
                                                  "cat > notes.md <<'EOF'\n%s\nEOF\nls | wc -l" % B])

    def test_refuses_a_body_given_to_anything_but_cat_or_tee_spelled_so(self):
        """`bash`, `sh`, `zsh`, `python3 -`, `sudo tee`, `/bin/cat`, `./cat` and `LC_ALL=C cat` with body B are refused (row 11; H4; D2 (f))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, [
            "bash <<'EOF'\n%s\nEOF" % B, "sh <<'EOF'\n%s\nEOF" % B, "zsh <<'EOF'\n%s\nEOF" % B,
            "python3 - <<'EOF'\n%s\nEOF" % B, "sudo tee notes.md <<'EOF'\n%s\nEOF" % B,
            "/bin/cat > notes.md <<'EOF'\n%s\nEOF" % B, "./cat <<'EOF'\n%s\nEOF" % B, "LC_ALL=C cat <<'EOF'\n%s\nEOF" % B])

    def test_refuses_a_bare_delimiter__when_the_body_holds_a_dollar_a_backtick_or_a_backslash(self):
        """under `<<EOF`, a body of `$(xcrun simctl shutdown all)`, of the same in backticks, of `$HOME` then B, and of `EO\\⏎F` before B are refused (row 12; H5; D2 (e))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, [
            "cat > f <<EOF\n$(%s)\nEOF" % B, "cat > f <<EOF\n`%s`\nEOF" % B, "cat > f <<EOF\n$HOME\n%s\nEOF" % B,
            "cat > f <<EOF\nnotes\nEO\\\nF\n%s\nEOF" % B])

    def test_refuses_what_has_no_one_closed_body(self):
        """a body with no closing line, `cat <<< 'B'`, two operators on one command, two here-documents, and `<<-` are refused (row 14; H7; D2 (a), (d))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, [
            "cat > f <<'EOF'\n%s" % B, "cat <<< '%s'" % B, "cat <<'A' <<'B'\none\nA\n%s\nB" % B,
            "cat > f <<'A'\n%s\nA\ncat > g <<'A'\n%s\nA" % (B, B), "cat > f <<-'EOF'\n%s\nEOF" % B])

    def test_refuses_a_here_document_mark_that_is_no_operator(self):
        """`cat "<<'EOF'" > f⏎B⏎EOF` and `cat x # <<'EOF'⏎B⏎EOF` are refused: a quoted `<<` and one after `#` are no operator, so both shells run `B` (row 17; D2 (b))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat \"<<'EOF'\" > f\n%s\nEOF" % B, "cat x # <<'EOF'\n%s\nEOF" % B])

    def test_refuses_a_here_document_mark_inside_arithmetic_or_a_parameter_expansion(self):
        """`(( 1 &&⏎cat <<EOF ))⏎B⏎EOF` and `cat ${x:-<<EOF }⏎B⏎EOF` are refused: inside `((…))` and `${…}` a `<<` is no operator, so both shells run `B` (D2 (b), "where the guard cannot tell, it is not one")"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["(( 1 &&\ncat <<EOF ))\n%s\nEOF" % B, "cat ${x:-<<EOF }\n%s\nEOF" % B])

    def test_refuses_a_here_document_mark_inside_an_old_style_arithmetic_expansion(self):
        """`cat $[1<<EOF ]⏎B⏎EOF`, `tee $[1<<EOF ]⏎B⏎EOF` and `cat $[⏎cat <<EOF ]⏎B⏎EOF` are refused: inside `$[…]` a `<<` is a shift, so both shells run `B` (D2 (b), "where the guard cannot tell, it is not one")"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat $[1<<EOF ]\n%s\nEOF" % B, "tee $[1<<EOF ]\n%s\nEOF" % B,
                                                  "cat $[\ncat <<EOF ]\n%s\nEOF" % B])

    def test_refuses_an_operator_before_the_command_word(self):
        """`ls; <<'EOF' cat > f⏎B⏎EOF` is refused: the operator's command has no word before the `<<` (D2 (f))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["ls; <<'EOF' cat > f\n%s\nEOF" % B])

    def test_refuses_a_process_substitution__after_the_body(self):
        """`cat > f <<'EOF'⏎B⏎EOF⏎diff <(ls) <(ls)` is refused as at the base: the rest holds `<(` (D2 (g))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat > f <<'EOF'\n%s\nEOF\ndiff <(ls) <(ls)" % B])

    def test_refuses_a_quoted_mark_in_the_delimiters_form__or_a_line_that_ends_inside_quotes(self):
        """`cat "<<'EOF' " > f⏎B⏎EOF` and `cat <<'EOF' "x⏎";B;"⏎EOF⏎y"` are refused: the first `<<` is quoted, and in the second the shell runs `B` on the operator's line, which a quote carries on (D2 (b))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat \"<<'EOF' \" > f\n%s\nEOF" % B,
                                                  "cat <<'EOF' \"x\n\";%s;\"\nEOF\ny\"" % B])

    def test_refuses_an_escaped_quote_before_a_quoted_mark(self):
        """`cat "\\"<<'EOF' \\"" > f⏎B⏎EOF` is refused: `\\"` does not close the quote, so the `<<` is an argument and both shells run `B` (D2 (b))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat \"\\\"<<'EOF' \\\"\" > f\n%s\nEOF" % B])

    def test_refuses_an_operator_line_ending_in_a_backslash(self):
        """`cat <<'EOF' \\⏎> f⏎B⏎EOF` is refused (row 18; D2 (c)). Declared guard: its rest ends in a backslash, so D2 (g) refuses it too and no one compiling edit reddens it; it protects against an operator line ending in a backslash being read as one, should the rest's check be loosened"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat <<'EOF' \\\n> f\n%s\nEOF" % B])

    def test_refuses_an_operator_line_ending_in_a_backslash__before_a_command(self):
        """`cat <<'EOF' \\⏎; B⏎EOF⏎ls` is refused: the shell joins `; B` to the operator's line and runs it (D2 (c))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat <<'EOF' \\\n; %s\nEOF\nls" % B])

    def test_refuses_a_delimiter_whose_first_letters_close_a_line(self):
        """`cat > f <<E'O'F⏎B⏎E⏎EOF` is refused: its delimiter is `EOF`, not `E` (D2 (c))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat > f <<E'O'F\n%s\nE\nEOF" % B])

    def test_refuses_a_rest_the_guard_cannot_read(self):
        """`eval "$(cat <<'EOF'⏎B⏎EOF⏎)"` and `echo "$(date)"; cat > f <<'EOF'⏎B⏎EOF` are refused (row 19; D2 (g)). Declared guard: the `(` of `$(` refuses both under D2 (b) too, so no one compiling edit reddens it; it protects against a command substitution before the operator being judged as data, should either check be loosened"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["eval \"$(cat <<'EOF'\n%s\nEOF\n)\"" % B,
                                                  "echo \"$(date)\"; cat > f <<'EOF'\n%s\nEOF" % B])

    def test_refuses_a_rest_with_backticks(self):
        """``echo `date`; cat > f <<'EOF'⏎B⏎EOF`` is refused as at the base: the rest holds text the guard cannot read (D2 (g))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["echo `date`; cat > f <<'EOF'\n%s\nEOF" % B])

    def test_refuses_a_process_substitution(self):
        """`cat > >(sh) <<'EOF'⏎B⏎EOF` and `tee >(sh) <<'EOF'⏎B⏎EOF` are refused (row 20; D2 (b), (g)). Declared guard: the `(` before the operator's line ends and the `>(` in the rest each refuse both, so no one compiling edit reddens it; it protects against a process substitution reading the body, should either check be loosened"""
        self.assertAllRefusedBy(UNREADABLE_RULE, ["cat > >(sh) <<'EOF'\n%s\nEOF" % B, "tee >(sh) <<'EOF'\n%s\nEOF" % B])

    def test_refuses_a_delimiter_outside_its_form(self):
        """`<<\\EOF`, `<<E'O'F`, `<<'E OF'` and `<<$X` are refused (row 21; D2 (c))"""
        self.assertAllRefusedBy(UNREADABLE_RULE, [
            "cat > f <<\\EOF\n%s\nEOF" % B, "cat > f <<E'O'F\n%s\nEOF" % B, "cat > f <<'E OF'\n%s\nE OF" % B,
            "cat > f <<$X\n%s\n$X" % B])


# MARK: - The rest is judged as any command (D3)

class RestJudged(SessionHoldsH):

    def test_refuses_a_simctl_command_in_the_rest__by_the_simctl_rule(self):
        """`xcrun simctl shutdown all` after the closing line, `; xcrun simctl boot X` on the operator's line, and `xcrun simctl boot X` after a body of B are refused by the `simctl` rule, not the unreadable rule (row 13; H6)"""
        self.assertAllRefusedBy(SIMCTL_RULE, [
            "cat > f <<'EOF'\nnotes\nEOF\n%s" % B, "cat > f <<'EOF'; xcrun simctl boot %s\nnotes\nEOF" % X,
            "cat > f <<'EOF'\n%s\nEOF\nxcrun simctl boot %s" % (B, X)])

    def test_refuses_the_lines_after_the_first_closing_line__by_the_simctl_rule(self):
        """`cat <<'EOF'⏎notes⏎EOF⏎B⏎EOF` is refused by the `simctl` rule: the lines after the first closing line are commands (row 15; H9)"""
        self.assertAllRefusedBy(SIMCTL_RULE, ["cat <<'EOF'\nnotes\nEOF\n%s\nEOF" % B])

    def test_refuses_robolease_admin_in_the_rest__by_its_rule(self):
        """`robolease-admin reap` after a body of B is refused by the `robolease-admin` rule (row 22; D3)"""
        self.assertAllRefusedBy(ADMIN_RULE, ["cat > f <<'EOF'\n%s\nEOF\nrobolease-admin reap" % B])

    def test_refuses_killall_in_the_rest__by_its_rule(self):
        """`killall Simulator` after a body of B is refused by the kill rule (row 22; D3)"""
        self.assertAllRefusedBy(KILL_RULE, ["cat > f <<'EOF'\n%s\nEOF\nkillall Simulator" % B])


if __name__ == "__main__":
    unittest.main()
