"""The pool of robolease-021's U2 rows ("The pool"): three kinds of slot in one spec.

Slots 1 and 2 are ordinary simulators, `Example Sim 1` and `Example Sim 2`, listed and shut down;
slots 11 and 12 are ordinary Android rows, `Example_AVD_1` (console port 5600, adb server 5701) and
`Example_AVD_2` (5602, 5702); slot 14 is an Android row on request, `Example_AVD_4` (5606, 5704);
slot 20 is a physical device, `Example Phone`, its UDID `LETTERED`, listed paired, Developer Mode
on and connected. Every AVD is listed. The brief's owners `a`, `b` and `c` are `A`, `B` and `C`.

Not a suite: `tests/run.sh` runs `tests/test_*.py` only.
"""
from tests.fake_android import BOOT_COMPLETED, EMU_KILL, KILL_SERVER, LIST_AVDS, SNAPSHOT_SAVE
from tests.fake_xcrun import DEVICE_LIST, operation_of, physical_device
from tests.lease_harness import (
    ANDROID_KIND, AVD_1, AVD_2, OTHER_OWNER, OWNER, PHONE_NAME, PHONE_SLOT, QUICK_POLL, THIRD_OWNER,
    AndroidRunTestCase, android_lease, android_row, device_lease, device_row, emulator_record, lease, lines_naming,
    now, row, sim, ticket,
)

A = OWNER
B = OTHER_OWNER
C = THIRD_OWNER
SIM_1 = "Example Sim 1"
SIM_2 = "Example Sim 2"
AVD_4 = "Example_AVD_4"
ON_REQUEST_SLOT = 14
# A fixture UDID with letters, so that its lower-case spelling differs from its own
# (`tests/test_device_held_out.py`'s `LETTERED`).
LETTERED = "AAAAAAAA-BBBBBBBBBBBBBBBB"
# Each Android slot's AVD, console port and adb server port, as its row declares them.
ANDROID_ROWS = {11: (AVD_1, 5600, 5701), 12: (AVD_2, 5602, 5702), 14: (AVD_4, 5606, 5704)}
ALL_SLOTS = (1, 2, 11, 12, 14, PHONE_SLOT)
# Each slot's name as its row writes it.
NAMES = {1: SIM_1, 2: SIM_2, 11: AVD_1, 12: AVD_2, 14: AVD_4, PHONE_SLOT: PHONE_NAME}
ALL_AVDS = (AVD_1, AVD_2, AVD_4)
# Seconds a refusal "at once" must come back within, under a `--wait 5` it must not spend.
AT_ONCE_SECONDS = 4
SHORT_WAIT = "5"
# The `--wait` of a waiter a test expects to be granted: long enough that a slow machine is not read
# as a refusal (assumed Q3).
LONG_WAIT = "30"
# Seconds: a start blocked in its boot poll must outlast every step a test takes before it lets go.
BLOCKED_POLL_LIMIT = 120


def pool_rows():
    """The six rows of "The pool", in slot order."""
    return [row(1, SIM_1), row(2, SIM_2), android_row(11, AVD_1, 5600, 5701), android_row(12, AVD_2, 5602, 5702),
            android_row(14, AVD_4, 5606, 5704, on_request=True), device_row(udid=LETTERED)]


def serial_of(slot):
    """`emulator-<console port>` of an Android slot."""
    return "emulator-%d" % ANDROID_ROWS[slot][1]


def server_of(slot):
    """An Android slot's adb server port, as text, as the fake `adb` records `-P`."""
    return str(ANDROID_ROWS[slot][2])


def stop_calls(slot):
    """010's D10 stop of a `held` lease on `slot`, in short: the save and `emu kill` on its server and
    serial, then `kill-server` on its server."""
    return [(SNAPSHOT_SAVE, server_of(slot), serial_of(slot)), (EMU_KILL, server_of(slot), serial_of(slot)),
            (KILL_SERVER, server_of(slot), None)]


def emulator_arguments(slot):
    """010's D8 start of `slot`'s emulator: exactly these arguments."""
    name, console, _ = ANDROID_ROWS[slot]
    return ["-avd", name, "-port", str(console), "-no-window", "-no-audio"]


def simulator_lease_on(slot, owner, **fields):
    """`owner`'s held lease on simulator slot `slot` (1 or 2), alive by its time limit."""
    return lease(slot, NAMES[slot], slot, owner=owner, **fields)


def android_lease_on(slot, owner, emulator=None, **fields):
    """`owner`'s lease on Android slot `slot` in 010's Formats shape, alive by its time limit."""
    name, console, server = ANDROID_ROWS[slot]
    return android_lease(slot=slot, name=name, console_port=console, adb_server_port=server, owner=owner,
                         emulator=emulator, **fields)


