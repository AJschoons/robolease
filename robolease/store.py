"""The lease store: `leases.json` in the state directory, read and replaced under an exclusive
lock on `leases.lock` held from the read to the replace."""
import contextlib
import fcntl
import os

from robolease import broker, files
from robolease.drivers import ios_device, ios_simulator

SCHEMA = 1
STORE_NAME = "leases.json"
LOCK_NAME = "leases.lock"


class Store:
    def __init__(self, state_dir, leases, waiters, reservations):
        self.state_dir = state_dir
        self.leases = leases
        self.waiters = waiters
        self.reservations = reservations

    @property
    def path(self):
        return os.path.join(self.state_dir, STORE_NAME)

    def save(self):
        files.replace_whole(self.path, {"schema": SCHEMA, "leases": self.leases, "waiters": self.waiters,
                                        "reservations": self.reservations})


@contextlib.contextmanager
def locked(state_dir):
    """The store, with the lock held until the block ends. Creates the directory and the lock.
    A store that is not the version-1 shape raises `files.Unreadable` before the block runs."""
    try:
        os.makedirs(state_dir, exist_ok=True)
        lock_file = open(os.path.join(state_dir, LOCK_NAME), "a")
    except OSError as error:
        raise files.Unreadable(state_dir, error.strerror or type(error).__name__) from None
    with lock_file as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield Store(state_dir, *_read(os.path.join(state_dir, STORE_NAME)))
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _read(path):
    """The store's leases, tickets and reservations; a missing `waiters` or `reservations` key is an
    empty list."""
    document = files.read_object(path)
    if document is None:
        return [], [], []
    if not files.has_schema(document, SCHEMA) or not isinstance(document.get("leases"), list):
        raise files.Unreadable(path, "not a version %d lease store" % SCHEMA)
    leases = document["leases"]
    if not all(broker.is_lease(lease) and _has_its_kinds_runtime(lease) for lease in leases):
        raise files.Unreadable(path, "holds a lease that is not the version %d shape" % broker.LEASE_SCHEMA)
    if _has_repeat(lease["slot"] for lease in leases):
        raise files.Unreadable(path, "holds more than one lease on a slot")
    waiters = document.get("waiters", [])
    if not isinstance(waiters, list) or not all(broker.is_ticket(ticket) and _is_of_a_kind(ticket) for ticket in waiters):
        raise files.Unreadable(path, "holds a queue that is not the version %d shape" % broker.TICKET_SCHEMA)
    if _has_repeat(ticket["ticket"] for ticket in waiters):
        raise files.Unreadable(path, "holds more than one ticket with one value")
    reservations = document.get("reservations", [])
    if not isinstance(reservations, list) or not all(broker.is_reservation(one) for one in reservations):
        raise files.Unreadable(path, "holds a reservation that is not the version %d shape" % broker.RESERVATION_SCHEMA)
    if _has_repeat(one["slot"] for one in reservations):
        raise files.Unreadable(path, "holds more than one reservation on a slot")
    return leases, waiters, reservations


def _has_its_kinds_runtime(lease):
    """A device lease's runtime is null; every other lease's is text."""
    return (lease["runtime"] is None) == (lease["kind"] == ios_device.KIND)


def _is_of_a_kind(ticket):
    """A ticket waits for a kind this store knows: a device ticket's runtime is null and only it may
    name a slot; one stored with no kind waits for simulators."""
    kind = broker.ticket_kind(ticket, ios_simulator.KIND)
    if kind == ios_device.KIND:
        return ticket["runtime"] is None
    return kind == ios_simulator.KIND and ticket["runtime"] is not None and "slot" not in ticket


def _has_repeat(values):
    seen = set()
    for value in values:
        if value in seen:
            return True
        seen.add(value)
    return False
