"""The `android-emulator` driver: the AVD listing from `emulator -list-avds`, and starting, polling
and stopping a slot's emulator. Both tools run by full path under the SDK, never from `PATH`, and
every `adb` call names the slot's own server with `-P`."""
import collections
import os
import re
import signal
import subprocess
import time

from robolease import files, liveness

KIND = "android-emulator"
LIST_TIMEOUT_SECONDS = 60
ADB_TIMEOUT_SECONDS = 10
SAVE_TIMEOUT_SECONDS = 60
EXIT_WAIT_SECONDS = 60
EXIT_POLL_SECONDS = 0.1
DEFAULT_SDK = "~/Library/Android/sdk"
NAME_FORM = re.compile(r"[A-Za-z0-9._-]{1,64}")
SERIAL_PREFIX = "emulator-"
FIRST_CONSOLE_PORT = 5600
LAST_CONSOLE_PORT = 5682
LOWEST_SERVER_PORT = 1024
HIGHEST_SERVER_PORT = 65535
DEFAULT_SERVER_PORT = 5037
# The ports adb scans and an emulator may take: no slot's server is put in their way.
RESERVED_PORTS = range(5554, 5684)
SNAPSHOT = "default_boot"
STARTED_MARKER = "/sdcard/Download/.robolease-started"
LEASE_FIELDS = ("serial", "adb_server_port", "emulator", "starting_at")

Avd = collections.namedtuple("Avd", "device_id name model runtime booted available runtime_id kind")


def sdk_dir():
    return os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or os.path.expanduser(DEFAULT_SDK)


def emulator_path():
    return os.path.join(sdk_dir(), "emulator", "emulator")


def adb_path():
    return os.path.join(sdk_dir(), "platform-tools", "adb")


def is_name(text):
    return isinstance(text, str) and NAME_FORM.fullmatch(text) is not None


def is_console_port(value):
    return files.is_integer(value) and FIRST_CONSOLE_PORT <= value <= LAST_CONSOLE_PORT and value % 2 == 0


def is_server_port(value):
    return (files.is_integer(value) and LOWEST_SERVER_PORT <= value <= HIGHEST_SERVER_PORT
            and value != DEFAULT_SERVER_PORT and value not in RESERVED_PORTS)


def serial_of(console_port):
    return "%s%d" % (SERIAL_PREFIX, console_port)


def console_port_of(serial):
    return int(serial[len(SERIAL_PREFIX):])


def is_serial(text):
    return (isinstance(text, str) and text.startswith(SERIAL_PREFIX) and text[len(SERIAL_PREFIX):].isdigit()
            and is_console_port(console_port_of(text)) and text == serial_of(console_port_of(text)))


def is_lease_part(lease):
    """Whether a stored lease carries `serial`, `adb_server_port`, `emulator` and `starting_at`, each in its form."""
    emulator = lease.get("emulator", False)
    starting_at = lease.get("starting_at", False)
    is_recorded = emulator is None or (
        isinstance(emulator, dict) and files.is_integer(emulator.get("pid"))
        and 1 <= emulator["pid"] <= 2 ** 31 - 1 and isinstance(emulator.get("started"), str))
    return (is_serial(lease.get("serial")) and is_server_port(lease.get("adb_server_port")) and is_recorded
            and (starting_at is None or files.is_integer(starting_at)))


def list_avds(timeout):
    """Every AVD `emulator -list-avds` prints, a line in the name form each; None when it cannot
    run, exits non-zero or runs past `timeout` seconds."""
    try:
        result = subprocess.run([emulator_path(), "-list-avds"], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    names = [line for line in result.stdout.decode("utf-8", "replace").splitlines() if is_name(line)]
    return [Avd(name, name, None, None, False, True, None, KIND) for name in names]


def adb(server_port, arguments, timeout):
    """The finished `adb -P <server_port>` call, or None when it could not run or ran past `timeout`."""
    try:
        return subprocess.run([adb_path(), "-P", str(server_port)] + arguments, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=max(timeout, 0))
    except (OSError, subprocess.TimeoutExpired):
        return None


def launch(name, console_port, server_port, log_path, before_exec):
    """The emulator of AVD `name`, started headless on `console_port` behind `server_port`, in its
    own session, its output replacing `log_path`, `before_exec` run in the child; None when it
    cannot be started."""
    env = dict(os.environ, ANDROID_ADB_SERVER_PORT=str(server_port))
    try:
        with open(log_path, "wb") as log:
            return subprocess.Popen([emulator_path(), "-avd", name, "-port", str(console_port), "-no-window",
                                     "-no-audio"], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                    env=env, start_new_session=True, preexec_fn=before_exec)
    except OSError:
        return None


def is_usable(server_port, serial, name, timeout):
    """Whether the device on `serial` has booted, is the AVD `name`, and has writable storage."""
    return (_prints(server_port, serial, ["getprop", "sys.boot_completed"], "1", timeout)
            and _prints(server_port, serial, ["getprop", "ro.boot.qemu.avd_name"], name, timeout)
            and _prints(server_port, serial, ["touch", STARTED_MARKER], None, timeout))


def _prints(server_port, serial, arguments, expected, timeout):
    """Whether `adb shell` with `arguments` exits 0 and prints `expected`; anything, when it is None."""
    result = adb(server_port, ["-s", serial, "shell"] + arguments, timeout)
    if result is None or result.returncode != 0:
        return False
    return expected is None or result.stdout.decode("utf-8", "replace").strip() == expected


def stop(lease, deadline, save_timeout, adb_timeout, exit_wait):
    """Ends the lease's emulator by `deadline`, a monotonic time: for one that reached `held`, saves
    its snapshot, asks it to exit and waits up to `exit_wait` seconds; then `SIGKILL` if it is still
    the recorded process."""
    emulator = lease["emulator"]
    if emulator is None:
        return
    if lease["starting_at"] is None:
        port, serial = lease["adb_server_port"], lease["serial"]
        adb(port, ["-s", serial, "emu", "avd", "snapshot", "save", SNAPSHOT],
            min(save_timeout, deadline - time.monotonic()))
        adb(port, ["-s", serial, "emu", "kill"], min(adb_timeout, deadline - time.monotonic()))
        wait_until = min(deadline, time.monotonic() + exit_wait)
        while not liveness.is_gone(emulator["pid"], emulator["started"]) and time.monotonic() < wait_until:
            time.sleep(EXIT_POLL_SECONDS)
    kill_if_same(emulator["pid"], emulator["started"])


def kill_if_same(pid, started):
    """`SIGKILL` to `pid`, only while its start time reads as `started`."""
    if liveness.start_time(pid) != started:
        return
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def kill_server(server_port, timeout):
    adb(server_port, ["kill-server"], timeout)
