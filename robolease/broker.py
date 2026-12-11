"""The broker: pool membership, selection, reaping, and the lease rules. It knows no platform
and no harness; a driver hands it devices, and the command hands it the store's leases and how
to tell whether an owner is gone."""
import collections
import os
import re

from robolease.files import is_integer
from robolease.spec import KINDS

LEASE_SCHEMA = 1
TICKET_SCHEMA = 1
RESERVATION_SCHEMA = 1
REPORT_SCHEMA = 1
DEFAULT_TIME_LIMIT_SECONDS = 43200

HELD = "held"
RELEASING = "releasing"
STARTING = "starting"
FREE = "free"
LEASED = "leased"
MISSING = "missing"
AMBIGUOUS = "ambiguous"
RESERVED = "reserved"
UNAVAILABLE = "unavailable"

PID_EVIDENCE = "pid"
TIME_LIMIT_EVIDENCE = "ttl"
LARGEST_PID = 2 ** 31 - 1  # pid_t is a signed 32-bit integer
LEASE_TEXTS = ("kind", "device_id", "name", "owner", "cwd")
LEASE_INTEGERS = ("schema", "slot", "acquired_at", "renewed_at")
GRANT_IDENTITY = ("slot", "device_id", "owner", "acquired_at")

VANISHED = "vanished"
OWNER_GONE = "owner-gone"
EXPIRED = "expired"
RELEASE_ABANDONED = "release-abandoned"
RELEASE_ABANDONED_AFTER_SECONDS = 120
START_ABANDONED = "start-abandoned"
START_ABANDONED_AFTER_SECONDS = 300
TICKET_KEPT_UNPOLLED_SECONDS = 30

OWNER_FORM = re.compile(r"[A-Za-z0-9._:-]{1,128}")
STARTED_FORM = re.compile(r"[A-Za-z0-9 :]{1,64}")  # what `ps -o lstart=` prints in the C locale
RUNTIME_FORM = re.compile(r"[A-Za-z0-9 ._-]{1,64}")
TICKET_FORM = re.compile(r"[A-Za-z0-9-]{1,64}")
KIND_FORM = re.compile(r"[a-z][a-z0-9-]{0,31}")
NOTE_FORM = re.compile(r"[ -~]{1,80}")
UNSAFE_IN_FOLDER = re.compile(r"[^A-Za-z0-9._-]")
UNREADABLE_FOLDER = "?"

# `reason` is why a hardware slot's device is not usable, None when it is and for a simulator;
# `listed_id` is the UDID as the listing writes it for a listed hardware device, usable or not.
Slot = collections.namedtuple("Slot", "row matches is_ambiguous reservation reason listed_id", defaults=(None, None))
Granted = collections.namedtuple("Granted", "lease")
Exhausted = collections.namedtuple("Exhausted", "runtime ahead")
Unmeetable = collections.namedtuple("Unmeetable", "runtime leasable")
DefaultRuntimeAbsent = collections.namedtuple("DefaultRuntimeAbsent", "runtime")
Unavailable = collections.namedtuple("Unavailable", "slots")
StillStarting = collections.namedtuple("StillStarting", "slot")


def resolve(rows, devices):
    """One slot per spec row, with every available listed device that `matches` it. `devices` is
    None when there is no listing: every slot then matches nothing.
    A slot is ambiguous when more than one device matches it, or when its device matches
    another row too."""
    listed = [] if devices is None else [device for device in devices if device.available]
    matches_by_row = [[device for device in listed if matches(row, device)] for row in rows]
    rows_per_device = collections.Counter(device.device_id
                                          for found in matches_by_row for device in found)
    return [Slot(row, found,
                 len(found) > 1 or any(rows_per_device[device.device_id] > 1 for device in found), None)
            for row, found in zip(rows, matches_by_row)]


def resolve_hardware(rows, devices, unreachable, absent):
    """One slot per row that names its device by a hardware identifier, matching the usable device
    whose identifier is the row's: a UDID letter case aside, a serial exactly. `devices` is None
    when the listing could not be read: every slot then carries `unreachable`; a row no listed
    device carries has `absent`."""
    slots = []
    for row in rows:
        if devices is None:
            slots.append(Slot(row, [], False, None, unreachable))
            continue
        found = [device for device in devices if is_its_device(row, device)]
        if not found:
            slots.append(Slot(row, [], False, None, absent))
        elif found[0].available:
            slots.append(Slot(row, found[:1], False, None, None, found[0].device_id))
        else:
            slots.append(Slot(row, [], False, None, found[0].reason, found[0].device_id))
    return slots


