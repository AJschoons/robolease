"""What the lease suites share: a scratch directory holding a spec, a store, a fake `xcrun` and a
fake `ps`, and `bin/robolease` and `bin/robolease-admin` run against them as subprocesses with
`tests.support.scratch_env`.

Not a suite: `tests/run.sh` runs `tests/test_*.py` only.
"""
import fcntl
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tests.fake_android import EMU_KILL, EMULATOR_STARTED, KILL_SERVER, SNAPSHOT_SAVE, FakeAndroid
from tests.fake_ps import FakePs
from tests.fake_xcrun import (
    DEVICE_LIST, LOCK_STATE, FakeXcrun, device, device_listing, device_option_of, operation_of, simctl_listing,
)
from tests.support import CLEARED, scratch_env

ROOT = Path(__file__).resolve().parent.parent
ROBOLEASE = ROOT / "bin" / "robolease"
ADMIN = ROOT / "bin" / "robolease-admin"
TIMEOUT = 60

KIND = "ios-simulator"
MODEL = "iPhone 17 Pro"
RUNTIME = "iOS 27.2"
OWNER = "session-abc"
OTHER_OWNER = "session-def"
THIRD_OWNER = "session-ghi"
DEFAULT_TIME_LIMIT = {"type": "ttl", "seconds": 43200}

# Liveness and the clock. The seams are not documented flags or variables ("All units").
CLOCK_SEAM = "_ROBOLEASE_NOW"
SHUTDOWN_LIMIT_SEAM = "_ROBOLEASE_SHUTDOWN_TIMEOUT"
CLOCK = 1795000000
GONE_PID = 999999
UNSIGNALLABLE_PID = 1
STARTED = "Sun Nov 22 10:00:00 2026"
RESTARTED = "Mon Nov 23 09:00:00 2026"

# Listing sources. The seams are not documented flags or variables ("All units").
RETRY_WAIT_SEAM = "_ROBOLEASE_LIST_RETRY_WAIT"
LIST_LIMIT_SEAM = "_ROBOLEASE_LIST_TIMEOUT"

# `robolease run`: the command it is handed, the launcher that fixes its pid first, and how long a
# test waits on one observable step of a run before failing.
PYTHON = "/usr/bin/python3"
PROBE = ROOT / "tests" / "run_probe.py"
LAUNCHER = ROOT / "tests" / "run_launcher.py"
RUN_STEP_TIMEOUT = 30
POLL_SECONDS = 0.02
DEVICE_VARIABLES = ("ROBOLEASE_DEVICE_IDS", "ROBOLEASE_DEVICE_ID", "ROBOLEASE_SLOTS")

# A physical iPhone or iPad (robolease-013): the kind, slot 20's row as "Formats" declares it, and
# fixture UDIDs, 8-16 hex with each group one repeated digit, which the personal-details check
# passes. `DEVICE_LIST_LIMIT_SEAM` is the device listing's limit in seconds (D4's 5 when unset), an
# undocumented seam like `LIST_LIMIT_SEAM`.
DEVICE_KIND = "ios-device"
PHONE_SLOT = 20
PHONE_NAME = "Example Phone"
PHONE_UDID = "00000000-1111111111111111"
SECOND_PHONE_UDID = "22222222-3333333333333333"
DEVICE_LIST_LIMIT_SEAM = "_ROBOLEASE_DEVICE_LIST_TIMEOUT"
# A second declared device, for a request that sees two: slot 21, its label, `SECOND_PHONE_UDID`.
SECOND_PHONE_SLOT = 21
SECOND_PHONE_NAME = "Example Phone 2"

# `--wait`: the seam for the seconds between a waiter's tries (1 when unset), the interval the
# waiting suites use instead, and a ticket's shape as the store holds it (D17, Formats).
WAIT_POLL_SEAM = "_ROBOLEASE_WAIT_POLL"
QUICK_POLL = 0.1
# A ticket a waiter writes: D17's shape, with the `kind` of D15.
TICKET_KEYS = {"schema", "ticket", "owner", "devices", "runtime", "queued_at", "polled_at", "kind"}
TICKET_FORM = re.compile(r"[A-Za-z0-9-]{1,64}")

# `robolease-admin converge`: a second model, the identifiers the fake gives `MODEL` and `RUNTIME`,
# and a second runtime identifier for a second runtime of `RUNTIME`'s name (D4, D8). Neither
# identifier holds the other, so a test that finds one in a line has not found the other.
OTHER_MODEL = "iPhone 16e"
TYPE_ID = "com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro"
RUNTIME_ID = "com.apple.CoreSimulator.SimRuntime.iOS-27-2"
SECOND_RUNTIME_ID = "com.apple.CoreSimulator.SimRuntime.second.iOS-27-2"

# What kind of entry a converge line is. The brief fixes no wording, so a suite reads a line's kind
# from a word with one of these stems, in any case (assumed Q1 of the unit's behavior table).
CREATE_LINE = re.compile("creat", re.IGNORECASE)
DELETE_LINE = re.compile("delet", re.IGNORECASE)
WAITING_LINE = re.compile("wait", re.IGNORECASE)
SKIPPED_LINE = re.compile("skip", re.IGNORECASE)
FAILED_LINE = re.compile("fail", re.IGNORECASE)
# A size converge could not read is printed as unknown (D11; assumed Q2).
UNKNOWN_SIZE_LINE = re.compile("unknown", re.IGNORECASE)

# `given_spec` writes no `bloat_gb` key unless one is given; any JSON value may be (D11).
ABSENT = object()

# The adapter's hook script, run as the harness runs it: `/usr/bin/python3 <script> <event>` with
# the payload on standard input. Its owner walk's per-call limit is an undocumented seam
# ("All units"); the rest are the variables the brief names.
HOOK_SCRIPT = ROOT / "adapters" / "claude-code" / "scripts" / "robolease_hook.py"
HOOK_PS_LIMIT_SEAM = "_ROBOLEASE_HOOK_PS_TIMEOUT"
ENV_FILE_VARIABLE = "CLAUDE_ENV_FILE"
AUTO_VARIABLE = "ROBOLEASE_AUTO"
RUNTIME_VARIABLE = "ROBOLEASE_RUNTIME"
SPEC_VARIABLE = "ROBOLEASE_SPEC"
EARLIER_ENV_LINE = "export EXAMPLE_EARLIER=1"
FIRST_ANCESTOR_PID = 4101

# Session end: the event's argument, and the hook script's wait for the release it starts, an
# undocumented seam in seconds like `cli.py`'s (D12; "All units"). `release`'s clock reading under
# the lock after its fetch is the second seam: integer seconds, read by `release` only (D11).
SESSION_END_EVENT = "session-end"
HOOK_END_WAIT_SEAM = "_ROBOLEASE_HOOK_END_WAIT"
AFTER_FETCH_CLOCK_SEAM = "_ROBOLEASE_NOW_AFTER_FETCH"
# The hook's limit, in seconds, on the `robolease status` a switch start runs; a test seam read as
# the guard's `_ROBOLEASE_GUARD_STATUS_TIMEOUT` is; 10 when unset.
HOOK_STATUS_LIMIT_SEAM = "_ROBOLEASE_HOOK_STATUS_TIMEOUT"

# The guard (U5): run as the harness runs it, `/usr/bin/python3 <script>` with the payload on
# standard input. Its limit on `robolease status` is an undocumented seam in seconds (D7).
GUARD_SCRIPT = ROOT / "adapters" / "claude-code" / "scripts" / "robolease_guard.py"
WALK_SCRIPT = ROOT / "adapters" / "claude-code" / "scripts" / "robolease_walk.py"
GUARD_VARIABLE = "ROBOLEASE_GUARD"
GUARD_STATUS_LIMIT_SEAM = "_ROBOLEASE_GUARD_STATUS_TIMEOUT"
SIMULATOR_TOOL = "mcp__Claude_Code_iOS_Simulator__control"

# The guard's limit on the `acquire` it runs at a session's first need, an undocumented seam in
# seconds read as the status limit's is (D12; 20 when unset).
GUARD_ACQUIRE_LIMIT_SEAM = "_ROBOLEASE_GUARD_ACQUIRE_TIMEOUT"

# The guard's refusal text for a refusal that leased nothing: prefix, the refusing rule's sentence,
# what the session holds, then the rules sentence.
BASE_REFUSED = "RoboLease refused this command: "
BASE_RULES_SENTENCE = " `robolease rules` prints the rules."
BASE_SIMCTL_DEVICE = ("an `xcrun simctl` command must name a device this session holds, and never `booted`, "
                      "`all` or another device.")
BASE_SIMCTL_POOL = ("`xcrun simctl` create, clone, delete, erase, rename, upgrade and runtime change the "
                    "devices the pool is made of, and are the maintainer's.")
BASE_XCODEBUILD_DESTINATION = ("an `xcodebuild` destination must be `id=` a device this session holds, a "
                               "`generic/` destination or the Mac.")
BASE_XCODEBUILD_TEST = "`xcodebuild test` with no `-destination` picks a device itself."
BASE_KILL = "killing a simulator process stops the devices of every session on this machine."
BASE_ADMIN = "`robolease-admin` is the maintainer's command."
BASE_OPAQUE = ("the command runs text the guard cannot read, such as `$(…)`, a backquote, a here-document, "
               "or a command given to `eval`, `bash`, `sh`, `zsh` or `xargs`, and that text names a simulator "
               "or device tool; run that tool as a command of its own, written out.")
BASE_TOOL_INPUT = "the simulator tool must name a device this session holds as its `udid`."
BASE_DEVICECTL_DEVICE = ("an `xcrun devicectl device` command must name a physical device this session holds, "
                         "once, as `--device <id>`, and carry no other single-dash word holding `d`, since "
                         "`devicectl` may read it as `-d`.")
BASE_HELD_NONE = (" This session holds no device: `robolease acquire --owner %s` leases one and prints its "
                  "device_id.")
BASE_HELD_NONE_UNNAMED = " This session holds no device it can name."
BASE_HELD_ONE = (" This session holds the simulator %s: aim `xcrun simctl` at that id, and `xcodebuild` at "
                 "`-destination id=%s`.")
BASE_HELD_PHYSICAL_ONE = (" This session holds the physical device %s: aim `xcrun devicectl device` at "
                          "`--device %s`, and `xcodebuild` at `-destination id=%s`.")
# A device id's shapes as fixtures write them: a simulator's, and a physical device's UDID.
SIMULATOR_ID_SHAPE = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
PHYSICAL_ID_SHAPE = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{16}")


def base_refusal(rule, held):
    """A refusal as the guard prints it when it leased nothing: `rule`'s sentence, then `held`, the sentence saying
    what the session holds."""
    return BASE_REFUSED + rule + held + BASE_RULES_SENTENCE


def base_refusal_holding_nothing(rule, owner=None):
    """The refusal for a session that holds nothing: the `acquire` line for `owner`, or, with
    `owner` None (no id in the owner form), the sentence that names none."""
    return base_refusal(rule, BASE_HELD_NONE_UNNAMED if owner is None else BASE_HELD_NONE % owner)


