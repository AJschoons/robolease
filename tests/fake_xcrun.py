#!/usr/bin/python3
"""A fake `xcrun` for the suites, and the controller a test drives it with.

Run as `xcrun`, it answers `simctl list -j`, `simctl shutdown <id>`, `simctl create <name> <device
type identifier> <runtime identifier>` (prints a new fixture id and adds a shut-down, available
device to its listing), `simctl delete <id>` (removes that one device from its listing) and
`simctl runtime list -j` from files in the directory `FAKE_XCRUN_DIR` names, and appends every
call it receives to `calls.jsonl` there. Any other call, `simctl erase` included, is refused with
exit 1. An operation's exit code is `<operation>.exits` (a JSON list, one code per call, the last
repeated) when that file exists, else `<operation>.exit`, else 0; a `create` or `delete` that exits
non-zero changes nothing, and one naming a device type, runtime or device the listing lacks, or a
runtime it marks unavailable, exits 1 as `simctl` does. `<operation>.block` holds any operation;
`shutdown-<id>.block` holds only the shutdown of device `<id>` (`shutdown_of`). A test never runs
the real `xcrun`: `FakeXcrun.bin_dir` goes first on `PATH`.
"""
import json
import os
import sys
import time
from pathlib import Path

CONTROL_VARIABLE = "FAKE_XCRUN_DIR"
SYSTEM_XCRUN_DIR = "/usr/bin"
CALLS = "calls.jsonl"
LISTING = "listing.json"
RUNTIME_LIST = "runtime-list.json"
ISSUED = "issued-ids.json"
FIXTURE_ID_PREFIX = "00000000-0000-0000-0000-"
BLOCK_POLL_SECONDS = 0.02
RUNTIME_PREFIX = "com.apple.CoreSimulator.SimRuntime."
DEVICE_TYPE_PREFIX = "com.apple.CoreSimulator.SimDeviceType."


def operation_of(argv):
    """`list`, `shutdown`, `create`, `delete`, `runtime-list`, or None for anything else. A
    `create` or `delete` is recorded under its name whatever its arguments, so a test sees it."""
    if argv[:2] == ["simctl", "list"] and "-j" in argv[2:]:
        return "list"
    if argv[:2] == ["simctl", "shutdown"] and len(argv) == 3:
        return "shutdown"
    if argv[:2] in (["simctl", "create"], ["simctl", "delete"]):
        return argv[1]
    if argv[:3] == ["simctl", "runtime", "list"] and "-j" in argv[3:]:
        return "runtime-list"
    return None


def answer(control, argv):
    """Records the call, then answers it; returns the exit code."""
    with open(str(control / CALLS), "a", encoding="utf-8") as calls:
        calls.write(json.dumps({"argv": argv, "at": time.time()}) + "\n")
    operation = operation_of(argv)
    if operation is None:
        sys.stderr.write("fake xcrun: unsupported call %r\n" % (argv,))
        return 1
    hold(control, operation)
    if operation == "shutdown":
        hold(control, shutdown_of(argv[2]))
    delay = control / ("%s.sleep" % operation)
    if delay.exists():
        time.sleep(float(delay.read_text(encoding="utf-8")))
    code = exit_code(control, operation)
    silent = (control / ("%s.silent" % operation)).exists()
    if operation == "list" and code == 0 and not silent:
        sys.stdout.write((control / LISTING).read_text(encoding="utf-8"))
    if operation == "runtime-list" and code == 0:
        images = control / RUNTIME_LIST
        sys.stdout.write(images.read_text(encoding="utf-8") if images.exists() else "{}")
    if operation == "create" and code == 0:
        return create(control, argv[2:])
    if operation == "delete" and code == 0:
        return delete(control, argv[2:])
    return code


def shutdown_of(udid):
    """The name `block`, `wait_until_blocked` and `release_block` take to hold the shutdown of
    device `udid` alone, every other call going through."""
    return "shutdown-%s" % udid


def hold(control, name):
    """Waits while `<name>.block` exists, having written `<name>.waiting`."""
    block = control / ("%s.block" % name)
    if block.exists():
        (control / ("%s.waiting" % name)).write_text("", encoding="utf-8")
        while block.exists():
            time.sleep(BLOCK_POLL_SECONDS)


def create(control, arguments):
    """Adds a device named `arguments[0]` of the device type and runtime the other two name, with
    the next fixture id, which it prints. Exit 1, nothing added, for anything the listing lacks."""
    if len(arguments) != 3:
        sys.stderr.write("fake xcrun: create takes a name, a device type and a runtime\n")
        return 1
    name, type_id, runtime_id = arguments
    listing = json.loads((control / LISTING).read_text(encoding="utf-8"))
    available = {entry["identifier"] for entry in listing["runtimes"] if entry.get("isAvailable") is True}
    if type_id not in {entry["identifier"] for entry in listing["devicetypes"]} or runtime_id not in available:
        sys.stderr.write("fake xcrun: invalid device type or runtime\n")
        return 1
    udid = next_fixture_id(control, listing)
    listing["devices"].setdefault(runtime_id, []).append({
        "udid": udid, "name": name, "state": "Shutdown", "isAvailable": True,
        "deviceTypeIdentifier": type_id,
    })
    write_listing(control, listing)
    sys.stdout.write(udid + "\n")
    return 0


