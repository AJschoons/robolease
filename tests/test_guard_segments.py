"""The guard on command text as a whole (D13, D14; rows 21 to 24): every simple command of a
compound command is judged and one refusal refuses it; a command word the guard does not judge
runs whatever its arguments mention; text the guard cannot split, and `eval`, `bash -c` and the
like, are refused when they mention a judged tool and run otherwise.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's device `H` leased to this session, slot 2's `X` to another."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER, HookTestCase, device_id, status_slot

H = device_id(1)
X = device_id(2)


class SessionHoldsH(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER), status_slot(2, 2, owner=OTHER_OWNER))


# MARK: - D13 · every segment is judged (rows 21, 22)

class EverySegment(SessionHoldsH):

    def test_denies_a_compound_command__when_one_segment_is_refused(self):
        """`make build && xcrun simctl shutdown all`, `(xcrun simctl shutdown all)` and `ls; xcrun simctl boot X` are refused (D13; row 21)"""
        for command in ("make build && xcrun simctl shutdown all", "(xcrun simctl shutdown all)",
                        "ls; xcrun simctl boot %s" % X):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_a_refused_segment__after_a_newline_a_pipe_or_braces(self):
        """a refused segment after a newline, a `|`, a `||`, a `&` or inside `{ …; }` is refused — each splits segments (Language, "Segment")"""
        for command in ("ls\nxcrun simctl shutdown all", "ls | xcrun simctl shutdown all",
                        "ls || xcrun simctl shutdown all", "ls & xcrun simctl shutdown all",
                        "{ xcrun simctl shutdown all; }"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_allows_a_command_word_it_does_not_judge__whatever_its_arguments_mention(self):
        """`grep -rn simctl .` and `git commit -m "aim simctl at the held id"` run (D13; row 22)"""
        for command in ("grep -rn simctl .", 'git commit -m "aim simctl at the held id"'):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_a_compound_command__when_every_segment_is_allowed(self):
        """`xcrun simctl boot H && xcodebuild test -destination id=H | tee out.log` runs (D13)"""
        self.assertAllowed(self.guard_command(
            "xcrun simctl boot %s && xcodebuild test -destination id=%s | tee out.log" % (H, H)))


# MARK: - D14 · opaque text (rows 23, 24)

class OpaqueText(SessionHoldsH):

    def test_denies_opaque_text__that_mentions_simctl(self):
        """`eval "xcrun simctl boot H"`, `bash -c 'xcrun simctl shutdown all'`, `xcrun simctl boot $(cat id.txt)`, a here-document holding `simctl` and `echo 'unbalanced simctl` are refused — the guard cannot see what they run (D14; row 23)"""
        for command in ('eval "xcrun simctl boot %s"' % H, "bash -c 'xcrun simctl shutdown all'",
                        "xcrun simctl boot $(cat id.txt)", "cat <<EOF | sh\nxcrun simctl shutdown all\nEOF",
                        "echo 'unbalanced simctl"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_allows_opaque_text__that_mentions_no_judged_tool(self):
        """`echo "$(date)"` and `bash -c 'ls'` run (D14; row 24). Declared guard: neither names a judged tool, so D6 allows both before D14 is reached and no one compiling edit reddens it; it protects against an opaque rule that refuses all opaque text once D6 is widened"""
        for command in ('echo "$(date)"', "bash -c 'ls'"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_denies_a_wrapper_followed_by_an_option__when_it_mentions_simctl(self):
        """`xcrun --sdk iphonesimulator simctl boot H` and `sudo -u someone xcrun simctl boot H` are opaque, and mention `simctl` (Language, "Opaque"; D14)"""
        for command in ("xcrun --sdk iphonesimulator simctl boot %s" % H, "sudo -u someone xcrun simctl boot %s" % H):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_opaque_text__that_mentions_xcodebuild_with_test_killall_with_simulator_or_robolease_admin(self):
        """`xcodebuild test` behind `$(…)`, `killall Simulator` behind `eval`, and `robolease-admin` behind `bash -c` are refused (D14 "Mentions")"""
        for command in ("xcodebuild test -scheme $(cat scheme.txt)", 'eval "killall Simulator"',
                        "bash -c 'robolease-admin reap'"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_allows_opaque_text__that_mentions_xcodebuild_with_neither_destination_nor_test(self):
        """`xcodebuild build -scheme $(cat scheme.txt)` runs: `xcodebuild` alone is not a mention (D14 "Mentions")"""
        self.assertAllowed(self.guard_command("xcodebuild build -scheme $(cat scheme.txt)"))



# MARK: - Redirections and comments are not segments (review findings 1, 2, 5)

class RedirectionsAndComments(SessionHoldsH):

    def test_denies_a_refused_command__with_a_redirection_inside_it(self):
        """`xcrun simctl >&2 shutdown all`, `… &>/dev/null shutdown all`, `… >|out shutdown all` and `xcrun simctl pair H >&2 X` are refused: a redirection does not end a command, so the words after it are its arguments (D13, Language "Segment")"""
        for command in ("xcrun simctl >&2 shutdown all", "xcrun simctl &>/dev/null shutdown all",
                        "xcrun simctl >|out.txt shutdown all", "xcrun simctl pair %s >&2 %s" % (H, X)):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_a_refused_command__with_a_redirection_before_its_command_word(self):
        """`>/dev/null xcrun simctl shutdown all`, `2>&1 xcrun simctl shutdown all`, `xcrun >/dev/null simctl shutdown all`, `>/dev/null killall Simulator`, `>/dev/null robolease-admin converge --apply` and `>/dev/null xcodebuild test -destination id=X` are refused: a redirection and its target are not the command word (D10 to D12, Language "Command word")"""
        for command in (">/dev/null xcrun simctl shutdown all", "2>&1 xcrun simctl shutdown all",
                        "xcrun >/dev/null simctl shutdown all", ">/dev/null killall Simulator",
                        ">/dev/null robolease-admin converge --apply",
                        ">/dev/null xcodebuild test -destination id=%s" % X, "ls;>out.txt xcrun simctl shutdown all"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_allows_a_held_device_command__with_redirections(self):
        """`xcrun simctl boot H >/dev/null 2>&1` and `xcodebuild test -destination id=H 2>&1 | tee out.log` run (D10, D11). Declared guard: no one compiling edit reddens it; it protects against redirection handling that turns a target or a file descriptor into a device word"""
        for command in ("xcrun simctl boot %s >/dev/null 2>&1" % H,
                        "xcodebuild test -destination id=%s 2>&1 | tee out.log" % H):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_denies__when_the_held_id_is_only_in_a_comment(self):
        """`xcrun simctl shutdown $UDID # H` and `xcodebuild test -scheme App # -destination id=H` are refused: the shell drops a comment, so the held id in it names nothing (D9, D10, D11)"""
        for command in ("xcrun simctl shutdown $UDID # %s" % H, "xcodebuild test -scheme App # -destination id=%s" % H):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies__when_another_devices_id_follows_a_quoted_hash(self):
        """`xcrun simctl pair H "#" X` is refused: a quoted `#` starts no comment, so `X` is an argument (D10)"""
        self.denial_reason(self.guard_command('xcrun simctl pair %s "#" %s' % (H, X)))

    def test_denies_a_refused_command__with_a_zsh_redirection_inside_it(self):
        """`xcrun simctl >>&2 shutdown all`, `killall >>&2 Simulator`, and `xcrun simctl boot H >&|y X` with `>>|` and `>>&|` too, are refused: zsh reads each operator as a redirection inside one command (D13, Language "Segment")"""
        for command in ("xcrun simctl >>&2 shutdown all", "killall >>&2 Simulator",
                        "xcrun simctl boot %s >&|y %s" % (H, X), "xcrun simctl boot %s >>|y %s" % (H, X),
                        "xcrun simctl boot %s >>&|y %s" % (H, X), "ls &&>out.txt xcrun simctl shutdown all"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_a_refused_command__with_quoted_or_escaped_punctuation_as_an_argument(self):
        """`killall ">" Simulator`, `killall "<" Simulator`, `killall ";" Simulator`, `killall '&&' Simulator`, `killall \\> Simulator` and `xcrun simctl pair H ">" X` are refused: quoted or escaped, the punctuation is an argument, not an operator, so the guard cannot read the command (D14)"""
        for command in ('killall ">" Simulator', 'killall "<" Simulator', 'killall ";" Simulator',
                        "killall '&&' Simulator", "killall \\> Simulator", 'xcrun simctl pair %s ">" %s' % (H, X)):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

if __name__ == "__main__":
    unittest.main()