# A `robolease` put first on PATH for the hook script: it records each argument list, then runs
# the checkout's `bin/robolease` with it; or, told to, answers with fixed output instead: for one
# verb (`answer-<verb>.json`) before every verb (`answer.json`), and with `gone_after` it removes
# itself once it has answered, so the next `robolease` cannot run.
RECORDER_SOURCE = """#!/usr/bin/python3
import json
import os
import sys
import time

CONTROL = %(control)r
ROBOLEASE = %(robolease)r

with open(os.path.join(CONTROL, "calls.jsonl"), "a", encoding="utf-8") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\\n")
verb = sys.argv[1] if len(sys.argv) > 1 else ""
answers = [os.path.join(CONTROL, "answer-" + verb + ".json")] if verb.isalpha() else []
answers.append(os.path.join(CONTROL, "answer.json"))
for answer in answers:
    if os.path.exists(answer):
        with open(answer, encoding="utf-8") as source:
            reply = json.load(source)
        time.sleep(reply.get("delay", 0))
        sys.stdout.write(reply["stdout"])
        sys.stderr.write(reply["stderr"])
        sys.stdout.flush()
        sys.stderr.flush()
        if reply.get("gone_after"):
            os.remove(os.path.realpath(__file__))
        sys.exit(reply["exit"])
extra = os.path.join(CONTROL, "stderr.txt")
if os.path.exists(extra):
    with open(extra, encoding="utf-8") as source:
        sys.stderr.write(source.read())
    sys.stderr.flush()
os.execv(ROBOLEASE, [ROBOLEASE] + sys.argv[1:])
"""


def device_id(n):
    """`00000000-0000-0000-0000-00000000000n`, the only device ids a fixture uses."""
    return "00000000-0000-0000-0000-%012d" % n


def row(slot, name, runtime=RUNTIME, model=MODEL, runtime_id=None):
    """One spec row (D4), with a `runtime_id` key only when `runtime_id` is not None."""
    entry = {"slot": slot, "kind": KIND, "name": name, "model": model, "runtime": runtime}
    if runtime_id is not None:
        entry["runtime_id"] = runtime_id
    return entry


def sim(name, n, runtime=RUNTIME, model=MODEL, state="Shutdown", available=True, runtime_id=None,
        data_path=None):
    """One listed device with id `device_id(n)`, on the runtime `runtime_id` names when given, with
    `data_path` as its `dataPath` when given."""
    return device(name, model, runtime, device_id(n), state=state, available=available,
                  runtime_id=runtime_id, data_path=None if data_path is None else str(data_path))


def now():
    return int(time.time())


def time_limit(seconds):
    """Time-limit evidence (D5)."""
    return {"type": "ttl", "seconds": seconds}


def pid_evidence(pid, started=STARTED):
    """Pid evidence (D5, D20)."""
    return {"type": "pid", "pid": pid, "started": started}


def lease(slot, name, n, owner=OTHER_OWNER, runtime=RUNTIME, cwd="/Users/you/work/app",
          evidence=None, acquired_at=None, renewed_at=None, state="held", releasing_at=None,
          clock=None):
    """One stored lease in the D5 shape. Defaults keep it alive under every reaping rule: a
    time limit of 43,200 seconds renewed a minute ago, on a device the test lists. `clock` is
    the "now" that minute is counted back from; the real clock when None."""
    recent = (now() if clock is None else clock) - 60
    return {
        "schema": 1,
        "slot": slot,
        "kind": KIND,
        "device_id": device_id(n),
        "name": name,
        "runtime": runtime,
        "owner": owner,
        "evidence": dict(DEFAULT_TIME_LIMIT) if evidence is None else evidence,
        "cwd": cwd,
        "acquired_at": recent if acquired_at is None else acquired_at,
        "renewed_at": recent if renewed_at is None else renewed_at,
        "state": state,
        "releasing_at": releasing_at,
    }


def device_row(slot=PHONE_SLOT, name=PHONE_NAME, udid=PHONE_UDID, **extra):
    """One `ios-device` spec row (robolease-013 D2): slot, kind, name and udid, with no `udid` key
    when `udid` is ABSENT, and any `extra` keys added as given."""
    entry = {"slot": slot, "kind": DEVICE_KIND, "name": name}
    if udid is not ABSENT:
        entry["udid"] = udid
    entry.update(extra)
    return entry


def device_lease(slot=PHONE_SLOT, name=PHONE_NAME, udid=PHONE_UDID, owner=OTHER_OWNER, cwd="/Users/you/work/app",
                 evidence=None, acquired_at=None, renewed_at=None, state="held", releasing_at=None,
                 runtime=None, clock=None):
    """One stored `ios-device` lease in "Formats"' shape (D9): `device_id` the UDID, `runtime` null.
    Defaults keep it alive as `lease`'s do: a time limit of 43,200 seconds renewed a minute before
    `clock`, the real clock when None."""
    recent = (now() if clock is None else clock) - 60
    return {
        "schema": 1,
        "slot": slot,
        "kind": DEVICE_KIND,
        "device_id": udid,
        "name": name,
        "runtime": runtime,
        "owner": owner,
        "evidence": dict(DEFAULT_TIME_LIMIT) if evidence is None else evidence,
        "cwd": cwd,
        "acquired_at": recent if acquired_at is None else acquired_at,
        "renewed_at": recent if renewed_at is None else renewed_at,
        "state": state,
        "releasing_at": releasing_at,
    }


def run_owner(pid):
    """The owner a run's leases carry: `run-<the wrapper's pid>` (D7)."""
    return "run-%d" % pid


def ticket(name, owner, devices=1, runtime=RUNTIME, queued_at=CLOCK, polled_at=CLOCK, kind=None):
    """One stored ticket in the Formats shape (D17): a place in the queue, `name` its `ticket`
    value. With no waiter behind it, it stays only while `polled_at` is 30 seconds old or less.
    It has a `kind` key (D15) only when `kind` is given: a stored ticket without one is a
    simulator's."""
    entry = {"schema": 1, "ticket": name, "owner": owner, "devices": devices, "runtime": runtime,
             "queued_at": queued_at, "polled_at": polled_at}
    if kind is not None:
        entry["kind"] = kind
    return entry


def device_ticket(name, owner, slot=None, devices=1, queued_at=CLOCK, polled_at=CLOCK):
    """One stored ticket of kind `ios-device` (robolease-013 D12, Formats): the base's keys with
    `kind` `ios-device` and `runtime` null, and `slot` only when the request named one."""
    entry = {"schema": 1, "ticket": name, "owner": owner, "devices": devices, "runtime": None,
             "queued_at": queued_at, "polled_at": polled_at, "kind": DEVICE_KIND}
    if slot is not None:
        entry["slot"] = slot
    return entry


def on_request_row(slot, name, runtime=RUNTIME, on_request=True):
    """One `ios-simulator` spec row carrying `on_request` as given, which may be any JSON value."""
    entry = row(slot, name, runtime=runtime)
    entry["on_request"] = on_request
    return entry


def slot_ticket(name, owner, slot, runtime=RUNTIME, queued_at=CLOCK, polled_at=CLOCK):
    """One stored ticket of a simulator slot request: the base's keys with `kind` `ios-simulator`,
    `slot`, and `runtime` the slot's row's runtime text."""
    entry = ticket(name, owner, runtime=runtime, queued_at=queued_at, polled_at=polled_at)
    entry.update(kind=KIND, slot=slot)
    return entry


class OnRequestPool:
    """A mixin for a `LeaseTestCase`: slots 1 and 2 ordinary, `Example Sim 1` and `Example Sim 2`;
    slots 12 and 13 on request, `Example Sim 12` and `Example Sim 13`; all on iOS 27.2, listed and
    shut down, each `device_id(slot)`."""

    POOL_ROWS = (row(1, "Example Sim 1"), row(2, "Example Sim 2"),
                 on_request_row(12, "Example Sim 12"), on_request_row(13, "Example Sim 13"))

    def given_on_request_pool(self, *extra_rows, booted=()):
        """The four rows and their devices, plus `extra_rows` in the spec; a slot in `booted` is
        listed booted."""
        self.given_spec(list(self.POOL_ROWS) + list(extra_rows))
        self.given_devices(*(sim(entry["name"], entry["slot"], state="Booted" if entry["slot"] in booted else "Shutdown")
                             for entry in self.POOL_ROWS))


def reservation(slot, note=None, reserved_at=CLOCK):
    """One stored reservation in 006-reserve's D2 shape: the maintainer's claim on slot `slot`,
    with `note` (None when there is none) and `reserved_at` in whole seconds."""
    return {"schema": 1, "slot": slot, "note": note, "reserved_at": reserved_at}


def waiting_entry(entry):
    """What `status --json` lists under `waiting` for a stored ticket (D20), with the `kind` and
    `slot` every entry carries (D12, D13): a ticket stored without `kind` is
    `ios-simulator`, and one that names no slot has `slot` null."""
    return {"owner": entry["owner"], "devices": entry["devices"], "runtime": entry["runtime"],
            "queued_at": entry["queued_at"], "kind": entry.get("kind", KIND), "slot": entry.get("slot")}


class Probe:
    """`tests/run_probe.py` as a run's command, with the directory it reports into."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True)

    def command(self, *options):
        """The argument list after `--`: the probe, its report directory, then `options`."""
        return [PYTHON, str(PROBE), str(self.directory)] + list(options)

    def has_started(self):
        return (self.directory / "report.json").exists()

    def report(self):
        """What the probe saw when it started, or None when it never started."""
        path = self.directory / "report.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def device_variables(self):
        """The three device variables as the probe saw them; None for one it did not have."""
        env = self.report()["env"]
        return {name: env.get(name) for name in DEVICE_VARIABLES}

    def variables(self, *names):
        """The variables `names` as the probe saw them; None for one it did not have."""
        env = self.report()["env"]
        return {name: env.get(name) for name in names}

    def signals(self):
        """The signal numbers the probe received, oldest first."""
        path = self.directory / "signals"
        if not path.exists():
            return []
        return [int(line) for line in path.read_text(encoding="utf-8").split()]

    def let_go(self):
        """A probe given `--wait` ends now."""
        if self.directory.exists():
            (self.directory / "go").write_text("", encoding="utf-8")


def contents_of(path):
    """What a test compares before and after a command: a file's bytes (read even when its mode
    forbids it, the mode put back), a directory's entry names, or None when nothing is there."""
    path = Path(path)
    if not os.path.lexists(str(path)):
        return None
    if path.is_dir():
        return ("directory", sorted(os.listdir(str(path))))
    mode = stat.S_IMODE(os.stat(str(path)).st_mode)
    if mode & stat.S_IRUSR:
        return path.read_bytes()
    os.chmod(str(path), mode | stat.S_IRUSR)
    try:
        return path.read_bytes()
    finally:
        os.chmod(str(path), mode)


def lines_with(text, *facts, kind=None, without=()):
    """The lines of `text` holding every one of `facts`, a word of `kind` when given, and none of
    `without`."""
    return [line for line in text.splitlines()
            if all(fact in line for fact in facts) and (kind is None or kind.search(line))
            and not any(other in line for other in without)]


def lines_naming(text, number):
    """The lines of `text` holding `number` as a whole word."""
    pattern = re.compile(r"(?<!\w)(?<!\d\.)%d(?!\w|\.\d)" % number)
    return [line for line in text.splitlines() if pattern.search(line)]


