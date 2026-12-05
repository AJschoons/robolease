#!/usr/bin/python3
"""A fake Android SDK for the lease suites, and the controller a test drives it with.

`FakeAndroid` lays out `<sdk>/emulator/emulator` and `<sdk>/platform-tools/adb`, two shell
wrappers that run this file with the fake's control directory baked in, so neither depends on
the environment the tool passes it. Every call either receives is appended to `calls.jsonl` in
the control directory, with its arguments, the Android variables of its environment, and its pid.

The fake `emulator`:

- `-list-avds` prints `avds.txt`, as the real one prints one AVD name per line; it can be made to
  exit non-zero (`list-avds.exit`), to wait on a block (`list-avds.block`) or to answer late.
- with `-avd NAME -port P`, it prints `EMULATOR_SAID` on standard output and
  `EMULATOR_COMPLAINED` on standard error, then either exits at once with the code the test set
  (`exit_at_once`, or `exit_at_once_on` for one console port), or stays alive as a real process
  holding a lock on `emulators/<pid>.alive` and registered as `emulators/<P>.json` (its pid, the
  AVD, and the `ANDROID_ADB_SERVER_PORT` it was given), until an `emu kill` reaches it through the
  fake `adb` or a signal ends it. It records
  how it ended in `ended.jsonl`: `emu kill`, or the name of a signal it can catch (`SIGTERM`,
  `SIGINT`, `SIGHUP`), as a real emulator could save on those; `SIGKILL` leaves no record. Before
  Python starts, its wrapper appends its pid to `launched.txt` (a start the test did not make
  itself) and writes the start time `FakePs` reports for its pid (`EMULATOR_STARTED` unless the
  test set another, none after `start_time_unreadable`, which it marks instead), so the tool can
  read it as `ps` would; `FakePs.wait_for_launches` keeps `ps` from answering before it has. After
  `kill_caller_at_next_start`, the next such wrapper first sends `SIGKILL` to its parent, the
  command that launched it, so that command dies before it can record the emulator's pid.

The fake `adb` takes `-P <port>` and `-s <serial>` before its command and answers `start-server`,
`kill-server`, D8's three `shell` calls (`getprop sys.boot_completed`, `getprop
ro.boot.qemu.avd_name`, `touch /sdcard/Download/.robolease-started`), `emu avd snapshot save
default_boot`, `emu avd name` (the AVD, then `OK`, as the console answers) and `emu kill`; anything
else is exit 1. A `shell` or `emu` call reaches an emulator
only as the real one would: `-s emulator-<P>` naming a live fake emulator on console port P whose
`ANDROID_ADB_SERVER_PORT` equals `-P`; otherwise it is exit 1, device not found. Each operation
can be made to exit non-zero (`<operation>.exit`, or `<operation>.exits` by call), to wait on a
block (`<operation>.block`), to answer late (`<operation>.sleep`) or to answer other text
(`<operation>.answers`, by call, the last repeated). By default `sys.boot_completed` prints `1`, and
`ro.boot.qemu.avd_name` and `emu avd name` the AVD the emulator was started with.

A test never runs the real SDK: the tool finds these by `ANDROID_HOME`, `ANDROID_SDK_ROOT` or
`~/Library/Android/sdk` under the scratch home, and nothing here is put on `PATH`.
"""
import fcntl
import json
import os
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

CALLS = "calls.jsonl"
AVDS = "avds.txt"
EMULATORS = "emulators"
ENDED = "ended.jsonl"
LAUNCHED = "launched.txt"
CATCHABLE_ENDINGS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
STARTED_TEXT = "emulator-started"
AT_ONCE = "emulator.exit"
AT_ONCE_ON_PORT = "emulator-%s.exit"
START_UNREADABLE = "emulator.start-unreadable"
KILL_IGNORED = "emu-kill.ignored"
# One-shot: the next emulator the tool starts kills its caller with `SIGKILL` before its start time
# can be read, then stays alive unrecorded (011's D17, L3).
KILLS_CALLER = "emulator.kills-caller"
GIVEN_VARIABLE = "FAKE_ANDROID_GIVEN"
GIVEN_LOG_VARIABLE = "FAKE_ANDROID_LOG"
POLL_SECONDS = 0.02
REGISTER_TIMEOUT = 10

