"""`robolease-admin`: the command for owner-only verbs."""
import argparse
import json
import os
import sys

from robolease import _entry, broker, cli, converge, exits, files, listing, spec, starter, store
from robolease.drivers import ios_simulator

PROG = "robolease-admin"
SUMMARY = """Manage the device pool RoboLease leases from.

verbs:
  converge  create and delete simulators until they match the spec; a dry run without --apply,
            and with --check only whether they do
  init      write a starter spec where none is; --prefix TEXT adopts devices named TEXT <n>
  release   with --force --slot N, take slot N's lease back from whoever holds it
  reap      drop the leases whose holders are gone, finish the releases cut short, and say which"""
VERBS = ("converge", "init", "release", "reap")
INIT_COMMAND = "robolease-admin init"
CONVERGE_COMMAND = "robolease-admin converge"
NOT_CONVERGED = 1

SKIP_REASONS = {
    converge.NO_DEVICE_TYPE: "this Xcode has no device type %(model)s",
    converge.NO_RUNTIME: "no available runtime is named %(runtime)s",
    converge.NO_RUNTIME_ID: "no available runtime has its runtime_id",
}


class UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _parser(verb):
    parser = _Parser(prog="%s %s" % (PROG, verb), add_help=False, allow_abbrev=False)
    parser.add_argument("--spec", metavar="PATH")
    if verb == "converge":
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--apply", action="store_true")
        mode.add_argument("--check", action="store_true")
    elif verb == "init":
        parser.add_argument("--prefix", metavar="TEXT")
    elif verb == "release":
        parser.add_argument("--listing", metavar="PATH")
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--slot", metavar="N", type=cli._whole_number(1, None))
        parser.add_argument("--no-shutdown", action="store_true")
    else:
        parser.add_argument("--listing", metavar="PATH")
    return parser


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] in VERBS:
        return _run_verb(args[0], args[1:])
    return _entry.run(PROG, SUMMARY, args)


def _run_verb(verb, args):
    parser = _parser(verb)
    try:
        options = parser.parse_args(args)
        if verb == "converge":
            return converge_pool(options)
        if verb == "init":
            return write_starter_spec(options)
        if verb == "release":
            return force_release(options)
        return reap(options)
    except UsageError as error:
        sys.stderr.write(parser.format_usage())
        sys.stderr.write("%s: %s\n" % (parser.prog, error))
        return exits.USAGE
    except files.Unreadable as error:
        sys.stderr.write("%s: cannot use %s. It is left as it was.\n" % (parser.prog, error))
        return exits.UNREADABLE_STATE


def converge_pool(options):
    """Plans from the spec and one live listing; with --apply, carries the plan out. Exit 1 when
    anything waits, is shared, is ambiguous, or failed; with --check, when anything differs from
    the spec."""
    path = cli.spec_path(options.spec)
    pool_spec = spec.load(path)
    if pool_spec is None:
        sys.stderr.write("No pool spec at %s. %s writes one.\n" % (path, INIT_COMMAND))
        return exits.NO_POOL
    document = live_listing()
    if document is None:
        sys.stderr.write("xcrun simctl list failed, so nothing was created or deleted.\n")
        return exits.NO_POOL
    slots = broker.resolve(pool_spec.rows, ios_simulator.devices_in(document))
    with store.locked(cli.state_dir()) as locked_store:
        holders = {lease["device_id"]: lease["owner"] for lease in locked_store.leases}
        moment = cli.now()
        listing.write_cache(cli.state_dir(), document, moment)
        reaped, dropped, _ = cli.tidy(slots, locked_store, moment, None, False)
        if reaped or dropped:
            locked_store.save()
        kept_holders = {lease["device_id"]: lease["owner"] for lease in locked_store.leases}
    steps = converge.plan(pool_spec.rows, document, holders)
    sized = converge.sizes(pool_spec.rows, document, pool_spec.bloat_gb, kept_holders)
    retired = converge.retired(pool_spec.rows, document)
    if options.check:
        return check(steps, sized, retired)
    lines = [plan_line(step) for step in steps]
    is_settled = converge.is_converged(steps)
    if options.apply:
        done = converge.carry_out(steps, ios_simulator.CHANGE_TIMEOUT_SECONDS)
        lines = [line for step, line in zip(steps, lines) if not isinstance(step, converge.Delete)
                 and not isinstance(step, converge.Create)]
        lines.extend(outcome_line(step, is_done, new_id) for step, is_done, new_id in done)
        is_settled = is_settled and all(is_done for _, is_done, _ in done)
        if done:
            recache()
    lines.extend(size_line(found) for found in sized)
    lines.extend(retired_lines(retired))
    for line in lines:
        print(line)
    if not lines:
        print("The simulators match the spec.")
    return exits.OK if is_settled else NOT_CONVERGED


