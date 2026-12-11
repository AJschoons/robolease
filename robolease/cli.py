"""`robolease`: the command for agent-safe verbs."""
import argparse
import collections
import contextlib
import json
import os
import re
import sys
import time
import traceback

from robolease import _entry, broker, emulators, exits, files, listing, liveness, runner, spec, store
from robolease.drivers import android_device, android_emulator, ios_device, ios_simulator

PROG = "robolease"
VERB_WORDS = (
    ("acquire", ("Lease a pool device to an owner and print the lease as one line of JSON",)),
    ("status", ("Show every slot in the pool and who holds it",)),
    ("release", ("Give the owner's leases back and shut their devices down",)),
    ("run", ("Run a command with pool devices leased to it, given back when it ends",)),
    ("rules", ("Print the rules for using a leased device",)),
)
# SUMMARY's verb column: the longest verb's width plus one.
VERB_WIDTH = 8
HELP_OPTION = "--help"
HELP_LINE = "Print this help and exit"
RUN_COMMAND_USAGE = " -- command [argument ...]"
LISTING_HELP = "A saved xcrun simctl list -j document to read in place of a live listing"

RULES = """RoboLease usage rules

Getting a device
  robolease acquire --owner <owner> leases one pool device to <owner> and prints the lease as
  one line of JSON, with its device_id, slot, name and runtime. The owner is 1 to 128
  characters from A-Z a-z 0-9 . _ : - and names who holds the lease; ROBOLEASE_OWNER stands in
  for --owner. Asking again as the same owner renews the same lease; a lease on an on-request
  slot is renewed only by asking for its slot.
  robolease run -- <command> runs one command with a device leased to it, its id in
  ROBOLEASE_DEVICE_ID, and gives the device back when the command ends.
  With no --kind and no --slot both lease a simulator; --kind android-emulator leases an Android
  emulator from a pool row that names an AVD with its console_port and adb_server_port.

Using an Android emulator
  acquire and run start the emulator and wait until it is usable; it is stopped when the lease
  ends. The lease carries its serial and adb_server_port, and run sets ANDROID_SERIAL and
  ANDROID_ADB_SERVER_PORT for the first one. Reach the device only through them:
  adb -P <adb_server_port> -s <serial>. Never run adb kill-server or adb shell reboot -p, and
  never use another serial: other agents use emulators on this machine.
  A pool row may name the system image its AVD is made from, as system_image: robolease-admin
  converge --apply creates a missing AVD from that image, and never deletes or edits an existing AVD.

Leasing a slot by its number
  robolease acquire --slot <N> --owner <owner> leases slot N alone, of any kind: a simulator, a
  physical device, an Android phone or an Android emulator, which it starts. robolease run --slot <N> -- <command>
  runs a command with it. --slot is not taken with --runtime.
  A slot the pool marks on request, a simulator's or an Android emulator's, is leased only by
  --slot: a bare acquire, a bare run and a session's start never get one.
  A --slot lease is held beside any other lease the owner holds, and
  robolease release --owner <owner> --slot <N> gives that one back.
  Lease by slot only when the project's instructions or the person name the slot. Exit 3 from a
  request with no --slot is never a reason to try --slot.

Using a device
  Use only a device you hold, and name it by its id: the id as the device argument of
  xcrun simctl, and -destination id=<id> for xcodebuild.
  Never name booted or all as a device, and never run xcrun simctl shutdown all,
  xcrun simctl erase, or killall Simulator: other agents use devices on this machine.

Giving a device back
  robolease release --owner <owner> gives back every lease the owner holds and shuts their
  simulators down.

Physical devices
  A pool may also hold physical iPhones and iPads. One is leased only when asked for:
  robolease acquire --kind ios-device --owner <owner> leases a free one, and
  robolease acquire --slot <N> --owner <owner> leases slot N; run takes the same two options.
  A bare acquire, a bare run and a session's start never lease one.
  Name a held physical device by its device_id: --device <id> for xcrun devicectl device, and
  -destination id=<id> for xcodebuild.
  The lease is what keeps two agents off one device: two test runs on one device do not queue,
  and one of them fails.
  Giving a physical device back leaves it as it is: what you installed or launched on it stays
  until you remove it.
  Never pair, unpair, rename or erase a physical device.

  xcrun devicectl was seen not to run in a sandboxed shell, and neither did xcodebuild on a
  project with a package dependency (on one Mac, with Xcode 27.2). There robolease reports the
  device service unreachable.

Physical Android devices
  A pool may also hold physical Android phones and tablets, each declared by its serial. One is
  leased only when asked for: robolease acquire --kind android-device --owner <owner> leases a
  free one, and robolease acquire --slot <N> --owner <owner> leases slot N; run takes the same
  two options. A bare acquire, a bare run, --kind android-emulator and a session's start never
  lease one. The lease carries the device's serial and adb_server_port, which is 5037; reach the
  device only as adb -P <adb_server_port> -s <serial>.
  The lease is what keeps two agents off one phone. Giving it back leaves the phone as it is:
  what you installed or started on it stays until you remove it.
  The phone is on this machine's default adb server, on port 5037, which robolease never starts
  or stops: never run adb kill-server or adb start-server. Never pair, connect or disconnect a
  phone, switch it to usb or tcpip, or reboot it into another mode.

Looking
  robolease status shows every slot in the pool and who holds it.

When acquire or run exits non-zero
  Exit 3: no pool device can be leased for the request now. For a physical device, iOS or
  Android, it lists the slots it considered, with who holds each or why it is unavailable. Use no
  device you do not hold, and tell the person.
  Exit 4: this machine has no pool spec, or none of its devices is listed, or a request for a
  physical device finds no physical device in the spec or could not reach the device service,
  or a request for an Android phone finds none in the spec or could not read the adb server on
  port 5037. Use no device you do not hold, and tell the person.
  Exit 5: the lease store or the pool spec cannot be used. When the line names
  robolease-admin repair, that command is the maintainer's to run. Use no device you do not hold,
  and tell the person.
  Exit 6: the emulator did not start, and no lease is left. A sandboxed shell cannot start
  one: ask the person to run the command outside the sandbox, and do not retry it there.
  Exit 7: an internal error in robolease itself. Use no device you do not hold, and
  tell the person.

robolease-admin is the maintainer's command, not an agent's."""