# What `ps -o lstart=` reports for a fake emulator's pid: the Formats lease's `started`.
EMULATOR_STARTED = "Sun Nov 29 10:00:00 2026"
# Printed by the fakes so a test can tell whether anything they printed reached the tool's output.
EMULATOR_SAID = "fake-emulator-said-Qx7"
EMULATOR_COMPLAINED = "fake-emulator-complained-Kd3"
ADB_SAID = "fake-adb-said-Wv9"
WATCHED_VARIABLES = ("ANDROID_ADB_SERVER_PORT", "ANDROID_SERIAL", "ANDROID_AVD_HOME", "ANDROID_HOME",
                     "ANDROID_SDK_ROOT")

LIST_AVDS = "list-avds"
START_SERVER = "start-server"
KILL_SERVER = "kill-server"
BOOT_COMPLETED = "boot-completed"
AVD_NAME = "avd-name"
STORAGE = "storage"
SNAPSHOT_SAVE = "snapshot-save"
EMU_KILL = "emu-kill"
EMU_AVD_NAME = "emu-avd-name"
SHELL_OPERATIONS = {
    ("getprop", "sys.boot_completed"): BOOT_COMPLETED,
    ("getprop", "ro.boot.qemu.avd_name"): AVD_NAME,
    ("touch", "/sdcard/Download/.robolease-started"): STORAGE,
}
EMU_OPERATIONS = {
    ("avd", "snapshot", "save", "default_boot"): SNAPSHOT_SAVE,
    ("avd", "name"): EMU_AVD_NAME,
    ("kill",): EMU_KILL,
}
POLLS = (BOOT_COMPLETED, AVD_NAME, STORAGE)
SERIAL_PREFIX = "emulator-"


# MARK: - Both tools

def record(control, entry):
    entry["at"] = time.time()
    with open(str(control / CALLS), "a", encoding="utf-8") as calls:
        calls.write(json.dumps(entry) + "\n")


def recorded(control):
    path = control / CALLS
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def watched_environment():
    return {name: os.environ.get(name) for name in WATCHED_VARIABLES}


def hold(control, operation):
    """Waits while `<operation>.block` exists, having written `<operation>.waiting`."""
    block = control / ("%s.block" % operation)
    if block.exists():
        (control / ("%s.waiting" % operation)).write_text("", encoding="utf-8")
        while block.exists():
            time.sleep(POLL_SECONDS)


def answer_late(control, operation):
    delay = control / ("%s.sleep" % operation)
    if delay.exists():
        time.sleep(float(delay.read_text(encoding="utf-8")))


def calls_to(control, operation):
    """How many calls to `operation` are recorded, this one included."""
    return sum(1 for call in recorded(control) if call.get("operation") == operation)


def by_call(control, operation, suffix, default):
    """This call's entry in `<operation>.<suffix>`, a JSON list read by the call's position, the
    last entry repeated; `default` when there is no such file."""
    sequence = control / ("%s.%s" % (operation, suffix))
    if not sequence.exists():
        return default
    values = json.loads(sequence.read_text(encoding="utf-8"))
    return values[min(calls_to(control, operation) - 1, len(values) - 1)]


def exit_code(control, operation):
    single = control / ("%s.exit" % operation)
    default = int(single.read_text(encoding="utf-8")) if single.exists() else 0
    return int(by_call(control, operation, "exits", default))


def write_whole(path, document):
    partial = Path(str(path) + ".partial")
    partial.write_text(json.dumps(document), encoding="utf-8")
    os.replace(str(partial), str(path))


def is_alive(control, pid):
    """True while the fake emulator `pid` holds the lock on its `.alive` file: the lock goes when
    the process ends, however it ends, so a zombie or a reused pid never reads as alive."""
    path = control / EMULATORS / ("%d.alive" % pid)
    if not path.exists():
        return False
    with open(str(path), "a") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            return True
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return False


# MARK: - The fake emulator

def value_after(argv, flag):
    if flag in argv and argv.index(flag) + 1 < len(argv):
        return argv[argv.index(flag) + 1]
    return None


