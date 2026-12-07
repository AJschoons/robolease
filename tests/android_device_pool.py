"""What the `android-device` suites share (robolease-014 U1): the row, lease, ticket and `status`
entry of "Formats", and `AndroidDeviceTestCase`, which runs every command against a fake default adb
server (`tests/fake_adb_server.py`) that D4's port seam names, so no test reaches port 5037.

The pool of U1's checks: slot 1 is the simulator `Example Sim 1`; slot 30 is the `android-device`
`Example Phone`, serial `EXAMPLE0SERIAL1`. "Listed" means the fake server's line for that serial
reads `device`. Fixture serials are invented letters and digits.

Not a suite: `tests/run.sh` runs `tests/test_*.py` only.
"""
from tests.fake_adb_server import FakeAdbServer, usb_line
from tests.lease_harness import (
    ABSENT, CLOCK, OTHER_OWNER, QUICK_POLL, RUNTIME, SIM_NAME, SIM_SLOT, AndroidRunTestCase, lease, row, sim,
)

PHONE_KIND = "android-device"
PHONE_SLOT = 30
PHONE_NAME = "Example Phone"
PHONE_SERIAL = "EXAMPLE0SERIAL1"
SECOND_PHONE_SLOT = 31
SECOND_PHONE_NAME = "Example Phone 2"
SECOND_PHONE_SERIAL = "EXAMPLE0SERIAL2"
# D4, D8: the default server's port, printed in every phone lease whatever port the listing was read from.
DEFAULT_SERVER_PORT = 5037
# D4's seams: the port the listing is read from in place of 5037, and its read limit (5 s unset).
ADB_SERVER_PORT_SEAM = "_ROBOLEASE_ADB_SERVER_PORT"
ADB_LIST_LIMIT_SEAM = "_ROBOLEASE_ADB_LIST_TIMEOUT"
# D5, D6: the reasons' fixed texts.
NOT_CONNECTED = "not connected"
NOT_AUTHORIZED = "not authorized"
OFFLINE = "offline"
NOT_READY = "not ready"
UNREACHABLE = "adb server unreachable"
# The seven variables a run sets for an Android lease (D13).
RUN_VARIABLES = ("ROBOLEASE_DEVICE_IDS", "ROBOLEASE_DEVICE_ID", "ROBOLEASE_SLOTS", "ROBOLEASE_SERIALS",
                 "ROBOLEASE_ADB_SERVER_PORTS", "ANDROID_SERIAL", "ANDROID_ADB_SERVER_PORT")

# The lease of "Formats" (D8), as `acquire --owner session-abc --cwd /work/app` at CLOCK prints it.
FORMATS_LEASE = {"schema": 1, "slot": 30, "kind": "android-device", "device_id": "EXAMPLE0SERIAL1",
                 "name": "Example Phone", "runtime": None, "owner": "session-abc",
                 "evidence": {"type": "ttl", "seconds": 43200}, "cwd": "/work/app", "acquired_at": 1795000000,
                 "renewed_at": 1795000000, "state": "held", "releasing_at": None,
                 "serial": "EXAMPLE0SERIAL1", "adb_server_port": 5037}
# Slot 30's `status` entry of "Formats" (D11): unavailable, not authorized, no holder, no reservation.
FORMATS_ENTRY = {"slot": 30, "kind": "android-device", "name": "Example Phone", "model": None, "runtime": None,
                 "state": "unavailable", "reason": "not authorized", "device_id": "EXAMPLE0SERIAL1", "booted": None,
                 "owner": None, "folder": None, "evidence": None, "note": None, "reserved_at": None, "serial": None,
                 "adb_server_port": None}
# The same entry for a usable phone no one holds (check 7).
FORMATS_FREE = dict(FORMATS_ENTRY, state="free", reason=None)


def phone_row(slot=PHONE_SLOT, name=PHONE_NAME, serial=PHONE_SERIAL, **extra):
    """One `android-device` spec row (D2): slot, kind, name and serial, with no `serial` key when
    `serial` is ABSENT and no `name` key when `name` is ABSENT, and any `extra` keys added as given."""
    entry = {"slot": slot, "kind": PHONE_KIND}
    if name is not ABSENT:
        entry["name"] = name
    if serial is not ABSENT:
        entry["serial"] = serial
    entry.update(extra)
    return entry


