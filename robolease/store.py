"""The lease store: `leases.json` in the state directory, read and replaced under an exclusive
lock on `leases.lock` held from the read to the replace."""
import contextlib
import fcntl
import os

from robolease import broker, files, spec
from robolease.drivers import android_device, android_emulator, ios_device, ios_simulator

SCHEMA = 1
STORE_NAME = "leases.json"
LOCK_NAME = "leases.lock"


KEYS = ("schema", "leases", "waiters", "reservations")


class Store:
    def __init__(self, state_dir, leases, waiters, reservations, other_keys):
        """`other_keys` holds the top-level keys this version does not know, written back as read."""
        self.state_dir = state_dir
        self.leases = leases
        self.waiters = waiters
        self.reservations = reservations
        self.other_keys = other_keys

    @property
    def path(self):
        return os.path.join(self.state_dir, STORE_NAME)

    def save(self):
        document = {"schema": SCHEMA, "leases": self.leases, "waiters": self.waiters,
                    "reservations": self.reservations}
        document.update(self.other_keys)
        files.replace_whole(self.path, document)


class Broken(files.Unreadable):
    """A store whose own read failed only for what `robolease-admin repair --apply` sets aside."""


class Aside:
    """One part of the store `repair --apply` sets aside: an entry, a whole list (`place` None), or
    the whole file (`list_name` None). `slot` is None unless it is a whole number of 1 or more, and
    `reason` is fixed text, so a line built from these holds no stored text."""

    def __init__(self, list_name, place, slot, reason, problem, is_repeat):
        self.list_name = list_name
        self.place = place
        self.slot = slot
        self.reason = reason
        self.problem = problem
        self.is_repeat = is_repeat


class Examined:
    """What a read of the store found: the sound entries, kept in their order, what fails, and the
    problem of a store or entry whose `schema` is an integer this version does not write, with
    whether any such `schema` is above the one it writes. The entry lists are filled only when the
    file is a JSON object whose own `schema` is this version's."""

    def __init__(self):
        self.leases = []
        self.waiters = []
        self.reservations = []
        self.other_keys = {}
        self.set_aside = []
        self.other_schema = None
        self.other_schema_list = None
        self.is_newer = False


# Each list: its entries' schema, and the problem `_read` names for an entry of it that fails.
LISTS = (
    ("leases", broker.LEASE_SCHEMA, "holds a lease that is not the version %d shape" % broker.LEASE_SCHEMA),
    ("waiters", broker.TICKET_SCHEMA, "holds a queue that is not the version %d shape" % broker.TICKET_SCHEMA),
    ("reservations", broker.RESERVATION_SCHEMA,
     "holds a reservation that is not the version %d shape" % broker.RESERVATION_SCHEMA),
)
NOT_A_STORE = "not a version %d lease store" % SCHEMA
UNREADABLE_SHAPE = "it is not in a shape this version reads"


@contextlib.contextmanager
def lock(state_dir):
    """The store's lock, held until the block ends. Creates the directory and the lock file."""
    try:
        os.makedirs(state_dir, exist_ok=True)
        lock_file = open(os.path.join(state_dir, LOCK_NAME), "a")
    except OSError as error:
        raise files.Unreadable(state_dir, error.strerror or type(error).__name__) from None
    with lock_file as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(held.fileno(), fcntl.LOCK_UN)


@contextlib.contextmanager
def locked(state_dir):
    """The store, with the lock held until the block ends. Creates the directory and the lock.
    A store that is not the version-1 shape raises `files.Unreadable` before the block runs."""
    with lock(state_dir):
        yield Store(state_dir, *_read(os.path.join(state_dir, STORE_NAME)))


