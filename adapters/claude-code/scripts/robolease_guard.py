#!/usr/bin/python3
"""RoboLease's guard for Claude Code: a `PreToolUse` hook, run as `robolease_guard.py` with the
harness's JSON payload on standard input. It refuses a command aimed at a simulator or a physical
device the session does not hold by printing a deny decision, and allows one by printing nothing. For a
session that holds nothing, a command aimed at a simulator first leases it one with a bare `robolease
acquire`. It reaches RoboLease only by running `robolease status --json` and that `acquire` from PATH,
and exits 0 whatever happens."""
import functools
import json
import os
import re
import shlex
import subprocess
import sys
from collections import namedtuple

try:
    from robolease_walk import session_pid
except Exception:
    def session_pid():
        """A walk file that is missing, does not compile or raises: no session process is found."""
        return None

COMMAND = "robolease"
SHELL_TOOL = "Bash"
HOOK_EVENT_NAME = "PreToolUse"

SWITCH_VARIABLE = "ROBOLEASE_GUARD"
SWITCH_OFF = "off"
STATUS_TIMEOUT_SEAM = "_ROBOLEASE_GUARD_STATUS_TIMEOUT"
STATUS_TIMEOUT_SECONDS = 10
ACQUIRE_TIMEOUT_SEAM = "_ROBOLEASE_GUARD_ACQUIRE_TIMEOUT"
ACQUIRE_TIMEOUT_SECONDS = 20
NO_POOL = 4
EXHAUSTED = 3
AUTO_VARIABLE = "ROBOLEASE_AUTO"
AUTO_OFF = "off"
RUNTIME_VARIABLE = "ROBOLEASE_RUNTIME"
NUL = "\0"
LEASED = "leased"
PHYSICAL_KIND = "ios-device"
ANDROID_KIND = "android-emulator"
PHONE_KIND = "android-device"

# The same forms as the session-start hook's: only text inside them reaches a reason.
DEVICE_ID_FORM = re.compile(r"[A-Za-z0-9-]{1,64}")
OWNER_FORM = re.compile(r"[A-Za-z0-9._:-]{1,128}")
SIMULATOR_ID_SHAPE = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
# A row's console port is even, from 5600 to 5682; its adb server port is from 1024 to 65535,
# not 5037 and not from 5554 to 5683.
SERIAL_FORM = re.compile(r"emulator-(56[0-7][02468]|568[02])")
SERVER_PORT_RANGE = range(1024, 65536)
RESERVED_SERVER_PORTS = range(5554, 5684)
DEFAULT_SERVER_PORT = 5037
# A phone row's serial.
PHONE_SERIAL_FORM = re.compile(r"[A-Za-z0-9]{1,64}")

JUDGED_TOOL_WORDS = ("simctl", "devicectl", "xcodebuild", "simulator", "robolease-admin")
# Where a word whose last path part is an Android tool can start: not after a letter, digit or `_`.
ANDROID_TOOL_NAME = re.compile(r"(?<![a-z0-9_])(?:adb|emulator|avdmanager)")
# A word as it runs on from where a name starts, and a serial's shape, as `adb devices` prints it.
WORD_RUN = re.compile(r"[^\s'\"`;|&()<>]*")
SERIAL_WORD = re.compile(r"emulator-[0-9]+")
ADB = "adb"
EMULATOR = "emulator"
AVDMANAGER = "avdmanager"
ADB_READS = ("version", "help", "--version", "--help")
ADB_SERVER_OPTION = "-P"
ADB_SERIAL_OPTION = "-s"
# Subcommands that end or re-point what the lease owns; `emu` and `shell` only with the next word.
ADB_LIFE_SUBCOMMANDS = ("kill-server", "start-server", "reconnect", "connect", "disconnect", "pair", "reboot")
ADB_LIFE_PAIRS = (("emu", "kill"), ("shell", "reboot"))
# A phone may be rebooted with no further word; these re-point its transport, act on the shared server, or
# reboot it into the bootloader.
PHONE_LIFE_SUBCOMMANDS = ("kill-server", "start-server", "reconnect", "connect", "disconnect", "pair", "usb", "tcpip",
                          "attach", "detach", "reboot-bootloader", "reboot-fastboot")
