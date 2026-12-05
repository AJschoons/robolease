"""The word test, and text the guard cannot read (robolease-011 D14, D15, D21, D22, D24; U2's
paragraph after the G table; G15-G18). Parity with the simulator rules, both ways (D21): an Android
text is refused if and only if the base refuses its simulator twin. A segment's command is an Android
tool when its command word, found by the base's reading (D22), has a last path part that,
lower-cased, is exactly `adb`, `emulator` or `avdmanager`. The base's reading skips words starting
`NAME=` and the wrappers `xcrun`, `env`, `command`, `exec`, `time`, `nohup` and `sudo`, and nothing
else: `X+=1`, `X[0]=1`, `/tmp/a=b/adb`, `timeout`, `nice`, `ksh` and the keywords `if`, `then`,
`else`, `elif`, `while`, `until`, `do` and `!` are command words. Nothing else makes a segment
judged: the letters inside a longer word (`roadblock`, `emulator-check`, `emulator.log`), or the
tool's name as an argument of another command (`echo emulator-5600`, `which adb`).

Unread text (D24): a text holding `$(`, a backquote, `<<`, `$'`, `$"` or quoted punctuation the guard
cannot read, once a data here-document's body is set aside, is refused whole when it holds an Android
word; otherwise a segment is refused when it is unread (`eval`, `bash`, `sh`, `zsh` or `xargs` as its
command word, or a wrapper followed by a word starting `-`) and itself holds an Android word. No other
segment's words count, and no variable is followed.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers every verb with
the G table's `status --json` (`g_table_slots`), slot 11 leased to this session or to a third."""
import unittest

from tests.lease_harness import THIRD_OWNER, HookTestCase, g_table_slots

# Each names `adb` or `emulator` only inside another word or as another command's argument.
NOT_AN_ANDROID_COMMAND = ("cat roadblock.txt", "echo emulator-5600", "grep -n adb build.log",
                          "which adb emulator avdmanager", "adbtool devices", "/opt/sdk/emulator/emulator-check accel",
                          "tail -n 20 emulator.log", "ls /opt/sdk/platform-tools/adb")
# Each is a bare `adb devices` or an emulator start, reached by path, letter case, an assignment or a wrapper.
AN_ANDROID_COMMAND = ("/opt/sdk/platform-tools/adb devices", "ADB devices", "Emulator -avd Example_AVD_1",
                      "/opt/sdk/emulator/emulator -avd Example_AVD_1", "BUILD_FLAVOR=debug adb devices",
                      "env adb devices", "command adb devices", "exec emulator -avd Example_AVD_1", "time adb devices",
                      "nohup emulator -avd Example_AVD_1", "sudo avdmanager delete avd -n Example_AVD_1",
                      "xcrun adb devices")
# Text the guard cannot read, or runs as text, naming `adb` or `emulator` as a command.
OPAQUE_ANDROID = ("sh -c 'adb -P 5701 -s emulator-5600 shell getprop'", "bash -c 'emulator -list-avds'",
                  "xargs adb shell < commands.txt", "eval 'adb devices'", "env -i adb devices",
                  "echo $(adb devices)", "echo `emulator -list-avds`")
# The same forms, naming `adb` only inside another word.
OPAQUE_NOT_ANDROID = ("sh -c 'cat roadblock.txt'", "xargs echo < roadblock.txt", "echo $(cat roadblock.txt)")
# Readable text naming `adb` only as an argument, holding quoted punctuation inside a longer word.
OPAQUE_ARGUMENT_ONLY = ("echo 'one; adb two'",)
# Text the guard cannot read, holding a word that starts with an Android tool's name only as an
# argument: refused whole.
UNREADABLE_NAMING_ANDROID = (
    "git commit -m \"$(cat <<'EOF'\nFix the emulator lease\nEOF\n)\"",
    "echo $(date) adb", "echo `date` avdmanager", "sh -c 'echo adb ready'", "grep -n \"$(cat words.txt)\" adb.md",
    "printf 'x|emulator' > $(cat f)", "bash -lc 'echo adb'",
    "echo $(date) medieval adb", "sh -c 'x\\|adb' f", "find . -exec X=1 adb shell ls ';'",
    "cat $(git ls-files) | grep -c adb", "git log --format=%s $(git rev-parse HEAD~5)..HEAD | grep -c emulator",
    "grep -c emulator $(git ls-files)", "grep -Ec 'adb|emulator' $(git ls-files)",
    "grep -rc 'adb|emulator' $(git ls-files adapters)", "head -c 100 emulator $(echo x)",
    "echo $(date); env 'adb devices' t", "echo $(date); env -i grep -e adb f", "echo $(date); time -p grep -n adb f",
    "eval echo adb", "cat <<< 'adb notes'", "echo $'adb'", "bash script.sh -c adb", "bash script.sh adb",
    "sh -c 'echo hi' adb")
