#!/usr/bin/python3
"""The owner walk RoboLease's hook script and guard share: the pid of the Claude Code session that
started the calling script, found among its ancestors with `ps`. Imported from the scripts' own
folder; it runs nothing on import."""
import os
import subprocess

PS_TIMEOUT_SEAM = "_ROBOLEASE_HOOK_PS_TIMEOUT"
PS_TIMEOUT_SECONDS = 5
MOST_ANCESTORS_READ = 12
SESSION_COMMANDS = ("claude", "node")


def session_pid():
    """The pid of the nearest of the calling script's ancestors, within MOST_ANCESTORS_READ, whose command
    name is on the session list; None when none is, or `ps` fails first."""
    pid = os.getppid()
    limit = float(os.environ.get(PS_TIMEOUT_SEAM, PS_TIMEOUT_SECONDS))
    for _ in range(MOST_ANCESTORS_READ):
        if pid <= 1:
            return None
        ancestor = parent_and_command(pid, limit)
        if ancestor is None:
            return None
        parent, command = ancestor
        if os.path.basename(command) in SESSION_COMMANDS:
            return pid
        pid = parent
    return None


def parent_and_command(pid, limit):
    """(parent pid, command) as `ps` prints them for `pid`, or None when it cannot say."""
    try:
        result = subprocess.run(["ps", "-o", "ppid=", "-o", "comm=", "-p", str(pid)], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=limit)
    except (OSError, subprocess.SubprocessError):
        return None
    parts = result.stdout.decode("utf-8", "replace").strip().split(None, 1)
    if result.returncode != 0 or len(parts) != 2 or not parts[0].isdigit():
        return None
    return int(parts[0]), parts[1]