def is_its_device(row, device):
    if row.udid is not None:
        return device.device_id.lower() == row.udid.lower()
    return device.device_id == row.serial


def is_hardware(row):
    """Whether the row names a physical device by its UDID or serial, which no listing creates or
    retires."""
    return row.udid is not None or row.serial is not None


def hardware_id(row):
    return row.udid if row.udid is not None else row.serial


def of_kind(slots, kind):
    return [slot for slot in slots if slot.row.kind == kind]


def with_reservations(slots, reservations):
    """`slots`, each carrying the stored reservation on its slot number, or None."""
    by_slot = {one["slot"]: one for one in reservations}
    return [slot._replace(reservation=by_slot.get(slot.row.slot)) for slot in slots]


def matches(row, device):
    """Whether `device` is `row`'s by kind, name, model and runtime name, and by runtime identifier
    when the row names one."""
    return ((device.kind, device.name, device.model, device.runtime) == (row.kind, row.name, row.model, row.runtime)
            and row.runtime_id in (None, device.runtime_id))


def pool_is_known(slots):
    return any(slot.matches for slot in slots)


def device_of(slot):
    """The slot's device when it has exactly one and shares it with no other row, else None."""
    return slot.matches[0] if slot.matches and not slot.is_ambiguous else None


def lease_of(slot, leases):
    """The lease on this slot's number, else the lease holding its device: a spec edited under a
    held lease can move that device to another row."""
    device = device_of(slot)
    for lease in leases:
        if lease["slot"] == slot.row.slot:
            return lease
    for lease in leases:
        if device is not None and lease["device_id"] == device.device_id:
            return lease
    return None


def state_of(slot, leases):
    if slot.reservation is not None:
        return RESERVED
    if is_hardware(slot.row):
        if lease_of(slot, leases) is not None:
            return LEASED
        return FREE if slot.matches else UNAVAILABLE
    if not slot.matches:
        return MISSING
    if slot.is_ambiguous:
        return AMBIGUOUS
    lease = lease_of(slot, leases)
    if lease is None:
        return FREE
    if is_unknown_kind(lease):
        return LEASED
    return {RELEASING: RELEASING, STARTING: STARTING}.get(lease["state"], LEASED)


def folder_of(cwd):
    """What another caller may see of a lease's folder: its last component, made safe to print."""
    last = os.path.basename(cwd.rstrip("/"))
    return UNSAFE_IN_FOLDER.sub("?", last) or UNREADABLE_FOLDER


def time_limit(seconds):
    return {"type": TIME_LIMIT_EVIDENCE, "seconds": seconds}


def pid_evidence(pid, started):
    return {"type": PID_EVIDENCE, "pid": pid, "started": started}


def is_lease(value):
    """Whether a stored lease has the version-1 shape: every field present, with its type. A lease
    of a device that is started for it may be starting, and the caller checks its own fields."""
    if not isinstance(value, dict) or not all(isinstance(value.get(field), str) for field in LEASE_TEXTS):
        return False
    if not all(is_integer(value.get(field)) for field in LEASE_INTEGERS):
        return False
    releasing_at = value.get("releasing_at", False)
    is_settled = (value.get("state") in (HELD, STARTING) and releasing_at is None) or (
        value.get("state") in (HELD, RELEASING) and is_integer(releasing_at))
    if value.get("state") == STARTING and not is_integer(value.get("starting_at")):
        return False
    return (value["schema"] == LEASE_SCHEMA and is_settled and is_owner(value["owner"])
            and is_evidence(value.get("evidence")))


def is_kind(value):
    return isinstance(value, str) and KIND_FORM.fullmatch(value) is not None


def is_unknown_kind(entry):
    """Whether a stored lease or ticket is of a kind in the kind form that this version does not
    know: it holds its place and is otherwise left as it is."""
    return entry.get("kind") not in KINDS and is_kind(entry.get("kind"))


def is_owner(text):
    return OWNER_FORM.fullmatch(text) is not None


def is_start_time(text):
    return STARTED_FORM.fullmatch(text) is not None