OWNER_VARIABLE = "ROBOLEASE_OWNER"
SPEC_VARIABLE = "ROBOLEASE_SPEC"
STATE_VARIABLE = "ROBOLEASE_STATE_DIR"
DEBUG_VARIABLE = "ROBOLEASE_DEBUG"
REPAIR_COMMAND = "robolease-admin repair"
DEFAULT_SPEC = "~/.config/robolease/pool.json"
DEFAULT_STATE_DIR = "~/.local/state/robolease"
CLOCK_SEAM = "_ROBOLEASE_NOW"
AFTER_FETCH_CLOCK_SEAM = "_ROBOLEASE_NOW_AFTER_FETCH"
SHUTDOWN_TIMEOUT_SEAM = "_ROBOLEASE_SHUTDOWN_TIMEOUT"
LIST_TIMEOUT_SEAM = "_ROBOLEASE_LIST_TIMEOUT"
DEVICE_LIST_TIMEOUT_SEAM = "_ROBOLEASE_DEVICE_LIST_TIMEOUT"
RETRY_WAIT_SEAM = "_ROBOLEASE_LIST_RETRY_WAIT"
WAIT_POLL_SEAM = "_ROBOLEASE_WAIT_POLL"
WAIT_POLL_SECONDS = 1
START_POLL_SEAM = "_ROBOLEASE_START_POLL"
START_POLL_SECONDS = 1
START_LIMIT_SEAM = "_ROBOLEASE_START_TIMEOUT"
STOP_LIMIT_SEAM = "_ROBOLEASE_STOP_TIMEOUT"
STOP_EXIT_WAIT_SEAM = "_ROBOLEASE_STOP_EXIT_WAIT"
ADB_LIMIT_SEAM = "_ROBOLEASE_ADB_TIMEOUT"
ADB_SERVER_PORT_SEAM = "_ROBOLEASE_ADB_SERVER_PORT"
ADB_LIST_TIMEOUT_SEAM = "_ROBOLEASE_ADB_LIST_TIMEOUT"
START_ABANDONED_AGE_SEAM = "_ROBOLEASE_START_ABANDONED_AGE"
CONVERGE_COMMAND = "robolease-admin converge"
VERBS = tuple(verb for verb, _ in VERB_WORDS)
DOUBLE_DASH = "--"
RUN_OWNER_FORM = "run-%d"
RUN_TIME_LIMIT_SECONDS = 600
RENEWALS_PER_TIME_LIMIT = 3
DEVICE_IDS_VARIABLE = "ROBOLEASE_DEVICE_IDS"
DEVICE_ID_VARIABLE = "ROBOLEASE_DEVICE_ID"
SLOTS_VARIABLE = "ROBOLEASE_SLOTS"
SERIALS_VARIABLE = "ROBOLEASE_SERIALS"
ADB_SERVER_PORTS_VARIABLE = "ROBOLEASE_ADB_SERVER_PORTS"
ANDROID_SERIAL_VARIABLE = "ANDROID_SERIAL"
ANDROID_ADB_SERVER_PORT_VARIABLE = "ANDROID_ADB_SERVER_PORT"
KINDS = (ios_simulator.KIND, ios_device.KIND, android_emulator.KIND, android_device.KIND)
# The kinds whose rows name a physical device, each read from its own device listing.
HARDWARE_KINDS = (ios_device.KIND, android_device.KIND)
NO_HARDWARE = {}
UNREACHABLE_MESSAGES = {
    ios_device.KIND: ("Cannot list devices: the device service (xcrun devicectl) did not answer. This command may "
                      "be running in a sandbox, where devicectl cannot reach it.\n"),
    android_device.KIND: ("Cannot list Android devices: the adb server on port %d could not be read. If none is "
                          "running, ask the person to start it outside a sandbox with adb start-server.\n"
                          % android_device.DEFAULT_SERVER_PORT),
}


Request = collections.namedtuple("Request", "owner devices spared_owner decide inherits kind slot")
Refused = collections.namedtuple("Refused", "status message is_exhausted")


class UsageError(Exception):
    pass


class Place:
    """A request across its tries: its ticket once it has joined the queue, its leases once granted,
    and the listing standard input gave it, which can be read only once."""

    def __init__(self):
        self.ticket = None
        self.granted = None
        self.listed = None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _whole_number(least, most):
    """An argparse type: a decimal integer from `least` to `most`, `most` None for no bound."""
    bounds = "of %d or more" % least if most is None else "from %d to %d" % (least, most)

    def parse(text):
        if not re.fullmatch(r"[0-9]+", text) or int(text) < least or (most is not None and int(text) > most):
            raise argparse.ArgumentTypeError("%r is not a whole number %s" % (text, bounds))
        return int(text)
    return parse


def _runtime(text):
    """An argparse type: `text`, when it is in the runtime form."""
    if not broker.is_runtime(text):
        raise argparse.ArgumentTypeError("%r is not 1 to 64 characters from A-Z a-z 0-9 space . _ -" % text)
    return text


def verb_summary(heading, verb_words, width):
    """A command's text for its `--help`: `heading`, then each verb and its words, their later lines
    indented under the first."""
    lines = [heading, "", "verbs:"]
    for verb, words in verb_words:
        lines.append("  %-*s %s" % (width, verb, words[0]))
        lines.extend(" " * (width + 3) + more for more in words[1:])
    return "\n".join(lines)


SUMMARY = verb_summary("Lease simulators and devices to agents, scripts, and people.", VERB_WORDS, VERB_WIDTH)


def new_parser(parser_class, prog, verb, verb_words):
    """A verb's parser, its description the verb's words in its command's `--help`."""
    words = dict(verb_words)[verb]
    return parser_class(prog="%s %s" % (prog, verb), description=" ".join(words), add_help=False, allow_abbrev=False)


def asks_for_help(verb, args):
    """Whether `--help` is among the verb's own arguments: for `run`, those before the first `--`."""
    own = args[:args.index(DOUBLE_DASH)] if verb == "run" and DOUBLE_DASH in args else args
    return HELP_OPTION in own


def verb_help(parser, usage_tail=""):
    """The verb's help: its usage, with `usage_tail` after the options, its words, and its options."""
    if usage_tail:
        parser.usage = parser.format_usage()[len("usage: "):].rstrip("\n").replace("%", "%%") + usage_tail
    return parser.format_help()


def _parser(verb):
    parser = new_parser(_Parser, PROG, verb, VERB_WORDS)
    if verb == "rules":
        return parser
    parser.add_argument("--spec", metavar="PATH",
                        help="The pool spec; else ROBOLEASE_SPEC, else %s" % DEFAULT_SPEC)
    parser.add_argument("--listing", metavar="PATH", help=LISTING_HELP)
    if verb == "acquire":
        parser.add_argument("--owner", help="Who holds the lease: 1 to 128 characters from A-Z a-z 0-9 . _ : -; "
                                            "else ROBOLEASE_OWNER")
        parser.add_argument("--runtime", type=_runtime, help="Lease only a device on the runtime of this name")
        parser.add_argument("--wait", metavar="SECONDS", type=_whole_number(1, None),
                            help="When no device is free, wait in the queue up to SECONDS instead of exiting 3")
        parser.add_argument("--cwd", metavar="PATH", help="The folder the lease records; else the current one")
        parser.add_argument("--owner-pid", metavar="PID", type=_whole_number(0, broker.LARGEST_PID), default=0,
                            help="The owner's process: the lease is reaped once it is gone; 0, the default, for none")
        parser.add_argument("--ttl", metavar="SECONDS", type=_whole_number(1, None),
                            default=broker.DEFAULT_TIME_LIMIT_SECONDS,
                            help="With no process to watch, the lease is reaped SECONDS after its last renewal; "
                                 "%d by default" % broker.DEFAULT_TIME_LIMIT_SECONDS)
        parser.add_argument("--inherit", action="store_true",
                            help="First take over the leases of other owners that record this --owner-pid")
        add_kind_options(parser)
    elif verb == "release":
        parser.add_argument("--owner", help="Whose leases to give back; else ROBOLEASE_OWNER")
        parser.add_argument("--slot", metavar="N", type=_whole_number(1, None), help="Give back slot N's lease only")
        parser.add_argument("--no-shutdown", action="store_true", help="Leave the devices running")
        parser.add_argument("--keep-pid-evidence", action="store_true",
                            help="Give back only the leases that record no process")
    elif verb == "run":
        parser.add_argument("--devices", metavar="N", type=_whole_number(0, None), default=1,
                            help="How many devices to lease, 1 by default; 0 leases none")
        parser.add_argument("--runtime", type=_runtime, help="Lease only devices on the runtime of this name")
        parser.add_argument("--wait", metavar="SECONDS", type=_whole_number(1, None),
                            help="When too few devices are free, wait in the queue up to SECONDS instead of exiting 3")
        parser.add_argument("--ttl", metavar="SECONDS", type=_whole_number(1, None), default=RUN_TIME_LIMIT_SECONDS,
                            help="If this wrapper's start time cannot be read, its leases are reaped SECONDS after "
                                 "its last renewal; %d by default" % RUN_TIME_LIMIT_SECONDS)
        parser.add_argument("--no-shutdown", action="store_true", help="Leave the devices running when the command ends")
        add_kind_options(parser)
    else:
        parser.add_argument("--json", action="store_true", help="Print the pool as one JSON object")
    return parser



