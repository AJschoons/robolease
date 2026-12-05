"""The `android-emulator` driver: the AVD listing read from the AVD home, creating an AVD from a
system image, and starting, polling and stopping a slot's emulator. Both tools run by full path
under the SDK, never from `PATH`, and every `adb` call names the slot's own server with `-P`."""
import collections
import os
import re
import signal
import stat
import subprocess
import time

from robolease import files, liveness

KIND = "android-emulator"
ADB_TIMEOUT_SECONDS = 10
SAVE_TIMEOUT_SECONDS = 60
EXIT_WAIT_SECONDS = 60
EXIT_POLL_SECONDS = 0.1
DEFAULT_SDK = "~/Library/Android/sdk"
DEFAULT_AVD_HOME = "~/.android/avd"
INI_SUFFIX = ".ini"
AVD_SUFFIX = ".avd"
CONFIG_NAME = "config.ini"
IMAGES_FOLDER = "system-images"
IMAGE_KEY = "image.sysdir.1"
IMAGE_PART_FORM = re.compile(r"[A-Za-z0-9._-]{1,64}")
IMAGE_PARTS = 3
# The emulator's CPU for an image's ABI, its last path part; an image of any other ABI is not created.
CPU_OF_ABI = {"arm64-v8a": "arm64", "x86_64": "x86_64"}
# A phone-sized profile beside the image's own keys: the two-key minimum boots, with the
# emulator's defaults for screen and storage.
PROFILE = (("hw.sdCard", "no"), ("hw.ramSize", "2048"), ("disk.dataPartition.size", "6G"),
           ("hw.lcd.width", "1080"), ("hw.lcd.height", "2400"), ("hw.lcd.density", "420"),
           ("hw.keyboard", "yes"), ("hw.gpu.enabled", "yes"), ("hw.gpu.mode", "auto"))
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


def avd_home():
    """`ANDROID_AVD_HOME` when set and not empty, else `$ANDROID_USER_HOME/avd`, else `~/.android/avd`."""
    if os.environ.get("ANDROID_AVD_HOME"):
        return os.environ["ANDROID_AVD_HOME"]
    if os.environ.get("ANDROID_USER_HOME"):
        return os.path.join(os.environ["ANDROID_USER_HOME"], "avd")
    return os.path.expanduser(DEFAULT_AVD_HOME)


def ini_path(name):
    return os.path.join(avd_home(), name + INI_SUFFIX)


def folder_path(name):
    return os.path.join(avd_home(), name + AVD_SUFFIX)


def list_avds():
    """Every AVD whose `<name>.ini` is a regular file in the AVD home, its name in the name form;
    none when the AVD home does not exist, and None when it cannot be read."""
    home = avd_home()
    try:
        entries = os.listdir(home)
    except FileNotFoundError:
        return []
    except OSError:
        return None
    names = sorted(entry[:-len(INI_SUFFIX)] for entry in entries if entry.endswith(INI_SUFFIX))
    return [Avd(name, name, None, None, False, True, None, KIND) for name in names
            if is_name(name) and _is_regular(os.path.join(home, name + INI_SUFFIX))]


def home_entries():
    """The names in the AVD home, exactly as stored; none when it cannot be read."""
    try:
        return set(os.listdir(avd_home()))
    except OSError:
        return set()


def _is_regular(path):
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except OSError:
        return False


def is_system_image(text):
    """Whether `text` is three parts joined by `/`, each 1 to 64 characters from A-Z a-z 0-9 . _ -,
    none `.` or `..`."""
    if not isinstance(text, str):
        return False
    parts = text.split("/")
    return len(parts) == IMAGE_PARTS and all(IMAGE_PART_FORM.fullmatch(part) and part not in (".", "..")
                                             for part in parts)


def image_folder(system_image):
    return os.path.join(sdk_dir(), IMAGES_FOLDER, *system_image.split("/"))


def image_value(system_image):
    """`image.sysdir.1` as Android writes it: the folder under the SDK, with a trailing `/`."""
    return "%s/%s/" % (IMAGES_FOLDER, system_image)


def cpu_of(system_image):
    return CPU_OF_ABI.get(system_image.split("/")[-1])


def image_of(name):
    """The `image.sysdir.1` in AVD `name`'s `config.ini`; None when there is none or it cannot be read."""
    try:
        with open(os.path.join(folder_path(name), CONFIG_NAME), encoding="utf-8", errors="replace") as config:
            lines = config.read().splitlines()
    except OSError:
        return None
    for line in lines:
        key, is_pair, value = line.partition("=")
        if is_pair and key.strip() == IMAGE_KEY:
            return value.strip()
    return None


def create(name, system_image):
    """Makes AVD `name` from `system_image`: the AVD home and its parents when missing, then
    `<name>.avd/config.ini`, then `<name>.ini` last, none of them over an existing path. Returns
    None when it is made; else the reason, every path this call made removed."""
    made = []
    try:
        _make_folders(avd_home(), made)
        folder = folder_path(name)
        os.mkdir(folder)
        made.append(folder)
        _write_new(os.path.join(folder, CONFIG_NAME), _config_text(name, system_image), made)
        _write_new(ini_path(name), "avd.ini.encoding=UTF-8\npath=%s\n" % folder, made)
        return None
    except OSError as error:
        for path in reversed(made):
            _remove(path)
        return error.strerror or type(error).__name__


def _remove(path):
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            os.rmdir(path)
        else:
            os.remove(path)
    except OSError:
        pass


def _make_folders(path, made):
    """Makes `path` and its missing parents, each appended to `made` as it is made."""
    if os.path.isdir(path):
        return
    parent = os.path.dirname(path)
    if parent != path:
        _make_folders(parent, made)
    os.mkdir(path)
    made.append(path)


def _write_new(path, text, made):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    made.append(path)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)


def _config_text(name, system_image):
    parts = system_image.split("/")
    pairs = (("avd.ini.encoding", "UTF-8"), ("AvdId", name), ("avd.ini.displayname", name), ("abi.type", parts[2]),
             ("hw.cpu.arch", cpu_of(system_image)), (IMAGE_KEY, image_value(system_image)),
             ("tag.id", parts[1])) + PROFILE
    return "".join("%s=%s\n" % pair for pair in pairs)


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
        # A start that recorded no emulator: end only what the slot's server shows to be its AVD.
        if lease["starting_at"] is not None:
            end_unrecorded(lease, deadline, adb_timeout, exit_wait)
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


def end_unrecorded(lease, deadline, adb_timeout, exit_wait):
    """`emu kill` to the device on the lease's serial, only when the slot's server shows it to be the
    lease's AVD, then a wait of up to `exit_wait` seconds for it to leave; no signal to any process."""
    port, serial, name = lease["adb_server_port"], lease["serial"], lease["name"]
    if not _prints(port, serial, ["getprop", "ro.boot.qemu.avd_name"], name, min(adb_timeout, deadline - time.monotonic())):
        return
    adb(port, ["-s", serial, "emu", "kill"], min(adb_timeout, deadline - time.monotonic()))
    wait_until = min(deadline, time.monotonic() + exit_wait)
    while time.monotonic() < wait_until and _prints(port, serial, ["getprop", "ro.boot.qemu.avd_name"], name,
                                                    min(adb_timeout, wait_until - time.monotonic())):
        time.sleep(EXIT_POLL_SECONDS)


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