def is_evidence(value):
    if not isinstance(value, dict):
        return False
    if value.get("type") == PID_EVIDENCE:
        pid = value.get("pid")
        started = value.get("started")
        return is_integer(pid) and 1 <= pid <= LARGEST_PID and isinstance(started, str) and is_start_time(started)
    seconds = value.get("seconds")
    return value.get("type") == TIME_LIMIT_EVIDENCE and is_integer(seconds) and seconds >= 1


def is_runtime(text):
    return RUNTIME_FORM.fullmatch(text) is not None


def is_ticket(value):
    """Whether a stored ticket has the version-1 shape: every field present, with its type and form.
    A `kind`, when present, is text, and its runtime may then be null; a `slot`, when present, is a
    whole number of 1 or more. The caller checks them against the kinds it knows."""
    if not isinstance(value, dict) or not all(is_integer(value.get(field))
                                              for field in ("schema", "devices", "queued_at", "polled_at")):
        return False
    if not all(isinstance(value.get(field), str) for field in ("ticket", "owner")):
        return False
    runtime = value.get("runtime", False)
    has_kind = "kind" in value
    if has_kind and not isinstance(value["kind"], str):
        return False
    if "slot" in value and not (is_integer(value["slot"]) and value["slot"] >= 1):
        return False
    is_runtime_valid = (isinstance(runtime, str) and is_runtime(runtime)) or (has_kind and runtime is None)
    return (value["schema"] == TICKET_SCHEMA and TICKET_FORM.fullmatch(value["ticket"]) is not None
            and is_owner(value["owner"]) and is_runtime_valid and value["devices"] >= 1
            and value["queued_at"] >= 0 and value["polled_at"] >= 0)


def ticket_kind(ticket, default_kind):
    """The kind a ticket waits for: `default_kind` when the ticket stores none."""
    return ticket.get("kind", default_kind)


def is_reservation(value):
    """Whether a stored reservation has the version-1 shape: every field present, with its type and form."""
    if not isinstance(value, dict) or not all(is_integer(value.get(field)) for field in ("schema", "slot", "reserved_at")):
        return False
    note = value.get("note", False)
    return (value["schema"] == RESERVATION_SCHEMA and value["slot"] >= 1 and value["reserved_at"] >= 0
            and (note is None or (isinstance(note, str) and is_note(note))))


def is_note(text):
    return NOTE_FORM.fullmatch(text) is not None


def new_reservation(slot, note, now):
    return {"schema": RESERVATION_SCHEMA, "slot": slot, "note": note, "reserved_at": now}


def new_ticket(value, owner, devices, kind, runtime, now):
    return {"schema": TICKET_SCHEMA, "ticket": value, "owner": owner, "devices": devices, "kind": kind,
            "runtime": runtime, "queued_at": now, "polled_at": now}


def queue_order(waiters):
    return sorted(waiters, key=lambda ticket: (ticket["queued_at"], ticket["ticket"]))


def drop_unpolled(waiters, now):
    """Drops from `waiters` every ticket not polled for more than
    `TICKET_KEPT_UNPOLLED_SECONDS`; whether any went."""
    unpolled = [ticket for ticket in waiters if now - ticket["polled_at"] > TICKET_KEPT_UNPOLLED_SECONDS]
    for ticket in unpolled:
        waiters.remove(ticket)
    return bool(unpolled)


def ahead_of(waiters, value):
    """The tickets ahead of the one whose `ticket` is `value`: every ticket, for a request with none."""
    queue = queue_order(waiters)
    values = [ticket["ticket"] for ticket in queue]
    return queue[:values.index(value)] if value in values else queue


def reap(slots, leases, now, is_gone, spared_owner, finishes_abandoned, start_abandoned_after):
    """Drops from `leases` every lease for the first reason that applies, in the order vanished,
    owner gone, expired; a releasing lease only as vanished, a starting one only as vanished or
    abandoned. `is_gone(pid, started)` answers for pid evidence and for a lease's emulator. The
    held lease of `spared_owner`, the caller, is dropped only as vanished: the caller is there to
    renew it.
    An abandoned release, a reaped lease whose emulator is not provably gone, and an abandoned start
    that recorded no emulator are never dropped here: when `finishes_abandoned` it is stamped releasing now and reported, for the caller to
    stop its device and then remove it; otherwise it is left as it is and not reported. Never
    shuts a device down. Returns the `status --json` entries of the leases reaped, and the leases
    stamped."""
    reaped = []
    abandoned = []
    for lease in list(leases):
        reason = reason_to_reap(lease, slots, now, is_gone, spared_owner, start_abandoned_after)
        if reason is None:
            continue
        if reason == RELEASE_ABANDONED or (lease["state"] != RELEASING and may_be_running(lease, is_gone)) or (
                reason == START_ABANDONED and lease["emulator"] is None):
            if not finishes_abandoned:
                continue
            lease.update(state=RELEASING, releasing_at=now)
            abandoned.append(lease)
        else:
            leases.remove(lease)
        reaped.append({"slot": lease["slot"], "owner": lease["owner"], "reason": reason})
    return reaped, abandoned


