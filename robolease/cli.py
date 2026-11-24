"""`robolease`: the command for agent-safe verbs."""
import argparse
import json
import os
import re
import sys
import time

from robolease import broker, exits, files, listing, liveness, spec, store
from robolease._entry import run
from robolease.drivers import ios_simulator

PROG = "robolease"
SUMMARY = """Lease simulators and devices to agents.

verbs:
  acquire  lease a pool device to an owner and print the lease as one line of JSON
  status   show every slot in the pool and who holds it
  release  give the owner's lease back and shut its device down"""

OWNER_VARIABLE = "ROBOLEASE_OWNER"
SPEC_VARIABLE = "ROBOLEASE_SPEC"
STATE_VARIABLE = "ROBOLEASE_STATE_DIR"
DEFAULT_SPEC = "~/.config/robolease/pool.json"
DEFAULT_STATE_DIR = "~/.local/state/robolease"
CLOCK_SEAM = "_ROBOLEASE_NOW"
SHUTDOWN_TIMEOUT_SEAM = "_ROBOLEASE_SHUTDOWN_TIMEOUT"
LIST_TIMEOUT_SEAM = "_ROBOLEASE_LIST_TIMEOUT"
RETRY_WAIT_SEAM = "_ROBOLEASE_LIST_RETRY_WAIT"
CONVERGE_COMMAND = "robolease-admin converge"
VERBS = ("acquire", "status", "release")


class UsageError(Exception):
    pass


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


def _parser(verb):
    parser = _Parser(prog="%s %s" % (PROG, verb), add_help=False, allow_abbrev=False)
    parser.add_argument("--spec", metavar="PATH")
    parser.add_argument("--listing", metavar="PATH")
    if verb == "acquire":
        parser.add_argument("--owner")
        parser.add_argument("--runtime")
        parser.add_argument("--cwd", metavar="PATH")
        parser.add_argument("--owner-pid", metavar="PID", type=_whole_number(0, broker.LARGEST_PID), default=0)
        parser.add_argument("--ttl", metavar="SECONDS", type=_whole_number(1, None),
                            default=broker.DEFAULT_TIME_LIMIT_SECONDS)
    elif verb == "release":
        parser.add_argument("--owner")
        parser.add_argument("--slot", metavar="N", type=_whole_number(1, None))
        parser.add_argument("--no-shutdown", action="store_true")
    else:
        parser.add_argument("--json", action="store_true")
    return parser



def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] in VERBS:
        return _run_verb(args[0], args[1:])
    return run(PROG, SUMMARY, args)


def _run_verb(verb, args):
    parser = _parser(verb)
    try:
        options = parser.parse_args(args)
        if verb == "acquire":
            return acquire(options)
        if verb == "release":
            return release(options)
        return status(options)
    except UsageError as error:
        sys.stderr.write(parser.format_usage())
        sys.stderr.write("%s: %s\n" % (parser.prog, error))
        return exits.USAGE
    except files.Unreadable as error:
        sys.stderr.write("%s: cannot use %s. It is left as it was.\n" % (parser.prog, error))
        return exits.UNREADABLE_STATE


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


def evidence_of(options):
    """Pid evidence when the owner pid's start time reads in the form the store accepts, else the
    time limit (D18, D20)."""
    if options.owner_pid > 0:
        started = liveness.start_time(options.owner_pid)
        if started is not None and broker.is_start_time(started):
            return broker.pid_evidence(options.owner_pid, started)
    return broker.time_limit(options.ttl)


def seconds_from(seam, default):
    value = os.environ.get(seam)
    return default if value is None else float(value)


def listing_of(options, reuses_fresh_cache):
    """The listing the command works from: `--listing`'s, else a fetch or the cache. The cache
    is read first, so a cache that cannot be read stops the command before anything replaces it."""
    cache = listing.read_cache(state_dir())
    if options.listing is not None:
        return listing.supplied(options.listing)
    return listing.obtain(cache, now(), reuses_fresh_cache,
                          seconds_from(LIST_TIMEOUT_SEAM, ios_simulator.LIST_TIMEOUT_SECONDS),
                          seconds_from(RETRY_WAIT_SEAM, listing.RETRY_WAIT_SECONDS))


def devices_of(listed):
    return None if listed.document is None else ios_simulator.devices_in(listed.document)


def keep_if_new(listed, moment):
    """Replaces the cache with a listing this command fetched or was given. The caller holds the
    store's lock."""
    if listed.is_new:
        listing.write_cache(state_dir(), listed.document, moment)