PHONE_REBOOT = "reboot"
# `adb` waits on a `wait-for-…` word, then runs the words after it as its subcommand.
WAIT_PREFIX = "wait-for-"
# Each sends the words after it, `shell` after its options, to the device's shell.
SHELL_SUBCOMMAND = "shell"
DEVICE_COMMAND_SUBCOMMANDS = (SHELL_SUBCOMMAND, "exec-out", "exec-in")
# `shell`'s options as `getopt` reads `+e:ntTx`: `e` takes a value; `--` ends them.
SHELL_VALUE_OPTION = "e"
OPTIONS_END = "--"
EMULATOR_READS = ("-list-avds", "-version", "-help")
AVDMANAGER_POOL_VERBS = ("create", "delete", "move")
DEVICE_VARIABLE_WORDS = ("$ROBOLEASE_DEVICE_ID", "${ROBOLEASE_DEVICE_ID}")
OPAQUE_MARKS = ("$(", "`", "<<", "$'", '$"')
SEPARATOR_CHARACTERS = "();|&\n"
PUNCTUATION_CHARACTERS = SEPARATOR_CHARACTERS + "<>"
GROUPING_WORDS = ("{", "}")
REDIRECTION_STARTS = "<>"
REDIRECTION_PREFIXES = ("", "&")
CONTROL_CHARACTERS = "();\n"
# Quoted or escaped, an operator is an argument, which the words cannot tell from the operator.
LITERAL_PUNCTUATION = re.compile(r"(['\"])[();|&<>{}\n]+\1|\\[();|&<>{}]")
FILE_DESCRIPTOR = re.compile(r"[0-9]+")
COMMENT_MARK = "#"
WRAPPERS = ("xcrun", "env", "command", "exec", "time", "nohup", "sudo")
OPAQUE_COMMANDS = ("eval", "bash", "sh", "zsh", "xargs")
KILLERS = ("killall", "pkill")
READING_SUBCOMMANDS = ("list", "help")
POOL_SUBCOMMANDS = ("create", "clone", "delete", "erase", "rename", "upgrade", "runtime")
ANY_DEVICE_WORDS = ("booted", "all")
DEVICECTL_READS = ("list", "help")
DEVICECTL_DEVICE = "device"
DEVICECTL_DEVICE_READ = "info"
DEVICE_OPTION = "--device"
DEVICE_OPTION_JOINED = DEVICE_OPTION + "="
DEVICE_OPTION_SHORT_LETTER = "d"
HEREDOC_OPERATOR = "<<"
REDIRECTION_IN = "<"
# Letters, digits and `_`, bare or in one pair of quotes, ending where a shell word ends.
HEREDOC_DELIMITER = re.compile(r"[ \t]*(?:'(\w+)'|\"(\w+)\"|(\w+))(?=[ \t;|&()<>]|$)", re.ASCII)
# Where a `<<` may be no operator — a comment, `${…}`, `((…))`, `$[…]` — the guard does not track.
HIDING_MARKS = ("#", "${", "(", "[")
PROCESS_SUBSTITUTIONS = ("<(", ">(")
EXPANSION_MARKS = ("$", "`", "\\")
PIPE = "|"
DATA_WRITERS = ("cat", "tee")
WRITER_SEPARATOR_CHARACTERS = frozenset(";&|\n")
QUOTES = "'\""
ESCAPE = "\\"
CONTINUATION = "\\\n"
# Inside `${…}` bash pairs quotes its own way, which `quoted_spans` does not model.
PARAMETER_EXPANSION = "${"
# A quoted pattern after one of these, written as the segment's whole first word, is text.
PATTERN_COMMANDS = ("grep", "egrep", "fgrep", "rg")
PATTERN_STAND_IN = "x"
# Same length as `<<`, so the text the exception reads keeps the command's offsets.
HEREDOC_AS_REDIRECTION = "< "
WORD_BREAKS = " \t\r"
TEST_ACTIONS = ("test", "test-without-building")
DESTINATION_FLAG = "-destination"
GENERIC_DESTINATION = "generic/"

SIMCTL_POOL = "`xcrun simctl` create, clone, delete, erase, rename, upgrade and runtime change the \
devices the pool is made of, and are the maintainer's."
SIMCTL_DEVICE = "an `xcrun simctl` command must name a device this session holds, and never `booted`, \
`all` or another device."
XCODEBUILD_DESTINATION = "an `xcodebuild` destination must be `id=` a device this session holds, a \
`generic/` destination or the Mac."
XCODEBUILD_TEST = "`xcodebuild test` with no `-destination` picks a device itself."
KILL = "killing a simulator process stops the devices of every session on this machine."
ADMIN = "`robolease-admin` is the maintainer's command."
OPAQUE = "the command runs text the guard cannot read, such as `$(…)`, a backquote, a here-document, \
or a command given to `eval`, `bash`, `sh`, `zsh` or `xargs`, and that text names a simulator or device tool; \
run that tool as a command of its own, written out."
TOOL_INPUT = "the simulator tool must name a device this session holds as its `udid`."
DEVICECTL_DEVICE_RULE = "an `xcrun devicectl device` command must name a physical device this session holds, \
once, as `--device <id>`, and carry no other single-dash word holding `d`, since `devicectl` may read it as `-d`."
DEVICECTL_OTHER = "`xcrun devicectl` runs only `list`, `help`, `device info` and `device` commands aimed at \
a physical device this session holds, with no option before the subcommand."
ADB_FORM = "an `adb` command must write `-P <port> -s <serial>` before its subcommand, naming the server \
port and serial of an emulator or phone this session holds, and no other option there; the guard reads no \
`ANDROID_SERIAL` or `ANDROID_ADB_SERVER_PORT`."
ADB_LIFE = "`adb` kill-server, start-server, reconnect, connect, disconnect, pair, emu kill, reboot and \
shell reboot end or re-point the emulator, and the lease owns the emulator's life."
PHONE_LIFE = "`adb` kill-server, start-server, reconnect, connect, disconnect, pair, usb, tcpip, attach, detach, \
reboot-bootloader, reboot-fastboot, reboot with any further word, and a device command whose first word is `reboot` \
after `shell` and its options, `exec-out` or `exec-in` act on the adb server every tool shares, re-point the phone's \
transport or need hands at the phone, and emu kill is an emulator's; `wait-for-` words before any of these change \
nothing, and `reboot` alone restarts the phone."
EMULATOR_START = "`emulator` runs only `-list-avds`, `-version` and `-help`: starting an emulator is \
RoboLease's, with `robolease acquire --kind android-emulator`."
EMULATOR_START_NO_SLOT = "`emulator` runs only `-list-avds`, `-version` and `-help`: starting an emulator is \
RoboLease's, and this machine's pool has no emulator slot."
AVDMANAGER_POOL = "`avdmanager` create, delete and move change the AVDs the pool is made of, and are the \
maintainer's."
# The rules that mean "aimed at an emulator, but not a held one": their reason names the emulators held.
ANDROID_OPAQUE = "`adb`, `emulator` and `avdmanager` named in a command run through a wrapper with an \
option, `eval`, `bash`, `sh`, `zsh` or `xargs`, or in text the guard cannot read, are not judged, so they are \
refused; write `adb` out as `adb -P <port> -s <serial>`, and leave starting an emulator to RoboLease."
EMULATOR_RULES = (ADB_FORM, ANDROID_OPAQUE)
# The Android rules that refuse whatever the session holds: their reason names nothing held.
ANDROID_POOL_RULES = (ADB_LIFE, PHONE_LIFE, EMULATOR_START, EMULATOR_START_NO_SLOT, AVDMANAGER_POOL)
# The rules that mean "aimed at a simulator, but not a held one": only these lease at first need.
SIMULATOR_RULES = (SIMCTL_DEVICE, XCODEBUILD_DESTINATION, XCODEBUILD_TEST, TOOL_INPUT)