# A segment that is unread and itself holds an Android word, an assignment's value included:
# refused, as the base refuses each twin for `simctl` (D24; rows 74, 79).
UNREAD_SEGMENT_HOLDING_AN_ANDROID_WORD = (
    "X=adb bash -c '$X -P 5702 -s emulator-5602 shell getprop'", "X=adb sh -c '$X -P 5702 -s emulator-5602 shell getprop'",
    "X=emulator bash -c '$X -avd Example_AVD_2'", "X=avdmanager zsh -c '$X delete avd -n Example_AVD_2'",
    "X=adb env -S '${X} -P 5702 -s emulator-5602 shell getprop'", "X=adb eval '$X -P 5702 -s emulator-5602 shell getprop'",
    "env X=adb bash -c '$X -P 5702 -s emulator-5602 shell getprop'",
    "X=adb xargs sh -c '$X -P 5702 -s emulator-5602 shell getprop'", "X=adb bash script.sh",
    # `xargs` is unread as a command word, so its arguments are not read either.
    "git ls-files | xargs grep -nE 'emulator|adb'", "find . -name '*.md' | xargs grep -l 'adb|emulator'",
    "git ls-files | xargs grep -n 'x; adb'", "xargs -n 1 echo adb", "xargs grep adb f \\\nxcrun sim\\ctl shutdown all",
    # A wrapper followed by an option is unread: its own Android word refuses it (D24 names both).
    "env -i grep -E 'x|adb' f", "sudo -u nobody grep adb f")
# An Android word in one segment and an unread segment that holds none: allowed, as the base allows
# each twin; no other segment's words count and no variable is followed (D24; G17; G18; rows 74, 78).
UNREAD_SEGMENT_HOLDING_NO_ANDROID_WORD = (
    "adb -P 5701 -s emulator-5600 shell getprop && bash scripts/check.sh",
    "adb -P 5701 -s emulator-5600 shell getprop && nice -n 5 make",
    "adb -P 5701 -s emulator-5600 shell ls && bash x.sh",
    "X=adb; eval '$X -P 5702 -s emulator-5602 shell getprop'",
    "export X=adb; bash -c '$X -P 5702 -s emulator-5602 shell getprop'",
    "grep -c adb f; " + "nice -n5 " * 38 + "bash x.sh",
    "X=adb; env - bash -c '$X -P 5702 -s emulator-5602 shell getprop'")
# A script written by a data here-document, then run by a shell in another segment: the body is set
# aside as data and the shell's segment holds no Android word (D24; G18; row 75).
DATA_HEREDOC_THEN_A_SHELL = (
    "cat > x.sh <<'EOF'\nadb -P 5702 -s emulator-5602 shell getprop\nEOF\nbash x.sh",
    "cat > x.sh <<EOF\nadb -P 5702 -s emulator-5602 shell getprop\nEOF\nsh x.sh",
    "tee x.sh <<'EOF'\nemulator -avd Example_AVD_2\nEOF\nbash x.sh",
    "tee x.sh <<'EOF' >/dev/null\nadb -P 5702 -s emulator-5602 shell getprop\nEOF\nzsh x.sh")
# The Android tool after a command word the base neither looks through nor reads as unread: a
# keyword, `timeout`, `nice`, `ksh` (D22; G18; rows 67, 72, 78, 79).
AFTER_A_KEYWORD_TIMEOUT_NICE_OR_KSH = (
    "timeout 5 adb -P 5702 -s emulator-5602 shell getprop",
    "timeout --sig KILL -k 1 5 adb -P 5702 -s emulator-5602 shell getprop",
    "timeout --kill 1 -s KILL 5 emulator -avd Example_AVD_2",
    "timeout --kill 1 -s KILL 5 adb -P 5701 -s emulator-5600 kill-server",
    "timeout --sig KILL -k 1 5 bash -c 'adb -P 5702 -s emulator-5602 shell getprop'",
    "X=adb; timeout --sig KILL -k 1 5 bash -c '$X -P 5702 -s emulator-5602 shell getprop'",
    "nice adb -P 5702 -s emulator-5602 shell getprop", "nice -n 5 adb -P 5702 -s emulator-5602 shell getprop",
    "nice -n5 " * 38 + "adb -P 5702 -s emulator-5602 shell getprop",
    "! adb -P 5702 -s emulator-5602 shell getprop",
    "if true; then adb -P 5702 -s emulator-5602 shell getprop; fi",
    "if false; then true; else adb -P 5702 -s emulator-5602 shell getprop; fi",
    "if false; then true; elif adb -P 5702 -s emulator-5602 shell getprop; then true; fi",
    "for d in 1 2; do adb -P 5702 -s emulator-5602 shell getprop; done",
    "while true; do emulator -avd Example_AVD_2; done",
    "while adb -P 5702 -s emulator-5602 shell getprop; do sleep 1; done",
    "until false; do adb -P 5702 -s emulator-5602 shell getprop; done",
    "ksh -oerrexit -c 'emulator -avd Example_AVD_2'",
    "ksh -eoerrexit -c 'adb -P 5702 -s emulator-5602 shell getprop'")