def delete(control, arguments):
    """Removes the one device `arguments` names. Exit 1, nothing removed, for anything else: the
    fake takes one id, never `all` or `unavailable`."""
    listing = json.loads((control / LISTING).read_text(encoding="utf-8"))
    found = [entries for entries in listing["devices"].values()
             if len(arguments) == 1 and any(entry["udid"] == arguments[0] for entry in entries)]
    if not found:
        sys.stderr.write("fake xcrun: invalid device %r\n" % (arguments,))
        return 1
    found[0][:] = [entry for entry in found[0] if entry["udid"] != arguments[0]]
    remember_issued(control, arguments[0])
    write_listing(control, listing)
    return 0


def next_fixture_id(control, listing):
    """`00000000-0000-0000-0000-00000000000N`, N one more than any fixture id the listing holds or
    the fake has created or deleted, so an id is never handed out twice."""
    seen = [entry["udid"] for entries in listing["devices"].values() for entry in entries]
    seen += issued(control)
    numbers = [int(udid[len(FIXTURE_ID_PREFIX):]) for udid in seen
               if udid.startswith(FIXTURE_ID_PREFIX) and udid[len(FIXTURE_ID_PREFIX):].isdigit()]
    udid = "%s%012d" % (FIXTURE_ID_PREFIX, max(numbers, default=0) + 1)
    remember_issued(control, udid)
    return udid


def issued(control):
    path = control / ISSUED
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def remember_issued(control, udid):
    (control / ISSUED).write_text(json.dumps(issued(control) + [udid]), encoding="utf-8")


def write_listing(control, listing):
    """Replaces the listing whole, so a `list` answered meanwhile reads the old one or the new."""
    partial = control / (LISTING + ".partial")
    partial.write_text(json.dumps(listing), encoding="utf-8")
    os.replace(str(partial), str(control / LISTING))


def exit_code(control, operation):
    """This call's exit code: from `<operation>.exits` by the call's position, else `<operation>.exit`."""
    sequence = control / ("%s.exits" % operation)
    if sequence.exists():
        codes = json.loads(sequence.read_text(encoding="utf-8"))
        earlier = calls_to(control, operation) - 1
        return int(codes[min(earlier, len(codes) - 1)])
    exit_file = control / ("%s.exit" % operation)
    return int(exit_file.read_text(encoding="utf-8")) if exit_file.exists() else 0


def calls_to(control, operation):
    """How many calls to `operation` are recorded, this one included."""
    with open(str(control / CALLS), encoding="utf-8") as calls:
        return sum(1 for line in calls if operation_of(json.loads(line)["argv"]) == operation)


def device(name, model, runtime, udid, state="Shutdown", available=True, runtime_id=None, data_path=None):
    """One device for `FakeXcrun.set_devices`; `model` and `runtime` are display names. Its runtime's
    identifier is `runtime_id`, else derived from `runtime`; `data_path` is its `dataPath`, which
    the listing leaves out when None."""
    entry = {"name": name, "model": model, "runtime": runtime, "udid": udid, "state": state,
             "available": available}
    if runtime_id is not None:
        entry["runtime_id"] = runtime_id
    if data_path is not None:
        entry["data_path"] = data_path
    return entry


def runtime(name, identifier=None, available=True):
    """One runtime for `FakeXcrun.set_devices(runtimes=...)`, listed whether or not a device is on
    it: its display name, its identifier (derived from the name when None) and its `isAvailable`.
    Two such entries may share a name."""
    return {"name": name, "identifier": identifier, "available": available}


def identifier_of(prefix, display_name):
    return prefix + display_name.replace(" ", "-").replace(".", "-")


def simctl_listing(devices, runtimes=(), device_types=()):
    """The `xcrun simctl list -j` document for these devices: keyed by runtime identifier,
    with `runtimes` and `devicetypes` carrying the display names. `runtimes` (from `runtime`) are
    listed too, with no device unless one is on them, and their `isAvailable` holds for the
    devices on them; `device_types` are model names listed with no device."""
    by_runtime = {}
    listed_runtimes = {}
    listed_types = {}
    for entry in runtimes:
        runtime_id = entry["identifier"] or identifier_of(RUNTIME_PREFIX, entry["name"])
        listed_runtimes[runtime_id] = (entry["name"], entry["available"])
        by_runtime.setdefault(runtime_id, [])
    for model in device_types:
        listed_types[identifier_of(DEVICE_TYPE_PREFIX, model)] = model
    for entry in devices:
        runtime_id = entry.get("runtime_id") or identifier_of(RUNTIME_PREFIX, entry["runtime"])
        type_id = identifier_of(DEVICE_TYPE_PREFIX, entry["model"])
        listed_runtimes.setdefault(runtime_id, (entry["runtime"], True))
        listed_types[type_id] = entry["model"]
        listed = {
            "udid": entry["udid"],
            "name": entry["name"],
            "state": entry["state"],
            "isAvailable": entry["available"],
            "deviceTypeIdentifier": type_id,
        }
        if entry.get("data_path") is not None:
            listed["dataPath"] = entry["data_path"]
        by_runtime.setdefault(runtime_id, []).append(listed)
    return {
        "devicetypes": [{"identifier": i, "name": n} for i, n in sorted(listed_types.items())],
        "runtimes": [{"identifier": i, "name": n, "isAvailable": available}
                     for i, (n, available) in sorted(listed_runtimes.items())],
        "devices": by_runtime,
        "pairs": {},
    }


