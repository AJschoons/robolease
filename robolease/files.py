"""The JSON files a command reads and keeps: read whole, replaced whole, and one error for any that
cannot be read or is malformed."""
import json
import os


class Unreadable(Exception):
    """A file that cannot be read or is malformed. The command exits 5 and leaves it as it was."""

    def __init__(self, path, problem):
        super().__init__("%s: %s" % (path, problem))
        self.path = path
        self.problem = problem


def read_object(path):
    """The JSON object at `path`, or None when no file is there."""
    data = read_bytes(path)
    if data is None:
        return None
    return parse_object(path, data)


def read_bytes(path):
    """The bytes at `path`, or None when no file is there."""
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise Unreadable(path, error.strerror or type(error).__name__) from None


def parse_object(path, data):
    """The JSON object in `data`, the bytes read from `path`."""
    try:
        document = json.loads(data.decode("utf-8"))
    except UnicodeDecodeError:
        raise Unreadable(path, "not UTF-8 text") from None
    except (ValueError, RecursionError):
        raise Unreadable(path, "not JSON this tool can read") from None
    if not isinstance(document, dict):
        raise Unreadable(path, "not a JSON object")
    return document


def is_integer(value):
    """A JSON integer: Python reads `true` as an int, JSON does not."""
    return isinstance(value, int) and not isinstance(value, bool)


def has_schema(document, schema):
    return is_integer(document.get("schema")) and document["schema"] == schema


def replace_whole(path, document):
    """Writes `document` beside `path`, then replaces `path`: a reader sees the old file or the
    new one, never a part. A file that cannot be written raises `Unreadable` naming `path`, and
    leaves no partial file behind."""
    partial = path + ".tmp"
    try:
        f = open(partial, "w", encoding="utf-8")
    except OSError as error:
        raise Unreadable(path, error.strerror or type(error).__name__) from None
    try:
        with f:
            json.dump(document, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(partial, path)
    except OSError as error:
        _remove_if_present(partial)
        raise Unreadable(path, error.strerror or type(error).__name__) from None


def replace_bytes(path, data):
    """Writes `data` beside `path`, then replaces `path`, as `replace_whole` does; the partial file
    carries the pid so it is never a name the caller chose."""
    partial = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(partial, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(partial, path)
    except OSError as error:
        _remove_if_present(partial)
        raise Unreadable(path, error.strerror or type(error).__name__) from None


def create_whole(path, document):
    """Writes `document` at `path` only where no file is, as `create_bytes` does."""
    create_bytes(path, (json.dumps(document, indent=2) + "\n").encode("utf-8"))


def create_bytes(path, data):
    """Writes `data` at `path` only where no file is, making its directory when missing. It is
    written beside `path` and linked into place, so a reader never sees a part, and a file that
    appears meanwhile is left as it is and raises `Unreadable` naming `path`."""
    partial = "%s.%d.tmp" % (path, os.getpid())
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    except OSError as error:
        raise Unreadable(path, error.strerror or type(error).__name__) from None
    try:
        with open(partial, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.link(partial, path)
    except FileExistsError:
        raise Unreadable(path, "a file is already there") from None
    except OSError as error:
        raise Unreadable(path, error.strerror or type(error).__name__) from None
    finally:
        _remove_if_present(partial)


def _remove_if_present(path):
    try:
        os.remove(path)
    except OSError:
        pass