# The Android tool after a word holding `=` that does not start `NAME=`: that word is the command
# word (D22 "`X+=1` and `X[0]=1` are command words"; G18; rows 77, 79).
AFTER_A_WORD_THAT_IS_NOT_AN_ASSIGNMENT = (
    "X+=1 adb -P 5702 -s emulator-5602 shell getprop", "X[0]=1 adb -P 5702 -s emulator-5602 shell getprop",
    "X[1]=1 adb -P 5702 -s emulator-5602 shell getprop", "X[1]+=1 adb -P 5702 -s emulator-5602 shell getprop",
    "ANDROID_SERIAL+=emulator-5602 ANDROID_ADB_SERVER_PORT+=5702 adb shell getprop",
    "X+=1 emulator -avd Example_AVD_2", "X[1]=1 emulator -avd Example_AVD_2",
    "X[1]=1 avdmanager delete avd -n Example_AVD_2", "X[1]=1 adb -P 5701 -s emulator-5600 kill-server",
    "X+=adb bash -c '$X -P 5702 -s emulator-5602 shell getprop'",
    "X[1]=1 bash -c 'adb -P 5702 -s emulator-5602 shell getprop'",
    "X[1]=1 eval 'adb -P 5702 -s emulator-5602 shell getprop'")
# `find` has no rule of its own: its `-exec` words are arguments (D22).
FIND_EXEC_WITH_NO_UNREAD_TEXT = ("find . -exec adb -P 5702 -s emulator-5602 shell getprop +",
                                 "find . -name '*.apk' -exec adb -P 5702 -s emulator-5602 install {} +")
# A path holding `=` that does not start `NAME=` is the command word, so the tool it ends in is
# judged (D22; G15).
TOOL_BY_A_PATH_HOLDING_AN_EQUALS_SIGN = (
    "/tmp/a=b/adb -P 5702 -s emulator-5602 shell getprop", "./a=b/adb -P 5702 -s emulator-5602 shell getprop",
    "/tmp/a=b/emulator -avd X", "/tmp/a=b/bash -c 'adb -P 5702 -s emulator-5602 shell getprop'",
    "env /tmp/a=b/adb -P 5702 -s emulator-5602 shell getprop")
# A wrapper followed by a word starting `-`, a lone `-` included, is unread, and its segment holds an
# Android word (D22; G16).
WRAPPER_THEN_A_LONE_DASH = (
    "env - adb -P 5702 -s emulator-5602 shell getprop", "sudo - adb -P 5702 -s emulator-5602 shell getprop",
    "nohup - adb -P 5702 -s emulator-5602 shell getprop", "time - adb -P 5702 -s emulator-5602 shell getprop",
    "exec - adb -P 5702 -s emulator-5602 shell getprop", "command - adb -P 5702 -s emulator-5602 shell getprop",
    "env - FOO=1 adb -P 5702 -s emulator-5602 shell getprop", "env - emulator -avd X",
    "env - adb -P 5701 -s emulator-5600 kill-server")
# `command -v` and `-V` are a wrapper followed by an option, so unread, as `command -v simctl` is at
# the base (D22; G16).
COMMAND_V_NAMING_AN_ANDROID_TOOL = ("command -v adb -P 5702 -s emulator-5602 shell getprop", "command -v adb",
                                    "command -V adb")
# `{`, `}`, `(` and `)` end a segment, as at the base: the tool inside is the command word (D22).
INSIDE_BRACES_OR_PARENTHESES = ("{ adb -P 5702 -s emulator-5602 shell getprop; }",
                                "( adb -P 5702 -s emulator-5602 shell getprop )")
# Readable text where a shell's name is only an argument, behind a wrapper or `find`: no segment is
# unread and holds an Android word, so it runs, as the base runs each twin (D24; row 76).
SHELL_NAMED_AS_AN_ARGUMENT = (
    "time adb -P 5701 -s emulator-5600 shell ls -l /system/bin/sh",
    "timeout 60 adb -P 5701 -s emulator-5600 shell sh -c 'getprop sys.boot_completed'",
    "nohup adb -P 5701 -s emulator-5600 logcat -d bash",
    "command -v bash && adb -P 5701 -s emulator-5600 shell getprop",
    "find / -name bash -maxdepth 2 2>/dev/null; adb -P 5701 -s emulator-5600 shell getprop",
    "sudo grep -l bash adb.md", "env grep -c zsh adb.log", "time grep -c bash adb_notes.md",
    "find . -name bash -o -name adb")
# Unreadable text whose only word starting `emulator` is a serial, `emulator-<digits>`: not an
# Android word.
UNREADABLE_NAMING_A_SERIAL = ("echo $(date) emulator-5600", "grep -c \"$(date)\" f; echo emulator-5600",
                              "sh -c 'echo emulator-5602'", "bash -c emulator-5600 f # xcrun sim''ctl boot X")