def runtime_image(image_id, runtime_identifier, version):
    """One value of the object `simctl runtime list -j` prints, keyed there by `image_id`: an
    installed runtime image and the runtime identifier it provides (D12). For
    `FakeXcrun.set_runtime_list`."""
    return {"identifier": image_id, "runtimeIdentifier": runtime_identifier, "version": version,
            "kind": "Disk Image", "state": "Ready", "deletable": True}


def ids_in(document, name):
    """The ids of every device named `name` in a `simctl list -j` document, in listing order."""
    return [entry["udid"] for entries in document["devices"].values() for entry in entries
            if entry["name"] == name]


class FakeXcrun:
    """The test's side: where the fake lives, what it answers, and what it was asked."""

    def __init__(self, scratch):
        self.control = Path(scratch) / "fake-xcrun"
        self.bin_dir = Path(scratch) / "fake-bin"
        self.control.mkdir(parents=True)
        self.bin_dir.mkdir(parents=True)
        wrapper = self.bin_dir / "xcrun"
        wrapper.write_text('#!/bin/sh\nexec /usr/bin/python3 "%s" "$@"\n' % Path(__file__).resolve(),
                           encoding="utf-8")
        wrapper.chmod(0o755)
        self.set_devices([])

    def env_for(self, env):
        """A copy of `env` that reaches this fake as `xcrun`. `/usr/bin`, where the real one
        lives, is dropped from PATH, so a removed fake is a missing `xcrun`, never the real one."""
        changed = dict(env)
        kept = [part for part in env["PATH"].split(":") if part != SYSTEM_XCRUN_DIR]
        changed["PATH"] = ":".join([str(self.bin_dir)] + kept)
        changed[CONTROL_VARIABLE] = str(self.control)
        return changed

    def set_devices(self, devices, runtimes=(), device_types=()):
        self.set_listing_text(json.dumps(simctl_listing(devices, runtimes, device_types)))

    def listing(self):
        """The `simctl list -j` document the fake answers now, `create` and `delete` included."""
        return json.loads((self.control / LISTING).read_text(encoding="utf-8"))

    def ids_named(self, name):
        """The ids of every device named `name` in the fake's listing now."""
        return ids_in(self.listing(), name)

    def set_runtime_list(self, document):
        """What `simctl runtime list -j` prints: an object keyed by image id. `{}` when unset."""
        (self.control / RUNTIME_LIST).write_text(json.dumps(document), encoding="utf-8")

    def set_listing_text(self, text):
        (self.control / LISTING).write_text(text, encoding="utf-8")

    def set_exit(self, operation, code):
        (self.control / ("%s.exit" % operation)).write_text(str(code), encoding="utf-8")

    def set_exits(self, operation, codes):
        """The first call to `operation` exits `codes[0]`, the next `codes[1]`, and so on; calls
        past the end exit with the last code. Overrides `set_exit`."""
        (self.control / ("%s.exits" % operation)).write_text(json.dumps([int(code) for code in codes]),
                                                             encoding="utf-8")

    def set_silent(self, operation):
        """Exit 0 with nothing on standard output."""
        (self.control / ("%s.silent" % operation)).write_text("", encoding="utf-8")

    def set_delay(self, operation, seconds):
        (self.control / ("%s.sleep" % operation)).write_text(repr(seconds), encoding="utf-8")

    def remove(self):
        """`xcrun` is not installed: nothing named `xcrun` is on the fake's directory."""
        (self.bin_dir / "xcrun").unlink()

    def block(self, operation):
        """Calls to `operation`, or with `shutdown_of(<id>)` the shutdown of `<id>` alone, wait from
        now until `release_block`."""
        (self.control / ("%s.block" % operation)).write_text("", encoding="utf-8")

    def wait_until_blocked(self, operation, timeout):
        """True once a call to `operation` is waiting on the block."""
        marker = self.control / ("%s.waiting" % operation)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if marker.exists():
                return True
            time.sleep(BLOCK_POLL_SECONDS)
        return False

    def release_block(self, operation):
        block = self.control / ("%s.block" % operation)
        if block.exists():
            block.unlink()

    def calls(self):
        """Every call so far, oldest first, as {"argv": [...], "at": seconds}."""
        path = self.control / CALLS
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def calls_of(self, operation):
        return [call for call in self.calls() if operation_of(call["argv"]) == operation]


if __name__ == "__main__":
    sys.exit(answer(Path(os.environ[CONTROL_VARIABLE]), sys.argv[1:]))
