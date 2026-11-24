"""The broker: pool membership, selection, reaping, and the lease rules. It knows no platform
and no harness; a driver hands it devices, and the command hands it the store's leases and how
to tell whether an owner is gone."""
import collections
import os
import re

from robolease.files import is_integer

LEASE_SCHEMA = 1
REPORT_SCHEMA = 1
DEFAULT_TIME_LIMIT_SECONDS = 43200

HELD = "held"
RELEASING = "releasing"
FREE = "free"
LEASED = "leased"
MISSING = "missing"
AMBIGUOUS = "ambiguous"

PID_EVIDENCE = "pid"
TIME_LIMIT_EVIDENCE = "ttl"
LARGEST_PID = 2 ** 31 - 1  # pid_t is a signed 32-bit integer
LEASE_TEXTS = ("kind", "device_id", "name", "runtime", "owner", "cwd")
LEASE_INTEGERS = ("schema", "slot", "acquired_at", "renewed_at")

VANISHED = "vanished"
OWNER_GONE = "owner-gone"
EXPIRED = "expired"
RELEASE_ABANDONED = "release-abandoned"
RELEASE_ABANDONED_AFTER_SECONDS = 120

OWNER_FORM = re.compile(r"[A-Za-z0-9._:-]{1,128}")
STARTED_FORM = re.compile(r"[A-Za-z0-9 :]{1,64}")  # what `ps -o lstart=` prints in the C locale
UNSAFE_IN_FOLDER = re.compile(r"[^A-Za-z0-9._-]")
UNREADABLE_FOLDER = "?"

Slot = collections.namedtuple("Slot", "row matches is_ambiguous")
Granted = collections.namedtuple("Granted", "lease")
Exhausted = collections.namedtuple("Exhausted", "runtime")
DefaultRuntimeAbsent = collections.namedtuple("DefaultRuntimeAbsent", "runtime")


def resolve(rows, devices):
    """One slot per spec row, with every available listed device that matches it by name, model
    and runtime. `devices` is None when there is no listing: every slot then matches nothing.
    A slot is ambiguous when more than one device matches it, or when its device matches
    another row too."""
    listed = [] if devices is None else [device for device in devices if device.available]
    matches_by_row = [[device for device in listed
                       if (device.name, device.model, device.runtime) == (row.name, row.model, row.runtime)]
                      for row in rows]
    rows_per_device = collections.Counter(device.device_id
                                          for matches in matches_by_row for device in matches)
    return [Slot(row, matches,
                 len(matches) > 1 or any(rows_per_device[device.device_id] > 1 for device in matches))
            for row, matches in zip(rows, matches_by_row)]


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


def reap(slots, leases, now, owner_is_gone, spared_owner):
    """Drops from `leases` every lease for the first reason that applies, in the order vanished,
    owner gone, expired; a releasing lease only as vanished or abandoned. `owner_is_gone(pid,
    started)` answers for pid evidence. The held lease
    of `spared_owner`, the caller, is dropped only as vanished: the caller is there to renew it.
    Never shuts a device down. Returns the `status --json` entries of the drops."""
    reaped = []
    for lease in list(leases):
        reason = reason_to_reap(lease, slots, now, owner_is_gone, spared_owner)
        if reason is not None:
            leases.remove(lease)
            reaped.append({"slot": lease["slot"], "owner": lease["owner"], "reason": reason})
    return reaped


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


def acquire(spec, slots, leases, owner, runtime, evidence, cwd, now):
    """Grants `owner` a slot, adding its lease to `leases`. `runtime` is None for a bare acquire.
    A holder asking for another runtime moves: its old lease is removed only once a new one is
    granted. Returns Granted, Exhausted, or DefaultRuntimeAbsent."""
    wanted = spec.default_runtime if runtime is None else runtime
    held = held_lease(leases, owner, None)
    if held is not None and (runtime is None or wanted.lower() in held["runtime"].lower()):
        held.update(renewed_at=now, evidence=evidence, cwd=cwd)
        return Granted(held)
    if runtime is None and not any(device.runtime == spec.default_runtime
                                   for slot in slots for device in slot.matches):
        return DefaultRuntimeAbsent(spec.default_runtime)
    candidates = [slot for slot in slots
                  if state_of(slot, leases) == FREE and wanted.lower() in slot.row.runtime.lower()]
    if not candidates:
        return Exhausted(wanted)
    chosen = min(candidates, key=lambda slot: (not device_of(slot).booted, slot.row.slot))
    lease = new_lease(chosen, owner, evidence, cwd, now)
    if held is not None:
        leases.remove(held)
    leases.append(lease)
    return Granted(lease)


def held_lease(leases, owner, slot):
    """`owner`'s held lease, on `slot` when it is not None."""
    for lease in leases:
        if lease["owner"] == owner and lease["state"] == HELD and slot in (None, lease["slot"]):
            return lease
    return None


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


def report(slots, leases, source, reaped):
    """The `status --json` object."""
    return {"schema": REPORT_SCHEMA, "source": source,
            "slots": [slot_entry(slot, leases) for slot in slots], "reaped": reaped}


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
    }
