"""`robolease-admin`: the command for owner-only verbs."""
import argparse
import json
import os
import sys

from robolease import _entry, broker, cli, converge, emulators, exits, files, listing, spec, starter, store
from robolease.drivers import android_emulator, ios_simulator

PROG = "robolease-admin"
VERB_WORDS = (
    ("converge", ("Create and delete simulators until they match the spec; a dry run without --apply,",
                  "and with --check only whether they do")),
    ("init", ("Write a starter spec where none is; --prefix TEXT adopts devices named TEXT <n>",)),
    ("release", ("With --force --slot N, take slot N's lease back from whoever holds it",)),
    ("reap", ("Drop the leases whose holders are gone, finish the releases cut short, and say which",)),
    ("repair", ("Set aside the store's broken entries after copying it; a dry run without --apply",)),
    ("reserve", ("With --slot N [--note TEXT], keep slot N from every request until it is unreserved",)),
    ("skills", ("With --to DIR, copy the agent skills this install holds into DIR",)),
    ("unreserve", ("With --slot N, end slot N's reservation",)),
)
# SUMMARY's verb column: the width of the longest verb, `unreserve`.
VERB_WIDTH = 9
SUMMARY = cli.verb_summary("Manage the device pool RoboLease leases from.", VERB_WORDS, VERB_WIDTH)
VERBS = tuple(verb for verb, _ in VERB_WORDS)
UNRESERVE_COMMAND = "robolease-admin unreserve"
FORCE_RELEASE_COMMAND = "robolease-admin release --force"
REPAIR_COMMAND = cli.REPAIR_COMMAND
INIT_COMMAND = "robolease-admin init"
CONVERGE_COMMAND = "robolease-admin converge"
NOT_CONVERGED = 1
SKILLS_FOLDER = "skills"
SKILL_FILE = "SKILL.md"
# What `skills` finds at each skill's place in DIR.
TO_WRITE, SAME, DIFFERS, LINK, NOT_FOLDER, NOT_FILE = "write", "same", "differs", "link", "not-folder", "not-file"
SKILL_REFUSALS = {
    LINK: "%s is a symbolic link, which this verb never writes through. Nothing was written.",
    NOT_FOLDER: "%s is not a folder. Nothing was written.",
    NOT_FILE: "%s is not a file. Nothing was written.",
    DIFFERS: "%s differs from this install's copy. Nothing was written; run it again with --replace to write over it.",
}

SKIP_REASONS = {
    converge.NO_DEVICE_TYPE: "this Xcode has no device type %(model)s",
    converge.NO_RUNTIME: "no available runtime is named %(runtime)s",
    converge.NO_RUNTIME_ID: "no available runtime has its runtime_id",
}
AVD_SKIP_REASONS = {
    converge.NO_IMAGE: "no system image %(image)s is under %(images)s",
    converge.NO_CPU: "the emulator runs no image whose ABI is %(abi)s",
}


class UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _parser(verb):
    parser = cli.new_parser(_Parser, PROG, verb, VERB_WORDS)
    if verb not in ("unreserve", "repair", "skills"):
        parser.add_argument("--spec", metavar="PATH",
                            help="The pool spec; else ROBOLEASE_SPEC, else %s" % cli.DEFAULT_SPEC)
    if verb == "converge":
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--apply", action="store_true", help="Create and delete the devices the plan names")
        mode.add_argument("--check", action="store_true",
                          help="Change nothing; print nothing and exit 0 when the simulators match the spec, "
                               "else a summary and exit 1")
    elif verb == "init":
        parser.add_argument("--prefix", metavar="TEXT", help="Make each available device named TEXT <n> slot n's row")
    elif verb == "release":
        parser.add_argument("--listing", metavar="PATH", help=cli.LISTING_HELP)
        parser.add_argument("--force", action="store_true", help="Required: take the lease back whoever holds it")
        parser.add_argument("--slot", metavar="N", type=cli._whole_number(1, None), help="The slot whose lease to take back")
        parser.add_argument("--no-shutdown", action="store_true", help="Leave the lease's device running")
    elif verb == "reserve":
        parser.add_argument("--slot", metavar="N", type=cli._whole_number(1, None), required=True,
                            help="The slot to reserve")
        parser.add_argument("--note", metavar="TEXT", type=_note,
                            help="1 to 80 characters, each from space to ~, that status shows beside the slot")
        parser.add_argument("--listing", metavar="PATH", help=cli.LISTING_HELP)
    elif verb == "unreserve":
        parser.add_argument("--slot", metavar="N", type=cli._whole_number(1, None), required=True,
                            help="The slot whose reservation to end")
    elif verb == "repair":
        parser.add_argument("--apply", action="store_true",
                            help="Copy the store, then save it without what it cannot read")
    elif verb == "skills":
        parser.add_argument("--to", metavar="DIR", type=_folder, required=True,
                            help="The folder to copy the skills into; made when missing")
        parser.add_argument("--replace", action="store_true",
                            help="Overwrite a skill's file there when it differs from this install's")
    else:
        parser.add_argument("--listing", metavar="PATH", help=cli.LISTING_HELP)
    return parser


