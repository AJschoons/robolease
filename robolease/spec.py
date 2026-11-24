"""The pool spec: the JSON file that declares which devices are leasable, one row per slot."""
import collections
import json

from robolease import files
from robolease.drivers import ios_simulator

SCHEMA = 1
KINDS = (ios_simulator.KIND,)
TEXT_FIELDS = ("name", "model", "runtime")

Row = collections.namedtuple("Row", "slot kind name model runtime")
Spec = collections.namedtuple("Spec", "path default_runtime rows")


def load(path):
    """The spec at `path`, its rows in slot order; None when no file is there. A spec that does
    not have the version-1 shape raises `files.Unreadable` naming the row at fault."""
    document = files.read_object(path)
    if document is None:
        return None
    if not files.has_schema(document, SCHEMA):
        raise files.Unreadable(path, "not a version %d pool spec" % SCHEMA)
    if not _is_text(document.get("default_runtime")):
        raise files.Unreadable(path, "no default_runtime")
    if not isinstance(document.get("devices"), list):
        raise files.Unreadable(path, "no devices list")
    rows = [_row(path, entry) for entry in document["devices"]]
    slots = collections.Counter(row.slot for row in rows)
    for row in rows:
        if slots[row.slot] > 1:
            raise files.Unreadable(path, "slot %d is on more than one row" % row.slot)
    return Spec(path, document["default_runtime"], sorted(rows, key=lambda row: row.slot))


def _row(path, entry):
    if not isinstance(entry, dict):
        raise files.Unreadable(path, "a devices entry is not an object")
    where = "the row with slot %s, name %s" % (_shown(entry.get("slot")), _shown(entry.get("name")))
    if not files.is_integer(entry.get("slot")) or entry["slot"] < 1:
        raise files.Unreadable(path, "%s: slot is not a whole number of 1 or more" % where)
    if entry.get("kind") not in KINDS:
        raise files.Unreadable(path, "%s: kind is not one of %s" % (where, ", ".join(KINDS)))
    for field in TEXT_FIELDS:
        if not _is_text(entry.get(field)):
            raise files.Unreadable(path, "%s: no %s" % (where, field))
    return Row(entry["slot"], entry["kind"], entry["name"], entry["model"], entry["runtime"])


def _is_text(value):
    return isinstance(value, str) and value != ""


def _shown(value):
    """A spec value as a message names it; an array or object by its kind, so a deeply nested one
    cannot fail the message."""
    if isinstance(value, (list, dict)):
        return "an array" if isinstance(value, list) else "an object"
    return json.dumps(value)
