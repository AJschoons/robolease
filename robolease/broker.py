"""The broker: pool membership, selection, reaping, and the lease rules. It knows no platform
and no harness; a driver hands it devices, and the command hands it the store's leases and how
to tell whether an owner is gone."""
import collections
import os
import re

from robolease.files import is_integer

LEASE_SCHEMA = 1
TICKET_SCHEMA = 1
RESERVATION_SCHEMA = 1
REPORT_SCHEMA = 1
DEFAULT_TIME_LIMIT_SECONDS = 43200

HELD = "held"
RELEASING = "releasing"
FREE = "free"
LEASED = "leased"
MISSING = "missing"
AMBIGUOUS = "ambiguous"
RESERVED = "reserved"

PID_EVIDENCE = "pid"
TIME_LIMIT_EVIDENCE = "ttl"
LARGEST_PID = 2 ** 31 - 1  # pid_t is a signed 32-bit integer
LEASE_TEXTS = ("kind", "device_id", "name", "runtime", "owner", "cwd")
LEASE_INTEGERS = ("schema", "slot", "acquired_at", "renewed_at")
GRANT_IDENTITY = ("slot", "device_id", "owner", "acquired_at")

VANISHED = "vanished"
OWNER_GONE = "owner-gone"
EXPIRED = "expired"
RELEASE_ABANDONED = "release-abandoned"
RELEASE_ABANDONED_AFTER_SECONDS = 120
TICKET_KEPT_UNPOLLED_SECONDS = 30

OWNER_FORM = re.compile(r"[A-Za-z0-9._:-]{1,128}")
STARTED_FORM = re.compile(r"[A-Za-z0-9 :]{1,64}")  # what `ps -o lstart=` prints in the C locale
RUNTIME_FORM = re.compile(r"[A-Za-z0-9 ._-]{1,64}")
TICKET_FORM = re.compile(r"[A-Za-z0-9-]{1,64}")
NOTE_FORM = re.compile(r"[ -~]{1,80}")
UNSAFE_IN_FOLDER = re.compile(r"[^A-Za-z0-9._-]")
UNREADABLE_FOLDER = "?"

Slot = collections.namedtuple("Slot", "row matches is_ambiguous reservation")
Granted = collections.namedtuple("Granted", "lease")
Exhausted = collections.namedtuple("Exhausted", "runtime ahead")
Unmeetable = collections.namedtuple("Unmeetable", "runtime leasable")
DefaultRuntimeAbsent = collections.namedtuple("DefaultRuntimeAbsent", "runtime")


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


def with_reservations(slots, reservations):
    """`slots`, each carrying the stored reservation on its slot number, or None."""
    by_slot = {one["slot"]: one for one in reservations}
    return [slot._replace(reservation=by_slot.get(slot.row.slot)) for slot in slots]