def _note(text):
    """An argparse type: `text`, when it is in the note form."""
    if not broker.is_note(text):
        raise argparse.ArgumentTypeError("a note is 1 to 80 characters, each from space to ~")
    return text


def _folder(text):
    """An argparse type: `text`, when it names a folder; an empty one would mean the current folder."""
    if not text:
        raise argparse.ArgumentTypeError('"" names no folder')
    return text


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] in VERBS:
        return _run_verb(args[0], args[1:])
    return _entry.run(PROG, SUMMARY, args)


def _run_verb(verb, args):
    parser = _parser(verb)
    parser.add_argument(cli.HELP_OPTION, action="store_true", help=cli.HELP_LINE)
    if cli.asks_for_help(verb, args):
        sys.stdout.write(cli.verb_help(parser))
        return exits.OK
    try:
        options = parser.parse_args(args)
        if verb == "converge":
            return converge_pool(options)
        if verb == "init":
            return write_starter_spec(options)
        if verb == "release":
            return force_release(options)
        if verb == "reserve":
            return reserve(options)
        if verb == "unreserve":
            return unreserve(options)
        if verb == "repair":
            return repair(options)
        if verb == "skills":
            return copy_skills(options)
        return reap(options)
    except UsageError as error:
        sys.stderr.write(parser.format_usage())
        sys.stderr.write("%s: %s\n" % (parser.prog, error))
        return exits.USAGE
    except files.Unreadable as error:
        cli.report_unreadable(parser.prog, error)
        return exits.UNREADABLE_STATE
    except Exception as error:
        cli.report_internal_error(parser.prog, error)
        return exits.INTERNAL_ERROR


def converge_pool(options):
    """Plans from the spec's simulator rows and one live listing, and from its emulator rows and the
    AVD home; with --apply, carries the plan out. A spec with emulator rows and no simulator row
    fetches no listing. Exit 1 when anything waits, is shared, is ambiguous, is in the way, or
    failed; with --check, when anything differs from the spec."""
    path = cli.spec_path(options.spec)
    pool_spec = spec.load(path)
    if pool_spec is None:
        sys.stderr.write("No pool spec at %s. %s writes one.\n" % (path, INIT_COMMAND))
        return exits.NO_POOL
    rows = [row for row in pool_spec.rows if row.kind == ios_simulator.KIND]
    emulator_rows = [row for row in pool_spec.rows if row.kind == android_emulator.KIND]
    document = None
    if rows or not emulator_rows:
        document = live_listing()
        if document is None:
            sys.stderr.write("xcrun simctl list failed, so nothing was created or deleted.\n")
            return exits.NO_POOL
    simulators = [] if document is None else ios_simulator.devices_in(document)
    slots = cli.slots_of(pool_spec.rows, simulators + cli.devices_of(listing.NO_LISTING, pool_spec.rows), cli.NO_HARDWARE)
    with store.locked(cli.state_dir()) as locked_store:
        holders = {lease["device_id"]: lease["owner"] for lease in locked_store.leases}
        moment = cli.now()
        if document is not None:
            listing.write_cache(cli.state_dir(), document, moment)
        reaped, dropped, _ = cli.tidy(slots, locked_store, moment, None, False)
        if reaped or dropped:
            locked_store.save()
        kept_holders = {lease["device_id"]: lease["owner"] for lease in locked_store.leases}
    steps, sized, retired = [], [], []
    if document is not None:
        steps = converge.plan(rows, document, holders)
        sized = converge.sizes(rows, document, pool_spec.bloat_gb, kept_holders)
        retired = converge.retired(rows, document)
    avd_steps = converge.avd_plan(emulator_rows)
    if options.check:
        return check(steps + avd_steps, sized, "simulators" if not emulator_rows else "devices")
    lines = [plan_line(step) for step in steps]
    is_settled = converge.is_converged(steps + avd_steps)
    if options.apply:
        done = converge.carry_out(steps, ios_simulator.CHANGE_TIMEOUT_SECONDS)
        lines = [line for step, line in zip(steps, lines) if not isinstance(step, converge.Delete)
                 and not isinstance(step, converge.Create)]
        lines.extend(outcome_line(step, is_done, new_id) for step, is_done, new_id in done)
        is_settled = is_settled and all(is_done for _, is_done, _ in done)
        if done:
            recache()
    lines.extend(size_line(found) for found in sized)
    lines.extend(retired_lines(retired, {row.runtime for row in rows}))
    avd_lines, is_made = avd_outcome_lines(avd_steps, options.apply)
    lines.extend(avd_lines)
    for line in lines:
        print(line)
    if not lines:
        print("The simulators match the spec." if not emulator_rows else "The devices match the spec.")
    return exits.OK if is_settled and is_made else NOT_CONVERGED