# Unreadable text with an emulator word that is not a serial: still an Android word.
UNREADABLE_NAMING_AN_EMULATOR_PROGRAM = ("echo $(date) emulator-headless", "sh -c 'emulator64-arm64 -avd X'",
                                         "echo $(date) emulator-5600x")
# Each names no tool the base judges but an Android name as an argument, and a simulator tool split by quotes.
# Each runs `adb` or `emulator` at another session's emulator, or starts one, through a shell's
# string, `xargs`, `eval`, a wrapper followed by an option, or text holding `$(`, a backquote, `<<`
# or quoted punctuation the guard cannot read (D24; the forms the base refuses for each twin).
WRAPPED_ANDROID = ("bash -lc 'adb -P 5702 -s emulator-5602 shell getprop'", "zsh -ic 'emulator -avd Example_AVD_2'",
                   "ls | xargs -n 1 adb -P 5702 -s emulator-5602 install", "xargs -I {} adb -P 5702 -s emulator-5602 push {} /x",
                   "sudo -u nobody adb -P 5702 -s emulator-5602 shell getprop", "env -u FOO adb devices",
                   "sh -c 'for d in 1; do adb -P 5702 -s emulator-5602 shell getprop; done'",
                   "for d in $(seq 1 2); do adb -P 5702 -s emulator-5602 shell getprop; done",
                   "if adb -P 5702 -s emulator-5602 shell true; then echo $(date); fi",
                   "{ adb -P 5702 -s emulator-5602 shell getprop; }; echo $(date)",
                   "echo $(date); ! adb -P 5702 -s emulator-5602 shell getprop",
                   "env -S 'adb devices'", "sudo --user nobody adb devices",
                   "find . -name '*.apk' -exec adb -P 5702 -s emulator-5602 install {} \\;",
                   "env '\\|'= adb -P 5702 -s emulator-5602 shell getprop",
                   # `time -p`, options after `-c`, an `-S` cluster, deep nesting, a valued option.
                   "time -p adb -P 5702 -s emulator-5602 shell getprop", "time -p emulator -avd Example_AVD_2",
                   "bash -c -e 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash -c -- 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash -co pipefail 'adb -P 5702 -s emulator-5602 shell getprop'", "env -iS 'adb devices'",
                   "env -vS 'adb devices'", "env " * 10 + "adb -P 5702 -s emulator-5602 shell getprop",
                   "nohup " * 10 + "emulator -avd Example_AVD_2", "sudo -R / -E adb -P 5702 -s emulator-5602 shell getprop",
                   # A here-string to a shell, a quoted or escaped command name, a quoted backquote before.
                   "bash <<< 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash <<< \"adb -P 5702 -s emulator-5602 shell getprop\"",
                   "echo $(date); \"adb\" -P 5702 -s emulator-5602 shell getprop",
                   "echo $(date); 'adb' -P 5702 -s emulator-5602 shell getprop",
                   "echo $(date); \\adb -P 5702 -s emulator-5602 shell getprop",
                   "echo $(\"adb\" -P 5702 -s emulator-5602 shell getprop)",
                   "echo $(date); command \"emulator\" -avd Example_AVD_2",
                   "echo '`' `adb -P 5702 -s emulator-5602 shell getprop`",
                   # A long option with a value, and `o` inside a group.
                   "bash --rcfile /dev/null -c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash --init-file /dev/null -c 'emulator -avd Example_AVD_2'",
                   "zsh --emulate sh -c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "sh --rcfile /dev/null -c 'avdmanager delete avd -n Example_AVD_2'",
                   "sudo -u nobody bash --rcfile /dev/null -c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash -oc pipefail 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash -Oc extglob 'emulator -avd Example_AVD_2'", "sh -oc errexit 'avdmanager delete avd -n X'",
                   "bash -eoc pipefail 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash --some-new-option x -c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   # `c` in a `+` group, `o` with its value in the same word, many long options.
                   "bash +c 'adb -P 5702 -s emulator-5602 shell getprop'", "sh +c 'emulator -avd Example_AVD_2'",
                   "zsh +c 'avdmanager delete avd -n Example_AVD_2'",
                   "bash +ec 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash +o pipefail +c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash +oc pipefail 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "sudo -u nobody bash +c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "zsh -oerrexit -c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "zsh -onoclobber -c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "zsh -xoerrexit -c 'emulator -avd Example_AVD_2'",
                   "zsh +oerrexit -c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "zsh " + "--errexit " * 40 + "-c 'adb -P 5702 -s emulator-5602 shell getprop'",
                   # A shell's `-c` given through a variable or a brace expansion.
                   "o=-c; bash $o 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "o=-c; bash \"$o\" 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "o=-c; bash ${o} 'emulator -avd Example_AVD_2'", "x=c; bash -$x 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash ${o:--c} 'adb -P 5702 -s emulator-5602 shell getprop'",
                   "bash {-c,} 'adb -P 5702 -s emulator-5602 shell getprop'", "zsh {-c,} 'emulator -avd Example_AVD_2'",
                   # The tool after an `env -S` string.
                   "env -S 'X=1' adb -P 5702 -s emulator-5602 shell getprop",
                   "env -S 'nice' adb -P 5702 -s emulator-5602 shell getprop",
                   "env -iS 'X=1' adb -P 5702 -s emulator-5602 shell getprop", "env -S 'X=1' emulator -avd Example_AVD_2",
                   "env -S '-i' avdmanager delete avd -n Example_AVD_2",
                   "env -S 'X=1' bash -c 'adb -P 5702 -s emulator-5602 shell getprop'")
