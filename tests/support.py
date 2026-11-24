"""What every suite shares: the scratch environment a subprocess runs in."""
import os

CLEARED = None


def scratch_env(home, denylist):
    """A minimal environment: scratch HOME, system paths only, no inherited git or python state."""
    env = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "LANG": "en_US.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    tmp = os.environ.get("TMPDIR")
    if tmp:
        env["TMPDIR"] = tmp
    if denylist is not CLEARED:
        env["ROBOLEASE_DENYLIST"] = str(denylist)
    return env
