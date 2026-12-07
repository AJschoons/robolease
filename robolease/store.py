"""The lease store: `leases.json` in the state directory, read and replaced under an exclusive
lock on `leases.lock` held from the read to the replace."""
import contextlib
import fcntl
import os

from robolease import broker, files
from robolease.drivers import android_device, android_emulator, ios_device, ios_simulator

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
    if not all(broker.is_lease(lease) and _fits_its_kind(lease) for lease in leases):
        raise files.Unreadable(path, "holds a lease that is not the version %d shape" % broker.LEASE_SCHEMA)
    if _has_repeat(lease["slot"] for lease in leases):
        raise files.Unreadable(path, "holds more than one lease on a slot")
    waiters = document.get("waiters", [])
    if not isinstance(waiters, list) or not all(broker.is_ticket(ticket) and _ticket_fits_its_kind(ticket)
                                                for ticket in waiters):
        raise files.Unreadable(path, "holds a queue that is not the version %d shape" % broker.TICKET_SCHEMA)
    if _has_repeat(ticket["ticket"] for ticket in waiters):
        raise files.Unreadable(path, "holds more than one ticket with one value")
    reservations = document.get("reservations", [])
    if not isinstance(reservations, list) or not all(broker.is_reservation(one) for one in reservations):
        raise files.Unreadable(path, "holds a reservation that is not the version %d shape" % broker.RESERVATION_SCHEMA)
    if _has_repeat(one["slot"] for one in reservations):
        raise files.Unreadable(path, "holds more than one reservation on a slot")
    return leases, waiters, reservations


def _fits_its_kind(lease):
    """An emulator lease has a null runtime and the emulator fields (`android_emulator.LEASE_FIELDS`);
    an Android device lease has a null runtime, is only ever `held`, and has its device id as its
    `serial` and the default adb server's port, and no other emulator field; an iOS device lease has a
    null runtime and is only ever `held`; a simulator lease has a text runtime; neither is `starting`
    or has any of the emulator fields."""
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
    simulator ticket's is text; one stored with no kind waits for simulators."""
    kind = broker.ticket_kind(ticket, ios_simulator.KIND)
    if kind in (android_emulator.KIND, ios_device.KIND, android_device.KIND):
        return ticket["runtime"] is None
    return kind == ios_simulator.KIND and ticket["runtime"] is not None


def _has_repeat(values):
    seen = set()
    for value in values:
        if value in seen:
            return True
        seen.add(value)
    return False