# Each runs `grep` or `echo` with an Android name only in its arguments, through the same forms.
WRAPPED_ARGUMENT_ONLY = ("for d in 1; do echo adb; done",
                         "git ls-files | grep -c adb", "grep -n 'adb\\|emulator' notes.md")
# Each counts the Android names in files, through text the guard cannot read.
COUNTING_ANDROID_NAMES = ("cat $(git ls-files) | grep -c adb", "grep -c emulator $(git ls-files)",
                          "git log --format=%s $(git rev-parse HEAD~5)..HEAD | grep -c emulator")
SPLIT_SIMULATOR_TOOL = ("grep 'adb devices' f; xcrun sim''ctl boot X", "echo emulator; xcrun sim\\ctl shutdown all")


class HoldingNoEmulator(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(*g_table_slots(mine=THIRD_OWNER))


# MARK: - D15 · the word test

class TheWordTest(HoldingNoEmulator):

    def test_allows_each_command__whose_command_word_is_not_an_android_tool(self):
        """`cat roadblock.txt`, `echo emulator-5600`, `grep -n adb build.log`, `which adb …`, `adbtool devices`, `…/emulator-check accel`, `tail … emulator.log` and `ls …/adb` run holding no emulator — a word only containing "adb" or "emulator", or the name as another command's argument, does not make a command judged (D15 "An Android tool is a segment's command word … that is `adb`, `emulator` or `avdmanager`"; U2 "`roadblock`, `emulator-5600` as an argument of another command")"""
        for command in NOT_AN_ANDROID_COMMAND:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_reads_no_status__for_a_command_with_adb_or_emulator_only_inside_a_word(self):
        """`cat roadblock.txt`, `echo deadbeef` and `make headband` run without the guard running `robolease status` — a word that only contains "adb" or "emulator" names no tool, so it costs no `status` call (D15 "a segment's command word … that is `adb`, `emulator` or `avdmanager`"; hotspot "`names_a_judged_tool` — the substring test decides whether `status` runs at all; "adb" is a short word"; gate U2 note 9)"""
        for command in ("cat roadblock.txt", "echo deadbeef", "make headband"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))
        self.assertEqual([], self.robolease_calls())

    def test_names_the_acquire_line_for_an_emulator__when_adb_run_through_a_wrapper_is_refused_holding_none(self):
        """`sudo -u nobody adb devices` and `echo $(adb devices)` are refused with `robolease acquire --kind android-emulator --owner session-abc` in the reason, holding no emulator — not the simulator `acquire` line (D13 "holding none, the `acquire --kind android-emulator --owner <id>` line"; A4; doc-gate U2 README finding 1)"""
        for command in ("sudo -u nobody adb devices", "echo $(adb devices)"):
            with self.subTest(command=command):
                self.assertIn("robolease acquire --kind android-emulator --owner session-abc",
                              self.denial_reason(self.guard_command(command)))

    def test_denies_each_command__whose_command_word_is_an_android_tool_by_path_case_assignment_or_wrapper(self):
        """`adb devices` and `emulator -avd …` reached by a path ending `/adb` or `/emulator`, upper or mixed case, after `NAME=value`, or after `env`, `command`, `exec`, `time`, `nohup`, `sudo` or `xcrun` are refused holding no emulator (D15 "after assignments and wrappers, by basename and lower-cased"; U2 "A path ending in `/adb` or `/emulator` is the tool")"""
        for command in AN_ANDROID_COMMAND:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