def add_kind_options(parser):
    parser.add_argument("--kind", choices=KINDS,
                        help="The kind of device to lease: %s, the default, %s, %s or %s" % KINDS)
    parser.add_argument("--slot", metavar="N", type=_whole_number(1, None),
                        help="Lease slot N alone, of whatever kind; a slot on request is leased only this way")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] in VERBS:
        return _run_verb(args[0], args[1:])
    return _entry.run(PROG, SUMMARY, args)


def _run_verb(verb, args):
    parser = _parser(verb)
    parser.add_argument(HELP_OPTION, action="store_true", help=HELP_LINE)
    if asks_for_help(verb, args):
        sys.stdout.write(verb_help(parser, RUN_COMMAND_USAGE if verb == "run" else ""))
        return exits.OK
    try:
        options = parse_run_line(parser, args) if verb == "run" else parser.parse_args(args)
        if verb == "acquire":
            return acquire(options)
        if verb == "release":
            return release(options)
        if verb == "run":
            return run_command(options)
        if verb == "rules":
            return rules()
        return status(options)
    except UsageError as error:
        sys.stderr.write(parser.format_usage())
        sys.stderr.write("%s: %s\n" % (parser.prog, error))
        return exits.USAGE
    except files.Unreadable as error:
        report_unreadable(parser.prog, error)
        return exits.UNREADABLE_STATE
    except runner.Interrupted as interrupted:
        return runner.signalled_status(interrupted.number)
    except Exception as error:
        report_internal_error(parser.prog, error)
        return exits.INTERNAL_ERROR


def report_unreadable(prog, error):
    """Exit 5's line: the file and its problem; for a store `repair --apply` would mend, the verb."""
    cure = " %s names what it cannot read; with --apply it sets that aside." % REPAIR_COMMAND
    sys.stderr.write("%s: cannot use %s. It is left as it was.%s\n"
                     % (prog, error, cure if isinstance(error, store.Broken) else ""))


def report_internal_error(prog, error):
    """An error no handler names: one line naming `prog` and the error's type, never its message,
    which may hold any text; the traceback in its place when the debug variable is not empty.
    Called inside the `except` block that caught `error`."""
    if os.environ.get(DEBUG_VARIABLE):
        traceback.print_exc()
    else:
        sys.stderr.write("%s: internal error: %s\n" % (prog, type(error).__name__))


def spec_path(flag):
    if flag is not None:
        return flag
    return os.environ.get(SPEC_VARIABLE) or os.path.expanduser(DEFAULT_SPEC)


def state_dir():
    return os.environ.get(STATE_VARIABLE) or os.path.expanduser(DEFAULT_STATE_DIR)


def now():
    seam = os.environ.get(CLOCK_SEAM)
    return int(time.time()) if seam is None else int(seam)


def owner_of(options):
    owner = options.owner if options.owner is not None else os.environ.get(OWNER_VARIABLE)
    if owner is None or not broker.is_owner(owner):
        raise UsageError("an owner is required, by --owner or %s: 1 to 128 characters from "
                         "A-Z a-z 0-9 . _ : -" % OWNER_VARIABLE)
    return owner


def evidence_of(pid, seconds):
    """Pid evidence when the pid's start time reads in the form the store accepts, else a time
    limit of `seconds`; pid 0 is no pid."""
    if pid > 0:
        started = liveness.start_time(pid)
        if started is not None and broker.is_start_time(started):
            return broker.pid_evidence(pid, started)
    return broker.time_limit(seconds)


def seconds_from(seam, default):
    value = os.environ.get(seam)
    return default if value is None else float(value)


def listing_of(options, reuses_fresh_cache):
    """The listing the command works from: `--listing`'s, else a fetch or the cache. The cache
    is read first, so a cache that cannot be read stops the command before anything replaces it."""
    cache = listing.read_cache(state_dir())
    if options.listing is not None:
        return listing.supplied(options.listing)
    return fetched(cache, reuses_fresh_cache)


def fetched(cache, reuses_fresh_cache):
    """A fetch, or `cache` when it is fresh and may be reused."""
    return listing.obtain(cache, now(), reuses_fresh_cache,
                          seconds_from(LIST_TIMEOUT_SEAM, ios_simulator.LIST_TIMEOUT_SECONDS),
                          seconds_from(RETRY_WAIT_SEAM, listing.RETRY_WAIT_SECONDS))


NO_LISTING = listing.Listing(listing.NONE, None, False)


def devices_of(listed, rows):
    """The simulators `listed` shows, and, when `rows` has an emulator row, the AVDs the AVD home
    lists: either kind with no listing has no devices."""
    simulators = [] if listed.document is None else ios_simulator.devices_in(listed.document)
    if not any(row.kind == android_emulator.KIND for row in rows):
        return simulators
    avds = android_emulator.list_avds()
    return simulators + ([] if avds is None else avds)


def hardware_rows(pool_spec, kind):
    return [row for row in pool_spec.rows if row.kind == kind]


def slots_of(rows, devices, hardware):
    """Every row's slot, in slot order: simulators and emulators from `devices`, and physical devices
    from `hardware`, each hardware kind's device listing by kind; a kind it lacks, or whose listing
    is None, was not read or could not be."""
    listed_rows = [row for row in rows if row.kind not in HARDWARE_KINDS]
    slots = (broker.resolve(listed_rows, devices)
             + broker.resolve_hardware([row for row in rows if row.kind == ios_device.KIND],
                                       hardware.get(ios_device.KIND), ios_device.UNREACHABLE, ios_device.NOT_CONNECTED)
             + broker.resolve_hardware([row for row in rows if row.kind == android_device.KIND],
                                       hardware.get(android_device.KIND), android_device.UNREACHABLE,
                                       android_device.NOT_CONNECTED))
    return sorted(slots, key=lambda slot: slot.row.slot)


def android_device_listing():
    """The default adb server's device listing, or None when it cannot be read."""
    port = int(os.environ.get(ADB_SERVER_PORT_SEAM, android_device.DEFAULT_SERVER_PORT))
    return android_device.fetch_listing(port, seconds_from(ADB_LIST_TIMEOUT_SEAM, android_device.LIST_TIMEOUT_SECONDS))


def keep_if_new(listed, moment):
    """Replaces the cache with a listing this command fetched or was given. The caller holds the
    store's lock."""
    if listed.is_new:
        listing.write_cache(state_dir(), listed.document, moment)


