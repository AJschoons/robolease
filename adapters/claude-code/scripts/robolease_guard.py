#!/usr/bin/python3
"""RoboLease's guard for Claude Code: a `PreToolUse` hook, run as `robolease_guard.py` with the
harness's JSON payload on standard input. It refuses a command aimed at a simulator or a physical
device the session does not hold by printing a deny decision, and allows one by printing nothing. It reaches
RoboLease only by running `robolease status --json` from PATH, and exits 0 whatever happens."""
import json
import os
import re
import shlex
import subprocess
import sys
from collections import namedtuple

COMMAND = "robolease"
SHELL_TOOL = "Bash"
HOOK_EVENT_NAME = "PreToolUse"

SWITCH_VARIABLE = "ROBOLEASE_GUARD"
SWITCH_OFF = "off"
STATUS_TIMEOUT_SEAM = "_ROBOLEASE_GUARD_STATUS_TIMEOUT"
STATUS_TIMEOUT_SECONDS = 10
NO_POOL = 4
LEASED = "leased"
PHYSICAL_KIND = "ios-device"

# The same forms as the session-start hook's: only text inside them reaches a reason.
DEVICE_ID_FORM = re.compile(r"[A-Za-z0-9-]{1,64}")
OWNER_FORM = re.compile(r"[A-Za-z0-9._:-]{1,128}")
SIMULATOR_ID_SHAPE = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")

JUDGED_TOOL_WORDS = ("simctl", "devicectl", "xcodebuild", "simulator", "robolease-admin")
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
OPAQUE = "the command runs text the guard cannot read, and that text names a simulator or device tool."
TOOL_INPUT = "the simulator tool must name a device this session holds as its `udid`."
DEVICECTL_DEVICE_RULE = "an `xcrun devicectl device` command must name a physical device this session holds, \
once, as `--device <id>`, and carry no other single-dash word holding `d`, since `devicectl` may read it as `-d`."
DEVICECTL_OTHER = "`xcrun devicectl` runs only `list`, `help`, `device info` and `device` commands aimed at \
a physical device this session holds, with no option before the subcommand."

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
    lowered = command.lower()
    return any(word in lowered for word in JUDGED_TOOL_WORDS)


def judge_command(command, payload):
    """The reason to refuse `command`, or None to allow it."""
    if not names_a_judged_tool(command):
        return None
    held = held_ids(payload)
    if held is NO_POOL:
        return None
    rule = refusal_rule(command, held)
    return None if rule is None else reason_for(rule, held, owner_of(payload))


def judge_tool_input(tool_input, payload):
    """The reason to refuse a simulator tool's input, or None to allow it; an input with no `udid`
    and no `device` is allowed before anything is read."""
    if "udid" not in tool_input and "device" not in tool_input:
        return None
    held = held_ids(payload)
    if held is NO_POOL:
        return None
    if "device" not in tool_input and is_held(tool_input.get("udid"), held.simulators):
        return None
    return reason_for(TOOL_INPUT, held, owner_of(payload))


def reason_for(rule, held, owner):
    if held.simulators or held.physical:
        instead = simulators_held(held.simulators) + physical_held(held.physical)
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


# MARK: - What the session holds

def owner_of(payload):
    owner = payload.get("session_id")
    return owner if is_in_form(owner, OWNER_FORM) else None


def is_in_form(value, form):
    return isinstance(value, str) and form.fullmatch(value) is not None


Held = namedtuple("Held", "simulators physical")
NOTHING_HELD = Held((), ())


def held_ids(payload):
    """NO_POOL when `robolease status` exits 4; else the device ids, in their form, of the slots it
    shows leased to the payload's session, sorted, physical devices apart from simulators; a slot
    with no `kind` is a simulator. Nothing held when it cannot say."""
    status, printed = run_status()
    if status == NO_POOL:
        return NO_POOL
    owner = owner_of(payload)
    if status != 0 or owner is None:
        return NOTHING_HELD
    try:
        report = json.loads(printed)
    except (ValueError, RecursionError):
        return NOTHING_HELD
    slots = report.get("slots") if isinstance(report, dict) else None
    if not isinstance(slots, list):
        return NOTHING_HELD
    leased = [slot for slot in slots
              if isinstance(slot, dict) and slot.get("owner") == owner and slot.get("state") == LEASED
              and is_in_form(slot.get("device_id"), DEVICE_ID_FORM)]
    return Held(tuple(sorted({slot["device_id"] for slot in leased if slot.get("kind") != PHYSICAL_KIND})),
                tuple(sorted({slot["device_id"] for slot in leased if slot.get("kind") == PHYSICAL_KIND})))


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