def _read(path):
    """The store's leases, tickets and reservations, and its other top-level keys; a missing
    `waiters` or `reservations` key is an empty list. A store that `repair --apply` would change
    raises `Broken`; one with a `schema` this version does not write, above or below its own,
    raises `files.Unreadable`."""
    data = files.read_bytes(path)
    if data is None:
        return [], [], [], {}
    found = examine(path, data)
    problems = [(_problem_rank(aside.list_name, aside.is_repeat), aside.problem) for aside in found.set_aside]
    if found.other_schema is not None:
        problems.append((_problem_rank(found.other_schema_list, False), found.other_schema))
    if not problems:
        return found.leases, found.waiters, found.reservations, found.other_keys
    problem = min(problems, key=lambda ranked: ranked[0])[1]
    raise (Broken if found.other_schema is None else files.Unreadable)(path, problem)


def examine(path, data):
    """Reads the store's bytes `data`, read from `path`, entry by entry."""
    found = Examined()
    try:
        document = files.parse_object(path, data)
    except files.Unreadable as error:
        found.set_aside.append(Aside(None, None, None, "it is not a JSON object this version can read",
                                     error.problem, is_repeat=False))
        return found
    if not files.is_integer(document.get("schema")):
        found.set_aside.append(Aside(None, None, None, "it has no schema this version can read", NOT_A_STORE,
                                     is_repeat=False))
        return found
    if document["schema"] != SCHEMA:
        found.other_schema = NOT_A_STORE
        found.is_newer = document["schema"] > SCHEMA
        return found
    lists = {}
    for name, schema, problem in LISTS:
        entries = document.get(name, None if name == "leases" else [])
        if not isinstance(entries, list):
            found.set_aside.append(Aside(name, None, None, "it is not a list",
                                         NOT_A_STORE if name == "leases" else problem, is_repeat=False))
            entries = []
        others = [entry["schema"] for entry in entries if isinstance(entry, dict)
                  and files.is_integer(entry.get("schema")) and entry["schema"] != schema]
        if others and found.other_schema is None:
            found.other_schema = problem
            found.other_schema_list = name
        found.is_newer = found.is_newer or any(other > schema for other in others)
        lists[name] = entries
    found.leases = _sound_leases(found, lists["leases"])
    found.waiters = _sound_tickets(found, lists["waiters"])
    found.reservations = _sound_reservations(found, lists["reservations"])
    found.other_keys = {key: value for key, value in document.items() if key not in KEYS}
    return found


def _sound_leases(found, entries):
    """The leases that pass, less every lease on a slot another passing lease is on."""
    passing = _passing(found, "leases", entries, lambda lease: broker.is_lease(lease) and _fits_its_kind(lease))
    repeated = _repeated(lease["slot"] for _, lease in passing)
    for place, lease in passing:
        if lease["slot"] in repeated:
            found.set_aside.append(Aside("leases", place, _slot_of(lease), "another lease is on its slot",
                                         "holds more than one lease on a slot", is_repeat=True))
    found.set_aside.sort(key=_aside_order)
    return [lease for _, lease in passing if lease["slot"] not in repeated]


def _sound_tickets(found, entries):
    """The tickets that pass, less every ticket whose value another passing ticket has."""
    passing = _passing(found, "waiters", entries,
                       lambda ticket: broker.is_ticket(ticket) and _ticket_fits_its_kind(ticket))
    repeated = _repeated(ticket["ticket"] for _, ticket in passing)
    for place, ticket in passing:
        if ticket["ticket"] in repeated:
            found.set_aside.append(Aside("waiters", place, _slot_of(ticket), "another ticket has its value",
                                         "holds more than one ticket with one value", is_repeat=True))
    found.set_aside.sort(key=_aside_order)
    return [ticket for _, ticket in passing if ticket["ticket"] not in repeated]


def _sound_reservations(found, entries):
    """The reservations that pass; of several on one slot, the one with the lowest `reserved_at`,
    the first in the list on a tie."""
    passing = _passing(found, "reservations", entries, broker.is_reservation)
    kept = {}
    for place, reservation in passing:
        earlier = kept.get(reservation["slot"])
        if earlier is None or reservation["reserved_at"] < earlier[1]["reserved_at"]:
            kept[reservation["slot"]] = (place, reservation)
    for place, reservation in passing:
        if kept[reservation["slot"]][0] != place:
            found.set_aside.append(Aside("reservations", place, _slot_of(reservation),
                                         "an earlier reservation is on its slot",
                                         "holds more than one reservation on a slot", is_repeat=True))
    found.set_aside.sort(key=_aside_order)
    return [reservation for place, reservation in passing if kept[reservation["slot"]][0] == place]