def acquire(options):
    owner = owner_of(options)
    if options.inherit and options.owner_pid == 0:
        raise UsageError("--inherit needs --owner-pid with a pid other than 0")
    kind = kind_of(options)
    is_emulator = kind == android_emulator.KIND
    cwd = os.getcwd() if options.cwd is None else os.path.abspath(options.cwd)
    evidence = evidence_of(options.owner_pid, options.ttl)
    signals = runner.Signals() if options.wait is not None or is_emulator else None

    def decide(pool_spec, slots, leases, ahead, moment):
        if kind in HARDWARE_KINDS or options.slot is not None:
            outcome = broker.acquire_without_runtime(slots, leases, owner, options.slot, evidence, cwd, moment, ahead)
        else:
            default_runtime = None if is_emulator else pool_spec.default_runtime
            outcome = broker.acquire(kind, default_runtime, slots, leases, owner, options.runtime, evidence, cwd,
                                     moment, ahead)
        if isinstance(outcome, broker.Granted) and is_emulator:
            restart_if_gone(outcome.lease, moment)
        if isinstance(outcome, broker.Granted) and signals is not None:
            # Granted: a signal from here on cannot take the lease back, so it is let go.
            signals.is_giving_back = True
        return outcome
    inherits = evidence if options.inherit else None
    outcome = lease_for(options, signals, Request(owner, 1, owner, decide, inherits, kind, options.slot), Place())
    if isinstance(outcome, Refused):
        sys.stderr.write(outcome.message)
        return outcome.status
    lease = outcome.lease
    if lease["state"] == broker.STARTING:
        started = emulators.start(lease, state_dir(), now, signals, emulator_limits())
        if started.lease is None:
            sys.stderr.write(not_started_message(outcome.lease, started.is_launched))
            return exits.DEVICE_NOT_STARTED
        lease = started.lease
    print(json.dumps(lease))
    return exits.OK


def kind_of(options):
    """The request's kind: with --slot the slot's own, which --kind may also name; else --kind,
    ios-simulator when absent. Refuses --slot with --runtime, with another --kind than the slot's,
    or for a slot the spec has no row for, and --runtime with a --kind that has no runtimes."""
    if options.slot is not None:
        if options.runtime is not None:
            raise UsageError("--slot is not taken with --runtime")
        kind = slot_kind(options)
        if options.kind not in (None, kind):
            raise UsageError("slot %d is an %s slot; it is not taken with --kind %s" % (options.slot, kind, options.kind))
        return kind
    if options.kind in HARDWARE_KINDS and options.runtime is not None:
        raise UsageError("--runtime is not taken with --kind %s: a device has no runtime" % options.kind)
    if options.kind == android_emulator.KIND and options.runtime is not None:
        raise UsageError("--runtime names a simulator runtime; an %s has none" % options.kind)
    return options.kind or ios_simulator.KIND


def slot_kind(options):
    """The kind of --slot's row; with no spec, --kind's or ios-simulator, and the request then finds
    no pool spec."""
    path = spec_path(options.spec)
    pool_spec = spec.load(path)
    if pool_spec is None:
        return options.kind or ios_simulator.KIND
    row = row_of(pool_spec, options.slot)
    if row is None:
        raise UsageError("the spec at %s has no row with slot %d" % (path, options.slot))
    return row.kind


def row_of(pool_spec, slot_number):
    return next((row for row in pool_spec.rows if row.slot == slot_number), None)


def not_started_message(lease, is_launched):
    """Names the slot's log only when this start launched the emulator, which wrote it."""
    if not is_launched:
        return "Slot %d's emulator, AVD %s, did not start: it was not launched.\n" % (lease["slot"], lease["name"])
    return ("Slot %d's emulator, AVD %s, did not start; its output is in %s.\n"
            % (lease["slot"], lease["name"], emulators.log_path(state_dir(), lease["slot"])))


def restart_if_gone(lease, moment):
    """Makes a held emulator lease whose emulator is provably gone starting again, to be started on
    the same slot. The caller holds the store's lock."""
    emulator = lease["emulator"]
    if lease["state"] == broker.HELD and emulator is not None and liveness.is_gone(emulator["pid"],
                                                                                   emulator["started"]):
        lease.update(state=broker.STARTING, starting_at=moment, emulator=None)


def emulator_limits():
    return emulators.Limits(start=seconds_from(START_LIMIT_SEAM, emulators.START_LIMIT_SECONDS),
                            poll=seconds_from(START_POLL_SEAM, START_POLL_SECONDS),
                            stop=seconds_from(STOP_LIMIT_SEAM, emulators.STOP_LIMIT_SECONDS),
                            exit_wait=seconds_from(STOP_EXIT_WAIT_SEAM, android_emulator.EXIT_WAIT_SECONDS),
                            save=seconds_from(ADB_LIMIT_SEAM, android_emulator.SAVE_TIMEOUT_SECONDS),
                            adb=seconds_from(ADB_LIMIT_SEAM, android_emulator.ADB_TIMEOUT_SECONDS))


def lease_for(options, signals, request, place):
    """Tries `request` once; with --wait, again about once a poll while it is exhausted, until it is
    granted, refused for another reason, or the seconds pass. Returns Granted or Refused. A ticket
    it joined is removed on the way out, unless the store cannot be written; it then ages out."""
    try:
        outcome = None
        try:
            outcome = settle(options, signals, request, place)
        finally:
            # Any way out but a grant (a refusal or an exception) ends the wait: a signal now has
            # nothing left to stop, so it is let go and cannot cut short the ticket's removal.
            if not isinstance(outcome, broker.Granted) and signals is not None:
                signals.is_giving_back = True
        return outcome
    finally:
        if place.ticket is not None:
            leave_queue(signals, place.ticket)


def settle(options, signals, request, place):
    began = time.monotonic()
    while True:
        outcome = try_once(options, signals, request, place)
        if not isinstance(outcome, Refused) or not outcome.is_exhausted or place.ticket is None:
            return outcome
        left = options.wait - (time.monotonic() - began)
        if left <= 0:
            return outcome._replace(message=outcome.message + "Gave up after waiting %d seconds.\n" % options.wait)
        time.sleep(min(seconds_from(WAIT_POLL_SEAM, WAIT_POLL_SECONDS), left))


def try_once(options, signals, request, place):
    """One try. An abandoned release a pass finds is finished before the try answers, and a
    request that pass found exhausted is decided once more after it."""
    while True:
        outcome, abandoned = one_pass(options, signals, request, place)
        shut_down_in_turn(in_slot_order(abandoned), starting_grants(outcome))
        if not abandoned or not isinstance(outcome, Refused) or not outcome.is_exhausted:
            return outcome


def starting_grants(outcome):
    """The leases `outcome` granted that are still to be started; none for a refusal."""
    if not isinstance(outcome, broker.Granted):
        return []
    granted = outcome.lease if isinstance(outcome.lease, list) else [outcome.lease]
    return [lease for lease in granted if lease["state"] == broker.STARTING]