def emulator(control, argv):
    is_listing = argv == ["-list-avds"]
    record(control, {"tool": "emulator", "argv": argv, "operation": LIST_AVDS if is_listing else "start",
                     "env": watched_environment(), "pid": os.getpid(), "session": os.getsid(0),
                     "given": os.environ.get(GIVEN_VARIABLE) == "1"})
    if is_listing:
        hold(control, LIST_AVDS)
        answer_late(control, LIST_AVDS)
        code = exit_code(control, LIST_AVDS)
        if code == 0:
            sys.stdout.write((control / AVDS).read_text(encoding="utf-8"))
        return code
    avd, port = value_after(argv, "-avd"), value_after(argv, "-port")
    if avd is None or port is None:
        sys.stderr.write("fake emulator: unsupported call %r\n" % (argv,))
        return 1
    sys.stdout.write(EMULATOR_SAID + "\n")
    sys.stdout.flush()
    sys.stderr.write(EMULATOR_COMPLAINED + "\n")
    sys.stderr.flush()
    on_port = control / (AT_ONCE_ON_PORT % port)
    if on_port.exists():
        return int(on_port.read_text(encoding="utf-8"))
    if (control / AT_ONCE).exists():
        return int((control / AT_ONCE).read_text(encoding="utf-8"))
    return stay_alive(control, avd, port)


def note_ending(control, pid, by):
    with open(str(control / ENDED), "a", encoding="utf-8") as ended:
        ended.write(json.dumps({"pid": pid, "by": by}) + "\n")


def end_on_catchable_signals(control, pid):
    """A `SIGTERM`, `SIGINT` or `SIGHUP` ends the fake as it would a real emulator, recorded by name
    so a test can tell it from `SIGKILL`, which no process can catch."""
    def end(number, _frame):
        note_ending(control, pid, signal.Signals(number).name)
        os._exit(128 + number)
    for number in CATCHABLE_ENDINGS:
        signal.signal(number, end)


def stay_alive(control, avd, port):
    pid = os.getpid()
    end_on_catchable_signals(control, pid)
    alive = open(str(control / EMULATORS / ("%d.alive" % pid)), "w")
    fcntl.flock(alive.fileno(), fcntl.LOCK_EX)
    kill = control / EMULATORS / ("%s.kill" % port)
    if kill.exists():
        kill.unlink()
    write_whole(control / EMULATORS / ("%s.json" % port),
                {"pid": pid, "avd": avd, "console_port": port,
                 "adb_server_port": os.environ.get("ANDROID_ADB_SERVER_PORT")})
    while not kill.exists():
        time.sleep(POLL_SECONDS)
    note_ending(control, pid, EMU_KILL)
    kill.unlink()
    return 0


# MARK: - The fake adb

def parse_adb(argv):
    """(server port, serial, command, well formed): `-P` and `-s` before the command, in any order."""
    port = serial = None
    rest = list(argv)
    while rest and rest[0].startswith("-"):
        flag = rest.pop(0)
        if flag not in ("-P", "-s") or not rest:
            return port, serial, rest, False
        value = rest.pop(0)
        if flag == "-P":
            port = value
        else:
            serial = value
    return port, serial, rest, True


def words_of(command):
    """`shell` and `emu` join their arguments with spaces, as the real `adb` does."""
    if command[:1] in (["shell"], ["emu"]):
        return command[:1] + " ".join(command[1:]).split()
    return list(command)


def operation_of(words):
    if words in (["start-server"], ["kill-server"]):
        return words[0]
    if words[:1] == ["shell"]:
        return SHELL_OPERATIONS.get(tuple(words[1:]))
    if words[:1] == ["emu"]:
        return EMU_OPERATIONS.get(tuple(words[1:]))
    return None


def emulator_on(control, serial, port):
    """The registry entry of the live fake emulator `serial` names, when it is behind server `port`."""
    if serial is None or not serial.startswith(SERIAL_PREFIX):
        return None
    entry_path = control / EMULATORS / ("%s.json" % serial[len(SERIAL_PREFIX):])
    if not entry_path.exists():
        return None
    entry = json.loads(entry_path.read_text(encoding="utf-8"))
    if not is_alive(control, entry["pid"]) or entry["adb_server_port"] != port:
        return None
    return entry