REFUSED = "RoboLease refused this command: %s"
HELD_ONE = " This session holds the simulator %s: aim `xcrun simctl` at that id, and `xcodebuild` at \
`-destination id=%s`."
HELD_SEVERAL = " This session holds the simulators %s: aim `xcrun simctl` at one of those ids, and \
`xcodebuild` at `-destination id=<that id>`."
HELD_PHYSICAL_ONE = " This session holds the physical device %s: aim `xcrun devicectl device` at \
`--device %s`, and `xcodebuild` at `-destination id=%s`."
HELD_PHYSICAL_SEVERAL = " This session holds the physical devices %s: aim `xcrun devicectl device` at \
`--device <one of those ids>`, and `xcodebuild` at `-destination id=<that id>`."
HELD_NONE = " This session holds no device: `robolease acquire --owner %s` leases one and prints its \
device_id."
HELD_NONE_UNNAMED = " This session holds no device it can name."
LEASED_NOW = " RoboLease has now leased the simulator %s to this session, as owner %s: aim `xcrun simctl` at \
that id, and `xcodebuild` at `-destination id=%s`. Write the id out, since `$ROBOLEASE_DEVICE_ID` is not set."
VARIABLE_UNREAD = " The guard does not read shell variables: write the device id into the command itself."
# The rules whose refusal says the guard does not read a shell variable naming the device.
VARIABLE_RULES = (SIMCTL_DEVICE, XCODEBUILD_DESTINATION, DEVICECTL_DEVICE_RULE)
NONE_TO_LEASE = " The pool had no simulator to lease to this session: use no simulator, and tell the person \
that none could be leased."
HELD_EMULATOR_ONE = " This session holds the emulator reached as `%s`: start each `adb` command with that."
HELD_EMULATOR_SEVERAL = " This session holds the emulators reached as %s: start each `adb` command with one of \
those."
EMULATOR_HELD_FORM = "adb -P %d -s %s"
HELD_PHONE_ONE = " This session holds the phone reached as `%s`: start each `adb` command for it with that."
HELD_PHONE_SEVERAL = " This session holds the phones reached as %s: start each `adb` command for one with its \
form."
HELD_NO_EMULATOR = " This session holds no emulator: `robolease acquire --kind android-emulator --owner %s` \
leases and starts one, which a sandboxed shell cannot do: ask the person to run it outside the sandbox."
HELD_NO_EMULATOR_UNNAMED = " This session holds no emulator it can name."
HELD_NO_ANDROID = " This session holds no Android device."
RULES = " `robolease rules` prints the rules."
FAILED = "RoboLease refused this command: its guard failed while reading it." + RULES


def main():
    command = None
    try:
        if os.environ.get(SWITCH_VARIABLE, "").lower() == SWITCH_OFF:
            return 0
        payload = read_payload()
        tool_input = None if payload is None else payload.get("tool_input")
        if not isinstance(tool_input, dict):
            return 0
        if payload.get("tool_name") == SHELL_TOOL:
            command = tool_input.get("command")
            reason = judge_command(command, payload) if isinstance(command, str) else None
        else:
            reason = judge_tool_input(tool_input, payload)
        if reason is not None:
            deny(reason)
    except Exception:
        if isinstance(command, str) and names_a_judged_tool(command):
            deny(FAILED)
    return 0


def read_payload():
    """The payload object on standard input, or None when there is none."""
    try:
        document = json.loads(sys.stdin.buffer.read())
    except (ValueError, RecursionError):
        return None
    return document if isinstance(document, dict) else None


