"""The wrapper's side of `robolease run`: where its signals go, starting the command, waiting for
it while renewing, and the exit status that follows. It knows nothing of leases."""
import contextlib
import signal
import subprocess
import sys

PASSED_ON = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
SIGNALLED_STATUS_BASE = 128
NOT_FOUND_STATUS = 127
NOT_RUNNABLE_STATUS = 126


class Interrupted(Exception):
    """A signal reached the wrapper before its command started."""

    def __init__(self, number):
        super().__init__(number)
        self.number = number


class Signals:
    """`SIGINT`, `SIGTERM` and `SIGHUP` raise `Interrupted` until the command starts, are passed
    to it while it runs, and are let go by while leases are given back; the last one let go is kept
    in `missed`. One the wrapper's parent set to be ignored stays ignored."""

    def __init__(self):
        self.command = None
        self.is_giving_back = False
        self.missed = None
        for number in PASSED_ON:
            if signal.getsignal(number) != signal.SIG_IGN:
                signal.signal(number, self._receive)

    def _receive(self, number, _frame):
        if self.is_giving_back:
            self.missed = number
            return
        if self.command is not None:
            self.command.send_signal(number)
            return
        # The run is ending: a second signal must not cut short the give-back this one starts.
        self.is_giving_back = True
        raise Interrupted(number)

    @contextlib.contextmanager
    def held(self):
        """A signal that arrives in the block is delivered when it ends, so the block's store
        write, or the command's start, is never cut in two."""
        signal.pthread_sigmask(signal.SIG_BLOCK, PASSED_ON)
        try:
            yield
        finally:
            signal.pthread_sigmask(signal.SIG_UNBLOCK, PASSED_ON)

    def start(self, argv, env):
        """The command, started; from here on a signal is passed to it."""
        with self.held():
            # The child inherits the blocked mask; it gets the signals back before it execs.
            self.command = subprocess.Popen(argv, env=env, preexec_fn=unblock_passed_on)
        return self.command

    def wait(self, renew, renew_every):
        """The command's exit status, calling `renew` every `renew_every` seconds while it runs;
        `renew_every` None never renews. Signals are let go by from its exit on."""
        while True:
            try:
                returncode = self.command.wait(timeout=renew_every)
                break
            except subprocess.TimeoutExpired:
                renew()
        self.is_giving_back = True
        return status_of(returncode)


def unblock_passed_on():
    signal.pthread_sigmask(signal.SIG_UNBLOCK, PASSED_ON)


def status_of(returncode):
    """The shell's exit status for a child's: 128 + N when signal N killed it."""
    return SIGNALLED_STATUS_BASE - returncode if returncode < 0 else returncode


def signalled_status(number):
    return SIGNALLED_STATUS_BASE + number


def run(signals, argv, env, renew, renew_every, prog):
    """Runs the command to its end; its exit status, 127 when it is not found and 126 when it
    cannot be run."""
    try:
        signals.start(argv, env)
    except FileNotFoundError:
        signals.is_giving_back = True
        sys.stderr.write("%s: %s: command not found\n" % (prog, argv[0]))
        return NOT_FOUND_STATUS
    except OSError as error:
        signals.is_giving_back = True
        sys.stderr.write("%s: %s: %s\n" % (prog, argv[0], error.strerror or type(error).__name__))
        return NOT_RUNNABLE_STATUS
    return signals.wait(renew, renew_every)