def adb(control, argv):
    port, serial, command, is_well_formed = parse_adb(argv)
    words = words_of(command)
    operation = operation_of(words) if is_well_formed else None
    record(control, {"tool": "adb", "argv": argv, "port": port, "serial": serial, "command": words,
                     "operation": operation, "env": watched_environment(), "pid": os.getpid()})
    if operation is None:
        sys.stderr.write("fake adb: unsupported call %r\n" % (argv,))
        return 1
    hold(control, operation)
    answer_late(control, operation)
    code = exit_code(control, operation)
    if operation in (START_SERVER, KILL_SERVER):
        sys.stdout.write(ADB_SAID + "\n")
        sys.stderr.write(ADB_SAID + "\n")
        return code
    if code != 0:
        sys.stderr.write("fake adb: failing %s\n" % operation)
        return code
    device = emulator_on(control, serial, port)
    if device is None:
        sys.stderr.write("error: device not found\n")
        return 1
    if operation == BOOT_COMPLETED:
        sys.stdout.write("%s\n" % by_call(control, operation, "answers", "1"))
    elif operation == AVD_NAME:
        sys.stdout.write("%s\n" % by_call(control, operation, "answers", device["avd"]))
    elif operation == EMU_AVD_NAME:
        # As the emulator console answers `avd name`: the AVD, then `OK`.
        sys.stdout.write("%s\nOK\n" % by_call(control, operation, "answers", device["avd"]))
    elif operation == SNAPSHOT_SAVE:
        sys.stdout.write("OK %s\n" % ADB_SAID)
    elif operation == EMU_KILL:
        if not (control / KILL_IGNORED).exists():
            (control / EMULATORS / ("%s.kill" % device["console_port"])).write_text("", encoding="utf-8")
        sys.stdout.write("OK: killing emulator, bye bye %s\n" % ADB_SAID)
    return 0


# MARK: - The test's side