def check(steps, sized, retired):
    """Silent and 0 when nothing differs from the spec; else a summary and 1. A skipped row and a
    size that cannot be read do not count."""
    lines = [plan_line(step) for step in steps if not isinstance(step, converge.Skipped)]
    lines.extend(size_line(found) for found in sized if isinstance(found, converge.Oversized))
    lines.extend("%s is installed and no row names it" % runtime_text(runtime) for runtime, _, _ in retired)
    if not lines:
        return exits.OK
    print("The simulators do not match the spec:")
    for line in lines:
        print("  %s" % line)
    print("%s prints the plan." % CONVERGE_COMMAND)
    return NOT_CONVERGED


def live_listing():
    """One `simctl list -j` document, never the cache's, retried once after a non-zero exit; None
    when it cannot be fetched."""
    fetched = listing.obtain(None, cli.now(), False,
                             cli.seconds_from(cli.LIST_TIMEOUT_SEAM, ios_simulator.LIST_TIMEOUT_SECONDS),
                             cli.seconds_from(cli.RETRY_WAIT_SEAM, listing.RETRY_WAIT_SECONDS))
    return fetched.document


def recache():
    """Replaces the listing cache with a fetch made after the changes, or removes it when that
    fetch fails, so no command is handed a listing from before them."""
    fetched = ios_simulator.fetch_listing(cli.seconds_from(cli.LIST_TIMEOUT_SEAM, ios_simulator.LIST_TIMEOUT_SECONDS))
    with store.locked(cli.state_dir()):
        if fetched.document is not None:
            listing.write_cache(cli.state_dir(), fetched.document, cli.now())
            return
        try:
            os.remove(listing.cache_path(cli.state_dir()))
        except OSError:
            pass


def row_text(row):
    return "slot %d, %s" % (row.slot, row.name)


def plan_line(step):
    """The line for a planned step. A create or delete under --apply is reported by `outcome_line`."""
    row = row_text(step.row)
    if isinstance(step, converge.Create):
        return "would create %s (%s on %s)" % (row, step.row.model, step.row.runtime)
    if isinstance(step, converge.Delete):
        return "would delete %s: it has %s's name but does not match the row" % (step.device_id, row)
    if isinstance(step, converge.DeviceWaits):
        return "waiting: %s has %s's name but does not match the row, and %s" % (
            step.device_id, row, wait_text(step))
    if isinstance(step, converge.RowWaits):
        return "waiting: %s, until the device with its name can be replaced" % row
    if isinstance(step, converge.Skipped):
        reason = SKIP_REASONS[step.reason] % {"model": step.row.model, "runtime": step.row.runtime}
        return "skipped: %s, because %s" % (row, reason)
    if isinstance(step, converge.SharedName):
        return "several devices have %s's name, none is changed; resolve them by hand: %s" % (
            row, ", ".join(step.device_ids))
    if isinstance(step, converge.AmbiguousRuntime):
        shown = [one for one in step.runtime_ids if ios_simulator.is_identifier(one)]
        return "%s: several available runtimes are named %s; give the row a runtime_id: %s" % (
            row, step.row.runtime, ", ".join(shown))
    return "%s: its runtime_id is an available runtime not named %s" % (row, step.row.runtime)


def size_line(found):
    row = row_text(found.row)
    if isinstance(found, converge.SizeUnknown):
        return "%s: size unknown, its folder cannot be read" % row
    holder = ""
    if found.owner is not None and broker.OWNER_FORM.fullmatch(found.owner):
        holder = ", and a lease of %s names it" % found.owner
    return "%s is over bloat_gb%s; to erase it: xcrun simctl erase %s" % (row, holder, found.device_id)


def retired_lines(retired):
    """Each retired runtime, and the lines that would remove it for the person to run."""
    images = None
    if any(is_empty for _, _, is_empty in retired):
        images = ios_simulator.runtime_images(cli.seconds_from(cli.LIST_TIMEOUT_SEAM, ios_simulator.LIST_TIMEOUT_SECONDS))
    lines = []
    for runtime, device_ids, is_empty in retired:
        lines.append("retired: %s is installed and no row names it" % runtime_text(runtime))
        if device_ids:
            lines.append("  xcrun simctl delete %s" % " ".join(device_ids))
        image_id = None if not is_empty or images is None else images.get(runtime.identifier)
        if image_id is not None and ios_simulator.is_identifier(image_id):
            lines.append("  xcrun simctl runtime delete %s" % image_id)
    return lines


def runtime_text(runtime):
    if broker.RUNTIME_FORM.fullmatch(runtime.name):
        return runtime.name
    if ios_simulator.is_identifier(runtime.identifier):
        return runtime.identifier
    return "a runtime"