def may_be_running(lease, is_gone):
    """Whether the lease records an emulator of its own that is not provably gone."""
    emulator = lease.get("emulator")
    return emulator is not None and not is_gone(emulator["pid"], emulator["started"])


def reason_to_reap(lease, slots, now, owner_is_gone, spared_owner, start_abandoned_after):
    """Why `lease` is reaped, or None. Only a listing of the lease's own kind shows it vanished; a
    hardware lease never vanishes, its device going being its holder's to see; and a releasing lease
    whose emulator may be running is never vanished: its release, or the one that finishes it once
    abandoned, stops that emulator. A lease of a kind this version does not know is never reaped."""
    if is_unknown_kind(lease):
        return None
    own_kind = of_kind(slots, lease["kind"])
    is_releasing_a_process = lease["state"] == RELEASING and may_be_running(lease, owner_is_gone)
    is_hardware_kind = any(is_hardware(slot.row) for slot in own_kind)
    if not is_hardware_kind and pool_is_known(own_kind) and not is_releasing_a_process and not any(
            device.device_id == lease["device_id"] for slot in own_kind for device in slot.matches):
        return VANISHED
    if lease["state"] == RELEASING:
        is_abandoned = now - lease["releasing_at"] > RELEASE_ABANDONED_AFTER_SECONDS
        return RELEASE_ABANDONED if is_abandoned else None
    if lease["state"] == STARTING:
        is_abandoned = now - lease["starting_at"] > start_abandoned_after
        return START_ABANDONED if is_abandoned else None
    if lease["owner"] == spared_owner:
        return None
    evidence = lease["evidence"]
    if evidence["type"] == PID_EVIDENCE:
        return OWNER_GONE if owner_is_gone(evidence["pid"], evidence["started"]) else None
    return EXPIRED if now - lease["renewed_at"] > evidence["seconds"] else None


def acquire(kind, default_runtime, slots, leases, owner, runtime, evidence, cwd, now, ahead):
    """Grants `owner` an ordinary slot of `kind` from `slots`, which are that kind's, adding its
    lease to `leases`. `runtime` is None for a bare acquire, and `default_runtime` None for a kind
    that has no runtimes. An owner holding several ordinary slots of the kind acts on its lowest-slot
    held lease whose runtime matches; that renewal is never refused by the queue. A holder asking for
    another runtime moves: its lowest-slot held lease on an ordinary slot of the kind is removed only
    once a new one is granted. A lease on an on-request slot is neither renewed, moved nor counted.
    Whether the default runtime is listed reads every slot. A new slot is never one the tickets
    `ahead` hold back, nor given to an owner whose lease of the kind on an ordinary slot is still
    starting. Returns Granted, StillStarting, Exhausted, Unmeetable, or DefaultRuntimeAbsent."""
    wanted = default_runtime if runtime is None else runtime
    on_request = {slot.row.slot for slot in slots if slot.row.on_request}
    held = [lease for lease in held_leases(leases, owner, None) if lease["kind"] == kind and lease["slot"] not in on_request]
    matching = [lease for lease in held if runtime is None or _carries(lease["runtime"], wanted)]
    if matching:
        matching[0].update(renewed_at=now, evidence=evidence, cwd=cwd)
        return Granted(matching[0])
    starting = [lease for lease in leases if lease["owner"] == owner and lease["kind"] == kind
                and lease["state"] == STARTING and lease["slot"] not in on_request]
    if starting:
        return StillStarting(starting[0]["slot"])
    if wanted is not None and runtime is None and not lists_default_runtime(default_runtime, slots):
        return DefaultRuntimeAbsent(default_runtime)
    slots = ordinary(slots)
    if not leasable(slots, wanted):
        return Unmeetable(wanted, 0)
    candidates = free_in_choice_order(slots, leases, wanted, ahead)
    if not candidates:
        return Exhausted(wanted, blocking_count(slots, wanted, ahead))
    lease = new_lease(candidates[0], owner, evidence, cwd, now)
    if held:
        leases.remove(held[0])
    leases.append(lease)
    return Granted(lease)


