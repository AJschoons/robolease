"""Liveness evidence: whether the process a lease names is provably gone."""
import os
import subprocess

PS_TIMEOUT_SECONDS = 5
# `ps` prints local time in the locale's words; pinned so two commands' texts compare equal.
PS_TIME_ZONE = "UTC0"
PS_LOCALE = "C"


def start_time(pid):
    """The process's start time as `ps -o lstart=` prints it, or None when it cannot be read."""
    env = dict(os.environ, TZ=PS_TIME_ZONE, LC_ALL=PS_LOCALE)
    try:
        result = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=PS_TIMEOUT_SECONDS,
                                env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    started = result.stdout.strip()
    if result.returncode != 0 or not started:
        return None
    return started


def is_gone(pid, started):
    """True only on proof: no process has `pid`, or its start time reads and differs from
    `started`. A process that refuses the signal still exists, so only its start time decides."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        pass
    now_started = start_time(pid)
    return now_started is not None and now_started != started
