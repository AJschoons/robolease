"""The `ios-simulator` driver: the device listing from `xcrun simctl list -j`, the runtime images
from `xcrun simctl runtime list -j`, and shutting down, creating and deleting a device."""
import collections
import json
import re
import subprocess

KIND = "ios-simulator"
LIST_TIMEOUT_SECONDS = 60
SHUTDOWN_TIMEOUT_SECONDS = 60
CHANGE_TIMEOUT_SECONDS = 120
BOOTED = "Booted"
DEVICE_ID_FORM = re.compile(r"[A-Za-z0-9-]{1,64}")
IDENTIFIER_FORM = re.compile(r"[A-Za-z0-9._-]{1,128}")

# `data_path` is the listing's `dataPath`, None when it lists none.
Device = collections.namedtuple("Device", "device_id name model runtime booted available runtime_id data_path kind")
Runtime = collections.namedtuple("Runtime", "identifier name available")
DeviceType = collections.namedtuple("DeviceType", "identifier name")
# `document` is None when the fetch failed; `exited_non_zero` tells the failure worth a retry apart.
Fetched = collections.namedtuple("Fetched", "document exited_non_zero")


def fetch_listing(timeout):
    """The `simctl list -j` document. It fails when `xcrun` cannot run, runs past `timeout`
    seconds, exits non-zero, or prints anything but such a document, nothing included."""
    try:
        result = subprocess.run(["xcrun", "simctl", "list", "-j"], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return Fetched(None, False)
    if result.returncode != 0:
        return Fetched(None, True)
    try:
        document = json.loads(result.stdout)
    except (ValueError, RecursionError):
        return Fetched(None, False)
    return Fetched(document if is_listing(document) else None, False)


def is_listing(document):
    """Whether `document` has the `simctl list -j` shape `devices_in` reads."""
    if not isinstance(document, dict) or not isinstance(document.get("devices"), dict):
        return False
    return (_are_named(document.get("devicetypes")) and _are_named(document.get("runtimes"))
            and all(isinstance(entries, list) and all(_is_device(entry) for entry in entries)
                    for entries in document["devices"].values()))


def _are_named(entries):
    return isinstance(entries, list) and all(
        isinstance(entry, dict) and isinstance(entry.get("identifier"), str) and isinstance(entry.get("name"), str)
        for entry in entries)


def _is_device(entry):
    return (isinstance(entry, dict) and all(isinstance(entry.get(field), str) for field in ("udid", "name", "state"))
            and isinstance(entry.get("deviceTypeIdentifier", ""), str)
            and DEVICE_ID_FORM.fullmatch(entry["udid"]) is not None)


def devices_in(document):
    """Every device a `simctl list -j` document lists, with its device type and runtime by
    display name."""
    models = {entry["identifier"]: entry["name"] for entry in document["devicetypes"]}
    runtimes = {entry["identifier"]: entry["name"] for entry in document["runtimes"]}
    devices = []
    for runtime_id, entries in document["devices"].items():
        for entry in entries:
            devices.append(Device(
                device_id=entry["udid"],
                name=entry["name"],
                model=models.get(entry.get("deviceTypeIdentifier")),
                runtime=runtimes.get(runtime_id),
                booted=entry["state"] == BOOTED,
                available=entry.get("isAvailable") is True,
                runtime_id=runtime_id,
                data_path=entry["dataPath"] if isinstance(entry.get("dataPath"), str) else None,
                kind=KIND,
            ))
    return devices


def runtimes_in(document):
    return [Runtime(entry["identifier"], entry["name"], entry.get("isAvailable") is True)
            for entry in document["runtimes"]]


def device_types_in(document):
    return [DeviceType(entry["identifier"], entry["name"]) for entry in document["devicetypes"]]


def is_identifier(text):
    return IDENTIFIER_FORM.fullmatch(text) is not None


def runtime_images(timeout):
    """The image id of every runtime image `simctl runtime list -j` lists, by the identifier of the
    runtime it provides; None when that cannot be fetched."""
    result = _simctl(["runtime", "list", "-j"], timeout)
    if result is None or result.returncode != 0:
        return None
    try:
        document = json.loads(result.stdout)
    except (ValueError, RecursionError):
        return None
    if not isinstance(document, dict):
        return None
    return {entry["runtimeIdentifier"]: image_id for image_id, entry in document.items()
            if isinstance(entry, dict) and isinstance(entry.get("runtimeIdentifier"), str)}


def shut_down(device_id, timeout):
    """Asks `simctl` to shut the device down, giving up after `timeout` seconds. A failure is
    not reported: the device is already out of the caller's hands."""
    try:
        subprocess.run(["xcrun", "simctl", "shutdown", device_id], stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        pass


def create(name, type_id, runtime_id, timeout):
    """Asks `simctl` to create a device. Returns whether it did, and the new device's id when it
    printed one in the device id form."""
    result = _simctl(["create", name, type_id, runtime_id], timeout)
    if result is None or result.returncode != 0:
        return False, None
    printed = result.stdout.decode("utf-8", "replace").strip()
    return True, printed if DEVICE_ID_FORM.fullmatch(printed) else None


def delete(device_id, timeout):
    """Asks `simctl` to delete the device. Returns whether it did."""
    result = _simctl(["delete", device_id], timeout)
    return result is not None and result.returncode == 0


def _simctl(arguments, timeout):
    """The finished `xcrun simctl` call, or None when it could not run or ran past `timeout`."""
    try:
        return subprocess.run(["xcrun", "simctl"] + arguments, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