def phone_lease(owner, **fields):
    """`owner`'s held lease on slot 20, the device `LETTERED`, alive by its time limit."""
    return device_lease(udid=LETTERED, owner=owner, **fields)


def android_kind_ticket(name, owner, **fields):
    """A stored ticket of a kind request for `android-emulator`: `runtime` null, no `slot`."""
    return ticket(name, owner, runtime=None, kind=ANDROID_KIND, **fields)


def android_slot_ticket(name, owner, slot, **fields):
    """A stored ticket of a slot request for Android slot `slot`: `kind` `android-emulator`, `slot`
    the slot, `runtime` null (D10)."""
    entry = android_kind_ticket(name, owner, **fields)
    entry["slot"] = slot
    return entry


def live_ticket_times():
    """`queued_at` and `polled_at` of a stored ticket that stays in the queue for 30 s from now."""
    stamp = now()
    return {"queued_at": stamp, "polled_at": stamp}


def entry_named(text, slot):
    """The lines of `text` naming `slot` as a whole number and holding the slot's name."""
    return [line for line in lines_naming(text, slot) if NAMES[slot] in line]


def names_the_row(stderr, slot, name):
    """Whether standard error names a spec row by its slot, as a whole number, or by its name
    (001's assumed Q47, as 010's suites read "naming the row")."""
    return bool(lines_naming(stderr, slot)) or name in stderr


class ThreeKindTestCase(AndroidRunTestCase):
    """`AndroidRunTestCase` on the pool: the listing retry at once, waiters trying every 0.1 s, the
    real clock unless a test pins it."""

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_wait_poll(QUICK_POLL)
        self.given_three_kind_pool()

    # MARK: Given

    def given_three_kind_pool(self, *extra_rows, rows=None, avds=ALL_AVDS):
        """The spec (`pool_rows()`, or `rows`, plus `extra_rows`), both simulators listed shut down,
        `avds` listed by `-list-avds`, and the device `LETTERED` listed usable."""
        self.given_spec(list(pool_rows() if rows is None else rows) + list(extra_rows))
        self.given_devices(sim(SIM_1, 1), sim(SIM_2, 2))
        self.given_avds(*avds)
        self.given_device_listing(physical_device(LETTERED))

    def given_emulator_on(self, slot):
        """A fake emulator of `slot`'s AVD already running on its console port behind its server, as
        an earlier start would have left it. Returns its pid."""
        name, console, server = ANDROID_ROWS[slot]
        return self.given_running_emulator(name, console, server)

    def held_android_lease(self, slot, owner, **fields):
        """`owner`'s `held` lease on Android slot `slot` with its emulator running."""
        return android_lease_on(slot, owner, emulator=emulator_record(self.given_emulator_on(slot)), **fields)

    def given_starts_block_in_the_boot_poll(self):
        """Every start waits in its boot poll from now until the test lets it go, with the `adb` and
        start limits long enough that none gives up first."""
        self.given_adb_limit(BLOCKED_POLL_LIMIT)
        self.given_start_limit(BLOCKED_POLL_LIMIT)
        self.android.block(BOOT_COMPLETED)

    # MARK: When

    def acquire_slot(self, owner, slot, *args, env=None):
        """`acquire --owner <owner> --spec <spec> --slot <slot> <args>`, waited for."""
        return self.acquire(owner, "--slot", str(slot), *args, env=env)

    def start_acquire_slot(self, owner, slot, *args):
        return self.start_acquire(owner, "--slot", str(slot), *args)

    # MARK: Then

    def android_calls(self):
        """Every `emulator -avd` and every `adb` call the tool made: "an Android call". A
        `-list-avds` is none."""
        return [call for call in self.android.calls()
                if not call.get("given") and (call["tool"] == "adb" or call["operation"] != LIST_AVDS)]

    def starts_of(self, slot):
        """The tool's emulator starts of `slot`'s AVD, oldest first."""
        return [call for call in self.android.emulator_starts() if call["argv"] == emulator_arguments(slot)]

    def xcrun_calls_naming(self, udid):
        """Every `xcrun` call, as its arguments, holding `udid` in any letter case, but a device listing."""
        return [call["argv"] for call in self.fake.calls()
                if operation_of(call["argv"]) != DEVICE_LIST and any(udid.lower() in arg.lower() for arg in call["argv"])]

    def stored_slots_of(self, owner):
        """The slots `owner` holds in the store, in order."""
        return [entry["slot"] for entry in self.stored_leases_of(owner)]

    def stored_lease_on(self, slot):
        """The stored lease on `slot`, or None."""
        held = [entry for entry in self.stored_leases() if entry.get("slot") == slot]
        return held[0] if held else None