def write_decoy(path, record_path):
    """An executable at `path` that appends its own path and arguments to `record_path` and exits
    1: a tool the command must never run."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('#!/bin/sh\nprintf "%%s %%s\\n" "$0" "$*" >> %s\nexit 1\n' % shlex.quote(str(record_path)),
                      encoding="utf-8")
    target.chmod(0o755)
    return target


class FakeAndroid:
    """Where the fake SDK lives, what its two tools answer, and what they were asked."""

    def __init__(self, scratch, ps_control, sdk=None):
        self.control = Path(scratch) / "fake-android"
        self.sdk = Path(scratch) / "android-sdk" if sdk is None else Path(sdk)
        self.ps_control = Path(ps_control)
        (self.control / EMULATORS).mkdir(parents=True)
        (self.sdk / "emulator").mkdir(parents=True)
        (self.sdk / "platform-tools").mkdir(parents=True)
        self.set_emulator_started(EMULATOR_STARTED)
        self.set_avds()
        here = shlex.quote(str(Path(__file__).resolve()))
        control = shlex.quote(str(self.control))
        starts = shlex.quote(str(self.ps_control / "starts")) + '/"$$"'
        self._write_wrapper(self.emulator_path, (
            '#!/bin/sh\n'
            'if [ "$#" -ne 1 ] || [ "$1" != "-list-avds" ]; then\n'
            '  if [ "${%(given)s:-}" != 1 ]; then\n'
            '    echo "$$" >> %(control)s/%(launched)s\n'
            '    if [ -e %(control)s/%(kills_caller)s ]; then\n'
            '      rm -f %(control)s/%(kills_caller)s\n'
            '      kill -9 "$PPID"\n'
            '    fi\n'
            '  fi\n'
            '  if [ ! -e %(control)s/%(unreadable)s ]; then\n'
            '    cat %(control)s/%(started)s > %(starts)s.partial\n'
            '    mv %(starts)s.partial %(starts)s\n'
            '  else\n'
            '    : > %(starts)s.unreadable\n'
            '  fi\n'
            'fi\n'
            'exec /usr/bin/python3 %(here)s %(control)s emulator "$@"\n'
        ) % {"control": control, "unreadable": START_UNREADABLE, "started": STARTED_TEXT, "starts": starts,
             "here": here, "given": GIVEN_VARIABLE, "launched": LAUNCHED, "kills_caller": KILLS_CALLER})
        self._write_wrapper(self.adb_path, '#!/bin/sh\nexec /usr/bin/python3 %s %s adb "$@"\n' % (here, control))

    @staticmethod
    def _write_wrapper(path, text):
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    @property
    def emulator_path(self):
        return self.sdk / "emulator" / "emulator"

    @property
    def adb_path(self):
        return self.sdk / "platform-tools" / "adb"

    # MARK: What the tools answer

    def set_avds(self, *lines):
        """What `emulator -list-avds` prints: these lines, each ended by a newline."""
        (self.control / AVDS).write_text("".join(line + "\n" for line in lines), encoding="utf-8")

    def set_exit(self, operation, code):
        """Every call to `operation` (`LIST_AVDS` or an adb operation) exits `code`."""
        (self.control / ("%s.exit" % operation)).write_text(str(code), encoding="utf-8")

    def set_exits(self, operation, codes):
        """The first call to `operation` exits `codes[0]`, the next `codes[1]`, the last repeated."""
        (self.control / ("%s.exits" % operation)).write_text(json.dumps([int(code) for code in codes]),
                                                             encoding="utf-8")

    def set_answers(self, operation, answers):
        """What `BOOT_COMPLETED`, `AVD_NAME` or `EMU_AVD_NAME` prints, by call, the last repeated."""
        (self.control / ("%s.answers" % operation)).write_text(json.dumps(list(answers)), encoding="utf-8")

    def set_delay(self, operation, seconds):
        """Each call to `operation` answers `seconds` late."""
        (self.control / ("%s.sleep" % operation)).write_text(repr(seconds), encoding="utf-8")

    def exit_at_once(self, code):
        """An emulator started with `-avd` prints its output and exits `code` at once."""
        (self.control / AT_ONCE).write_text(str(code), encoding="utf-8")

    def exit_at_once_on(self, console_port, code):
        """An emulator started with `-port <console_port>` prints its output and exits `code` at once;
        one on another port is as before."""
        (self.control / (AT_ONCE_ON_PORT % console_port)).write_text(str(code), encoding="utf-8")

    def set_emulator_started(self, text):
        """`ps` reports `text` as the start time of each emulator started from now."""
        (self.control / STARTED_TEXT).write_text(text, encoding="utf-8")

    def start_time_unreadable(self):
        """`ps` can report no start time for an emulator started from now."""
        (self.control / START_UNREADABLE).write_text("", encoding="utf-8")

    def kill_caller_at_next_start(self):
        """The next emulator the tool starts kills the process that started it (`acquire` or the
        `run` wrapper) with `SIGKILL` as soon as it is launched, before its start time can be read,
        and then comes up as usual: launched, never recorded. Later starts are as before."""
        (self.control / KILLS_CALLER).write_text("", encoding="utf-8")

    def emu_kill_leaves_running(self):
        """`emu kill` is recorded and answered, and the emulator stays alive."""
        (self.control / KILL_IGNORED).write_text("", encoding="utf-8")

    def block(self, operation):
        """Calls to `operation` wait from now until `release_block`."""
        (self.control / ("%s.block" % operation)).write_text("", encoding="utf-8")

    def wait_until_blocked(self, operation, timeout):
        """True once a call to `operation` is waiting on the block."""
        marker = self.control / ("%s.waiting" % operation)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if marker.exists():
                return True
            time.sleep(POLL_SECONDS)
        return marker.exists()

    def release_block(self, operation):
        block = self.control / ("%s.block" % operation)
        if block.exists():
            block.unlink()

    # MARK: The SDK's system images (011's D3, D7)

    @property
    def system_images(self):
        """`<sdk>/system-images`, the folder a row's `system_image` is a path under."""
        return self.sdk / "system-images"

    def given_system_image(self, image):
        """The folder `<sdk>/system-images/<image>`, made with its parents and left empty: an image
        is installed when its folder is there (011's D7). Returns the folder."""
        folder = self.system_images / image
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    # MARK: What they were asked

    def calls(self):
        """Every call to either tool, oldest first."""
        return recorded(self.control)

    def adb_calls(self, operation=None):
        """Every `adb` call, or every call to `operation`, oldest first, each with `port`, `serial`,
        `command` (its words) and `operation`."""
        return [call for call in self.calls() if call["tool"] == "adb"
                and (operation is None or call["operation"] == operation)]

    def emulator_calls(self):
        """Every `emulator` call a test did not make itself (`launch`)."""
        return [call for call in self.calls() if call["tool"] == "emulator" and not call["given"]]

    def avd_listings(self):
        """Every `emulator -list-avds` call, oldest first."""
        return [call for call in self.emulator_calls() if call["operation"] == LIST_AVDS]

    def emulator_starts(self):
        """Every emulator start a test did not make itself, oldest first."""
        return [call for call in self.emulator_calls() if call["operation"] == "start"]

    # MARK: The emulators

    def running_on(self, console_port):
        """The live fake emulator registered on `console_port`: {"pid", "avd", "console_port",
        "adb_server_port"}, or None."""
        path = self.control / EMULATORS / ("%s.json" % console_port)
        if not path.exists():
            return None
        entry = json.loads(path.read_text(encoding="utf-8"))
        return entry if self.is_running(entry["pid"]) else None

    def is_running(self, pid):
        """Whether the fake emulator `pid` has not ended."""
        return is_alive(self.control, pid)

    def launched_pids(self):
        """The pid of every emulator started with `-avd` that a test did not start itself
        (`launch`), oldest first, written by its wrapper before it could be killed."""
        path = self.control / LAUNCHED
        if not path.exists():
            return []
        return [int(line) for line in path.read_text(encoding="utf-8").split()]

    def ended_by(self, pid):
        """`EMU_KILL` when the fake emulator `pid` ended on an `emu kill`; `"SIGTERM"`, `"SIGINT"`
        or `"SIGHUP"` when that signal ended it; None when it is running or a signal it cannot
        catch (`SIGKILL`) ended it."""
        path = self.control / ENDED
        if not path.exists():
            return None
        for line in path.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            if entry["pid"] == pid:
                return entry["by"]
        return None

    def wait_until_registered(self, console_port, timeout=REGISTER_TIMEOUT):
        """The pid of the live emulator on `console_port`, once there is one; None after `timeout`."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            entry = self.running_on(console_port)
            if entry is not None:
                return entry["pid"]
            time.sleep(POLL_SECONDS)
        return None

    def launch(self, env, avd, console_port, adb_server_port, log):
        """Starts an emulator as the tool would, but from the test: running and registered on
        `console_port` behind `adb_server_port`, no child of the test's (so it is reaped when it
        ends), and left out of `emulator_calls`. Returns its pid."""
        launched = dict(env, ANDROID_ADB_SERVER_PORT=str(adb_server_port), **{GIVEN_VARIABLE: "1",
                                                                              GIVEN_LOG_VARIABLE: str(log)})
        subprocess.run(["/bin/sh", "-c", '"$0" "$@" > "$%s" 2>&1 < /dev/null &' % GIVEN_LOG_VARIABLE,
                        str(self.emulator_path), "-avd", avd, "-port", str(console_port), "-no-window",
                        "-no-audio"], env=launched, check=True, timeout=REGISTER_TIMEOUT)
        pid = self.wait_until_registered(console_port)
        if pid is None:
            raise AssertionError("the fake emulator on port %s did not register" % console_port)
        return pid

    def stop_all(self):
        """Lets every blocked call go and kills every fake emulator still alive: none outlives the test."""
        for block in self.control.glob("*.block"):
            block.unlink()
        for alive in (self.control / EMULATORS).glob("*.alive"):
            pid = int(alive.name.split(".")[0])
            if self.is_running(pid):
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass


if __name__ == "__main__":
    _control, _tool = Path(sys.argv[1]), sys.argv[2]
    sys.exit(emulator(_control, sys.argv[3:]) if _tool == "emulator" else adb(_control, sys.argv[3:]))
