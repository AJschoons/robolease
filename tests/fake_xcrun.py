#!/usr/bin/python3
"""A fake `xcrun` for the suites, and the controller a test drives it with.

Run as `xcrun`, it answers `simctl list -j` and `simctl shutdown <id>` from files in the
directory `FAKE_XCRUN_DIR` names, and appends every call it receives to `calls.jsonl` there.
An operation's exit code is `<operation>.exits` (a JSON list, one code per call, the last repeated)
when that file exists, else `<operation>.exit`, else 0.
A test never runs the real `xcrun`: `FakeXcrun.bin_dir` goes first on `PATH`.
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
BLOCK_POLL_SECONDS = 0.02
RUNTIME_PREFIX = "com.apple.CoreSimulator.SimRuntime."
DEVICE_TYPE_PREFIX = "com.apple.CoreSimulator.SimDeviceType."


def operation_of(argv):
    """`list`, `shutdown`, or None for anything else."""
    if argv[:2] == ["simctl", "list"] and "-j" in argv[2:]:
        return "list"
    if argv[:2] == ["simctl", "shutdown"] and len(argv) == 3:
        return "shutdown"
    return None


def answer(control, argv):
    """Records the call, then answers it; returns the exit code."""
    with open(str(control / CALLS), "a", encoding="utf-8") as calls:
        calls.write(json.dumps({"argv": argv, "at": time.time()}) + "\n")
    operation = operation_of(argv)
    if operation is None:
        sys.stderr.write("fake xcrun: unsupported call %r\n" % (argv,))
        return 1
    block = control / ("%s.block" % operation)
    if block.exists():
        (control / ("%s.waiting" % operation)).write_text("", encoding="utf-8")
        while block.exists():
            time.sleep(BLOCK_POLL_SECONDS)
    delay = control / ("%s.sleep" % operation)
    if delay.exists():
        time.sleep(float(delay.read_text(encoding="utf-8")))
    code = exit_code(control, operation)
    silent = (control / ("%s.silent" % operation)).exists()
    if operation == "list" and code == 0 and not silent:
        sys.stdout.write((control / LISTING).read_text(encoding="utf-8"))
    return code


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


def device(name, model, runtime, udid, state="Shutdown", available=True):
    """One device for `FakeXcrun.set_devices`; `model` and `runtime` are display names."""
    return {"name": name, "model": model, "runtime": runtime, "udid": udid, "state": state,
            "available": available}


def identifier_of(prefix, display_name):
    return prefix + display_name.replace(" ", "-").replace(".", "-")


def simctl_listing(devices):
    """The `xcrun simctl list -j` document for these devices: keyed by runtime identifier,
    with `runtimes` and `devicetypes` carrying the display names."""
    by_runtime = {}
    runtimes = {}
    device_types = {}
    for entry in devices:
        runtime_id = identifier_of(RUNTIME_PREFIX, entry["runtime"])
        type_id = identifier_of(DEVICE_TYPE_PREFIX, entry["model"])
        runtimes[runtime_id] = entry["runtime"]
        device_types[type_id] = entry["model"]
        by_runtime.setdefault(runtime_id, []).append({
            "udid": entry["udid"],
            "name": entry["name"],
            "state": entry["state"],
            "isAvailable": entry["available"],
            "deviceTypeIdentifier": type_id,
        })
    return {
        "devicetypes": [{"identifier": i, "name": n} for i, n in sorted(device_types.items())],
        "runtimes": [{"identifier": i, "name": n, "isAvailable": True}
                     for i, n in sorted(runtimes.items())],
        "devices": by_runtime,
        "pairs": {},
    }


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

    def set_devices(self, devices):
        self.set_listing_text(json.dumps(simctl_listing(devices)))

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
        """Calls to `operation` wait from now until `release_block`."""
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