class HoldingTheEmulator(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(*g_table_slots())

    def test_allows_the_held_form_and_a_read__by_path_and_after_a_wrapper(self):
        """`/opt/sdk/platform-tools/adb -P 5701 -s emulator-5600 shell getprop`, `time adb -P 5701 -s emulator-5600 shell getprop` and `/opt/sdk/emulator/emulator -list-avds` run holding `emulator-5600` — a path or a wrapper reaches the same tool and the same rules (D15; A5; G1, G6)"""
        for command in ("/opt/sdk/platform-tools/adb -P 5701 -s emulator-5600 shell getprop",
                        "time adb -P 5701 -s emulator-5600 shell getprop", "/opt/sdk/emulator/emulator -list-avds"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_denies_text_the_guard_cannot_read__that_names_adb_or_emulator_as_a_command(self):
        """`sh -c '<the held form>'`, `bash -c 'emulator -list-avds'`, `xargs adb shell`, `eval 'adb devices'`, `env -i adb devices`, `$(adb devices)` and a backquoted `emulator -list-avds` are refused holding `emulator-5600` — the guard cannot read what runs, so the form it would allow does not count (U2 "`sh -c`, `xargs`, `eval`, wrappers with an option, and unreadable text naming `adb ` or `emulator ` as a command follow the existing opaque rule"; D14)"""
        for command in OPAQUE_ANDROID:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_allows_text_the_guard_cannot_read__that_names_no_android_tool_as_a_command(self):
        """`sh -c 'cat roadblock.txt'`, `xargs echo < roadblock.txt` and `echo $(cat roadblock.txt)` run — "adb" inside `roadblock` starts no word (U2 "naming `adb ` or `emulator ` as a command"; D24; invariant "the guard never refuses a command that names no judged tool")"""
        for command in OPAQUE_NOT_ANDROID:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_readable_text_with_quoted_punctuation__that_names_an_android_tool_only_as_an_argument(self):
        """`echo 'one; adb two'` runs — the guard reads it, and its command word is `echo` (U2 "as an argument of another command does not make a command judged"; D15)"""
        for command in OPAQUE_ARGUMENT_ONLY:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_refuses_unreadable_text_holding_an_android_word__even_as_an_argument(self):
        """a commit message through `$(cat <<'EOF' …)` naming the emulator, `echo $(date) adb`, `sh -c 'echo adb ready'`, `bash -lc 'echo adb'`, `grep -c emulator $(git ls-files)`, `eval echo adb`, `cat <<< 'adb notes'`, `echo $'adb'` and the other texts the guard cannot read that hold a word starting `adb`, `emulator` or `avdmanager` are refused with the emulator form in the reason — the whole text goes to the opaque refusal (the Owner's decision, LEDGER "2026-12-04 14:45 — Decided (Owner)"; D13)"""
        for command in UNREADABLE_NAMING_ANDROID:
            with self.subTest(command=command):
                self.assertIn("adb -P 5701 -s emulator-5600", self.denial_reason(self.guard_command(command)))

    def test_refuses_an_unread_segment__that_itself_holds_an_android_word_an_assignments_value_included(self):
        """`X=adb bash -c '$X …'`, `env X=adb bash -c …`, `X=adb eval '$X …'`, `X=adb env -S '${X} …'`, `X=adb xargs sh -c …`, `X=adb bash script.sh`, `xargs grep … adb`, `env -i grep -E 'x|adb' f` and `sudo -u nobody grep adb f` are refused with the emulator form in the reason — a segment that is unread and holds an Android word is refused, as the base refuses each twin for `simctl` (D24, which names the last two; D21; D13; rows 74, 79 as corrected by Rebrief 1)"""
        for command in UNREAD_SEGMENT_HOLDING_AN_ANDROID_WORD:
            with self.subTest(command=command):
                self.assertIn("adb -P 5701 -s emulator-5600", self.denial_reason(self.guard_command(command)))

    def test_allows_an_unread_segment_holding_no_android_word__beside_an_android_command_or_assignment(self):
        """the held form `&& bash scripts/check.sh`, `&& nice -n 5 make` or `&& bash x.sh`, `X=adb; eval '$X …'`, `export X=adb; bash -c '$X …'`, `grep -c adb f; nice … bash x.sh` and `X=adb; env - bash -c '$X …'` run — no segment is both unread and holding an Android word, no other segment's words count, and no variable is followed, as the base allows each twin; a whole-line refusal here blocks ordinary work for no simulator counterpart (D24; D21; G17; G18; LEDGER 22:20)"""
        for command in UNREAD_SEGMENT_HOLDING_NO_ANDROID_WORD:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_a_script_written_by_a_data_heredoc__then_run_by_a_shell_in_another_segment(self):
        """`cat > x.sh <<'EOF'` or `tee x.sh <<'EOF'` with an `adb` or `emulator` command as the body, then `bash x.sh`, `sh x.sh` or `zsh x.sh`, run — the base sets a data body aside and the shell's segment holds no Android word, so the base allows each twin (D24 "The base first sets aside a here-document body that is only data"; D14; G18; LEDGER 22:20)"""
        for command in DATA_HEREDOC_THEN_A_SHELL:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_an_android_command__after_a_keyword_timeout_nice_or_ksh_which_the_base_does_not_look_past(self):
        """G2's command, `emulator -avd …` or the held form's `kill-server` after `timeout 5`, `timeout --sig KILL -k 1 5`, `nice`, `nice -n 5`, 38 `nice -n5`, `!`, `then`, `else`, `elif`, `do`, `while` or `until`, and `ksh -c '…'`, run — the base's reading takes each of those words as the command word, so it allows each twin; looking past them is a reader the base does not have (D22 "`timeout` and `nice` are not looked through, and `if`, `then`, `else`, `elif`, `while`, `until`, `do` and `!` are not skipped"; D21; G18; LEDGER 22:20)"""
        for command in AFTER_A_KEYWORD_TIMEOUT_NICE_OR_KSH:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_an_android_command__after_a_word_with_plus_equals_or_brackets_which_is_not_an_assignment(self):
        """G2's command, `emulator -avd …`, `avdmanager delete …`, the held form's `kill-server`, `bash -c '…adb…'` and `eval '…adb…'` after `X+=1`, `X[0]=1`, `X[1]=1`, `X[1]+=1` or `ANDROID_SERIAL+=…` run — an assignment word starts `NAME=`, so each of those is the command word, as it is for a simulator (D22 "`X+=1` and `X[0]=1` are command words, as they are for a simulator"; D21; G18; LEDGER 22:20)"""
        for command in AFTER_A_WORD_THAT_IS_NOT_AN_ASSIGNMENT:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_adb_run_by_find_exec__as_find_has_no_rule_of_its_own(self):
        """`find . -exec adb -P 5702 -s emulator-5602 shell getprop +` and a `find -name '*.apk' -exec adb … install {} +` run — the command word is `find`, and the base has no rule for it, so it allows each twin (D22 "`find` has no rule of its own"; D21; LEDGER 22:20)"""
        for command in FIND_EXEC_WITH_NO_UNREAD_TEXT:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_denies_an_android_tool__reached_by_a_path_holding_an_equals_sign(self):
        """`/tmp/a=b/adb …`, `./a=b/adb …`, `/tmp/a=b/emulator -avd X`, `/tmp/a=b/bash -c '…adb…'` and `env /tmp/a=b/adb …`, aimed at another session's emulator, are refused — a word that does not start `NAME=` is the command word, and its last path part is the tool, as the base refuses each twin (G15; D22; D21)"""
        for command in TOOL_BY_A_PATH_HOLDING_AN_EQUALS_SIGN:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_still_denies_g2s_command__after_a_name_equals_assignment(self):
        """`X=1 adb -P 5702 -s emulator-5602 shell getprop` is refused — `X=1` is an assignment word, skipped, and the command is still G2's (G15 "`X=1` before G2's command leaves it refused"; D22)"""
        self.denial_reason(self.guard_command("X=1 adb -P 5702 -s emulator-5602 shell getprop"))

    def test_allows_g1s_command__after_a_name_equals_assignment(self):
        """`X=1 adb -P 5701 -s emulator-5600 shell getprop` runs — `X=1` is skipped and the command is G1's held form (G15 "before G1's command leaves it allowed"; D22)"""
        self.assertAllowed(self.guard_command("X=1 adb -P 5701 -s emulator-5600 shell getprop"))

    def test_allows_a_word_starting_name_equals__as_an_assignment_though_it_ends_in_slash_adb(self):
        """`a=b/adb -P 5702 -s emulator-5602 shell getprop` runs — `a=b/adb` starts `NAME=`, so it is an assignment word, not a command word (G15 "`a=b/adb` is an assignment word"; D22; the base allows its twin)"""
        self.assertAllowed(self.guard_command("a=b/adb -P 5702 -s emulator-5602 shell getprop"))

    def test_denies_an_android_command__after_a_wrapper_followed_by_a_lone_dash(self):
        """G2's command after `env -`, `sudo -`, `nohup -`, `time -`, `exec -`, `command -` and `env - FOO=1`, `env - emulator -avd X`, and `env - adb -P 5701 -s emulator-5600 kill-server` are refused — a wrapper followed by a word starting `-`, a lone `-` included, is unread, and the segment holds an Android word, as the base refuses each twin (G16; D22; D24)"""
        for command in WRAPPER_THEN_A_LONE_DASH:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_command_v_and_capital_v__naming_an_android_tool(self):
        """`command -v adb -P 5702 -s emulator-5602 shell getprop`, `command -v adb` and `command -V adb` are refused, though they run nothing — `command` followed by an option is unread and its segment holds an Android word, as `command -v simctl` is refused at the base (G16; D22 "`command -v` and `-V` included"; the handback's "for the Owner to see")"""
        for command in COMMAND_V_NAMING_AN_ANDROID_TOOL:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_an_android_command__inside_braces_or_parentheses_which_end_a_segment(self):
        """`{ adb -P 5702 -s emulator-5602 shell getprop; }` and `( adb -P 5702 -s emulator-5602 shell getprop )` are refused — `{`, `}`, `(` and `)` end a segment, so `adb` is the command word, as the base refuses each twin; skipping a keyword must not become skipping a group (D22 "`{`, `}`, `(` and `)` end a segment, as at the base")"""
        for command in INSIDE_BRACES_OR_PARENTHESES:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_allows_a_shell_named_only_as_an_argument_behind_a_wrapper_or_find(self):
        """`time`, `timeout 60` and `nohup` before the held form with a shell's name in its arguments, `command -v bash` or `find / -name bash` before the held form, and `sudo grep -l bash adb.md`, `env grep -c zsh adb.log`, `time grep -c bash adb_notes.md`, `find . -name bash -o -name adb` run — no segment is both unread and holding an Android word (`command -v bash` is unread but names none), as the base allows each twin (D24; D21; G1; gate U2-gate-9 F2)"""
        for command in SHELL_NAMED_AS_AN_ARGUMENT:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_unreadable_text_whose_only_android_looking_word_is_a_serial(self):
        """`echo $(date) emulator-5600`, a `$(…)` before `echo emulator-5600`, `sh -c 'echo emulator-5602'` and `bash -c emulator-5600 …` run — a word that is exactly `emulator-<digits>` is a serial, not an Android word, for the unreadable-text rule (LEDGER "2026-12-04 15:45 — Decided (Lead)")"""
        for command in UNREADABLE_NAMING_A_SERIAL:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_refuses_unreadable_text_with_an_emulator_word_that_is_not_a_serial(self):
        """`echo $(date) emulator-headless`, `sh -c 'emulator64-arm64 -avd X'` and `echo $(date) emulator-5600x` are refused — only the exact serial shape is left out; `emulator-headless` and `emulator64-…` are emulator executables (LEDGER "2026-12-04 15:45 — Decided (Lead)")"""
        for command in UNREADABLE_NAMING_AN_EMULATOR_PROGRAM:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_denies_adb_and_emulator_run_through_a_wrapper_or_unread_text__aimed_past_the_held_form(self):
        """`bash -lc`, `zsh -ic`, `xargs -n 1`, `xargs -I {}`, `sudo -u nobody`, `env -u FOO`, `env -S`, ten `env` or `nohup`, and a loop, `if`, `{ … }` or `!` in a text holding `$(`, reaching another session's emulator or starting one, are refused — each is a segment that is unread and holds an Android word, a text the guard cannot read holding one, or the tool found behind wrappers, as the base refuses each twin (D24; D22; D21; G2, G7; gate U2 attempt 2 F1)"""
        for command in WRAPPED_ANDROID:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_names_the_held_emulator__when_adb_is_refused_for_running_through_a_wrapper_or_unreadable_text(self):
        """`sudo -u nobody adb devices`, `echo x | xargs adb devices` and `echo $(adb devices)` are refused with `adb -P 5701 -s emulator-5600` in the reason, holding that emulator — a refusal for an emulator not held names what is held (D13 "Refused for no held emulator, the reason names what is held (each emulator as `adb -P <port> -s <serial>`)"; doc-gate U2 README finding 1)"""
        for command in ("sudo -u nobody adb devices", "echo x | xargs adb devices", "echo $(adb devices)"):
            with self.subTest(command=command):
                self.assertIn("adb -P 5701 -s emulator-5600", self.denial_reason(self.guard_command(command)))

    def test_allows_an_android_name_only_in_the_arguments__of_a_wrapped_or_looped_command(self):
        """a loop's `echo adb`, `git ls-files | grep -c adb`, `bash script.sh -c adb` and the grep exception's `grep -n 'adb\\|emulator' notes.md` run — the guard reads each, and the command word is `grep`, `echo` or a script, so no Android tool is named (D15; D14 "the exception for a quoted grep-family pattern … unchanged. The three tool lists gain the Android names together"; U2 "as an argument of another command does not make a command judged"; gate U2 attempt 2 F2)"""
        for command in WRAPPED_ARGUMENT_ONLY:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_a_simulator_tool_split_by_quotes__when_only_an_android_name_is_written_whole(self):
        """`grep 'adb devices' f; xcrun sim''ctl boot X` and `echo emulator; xcrun sim\\ctl shutdown all` run, as at the base, which reads no tool in them — an Android name that is only an argument must not make the guard judge the simulator rules there (D15 "count 2 … owed 0 for every text with no Android tool"; invariant "the guard never refuses a command that names no judged tool"; gate U2 sweep 3)"""
        for command in SPLIT_SIMULATOR_TOOL:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))


class StatusUnreadable(HookTestCase):

    def test_refuses_counting_android_names_through_unreadable_text__when_status_cannot_be_read(self):
        """`cat $(git ls-files) | grep -c adb`, `grep -c emulator $(git ls-files)` and a `git log … | grep -c emulator` are refused when `robolease status` exits 5 — text the guard cannot read holding an Android word is refused whole, and an unreadable `status` is judged as an emulator machine (the Owner's decision, 2026-12-04 14:45; G13; D11)"""
        self.given_robolease_answering("", exit_code=5, stderr="robolease: the store is malformed\n")
        for command in COUNTING_ANDROID_NAMES:
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


if __name__ == "__main__":
    unittest.main()