def grant(default_runtime, slots, leases, owner, count, runtime, evidence, cwd, now, ahead):
    """Grants `owner` `count` new leases on ordinary slots, all or none, adding them to `leases`; it
    never renews or reuses one `owner` already holds, and never takes a slot the tickets `ahead`
    hold back. `default_runtime` is None for a kind that has no runtimes. Returns Granted with the
    leases in slot order, Exhausted, Unmeetable when the ordinary slots could never give `count`, or
    DefaultRuntimeAbsent, which reads every slot."""
    wanted = default_runtime if runtime is None else runtime
    if wanted is not None and runtime is None and not lists_default_runtime(default_runtime, slots):
        return DefaultRuntimeAbsent(default_runtime)
    slots = ordinary(slots)
    if count > len(leasable(slots, wanted)):
        return Unmeetable(wanted, len(leasable(slots, wanted)))
    candidates = free_in_choice_order(slots, leases, wanted, ahead)
    if len(candidates) < count:
        return Exhausted(wanted, blocking_count(slots, wanted, ahead))
    granted = sorted((new_lease(slot, owner, evidence, cwd, now) for slot in candidates[:count]),
                     key=lambda lease: lease["slot"])
    leases.extend(granted)
    return Granted(granted)


def ordinary(slots):
    """The slots a request with no `--slot` may be granted: those not on request."""
    return [slot for slot in slots if not slot.row.on_request]


def lists_default_runtime(default_runtime, slots):
    return any(device.runtime == default_runtime for slot in slots for device in slot.matches)


def leasable(slots, wanted):
    """Slots with one device of their own whose runtime contains `wanted`, held or free."""
    return [slot for slot in slots if device_of(slot) is not None and _carries(slot.row.runtime, wanted)]


def free_in_choice_order(slots, leases, wanted, ahead):
    """Free slots whose runtime contains `wanted` and no ticket `ahead` holds back, a booted device
    first, then the lowest slot."""
    candidates = [slot for slot in slots
                  if state_of(slot, leases) == FREE and _carries(slot.row.runtime, wanted)
                  and not any(holds_back(ticket, slot) for ticket in ahead)]
    return sorted(candidates, key=lambda slot: (not device_of(slot).booted, slot.row.slot))


def acquire_without_runtime(slots, leases, owner, slot_number, evidence, cwd, now, ahead):
    """Grants `owner` slot `slot_number` from `slots`, which are its kind's, or, when it is None, the
    lowest free hardware slot. An owner holding the slot asked for, or for a kind request any of the
    kind, renews its lowest such lease, usable or not; otherwise the new lease is added beside any
    the owner holds. An owner whose lease of a known kind on the slot asked for is still starting is
    not granted it again. A new slot is never one a ticket `ahead` holds back. Returns Granted, StillStarting,
    Exhausted when a device the request could have is held, reserved or held back, else Unavailable."""
    renewable = renewable_leases(slots, leases, owner, slot_number)
    if renewable:
        renewable[0].update(renewed_at=now, evidence=evidence, cwd=cwd)
        return Granted(renewable[0])
    if slot_number is not None and any(lease["owner"] == owner and lease["slot"] == slot_number
                                       and lease["state"] == STARTING and not is_unknown_kind(lease)
                                       for lease in leases):
        return StillStarting(slot_number)
    outcome = grant_without_runtime(slots, leases, owner, 1, slot_number, evidence, cwd, now, ahead)
    if isinstance(outcome, Granted):
        return Granted(outcome.lease[0])
    return outcome


def renewable_leases(slots, leases, owner, slot_number):
    """`owner`'s held leases of the kind of `slots` that a slot or hardware request renews, lowest
    slot first: the one on `slot_number`, or any when it is None."""
    kinds = {slot.row.kind for slot in slots}
    return [lease for lease in held_leases(leases, owner, None)
            if lease["kind"] in kinds and slot_number in (None, lease["slot"])]