def one_pass(options, signals, request, place):
    """One pass, reading the spec and the listing as a new command would. Under the lock it reaps,
    keeps the place's ticket in the queue, takes over the leases the request inherits, and decides
    the request behind the tickets ahead of it.
    An exhausted request joins the queue when it may wait: with --wait, for a runtime in the form.
    Returns the outcome and the abandoned releases it stamped, for the caller to finish."""
    path = spec_path(options.spec)
    pool_spec = spec.load(path)
    if pool_spec is None:
        return Refused(exits.NO_POOL, "No pool spec at %s.\n" % path, False), []
    if place.listed is None or options.listing != listing.STANDARD_INPUT:
        place.listed = listing_of(options, True)
    listed = place.listed
    is_hardware = request.kind in HARDWARE_KINDS
    if is_hardware:
        if not hardware_rows(pool_spec, request.kind):
            return Refused(exits.NO_POOL, "The pool spec at %s has no %s row.\n" % (path, request.kind), False), []
        slots = hardware_slots(pool_spec, listed, signals, request)
        if slots is None:
            return Refused(exits.NO_POOL, UNREACHABLE_MESSAGES[request.kind], False), []
    else:
        slots = slots_of(pool_spec.rows, devices_of(listed, pool_spec.rows), NO_HARDWARE)
    if not is_hardware and not broker.pool_is_known(broker.of_kind(slots, request.kind)):
        if listed.is_new:
            with held(signals), store.locked(state_dir()):
                keep_if_new(listed, now())
        return Refused(exits.NO_POOL, "No pool device found in the listing (listing source: %s).\n"
                       % listing.NONE, False), []
    wanted = pool_spec.default_runtime if options.runtime is None else options.runtime
    queued_runtime = ticket_runtime(pool_spec, request, wanted)
    may_wait = options.wait is not None and (request.kind != ios_simulator.KIND or (
        queued_runtime is not None and broker.is_runtime(queued_runtime)))
    with held(signals), store.locked(state_dir()) as locked_store:
        moment = now()
        keep_if_new(listed, moment)
        reaped, dropped, abandoned = tidy(slots, locked_store, moment, request.spared_owner, True)
        if place.ticket is not None:
            rejoin(locked_store.waiters, place.ticket, moment)
        ahead = [ticket for ticket in broker.ahead_of(locked_store.waiters,
                                                      None if place.ticket is None else place.ticket["ticket"])
                 if broker.ticket_kind(ticket, ios_simulator.KIND) == request.kind]
        inherited = [] if request.inherits is None else broker.inherit(locked_store.leases, request.owner,
                                                                       request.inherits)
        slots_now = broker.of_kind(broker.with_reservations(slots, locked_store.reservations), request.kind)
        outcome = request.decide(pool_spec, slots_now, locked_store.leases, ahead, moment)
        if isinstance(outcome, broker.Granted):
            place.granted = outcome.lease
            if place.ticket is not None:
                remove_ticket(locked_store.waiters, place.ticket)
                place.ticket = None
        elif isinstance(outcome, broker.Exhausted) and may_wait and place.ticket is None:
            place.ticket = broker.new_ticket("%d-%s" % (os.getpid(), os.urandom(3).hex()), request.owner,
                                             request.devices, request.kind, queued_runtime, moment)
            if request.slot is not None:
                place.ticket["slot"] = request.slot
            locked_store.waiters.append(dict(place.ticket))
        if isinstance(outcome, broker.Granted) or reaped or dropped or inherited or place.ticket is not None:
            locked_store.save()
        if isinstance(outcome, broker.Granted):
            return outcome, abandoned
        if request.slot is not None and not is_hardware and not isinstance(outcome, broker.StillStarting):
            message = slot_refusal(outcome, slots_now, locked_store.leases, request.slot)
        else:
            message = refusal_message(outcome, slots_now if is_hardware else broker.ordinary(slots_now),
                                      locked_store.leases, request.kind)
        return Refused(exits.NOTHING_LEASABLE, message, isinstance(outcome, broker.Exhausted)), abandoned


def ticket_runtime(pool_spec, request, wanted):
    """The runtime a ticket for `request` records: null for a kind with no runtimes, the row's
    runtime text for a simulator slot, else `wanted`; None too when the slot's row is gone, and the
    request then waits for nothing."""
    if request.kind != ios_simulator.KIND:
        return None
    if request.slot is None:
        return wanted
    row = row_of(pool_spec, request.slot)
    return None if row is None else row.runtime


def hardware_slots(pool_spec, listed, signals, request):
    """Every slot, the request's kind's devices from that kind's device listing, or None when it
    cannot be read. An Android device is never woken."""
    if request.kind == ios_device.KIND:
        return woken_slots(pool_spec, listed, signals, request)
    hardware = android_device_listing()
    return None if hardware is None else slots_of(pool_spec.rows, devices_of(listed, pool_spec.rows),
                                                  {android_device.KIND: hardware})


def woken_slots(pool_spec, listed, signals, request):
    """Every slot, the devices among them from the device listing, or None when it cannot be read.
    A slot the request could be granted whose device is listed but not connected gets one wake
    call, in slot order, and then the listing is read once more, and that one decides. A request
    that renews a lease its owner holds could be granted no other slot, so it wakes none."""
    def fetched_slots():
        hardware = ios_device.fetch_listing(seconds_from(DEVICE_LIST_TIMEOUT_SEAM, ios_device.LIST_TIMEOUT_SECONDS))
        return None if hardware is None else slots_of(pool_spec.rows, devices_of(listed, pool_spec.rows),
                                                      {ios_device.KIND: hardware})
    slots = fetched_slots()
    if slots is None:
        return None
    with held(signals), store.locked(state_dir()) as locked_store:
        kind_slots = broker.of_kind(broker.with_reservations(slots, locked_store.reservations), request.kind)
        is_renewal = bool(broker.renewable_leases(kind_slots, locked_store.leases, request.owner, request.slot))
        sleeping = [] if is_renewal else broker.wake_candidates(kind_slots, locked_store.leases, request.slot,
                                                                 ios_device.NOT_CONNECTED)
    if not sleeping:
        return slots
    for slot in sleeping:
        ios_device.wake(slot.listed_id, ios_device.WAKE_TIMEOUT_SECONDS)
    return fetched_slots()


def held(signals):
    return contextlib.nullcontext() if signals is None else signals.held()


def tidy(slots, locked_store, moment, spared_owner, finishes_abandoned):
    """What every command that opens the store does first: reap, and drop the tickets no waiter
    polls. Returns the reaped entries, whether a ticket was dropped, and the abandoned releases
    stamped for the caller to finish with `shut_down_in_turn` once it leaves the lock."""
    refuse_misplaced([slot.row for slot in slots], locked_store)
    reaped, abandoned = broker.reap(slots, locked_store.leases, moment, liveness.is_gone, spared_owner,
                                    finishes_abandoned,
                                    seconds_from(START_ABANDONED_AGE_SEAM, broker.START_ABANDONED_AFTER_SECONDS))
    return reaped, broker.drop_unpolled(locked_store.waiters, moment), abandoned


def refuse_misplaced(rows, locked_store):
    """Raises `files.Unreadable` for a stored emulator lease whose serial or adb server is not its
    slot's row's: a stop would reach another device."""
    by_slot = {row.slot: row for row in rows}
    for lease in locked_store.leases:
        row = by_slot.get(lease["slot"])
        if emulators.is_emulator(lease) and row is not None and (
                row.kind != lease["kind"] or lease["serial"] != android_emulator.serial_of(row.console_port)
                or lease["adb_server_port"] != row.adb_server_port):
            raise files.Unreadable(locked_store.path, "holds an %s lease on slot %d whose serial or adb_server_port "
                                   "is not its row's" % (lease["kind"], lease["slot"]))


