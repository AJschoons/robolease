#!/usr/bin/python3
"""RoboLease's Claude Code hook script, run as `robolease_hook.py session-start` or `session-end`
with the harness's JSON payload on standard input. It reaches RoboLease only by running the `robolease`
command on PATH, and exits 0 whatever happens: a failed hook must not stop the session."""
import json
import os
import re
import subprocess
import sys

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
INHERIT_FLAG = "--inherit"
KEEP_FLAG = "--keep-pid-evidence"

AUTO_VARIABLE = "ROBOLEASE_AUTO"
AUTO_OFF = "off"
AUTO_FORCE = "force"
RUNTIME_VARIABLE = "ROBOLEASE_RUNTIME"
ENV_FILE_VARIABLE = "CLAUDE_ENV_FILE"
OWNER_VARIABLE = "ROBOLEASE_OWNER"
DEVICE_ID_VARIABLE = "ROBOLEASE_DEVICE_ID"

PS_TIMEOUT_SEAM = "_ROBOLEASE_HOOK_PS_TIMEOUT"
PS_TIMEOUT_SECONDS = 5
MOST_ANCESTORS_READ = 12
SESSION_COMMANDS = ("claude", "node")

ANCESTORS_CHECKED = 4
MOST_SUBFOLDERS_SCANNED = 4
MARKER_ENDINGS = (".xcodeproj", ".xcworkspace")
MARKER_NAME = "Package.swift"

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
- The device goes back to the pool, and is shut down, when this session ends; `/clear` and \
`/resume` keep it, booted, for the session that follows.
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
    if not wants_lease(folder):
        return
    try:
        is_switch = text_field(payload, "source") in SWITCHES
        result = subprocess.run(acquire_line(owner, folder, session_pid(), is_switch), stdin=subprocess.DEVNULL,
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
    """Whether this session end is a `/clear` or `/resume` in a folder where session start would
    lease, so the session that follows can inherit the device. Lists folders only: session end's
    time is short."""
    if text_field(payload, "reason") not in SWITCHES:
        return False
    folder = text_field(payload, "cwd") or os.getcwd()
    return NUL not in folder and wants_lease(os.path.abspath(folder))


def wants_lease(folder):
    auto = os.environ.get(AUTO_VARIABLE, "").lower()
    if auto == AUTO_OFF:
        return False
    return auto == AUTO_FORCE or is_ios_project(folder)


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
    emit(context(GRANTED_CONTEXT % dict(lease, device=device_words(lease))))


def usable_lease(printed):
    """The lease line as an object when its id, slot, runtime and owner are each in their form."""
    try:
        lease = json.loads(printed)
    except (ValueError, RecursionError):
        return None
    if not isinstance(lease, dict):
        return None
    slot = lease.get("slot")
    if not (isinstance(slot, int) and not isinstance(slot, bool) and slot >= 1):
        return None
    for key, form in (("device_id", DEVICE_ID_FORM), ("runtime", RUNTIME_FORM), ("owner", OWNER_FORM)):
        if not is_in_form(lease.get(key), form):
            return None
    return lease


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


# MARK: - Detection

def is_ios_project(folder):
    """Whether `folder` or one of its four nearest ancestors holds a marker, or it holds four or
    fewer visible subfolders and one of them does. A folder that cannot be listed ends the
    search as not a project."""
    entries = entries_of(folder)
    if entries is None:
        return False
    if has_marker(entries) or subfolder_has_marker(folder, entries):
        return True
    current = folder
    for _ in range(ANCESTORS_CHECKED):
        parent = os.path.dirname(current)
        if parent == current:
            return False
        current = parent
        entries = entries_of(current)
        if entries is None:
            return False
        if has_marker(entries):
            return True
    return False


def entries_of(folder):
    try:
        return os.listdir(folder)
    except OSError:
        return None


def has_marker(entries):
    return any(name.endswith(MARKER_ENDINGS) or name == MARKER_NAME for name in entries)


def subfolder_has_marker(folder, entries):
    """A subfolder that cannot be listed holds no marker."""
    subfolders = [os.path.join(folder, name) for name in entries
                  if not name.startswith(".") and os.path.isdir(os.path.join(folder, name))]
    if len(subfolders) > MOST_SUBFOLDERS_SCANNED:
        return False
    return any(has_marker(entries_of(subfolder) or []) for subfolder in subfolders)


# MARK: - The owner walk

def session_pid():
    """The pid of the nearest of the hook script's ancestors, at most 12 read, whose command name
    is on the session list; None when none is, or `ps` fails first."""
    pid = os.getppid()
    limit = float(os.environ.get(PS_TIMEOUT_SEAM, PS_TIMEOUT_SECONDS))
    for _ in range(MOST_ANCESTORS_READ):
        if pid <= 1:
            return None
        ancestor = parent_and_command(pid, limit)
        if ancestor is None:
            return None
        parent, command = ancestor
        if os.path.basename(command) in SESSION_COMMANDS:
            return pid
        pid = parent
    return None


def parent_and_command(pid, limit):
    """(parent pid, command) as `ps` prints them for `pid`, or None when it cannot say."""
    try:
        result = subprocess.run(["ps", "-o", "ppid=", "-o", "comm=", "-p", str(pid)], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=limit)
    except (OSError, subprocess.SubprocessError):
        return None
    parts = result.stdout.decode("utf-8", "replace").strip().split(None, 1)
    if result.returncode != 0 or len(parts) != 2 or not parts[0].isdigit():
        return None
    return int(parts[0]), parts[1]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
