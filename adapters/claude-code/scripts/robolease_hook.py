#!/usr/bin/python3
"""RoboLease's Claude Code hook script, run as `robolease_hook.py session-start` or `session-end`
with the harness's JSON payload on standard input. A session start leases nothing unless
`ROBOLEASE_AUTO` is `force`, or a `/clear` or `/resume` start finds a simulator lease its process
held to take over; a start after compaction names the simulator the session already holds, and any
other start prints nothing. It reaches RoboLease only by running the `robolease` command on PATH, and
exits 0 whatever happens: a failed hook must not stop the session."""
import json
import os
import re
import subprocess
import sys

try:
    from robolease_walk import session_pid
except Exception:
    def session_pid():
        """A walk file that is missing, does not compile or raises: no session process is found."""
        return None

COMMAND = "robolease"
SESSION_START = "session-start"
SESSION_END = "session-end"
HOOK_EVENT_NAME = "SessionStart"

# The harness gives session end 1.5 seconds; the release runs on detached after this wait.
END_WAIT_SEAM = "_ROBOLEASE_HOOK_END_WAIT"
END_WAIT_SECONDS = 1

# The `reason` of a session end and the `source` of a session start when `/clear` or `/resume`
# switches the session id in the same process.
SWITCHES = ("clear", "resume")
# The `source` of a session start after compaction, which keeps the session id and its lease.
COMPACT = "compact"
INHERIT_FLAG = "--inherit"
KEEP_FLAG = "--keep-pid-evidence"

AUTO_VARIABLE = "ROBOLEASE_AUTO"
AUTO_OFF = "off"
AUTO_FORCE = "force"
RUNTIME_VARIABLE = "ROBOLEASE_RUNTIME"
ENV_FILE_VARIABLE = "CLAUDE_ENV_FILE"
OWNER_VARIABLE = "ROBOLEASE_OWNER"
DEVICE_ID_VARIABLE = "ROBOLEASE_DEVICE_ID"

STATUS_TIMEOUT_SEAM = "_ROBOLEASE_HOOK_STATUS_TIMEOUT"
STATUS_TIMEOUT_SECONDS = 10
SIMULATOR_KIND = "ios-simulator"
LEASED = "leased"
PID_EVIDENCE = "pid"

GRANTED = 0
EXHAUSTED = 3

# The forms bound what lease text may reach the agent; they do not make a text harmless.
DEVICE_ID_FORM = re.compile(r"[A-Za-z0-9-]{1,64}")
RUNTIME_FORM = re.compile(r"[A-Za-z0-9 ._-]{1,64}")
OWNER_FORM = re.compile(r"[A-Za-z0-9._:-]{1,128}")
NAME_FORM = re.compile(r"[A-Za-z0-9 ._-]{1,64}")

GRANTED_CONTEXT = """## RoboLease: this session holds an iOS simulator

This session holds the pool device %(device)s, slot %(slot)d, runtime %(runtime)s, leased to \
owner %(owner)s. Its device id is %(device_id)s.

- Aim every tool at that id: it is the device argument of `xcrun simctl`, \
`-destination id=%(device_id)s` for `xcodebuild`, and the value of `$ROBOLEASE_DEVICE_ID`.
- Use no other device, and never name `booted` or `all` as a device.
- The device goes back to the pool, and is shut down, when this session ends.
- `robolease rules` prints the full rules."""

# After compaction the hook cannot tell whether the session's shell ever received the device id.
COMPACT_CONTEXT = """## RoboLease: this session holds an iOS simulator

This session holds the pool device %(device)s, slot %(slot)d, runtime %(runtime)s, leased to \
owner %(owner)s. Its device id is %(device_id)s.

- Aim every tool at that id, written out: it is the device argument of `xcrun simctl`, and \
`-destination id=%(device_id)s` for `xcodebuild`.
- Use no other device, and never name `booted` or `all` as a device.
- The device goes back to the pool, and is shut down, when this session ends.
- `robolease rules` prints the full rules."""

EXHAUSTED_CONTEXT = """## RoboLease: no iOS simulator for this session

The device pool had no device free for this session. Use no simulator: do not boot, create or \
run one, and tell the person that no pool device was free. `robolease rules` prints the rules."""