def grant_without_runtime(slots, leases, owner, count, slot_number, evidence, cwd, now, ahead):
    """Grants `owner` `count` new leases from `slots`, the kind's, all or none: slot `slot_number`
    alone when it is not None, else hardware slots. Never takes a slot a ticket `ahead` holds back.
    Returns Granted with the leases in slot order, Exhausted when enough slots with a usable device
    of their own exist but too few are free, else Unavailable naming the slots asked for."""
    wanted = wanted_without_runtime(slots, slot_number)
    free = [slot for slot in wanted if state_of(slot, leases) == FREE
            and not any(holds_back(ticket, slot) for ticket in ahead)]
    if len(free) >= count:
        granted = [new_lease(slot, owner, evidence, cwd, now) for slot in free[:count]]
        leases.extend(granted)
        return Granted(granted)
    if sum(1 for slot in wanted if device_of(slot) is not None) >= count:
        return Exhausted(None, sum(1 for ticket in ahead if any(holds_back(ticket, slot) for slot in wanted)))
    return Unavailable([slot.row.slot for slot in wanted])


def wanted_without_runtime(slots, slot_number):
    return slots if slot_number is None else [slot for slot in slots if slot.row.slot == slot_number]


def holds_back(ticket, slot):
    """Whether a ticket of `slot`'s kind speaks for it: a slot ticket for its own slot alone; else
    a hardware ticket for every slot of the kind, and a simulator ticket for each ordinary slot
    whose runtime carries the ticket's."""
    if ticket.get("slot") is not None:
        return ticket["slot"] == slot.row.slot
    if is_hardware(slot.row):
        return True
    return not slot.row.on_request and _carries(slot.row.runtime, ticket["runtime"])


def wake_candidates(slots, leases, slot_number, sleeping_reason):
    """The slots a hardware request could be granted, neither leased nor reserved, whose device is
    listed but not usable for `sleeping_reason` alone, in slot order."""
    return [slot for slot in wanted_without_runtime(slots, slot_number)
            if state_of(slot, leases) == UNAVAILABLE and slot.listed_id is not None and slot.reason == sleeping_reason]


def blocking_count(slots, wanted, ahead):
    """How many tickets `ahead` hold back a slot that a request for `wanted` could have."""
    return sum(1 for ticket in ahead if any(holds_back(ticket, slot) for slot in leasable(slots, wanted)))


def _carries(runtime, wanted):
    """Whether `runtime` contains `wanted`; any runtime does when nothing is wanted."""
    return wanted is None or wanted.lower() in runtime.lower()


def held_leases(leases, owner, slot):
    """`owner`'s held leases in slot order, only the one on `slot` when it is not None."""
    return sorted((lease for lease in leases
                   if lease["owner"] == owner and lease["state"] == HELD and slot in (None, lease["slot"])),
                  key=lambda lease: lease["slot"])


def unknown_kind_leases(leases, owner, slot):
    """`owner`'s leases of a kind this version does not know, whatever their state, in slot order,
    only the one on `slot` when it is not None."""
    return sorted((lease for lease in leases
                   if lease["owner"] == owner and is_unknown_kind(lease) and slot in (None, lease["slot"])),
                  key=lambda lease: lease["slot"])


def inherit(leases, owner, evidence):
    """Rewrites to `owner` the `owner` of every held lease of another owner whose evidence is pid
    evidence for the same process as `evidence`, and nothing else of it; returns those leases.
    Time-limit `evidence` proves no process and inherits nothing, and a lease of a kind this version
    does not know is never inherited."""
    if evidence["type"] != PID_EVIDENCE:
        return []
    inherited = [lease for lease in leases
                 if lease["state"] == HELD and lease["owner"] != owner and not is_unknown_kind(lease)
                 and is_same_process(lease["evidence"], evidence)]
    for lease in inherited:
        lease["owner"] = owner
    return inherited


def is_same_process(evidence, other):
    """Whether two pid evidences name one pid with one start time."""
    return (evidence["type"] == PID_EVIDENCE and other["type"] == PID_EVIDENCE
            and (evidence["pid"], evidence["started"]) == (other["pid"], other["started"]))


def is_same_grant(lease, other):
    """Whether two copies of a lease record the same grant, whatever renewal or release changed."""
    return all(lease[field] == other[field] for field in GRANT_IDENTITY)


