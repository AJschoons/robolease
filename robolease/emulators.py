"""Starting a granted emulator lease's device and stopping a released one's: the process side, run
outside the store's lock, with the lease's state written under it at each step."""
import collections
import os
import time

from robolease import broker, liveness, runner, store
from robolease.drivers import android_emulator

LOG_FORM = "emulator-slot-%d.log"
START_LIMIT_SECONDS = 180
STOP_LIMIT_SECONDS = broker.RELEASE_ABANDONED_AFTER_SECONDS

# Seconds: a whole start and its poll, a whole stop, the wait for an exit after `emu kill`, the
# snapshot save, and every other `adb` call.
Limits = collections.namedtuple("Limits", "start poll stop exit_wait save adb")
# A start's end: the held lease, or None; and whether its emulator was launched, which wrote its log.
Started = collections.namedtuple("Started", "lease is_launched")


def is_emulator(lease):
    return lease["kind"] == android_emulator.KIND


def log_path(state_dir, slot):
    return os.path.join(state_dir, LOG_FORM % slot)


def start(granted, state_dir, now, signals, limits):
    """Starts the emulator of `granted`, a starting lease, and waits until it is usable or
    `limits.start` seconds pass. Returns `Started`: the lease, held, or None when the start failed,
    its lease then removed if it is still this start's. A signal `signals` raises, or one it let go since
    the grant, ends the start the same way before it is raised."""
    process = None
    try:
        # From here a signal ends the start, as does one let go since the grant.
        signals.is_giving_back = False
        if signals.missed is not None:
            raise runner.Interrupted(signals.missed)
        if update(state_dir, granted, signals, lambda mine: mine.update(starting_at=now())) is None:
            return Started(None, False)
        deadline = time.monotonic() + limits.start
        port, serial, slot = granted["adb_server_port"], granted["serial"], granted["slot"]
        android_emulator.adb(port, ["start-server"], limits.adb)
        with signals.held():
            process = android_emulator.launch(granted["name"], android_emulator.console_port_of(serial), port,
                                              log_path(state_dir, slot), runner.unblock_passed_on)
        if process is None:
            return Started(fail(granted, process, state_dir, signals, limits), False)
        started = liveness.start_time(process.pid)
        if started is None or not broker.is_start_time(started) or update(
                state_dir, granted, signals,
                lambda mine: mine.update(emulator={"pid": process.pid, "started": started})) is None:
            return Started(fail(granted, process, state_dir, signals, limits), True)
        while not android_emulator.is_usable(port, serial, granted["name"],
                                             min(limits.adb, deadline - time.monotonic())):
            if process.poll() is not None or time.monotonic() >= deadline:
                return Started(fail(granted, process, state_dir, signals, limits), True)
            time.sleep(limits.poll)
        held = update(state_dir, granted, signals, lambda mine: confirm(mine, signals))
        return Started(fail(granted, process, state_dir, signals, limits) if held is None else held, True)
    except runner.Interrupted:
        fail(granted, process, state_dir, signals, limits)
        raise


def stamp_waiting(state_dir, waiting, signals, now):
    """Stamps `starting_at` again, under the lock, on the stored copy of each lease of `waiting`
    still starting as that grant, so a lease waiting behind another start is not aged by it. A
    lease no longer stored so is left unwritten."""
    with signals.held(), store.locked(state_dir) as locked_store:
        stored = [mine for mine in (this_start(locked_store.leases, lease) for lease in waiting)
                  if mine is not None]
        if not stored:
            return
        moment = now()
        for mine in stored:
            mine["starting_at"] = moment
        locked_store.save()


def confirm(mine, signals):
    """Makes the stored lease held; a signal from here on is let go, since the start is over."""
    mine.update(state=broker.HELD, starting_at=None)
    signals.is_giving_back = True


def update(state_dir, granted, signals, change):
    """Applies `change` under the lock to the stored copy of `granted` while it is still starting
    as that grant, and saves; that copy as changed, or None when it was not."""
    with signals.held(), store.locked(state_dir) as locked_store:
        mine = this_start(locked_store.leases, granted)
        if mine is None:
            return None
        change(mine)
        locked_store.save()
        return dict(mine)


def this_start(leases, granted):
    return next((lease for lease in leases
                 if lease["state"] == broker.STARTING and broker.is_same_grant(lease, granted)), None)


def fail(granted, process, state_dir, signals, limits):
    """Ends a start that failed: the emulator by `SIGKILL`, never saved, and the lease and the
    slot's adb server only while the lease is still this start's. No signal cuts it short."""
    signals.is_giving_back = True
    if process is not None and process.poll() is None:
        process.kill()
        process.wait()
    with store.locked(state_dir) as locked_store:
        mine = this_start(locked_store.leases, granted)
        if mine is not None:
            locked_store.leases.remove(mine)
            locked_store.save()
    if mine is not None:
        android_emulator.kill_server(granted["adb_server_port"], limits.adb)
    return None


def stop(lease, state_dir, limits):
    """Stops a released lease's emulator, then its slot's adb server while the lease is still stored
    as this stop marked it, all within `limits.stop` seconds."""
    deadline = time.monotonic() + limits.stop
    android_emulator.stop(lease, deadline, limits.save, limits.adb, limits.exit_wait)
    with store.locked(state_dir) as locked_store:
        is_still_mine = any(stored["state"] == broker.RELEASING and broker.is_same_grant(stored, lease)
                            for stored in locked_store.leases)
    if is_still_mine:
        android_emulator.kill_server(lease["adb_server_port"], min(limits.adb, deadline - time.monotonic()))