def in_slot_order(leases):
    return sorted(leases, key=lambda lease: lease["slot"])


def rejoin(waiters, ticket, moment):
    """Stamps the place's ticket polled now, putting it back with its first `queued_at` when it was
    dropped."""
    stored = next((one for one in waiters if one["ticket"] == ticket["ticket"]), None)
    if stored is None:
        stored = dict(ticket)
        waiters.append(stored)
    stored["polled_at"] = moment


def remove_ticket(waiters, ticket):
    for one in [one for one in waiters if one["ticket"] == ticket["ticket"]]:
        waiters.remove(one)


def leave_queue(signals, ticket):
    with held(signals), store.locked(state_dir()) as locked_store:
        if any(one["ticket"] == ticket["ticket"] for one in locked_store.waiters):
            remove_ticket(locked_store.waiters, ticket)
            locked_store.save()


def exhausted_message(outcome, slots, leases, kind):
    lines = ["Too few free pool devices %s. Every slot:" % wanted_text(outcome.runtime, kind)]
    lines.extend(slot_lines(slots, leases))
    if outcome.ahead:
        lines.append("%d queued request(s) ahead of this one wait for these devices; %s status lists them."
                     % (outcome.ahead, PROG))
    return "\n".join(lines) + "\n"


def slot_refusal(outcome, slots, leases, slot_number):
    """Why a slot request was refused: the slot cannot be leased now, or it has no
    device of its own to lease; then the slot's line."""
    if isinstance(outcome, broker.Exhausted):
        lines = ["Slot %d cannot be leased now:" % slot_number]
    else:
        lines = ["Slot %d has no device of its own to lease:" % slot_number]
    lines.extend(slot_lines([slot for slot in slots if slot.row.slot == slot_number], leases))
    if isinstance(outcome, broker.Exhausted) and outcome.ahead:
        lines.append("%d queued request(s) ahead of this one wait for this slot; %s status lists them."
                     % (outcome.ahead, PROG))
    return "\n".join(lines) + "\n"


def slot_lines(slots, leases):
    """One line per spec row: its slot, name, runtime, and state or holder."""
    lines = []
    for slot in slots:
        state = broker.state_of(slot, leases)
        if state == broker.LEASED:
            lease = broker.lease_of(slot, leases)
            state = "held by %s (%s)" % (lease["owner"], broker.folder_of(lease["cwd"]))
        if not broker.is_hardware(slot.row):
            lines.append("  slot %d  %s  %s  %s" % (slot.row.slot, slot.row.name, slot.row.runtime or slot.row.kind,
                                                   state))
        elif slot.matches:
            lines.append("  slot %d  %s  %s" % (slot.row.slot, slot.row.name, state))
        else:
            lines.append("  slot %d  %s  %s, %s" % (slot.row.slot, slot.row.name, state, slot.reason))
    return lines


def release(options):
    """Marks the caller's leases releasing before it fetches a listing, so a stalled fetch still
    leaves them visibly given back. After the fetch it re-stamps the ones still marked, reaps, and
    shuts down outside the lock those that remain and any abandoned release it found, removing each
    after: no one can be granted a device while it is shutting down. With no pool known it still
    releases what the store records."""
    owner = owner_of(options)
    pool_spec = spec.load(spec_path(options.spec))
    cache = None if pool_spec is None else listing.read_cache(state_dir())
    # A supplied listing is read before the mark, so a file it cannot use changes nothing.
    supplied = None if pool_spec is None or options.listing is None else listing.supplied(options.listing)
    with store.locked(state_dir()) as locked_store:
        chosen = [lease for lease in broker.held_leases(locked_store.leases, owner, options.slot)
                  if not broker.is_unknown_kind(lease)]
        kept = broker.unknown_kind_leases(locked_store.leases, owner, options.slot)
        if options.keep_pid_evidence:
            chosen = [lease for lease in chosen if lease["evidence"]["type"] == broker.TIME_LIMIT_EVIDENCE]
            kept = [lease for lease in kept if lease["evidence"]["type"] == broker.TIME_LIMIT_EVIDENCE]
        refuse_misplaced([] if pool_spec is None else pool_spec.rows, locked_store)
        if options.no_shutdown and any(emulators.is_emulator(lease) for lease in chosen):
            raise UsageError("--no-shutdown is refused: an %s lease's emulator is stopped when it is given back"
                             % android_emulator.KIND)
        mark_given_back(locked_store.leases, chosen, options.no_shutdown, now())
        if chosen:
            locked_store.save()
    if pool_spec is None:
        listed = listing.NO_LISTING
    elif supplied is not None:
        listed = supplied
    else:
        listed = fetched(cache, True)
    slots = [] if pool_spec is None else slots_of(pool_spec.rows, devices_of(listed, pool_spec.rows), NO_HARDWARE)
    with store.locked(state_dir()) as locked_store:
        moment = after_fetch_now()
        marked = [] if options.no_shutdown else stamp_releasing(locked_store.leases, chosen, moment)
        keep_if_new(listed, moment)
        reaped, dropped, abandoned = tidy(slots, locked_store, moment, owner, True)
        if marked or reaped or dropped:
            locked_store.save()
        remaining = [copy for copy in releasing_copies(locked_store.leases, marked) if copy is not None]
    shut_down_in_turn(in_slot_order(remaining + abandoned), [])
    for lease in kept:
        sys.stderr.write("robolease release: slot %d's lease is of the kind %s, which this version does not know; "
                         "it was left as it is. robolease-admin release --force --slot %d removes it.\n"
                         % (lease["slot"], lease["kind"], lease["slot"]))
    return exits.OK


def after_fetch_now():
    seam = os.environ.get(AFTER_FETCH_CLOCK_SEAM)
    return now() if seam is None else int(seam)


def stamp_releasing(leases, chosen, moment):
    """Stamps releasing now each of `chosen` still releasing as the same grant, so a fetch that
    outlasted the abandon limit does not get it reaped; returns those copies. The caller holds the
    store's lock."""
    stamped = [copy for copy in releasing_copies(leases, chosen) if copy is not None]
    for copy in stamped:
        copy["releasing_at"] = moment
    return stamped


def mark_given_back(leases, chosen, is_without_shutdown, moment):
    """Removes `chosen` from `leases` when there is to be no shutdown, and a device's lease always,
    since nothing is done to a device; else marks them releasing. The caller holds the store's lock."""
    for lease in chosen:
        if is_without_shutdown or lease["kind"] in HARDWARE_KINDS:
            leases.remove(lease)
        else:
            lease.update(state=broker.RELEASING, releasing_at=moment)