def acquire(options):
    owner = owner_of(options)
    pool_spec = spec.load(spec_path(options.spec))
    if pool_spec is None:
        sys.stderr.write("No pool spec at %s.\n" % spec_path(options.spec))
        return exits.NO_POOL
    listed = listing_of(options, True)
    slots = broker.resolve(pool_spec.rows, devices_of(listed))
    if not broker.pool_is_known(slots):
        if listed.is_new:
            with store.locked(state_dir()):
                keep_if_new(listed, now())
        sys.stderr.write("No pool device found in the listing (listing source: %s).\n" % listing.NONE)
        return exits.NO_POOL
    cwd = os.getcwd() if options.cwd is None else os.path.abspath(options.cwd)
    evidence = evidence_of(options)
    with store.locked(state_dir()) as locked_store:
        moment = now()
        keep_if_new(listed, moment)
        reaped = broker.reap(slots, locked_store.leases, moment, liveness.is_gone, owner)
        outcome = broker.acquire(pool_spec, slots, locked_store.leases, owner, options.runtime,
                                 evidence, cwd, moment)
        if isinstance(outcome, broker.Granted) or reaped:
            locked_store.save()
        if isinstance(outcome, broker.Granted):
            print(json.dumps(outcome.lease))
            return exits.OK
        if isinstance(outcome, broker.DefaultRuntimeAbsent):
            sys.stderr.write("No pool device runs the default runtime '%s'. Run %s to create one.\n"
                             % (outcome.runtime, CONVERGE_COMMAND))
            return exits.NOTHING_LEASABLE
        sys.stderr.write(exhausted_message(outcome.runtime, slots, locked_store.leases))
        return exits.NOTHING_LEASABLE


def exhausted_message(runtime, slots, leases):
    lines = ["No free pool device for runtime '%s'. Every slot:" % runtime]
    for slot in slots:
        state = broker.state_of(slot, leases)
        if state == broker.LEASED:
            lease = broker.lease_of(slot, leases)
            state = "held by %s (%s)" % (lease["owner"], broker.folder_of(lease["cwd"]))
        lines.append("  slot %d  %s  %s  %s" % (slot.row.slot, slot.row.name, slot.row.runtime, state))
    return "\n".join(lines) + "\n"


def release(options):
    """Marks the caller's lease releasing, shuts its device down outside the lock, then removes
    the lease: no one can be granted the device while it is shutting down. With no pool known
    it still releases what the store records."""
    owner = owner_of(options)
    pool_spec = spec.load(spec_path(options.spec))
    listed = listing.NO_LISTING if pool_spec is None else listing_of(options, True)
    slots = [] if pool_spec is None else broker.resolve(pool_spec.rows, devices_of(listed))
    with store.locked(state_dir()) as locked_store:
        moment = now()
        keep_if_new(listed, moment)
        reaped = broker.reap(slots, locked_store.leases, moment, liveness.is_gone, owner)
        lease = broker.held_lease(locked_store.leases, owner, options.slot)
        if lease is not None and options.no_shutdown:
            locked_store.leases.remove(lease)
        elif lease is not None:
            lease.update(state=broker.RELEASING, releasing_at=moment)
        if lease is not None or reaped:
            locked_store.save()
    if lease is None or options.no_shutdown:
        return exits.OK
    ios_simulator.shut_down(lease["device_id"],
                            seconds_from(SHUTDOWN_TIMEOUT_SEAM, ios_simulator.SHUTDOWN_TIMEOUT_SECONDS))
    with store.locked(state_dir()) as locked_store:
        if lease in locked_store.leases:
            locked_store.leases.remove(lease)
            locked_store.save()
    return exits.OK


def status(options):
    path = spec_path(options.spec)
    pool_spec = spec.load(path)
    if pool_spec is None:
        if options.json:
            print(json.dumps(broker.report([], [], listing.NONE, [])))
        else:
            print("No pool spec at %s." % path)
        return exits.NO_POOL
    listed = listing_of(options, False)
    slots = broker.resolve(pool_spec.rows, devices_of(listed))
    with store.locked(state_dir()) as locked_store:
        moment = now()
        keep_if_new(listed, moment)
        reaped = broker.reap(slots, locked_store.leases, moment, liveness.is_gone, None)
        if reaped:
            locked_store.save()
        leases = list(locked_store.leases)
    is_known = broker.pool_is_known(slots)
    report = broker.report(slots, leases, listed.source if is_known else listing.NONE, reaped)
    print(json.dumps(report) if options.json else status_text(report))
    return exits.OK if is_known else exits.NO_POOL


def status_text(report):
    if report["source"] == listing.NONE:
        return "No pool device found in the listing (listing source: %s)." % listing.NONE
    lines = [status_line(entry) for entry in report["slots"]]
    lines.extend("  reaped slot %d (%s): %s" % (entry["slot"], entry["owner"], entry["reason"])
                 for entry in report["reaped"])
    free = sum(1 for entry in report["slots"] if entry["state"] == broker.FREE)
    lines.append("")
    lines.append("%d of %d slots free" % (free, len(report["slots"])))
    if report["source"] == listing.CACHE:
        lines.append("Device states are from the listing cache: xcrun simctl list failed.")
    return "\n".join(lines)


def status_line(entry):
    parts = ["slot %d" % entry["slot"], entry["name"], entry["model"], entry["runtime"], entry["state"]]
    if entry["device_id"] is not None:
        parts.append("booted" if entry["booted"] else "shut down")
        parts.append(entry["device_id"])
    if entry["owner"] is not None:
        parts.append("%s (%s)" % (entry["owner"], entry["folder"]))
        parts.append(evidence_text(entry["evidence"]))
    return "  ".join(parts)


def evidence_text(evidence):
    if evidence["type"] == broker.PID_EVIDENCE:
        return "pid %d" % evidence["pid"]
    return "time limit %ds" % evidence["seconds"]


if __name__ == "__main__":
    sys.exit(main())
