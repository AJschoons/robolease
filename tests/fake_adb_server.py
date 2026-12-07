"""A fake default adb server for the `android-device` suites (robolease-014 D4), and the controller
a test drives it with.

`FakeAdbServer` listens on a free port of 127.0.0.1, which a test names to the tool through the
seam `_ROBOLEASE_ADB_SERVER_PORT` in place of 5037, so no test reaches a real adb server. It answers
the one request D4 makes, `host:devices-l` framed as four hex digits of length and the text, as the
real server does: `OKAY`, four hex digits of the body's length in bytes, and the body, one line per
device the test set, each ending in a newline, the serial first, then the state, then any
`key:value` fields. Any other request is answered `FAIL` with a framed message, as the real server
answers a service it does not know. It closes the connection after each answer.

A test can instead make it:

- refuse: nothing listens on the port, so a connection is refused;
- stall: it reads the request and answers nothing until the test ends;
- answer late, after a number of seconds the test sets;
- answer `FAIL` with a framed message the test gives;
- answer bytes the test gives, whole: a reply out of D4's frame.

It records every connection it accepted and every request it read, oldest first, so a test can
assert that a command made none.

Not a suite: `tests/run.sh` runs `tests/test_*.py` only.
"""
import socket
import threading

DEVICES_REQUEST = "host:devices-l"
LOCALHOST = "127.0.0.1"
# How long the fake waits for a request's bytes before it gives the connection up.
READ_LIMIT_SECONDS = 10
ACCEPT_POLL_SECONDS = 0.05
UNKNOWN_SERVICE = "unknown host service"


def framed(text):
    """`text` as the adb protocol frames it: four lower-case hex digits of its length in bytes,
    then its bytes."""
    data = text.encode("utf-8")
    return ("%04x" % len(data)).encode("ascii") + data


def device_line(serial, state, **fields):
    """One line of the `host:devices-l` body as the real server writes it: the serial padded with
    spaces to 22 characters, a space, the state, then ` key:value` for each of `fields` in the
    order given. No newline."""
    line = "%-22s %s" % (serial, state)
    for key, value in fields.items():
        line += " %s:%s" % (key, value)
    return line


def usb_line(serial, state="device", model="Example_Model"):
    """A USB device's line with the fields the real server adds after the state: `usb`, `product`,
    `model`, `device` and `transport_id`."""
    return device_line(serial, state, usb="1-1", product="example_product", model=model,
                       device="example_device", transport_id="1")


class FakeAdbServer:
    """Started listening when made; `stop` ends it. Every setting holds for the connections that
    come after it."""

    def __init__(self):
        self._lock = threading.Lock()
        self._lines = []
        self._reply = None
        self._delay = 0
        self._stalls = False
        self._connections = 0
        self._requests = []
        self._open = []
        self._refusing = threading.Event()
        self._stopped = threading.Event()
        self._placeholder = None
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind((LOCALHOST, 0))
        self._listener.listen(16)
        self._listener.settimeout(ACCEPT_POLL_SECONDS)
        self.port = self._listener.getsockname()[1]
        self._accepting = threading.Thread(target=self._accept_loop, daemon=True)
        self._accepting.start()

    # MARK: What it answers

    def set_devices(self, *lines):
        """`host:devices-l` is answered `OKAY` with `lines` (`device_line`, `usb_line`, or any text),
        each followed by a newline; with none, an empty body."""
        with self._lock:
            self._lines = list(lines)
            self._reply = None
            self._stalls = False

    def answer_fail(self, message):
        """Every request is answered `FAIL` followed by `message`, framed."""
        with self._lock:
            self._reply = b"FAIL" + framed(message)
            self._stalls = False

    def answer_bytes(self, data):
        """Every request is answered with exactly `data`, then the connection is closed."""
        with self._lock:
            self._reply = bytes(data)
            self._stalls = False

    def answer_after(self, seconds):
        """Each answer is sent `seconds` after its request was read."""
        with self._lock:
            self._delay = seconds

    def stall(self):
        """Each request is read and never answered; the connection stays open until `stop`."""
        with self._lock:
            self._stalls = True

    def refuse(self):
        """Nothing listens on the port from now on: a connection to it is refused. The port stays
        bound, so no other process can take it while the test runs."""
        self._refusing.set()
        self._accepting.join()
        self._listener.close()
        placeholder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        placeholder.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            placeholder.bind((LOCALHOST, self.port))
        except OSError:
            placeholder.close()
            return
        self._placeholder = placeholder

    # MARK: What it was asked

    def connection_count(self):
        """How many connections it accepted."""
        with self._lock:
            return self._connections

    def requests(self):
        """The text of every request it read, oldest first; a request whose length was not four
        hex digits is recorded as the bytes it read, decoded with replacement."""
        with self._lock:
            return list(self._requests)

    # MARK: The end

    def stop(self):
        """Stops listening, lets every stalled connection go, and closes everything."""
        self._stopped.set()
        self._refusing.set()
        self._accepting.join()
        try:
            self._listener.close()
        except OSError:
            pass
        if self._placeholder is not None:
            self._placeholder.close()
        with self._lock:
            connections = list(self._open)
        for connection in connections:
            try:
                connection.close()
            except OSError:
                pass

    # MARK: Inside

    def _accept_loop(self):
        while not self._refusing.is_set():
            try:
                connection, _ = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with self._lock:
                self._connections += 1
                self._open.append(connection)
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        try:
            connection.settimeout(READ_LIMIT_SECONDS)
            request = self._read_request(connection)
            if request is None:
                return
            with self._lock:
                stalls, delay, reply, lines = self._stalls, self._delay, self._reply, list(self._lines)
            if stalls:
                self._stopped.wait()
                return
            if delay and self._stopped.wait(delay):
                return
            if reply is None:
                if request == DEVICES_REQUEST:
                    reply = b"OKAY" + framed("".join(line + "\n" for line in lines))
                else:
                    reply = b"FAIL" + framed(UNKNOWN_SERVICE)
            connection.sendall(reply)
        except OSError:
            return
        finally:
            try:
                connection.close()
            except OSError:
                pass

    def _read_request(self, connection):
        """The request's text, recorded; None when the connection ended or its frame was not one."""
        head = self._read_exactly(connection, 4)
        if head is None:
            return None
        try:
            length = int(head.decode("ascii"), 16)
        except (UnicodeDecodeError, ValueError):
            with self._lock:
                self._requests.append(head.decode("utf-8", "replace"))
            return None
        body = self._read_exactly(connection, length)
        text = (body or b"").decode("utf-8", "replace")
        with self._lock:
            self._requests.append(text)
        return None if body is None else text

    @staticmethod
    def _read_exactly(connection, count):
        data = b""
        while len(data) < count:
            chunk = connection.recv(count - len(data))
            if not chunk:
                return None
            data += chunk
        return data