def _passing(found, name, entries, passes):
    """The entries of list `name` that pass, each with its place counted from 1; each that fails is
    set aside."""
    problem = next(one for list_name, _, one in LISTS if list_name == name)
    passing = []
    for place, entry in enumerate(entries, 1):
        if passes(entry):
            passing.append((place, entry))
        else:
            found.set_aside.append(Aside(name, place, _slot_of(entry), UNREADABLE_SHAPE, problem, is_repeat=False))
    return passing


def _slot_of(entry):
    """An entry's slot when it is a whole number of 1 or more, else None."""
    slot = entry.get("slot") if isinstance(entry, dict) else None
    return slot if files.is_integer(slot) and slot >= 1 else None


def _problem_rank(list_name, is_repeat):
    """The order a read names problems in: the file, then each list in the store's order,
    its shape before its repeats."""
    names = [name for name, _, _ in LISTS]
    return (-1 if list_name is None else names.index(list_name), 1 if is_repeat else 0)


def _aside_order(aside):
    """Whole file first, then by list in the store's order, a whole list before its entries, then by place."""
    names = [name for name, _, _ in LISTS]
    list_index = -1 if aside.list_name is None else names.index(aside.list_name)
    return (list_index, 0 if aside.place is None else aside.place)


def _fits_its_kind(lease):
    """An emulator lease has a null runtime and the emulator fields (`android_emulator.LEASE_FIELDS`);
    an Android device lease has a null runtime, is only ever `held`, and has its device id as its
    `serial` and the default adb server's port, and no other emulator field; an iOS device lease has a
    null runtime and is only ever `held`; a simulator lease has a text runtime; neither is `starting`
    or has any of the emulator fields. A lease of a kind this version does not know is checked no
    further; any other kind is outside the kind form."""
    if broker.is_unknown_kind(lease):
        return True
    if lease["kind"] not in spec.KINDS:
        return False
    if lease["kind"] == android_emulator.KIND:
        return (lease.get("runtime", False) is None and android_emulator.is_lease_part(lease)
                and (lease["emulator"] is None or broker.is_start_time(lease["emulator"]["started"])))
    if lease["kind"] == android_device.KIND:
        port = lease.get("adb_server_port")
        return (lease.get("runtime", False) is None and lease["state"] == broker.HELD
                and android_device.is_serial(lease.get("serial")) and lease["serial"] == lease["device_id"]
                and files.is_integer(port) and port == android_device.DEFAULT_SERVER_PORT
                and not any(field in lease for field in ("emulator", "starting_at")))
    if lease["kind"] == ios_device.KIND:
        has_its_runtime = lease.get("runtime", False) is None and lease["state"] == broker.HELD
    else:
        has_its_runtime = isinstance(lease.get("runtime"), str)
    return (has_its_runtime and lease["state"] != broker.STARTING
            and not any(field in lease for field in android_emulator.LEASE_FIELDS))


def _ticket_fits_its_kind(ticket):
    """A ticket waits for a kind this store knows: an emulator's or a device's ticket's runtime is null, a
    simulator ticket's is text; one stored with no kind waits for simulators. A ticket of a kind this
    version does not know is kept as it is."""
    if broker.is_unknown_kind(ticket):
        return True
    kind = broker.ticket_kind(ticket, ios_simulator.KIND)
    if kind in (android_emulator.KIND, ios_device.KIND, android_device.KIND):
        return ticket["runtime"] is None
    return kind == ios_simulator.KIND and ticket["runtime"] is not None


def _repeated(values):
    """The values that occur more than once."""
    seen = set()
    repeated = set()
    for value in values:
        if value in seen:
            repeated.add(value)
        seen.add(value)
    return repeated