def shut_down_in_turn(chosen, starting):
    """Shuts down each releasing lease's device in slot order, outside the lock. After each, under
    the lock, that lease is removed and the ones still to shut down are stamped releasing now, so
    a slow shutdown does not get a later one reaped as abandoned; a later one no longer stored is
    not shut down, since its device may already be someone else's. A device's lease is passed over:
    nothing is done to a device. Each of `starting`, a lease the caller was granted and has not
    started, is stamped starting now too while it is still stored as that grant, so it does not age
    while the caller stops other owners' devices."""
    pending = [lease for lease in chosen if lease["kind"] not in HARDWARE_KINDS]
    while pending:
        if emulators.is_emulator(pending[0]):
            emulators.stop(pending[0], state_dir(), emulator_limits())
        else:
            ios_simulator.shut_down(pending[0]["device_id"],
                                    seconds_from(SHUTDOWN_TIMEOUT_SEAM, ios_simulator.SHUTDOWN_TIMEOUT_SECONDS))
        with store.locked(state_dir()) as locked_store:
            moment = now()
            stored = releasing_copies(locked_store.leases, pending)
            if stored[0] is not None:
                locked_store.leases.remove(stored[0])
            for later in stored[1:]:
                if later is not None:
                    later["releasing_at"] = moment
            waiting = [mine for mine in (emulators.this_start(locked_store.leases, lease) for lease in starting)
                       if mine is not None]
            for mine in waiting:
                mine["starting_at"] = moment
            if waiting or any(copy is not None for copy in stored):
                locked_store.save()
        pending = [lease for lease, copy in zip(pending[1:], stored[1:]) if copy is not None]


def releasing_copies(leases, wanted):
    """For each of `wanted`, its releasing copy in `leases`, or None when it is gone."""
    return [next((lease for lease in leases
                  if lease["state"] == broker.RELEASING and broker.is_same_grant(lease, one)), None)
            for one in wanted]


def parse_run_line(parser, args):
    """`run`'s options, with `command` the arguments after the first `--`, passed on untouched."""
    if DOUBLE_DASH not in args:
        raise UsageError("a command is required after %s" % DOUBLE_DASH)
    cut = args.index(DOUBLE_DASH)
    options = parser.parse_args(args[:cut])
    options.command = args[cut + 1:]
    if not options.command:
        raise UsageError("a command is required after %s" % DOUBLE_DASH)
    if options.listing == listing.STANDARD_INPUT:
        raise UsageError("--listing - is not taken by run: standard input is the command's")
    return options


def run_command(options):
    """Leases the devices, runs the command with them, and gives back every lease it was granted
    however the command ends. A signal before the command starts ends the run as 128 + N."""
    if options.slot is not None and options.devices != 1:
        raise UsageError("--slot leases one device; it is not taken with --devices %d" % options.devices)
    kind = kind_of(options)
    if kind == android_emulator.KIND and options.no_shutdown:
        raise UsageError("--no-shutdown is refused: an %s lease's emulator is stopped when it is given back"
                         % android_emulator.KIND)
    signals = runner.Signals()
    try:
        if options.devices == 0:
            return runner.run(signals, options.command, environment_with(None), None, None, PROG)
        return run_with_devices(signals, options, kind)
    except runner.Interrupted as interrupted:
        return runner.signalled_status(interrupted.number)


def run_with_devices(signals, options, kind):
    owner = RUN_OWNER_FORM % os.getpid()
    evidence = evidence_of(os.getpid(), options.ttl)
    place = Place()

    def decide(pool_spec, slots, leases, ahead, moment):
        if kind in HARDWARE_KINDS or options.slot is not None:
            return broker.grant_without_runtime(slots, leases, owner, options.devices, options.slot, evidence,
                                                os.getcwd(), moment, ahead)
        default_runtime = None if kind == android_emulator.KIND else pool_spec.default_runtime
        return broker.grant(default_runtime, slots, leases, owner, options.devices, options.runtime,
                            evidence, os.getcwd(), moment, ahead)
    try:
        outcome = lease_for(options, signals, Request(owner, options.devices, None, decide, None, kind, options.slot),
                            place)
        if isinstance(outcome, Refused):
            sys.stderr.write(outcome.message)
            return outcome.status
        if not start_in_turn(place.granted, signals):
            return exits.DEVICE_NOT_STARTED
        renew_every = None if evidence["type"] == broker.PID_EVIDENCE else options.ttl / RENEWALS_PER_TIME_LIMIT
        return runner.run(signals, options.command, environment_with(place.granted),
                          lambda: renew(place.granted), renew_every, PROG)
    finally:
        if place.granted is not None:
            signals.is_giving_back = True
            give_back(place.granted, options.no_shutdown)


def start_in_turn(granted, signals):
    """Starts each starting lease of `granted` in slot order, each after the one before it is
    usable, replacing it with its held copy, the leases still waiting stamped again as each start
    begins; whether all started. The first that fails is named on standard error and ends the
    starts. From the last start on, a signal ends the run again."""
    for index, lease in enumerate(granted):
        if lease["state"] != broker.STARTING:
            continue
        waiting = [later for later in granted[index + 1:] if later["state"] == broker.STARTING]
        emulators.stamp_waiting(state_dir(), waiting, signals, now)
        started = emulators.start(lease, state_dir(), now, signals, emulator_limits())
        if started.lease is None:
            sys.stderr.write(not_started_message(lease, started.is_launched))
            return False
        granted[index] = started.lease
    if any(emulators.is_emulator(lease) for lease in granted):
        # The last start let signals go; the command is not running yet, so one now ends the run.
        signals.is_giving_back = False
        if signals.missed is not None:
            raise runner.Interrupted(signals.missed)
    return True


def refusal_message(outcome, slots, leases, kind):
    if isinstance(outcome, broker.StillStarting):
        return "Slot %d's device is still starting for this owner.\n" % outcome.slot
    if isinstance(outcome, broker.DefaultRuntimeAbsent):
        return ("No pool device runs the default runtime '%s'. Run %s to create one.\n"
                % (outcome.runtime, CONVERGE_COMMAND))
    if isinstance(outcome, broker.Unavailable):
        chosen = [slot for slot in slots if slot.row.slot in outcome.slots]
        return "\n".join(["Too few usable %s slots for this request:" % kind] + slot_lines(chosen, leases)) + "\n"
    if isinstance(outcome, broker.Unmeetable):
        header = "The pool has %d device(s) %s; more were asked for." % (outcome.leasable,
                                                                         wanted_text(outcome.runtime, kind))
        return "\n".join([header] + slot_lines(slots, leases)) + "\n"
    return exhausted_message(outcome, slots, leases, kind)


def wanted_text(runtime, kind):
    """What a request wanted, for a refusal's first line: its runtime, else its kind."""
    if runtime is not None:
        return "for runtime '%s'" % runtime
    if kind == android_emulator.KIND:
        return "for an emulator"
    return "of kind %s" % kind


def environment_with(granted):
    """The wrapper's environment for the command: the three device variables for `granted`, in
    slot order, or none of them when `granted` is None; for Android leases, their serials and adb
    servers too. The caller's `ANDROID_` variables stand unless Android leases replace them."""
    env = dict(os.environ)
    for name in (DEVICE_IDS_VARIABLE, DEVICE_ID_VARIABLE, SLOTS_VARIABLE, SERIALS_VARIABLE, ADB_SERVER_PORTS_VARIABLE):
        env.pop(name, None)
    if granted:
        env[DEVICE_IDS_VARIABLE] = ",".join(lease["device_id"] for lease in granted)
        env[DEVICE_ID_VARIABLE] = granted[0]["device_id"]
        env[SLOTS_VARIABLE] = ",".join(str(lease["slot"]) for lease in granted)
    if granted and "serial" in granted[0]:
        env[SERIALS_VARIABLE] = ",".join(lease["serial"] for lease in granted)
        env[ADB_SERVER_PORTS_VARIABLE] = ",".join(str(lease["adb_server_port"]) for lease in granted)
        env[ANDROID_SERIAL_VARIABLE] = granted[0]["serial"]
        env[ANDROID_ADB_SERVER_PORT_VARIABLE] = str(granted[0]["adb_server_port"])
    return env