def new_lease(slot, owner, evidence, cwd, now):
    """A held lease; for a row with a console port, a starting one that records the port's serial
    and the row's adb server, its emulator not yet started; for a row with a serial, a held one that
    records the serial and the default adb server."""
    lease = {
        "schema": LEASE_SCHEMA,
        "slot": slot.row.slot,
        "kind": slot.row.kind,
        "device_id": device_of(slot).device_id,
        "name": slot.row.name,
        "runtime": slot.row.runtime,
        "owner": owner,
        "evidence": evidence,
        "cwd": cwd,
        "acquired_at": now,
        "renewed_at": now,
        "state": HELD,
        "releasing_at": None,
    }
    if slot.row.console_port is not None:
        lease.update(state=STARTING, starting_at=now, serial="emulator-%d" % slot.row.console_port,
                     adb_server_port=slot.row.adb_server_port, emulator=None)
    if slot.row.serial is not None:
        lease.update(serial=slot.row.serial, adb_server_port=slot.row.adb_server_port)
    return lease


def report(slots, leases, source, reaped, waiters, is_gone, default_kind):
    """The `status --json` object. `is_gone(pid, started)` answers for a lease's emulator, and a
    ticket stored with no kind waits for `default_kind`."""
    return {"schema": REPORT_SCHEMA, "source": source,
            "slots": [slot_entry(slot, leases, is_gone) for slot in slots], "reaped": reaped,
            "waiting": [waiting_entry(ticket, default_kind) for ticket in queue_order(waiters)]}


def waiting_entry(ticket, default_kind):
    entry = {field: ticket[field] for field in ("owner", "devices", "runtime", "queued_at")}
    entry.update(kind=ticket_kind(ticket, default_kind), slot=ticket.get("slot"))
    return entry


def slot_entry(slot, leases, is_gone):
    """A slot's `status --json` entry. A lease of a kind this version does not know shows its owner,
    folder and evidence and its kind as `lease_kind`; nothing else of it is read."""
    state = state_of(slot, leases)
    lease = lease_of(slot, leases) if state in (LEASED, RELEASING, STARTING) else None
    known = None if lease is None or is_unknown_kind(lease) else lease
    if is_hardware(slot.row):
        entry = hardware_entry(slot, state, lease, known)
    else:
        entry = listed_entry(slot, state, lease, known, is_gone)
    if lease is not None and known is None:
        entry["lease_kind"] = lease["kind"]
    return entry


def listed_entry(slot, state, lease, known, is_gone):
    """A simulator or emulator slot's entry; `known` is `lease` when it is of a kind this version
    knows, else None."""
    device = device_of(slot)
    reaches = known is not None and known["state"] in (HELD, RELEASING) and "serial" in known
    booted = None if device is None else device.booted
    if device is not None and slot.row.console_port is not None:
        emulator = None if known is None or known["state"] != HELD else known["emulator"]
        booted = emulator is not None and not is_gone(emulator["pid"], emulator["started"])
    entry = {
        "slot": slot.row.slot,
        "kind": slot.row.kind,
        "name": slot.row.name,
        "model": slot.row.model,
        "runtime": slot.row.runtime,
        "state": state,
        "device_id": None if device is None else device.device_id,
        "booted": booted,
        "owner": None if lease is None else lease["owner"],
        "folder": None if lease is None else folder_of(lease["cwd"]),
        "evidence": None if lease is None else lease["evidence"],
        "note": None if slot.reservation is None else slot.reservation["note"],
        "reserved_at": None if slot.reservation is None else slot.reservation["reserved_at"],
        "serial": known["serial"] if reaches else None,
        "adb_server_port": known["adb_server_port"] if reaches else None,
    }
    if slot.row.on_request:
        entry["on_request"] = True
    return entry


def hardware_entry(slot, state, lease, known):
    """A hardware slot's `status --json` entry: the simulator's keys, those it has no value for
    null, and `reason`; `serial` and `adb_server_port` while a lease of a kind this version knows
    (`known`) records them."""
    return {
        "slot": slot.row.slot,
        "kind": slot.row.kind,
        "name": slot.row.name,
        "model": None,
        "runtime": None,
        "state": state,
        "reason": None if slot.matches else slot.reason,
        "device_id": hardware_id(slot.row) if slot.listed_id is None else slot.listed_id,
        "booted": None,
        "owner": None if lease is None else lease["owner"],
        "folder": None if lease is None else folder_of(lease["cwd"]),
        "evidence": None if lease is None else lease["evidence"],
        "note": None if slot.reservation is None else slot.reservation["note"],
        "reserved_at": None if slot.reservation is None else slot.reservation["reserved_at"],
        "serial": None if known is None else known.get("serial"),
        "adb_server_port": None if known is None else known.get("adb_server_port"),
    }