def avd_outcome_lines(avd_steps, is_applied):
    """The emulator rows' lines, and whether every AVD this run tried to create was made."""
    if not is_applied:
        return [plan_line(step) for step in avd_steps], True
    failures = dict((step.row.slot, reason) for step, reason in converge.create_avds(avd_steps))
    lines = [plan_line(step) if not isinstance(step, converge.AvdCreate)
             else avd_create_line(step, failures[step.row.slot]) for step in avd_steps]
    return lines, not any(failures.values())


def avd_create_line(step, failure):
    if failure is None:
        return "created %s: %s" % (row_text(step.row), android_emulator.folder_path(step.row.name))
    return "failed: %s was not created: %s" % (row_text(step.row), failure)


def check(steps, sized, kinds):
    """Silent and 0 when nothing differs from the spec; else a summary and 1. A skipped row, a
    size that cannot be read, a retired runtime, an emulator row with no image and an AVD on
    another image do not count."""
    lines = [plan_line(step) for step in steps if not isinstance(step, converge.NOT_DRIFT)]
    lines.extend(size_line(found) for found in sized if isinstance(found, converge.Oversized))
    if not lines:
        return exits.OK
    print("The %s do not match the spec:" % kinds)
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
    if isinstance(step, converge.AvdCreate):
        return "would create %s from %s" % (row, step.row.system_image)
    if isinstance(step, converge.AvdSkipped):
        return "skipped: %s, because %s" % (row, AVD_SKIP_REASONS[step.reason] % {
            "image": step.row.system_image, "abi": step.row.system_image.split("/")[-1],
            "images": os.path.join(android_emulator.sdk_dir(), android_emulator.IMAGES_FOLDER)})
    if isinstance(step, converge.AvdNoImage):
        return "%s: no AVD, and the row names no system_image to create it from" % row
    if isinstance(step, converge.AvdOtherImage):
        return "%s: its AVD is from another image; to replace it, remove %s and %s" % (row, step.ini, step.folder)
    if isinstance(step, converge.AvdInTheWay):
        return "%s: %s is in the way; remove it, or make the AVD whole, before converge creates one" % (
            row, step.path)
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


