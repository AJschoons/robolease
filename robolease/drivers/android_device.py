"""The `android-device` driver: a physical Android phone or tablet, read from the default adb
server's device list over a socket. It runs no `adb` process and never changes a device or the
server: an `adb` client that finds no server starts one, and one of another version restarts it."""
import collections
import re
import socket
import time

KIND = "android-device"
DEFAULT_SERVER_PORT = 5037
LIST_TIMEOUT_SECONDS = 5
SERIAL_FORM = re.compile(r"[A-Za-z0-9]{1,64}")
LOCALHOST = "127.0.0.1"
DEVICES_REQUEST = b"host:devices-l"
OKAY = b"OKAY"
LENGTH_DIGITS = 4
USABLE_STATE = "device"

UNREACHABLE = "adb server unreachable"
NOT_CONNECTED = "not connected"
NOT_AUTHORIZED = "not authorized"
OFFLINE = "offline"
NOT_READY = "not ready"
REASONS_BY_STATE = {"unauthorized": NOT_AUTHORIZED, "offline": OFFLINE}

# `reason` is None for a usable device; `booted` is always None, a phone has no such state here.
Device = collections.namedtuple("Device", "device_id kind available reason booted")


def is_serial(text):
    return isinstance(text, str) and SERIAL_FORM.fullmatch(text) is not None


def fetch_listing(port, timeout):
    """Every listed device whose serial is in the form, or None when the list cannot be read:
    nothing listens on `port`, the reply is not `OKAY`, it is not in the frame, or the whole read
    runs past `timeout` seconds."""
    deadline = time.monotonic() + timeout
    try:
        with socket.create_connection((LOCALHOST, port), timeout=timeout) as connection:
            connection.sendall(b"%04x" % len(DEVICES_REQUEST) + DEVICES_REQUEST)
            if _read_exactly(connection, len(OKAY), deadline) != OKAY:
                return None
            length = _length(_read_exactly(connection, LENGTH_DIGITS, deadline))
            body = None if length is None else _read_exactly(connection, length, deadline)
    except OSError:
        return None
    if body is None:
        return None
    return devices_in(body.decode("utf-8", "replace"))


def devices_in(body):
    """The devices of a `host:devices-l` body: each line's first word the serial and its second the
    state; a line whose serial is not in the form is passed over. Nothing else is read."""
    devices = []
    for line in body.splitlines():
        words = line.split()
        if len(words) < 2 or not is_serial(words[0]):
            continue
        reason = reason_of(words[1])
        devices.append(Device(words[0], KIND, reason is None, reason, None))
    return devices


def reason_of(state):
    """Why a listed device in `state` is not usable; None when it is."""
    if state == USABLE_STATE:
        return None
    return REASONS_BY_STATE.get(state, NOT_READY)


def _length(digits):
    if digits is None or re.fullmatch(rb"[0-9a-fA-F]{4}", digits) is None:
        return None
    return int(digits, 16)


def _read_exactly(connection, count, deadline):
    """`count` bytes, or None when the connection ends first; raises `socket.timeout`, an
    `OSError`, once `deadline` passes."""
    data = b""
    while len(data) < count:
        left = deadline - time.monotonic()
        if left <= 0:
            raise socket.timeout()
        connection.settimeout(left)
        chunk = connection.recv(count - len(data))
        if not chunk:
            return None
        data += chunk
    return data