def is_held(word, ids):
    """Whether `word` names one of `ids`: one in either letter case, or the device variable while
    there is one."""
    if not isinstance(word, str):
        return False
    return is_one_of(word, ids) or (bool(ids) and word in DEVICE_VARIABLE_WORDS)


def is_one_of(word, ids):
    return word.lower() in (device.lower() for device in ids)


# MARK: - The command text

def refusal_rule(command, held):
    """The rule that refuses `command`, or None when every segment is allowed. A here-document body
    that is only data is not judged; the rest of the command is."""
    rest = without_data_body(command)
    text = (command if rest is None else rest).replace("\\\n", "")
    words = readable_words(text)
    if words is None:
        return OPAQUE if mentions_judged_tool(text) else None
    for segment in segments(words):
        rule = segment_rule(segment, held) or segment_rule(before_comment(segment), held)
        if rule is not None:
            return rule
    return None


def readable_words(text):
    """The words of `text`, or None when the guard cannot read it."""
    is_opaque = any(mark in text for mark in OPAQUE_MARKS) or LITERAL_PUNCTUATION.search(text) is not None
    return None if is_opaque else split_words(text)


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


def mentions_judged_tool(text):
    lowered = text.lower()
    return ("simctl" in lowered or "devicectl" in lowered or "robolease-admin" in lowered
            or ("xcodebuild" in lowered and ("-destination" in lowered or "test" in lowered))
            or (any(killer in lowered for killer in KILLERS) and "simulator" in lowered))


def command_name(word):
    return os.path.basename(word).lower()


def segment_rule(words, held):
    """The rule that refuses one segment, or None."""
    index = 0
    while index < len(words) and (ASSIGNMENT.match(words[index]) or command_name(words[index]) in WRAPPERS):
        if command_name(words[index]) in WRAPPERS and index + 1 < len(words) and words[index + 1].startswith("-"):
            return opaque_rule(words)
        index += 1
    if index == len(words):
        return None
    name, rest = command_name(words[index]), words[index + 1:]
    if name in OPAQUE_COMMANDS:
        return opaque_rule(words)
    if name == "simctl":
        return simctl_rule(rest, held.simulators)
    if name == "devicectl":
        return devicectl_rule(rest, held.physical)
    if name == "xcodebuild":
        return xcodebuild_rule(rest, held.simulators + held.physical)
    if name in KILLERS:
        return KILL if any("simulator" in word.lower() for word in rest) else None
    if name == "robolease-admin":
        return ADMIN
    return None


def opaque_rule(words):
    return OPAQUE if mentions_judged_tool(" ".join(words)) else None


def simctl_rule(rest, held):
    if rest and rest[0].startswith("-"):
        return OPAQUE
    if not rest or rest[0].lower() in READING_SUBCOMMANDS:
        return None
    if rest[0].lower() in POOL_SUBCOMMANDS:
        return SIMCTL_POOL
    arguments = rest[1:]
    if not any(is_held(word, held) for word in arguments):
        return SIMCTL_DEVICE
    if any(word.lower() in ANY_DEVICE_WORDS or (SIMULATOR_ID_SHAPE.fullmatch(word) and not is_held(word, held))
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


def xcodebuild_rule(rest, held):
    destinations = [rest[index + 1] if index + 1 < len(rest) else ""
                    for index, word in enumerate(rest) if word == DESTINATION_FLAG]
    if not destinations:
        return XCODEBUILD_TEST if any(word in TEST_ACTIONS for word in rest) else None
    if all(is_allowed_destination(destination, held) for destination in destinations):
        return None
    return XCODEBUILD_DESTINATION


def is_allowed_destination(destination, held):
    """Whether a destination names a held id, is generic, or is the Mac."""
    if destination.startswith(GENERIC_DESTINATION):
        return True
    for part in destination.split(","):
        key, _, value = part.strip().partition("=")
        if (key == "id" and is_held(value, held)) or (key == "platform" and value.lower() == "macos"):
            return True
    return False


if __name__ == "__main__":
    sys.exit(main())