def phone_lease(slot=PHONE_SLOT, name=PHONE_NAME, serial=PHONE_SERIAL, owner=OTHER_OWNER, cwd="/Users/you/work/app",
                evidence=None, acquired_at=None, renewed_at=None, clock=None):
    """One stored `android-device` lease in "Formats"' shape (D8): `device_id` and `serial` the
    serial, `runtime` null, `adb_server_port` 5037, `state` held. Defaults keep it alive as `lease`'s
    do: a time limit of 43,200 seconds renewed a minute before `clock`, the real clock when None."""
    entry = lease(slot, name, 1, owner=owner, runtime=None, cwd=cwd, evidence=evidence, acquired_at=acquired_at,
                  renewed_at=renewed_at, clock=clock)
    entry.update(kind=PHONE_KIND, device_id=serial, serial=serial, adb_server_port=DEFAULT_SERVER_PORT)
    return entry


def phone_ticket(name, owner, slot=None, queued_at=CLOCK, polled_at=CLOCK):
    """One stored ticket of kind `android-device` (D12): the base's keys with `kind` `android-device`
    and `runtime` null, and `slot` only when the request named one."""
    entry = {"schema": 1, "ticket": name, "owner": owner, "devices": 1, "runtime": None,
             "queued_at": queued_at, "polled_at": polled_at, "kind": PHONE_KIND}
    if slot is not None:
        entry["slot"] = slot
    return entry


class AndroidDeviceTestCase(AndroidRunTestCase):
    """`AndroidRunTestCase` (the fake SDK, whose `adb` records every call, and a probe) with a fake
    default adb server, `self.adb_server`, on a free port of 127.0.0.1 that D4's seam names. The
    simulator listing is retried at once and waiters try every 0.1 s. A test writes its spec, or
    calls `given_phone_pool`."""

    def setUp(self):
        super().setUp()
        self.adb_server = FakeAdbServer()
        self.addCleanup(self.adb_server.stop)
        self.seams[ADB_SERVER_PORT_SEAM] = str(self.adb_server.port)
        self.given_retry_wait(0)
        self.given_wait_poll(QUICK_POLL)

    # MARK: Given

    def given_phone_pool(self, *extra_rows, sim_state="Shutdown"):
        """Slot 1 `Example Sim 1`, listed in `sim_state`; slot 30 `Example Phone`, listed `device`;
        and `extra_rows`."""
        self.given_spec([row(SIM_SLOT, SIM_NAME), phone_row()] + list(extra_rows), default_runtime=RUNTIME)
        self.given_devices(sim(SIM_NAME, SIM_SLOT, state=sim_state))
        self.given_listed(usb_line(PHONE_SERIAL))

    def given_listed(self, *lines):
        """The fake server's `host:devices-l` body is `lines` (`usb_line`, `device_line`), each ended
        by a newline."""
        self.adb_server.set_devices(*lines)

    def given_phone_state(self, state):
        """The server lists slot 30's serial alone, in `state`."""
        self.given_listed(usb_line(PHONE_SERIAL, state))

    def given_adb_list_limit(self, seconds):
        """D4's read is given up after `seconds`, not 5 (the list-limit seam)."""
        self.seams[ADB_LIST_LIMIT_SEAM] = str(seconds)

    # MARK: When

    def acquire_phone(self, owner, *args, env=None):
        """`robolease acquire --owner <owner> --spec <spec> --kind android-device <args>`."""
        return self.acquire(owner, "--kind", PHONE_KIND, *args, env=env)

    def start_acquire_phone(self, owner, *args):
        return self.start_acquire(owner, "--kind", PHONE_KIND, *args)

    def slot_30(self):
        """`status --json`'s result and slot 30's entry (None when there is none)."""
        result, status = self.status_json()
        entries = [] if status is None else [entry for entry in status["slots"] if entry.get("slot") == PHONE_SLOT]
        return result, (entries[0] if len(entries) == 1 else None)

    # MARK: Then

    def connections(self):
        """How many connections the fake default server accepted."""
        return self.adb_server.connection_count()

    def adb_calls(self):
        """Every call to the fake SDK's `adb`, oldest first."""
        return self.android.adb_calls()

    def assertRefusedWithReason(self, result, reason, slot=PHONE_SLOT):
        """Exit 3, nothing on standard output, and a line of standard error, lower-cased, holding
        `slot <slot>` and `reason` (D7 "each slot of the request on a line with its state and
        reason")."""
        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        lines = [line for line in result.stderr.lower().splitlines() if ("slot %d" % slot) in line and reason in line]
        self.assertTrue(lines, result.stderr)

    def assertAdbServerUnreachable(self, result):
        """Exit 4, nothing on standard output, standard error naming the adb server and 5037, no
        traceback (D5; check 6)."""
        self.assertEqual((4, ""), (result.returncode, result.stdout), result.stderr)
        self.assertIn("adb server", result.stderr.lower())
        self.assertIn("5037", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
