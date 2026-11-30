"""The `ios-device` driver: a physical iPhone or iPad, read from `xcrun devicectl list devices`. It
never changes a device."""
import collections
import json
import os
import re
import subprocess
import tempfile

KIND = "ios-device"
LIST_TIMEOUT_SECONDS = 5
WAKE_TIMEOUT_SECONDS = 5
JSON_VERSION = 5
UDID_FORM = re.compile(r"[A-Za-z0-9-]{1,64}")
PHYSICAL = "physical"
PAIRED = "paired"
CONNECTED = "connected"
DEVELOPER_MODE_ON = "enabled"

UNREACHABLE = "device service unreachable"
NOT_CONNECTED = "not connected"
NOT_PAIRED = "not paired"
DEVELOPER_MODE_OFF = "developer mode off"

# `reason` is None for a usable device; `booted` is always None, a device has no such state here.
Device = collections.namedtuple("Device", "device_id kind available reason booted")


def is_udid(text):
    return isinstance(text, str) and UDID_FORM.fullmatch(text) is not None


def fetch_listing(timeout):
    """Every physical device the listing holds, or None when it cannot be read: `xcrun` cannot run,
    exits non-zero, runs past `timeout` seconds, writes anything but JSON, or another JSON version."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "devices.json")
        try:
            result = subprocess.run(["xcrun", "devicectl", "list", "devices", "--json-output", path,
                                     "--omit-deprecated-fields-in-json"],
                                    stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None
        try:
            with open(path, "rb") as listing:
                document = json.loads(listing.read())
        except (OSError, ValueError, RecursionError):
            return None
    return devices_in(document)


def wake(udid, timeout):
    """Asks the device for its lock state, a read that brings an idle device's connection back;
    what it answers, and whether it answers within `timeout` seconds, is ignored."""
    try:
        subprocess.run(["xcrun", "devicectl", "device", "info", "lockState", "--device", udid],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        pass


def devices_in(document):
    """The physical devices of a version-5 listing whose UDID is in its form, or None for any other
    document. Reads only `identifier` and `properties`."""
    info = document.get("info") if isinstance(document, dict) else None
    result = document.get("result") if isinstance(document, dict) else None
    if not isinstance(info, dict) or info.get("jsonVersion") != JSON_VERSION or not isinstance(result, dict):
        return None
    entries = result.get("devices")
    if not isinstance(entries, list):
        return None
    devices = []
    for entry in entries:
        properties = entry.get("properties") if isinstance(entry, dict) else None
        if not isinstance(properties, dict):
            continue
        hardware = _object(properties, "hardware")
        if hardware.get("reality") != PHYSICAL or not is_udid(hardware.get("udid")):
            continue
        reason = reason_of(properties)
        devices.append(Device(hardware["udid"], KIND, reason is None, reason, None))
    return devices


def reason_of(properties):
    """Why a listed physical device is not usable, by the first that applies; None when it is."""
    connection = _object(properties, "connection")
    if connection.get("pairingState") != PAIRED:
        return NOT_PAIRED
    if DEVELOPER_MODE_ON not in _object(_object(properties, "state"), "developerModeStatus"):
        return DEVELOPER_MODE_OFF
    if connection.get("state") != CONNECTED:
        return NOT_CONNECTED
    return None


def _object(container, key):
    value = container.get(key)
    return value if isinstance(value, dict) else {}