def matches(row, device):
    """Whether `device` is `row`'s by name, model and runtime name, and by runtime identifier
    when the row names one."""
    return ((device.name, device.model, device.runtime) == (row.name, row.model, row.runtime)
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
    if not slot.matches:
        return MISSING
    if slot.is_ambiguous:
        return AMBIGUOUS
    lease = lease_of(slot, leases)
    if lease is None:
        return FREE
    return RELEASING if lease["state"] == RELEASING else LEASED


def folder_of(cwd):
    """What another caller may see of a lease's folder: its last component, made safe to print."""
    last = os.path.basename(cwd.rstrip("/"))
    return UNSAFE_IN_FOLDER.sub("?", last) or UNREADABLE_FOLDER


def time_limit(seconds):
    return {"type": TIME_LIMIT_EVIDENCE, "seconds": seconds}


def pid_evidence(pid, started):
    return {"type": PID_EVIDENCE, "pid": pid, "started": started}


def is_lease(value):
    """Whether a stored lease has the version-1 shape: every field present, with its type."""
    if not isinstance(value, dict) or not all(isinstance(value.get(field), str) for field in LEASE_TEXTS):
        return False
    if not all(is_integer(value.get(field)) for field in LEASE_INTEGERS):
        return False
    releasing_at = value.get("releasing_at", False)
    is_settled = (value.get("state") == HELD and releasing_at is None) or (
        value.get("state") in (HELD, RELEASING) and is_integer(releasing_at))
    return (value["schema"] == LEASE_SCHEMA and is_settled and is_owner(value["owner"])
            and is_evidence(value.get("evidence")))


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
    """Whether a stored ticket has the version-1 shape: every field present, with its type and form."""
    if not isinstance(value, dict) or not all(is_integer(value.get(field))
                                              for field in ("schema", "devices", "queued_at", "polled_at")):
        return False
    if not all(isinstance(value.get(field), str) for field in ("ticket", "owner", "runtime")):
        return False
    return (value["schema"] == TICKET_SCHEMA and TICKET_FORM.fullmatch(value["ticket"]) is not None
            and is_owner(value["owner"]) and is_runtime(value["runtime"]) and value["devices"] >= 1
            and value["queued_at"] >= 0 and value["polled_at"] >= 0)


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


def new_ticket(value, owner, devices, runtime, now):
    return {"schema": TICKET_SCHEMA, "ticket": value, "owner": owner, "devices": devices,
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


def reap(slots, leases, now, owner_is_gone, spared_owner, finishes_abandoned):
    """Drops from `leases` every lease for the first reason that applies, in the order vanished,
    owner gone, expired; a releasing lease only as vanished. `owner_is_gone(pid, started)` answers
    for pid evidence. The held lease of `spared_owner`, the caller, is dropped only as vanished:
    the caller is there to renew it.
    An abandoned release is never dropped here: when `finishes_abandoned` it is stamped releasing
    now and reported, for the caller to shut its device down and then remove it; otherwise it is
    left as it is. Never shuts a device down. Returns the `status --json` entries of the leases
    reaped, and the abandoned leases stamped."""
    reaped = []
    abandoned = []
    for lease in list(leases):
        reason = reason_to_reap(lease, slots, now, owner_is_gone, spared_owner)
        if reason == RELEASE_ABANDONED:
            if not finishes_abandoned:
                continue
            lease["releasing_at"] = now
            abandoned.append(lease)
        elif reason is not None:
            leases.remove(lease)
        if reason is not None:
            reaped.append({"slot": lease["slot"], "owner": lease["owner"], "reason": reason})
    return reaped, abandoned


def reason_to_reap(lease, slots, now, owner_is_gone, spared_owner):
    if pool_is_known(slots) and not any(device.device_id == lease["device_id"]
                                        for slot in slots for device in slot.matches):
        return VANISHED
    if lease["state"] == RELEASING:
        is_abandoned = now - lease["releasing_at"] > RELEASE_ABANDONED_AFTER_SECONDS
        return RELEASE_ABANDONED if is_abandoned else None
    if lease["owner"] == spared_owner:
        return None
    evidence = lease["evidence"]
    if evidence["type"] == PID_EVIDENCE:
        return OWNER_GONE if owner_is_gone(evidence["pid"], evidence["started"]) else None
    return EXPIRED if now - lease["renewed_at"] > evidence["seconds"] else None


def acquire(spec, slots, leases, owner, runtime, evidence, cwd, now, ahead):
    """Grants `owner` a slot, adding its lease to `leases`. `runtime` is None for a bare acquire.
    An owner holding several acts on its lowest-slot held lease whose runtime matches; that
    renewal is never refused by the queue. A holder asking for another runtime moves: its
    lowest-slot held lease is removed only once a new one is granted. A new slot is never one the
    tickets `ahead` speak for. Returns Granted, Exhausted, Unmeetable, or DefaultRuntimeAbsent."""
    wanted = spec.default_runtime if runtime is None else runtime
    held = held_leases(leases, owner, None)
    matching = [lease for lease in held if runtime is None or _carries(lease["runtime"], wanted)]
    if matching:
        matching[0].update(renewed_at=now, evidence=evidence, cwd=cwd)
        return Granted(matching[0])
    if runtime is None and not lists_default_runtime(spec, slots):
        return DefaultRuntimeAbsent(spec.default_runtime)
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


def grant(spec, slots, leases, owner, count, runtime, evidence, cwd, now, ahead):
    """Grants `owner` `count` new leases, all or none, adding them to `leases`; it never renews or
    reuses one `owner` already holds, and never takes a slot the tickets `ahead` speak for.
    Returns Granted with the leases in slot order, Exhausted, Unmeetable when the pool could never
    give `count`, or DefaultRuntimeAbsent."""
    wanted = spec.default_runtime if runtime is None else runtime
    if runtime is None and not lists_default_runtime(spec, slots):
        return DefaultRuntimeAbsent(spec.default_runtime)
    if count > len(leasable(slots, wanted)):
        return Unmeetable(wanted, len(leasable(slots, wanted)))
    candidates = free_in_choice_order(slots, leases, wanted, ahead)
    if len(candidates) < count:
        return Exhausted(wanted, blocking_count(slots, wanted, ahead))
    granted = sorted((new_lease(slot, owner, evidence, cwd, now) for slot in candidates[:count]),
                     key=lambda lease: lease["slot"])
    leases.extend(granted)
    return Granted(granted)


def lists_default_runtime(spec, slots):
    return any(device.runtime == spec.default_runtime for slot in slots for device in slot.matches)


def leasable(slots, wanted):
    """Slots with one device of their own whose runtime contains `wanted`, held or free."""
    return [slot for slot in slots if device_of(slot) is not None and _carries(slot.row.runtime, wanted)]


def free_in_choice_order(slots, leases, wanted, ahead):
    """Free slots whose runtime contains `wanted` and no ticket `ahead` wants, a booted device
    first, then the lowest slot."""
    candidates = [slot for slot in slots
                  if state_of(slot, leases) == FREE and _carries(slot.row.runtime, wanted)
                  and not any(_carries(slot.row.runtime, ticket["runtime"]) for ticket in ahead)]
    return sorted(candidates, key=lambda slot: (not device_of(slot).booted, slot.row.slot))


def blocking_count(slots, wanted, ahead):
    """How many tickets `ahead` want a slot that a request for `wanted` could have."""
    return sum(1 for ticket in ahead
               if any(_carries(slot.row.runtime, ticket["runtime"]) for slot in leasable(slots, wanted)))


def _carries(runtime, wanted):
    return wanted.lower() in runtime.lower()


def held_leases(leases, owner, slot):
    """`owner`'s held leases in slot order, only the one on `slot` when it is not None."""
    return sorted((lease for lease in leases
                   if lease["owner"] == owner and lease["state"] == HELD and slot in (None, lease["slot"])),
                  key=lambda lease: lease["slot"])


def inherit(leases, owner, evidence):
    """Rewrites to `owner` the `owner` of every held lease of another owner whose evidence is pid
    evidence for the same process as `evidence`, and nothing else of it; returns those leases.
    Time-limit `evidence` proves no process and inherits nothing."""
    if evidence["type"] != PID_EVIDENCE:
        return []
    inherited = [lease for lease in leases
                 if lease["state"] == HELD and lease["owner"] != owner and is_same_process(lease["evidence"], evidence)]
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
    return {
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


def report(slots, leases, source, reaped, waiters):
    """The `status --json` object."""
    return {"schema": REPORT_SCHEMA, "source": source,
            "slots": [slot_entry(slot, leases) for slot in slots], "reaped": reaped,
            "waiting": [{field: ticket[field] for field in ("owner", "devices", "runtime", "queued_at")}
                        for ticket in queue_order(waiters)]}


def slot_entry(slot, leases):
    state = state_of(slot, leases)
    device = device_of(slot)
    lease = lease_of(slot, leases) if state in (LEASED, RELEASING) else None
    return {
        "slot": slot.row.slot,
        "kind": slot.row.kind,
        "name": slot.row.name,
        "model": slot.row.model,
        "runtime": slot.row.runtime,
        "state": state,
        "device_id": None if device is None else device.device_id,
        "booted": None if device is None else device.booted,
        "owner": None if lease is None else lease["owner"],
        "folder": None if lease is None else folder_of(lease["cwd"]),
        "evidence": None if lease is None else lease["evidence"],
        "note": None if slot.reservation is None else slot.reservation["note"],
        "reserved_at": None if slot.reservation is None else slot.reservation["reserved_at"],
    }