FAILED_MESSAGE = "RoboLease leased no device for this session: robolease acquire exited %d."
UNREADABLE_LEASE_MESSAGE = "RoboLease leased a device for this session but could not read the lease, so the \
session was not told which device it is; robolease status shows it."
NOT_FOUND_MESSAGE = "RoboLease leased no device for this session: the robolease command was not found on PATH."
EXHAUSTED_MESSAGE = "RoboLease: no pool simulator was free for this session, so it has none."
UNREADABLE_MESSAGE = "RoboLease leased no device for this session: its session id or folder holds a NUL."
NUL = "\0"


def main(argv):
    try:
        if argv == [SESSION_START]:
            session_start(read_payload())
        elif argv == [SESSION_END]:
            session_end(read_payload())
    except Exception:
        pass
    return 0


def read_payload():
    """The payload object on standard input, or None when there is none."""
    if sys.stdin is None:
        return None
    try:
        document = json.loads(sys.stdin.buffer.read())
    except (ValueError, RecursionError):
        return None
    return document if isinstance(document, dict) else None


def text_field(payload, key):
    """The payload's `key` when it is a string that is not empty, else None."""
    value = payload.get(key)
    return value if isinstance(value, str) and value else None


def session_start(payload):
    owner = None if payload is None else text_field(payload, "session_id")
    if owner is None:
        return
    if NUL in owner:
        emit({"systemMessage": UNREADABLE_MESSAGE})
        return
    append_exports([(OWNER_VARIABLE, owner, OWNER_FORM)])
    folder = text_field(payload, "cwd") or os.getcwd()
    if NUL in folder:
        emit({"systemMessage": UNREADABLE_MESSAGE})
        return
    folder = os.path.abspath(folder)
    auto = auto_value()
    if auto == AUTO_OFF:
        return
    source = text_field(payload, "source")
    if auto != AUTO_FORCE and source == COMPACT:
        held = held_simulator(owner)
        if held is not None:
            emit(lease_context(COMPACT_CONTEXT, held))
            return
    is_switch = source in SWITCHES
    pid = session_pid() if auto == AUTO_FORCE or is_switch else None
    if auto != AUTO_FORCE and not (pid is not None and has_lease_to_take_over(pid)):
        return
    try:
        result = subprocess.run(acquire_line(owner, folder, pid, is_switch), stdin=subprocess.DEVNULL,
                                capture_output=True)
    except OSError:
        emit({"systemMessage": NOT_FOUND_MESSAGE})
        return
    sys.stderr.write(result.stderr.decode("utf-8", "replace"))
    sys.stderr.flush()
    respond(result.returncode, result.stdout.decode("utf-8", "replace"))


def session_end(payload):
    """Starts the session's release in a session of its own, with no stream of the hook's, and
    waits for it at most the end wait; the release finishes on its own after that."""
    owner = None if payload is None else text_field(payload, "session_id")
    if owner is None or NUL in owner:
        return
    argv = [COMMAND, "release", "--owner", owner]
    if hands_device_on(payload):
        argv.append(KEEP_FLAG)
    try:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return
    try:
        child.wait(timeout=float(os.environ.get(END_WAIT_SEAM, END_WAIT_SECONDS)))
    except subprocess.TimeoutExpired:
        pass


def hands_device_on(payload):
    """Whether this session end is a `/clear` or `/resume` with leasing not turned off, so the
    session that follows can inherit the device."""
    return text_field(payload, "reason") in SWITCHES and auto_value() != AUTO_OFF


def has_lease_to_take_over(pid):
    """Whether `robolease status --json` shows an ordinary simulator slot leased with pid evidence
    for `pid`, its device id and owner in their forms; False when the report cannot be read."""
    return any(is_lease_to_take_over(slot, pid) for slot in status_slots())


def held_simulator(owner):
    """The lowest-slot simulator lease `owner` holds in `robolease status --json`, with its slot,
    device id, runtime and owner in their forms; None when there is none or the report cannot be read."""
    held = [slot for slot in status_slots() if is_held_simulator(slot, owner)]
    return min(held, key=lambda slot: slot["slot"]) if held else None


def status_slots():
    """The `slots` list of `robolease status --json`, or an empty list when it cannot be read in time."""
    try:
        result = subprocess.run([COMMAND, "status", "--json"], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=float(os.environ.get(STATUS_TIMEOUT_SEAM, STATUS_TIMEOUT_SECONDS)))
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    try:
        report = json.loads(result.stdout)
    except (ValueError, RecursionError):
        return []
    slots = report.get("slots") if isinstance(report, dict) else None
    return slots if isinstance(slots, list) else []


