"""The JSON files a command reads and keeps: read whole, replaced whole, and one error for any that
cannot be read or is malformed."""
import json
import os


class Unreadable(Exception):
    """A file that cannot be read or is malformed. The command exits 5 and leaves it as it was."""

    def __init__(self, path, problem):
        super().__init__("%s: %s" % (path, problem))
        self.path = path


def read_object(path):
    """The JSON object at `path`, or None when no file is there."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise Unreadable(path, error.strerror or type(error).__name__) from None
    return parse_object(path, data)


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
    new one, never a part."""
    partial = path + ".tmp"
    with open(partial, "w", encoding="utf-8") as f:
        json.dump(document, f, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(partial, path)