def retired_lines(retired, row_runtimes):
    """Each retired runtime, and the lines that would remove it for the person to run. One whose
    name is in `row_runtimes` is named by its identifier too, and gets no removal line: it is the
    rows' own version, not an older one."""
    images = None
    if any(is_empty for _, _, is_empty in retired):
        images = ios_simulator.runtime_images(cli.seconds_from(cli.LIST_TIMEOUT_SEAM, ios_simulator.LIST_TIMEOUT_SECONDS))
    lines = []
    for runtime, device_ids, is_empty in retired:
        is_namesake = runtime.name in row_runtimes
        if is_namesake and ios_simulator.is_identifier(runtime.identifier):
            lines.append("retired: %s (%s) is installed and no row's runtime_id names it" % (
                runtime_text(runtime), runtime.identifier))
        else:
            lines.append("retired: %s is installed and no row names it" % runtime_text(runtime))
        if is_namesake:
            continue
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
    rows = [] if pool_spec is None else pool_spec.rows
    if options.no_shutdown and any(row.slot == options.slot and row.kind == android_emulator.KIND for row in rows):
        raise no_shutdown_refused()
    listed = listing.NO_LISTING if pool_spec is None else cli.listing_of(options, True)
    slots = [] if pool_spec is None else cli.slots_of(pool_spec.rows, cli.devices_of(listed, pool_spec.rows), cli.NO_HARDWARE)
    with store.locked(cli.state_dir()) as locked_store:
        moment = cli.now()
        cli.keep_if_new(listed, moment)
        chosen = [lease for lease in locked_store.leases if lease["slot"] == options.slot]
        if options.no_shutdown and any(emulators.is_emulator(lease) for lease in chosen):
            raise no_shutdown_refused()
        is_reserved = any(one["slot"] == options.slot for one in locked_store.reservations)
        for lease in chosen:
            locked_store.leases.remove(lease)
        reaped, dropped, abandoned = cli.tidy(slots, locked_store, moment, None, True)
        stopped = [] if options.no_shutdown else [one for one in chosen if one["kind"] not in cli.HARDWARE_KINDS
                                                   and not broker.is_unknown_kind(one)]
        for lease in stopped:
            lease.update(state=broker.RELEASING, releasing_at=moment)
            locked_store.leases.append(lease)
        if chosen or reaped or dropped:
            locked_store.save()
    cli.shut_down_in_turn(cli.in_slot_order(stopped + abandoned), [])
    if not chosen:
        print("Slot %d has no lease; nothing was released." % options.slot)
    for lease in chosen:
        print("Took slot %d back from %s." % (options.slot, owner_text(lease["owner"])))
        if broker.is_unknown_kind(lease):
            print("Its lease was of the kind %s, which this version does not know; no device was touched."
                  % lease["kind"])
    if is_reserved:
        print("Slot %d stays reserved; %s --slot %d ends the reservation." % (options.slot, UNRESERVE_COMMAND, options.slot))
    return exits.OK


def no_shutdown_refused():
    return UsageError("--no-shutdown is refused: an %s slot's emulator is stopped when its lease is taken back"
                      % android_emulator.KIND)


def reap(options):
    """Reaps as every command does, from the spec and listing `status` would use, and says what it
    reaped. Shuts down only the devices of the abandoned releases it finishes."""
    pool_spec = spec.load(cli.spec_path(options.spec))
    listed = listing.NO_LISTING if pool_spec is None else cli.listing_of(options, False)
    slots = [] if pool_spec is None else cli.slots_of(pool_spec.rows, cli.devices_of(listed, pool_spec.rows), cli.NO_HARDWARE)
    with store.locked(cli.state_dir()) as locked_store:
        moment = cli.now()
        cli.keep_if_new(listed, moment)
        reaped, dropped, abandoned = cli.tidy(slots, locked_store, moment, None, True)
        if reaped or dropped:
            locked_store.save()
    cli.shut_down_in_turn(cli.in_slot_order(abandoned), [])
    if not reaped:
        print("Nothing to reap.")
    for entry in reaped:
        print("reaped slot %d (%s): %s" % (entry["slot"], owner_text(entry["owner"]), entry["reason"]))
    return exits.OK