def is_held_simulator(slot, owner):
    return (isinstance(slot, dict) and slot.get("kind", SIMULATOR_KIND) == SIMULATOR_KIND
            and slot.get("state") == LEASED and slot.get("owner") == owner and is_usable_lease(slot))


def is_lease_to_take_over(slot, pid):
    if not isinstance(slot, dict):
        return False
    evidence = slot.get("evidence")
    if not isinstance(evidence, dict):
        return False
    recorded = evidence.get("pid")
    return (slot.get("kind", SIMULATOR_KIND) == SIMULATOR_KIND and slot.get("on_request") is not True
            and slot.get("state") == LEASED and evidence.get("type") == PID_EVIDENCE
            and isinstance(recorded, int) and not isinstance(recorded, bool) and recorded == pid
            and is_in_form(slot.get("device_id"), DEVICE_ID_FORM) and is_in_form(slot.get("owner"), OWNER_FORM))


def auto_value():
    return os.environ.get(AUTO_VARIABLE, "").lower()


def acquire_line(owner, folder, pid, is_switch):
    """`acquire`'s line; after a `/clear` or `/resume` it inherits the leases the session process
    held under its last id, which takes a pid to match."""
    argv = [COMMAND, "acquire", "--owner", owner, "--cwd", folder]
    if pid is not None:
        argv.extend(["--owner-pid", str(pid)])
        if is_switch:
            argv.append(INHERIT_FLAG)
    runtime = os.environ.get(RUNTIME_VARIABLE)
    if runtime:
        argv.extend(["--runtime", runtime])
    return argv


def respond(status, printed):
    """What session start returns for `acquire`'s exit status and lease line."""
    if status == EXHAUSTED:
        emit(dict(context(EXHAUSTED_CONTEXT), systemMessage=EXHAUSTED_MESSAGE))
        return
    if status != GRANTED:
        emit({"systemMessage": FAILED_MESSAGE % status})
        return
    lease = usable_lease(printed)
    if lease is None:
        emit({"systemMessage": UNREADABLE_LEASE_MESSAGE})
        return
    append_exports([(DEVICE_ID_VARIABLE, lease["device_id"], DEVICE_ID_FORM)])
    emit(lease_context(GRANTED_CONTEXT, lease))


def lease_context(template, lease):
    return context(template % dict(lease, device=device_words(lease)))


def usable_lease(printed):
    """The lease line as an object when its id, slot, runtime and owner are each in their form."""
    try:
        lease = json.loads(printed)
    except (ValueError, RecursionError):
        return None
    return lease if is_usable_lease(lease) else None


def is_usable_lease(lease):
    """Whether a lease object's slot is a positive integer and its id, runtime and owner are each in their form."""
    if not isinstance(lease, dict):
        return False
    slot = lease.get("slot")
    if not (isinstance(slot, int) and not isinstance(slot, bool) and slot >= 1):
        return False
    return all(is_in_form(lease.get(key), form)
               for key, form in (("device_id", DEVICE_ID_FORM), ("runtime", RUNTIME_FORM), ("owner", OWNER_FORM)))


def is_in_form(value, form):
    return isinstance(value, str) and form.fullmatch(value) is not None


def device_words(lease):
    """The device's name when it is in its form; a name outside it is left out."""
    name = lease.get("name")
    return "'%s'" % name if is_in_form(name, NAME_FORM) else "(name not shown)"


def context(text):
    return {"hookSpecificOutput": {"hookEventName": HOOK_EVENT_NAME, "additionalContext": text}}


def emit(document):
    sys.stdout.write(json.dumps(document) + "\n")


def append_exports(variables):
    """Appends an `export` line per (name, value, form) whose value is in its form, to the
    environment file the harness names, after a newline when the file's last line has none. A file
    that cannot be appended to is skipped."""
    path = os.environ.get(ENV_FILE_VARIABLE)
    if not path:
        return
    lines = "".join("export %s=%s\n" % (name, value) for name, value, form in variables if is_in_form(value, form))
    if not lines:
        return
    try:
        with open(path, "ab+") as env_file:
            env_file.write(newline_owed(env_file) + lines.encode("utf-8"))
    except OSError:
        pass


def newline_owed(env_file):
    """A newline when the open file is not empty and does not end in one, else nothing."""
    size = env_file.seek(0, os.SEEK_END)
    if size == 0:
        return b""
    env_file.seek(size - 1)
    return b"" if env_file.read(1) == b"\n" else b"\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