def slot_lines_with(text, slot, *facts):
    """The lines of `text` naming `slot` as a whole number and holding every one of `facts`."""
    return [line for line in lines_with(text, *facts) if lines_naming(line, slot)]


def both_streams(result):
    """Standard output, then standard error: where a test looks for a fact the brief says a
    command prints without naming the stream."""
    return result.stdout + "\n" + result.stderr


def json_objects_in(text):
    """Every JSON object standing on its own in `text`, outermost only, in order: what is left
    when the prose around them is ignored, whether each takes one line or several."""
    decoder = json.JSONDecoder()
    found = []
    index = text.find("{")
    while index != -1:
        try:
            value, end = decoder.raw_decode(text, index)
        except ValueError:
            index = text.find("{", index + 1)
            continue
        if isinstance(value, dict):
            found.append(value)
        index = text.find("{", end)
    return found


class LeaseTestCase(unittest.TestCase):
    """A fresh scratch directory per test. The state directory is not created until a test
    seeds a store, so every command also meets a missing one (ST1)."""

    def setUp(self):
        self.scratch = Path(os.path.realpath(tempfile.mkdtemp(prefix="lease-")))
        self.addCleanup(shutil.rmtree, str(self.scratch), True)
        self.home = self.scratch / "home"
        self.home.mkdir()
        self.work = self.scratch / "work"
        self.work.mkdir()
        self.spec_path = self.scratch / "pool.json"
        self.state_dir = self.scratch / "state"
        self.store_path = self.state_dir / "leases.json"
        self.lock_path = self.state_dir / "leases.lock"
        self.cache_path = self.state_dir / "listing.json"
        self.fake = FakeXcrun(self.scratch)
        self.ps = FakePs(self.scratch)
        self.seams = {}

    # MARK: Given

    def given_spec(self, rows, default_runtime=RUNTIME, path=None, bloat_gb=ABSENT):
        """The spec file; with a top-level `bloat_gb` only when one is given, written as JSON
        writes it (`float("nan")` as `NaN`, `float("inf")` as `Infinity`)."""
        target = self.spec_path if path is None else Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        document = {"schema": 1, "default_runtime": default_runtime, "devices": list(rows)}
        if bloat_gb is not ABSENT:
            document["bloat_gb"] = bloat_gb
        target.write_text(json.dumps(document), encoding="utf-8")
        return target

    def given_devices(self, *devices, runtimes=(), device_types=()):
        """The fake lists `devices`, and also `runtimes` (`fake_xcrun.runtime`) and `device_types`
        (model names) with no device on them."""
        self.fake.set_devices(list(devices), runtimes, device_types)

    def given_store(self, *leases, waiters=None, reservations=None):
        """The store holding `leases`, `waiters` as its queue and `reservations` as its
        reservations. With `waiters` None the file has no `waiters` key (D17: absent reads as
        empty), and with `reservations` None no `reservations` key (006-reserve's D2, the same)."""
        document = {"schema": 1, "leases": list(leases)}
        if waiters is not None:
            document["waiters"] = list(waiters)
        if reservations is not None:
            document["reservations"] = list(reservations)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(json.dumps(document, indent=2), encoding="utf-8")

    def given_clock(self, seconds):
        """Every command this test runs takes `seconds` as now (the clock seam)."""
        self.seams[CLOCK_SEAM] = str(seconds)

    def given_shutdown_limit(self, seconds):
        """Every `release` this test runs gives a shutdown `seconds` before going on."""
        self.seams[SHUTDOWN_LIMIT_SEAM] = str(seconds)

    def given_retry_wait(self, seconds):
        """A `simctl list` that exits non-zero is followed by a wait of `seconds`, not 2 (the
        retry-wait seam)."""
        self.seams[RETRY_WAIT_SEAM] = str(seconds)

    def given_real_retry_wait(self):
        """The retry wait is the command's own 2 seconds."""
        self.seams.pop(RETRY_WAIT_SEAM, None)

    def given_wait_poll(self, seconds):
        """A waiter this test starts tries again every `seconds`, not every second (the
        wait-poll seam)."""
        self.seams[WAIT_POLL_SEAM] = str(seconds)

    def given_real_wait_poll(self):
        """A waiter tries again at the command's own rate, about once a second (D16)."""
        self.seams.pop(WAIT_POLL_SEAM, None)

    def given_list_limit(self, seconds):
        """A `simctl list` still running after `seconds`, not 60, is given up (the list-limit seam)."""
        self.seams[LIST_LIMIT_SEAM] = str(seconds)

    def given_device_listing(self, *entries, json_version=5):
        """`devicectl list devices` lists `entries` (`fake_xcrun.physical_device`,
        `simulated_device`) under a listing whose `info.jsonVersion` is `json_version`."""
        self.fake.set_device_listing(device_listing(*entries, json_version=json_version))

    def given_device_list_limit(self, seconds):
        """A `devicectl list devices` still running after `seconds`, not 5, is given up (the
        device-list-limit seam)."""
        self.seams[DEVICE_LIST_LIMIT_SEAM] = str(seconds)

    def given_bytes(self, path, data):
        """`path` holds exactly `data`, its parent directories made. Returns the path."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def given_json(self, path, document):
        return self.given_bytes(path, json.dumps(document).encode("utf-8"))

    def given_cache(self, devices, fetched_at):
        """listing.json in the state directory, in the Formats shape, holding the `simctl list -j`
        document for `devices`. Returns the document."""
        document = {"schema": 1, "fetched_at": fetched_at, "listing": simctl_listing(list(devices))}
        self.given_json(self.cache_path, document)
        return document

    def given_listing_file(self, devices, name="supplied-listing.json"):
        """A `simctl list -j` document for `devices` in a file under the scratch directory, for
        `--listing`. Returns its path."""
        return self.given_json(self.scratch / name, simctl_listing(list(devices)))

    def replace_listing_file(self, path, devices):
        """Replaces the `--listing` file at `path` whole, so a command reading it meanwhile sees
        the old document or the new one, never a part."""
        partial = Path(str(path) + ".partial")
        partial.write_text(json.dumps(simctl_listing(list(devices))), encoding="utf-8")
        os.replace(str(partial), str(path))

    def edit_under_lock(self, path, change):
        """Applies `change` to the JSON document at `path` (the store or the listing cache) and
        replaces the file whole, holding the store's lock as every command does: a command running
        meanwhile neither loses the edit nor sees half of it."""
        with open(str(self.lock_path), "a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                document = json.loads(Path(path).read_text(encoding="utf-8"))
                change(document)
                partial = Path(str(path) + ".test-edit")
                partial.write_text(json.dumps(document), encoding="utf-8")
                os.replace(str(partial), str(path))
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def given_unopenable(self, path):
        """`path` exists but may not be opened: mode 000 until the test ends."""
        os.chmod(str(path), 0)
        self.addCleanup(os.chmod, str(path), 0o700)

    def given_live_owner(self, started=STARTED):
        """The test process is a live pid the command may signal; `ps` reports `started` for it.
        Returns the pid."""
        pid = os.getpid()
        self.ps.set_start(pid, started)
        return pid

    def data_path_of(self, n):
        """Where device `<n>`'s `dataPath` points, `<scratch>/Devices/<id>/data`, as `simctl` lays a
        device out; the device's folder is its parent (D11). Nothing is made."""
        return self.scratch / "Devices" / device_id(n) / "data"

    def given_device_folder(self, n, size, beside_data=False, sparse=False):
        """Device `<n>`'s folder holding one regular file of exactly `size` bytes: two folders down
        inside `data`, or with `beside_data` next to `data` in the device's folder, `data` then
        empty. With `sparse` the file is only extended to `size`, so no disk is spent on it.
        Returns the `dataPath`."""
        data = self.data_path_of(n)
        data.mkdir(parents=True, exist_ok=True)
        if beside_data:
            target = data.parent / "device.bin"
        else:
            target = data / "Library" / "Caches" / "blob.bin"
            target.parent.mkdir(parents=True, exist_ok=True)
        with open(str(target), "wb") as handle:
            if sparse:
                handle.truncate(size)
            else:
                handle.write(b"x" * size)
        return data

    def given_folder(self, *parts):
        folder = self.work.joinpath(*parts)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def given_probe(self, name="probe"):
        """A probe to hand to `run`, let go at cleanup so none outlives the test."""
        probe = Probe(self.scratch / name)
        self.addCleanup(probe.let_go)
        return probe

    def given_never_started_command(self, name="started"):
        """An argument list after `--` that, if it ever runs, creates a marker file. Returns
        (the list, the marker's path)."""
        marker = self.scratch / name
        return ["sh", "-c", ': > "$1"', "sh", str(marker)], marker

    def given_wrapper_start_readable(self, started=STARTED):
        """The fake `ps` reports `started` for every pid the test set nothing for, so a wrapper
        reads its own start time. Unset, a wrapper's start time is unreadable."""
        self.ps.set_default_start(started)

    def given_unwritable(self, directory):
        """`directory` may be read and entered but not written, until the test ends."""
        os.chmod(str(directory), 0o555)
        self.addCleanup(os.chmod, str(directory), 0o755)

    # MARK: When

    def env(self, **variables):
        """scratch_env, the fake `ps` and the fake `xcrun` first on PATH, ROBOLEASE_STATE_DIR under
        the scratch directory; a variable given as None is removed."""
        env = self.ps.env_for(self.fake.env_for(scratch_env(self.home, CLEARED)))
        env["ROBOLEASE_STATE_DIR"] = str(self.state_dir)
        env.update(self.seams)
        for name, value in variables.items():
            if value is None:
                env.pop(name, None)
            else:
                env[name] = value
        return env

    def env_at(self, seconds):
        """`env()` with now pinned to `seconds` for that one command (the clock seam)."""
        return self.env(**{CLOCK_SEAM: str(seconds)})

    def robolease(self, *args, env=None, cwd=None):
        return subprocess.run(
            [str(ROBOLEASE)] + list(args),
            cwd=str(self.work if cwd is None else cwd),
            env=self.env() if env is None else env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def start_robolease(self, *args, env=None):
        """Started, not waited for; killed at cleanup if still running."""
        process = subprocess.Popen(
            [str(ROBOLEASE)] + list(args),
            cwd=str(self.work),
            env=self.env() if env is None else env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self._stop, process)
        return process

    @staticmethod
    def _stop(process):
        if process.poll() is None:
            process.kill()
            process.communicate()
        for stream in (process.stdout, process.stderr):
            if stream is not None and not stream.closed:
                stream.close()

    def run_with_open_stdin(self, *args):
        """Runs with standard input an open pipe that never sends and is never closed while the
        command runs (LS2). Returns (exit code, stdout) or fails the test if it does not exit."""
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            process = subprocess.Popen(
                [str(ROBOLEASE)] + list(args),
                cwd=str(self.work),
                env=self.env(),
                stdin=subprocess.PIPE,
                stdout=out,
                stderr=err,
            )
            try:
                code = process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                code = None
            finally:
                process.stdin.close()
            if code is None:
                self.fail("still running after 30 s with standard input open and silent")
            out.seek(0)
            return code, out.read().decode("utf-8")

    def robolease_with_stdin(self, stdin, *args):
        """Runs with standard input the file descriptor `stdin`, or with descriptor 0 closed in
        the child when `stdin` is None."""
        return subprocess.run(
            [str(ROBOLEASE)] + list(args),
            cwd=str(self.work),
            env=self.env(),
            stdin=subprocess.DEVNULL if stdin is None else stdin,
            preexec_fn=(lambda: os.close(0)) if stdin is None else None,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def robolease_with_input(self, data, *args):
        """Runs with `data` on standard input, which is then closed."""
        return subprocess.run(
            [str(ROBOLEASE)] + list(args),
            cwd=str(self.work),
            env=self.env(),
            input=data,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def robolease_run(self, *args, env=None, cwd=None, input=None):
        """`robolease run --spec <the scratch spec> <args>`, waited for. Standard input is empty,
        or `input` then closed."""
        return subprocess.run(
            [str(ROBOLEASE), "run", "--spec", str(self.spec_path)] + list(args),
            cwd=str(self.work if cwd is None else cwd),
            env=self.env() if env is None else env,
            stdin=subprocess.DEVNULL if input is None else None,
            input=input,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def _start_in_background(self, argv, env, cwd):
        """Started with standard output and error going to files under the scratch directory, not
        pipes: a command that outlives a killed wrapper would hold a pipe open. Killed at cleanup
        if still running."""
        self.started_runs = getattr(self, "started_runs", 0) + 1
        out_path = self.scratch / ("run-%d.out" % self.started_runs)
        err_path = self.scratch / ("run-%d.err" % self.started_runs)
        with open(str(out_path), "w") as out, open(str(err_path), "w") as err:
            process = subprocess.Popen(argv, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=out,
                                       stderr=err)
        process.stdout_path = out_path
        process.stderr_path = err_path
        self.addCleanup(self._kill_if_running, process)
        return process

    @staticmethod
    def _kill_if_running(process):
        if process.poll() is None:
            process.kill()
            process.wait()

    def start_robolease_run(self, *args, env=None, cwd=None):
        """`robolease run --spec <the scratch spec> <args>`, started and not waited for; its pid is
        the wrapper's. `process.stderr_path` holds its standard error."""
        return self._start_in_background([str(ROBOLEASE), "run", "--spec", str(self.spec_path)] + list(args),
                                         self.env() if env is None else env, self.work if cwd is None else cwd)

    def launch_robolease_run(self, *args, env=None):
        """`robolease run --spec <the scratch spec> <args>` through the launcher: the process,
        whose pid is the wrapper's to be, waits until `let_launched_run_go`. Killed at cleanup
        if still running."""
        self.launch_go = self.scratch / "launch-go"
        pid_file = self.scratch / "launch-pid"
        process = self._start_in_background(
            [PYTHON, str(LAUNCHER), str(pid_file), str(self.launch_go), str(ROBOLEASE), "run",
             "--spec", str(self.spec_path)] + list(args),
            self.env() if env is None else env, self.work)
        self.wait_until(pid_file.exists, "the launcher to write its pid")
        self.assertEqual(process.pid, int(pid_file.read_text(encoding="utf-8")))
        return process

    def start_acquire(self, owner, *args, env=None):
        """`robolease acquire --owner <owner> --spec <the scratch spec> <args>`, started and not
        waited for, its output going to files as a started run's does (`output_of`). Killed at
        cleanup if still running."""
        return self._start_in_background(
            [str(ROBOLEASE), "acquire", "--owner", owner, "--spec", str(self.spec_path)] + list(args),
            self.env() if env is None else env, self.work)

    @staticmethod
    def output_of(process):
        """(standard output, standard error) of a process started in the background."""
        return (process.stdout_path.read_text(encoding="utf-8"),
                process.stderr_path.read_text(encoding="utf-8"))

    def wait_until_queued(self, process, owner):
        """`owner`'s ticket, once the store holds one. Fails at once if the waiter has exited
        without joining the queue."""
        def is_queued():
            if self.stored_tickets_of(owner):
                return True
            if process.poll() is not None:
                self.fail("the waiter exited %d before joining the queue" % process.returncode)
            return False
        self.wait_until(is_queued, "%s to join the queue" % owner)
        return self.stored_tickets_of(owner)[0]

    def wait_until_polled_after(self, owner, seconds):
        """`owner`'s ticket, once its `polled_at` is later than `seconds`."""
        def is_polled():
            held = self.stored_tickets_of(owner)
            return bool(held) and held[0]["polled_at"] > seconds
        self.wait_until(is_polled, "%s to poll after %d" % (owner, seconds))
        return self.stored_tickets_of(owner)[0]

    def let_launched_run_go(self):
        self.launch_go.write_text("", encoding="utf-8")

    def wait_until(self, predicate, what, timeout=RUN_STEP_TIMEOUT):
        """Polls `predicate` until it is true; fails the test naming `what` after `timeout`."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                return
            time.sleep(POLL_SECONDS)
        self.fail("waited %d s for %s" % (timeout, what))

    @staticmethod
    def true_before(predicate, seconds):
        """Whether `predicate` became true before the real clock read `seconds` since the epoch."""
        while time.time() < seconds:
            if predicate():
                return True
            time.sleep(POLL_SECONDS)
        return False

    def wait_until_started(self, probe):
        self.wait_until(probe.has_started, "the run's command to start")

    def wait_until_signalled(self, probe, number):
        self.wait_until(lambda: number in probe.signals(), "the command to receive signal %d" % number)

    def wait_for_exit(self, process, timeout=RUN_STEP_TIMEOUT):
        """The process's exit status; fails the test if it is still running after `timeout`. Waits
        on the process, not its output: a run's command may outlive it holding that open."""
        try:
            return process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.fail("still running %d s later" % timeout)

    def wait_for_clock(self, seconds):
        """Waits on the real clock until it reads `seconds` since the epoch or later. Only for a
        rule about elapsed time; never to wait for another process."""
        while time.time() < seconds:
            time.sleep(POLL_SECONDS)

    @staticmethod
    def send(process, number):
        """Sends signal `number` to the process's pid only (Landmines: a terminal's Ctrl-C)."""
        os.kill(process.pid, number)

    def acquire(self, owner, *args, env=None, cwd=None):
        return self.robolease("acquire", "--owner", owner, "--spec", str(self.spec_path), *args,
                              env=env, cwd=cwd)

    def release(self, owner, *args, env=None):
        return self.robolease("release", "--owner", owner, "--spec", str(self.spec_path), *args,
                              env=env)

    def start_release(self, owner, *args):
        return self.start_robolease("release", "--owner", owner, "--spec", str(self.spec_path), *args)

    def admin(self, *args, env=None):
        """`bin/robolease-admin <args>`, waited for."""
        return subprocess.run(
            [str(ADMIN)] + list(args),
            cwd=str(self.work),
            env=self.env() if env is None else env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def start_admin(self, *args, env=None):
        """`bin/robolease-admin <args>`, started and not waited for, its output going to files
        (`output_of`). Killed at cleanup if still running."""
        return self._start_in_background([str(ADMIN)] + list(args), self.env() if env is None else env,
                                         self.work)

    def converge(self, *args, env=None):
        """`robolease-admin converge --spec <the scratch spec> <args>`, waited for."""
        return self.admin("converge", "--spec", str(self.spec_path), *args, env=env)

    def start_converge(self, *args):
        return self.start_admin("converge", "--spec", str(self.spec_path), *args)

    def init(self, *args, env=None):
        """`robolease-admin init --spec <the scratch spec> <args>`, waited for."""
        return self.admin("init", "--spec", str(self.spec_path), *args, env=env)

    def start_init(self, *args):
        """`robolease-admin init --spec <the scratch spec> <args>`, started and not waited for."""
        return self.start_admin("init", "--spec", str(self.spec_path), *args)

    def force_release(self, slot, *args, env=None):
        """`robolease-admin release --force --slot <slot> --spec <the scratch spec> <args>`, waited
        for."""
        return self.admin("release", "--force", "--slot", str(slot), "--spec", str(self.spec_path), *args,
                          env=env)

    def start_force_release(self, slot, *args):
        """`robolease-admin release --force --slot <slot> --spec <the scratch spec> <args>`, started
        and not waited for."""
        return self.start_admin("release", "--force", "--slot", str(slot), "--spec", str(self.spec_path), *args)

    def reap(self, *args, env=None):
        """`robolease-admin reap --spec <the scratch spec> <args>`, waited for."""
        return self.admin("reap", "--spec", str(self.spec_path), *args, env=env)

    def reserve(self, slot, *args, env=None):
        """`robolease-admin reserve --slot <slot> --spec <the scratch spec> <args>`, waited for."""
        return self.admin("reserve", "--slot", str(slot), "--spec", str(self.spec_path), *args, env=env)

    def unreserve(self, *args, env=None):
        """`robolease-admin unreserve <args>`, waited for. No `--spec`: its line takes `--slot N`
        and nothing else (006-reserve's D4)."""
        return self.admin("unreserve", *args, env=env)

    def status(self, *args, env=None):
        return self.robolease("status", "--spec", str(self.spec_path), *args, env=env)

    def status_json(self, env=None):
        """(result, the parsed object or None when stdout is empty)."""
        result = self.status("--json", env=env)
        parsed = json.loads(result.stdout) if result.stdout.strip() else None
        return result, parsed

    # MARK: Then

    def stored(self, path=None):
        """The store's whole JSON document, or None when there is no store file."""
        target = self.store_path if path is None else Path(path)
        if not target.exists():
            return None
        return json.loads(target.read_text(encoding="utf-8"))

    def stored_leases(self):
        document = self.stored()
        return [] if document is None else document["leases"]

    def stored_waiters(self):
        """The store's `waiters` as written, or None when there is no store or no such key."""
        document = self.stored()
        return None if document is None else document.get("waiters")

    def stored_reservations(self):
        """The store's `reservations` as written, or None when there is no store or no such key."""
        document = self.stored()
        return None if document is None else document.get("reservations")

    def stored_tickets(self):
        """Every stored ticket; none when there is no store or no `waiters` key."""
        return self.stored_waiters() or []

    def stored_tickets_of(self, owner):
        return [entry for entry in self.stored_tickets() if isinstance(entry, dict) and entry.get("owner") == owner]

    def store_snapshot(self):
        """Bytes, inode and modification time: equal before and after means not rewritten."""
        info = os.stat(str(self.store_path))
        return self.store_path.read_bytes(), info.st_ino, info.st_mtime_ns

    def stored_leases_of(self, owner):
        """Every stored lease `owner` holds, in slot order."""
        return sorted((entry for entry in self.stored_leases() if entry.get("owner") == owner),
                      key=lambda entry: entry["slot"])

    def stored_run_leases(self):
        """Every stored lease whose owner is a run's, in slot order."""
        return sorted((entry for entry in self.stored_leases() if entry.get("owner", "").startswith("run-")),
                      key=lambda entry: entry["slot"])

    def stored_lease_of(self, owner):
        """The one stored lease `owner` holds, or None."""
        held = [entry for entry in self.stored_leases() if entry.get("owner") == owner]
        self.assertLessEqual(len(held), 1, self.stored_leases())
        return held[0] if held else None

    def written_spec(self, path=None):
        """The JSON document in the spec file (the scratch spec unless `path`), or None when no
        file is there."""
        target = self.spec_path if path is None else Path(path)
        if not target.is_file():
            return None
        return json.loads(target.read_text(encoding="utf-8"))

    def written(self, key, path=None):
        """`key`'s value in the spec file (`written_spec`), or None when there is no file or no
        such key."""
        document = self.written_spec(path)
        return None if not isinstance(document, dict) else document.get(key)

    def written_rows(self, path=None):
        """The spec file's `devices`, ordered by slot (D15 does not order them), or None when there
        is no file or no list."""
        rows = self.written("devices", path)
        if not isinstance(rows, list):
            return None
        return sorted(rows, key=lambda entry: entry.get("slot", 0) if isinstance(entry, dict) else 0)

    def cached(self):
        """The listing cache's whole JSON document, or None when there is no cache file."""
        if not self.cache_path.is_file():
            return None
        return json.loads(self.cache_path.read_text(encoding="utf-8"))

    def list_calls(self):
        """How many `simctl list` calls the fake received."""
        return len(self.fake.calls_of("list"))

    def creates(self):
        """The arguments after `simctl create` of every create the fake received, oldest first."""
        return [call["argv"][2:] for call in self.fake.calls_of("create")]

    def deletes(self):
        """The arguments after `simctl delete` of every delete the fake received, oldest first."""
        return [call["argv"][2:] for call in self.fake.calls_of("delete")]

    def changes(self):
        """Every `create` and `delete` the fake received, in the order it received them, each as
        its arguments after `simctl`."""
        return [call["argv"][1:] for call in self.fake.calls()
                if operation_of(call["argv"]) in ("create", "delete")]

    def erases(self):
        """Every `simctl erase` the fake was asked for, as its arguments after `simctl`. The fake
        refuses each one, but records it."""
        return [call["argv"][1:] for call in self.fake.calls() if call["argv"][:2] == ["simctl", "erase"]]

    def runtime_deletes(self):
        """Every `simctl runtime delete` the fake was asked for, as its arguments after `simctl`.
        The fake refuses each one, but records it."""
        return [call["argv"][1:] for call in self.fake.calls()
                if call["argv"][:3] == ["simctl", "runtime", "delete"]]

    def devicectl_calls(self):
        """The arguments after `xcrun` of every `devicectl` call the fake received, oldest first."""
        return [call["argv"] for call in self.fake.devicectl_calls()]

    def device_list_calls(self):
        """The arguments after `xcrun` of every `devicectl list devices` call, oldest first."""
        return [call["argv"] for call in self.fake.calls_of(DEVICE_LIST)]

    def devicectl_operations(self):
        """Every `devicectl` call as its operation, oldest first: `DEVICE_LIST` for a listing,
        `LOCK_STATE` for a wake call, None for any other call."""
        return [operation_of(argv) for argv in self.devicectl_calls()]

    def wake_targets(self):
        """The `--device` value of every `devicectl device info lockState` call, oldest first."""
        return [device_option_of(call["argv"]) for call in self.fake.calls_of(LOCK_STATE)]

    def given_wake_on_lock_state(self, *udids):
        """A device in `udids` the listing shows not connected is listed `connected` once a wake call
        naming it is made (`FakeXcrun.wake_on_lock_state`)."""
        self.fake.wake_on_lock_state(*udids)

    def shutdowns(self):
        """The device ids of every `simctl shutdown` the fake received, oldest first."""
        return [call["argv"][2] for call in self.fake.calls_of("shutdown")]

    def printed_lease(self, result):
        """The one line of JSON `acquire` printed, parsed."""
        self.assertTrue(result.stdout.endswith("\n") and result.stdout.count("\n") == 1,
                        "stdout is not exactly one line: %r" % (result.stdout,))
        return json.loads(result.stdout)

    def assertUnreadableStateError(self, result, path, before):
        """D14's error: exit 5, the file's path on standard error, no traceback, and the file
        as `contents_of` saw it before the command."""
        self.assertEqual(5, result.returncode, result.stderr)
        self.assertIn(str(path), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(before, contents_of(path))

    def assertIsNow(self, value, before, after):
        """Whole seconds since the epoch, taken during the call."""
        self.assertIs(int, type(value), value)
        self.assertTrue(before <= value <= after + 1, "%r not within [%r, %r]" % (value, before, after + 1))


def load_hook_script():
    """The hook script loaded in this process from its path, as a module; loading runs nothing."""
    return load_script("robolease_hook", HOOK_SCRIPT)


def load_walk_script():
    """The owner walk both scripts import, loaded in this process from its path: loading the hook
    script alone leaves its folder off `sys.path`, so the hook would hold its no-walk stand-in."""
    return load_script("robolease_walk", WALK_SCRIPT)


def load_script(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def status_slot(slot, n, owner=None, state="leased"):
    """One `slots` entry of `status --json` for device `device_id(n)`, with only the keys the guard
    reads beside `slot`; `owner` None is a free slot."""
    return {"slot": slot, "state": "free" if owner is None else state, "device_id": device_id(n), "owner": owner}


def status_report(*slots):
    """`status --json`'s object holding `slots`."""
    return {"schema": 1, "source": "fetched", "slots": list(slots), "reaped": [], "waiting": []}


def options_of(argv):
    """An `acquire` argument list's flags, each with its value: {"--owner": "session-abc", ...}."""
    flags, values = argv[1::2], argv[2::2]
    if len(flags) != len(values):
        raise AssertionError("a flag has no value: %r" % (argv,))
    return dict(zip(flags, values))


class HookTestCase(LeaseTestCase):
    """`LeaseTestCase` plus the hook script: a recording `robolease` and the checkout's `bin/` on
    PATH, the spec named by ROBOLEASE_SPEC, and an environment file that already holds one line."""

    def setUp(self):
        super().setUp()
        self.recorder_control = self.scratch / "robolease-calls"
        self.recorder_bin = self.scratch / "robolease-bin"
        self.recorder_control.mkdir()
        self.recorder_bin.mkdir()
        recorder = self.recorder_bin / "robolease"
        recorder.write_text(RECORDER_SOURCE % {"control": str(self.recorder_control),
                                               "robolease": str(ROBOLEASE)}, encoding="utf-8")
        recorder.chmod(0o755)
        self.env_file = self.scratch / "session-env"
        self.env_file.write_text(EARLIER_ENV_LINE + "\n", encoding="utf-8")

    # MARK: Given

    def given_project(self, *parts, marker="App.xcodeproj"):
        """A folder under the work folder holding `marker`: a folder, or a file for Package.swift."""
        folder = self.given_folder(*parts)
        if marker == "Package.swift":
            (folder / marker).write_text("// swift-tools-version:5.9\n", encoding="utf-8")
        else:
            (folder / marker).mkdir()
        return folder

    def given_ancestors(self, *commands):
        """The hook script's ancestors as the fake `ps` reports them, nearest first: its parent,
        this test's own process, runs `commands[0]`, that one's parent `commands[1]`, and so on;
        the last one's parent is process 1. Returns their pids, nearest first."""
        pids = [os.getpid()] + [FIRST_ANCESTOR_PID + index for index in range(len(commands) - 1)]
        parents = pids[1:] + [1]
        for pid, parent, command in zip(pids, parents, commands):
            self.ps.set_process(pid, parent, command)
        return pids

    def given_ps_limit(self, seconds):
        """Each of the owner walk's `ps` calls is given `seconds`, not 5 (the walk's seam)."""
        self.seams[HOOK_PS_LIMIT_SEAM] = str(seconds)

    def given_acquire_stderr(self, text):
        """The recording `robolease` writes `text` to standard error, then runs the real one."""
        (self.recorder_control / "stderr.txt").write_text(text, encoding="utf-8")

    def given_robolease_answering(self, stdout, exit_code=0, stderr=""):
        """The recording `robolease` prints `stdout` and exits `exit_code`, running nothing."""
        (self.recorder_control / "answer.json").write_text(
            json.dumps({"stdout": stdout, "stderr": stderr, "exit": exit_code}), encoding="utf-8")

    def given_env_file_text(self, text):
        """The environment file holds exactly `text`, in place of its one line and newline."""
        self.env_file.write_text(text, encoding="utf-8")

    def given_end_wait(self, seconds):
        """Session end waits at most `seconds`, not 1, for the release it starts (D12's seam)."""
        self.seams[HOOK_END_WAIT_SEAM] = str(seconds)

    def given_default_end_wait(self):
        """Session end waits its own 1 second (D12)."""
        self.seams.pop(HOOK_END_WAIT_SEAM, None)

    def given_hook_status_limit(self, seconds):
        """A switch start gives its `robolease status` `seconds`, not 10."""
        self.seams[HOOK_STATUS_LIMIT_SEAM] = str(seconds)

    # MARK: When

    def hook_env(self, **variables):
        """`env()` plus the recording `robolease` and `bin/` on PATH, ROBOLEASE_SPEC naming the
        scratch spec, and CLAUDE_ENV_FILE naming the scratch environment file; a variable given
        as None is removed."""
        env = self.env()
        env["PATH"] = ":".join([str(self.recorder_bin), str(ROOT / "bin"), env["PATH"]])
        env[SPEC_VARIABLE] = str(self.spec_path)
        env[ENV_FILE_VARIABLE] = str(self.env_file)
        for name, value in variables.items():
            if value is None:
                env.pop(name, None)
            else:
                env[name] = value
        return env

    def hook_env_without_robolease(self, **variables):
        """`hook_env()` with no `robolease` anywhere on PATH."""
        env = self.hook_env(**variables)
        env["PATH"] = ":".join(part for part in env["PATH"].split(":")
                               if part not in (str(self.recorder_bin), str(ROOT / "bin")))
        return env

    @staticmethod
    def payload(folder=None, owner=OWNER, source="startup"):
        """A session-start payload for `owner`, its `cwd` `folder` when one is given, with no
        `source` when `source` is ABSENT."""
        document = {"session_id": owner, "hook_event_name": "SessionStart"}
        if source is not ABSENT:
            document["source"] = source
        if folder is not None:
            document["cwd"] = str(folder)
        return document

    def session_start(self, payload, env=None, cwd=None):
        """`/usr/bin/python3 <hook script> session-start` with `payload` on standard input: a
        document, sent as JSON, or text sent as it is. Its working folder is the work folder."""
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run(
            [PYTHON, str(HOOK_SCRIPT), "session-start"],
            cwd=str(self.work if cwd is None else cwd),
            env=self.hook_env() if env is None else env,
            input=text,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    @staticmethod
    def end_payload(owner=OWNER, folder=None, reason="other"):
        """A session-end payload for `owner`, its `cwd` `folder` when one is given, with no
        `reason` when `reason` is ABSENT."""
        document = {"session_id": owner, "hook_event_name": "SessionEnd"}
        if reason is not ABSENT:
            document["reason"] = reason
        if folder is not None:
            document["cwd"] = str(folder)
        return document

    def session_end(self, payload, env=None, cwd=None):
        """`/usr/bin/python3 <hook script> session-end` with `payload` on standard input: a
        document, sent as JSON, or text sent as it is. Its working folder is the work folder."""
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run(
            [PYTHON, str(HOOK_SCRIPT), SESSION_END_EVENT],
            cwd=str(self.work if cwd is None else cwd),
            env=self.hook_env() if env is None else env,
            input=text,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def session_end_within(self, payload, seconds, env=None, own_group=False):
        """Session end as `session_end` runs it, failing the test unless the hook script has exited
        and its standard output and error have closed within `seconds` of its start: a harness
        waits on all three. With `own_group` it leads a process group of its own. Returns (exit
        code, stdout, stderr, its pid)."""
        text = payload if isinstance(payload, str) else json.dumps(payload)
        process = subprocess.Popen(
            [PYTHON, str(HOOK_SCRIPT), SESSION_END_EVENT],
            cwd=str(self.work),
            env=self.hook_env() if env is None else env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=own_group,
        )
        self.addCleanup(self._abandon, process)
        try:
            stdout, stderr = process.communicate(text, timeout=seconds)
        except subprocess.TimeoutExpired:
            self.fail("session end had not exited and closed its output %s s after it started" % seconds)
        return process.returncode, stdout, stderr, process.pid

    @staticmethod
    def _abandon(process):
        """Kills `process` if it still runs and closes its pipes without reading them: a release it
        started may hold them while a fake is blocked."""
        if process.poll() is None:
            process.kill()
            process.wait()
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None and not stream.closed:
                stream.close()

    def let_blocked_release_finish(self, operation, owner=OWNER):
        """Unblocks the fake's `operation` and, when session end started a release, waits until the
        store holds no lease for `owner`, so no release outlives the scratch directory."""
        self.fake.release_block(operation)
        if self.release_calls():
            self.wait_until(lambda: not self.stored_leases_of(owner),
                            "the started release to give back %s's leases" % owner)

    def given_status_answer(self, *slots, exit_code=0):
        """The recording `robolease` answers every call with `status --json`'s object holding
        `slots`, and `exit_code`."""
        self.given_robolease_answering(json.dumps(status_report(*slots)) + "\n", exit_code=exit_code)

    def given_slow_robolease(self, seconds):
        """The recording `robolease` answers after `seconds`, exit 0, with slot 1's device leased to
        `OWNER`: a guard that waited for the answer would allow a command aimed at it."""
        answer = json.dumps(status_report(status_slot(1, 1, owner=OWNER))) + "\n"
        (self.recorder_control / "answer.json").write_text(
            json.dumps({"stdout": answer, "stderr": "", "exit": 0, "delay": seconds}), encoding="utf-8")

    def given_status_limit(self, seconds):
        """The guard gives `robolease status` `seconds`, not 10 (D7's seam)."""
        self.seams[GUARD_STATUS_LIMIT_SEAM] = str(seconds)

    def given_answer_for(self, verb, stdout, exit_code=0, stderr="", delay=0, gone_after=False):
        """The recording `robolease` answers `verb` alone, after `delay` seconds, with `stdout`,
        `stderr` and `exit_code`, running nothing; every other verb runs normally. With
        `gone_after` it then removes itself, so a later `robolease` call finds none there."""
        (self.recorder_control / ("answer-%s.json" % verb)).write_text(
            json.dumps({"stdout": stdout, "stderr": stderr, "exit": exit_code, "delay": delay,
                        "gone_after": gone_after}), encoding="utf-8")

    def given_status_answer_only(self, *slots, exit_code=0, gone_after=False):
        """`status` alone is answered with `status --json`'s object holding `slots`, and
        `exit_code`; `acquire` and every other verb run the checkout's `robolease` on the scratch
        spec and store."""
        self.given_answer_for("status", json.dumps(status_report(*slots)) + "\n", exit_code=exit_code,
                              gone_after=gone_after)

    def given_acquire_limit(self, seconds):
        """The guard gives the `acquire` it runs `seconds`, not 20 (D12)."""
        self.seams[GUARD_ACQUIRE_LIMIT_SEAM] = str(seconds)

    def hook_env_without_checkout_robolease(self, **variables):
        """`hook_env()` with the recording `robolease` on PATH and the checkout's `bin/` not: once
        the recorder is gone, no `robolease` is left to run."""
        env = self.hook_env(**variables)
        env["PATH"] = ":".join(part for part in env["PATH"].split(":") if part != str(ROOT / "bin"))
        return env

    @staticmethod
    def bash_payload(command, owner=OWNER):
        """A `PreToolUse` payload for the `Bash` tool running `command`, from session `owner`; with
        `owner` None it has no `session_id`."""
        document = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                    "tool_input": {"command": command, "description": "a command"}}
        if owner is not None:
            document["session_id"] = owner
        return document

    @staticmethod
    def tool_payload(tool_input, tool=SIMULATOR_TOOL, owner=OWNER):
        """A `PreToolUse` payload for `tool` with `tool_input`, from session `owner`."""
        return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "session_id": owner}

    def guard(self, payload, env=None):
        """`/usr/bin/python3 <guard script>` with `payload` on standard input: a document, sent as
        JSON, or text sent as it is. Its working folder is the work folder."""
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run(
            [PYTHON, str(GUARD_SCRIPT)],
            cwd=str(self.work),
            env=self.hook_env() if env is None else env,
            input=text,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def guard_command(self, command, owner=OWNER, env=None):
        return self.guard(self.bash_payload(command, owner=owner), env=env)

    # MARK: Then

    def assertAllowed(self, result):
        """D3's allow: exit 0 and nothing on standard output."""
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)

    def denial_reason(self, result):
        """D3's deny: exit 0 and one printed object, `hookSpecificOutput` holding exactly
        `hookEventName` `PreToolUse`, `permissionDecision` `deny` and a reason that is text.
        Returns the reason."""
        self.assertEqual(0, result.returncode, result.stderr)
        document = self.printed_object(result)
        output = document.get("hookSpecificOutput")
        self.assertIsInstance(output, dict, result.stdout)
        self.assertEqual(({"hookSpecificOutput"}, {"hookEventName", "permissionDecision", "permissionDecisionReason"},
                          "PreToolUse", "deny"),
                         (set(document), set(output), output.get("hookEventName"), output.get("permissionDecision")),
                         result.stdout)
        reason = output.get("permissionDecisionReason")
        self.assertIsInstance(reason, str, result.stdout)
        self.assertTrue(reason.strip(), result.stdout)
        return reason

    def release_calls(self):
        """Every argument list the hook script ran `robolease release` with, oldest first."""
        return [argv for argv in self.robolease_calls() if argv[:1] == ["release"]]

    def printed_object(self, result):
        """Standard output parsed: it must be exactly one JSON object."""
        try:
            document = json.loads(result.stdout)
        except ValueError:
            self.fail("stdout is not one JSON object: %r (stderr %r)" % (result.stdout, result.stderr))
        self.assertIsInstance(document, dict, result.stdout)
        return document

    def context_of(self, result):
        """`hookSpecificOutput.additionalContext` of the one printed object."""
        output = self.printed_object(result).get("hookSpecificOutput")
        self.assertIsInstance(output, dict, result.stdout)
        context = output.get("additionalContext")
        self.assertIsInstance(context, str, result.stdout)
        return context

    def system_message_of(self, result):
        """D7's refusal: exit 0, one printed object with no `hookSpecificOutput`, and a
        `systemMessage` that is text. Returns the message."""
        self.assertEqual(0, result.returncode, result.stderr)
        document = self.printed_object(result)
        self.assertNotIn("hookSpecificOutput", document)
        message = document.get("systemMessage")
        self.assertIsInstance(message, str, result.stdout)
        self.assertTrue(message.strip(), result.stdout)
        return message

    def robolease_calls(self):
        """Every argument list the hook script ran `robolease` with, oldest first."""
        path = self.recorder_control / "calls.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def acquire_calls(self):
        return [argv for argv in self.robolease_calls() if argv[:1] == ["acquire"]]

    def lease_held_by(self, owner=OWNER):
        """The one stored lease `owner` holds; fails the test when there is none."""
        held = self.stored_lease_of(owner)
        self.assertIsNotNone(held, "no lease for %s in %r" % (owner, self.stored_leases()))
        return held

    def env_file_lines(self):
        return self.env_file.read_text(encoding="utf-8").splitlines()

    # MARK: Then · session start's output (026's D10, D12)

    def assertPrintsNothing(self, result):
        """026's D10: a start that leases nothing and finds nothing held exits 0 and prints nothing
        on standard output, no context block and no message for the person."""
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)

    def assertCompactBlock(self, result, device, slot, runtime, owner, name=None):
        """026's D12 (K1): exit 0 and one object holding `hookSpecificOutput` alone, whose block names
        `device`, `slot <slot>` (026 U2, assumed Q1), `runtime`, `owner`, `name` when given (assumed Q2), and
        `-destination id=<device>`; and holds none of `ROBOLEASE_DEVICE_ID`, `/clear` and `/resume`.
        Returns the block."""
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["hookSpecificOutput"], sorted(self.printed_object(result)), result.stdout)
        context = self.context_of(result)
        named = [device, runtime, owner, "-destination id=%s" % device] + ([] if name is None else [name])
        self.assertEqual([], [text for text in named if text not in context], context)
        self.assertRegex(context, r"\bslot %d\b" % slot)
        self.assertEqual([], [text for text in ("ROBOLEASE_DEVICE_ID", "/clear", "/resume") if text in context],
                         context)
        return context

    # MARK: Then · the first-need texts, by their D16 bounds

    def assertFirstNeedReason(self, reason, rule, device, owner=None):
        """C2 (D16): the refusal prefix and `rule`'s sentence first; then
        `device` and `-destination id=<device>`, said to be the session's now (`now`, assumed Q2)
        and to be written out (`write`, assumed Q2); the rules sentence last. With `owner`, the
        reason also names that session id, the lease's owner, as written (026's D9)."""
        self.assertTrue(reason.startswith(BASE_REFUSED + rule), reason)
        self.assertIn(device, reason)
        self.assertIn("-destination id=%s" % device, reason)
        self.assertRegex(reason, r"(?i)\bnow\b")
        self.assertRegex(reason, r"(?i)\bwrite\b")
        self.assertTrue(reason.endswith(BASE_RULES_SENTENCE.strip()), reason)
        if owner is not None:
            self.assertIn(owner, reason)

    def assertShellVariableReason(self, reason, rule, held):
        """026's D8, by its bound: the refusal prefix, `rule`'s sentence and `held`, the base's
        sentence naming what the session holds, first; the rules sentence last; between them one
        more sentence (no `. `, `! ` or `? ` inside it, assumed) that says the guard does not read
        shell variables (`variable`, assumed) and tells the agent to write the id into the command
        (`write`, assumed), naming no device id and no command of its own (none of `xcrun`,
        `simctl`, `devicectl`, `xcodebuild` or a lower-case `robolease`, assumed)."""
        prefix = BASE_REFUSED + rule + held
        self.assertTrue(reason.startswith(prefix), reason)
        self.assertTrue(reason.endswith(BASE_RULES_SENTENCE), reason)
        sentence = reason[len(prefix):len(reason) - len(BASE_RULES_SENTENCE)].strip()
        self.assertTrue(sentence, reason)
        self.assertRegex(sentence, r"(?i)\bvariables?\b")
        self.assertRegex(sentence, r"(?i)\bwrite\b")
        self.assertNotRegex(sentence, r"[.!?]\s")
        self.assertEqual([], SIMULATOR_ID_SHAPE.findall(sentence) + PHYSICAL_ID_SHAPE.findall(sentence), sentence)
        self.assertNotRegex(sentence, r"(?i)\b(xcrun|simctl|devicectl|xcodebuild)\b")
        self.assertNotRegex(sentence, r"\brobolease\b")

    def assertPoolHadNoneReason(self, reason, rule):
        """C3 (D16, K1): the refusal prefix and `rule`'s sentence
        first; to tell the person (`person`, assumed Q2); no `acquire` line and no word `free`; the
        rules sentence last."""
        self.assertTrue(reason.startswith(BASE_REFUSED + rule), reason)
        self.assertRegex(reason, r"(?i)\bperson\b")
        self.assertNotIn("acquire", reason.lower())
        self.assertNotRegex(reason, r"(?i)\bfree\b")
        self.assertTrue(reason.endswith(BASE_RULES_SENTENCE.strip()), reason)


class ForcedStart:
    """A mixin for a `HookTestCase`: every `hook_env` sets `ROBOLEASE_AUTO=force` unless the test
    names the variable, so session start leases in any folder (S2).
    Suites that assume a plain start leases take it."""

    def hook_env(self, **variables):
        variables.setdefault(AUTO_VARIABLE, "force")
        return super().hook_env(**variables)


def reaped_by_slot(status):
    """`status --json`'s `reaped`, ordered by slot: the brief does not order it."""
    return sorted(status["reaped"], key=lambda entry: entry.get("slot", 0))


def slot_entry(status, slot):
    """The `status --json` entry for `slot`."""
    entries = [entry for entry in status["slots"] if entry.get("slot") == slot]
    return entries[0] if len(entries) == 1 else None


# MARK: - Android emulators

ANDROID_KIND = "android-emulator"
ANDROID_SLOT = 11
AVD_1 = "Example_AVD_1"
AVD_2 = "Example_AVD_2"
CONSOLE_PORT = 5600
ADB_SERVER_PORT = 5701
SERIAL = "emulator-5600"
SIM_SLOT = 1
SIM_NAME = "Example Sim 1"
FORMATS_CWD = "/work/app"
# The lease of 001's D5 that a request with no `--kind` is printed and stored with, exactly.
BASE_LEASE_KEYS = {"schema", "slot", "kind", "device_id", "name", "runtime", "owner", "evidence", "cwd",
                   "acquired_at", "renewed_at", "state", "releasing_at"}
ANDROID_LEASE_KEYS = BASE_LEASE_KEYS | {"serial", "adb_server_port", "emulator", "starting_at"}
# The seam for D8's poll, about once a second.
START_POLL_SEAM = "_ROBOLEASE_START_POLL"
QUICK_START_POLL = 0.05
STEP_WAIT = 20
# The seams for D9's start limit (180 s) and D10's stop: the wait for the pid to end after `emu kill`
# (60 s), each `adb` call's limit, the save's included, and the whole stop's (120 s).
START_LIMIT_SEAM = "_ROBOLEASE_START_TIMEOUT"
STOP_EXIT_WAIT_SEAM = "_ROBOLEASE_STOP_EXIT_WAIT"
ADB_LIMIT_SEAM = "_ROBOLEASE_ADB_TIMEOUT"
STOP_LIMIT_SEAM = "_ROBOLEASE_STOP_TIMEOUT"
# The seam for D12's age past which a `starting` lease is abandoned (300 s).
START_ABANDONED_AGE_SEAM = "_ROBOLEASE_START_ABANDONED_AGE"
# A start time `ps` may report for an emulator's pid once another process has it.
OTHER_EMULATOR_STARTED = "Mon Nov 30 08:00:00 2026"


def android_row(slot, name, console_port, adb_server_port, **extra):
    """One Android spec row in D2's shape; `extra` keys added as given."""
    entry = {"slot": slot, "kind": ANDROID_KIND, "name": name, "console_port": console_port,
             "adb_server_port": adb_server_port}
    entry.update(extra)
    return entry


def formats_rows():
    """The Formats spec's two rows: slot 1, `Example Sim 1`, and slot 11, `Example_AVD_1` on
    console port 5600 behind adb server 5701."""
    return [row(SIM_SLOT, SIM_NAME), android_row(ANDROID_SLOT, AVD_1, CONSOLE_PORT, ADB_SERVER_PORT)]


def emulator_record(pid, started=EMULATOR_STARTED):
    """A lease's `emulator` (D7)."""
    return {"pid": pid, "started": started}


def android_lease(slot=ANDROID_SLOT, name=AVD_1, console_port=CONSOLE_PORT, adb_server_port=ADB_SERVER_PORT,
                  owner=OTHER_OWNER, emulator=None, state="held", starting_at=None, releasing_at=None,
                  cwd="/Users/you/work/app", evidence=None, acquired_at=None, renewed_at=None, clock=None):
    """One stored Android lease in the Formats shape (D7). Defaults keep it alive under every
    reaping rule, as `lease` does: a time limit of 43,200 seconds renewed a minute before `clock`."""
    entry = lease(slot, name, 1, owner=owner, runtime=None, cwd=cwd, evidence=evidence, acquired_at=acquired_at,
                  renewed_at=renewed_at, state=state, releasing_at=releasing_at, clock=clock)
    entry.update(kind=ANDROID_KIND, device_id=name, starting_at=starting_at, serial="emulator-%d" % console_port,
                 adb_server_port=adb_server_port, emulator=emulator)
    return entry


def formats_lease(pid):
    """The Formats lease, word for word, with the emulator's pid `pid`."""
    return {"schema": 1, "slot": 11, "kind": "android-emulator", "device_id": "Example_AVD_1",
            "name": "Example_AVD_1", "runtime": None, "owner": "session-abc",
            "evidence": {"type": "ttl", "seconds": 43200}, "cwd": "/work/app",
            "acquired_at": 1795000000, "renewed_at": 1795000000, "state": "held", "releasing_at": None,
            "starting_at": None, "serial": "emulator-5600", "adb_server_port": 5701,
            "emulator": {"pid": pid, "started": "Sun Nov 29 10:00:00 2026"}}


def process_exists(pid):
    """Whether any process, a zombie included, has `pid`; one that refuses the probe exists."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def calls_in_short(calls):
    """Each adb call as (operation, server port, serial)."""
    return [(call["operation"], call["port"], call["serial"]) for call in calls]


# MARK: - AVDs on disk (011's D3, D4, D9)

# System images in 011's D3 form: three parts, the folder's path under `<sdk>/system-images/`.
SYSTEM_IMAGE = "android-37.0/google_apis_playstore/arm64-v8a"
OTHER_SYSTEM_IMAGE = "android-36.0/google_apis/arm64-v8a"
X86_SYSTEM_IMAGE = "android-37.0/google_apis/x86_64"
AVD_HOME_VARIABLE = "ANDROID_AVD_HOME"
USER_HOME_VARIABLE = "ANDROID_USER_HOME"


def tree_of(path):
    """Everything under the folder `path`, for comparing before and after a command: a sorted list
    of (path relative to `path`, "folder" | "file" | "link", a file's bytes or a link's target);
    None when nothing is at `path`."""
    root = Path(path)
    if not os.path.lexists(str(root)):
        return None
    entries = []
    for folder, folders, names in os.walk(str(root)):
        for name in folders + names:
            full = Path(folder) / name
            relative = str(full.relative_to(root))
            if full.is_symlink():
                entries.append((relative, "link", os.readlink(str(full))))
            elif full.is_dir():
                entries.append((relative, "folder", None))
            else:
                entries.append((relative, "file", full.read_bytes()))
    return sorted(entries)


def ini_values(path):
    """The `key=value` lines of an AVD's `<name>.ini` or `config.ini`, each key to its value, the
    spaces around both removed; a line with no `=` is ignored."""
    values = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip()] = value.strip()
    return values


class AndroidTestCase(LeaseTestCase):
    """`LeaseTestCase` plus a fake Android SDK (`tests/fake_android.py`) that `ANDROID_HOME` names,
    every fake emulator killed at cleanup, and D8's poll at 0.05 s through its seam. With
    `sdk_under_home` the SDK is at `~/Library/Android/sdk` under the scratch home instead, and
    neither `ANDROID_HOME` nor `ANDROID_SDK_ROOT` is set."""

    sdk_under_home = False

    def setUp(self):
        super().setUp()
        sdk = self.home / "Library" / "Android" / "sdk" if self.sdk_under_home else None
        self.android = FakeAndroid(self.scratch, self.ps.control, sdk)
        self.ps.wait_for_launches()
        self.addCleanup(self.android.stop_all)
        self.given_start_poll(QUICK_START_POLL)

    def env(self, **variables):
        """`LeaseTestCase.env` with `ANDROID_HOME` naming the fake SDK, unless `sdk_under_home`."""
        merged = {} if self.sdk_under_home else {"ANDROID_HOME": str(self.android.sdk)}
        merged[AVD_HOME_VARIABLE] = str(self.avd_home)
        merged.update(variables)
        return super().env(**merged)

    # MARK: Given

    def given_formats_pool(self):
        """The Formats spec, `Example Sim 1` listed as `<1>`, and `Example_AVD_1` in the AVD home."""
        self.given_spec(formats_rows())
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1)

    def given_avds(self, *names):
        """The AVD home lists exactly `names`: `<name>.ini`, a regular file, and the folder
        `<name>.avd` for each."""
        home = self.given_avd_home()
        for ini in home.glob("*.ini"):
            ini.unlink()
        for folder in home.glob("*.avd"):
            shutil.rmtree(str(folder))
        for name in names:
            (home / (name + ".ini")).write_text("avd.ini.encoding=UTF-8\n", encoding="utf-8")
            (home / (name + ".avd")).mkdir(exist_ok=True)

    def given_unreadable_avd_home(self):
        """The AVD home exists and its entries cannot be listed (mode 000) until cleanup."""
        home = self.given_avd_home()
        os.chmod(str(home), 0)
        self.addCleanup(os.chmod, str(home), 0o700)

    def given_start_poll(self, seconds):
        """D8's poll runs every `seconds`, not about once a second (the start-poll seam)."""
        self.seams[START_POLL_SEAM] = str(seconds)

    def given_running_emulator(self, avd=AVD_1, console_port=CONSOLE_PORT, adb_server_port=ADB_SERVER_PORT):
        """A fake emulator of `avd` already running on `console_port` behind `adb_server_port`, as
        an earlier `acquire` would have left it, its start time readable as `EMULATOR_STARTED`.
        Returns its pid."""
        return self.android.launch(self.env(), avd, console_port, adb_server_port,
                                   self.scratch / ("given-emulator-%d.log" % console_port))

    def given_held_android_lease(self, owner=OWNER, clock=CLOCK):
        """`owner` holds slot 11 with its emulator running. Returns (the lease, the emulator's pid)."""
        pid = self.given_running_emulator()
        held = android_lease(owner=owner, emulator=emulator_record(pid), clock=clock)
        return held, pid

    # MARK: The AVD home and the SDK's system images (011's D3, D4, D9)

    @property
    def avd_home(self):
        """The scratch AVD home, `<scratch>/avd-home`, which `env()` names as `ANDROID_AVD_HOME`
        (011's D4). Not made until a test makes it."""
        return self.scratch / "avd-home"

    def avd_ini(self, name, home=None):
        """`<home>/<name>.ini`, in the scratch AVD home unless `home` is given."""
        return Path(self.avd_home if home is None else home) / ("%s.ini" % name)

    def avd_folder(self, name, home=None):
        """`<home>/<name>.avd`, in the scratch AVD home unless `home` is given."""
        return Path(self.avd_home if home is None else home) / ("%s.avd" % name)

    def given_avd_home(self, home=None):
        """The AVD home made, with its parents, empty unless it was there already. Returns it."""
        folder = Path(self.avd_home if home is None else home)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def given_avd_on_disk(self, name, system_image=None, home=None, config=True):
        """An AVD laid out as Android lays one out (011's Language): `<home>/<name>.avd/config.ini`,
        holding `image.sysdir.1=system-images/<system_image>/` when `system_image` is given and
        `hw.sdCard=no`, and `<home>/<name>.ini` with `path=` that folder. With `config` False the
        folder holds no `config.ini`. The home is made with its parents. Returns (the `.ini`, the
        folder)."""
        folder = self.avd_folder(name, home)
        folder.mkdir(parents=True, exist_ok=True)
        if config:
            lines = ["avd.ini.encoding=UTF-8"]
            if system_image is not None:
                lines.append("image.sysdir.1=system-images/%s/" % system_image)
            lines.append("hw.sdCard=no")
            (folder / "config.ini").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        ini = self.avd_ini(name, home)
        ini.write_text("avd.ini.encoding=UTF-8\npath=%s\npath.rel=avd/%s.avd\n" % (folder, name), encoding="utf-8")
        return ini, folder

    def given_lone_avd_ini(self, name, home=None):
        """`<home>/<name>.ini` alone, its `path=` naming a `<name>.avd` that is not there. Returns it."""
        ini = self.avd_ini(name, home)
        ini.parent.mkdir(parents=True, exist_ok=True)
        ini.write_text("avd.ini.encoding=UTF-8\npath=%s\n" % self.avd_folder(name, home), encoding="utf-8")
        return ini

    def given_lone_avd_folder(self, name, home=None, system_image=SYSTEM_IMAGE):
        """`<home>/<name>.avd/config.ini` naming `system_image`, with no `<name>.ini`. Returns the folder."""
        folder = self.avd_folder(name, home)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.ini").write_text("image.sysdir.1=system-images/%s/\n" % system_image, encoding="utf-8")
        return folder

    def given_refusing_new_files(self, directory):
        """`directory` refuses every new file in it, a rename or link into it included, and still
        lets a new folder be made in it and written to (a macOS access-control entry, `deny
        add_file`), until the test ends."""
        subprocess.run(["/bin/chmod", "+a", "everyone deny add_file", str(directory)], check=True, timeout=TIMEOUT)
        self.addCleanup(subprocess.run, ["/bin/chmod", "-N", str(directory)], timeout=TIMEOUT)

    # MARK: When

    def acquire_android(self, owner, *args, env=None):
        return self.acquire(owner, "--kind", ANDROID_KIND, *args, env=env)

    def start_acquire_android(self, owner, *args, env=None):
        return self.start_acquire(owner, "--kind", ANDROID_KIND, *args, env=env)

    def wait_until_sdk_blocked(self, operation, process=None):
        """Waits until a call to `operation` waits on its block; fails at once if `process` has exited."""
        def is_blocked():
            if process is not None and process.poll() is not None:
                self.fail("exited %d before %s was called" % (process.returncode, operation))
            return self.android.wait_until_blocked(operation, 0)
        self.wait_until(is_blocked, "%s to be called" % operation, timeout=STEP_WAIT)

    def wait_until_called(self, operation, times, process=None):
        """Waits until `operation` has been called `times` times; fails at once if `process` has exited."""
        def is_called():
            if process is not None and process.poll() is not None:
                self.fail("exited %d after %d %s calls" % (process.returncode,
                                                            len(self.android.adb_calls(operation)), operation))
            return len(self.android.adb_calls(operation)) >= times
        self.wait_until(is_called, "%d %s calls" % (times, operation), timeout=STEP_WAIT)

    # MARK: Then

    def lock_is_free(self):
        """Whether the store's lock can be taken at once: no command holds it now."""
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with open(str(self.lock_path), "a") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            return True

    def emulator_log(self, slot=ANDROID_SLOT):
        """`emulator-slot-<slot>.log` in the state directory (D8)."""
        return self.state_dir / ("emulator-slot-%d.log" % slot)

    # MARK: Starts that fail, stops that will not end

    def given_start_limit(self, seconds):
        """A start not usable after `seconds`, not 180, fails (the start-limit seam)."""
        self.seams[START_LIMIT_SEAM] = str(seconds)

    def given_stop_exit_wait(self, seconds):
        """A stop waits `seconds`, not 60, for the emulator to end after `emu kill` (the exit-wait seam)."""
        self.seams[STOP_EXIT_WAIT_SEAM] = str(seconds)

    def given_adb_limit(self, seconds):
        """Each `adb` call, the save included, is given up after `seconds` (the adb-limit seam)."""
        self.seams[ADB_LIMIT_SEAM] = str(seconds)

    def given_stop_limit(self, seconds):
        """One whole stop ends inside `seconds`, not 120 (the stop-limit seam)."""
        self.seams[STOP_LIMIT_SEAM] = str(seconds)

    def given_start_abandoned_age(self, seconds):
        """A `starting` lease whose `starting_at` is more than `seconds` old, not 300, is abandoned
        (the abandoned-start-age seam)."""
        self.seams[START_ABANDONED_AGE_SEAM] = str(seconds)

    def started_emulator_pid(self):
        """The pid of the one emulator the tool has started in this test."""
        launched = self.android.launched_pids()
        self.assertEqual(1, len(launched), "emulators the tool started: %r" % (launched,))
        return launched[0]

    def has_ended(self, pid):
        """Whether the fake emulator `pid` has ended. One the tool started may still be coming up,
        so this first waits until it is either up or gone, never on a fixed sleep."""
        self.wait_until(lambda: self.android.is_running(pid) or not process_exists(pid),
                        "emulator %d to come up or end" % pid, timeout=STEP_WAIT)
        return not self.android.is_running(pid)

    def has_ended_by_sigkill(self, pid):
        """Whether the fake emulator `pid` has ended, and not by `emu kill` or a signal it could catch
        and save on: by `SIGKILL`."""
        return self.has_ended(pid) and self.android.ended_by(pid) is None


# MARK: - Run with emulators

# Short enough that no run waits out D9's 180 s start or D10's 120 s stop.
RUN_START_LIMIT = 15
RUN_ADB_LIMIT = 10
RUN_STOP_LIMIT = 15
RUN_STOP_EXIT_WAIT = 5
STOP_OPERATIONS = (SNAPSHOT_SAVE, EMU_KILL, KILL_SERVER)


def two_android_rows():
    """Slot 1 `Example Sim 1`; slot 11 `Example_AVD_1` on console port 5600 behind adb server 5701;
    slot 12 `Example_AVD_2` on 5602 behind 5702."""
    return [row(SIM_SLOT, SIM_NAME), android_row(11, AVD_1, 5600, 5701), android_row(12, AVD_2, 5602, 5702)]


class AndroidRunTestCase(AndroidTestCase):
    """`AndroidTestCase` with the start, `adb`, stop and exit-wait limits short through their seams,
    and a probe, `self.probe`, to hand to `run`."""

    def setUp(self):
        super().setUp()
        self.given_start_limit(RUN_START_LIMIT)
        self.given_adb_limit(RUN_ADB_LIMIT)
        self.given_stop_limit(RUN_STOP_LIMIT)
        self.given_stop_exit_wait(RUN_STOP_EXIT_WAIT)
        self.probe = self.given_probe()

    def given_two_android_rows(self):
        """`two_android_rows()`, the simulator and both AVDs listed, all free."""
        self.given_spec(two_android_rows())
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1, AVD_2)

    def run_android(self, *args, env=None):
        """`robolease run --spec <the scratch spec> --kind android-emulator <args>`, waited for."""
        return self.robolease_run("--kind", ANDROID_KIND, *args, env=env)

    def start_run_android(self, *args):
        """`robolease run --spec <the scratch spec> --kind android-emulator <args>`, started and not
        waited for; its pid is the wrapper's."""
        return self.start_robolease_run("--kind", ANDROID_KIND, *args)

    def wait_until_command_started(self, process):
        """Waits until the run's command, `self.probe`, has started; fails at once if the wrapper
        `process` has exited first."""
        def has_started():
            if self.probe.has_started():
                return True
            if process.poll() is not None:
                self.fail("the run exited %d before its command started" % process.returncode)
            return False
        self.wait_until(has_started, "the run's command to start", timeout=STEP_WAIT)

    def stop_calls_on(self, port):
        """The save, `emu kill` and `kill-server` calls on adb server `port` (text), in short, oldest first."""
        return calls_in_short([call for call in self.android.adb_calls()
                               if call["operation"] in STOP_OPERATIONS and call["port"] == port])


# MARK: - The guard on Android tools

# The G table's machine: this session holds `emulator-5600` behind server 5701 (slot 11, `SERIAL`
# and `ADB_SERVER_PORT` above); another session holds `emulator-5602` behind 5702 (slot 12).
OTHER_ANDROID_SLOT = 12
OTHER_SERIAL = "emulator-5602"
OTHER_ADB_SERVER_PORT = 5702


def emulator_status_slot(slot, avd, serial, adb_server_port, owner=None, state="leased"):
    """A `status --json` entry for an `android-emulator` slot, with the keys the guard reads beside
    `slot`: `kind`, `state`, `device_id` (the AVD's name), `owner`, `serial` and `adb_server_port`.
    `owner` None is a free slot, which `status` prints with no serial and no port."""
    if owner is None:
        return {"slot": slot, "kind": ANDROID_KIND, "state": "free", "device_id": avd, "owner": None,
                "serial": None, "adb_server_port": None}
    return {"slot": slot, "kind": ANDROID_KIND, "state": state, "device_id": avd, "owner": owner,
            "serial": serial, "adb_server_port": adb_server_port}


def simulator_status_slot(slot, n, owner=None):
    """A `status --json` entry for an `ios-simulator` slot, `kind` written as the real `status` writes it."""
    return dict(status_slot(slot, n, owner=owner), kind="ios-simulator")


def g_table_slots(mine=OWNER, mine_state="leased"):
    """The G table's `status` slots: slot 1's simulator free; slot 11, `Example_AVD_1` as
    `emulator-5600` behind 5701, leased to `mine` in `mine_state` (None: free); slot 12,
    `Example_AVD_2` as `emulator-5602` behind 5702, leased to `OTHER_OWNER`."""
    return (simulator_status_slot(SIM_SLOT, 1),
            emulator_status_slot(ANDROID_SLOT, AVD_1, SERIAL, ADB_SERVER_PORT, owner=mine, state=mine_state),
            emulator_status_slot(OTHER_ANDROID_SLOT, AVD_2, OTHER_SERIAL, OTHER_ADB_SERVER_PORT, owner=OTHER_OWNER))