def reserve(options):
    """Reserves slot N after reaping as `status` does. A slot already reserved keeps its
    reservation; a slot with a stored lease, by its number or on its device, is refused."""
    path = cli.spec_path(options.spec)
    pool_spec = spec.load(path)
    if pool_spec is None:
        sys.stderr.write("No pool spec at %s. %s writes one.\n" % (path, INIT_COMMAND))
        return exits.NO_POOL
    rows = [row for row in pool_spec.rows if row.slot == options.slot]
    if not rows:
        sys.stderr.write("%s reserve: the spec at %s has no slot %d.\n" % (PROG, path, options.slot))
        return exits.USAGE
    listed = cli.listing_of(options, False)
    slots = cli.slots_of(pool_spec.rows, cli.devices_of(listed, pool_spec.rows), cli.NO_HARDWARE)
    slot = next(one for one in slots if one.row is rows[0])
    with store.locked(cli.state_dir()) as locked_store:
        moment = cli.now()
        cli.keep_if_new(listed, moment)
        reaped, dropped, _ = cli.tidy(slots, locked_store, moment, None, False)
        is_reserved = any(one["slot"] == options.slot for one in locked_store.reservations)
        holder = None if is_reserved else lease_on(slot, locked_store.leases)
        is_new = not is_reserved and holder is None
        if is_new:
            locked_store.reservations.append(broker.new_reservation(options.slot, options.note, moment))
        if is_new or reaped or dropped:
            locked_store.save()
    if is_reserved:
        print("Slot %d is already reserved; its reservation is left as it was." % options.slot)
        return exits.OK
    if holder is not None:
        sys.stderr.write("Slot %d has a lease of %s, so it is not reserved. %s --slot %d takes it back first.\n"
                         % (options.slot, owner_text(holder["owner"]), FORCE_RELEASE_COMMAND, options.slot))
        return exits.NOTHING_LEASABLE
    print("Reserved slot %d. No request is granted it until %s --slot %d." % (options.slot, UNRESERVE_COMMAND, options.slot))
    return exits.OK


def lease_on(slot, leases):
    """`broker.lease_of`, or else a lease on any device that matches the slot, which an ambiguous
    slot has no one device to find."""
    found = broker.lease_of(slot, leases)
    if found is not None:
        return found
    return next((lease for lease in leases if any(device.device_id == lease["device_id"] for device in slot.matches)), None)


def unreserve(options):
    """Ends slot N's reservation; reads no spec and no listing, and reaps nothing."""
    with store.locked(cli.state_dir()) as locked_store:
        chosen = [one for one in locked_store.reservations if one["slot"] == options.slot]
        for one in chosen:
            locked_store.reservations.remove(one)
        if chosen:
            locked_store.save()
    if not chosen:
        print("Slot %d is not reserved; nothing was changed." % options.slot)
        return exits.OK
    print("Slot %d is no longer reserved." % options.slot)
    return exits.OK


def repair(options):
    """Names each part of the store this version cannot read; with --apply, copies the store byte
    for byte and saves it without them. Reads no spec and no listing, reaps nothing and touches no
    device. A store with a `schema` this version does not write, above its own or below it, is left
    alone, exit 5; a save that fails removes the copy this call made, exit 5."""
    with store.lock(cli.state_dir()):
        path = os.path.join(cli.state_dir(), store.STORE_NAME)
        data = files.read_bytes(path)
        if data is None:
            print("%s: there is no lease store at %s; nothing needs repair." % (REPAIR_COMMAND, path))
            return exits.OK
        found = store.examine(path, data)
        if found.is_newer:
            sys.stderr.write("%s: %s was written by a newer version of RoboLease; it is left as it was.\n"
                             % (REPAIR_COMMAND, path))
            return exits.UNREADABLE_STATE
        if found.other_schema is not None:
            sys.stderr.write("%s: %s has a schema this version does not read; it is left as it was.\n"
                             % (REPAIR_COMMAND, path))
            return exits.UNREADABLE_STATE
        if not found.set_aside:
            print("%s: %s needs no repair." % (REPAIR_COMMAND, path))
            return exits.OK
        if not options.apply:
            print("%s: %s cannot be used. With --apply, this would be set aside:" % (REPAIR_COMMAND, path))
            print_set_aside(found.set_aside)
            return exits.UNREADABLE_STATE
        copy = "%s.before-repair-%d" % (path, cli.now())
        try:
            files.create_bytes(copy, data)
        except files.Unreadable as error:
            sys.stderr.write("%s: cannot make the copy %s. The store is left as it was.\n" % (REPAIR_COMMAND, error))
            return exits.UNREADABLE_STATE
        try:
            store.Store(cli.state_dir(), found.leases, found.waiters, found.reservations, found.other_keys).save()
        except files.Unreadable as error:
            return save_failed(error, copy)
    print("%s: copied %s to %s, then saved it without:" % (REPAIR_COMMAND, path, copy))
    print_set_aside(found.set_aside)
    return exits.OK