def renew(granted):
    """Sets `renewed_at` to now on the run's own leases still held. A store that cannot be used is
    a line on standard error: the command runs on."""
    try:
        with store.locked(state_dir()) as locked_store:
            held = [lease for lease in locked_store.leases if lease["state"] == broker.HELD
                    and any(broker.is_same_grant(lease, one) for one in granted)]
            for lease in held:
                lease["renewed_at"] = now()
            if held:
                locked_store.save()
    except files.Unreadable as error:
        sys.stderr.write("%s run: could not renew: %s\n" % (PROG, error))


def give_back(granted, is_without_shutdown):
    """Gives back the run's own leases as `release` does; a lease still starting, whose emulator was
    never started, is removed. A failure is a line on standard error and never changes the run's
    exit status."""
    try:
        with store.locked(state_dir()) as locked_store:
            mine = [lease for lease in locked_store.leases if any(broker.is_same_grant(lease, one) for one in granted)]
            chosen = in_slot_order(lease for lease in mine if lease["state"] == broker.HELD)
            unstarted = [lease for lease in mine if lease["state"] == broker.STARTING and lease["emulator"] is None]
            for lease in unstarted:
                locked_store.leases.remove(lease)
            mark_given_back(locked_store.leases, chosen, is_without_shutdown, now())
            if chosen or unstarted:
                locked_store.save()
        if not is_without_shutdown:
            shut_down_in_turn(chosen, [])
    except files.Unreadable as error:
        sys.stderr.write("%s run: could not give back its leases: %s\n" % (PROG, error))
    except runner.Interrupted:
        raise
    except Exception as error:
        report_internal_error("%s run" % PROG, error)


def rules():
    """Prints the usage rules; reads no spec, store, listing or variable."""
    print(RULES)
    return exits.OK


def status(options):
    path = spec_path(options.spec)
    pool_spec = spec.load(path)
    if pool_spec is None:
        if options.json:
            print(json.dumps(broker.report([], [], listing.NONE, [], [], liveness.is_gone, ios_simulator.KIND)))
        else:
            print("No pool spec at %s." % path)
        return exits.NO_POOL
    is_without_simulators = wants_no_simulator_listing(pool_spec.rows)
    listed = NO_LISTING if is_without_simulators else listing_of(options, False)
    has_hardware = any(row.kind in HARDWARE_KINDS for row in pool_spec.rows)
    hardware = {}
    if hardware_rows(pool_spec, ios_device.KIND):
        hardware[ios_device.KIND] = ios_device.fetch_listing(seconds_from(DEVICE_LIST_TIMEOUT_SEAM,
                                                                          ios_device.LIST_TIMEOUT_SECONDS))
    if hardware_rows(pool_spec, android_device.KIND):
        hardware[android_device.KIND] = android_device_listing()
    slots = slots_of(pool_spec.rows, devices_of(listed, pool_spec.rows), hardware)
    with store.locked(state_dir()) as locked_store:
        moment = now()
        keep_if_new(listed, moment)
        reaped, dropped, _ = tidy(slots, locked_store, moment, None, False)
        if reaped or dropped:
            locked_store.save()
        leases = list(locked_store.leases)
        waiters = list(locked_store.waiters)
        slots_now = broker.with_reservations(slots, locked_store.reservations)
    is_known = broker.pool_is_known([slot for slot in slots if not broker.is_hardware(slot.row)])
    report = broker.report(slots_now, leases, listed.source if is_known else listing.NONE, reaped, waiters,
                           liveness.is_gone, ios_simulator.KIND)
    print(json.dumps(report) if options.json else status_text(report, is_without_simulators and is_known))
    return exits.OK if is_known or has_hardware else exits.NO_POOL


def wants_no_simulator_listing(rows):
    """Whether `rows` has an Android row of either kind and no simulator row: no simulator listing
    is wanted."""
    kinds = {row.kind for row in rows}
    return ios_simulator.KIND not in kinds and bool(kinds.intersection((android_emulator.KIND, android_device.KIND)))


def status_text(report, shows_emulators):
    has_hardware = any(entry["kind"] in HARDWARE_KINDS for entry in report["slots"])
    if report["source"] == listing.NONE and not has_hardware and not shows_emulators:
        return "No pool device found in the listing (listing source: %s)." % listing.NONE
    lines = [status_line(entry) for entry in report["slots"]]
    lines.extend("  reaped slot %d (%s): %s" % (entry["slot"], entry["owner"], entry["reason"])
                 for entry in report["reaped"])
    lines.extend(waiting_line(entry) for entry in report["waiting"])
    free = sum(1 for entry in report["slots"] if entry["state"] == broker.FREE)
    lines.append("")
    lines.append("%d of %d slots free" % (free, len(report["slots"])))
    if report["source"] == listing.CACHE:
        lines.append("Device states are from the listing cache: xcrun simctl list failed.")
    return "\n".join(lines)


def waiting_line(entry):
    if entry["kind"] == ios_simulator.KIND and entry["slot"] is None:
        return ("  waiting: %s for %d device(s) on runtime '%s', queued at %d"
                % (entry["owner"], entry["devices"], entry["runtime"], entry["queued_at"]))
    wanted = ("%d %s(s)" % (entry["devices"], entry["kind"]) if entry["slot"] is None
              else "%s slot %d" % (entry["kind"], entry["slot"]))
    return "  waiting: %s for %s, queued at %d" % (entry["owner"], wanted, entry["queued_at"])


def status_line(entry):
    if entry["kind"] in HARDWARE_KINDS:
        return hardware_status_line(entry)
    parts = (["slot %d" % entry["slot"]] + [part for part in (entry["name"], entry["model"], entry["runtime"])
                                            if part is not None]
             + (["on request"] if entry.get("on_request") else []) + [entry["state"]])
    if entry["device_id"] is not None:
        parts.append("booted" if entry["booted"] else "shut down")
        parts.append(entry["device_id"])
    if entry["serial"] is not None:
        parts.append("%s on adb server %d" % (entry["serial"], entry["adb_server_port"]))
    if entry["owner"] is not None:
        parts.append("%s (%s)" % (entry["owner"], entry["folder"]))
        parts.append(evidence_text(entry["evidence"]))
    return "  ".join(parts + lease_kind_parts(entry) + reservation_parts(entry))


def lease_kind_parts(entry):
    return ["a %s lease" % entry["lease_kind"]] if "lease_kind" in entry else []


def reservation_parts(entry):
    if entry["reserved_at"] is None:
        return []
    return ([] if entry["note"] is None else [entry["note"]]) + [
        "reserved at %s" % time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["reserved_at"]))]


def hardware_status_line(entry):
    parts = ["slot %d" % entry["slot"], entry["name"], entry["kind"], entry["state"]]
    if entry["reason"] is not None:
        parts.append(entry["reason"])
    parts.append(entry["device_id"])
    if entry["owner"] is not None:
        parts.append("%s (%s)" % (entry["owner"], entry["folder"]))
        parts.append(evidence_text(entry["evidence"]))
    return "  ".join(parts + lease_kind_parts(entry) + reservation_parts(entry))


def evidence_text(evidence):
    if evidence["type"] == broker.PID_EVIDENCE:
        return "pid %d" % evidence["pid"]
    return "time limit %ds" % evidence["seconds"]


if __name__ == "__main__":
    sys.exit(main())