def deny(reason):
    document = {"hookSpecificOutput": {"hookEventName": HOOK_EVENT_NAME, "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    sys.stdout.write(json.dumps(document) + "\n")


def names_a_judged_tool(command):
    return names_ios_tool(command) or ANDROID_TOOL_NAME.search(command.lower()) is not None


def names_ios_tool(command):
    """Whether the text holds a simulator or device tool's word: the rules for those tools judge
    nothing else, so an Android name alone never brings them in."""
    lowered = command.lower()
    return any(word in lowered for word in JUDGED_TOOL_WORDS)


def judge_command(command, payload):
    """The reason to refuse `command`, or None to allow it."""
    if not names_a_judged_tool(command):
        return None
    return judge(functools.partial(refusal_rule, command), payload, functools.partial(names_variable, command))


def judge_tool_input(tool_input, payload):
    """The reason to refuse a simulator tool's input, or None to allow it; an input with no `udid`
    and no `device` is allowed before anything is read."""
    if "udid" not in tool_input and "device" not in tool_input:
        return None
    return judge(functools.partial(tool_input_rule, tool_input), payload, None)


def tool_input_rule(tool_input, held):
    if "device" not in tool_input and is_held(tool_input.get("udid"), held.simulators, held.variable):
        return None
    return TOOL_INPUT


def judge(rule_for, payload, variable_for):
    """The reason to refuse, given `rule_for`, which names the rule that refuses for what is held,
    or None to allow. A session that holds nothing and is refused by a simulator rule is first
    leased a simulator, and judged again holding it. `variable_for`, when given, says whether the
    refused command names the device by a shell variable."""
    held = held_ids(payload)
    if held is NO_POOL:
        return None
    rule = rule_for(NOTHING_HELD if held is None else held)
    if rule is None:
        return None
    owner = owner_of(payload)
    if held is None or owner is None or not may_lease_for(rule, held):
        held = NOTHING_HELD if held is None else held
        return reason_for(rule, held, owner, variable_for is not None and variable_for(held))
    return first_need_reason(rule, rule_for, owner, payload, held)


def may_lease_for(rule, held):
    """Whether a refusal by `rule`, for a session `status` shows holding `held`, leases it a
    simulator: nothing held, a simulator rule, and leasing not turned off."""
    return (rule in SIMULATOR_RULES and not held.simulators and not held.physical
            and os.environ.get(AUTO_VARIABLE, "").lower() != AUTO_OFF)


def first_need_reason(rule, rule_for, owner, payload, held):
    """Leases a simulator to `owner`, who holds `held`, and returns the reason to refuse the command
    holding it too, or None to allow it; when nothing was leased, the reason for a session that holds
    nothing."""
    status, printed = run_acquire(owner, folder_of(payload))
    if status == EXHAUSTED:
        return REFUSED % rule + NONE_TO_LEASE + RULES
    device = leased_device_id(printed) if status == 0 else None
    if device is None:
        return reason_for(rule, NOTHING_HELD, owner, False)
    # The device variable stands for nothing here: the agent's shell never received the new id.
    rule = rule_for(Held((device,), (), False, held.emulators, held.android, held.phones, held.emulator_slot))
    return None if rule is None else REFUSED % rule + LEASED_NOW % (device, owner, device) + RULES


def folder_of(payload):
    """The payload's `cwd` made absolute, else the guard's own working folder."""
    folder = payload.get("cwd")
    if not isinstance(folder, str) or not folder or NUL in folder:
        return os.getcwd()
    return os.path.abspath(folder)


def run_acquire(owner, folder):
    """(exit status, standard output) of a bare `robolease acquire` for `owner`; (None, None) when
    it could not run or outlasted its limit."""
    argv = [COMMAND, "acquire", "--owner", owner, "--cwd", folder]
    pid = session_pid()
    if pid is not None:
        argv.extend(["--owner-pid", str(pid)])
    runtime = os.environ.get(RUNTIME_VARIABLE)
    if runtime:
        argv.extend(["--runtime", runtime])
    limit = float(os.environ.get(ACQUIRE_TIMEOUT_SEAM, ACQUIRE_TIMEOUT_SECONDS))
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=limit)
    except (OSError, subprocess.SubprocessError):
        return None, None
    return result.returncode, result.stdout


def leased_device_id(printed):
    """The device id of the lease line `acquire` printed, when the line is an object whose slot is
    a positive number and whose `device_id` is in its form; else None."""
    try:
        lease = json.loads(printed)
    except (ValueError, RecursionError):
        return None
    if not isinstance(lease, dict):
        return None
    slot = lease.get("slot")
    if not (isinstance(slot, int) and not isinstance(slot, bool) and slot >= 1):
        return None
    device = lease.get("device_id")
    return device if is_in_form(device, DEVICE_ID_FORM) else None


def reason_for(rule, held, owner, is_variable):
    """The refusal by `rule` for a session holding `held`; with `is_variable`, and a device held,
    it says the guard does not read the shell variable the command names its device by."""
    if rule in EMULATOR_RULES:
        return REFUSED % rule + android_held(held, owner) + RULES
    if rule in ANDROID_POOL_RULES:
        return REFUSED % rule + RULES
    if held.simulators or held.physical:
        instead = (simulators_held(held.simulators) + physical_held(held.physical)
                   + (VARIABLE_UNREAD if is_variable else ""))
    elif owner is not None:
        instead = HELD_NONE % owner
    else:
        instead = HELD_NONE_UNNAMED
    return REFUSED % rule + instead + RULES


def simulators_held(ids):
    if len(ids) == 1:
        return HELD_ONE % (ids[0], ids[0])
    if ids:
        return HELD_SEVERAL % ", ".join(ids)
    return ""


def physical_held(ids):
    if len(ids) == 1:
        return HELD_PHYSICAL_ONE % (ids[0], ids[0], ids[0])
    if ids:
        return HELD_PHYSICAL_SEVERAL % ", ".join(ids)
    return ""


def android_held(held, owner):
    """Each held emulator and phone as `adb -P <port> -s <serial>`; holding neither, how to lease an
    emulator when `status` shows an emulator slot, and nothing to lease otherwise."""
    if held.emulators or held.phones:
        return forms_held(held.emulators, HELD_EMULATOR_ONE, HELD_EMULATOR_SEVERAL) + forms_held(
            held.phones, HELD_PHONE_ONE, HELD_PHONE_SEVERAL)
    if not held.emulator_slot:
        return HELD_NO_ANDROID
    if owner is not None:
        return HELD_NO_EMULATOR % owner
    return HELD_NO_EMULATOR_UNNAMED


def forms_held(pairs, one, several):
    forms = [EMULATOR_HELD_FORM % pair for pair in pairs]
    if len(forms) == 1:
        return one % forms[0]
    if forms:
        return several % ", ".join("`%s`" % form for form in forms)
    return ""


# MARK: - What the session holds

def owner_of(payload):
    owner = payload.get("session_id")
    return owner if is_in_form(owner, OWNER_FORM) else None


def is_in_form(value, form):
    return isinstance(value, str) and form.fullmatch(value) is not None


# `variable`: whether the device variable stands for a held simulator: so for what `status` shows,
# not for a lease the guard has just taken, whose id no shell has received. `emulators`: (server
# port, serial) pairs, and `phones` the same for phones. `android`: whether the Android tools are judged at
# all; `emulator_slot`: whether `status` shows an emulator slot, so a refusal may say how to lease one.
Held = namedtuple("Held", "simulators physical variable emulators android phones emulator_slot")
NOTHING_HELD = Held((), (), True, (), True, (), True)


def held_ids(payload):
    """NO_POOL when `robolease status` exits 4; else the `Held` the payload's session has there, a
    slot with no `kind` counted as a simulator's; None when it cannot say."""
    status, printed = run_status()
    if status == NO_POOL:
        return NO_POOL
    if status != 0:
        return None
    try:
        report = json.loads(printed)
    except (ValueError, RecursionError):
        return None
    slots = report.get("slots") if isinstance(report, dict) else None
    if not isinstance(slots, list):
        return None
    slots = [slot for slot in slots if isinstance(slot, dict)]
    owner = owner_of(payload)
    has_emulator_slot = any(slot.get("kind") == ANDROID_KIND for slot in slots)
    has_android = has_emulator_slot or any(slot.get("kind") == PHONE_KIND for slot in slots)
    if owner is None:
        return Held((), (), True, (), has_android, (), has_emulator_slot)
    leased = [slot for slot in slots if slot.get("owner") == owner and slot.get("state") == LEASED]
    devices = [slot for slot in leased if is_in_form(slot.get("device_id"), DEVICE_ID_FORM)]
    return Held(tuple(sorted({slot["device_id"] for slot in devices
                              if slot.get("kind") not in (PHYSICAL_KIND, ANDROID_KIND, PHONE_KIND)})),
                tuple(sorted({slot["device_id"] for slot in devices if slot.get("kind") == PHYSICAL_KIND})), True,
                tuple(sorted({(slot["adb_server_port"], slot["serial"]) for slot in leased
                              if slot.get("kind") == ANDROID_KIND and is_held_emulator(slot)})),
                has_android,
                tuple(sorted({(slot["adb_server_port"], slot["serial"]) for slot in leased
                              if slot.get("kind") == PHONE_KIND and is_held_phone(slot)})),
                has_emulator_slot)


def is_held_emulator(slot):
    """Whether an emulator slot's serial and server port are in the forms a row gives them."""
    port = slot.get("adb_server_port")
    return (is_in_form(slot.get("serial"), SERIAL_FORM) and isinstance(port, int) and not isinstance(port, bool)
            and port in SERVER_PORT_RANGE and port not in RESERVED_SERVER_PORTS and port != DEFAULT_SERVER_PORT)


def is_held_phone(slot):
    """Whether a phone slot's serial is in a row's form and its server port is the default server's."""
    port = slot.get("adb_server_port")
    return (is_in_form(slot.get("serial"), PHONE_SERIAL_FORM) and isinstance(port, int) and not isinstance(port, bool)
            and port == DEFAULT_SERVER_PORT)


def run_status():
    """(exit status, standard output) of `robolease status --json`; (None, None) when it could not
    run or outlasted its limit."""
    limit = float(os.environ.get(STATUS_TIMEOUT_SEAM, STATUS_TIMEOUT_SECONDS))
    try:
        result = subprocess.run([COMMAND, "status", "--json"], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=limit)
    except (OSError, subprocess.SubprocessError):
        return None, None
    return result.returncode, result.stdout


def is_held(word, ids, variable):
    """Whether `word` names one of `ids`: one in either letter case, or, with `variable`, the device
    variable while there is one."""
    if not isinstance(word, str):
        return False
    return is_one_of(word, ids) or (variable and bool(ids) and word in DEVICE_VARIABLE_WORDS)


def is_one_of(word, ids):
    return word.lower() in (device.lower() for device in ids)


# MARK: - The command text

def refusal_rule(command, held):
    """The rule that refuses `command`, or None when every segment is allowed. A here-document body
    that is only data is not judged; the rest of the command is."""
    return refusal(command, held)[0]


def refusal(command, held):
    """(the rule that refuses `command`, the words of the segment it refuses), or (None, None).
    An unreadable command's segment is None. A command the exception holds for is judged with each
    pattern word written `x`, but only when its text names a tool: the exception must never refuse
    a command the guard allows without it."""
    is_ios_judged = names_ios_tool(command)
    replaced = replaced_command(command)
    is_named = mentions_judged_tool(command.replace(CONTINUATION, ""), is_ios_judged, held.android)
    if replaced is not None and is_named:
        command = replaced
    rest = without_data_body(command)
    text = (command if rest is None else rest).replace("\\\n", "")
    words = readable_words(text)
    if words is None:
        if mentions_judged_tool(text, is_ios_judged, False):
            return OPAQUE, None
        return (ANDROID_OPAQUE, None) if held.android and names_android_word(text) else (None, None)
    for segment in segments(words):
        rule = (segment_rule(segment, held, is_ios_judged)
                or segment_rule(before_comment(segment), held, is_ios_judged))
        if rule is not None:
            return rule, segment
    return None, None


def names_variable(command, held):
    """Whether the segment of `command` that a device rule refuses holds a word with a `$`, the
    device variable written alone or as an `id=` value aside."""
    rule, segment = refusal(command, held)
    if rule not in VARIABLE_RULES:
        return False
    return any("$" in word and not (rule != DEVICECTL_DEVICE_RULE and is_device_variable_word(word))
               for word in segment)


def is_device_variable_word(word):
    if word in DEVICE_VARIABLE_WORDS:
        return True
    return any(part.strip().partition("=")[::2] in (("id", variable) for variable in DEVICE_VARIABLE_WORDS)
               for part in word.split(","))


def readable_words(text):
    """The words of `text`, or None when the guard cannot read it."""
    is_opaque = any(mark in text for mark in OPAQUE_MARKS) or LITERAL_PUNCTUATION.search(text) is not None
    return None if is_opaque else split_words(text)


# MARK: - The exception: a quoted pattern of a pattern command

def replaced_command(command):
    """`command` with each pattern word written `x`, when the exception holds for it; else None."""
    spans = pattern_word_spans(command)
    if spans is None:
        return None
    for start, end in reversed(spans):
        command = command[:start] + PATTERN_STAND_IN + command[end:]
    return command


def pattern_word_spans(command):
    """The (start, end) in `command` of each pattern word, or None unless: the text holds no comment
    mark, continuation, opaque mark or `${`; every quote is closed; every backslash before punctuation is
    inside a quoted span of a pattern word; and a here-document's pattern words follow its closing
    line. A pattern word is a word after a pattern command, as written, that holds a backslash
    before punctuation inside a quoted span."""
    read = exception_text(command)
    if read is None:
        return None
    text, tail_start, tail_offset = read
    if (COMMENT_MARK in text or CONTINUATION in text or PARAMETER_EXPANSION in text
            or any(mark in text for mark in OPAQUE_MARKS)):
        return None
    matches = list(LITERAL_PUNCTUATION.finditer(text))
    if not matches or any(match.group(1) for match in matches):
        return None
    spans = quoted_spans(text)
    extents = word_extents(text, split_words(text))
    if spans is None or extents is None:
        return None
    words = [ExtentWord(text[start:end], start, end) for start, end in extents]
    pattern = [word for word in pattern_words(text, words)
               if any(word.start <= start and end <= word.end and holds_escaped_punctuation(text[start:end])
                      for start, end in spans)]
    for match in matches:
        if not any(word.start <= start <= match.start() and match.end() <= end <= word.end
                   for word in pattern for start, end in spans):
            return None
    if any(word.start < tail_start for word in pattern):
        return None
    return [(word.start + tail_offset, word.end + tail_offset) for word in pattern]


def exception_text(command):
    """(the text the exception reads, where its part after a here-document starts, what to add to
    an offset there for the command's), or None when the command holds a `<<` and no here-document
    is found where `without_data_body` finds one. The body and closing line are left out of the
    text, and its `<<` is read as a redirection."""
    if HEREDOC_OPERATOR not in command:
        return command, 0, 0
    operator = command.find(HEREDOC_OPERATOR)
    line_end = command.find("\n", operator)
    if operator < 0 or line_end < 0 or not is_operator(command[:line_end], operator):
        return None
    delimiter = HEREDOC_DELIMITER.match(command, operator + len(HEREDOC_OPERATOR), line_end)
    if delimiter is None or command[line_end - 1] == ESCAPE:
        return None
    word = delimiter.group(1) or delimiter.group(2) or delimiter.group(3)
    lines = command[line_end + 1:].split("\n")
    if word not in lines:
        return None
    closing = lines.index(word)
    after_closing = line_end + 1 + sum(len(line) + 1 for line in lines[:closing + 1])
    head = command[:operator] + HEREDOC_AS_REDIRECTION + command[operator + len(HEREDOC_OPERATOR):line_end]
    return head + "\n" + command[after_closing:], line_end + 1, after_closing - (line_end + 1)


def quoted_spans(text):
    """The (start, end) of each quoted span's characters, quotes excluded, found in one pass in
    which a backslash outside single quotes takes the next character with it; None when the pass
    ends inside a span."""
    spans = []
    quote = ""
    start = 0
    index = 0
    while index < len(text):
        character = text[index]
        if character == ESCAPE and quote != "'":
            index += 2
            continue
        if character in QUOTES and quote in ("", character):
            if quote:
                spans.append((start, index))
            start = index + 1
            quote = "" if quote else character
        index += 1
    return None if quote else spans


def word_extents(text, words):
    """The (start, end) in `text` of each of `words`, the text's words as `split_words` gives them,
    or None when the extents found do not each split to the word at their place."""
    if words is None:
        return None
    extents = []
    index = 0
    while index < len(text):
        if text[index] in WORD_BREAKS:
            index += 1
            continue
        start = index
        index = word_end(text, index)
        extents.append((start, index))
    if len(extents) != len(words) or any(split_words(text[start:end]) != [word]
                                         for (start, end), word in zip(extents, words)):
        return None
    return extents


def word_end(text, index):
    """Where the word or punctuation run starting at `index` ends."""
    if text[index] in PUNCTUATION_CHARACTERS:
        while index < len(text) and text[index] in PUNCTUATION_CHARACTERS:
            index += 1
        return index
    quote = ""
    while index < len(text):
        character = text[index]
        if character == ESCAPE and quote != "'":
            index += 2
            continue
        if not quote and (character in WORD_BREAKS or character in PUNCTUATION_CHARACTERS):
            return index
        if character in QUOTES and quote in ("", character):
            quote = "" if quote else character
        index += 1
    return len(text)


class ExtentWord(str):
    """A word of the text, with where it stands in it."""

    def __new__(cls, written, start, end):
        word = super().__new__(cls, split_words(written)[0])
        word.start, word.end = start, end
        return word


def pattern_words(text, words):
    """The words after the first of each segment whose first word is a pattern command as written."""
    for segment in segments(words):
        if text[segment[0].start:segment[0].end] in PATTERN_COMMANDS:
            yield from segment[1:]


def holds_escaped_punctuation(span):
    return any(match.group(1) is None for match in LITERAL_PUNCTUATION.finditer(span))


def without_data_body(command):
    """`command` with its here-document's body and closing line taken out and its `<<` read as `<`,
    when that body is only data that `cat` or `tee` writes; else None. Found in the text as given:
    under a quoted delimiter the shell keeps a backslash-newline in the body."""
    operator = command.find(HEREDOC_OPERATOR)
    line_end = command.find("\n", operator)
    if operator < 0 or line_end < 0 or not is_operator(command[:line_end], operator):
        return None
    delimiter = HEREDOC_DELIMITER.match(command, operator + len(HEREDOC_OPERATOR), line_end)
    if delimiter is None or command[line_end - 1] == ESCAPE:
        return None
    word = delimiter.group(1) or delimiter.group(2) or delimiter.group(3)
    lines = command[line_end + 1:].split("\n")
    if word not in lines:
        return None
    closing = lines.index(word)
    is_bare = delimiter.group(3) is not None
    if is_bare and any(mark in "\n".join(lines[:closing]) for mark in EXPANSION_MARKS):
        return None
    rest = "\n".join([command[:line_end]] + lines[closing + 1:])
    rest = rest[:operator] + REDIRECTION_IN + rest[operator + len(HEREDOC_OPERATOR):]
    # A second `<<`, or an escaped first one, leaves the rest unreadable.
    if (readable_words(rest.replace("\\\n", "")) is None or PIPE in rest[operator:]
            or any(mark in rest for mark in PROCESS_SUBSTITUTIONS)
            or not is_data_writer(split_words(rest[:operator].replace("\\\n", "")))):
        return None
    return rest


def is_operator(head, operator):
    """Whether both shells surely read the `<<` at `operator` in `head`, the text up to the end of its
    line, as a here-document operator: no hiding mark, not inside quotes, and `head` ends outside them."""
    if any(mark in head for mark in HIDING_MARKS):
        return False
    quote = ""
    index = 0
    while index < len(head):
        character = head[index]
        if index == operator and quote:
            return False
        if character == ESCAPE and quote != "'":
            index += 2
            continue
        if character in QUOTES and quote in ("", character):
            quote = "" if quote else character
        index += 1
    return quote == ""


def is_data_writer(words):
    """Whether `words`, the words before the operator, end in a command whose first word is `cat` or
    `tee` as written, at the start or after a `;`, `&`, `|` or newline."""
    separators = [index for index, word in enumerate(words) if word and set(word) <= WRITER_SEPARATOR_CHARACTERS]
    start = separators[-1] + 1 if separators else 0
    return start < len(words) and words[start] in DATA_WRITERS


def before_comment(segment):
    """The words before the first that starts `#`: the shell drops the rest when the `#` is not
    quoted, which the words cannot tell, so both readings are judged."""
    for index, word in enumerate(segment):
        if word.startswith(COMMENT_MARK):
            return segment[:index]
    return segment


def split_words(text):
    """The words and punctuation of `text` as the shell would split them, or None when its quotes
    do not balance. A newline is punctuation, and `#` starts no comment."""
    lexer = shlex.shlex(text, posix=True, punctuation_chars=PUNCTUATION_CHARACTERS)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return None


def segments(words):
    """`words` split at every separator, with each redirection, its target and a file descriptor
    before it left out. A punctuation word is a redirection from its first `<` or `>`, when nothing
    but `&` comes before that and no `(`, `)`, `;` or newline after it; any other punctuation word,
    and a standalone `{` or `}`, also separates."""
    current = []
    index = 0
    while index < len(words):
        word = words[index]
        index += 1
        if word not in GROUPING_WORDS and not is_punctuation(word):
            current.append(word)
            continue
        first = min([word.find(c) for c in REDIRECTION_STARTS if c in word] or [-1])
        is_redirection = first >= 0 and not any(c in CONTROL_CHARACTERS for c in word[first:])
        if word in GROUPING_WORDS or not is_redirection or word[:first] not in REDIRECTION_PREFIXES:
            if current:
                yield current
            current = []
        if not is_redirection:
            continue
        if current and FILE_DESCRIPTOR.fullmatch(current[-1]):
            current.pop()
        if index < len(words) and not is_punctuation(words[index]):
            index += 1
    if current:
        yield current


def is_punctuation(word):
    return all(c in PUNCTUATION_CHARACTERS for c in word)


def mentions_judged_tool(text, ios, android):
    """Whether `text` names a tool the guard judges; the simulator and device tools only when
    `ios`, the Android tools only when `android`."""
    lowered = text.lower()
    return ((ios and ("simctl" in lowered or "devicectl" in lowered or "robolease-admin" in lowered
                      or ("xcodebuild" in lowered and ("-destination" in lowered or "test" in lowered))
                      or (any(killer in lowered for killer in KILLERS) and "simulator" in lowered)))
            or (android and names_android_word(text)))


def names_android_word(text):
    """Whether `text` holds a word starting `adb`, `emulator` or `avdmanager`, a serial
    `emulator-<digits>` aside: the Android counterpart of the substring the simulator rules look for."""
    lowered = text.lower()
    return any(not SERIAL_WORD.fullmatch(WORD_RUN.match(lowered, match.start()).group())
               for match in ANDROID_TOOL_NAME.finditer(lowered))


def command_name(word):
    return os.path.basename(word).lower()


def segment_rule(words, held, is_ios_judged):
    """The rule that refuses one segment, or None: the Android rules when `held.android`, and the
    simulator and device rules only when `is_ios_judged`."""
    rule = android_segment_rule(words, held) if held.android else None
    if rule is not None or not is_ios_judged:
        return rule
    return ios_segment_rule(words, held)


# Where `command_word` finds the segment's command unread: past a wrapper given an option, or run by
# `eval`, a shell or `xargs`.
UNREAD = -1


def command_word(words):
    """The index of a segment's command word past assignments and wrappers; UNREAD when the guard
    does not read the command; None when the segment has none."""
    index = 0
    while index < len(words) and (ASSIGNMENT.match(words[index]) or command_name(words[index]) in WRAPPERS):
        if command_name(words[index]) in WRAPPERS and index + 1 < len(words) and words[index + 1].startswith("-"):
            return UNREAD
        index += 1
    if index == len(words):
        return None
    return UNREAD if command_name(words[index]) in OPAQUE_COMMANDS else index


def android_segment_rule(words, held):
    """The Android rule that refuses one segment, or None. The command word is found as the
    simulator rules find theirs; an unread segment is refused when it names an Android tool."""
    index = command_word(words)
    if index is None:
        return None
    if index == UNREAD:
        return ANDROID_OPAQUE if names_android_word(" ".join(words)) else None
    name, rest = command_name(words[index]), words[index + 1:]
    if name == ADB:
        return adb_rule(rest, held.emulators, held.phones)
    if name == EMULATOR:
        return emulator_rule(rest, held.emulator_slot)
    if name == AVDMANAGER:
        return avdmanager_rule(rest)
    return None


def ios_segment_rule(words, held):
    """The simulator and device rule that refuses one segment, or None."""
    index = command_word(words)
    if index is None:
        return None
    if index == UNREAD:
        return opaque_rule(words)
    name, rest = command_name(words[index]), words[index + 1:]
    if name == "simctl":
        return simctl_rule(rest, held.simulators, held.variable)
    if name == "devicectl":
        return devicectl_rule(rest, held.physical)
    if name == "xcodebuild":
        return xcodebuild_rule(rest, held.simulators + held.physical, held.variable)
    if name in KILLERS:
        return KILL if any("simulator" in word.lower() for word in rest) else None
    if name == "robolease-admin":
        return ADMIN
    return None


def opaque_rule(words):
    return OPAQUE if mentions_judged_tool(" ".join(words), True, False) else None


def adb_rule(rest, emulators, phones):
    """Reads run for any session; any other command only as `-P <port> -s <serial> <subcommand>`,
    each option once and in either order, naming one held emulator or phone, and not ending or
    re-pointing it."""
    if rest and rest[0].lower() in ADB_READS:
        return None
    options = {}
    index = 0
    while index < len(rest) and rest[index].startswith("-"):
        option = rest[index]
        if option not in (ADB_SERVER_OPTION, ADB_SERIAL_OPTION) or option in options or index + 1 == len(rest):
            return ADB_FORM
        options[option] = rest[index + 1]
        index += 2
    if index == len(rest) or len(options) != 2:
        return ADB_FORM
    if names_pair(options, emulators):
        subcommand = [word.lower() for word in rest[index:index + 2]]
        return ADB_LIFE if subcommand[0] in ADB_LIFE_SUBCOMMANDS or tuple(subcommand) in ADB_LIFE_PAIRS else None
    if names_pair(options, phones):
        return PHONE_LIFE if is_phone_life(rest[index:]) else None
    return ADB_FORM


def is_phone_life(words):
    """Whether a held phone's subcommand words end, re-point or power it off: read past leading wait
    words, then a device command's first word, or else the subcommand as the emulator's is read."""
    index = 0
    while index < len(words) and words[index].lower().startswith(WAIT_PREFIX):
        index += 1
    if index == len(words):
        return False
    first = words[index].lower()
    if first in DEVICE_COMMAND_SUBCOMMANDS:
        index = past_shell_options(words, index + 1) if first == SHELL_SUBCOMMAND else index + 1
        parts = words[index].split() if index < len(words) else []
        return bool(parts) and parts[0].lower() == PHONE_REBOOT
    subcommand = [word.lower() for word in words[index:index + 2]]
    return (subcommand[0] in PHONE_LIFE_SUBCOMMANDS or tuple(subcommand) in ADB_LIFE_PAIRS
            or (subcommand[0] == PHONE_REBOOT and len(subcommand) > 1))


def past_shell_options(words, index):
    """The index of the first word after `shell`'s options, which start at `index`; a lone `-`,
    where `getopt` stops, is skipped too."""
    while index < len(words) and words[index].startswith("-"):
        word = words[index]
        index += 1
        if word == OPTIONS_END:
            break
        if word.find(SHELL_VALUE_OPTION, 1) == len(word) - 1:
            index += 1
    return index


def names_pair(options, pairs):
    return any(options[ADB_SERVER_OPTION] == str(port) and options[ADB_SERIAL_OPTION] == serial for port, serial in pairs)


def emulator_rule(rest, has_emulator_slot):
    if len(rest) == 1 and rest[0].lower() in EMULATOR_READS:
        return None
    return EMULATOR_START if has_emulator_slot else EMULATOR_START_NO_SLOT


def avdmanager_rule(rest):
    return AVDMANAGER_POOL if any(word.lower() in AVDMANAGER_POOL_VERBS for word in rest) else None


def simctl_rule(rest, held, variable):
    if rest and rest[0].startswith("-"):
        return OPAQUE
    if not rest or rest[0].lower() in READING_SUBCOMMANDS:
        return None
    if rest[0].lower() in POOL_SUBCOMMANDS:
        return SIMCTL_POOL
    arguments = rest[1:]
    if not any(is_held(word, held, variable) for word in arguments):
        return SIMCTL_DEVICE
    if any(word.lower() in ANY_DEVICE_WORDS or (SIMULATOR_ID_SHAPE.fullmatch(word) and not is_held(word, held, variable))
           for word in arguments):
        return SIMCTL_DEVICE
    return None


def devicectl_rule(rest, held):
    """Reads run for any session; a `device` command only with one `--device` value, a held
    physical device's id."""
    if not rest:
        return None
    subcommand = rest[0].lower()
    if subcommand in DEVICECTL_READS:
        return None
    if subcommand != DEVICECTL_DEVICE:
        return DEVICECTL_OTHER
    if len(rest) > 1 and rest[1].lower() == DEVICECTL_DEVICE_READ:
        return None
    values = device_values(rest[1:])
    if values is None or len(values) != 1 or not is_one_of(values[0], held):
        return DEVICECTL_DEVICE_RULE
    return None


def device_values(arguments):
    """The values given as `--device <value>` or `--device=<value>`; None when the option has no
    value or is spelt any other way, a group of short options holding `d` included."""
    values = []
    for index, word in enumerate(arguments):
        lowered = word.lower()
        if word == DEVICE_OPTION:
            if index + 1 == len(arguments):
                return None
            values.append(arguments[index + 1])
        elif word.startswith(DEVICE_OPTION_JOINED):
            values.append(word[len(DEVICE_OPTION_JOINED):])
        elif lowered == DEVICE_OPTION or lowered.startswith(DEVICE_OPTION_JOINED) or is_short_device_option(lowered):
            return None
    return values


def is_short_device_option(lowered):
    """Whether a word is `-d` alone or in a group of short options, such as `-qd`, with or without
    a joined value."""
    if not lowered.startswith("-") or lowered.startswith("--"):
        return False
    return DEVICE_OPTION_SHORT_LETTER in lowered[1:].partition("=")[0]


def xcodebuild_rule(rest, held, variable):
    destinations = [rest[index + 1] if index + 1 < len(rest) else ""
                    for index, word in enumerate(rest) if word == DESTINATION_FLAG]
    if not destinations:
        return XCODEBUILD_TEST if any(word in TEST_ACTIONS for word in rest) else None
    if all(is_allowed_destination(destination, held, variable) for destination in destinations):
        return None
    return XCODEBUILD_DESTINATION


def is_allowed_destination(destination, held, variable):
    """Whether a destination names a held id, is generic, or is the Mac."""
    if destination.startswith(GENERIC_DESTINATION):
        return True
    for part in destination.split(","):
        key, _, value = part.strip().partition("=")
        if (key == "id" and is_held(value, held, variable)) or (key == "platform" and value.lower() == "macos"):
            return True
    return False


if __name__ == "__main__":
    sys.exit(main())