def save_failed(error, copy):
    """Removes `copy`, which this call made, after the save `error` names failed; one line, exit 5."""
    try:
        os.remove(copy)
    except OSError:
        sys.stderr.write("%s: cannot save %s. The store is left as it was, and the copy %s is left behind.\n"
                         % (REPAIR_COMMAND, error, copy))
        return exits.UNREADABLE_STATE
    sys.stderr.write("%s: cannot save %s. The store is left as it was.\n" % (REPAIR_COMMAND, error))
    return exits.UNREADABLE_STATE


def print_set_aside(set_aside):
    """One line per part set aside, built from the list's name, its place, its slot and a fixed reason."""
    for aside in set_aside:
        if aside.list_name is None:
            where = "the whole file"
        elif aside.place is None:
            where = "%s, the whole list" % aside.list_name
        else:
            where = "%s, place %d%s" % (aside.list_name, aside.place,
                                         "" if aside.slot is None else ", slot %d" % aside.slot)
        print("  %s: %s" % (where, aside.reason))


def owner_text(owner):
    return owner if broker.OWNER_FORM.fullmatch(owner) else "an owner whose name is not shown"


def copy_skills(options):
    """Copies each skill this install holds to `<--to>/<name>/SKILL.md`. Every place is looked at
    before anything is written: a symbolic link, a non-folder, a non-file, or a file that differs
    without --replace refuses the whole copy, exit 5. A file with the same bytes is left as it is."""
    found = skills_source()
    if found is None:
        sys.stderr.write("%s skills: this install holds no skills, beside the package or at the checkout's root.\n"
                         % PROG)
        return exits.UNREADABLE_STATE
    source, names = found
    plans = [skill_plan(source, name, options.to) for name in names]
    refused = [(state, place) for state, place, _ in plans
               if state in (LINK, NOT_FOLDER, NOT_FILE) or (state == DIFFERS and not options.replace)]
    for state, place in refused:
        sys.stderr.write("%s skills: %s\n" % (PROG, SKILL_REFUSALS[state] % place))
    if refused:
        return exits.UNREADABLE_STATE
    for state, target, data in plans:
        if state == TO_WRITE:
            files.create_bytes(target, data)
            print("Wrote %s." % target)
        elif state == DIFFERS:
            files.replace_bytes(target, data)
            print("Wrote %s over the file that differed." % target)
        else:
            print("Left %s unchanged: it already holds this install's copy." % target)
    return exits.OK


def skills_source():
    """The skills folder and its skills' names, sorted: `robolease/skills` beside the package, else
    the `skills` beside the package's folder, as a checkout has; None when neither folder is there
    or the one found holds no skill."""
    package = os.path.dirname(os.path.abspath(__file__))
    for folder in (os.path.join(package, SKILLS_FOLDER), os.path.join(os.path.dirname(package), SKILLS_FOLDER)):
        if not os.path.isdir(folder):
            continue
        try:
            entries = os.listdir(folder)
        except OSError as error:
            raise files.Unreadable(folder, error.strerror or type(error).__name__) from None
        names = sorted(name for name in entries if os.path.isfile(os.path.join(folder, name, SKILL_FILE)))
        return (folder, names) if names else None
    return None


def skill_plan(source, name, to):
    """(state, path, bytes) for one skill: the path the state is about, which for a refused folder
    is the folder, and the install's bytes to write there."""
    data = files.read_bytes(os.path.join(source, name, SKILL_FILE))
    folder = os.path.join(to, name)
    target = os.path.join(folder, SKILL_FILE)
    if os.path.islink(folder):
        return LINK, folder, data
    if os.path.lexists(folder) and not os.path.isdir(folder):
        return NOT_FOLDER, folder, data
    if os.path.islink(target):
        return LINK, target, data
    if not os.path.lexists(target):
        return TO_WRITE, target, data
    if not os.path.isfile(target):
        return NOT_FILE, target, data
    return (SAME if files.read_bytes(target) == data else DIFFERS), target, data


if __name__ == "__main__":
    sys.exit(main())