def wait_text(step):
    if step.reason == converge.HELD:
        return "a lease of %s names it" % step.owner
    if step.reason == converge.BOOTED:
        return "it is booted"
    return "its row cannot be made"


def outcome_line(step, is_done, new_id):
    row = row_text(step.row)
    if isinstance(step, converge.Delete):
        if is_done:
            return "deleted %s, which had %s's name" % (step.device_id, row)
        return "failed: simctl delete %s; %s is not made" % (step.device_id, row)
    if is_done:
        return "created %s%s" % (row, "" if new_id is None else ": %s" % new_id)
    return "failed: simctl create for %s" % row


def write_starter_spec(options):
    """Writes a spec where no file is, from one live listing: the devices named `--prefix <n>` as
    rows, else no rows and the newest available iOS runtime as the default."""
    path = cli.spec_path(options.spec)
    if os.path.lexists(path):
        raise files.Unreadable(path, "a file is already there")
    document = live_listing()
    if document is None:
        sys.stderr.write("xcrun simctl list failed, so no spec was written.\n")
        return exits.NO_POOL
    rows, shared = ([], []) if options.prefix is None else starter.adopted_rows(document, options.prefix)
    for name in shared:
        sys.stderr.write("several devices are named %s; it gets no row.\n" % name)
    default_runtime = rows[0]["runtime"] if rows else starter.newest_ios_runtime(document)
    if default_runtime is None:
        sys.stderr.write("No available iOS runtime, so no spec was written.\n")
        return exits.NO_POOL
    files.create_whole(path, starter.spec_document(rows, default_runtime))
    print("Wrote %s with %d row(s)." % (path, len(rows)))
    if rows:
        return exits.OK
    if broker.is_runtime(default_runtime):
        print("A row in its devices list looks like this:")
        print(json.dumps(starter.example_row(default_runtime)))
    else:
        sys.stderr.write("No example row is printed: the newest iOS runtime's name is not in the form a runtime name takes.\n")
    return exits.OK


def force_release(options):
    """Takes slot N's lease back whoever holds it and whatever its state: it is set aside under
    the lock before this command reaps, so a gone holder's device is still shut down, then marked
    releasing, shut down outside the lock, and removed. An abandoned release on another slot is
    finished too, `--no-shutdown` or not."""
    if not options.force or options.slot is None:
        raise UsageError("release takes a slot's lease back only with --force and --slot N")
    pool_spec = spec.load(cli.spec_path(options.spec))
    listed = listing.NO_LISTING if pool_spec is None else cli.listing_of(options, True)
    slots = [] if pool_spec is None else broker.resolve(pool_spec.rows, cli.devices_of(listed))
    with store.locked(cli.state_dir()) as locked_store:
        moment = cli.now()
        cli.keep_if_new(listed, moment)
        chosen = [lease for lease in locked_store.leases if lease["slot"] == options.slot]
        for lease in chosen:
            locked_store.leases.remove(lease)
        reaped, dropped, abandoned = cli.tidy(slots, locked_store, moment, None, True)
        if not options.no_shutdown:
            for lease in chosen:
                lease.update(state=broker.RELEASING, releasing_at=moment)
                locked_store.leases.append(lease)
        if chosen or reaped or dropped:
            locked_store.save()
    cli.shut_down_in_turn(cli.in_slot_order(([] if options.no_shutdown else chosen) + abandoned))
    if not chosen:
        print("Slot %d has no lease; nothing was released." % options.slot)
    for lease in chosen:
        print("Took slot %d back from %s." % (options.slot, owner_text(lease["owner"])))
    return exits.OK


def reap(options):
    """Reaps as every command does, from the spec and listing `status` would use, and says what it
    reaped. Shuts down only the devices of the abandoned releases it finishes."""
    pool_spec = spec.load(cli.spec_path(options.spec))
    listed = listing.NO_LISTING if pool_spec is None else cli.listing_of(options, False)
    slots = [] if pool_spec is None else broker.resolve(pool_spec.rows, cli.devices_of(listed))
    with store.locked(cli.state_dir()) as locked_store:
        moment = cli.now()
        cli.keep_if_new(listed, moment)
        reaped, dropped, abandoned = cli.tidy(slots, locked_store, moment, None, True)
        if reaped or dropped:
            locked_store.save()
    cli.shut_down_in_turn(cli.in_slot_order(abandoned))
    if not reaped:
        print("Nothing to reap.")
    for entry in reaped:
        print("reaped slot %d (%s): %s" % (entry["slot"], owner_text(entry["owner"]), entry["reason"]))
    return exits.OK


def owner_text(owner):
    return owner if broker.OWNER_FORM.fullmatch(owner) else "an owner whose name is not shown"


if __name__ == "__main__":
    sys.exit(main())
