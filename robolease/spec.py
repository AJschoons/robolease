"""The pool spec: the JSON file that declares which devices are leasable, one row per slot."""
import collections
import json
import math

from robolease import files
from robolease.drivers import ios_device, ios_simulator

SCHEMA = 1
KINDS = (ios_simulator.KIND, ios_device.KIND)
TEXT_FIELDS = ("name", "model", "runtime")
SIMULATOR_ONLY_FIELDS = ("model", "runtime", "runtime_id", "on_request")

# `runtime_id` is None for a row matched by its runtime's name alone. A device row has `udid` and
# None for `model`, `runtime` and `runtime_id`; a simulator row has None for `udid`. `on_request` is
# True for a slot only `--slot N` leases, and always False on a device row.
Row = collections.namedtuple("Row", "slot kind name model runtime runtime_id udid on_request")
# `bloat_gb` is None when the spec has no size limit.
Spec = collections.namedtuple("Spec", "path default_runtime rows bloat_gb")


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
    bloat_gb = document.get("bloat_gb")
    if "bloat_gb" in document and not _is_size_limit(bloat_gb):
        raise files.Unreadable(path, "bloat_gb is not a number greater than 0")
    rows = [_row(path, entry) for entry in document["devices"]]
    slots = collections.Counter(row.slot for row in rows)
    for row in rows:
        if slots[row.slot] > 1:
            raise files.Unreadable(path, "slot %d is on more than one row" % row.slot)
    rows.sort(key=lambda row: row.slot)
    _refuse_a_shared_name(path, rows)
    _refuse_a_shared_udid(path, rows)
    return Spec(path, document["default_runtime"], rows, bloat_gb)


def _refuse_a_shared_name(path, rows):
    """Raises `files.Unreadable` when two or more of `rows`, which are in slot order, carry one
    name: the first such name, with every slot that carries it."""
    slots_by_name = collections.OrderedDict()
    for row in rows:
        slots_by_name.setdefault(row.name, []).append(row.slot)
    for name, slots in slots_by_name.items():
        if len(slots) > 1:
            raise files.Unreadable(path, "the name %s is on the rows with slots %s; a row's name is unique in the file"
                                   % (_shown(name), ", ".join(str(slot) for slot in slots)))


def _refuse_a_shared_udid(path, rows):
    """Raises `files.Unreadable` when two device rows carry one UDID, letter case aside."""
    slots_by_udid = collections.OrderedDict()
    for row in rows:
        if row.udid is not None:
            slots_by_udid.setdefault(row.udid.lower(), []).append(row.slot)
    for slots in slots_by_udid.values():
        if len(slots) > 1:
            raise files.Unreadable(path, "the rows with slots %s carry one udid; a udid is on one row only"
                                   % ", ".join(str(slot) for slot in slots))


def _row(path, entry):
    if not isinstance(entry, dict):
        raise files.Unreadable(path, "a devices entry is not an object")
    where = "the row with slot %s, name %s" % (_shown(entry.get("slot")), _shown(entry.get("name")))
    if not files.is_integer(entry.get("slot")) or entry["slot"] < 1:
        raise files.Unreadable(path, "%s: slot is not a whole number of 1 or more" % where)
    if entry.get("kind") not in KINDS:
        raise files.Unreadable(path, "%s: kind is not one of %s" % (where, ", ".join(KINDS)))
    if entry["kind"] == ios_device.KIND:
        return _device_row(path, entry, where)
    if "udid" in entry:
        raise files.Unreadable(path, "%s: an %s row carries no udid" % (where, ios_simulator.KIND))
    for field in TEXT_FIELDS:
        if not _is_text(entry.get(field)):
            raise files.Unreadable(path, "%s: no %s" % (where, field))
    runtime_id = entry.get("runtime_id")
    if "runtime_id" in entry and not (isinstance(runtime_id, str) and ios_simulator.is_identifier(runtime_id)):
        raise files.Unreadable(path, "%s: runtime_id is not 1 to 128 characters from A-Z a-z 0-9 . _ -" % where)
    on_request = entry.get("on_request", False)
    if not isinstance(on_request, bool):
        raise files.Unreadable(path, "%s: on_request is not true or false" % where)
    return Row(entry["slot"], entry["kind"], entry["name"], entry["model"], entry["runtime"], runtime_id, None,
               on_request)


def _device_row(path, entry, where):
    if not _is_text(entry.get("name")):
        raise files.Unreadable(path, "%s: no name" % where)
    for field in SIMULATOR_ONLY_FIELDS:
        if field in entry:
            raise files.Unreadable(path, "%s: an %s row carries no %s" % (where, ios_device.KIND, field))
    if not ios_device.is_udid(entry.get("udid")):
        raise files.Unreadable(path, "%s: udid is not 1 to 64 characters from A-Z a-z 0-9 -" % where)
    return Row(entry["slot"], entry["kind"], entry["name"], None, None, None, entry["udid"], False)


def _is_size_limit(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and (isinstance(value, int) or math.isfinite(value)) and value > 0)


def _is_text(value):
    return isinstance(value, str) and value != ""


def _shown(value):
    """A spec value as a message names it; an array or object by its kind, so a deeply nested one
    cannot fail the message."""
    if isinstance(value, (list, dict)):
        return "an array" if isinstance(value, list) else "an object"
    return json.dumps(value)
