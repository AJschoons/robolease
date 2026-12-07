"""The pool spec: the JSON file that declares which devices are leasable, one row per slot."""
import collections
import json
import math

from robolease import files
from robolease.drivers import android_device, android_emulator, ios_device, ios_simulator

SCHEMA = 1
KINDS = (ios_simulator.KIND, ios_device.KIND, android_emulator.KIND, android_device.KIND)
TEXT_FIELDS = ("name", "model", "runtime")
SIMULATOR_ONLY_FIELDS = ("model", "runtime", "runtime_id")
PORT_FIELDS = ("console_port", "adb_server_port")
EMULATOR_ONLY_FIELDS = PORT_FIELDS + ("system_image",)

# `runtime_id` is None for a row matched by its runtime's name alone. A simulator row has None for
# `udid`, the two ports and `system_image`; a device row has `udid` and None for `model`, `runtime`,
# `runtime_id`, the ports and `system_image`; an emulator row has the two ports, `system_image` when it names one, and None for the rest.
# An Android device row has `serial`, `adb_server_port` the default server's, and None for the rest;
# every other row has None for `serial`.
# `on_request` is True for a slot only `--slot N` leases, and always False on a device row.
Row = collections.namedtuple("Row", "slot kind name model runtime runtime_id udid on_request console_port "
                                    "adb_server_port system_image serial")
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
    _refuse_a_shared_serial(path, rows)
    for field in PORT_FIELDS:
        _refuse_a_shared_port(path, rows, field)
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


def _refuse_a_shared_serial(path, rows):
    """Raises `files.Unreadable` when two Android device rows carry one serial, compared exactly."""
    slots_by_serial = collections.OrderedDict()
    for row in rows:
        if row.serial is not None:
            slots_by_serial.setdefault(row.serial, []).append(row.slot)
    for slots in slots_by_serial.values():
        if len(slots) > 1:
            raise files.Unreadable(path, "the rows with slots %s carry one serial; a serial is on one row only"
                                   % ", ".join(str(slot) for slot in slots))


def _refuse_a_shared_port(path, rows, field):
    """Raises `files.Unreadable` when two emulator rows carry one port in `field`."""
    rows = [row for row in rows if row.kind == android_emulator.KIND]
    ports = collections.Counter(getattr(row, field) for row in rows)
    for row in rows:
        if ports[getattr(row, field)] > 1:
            raise files.Unreadable(path, "the row with slot %d, name %s: its %s is on another row too"
                                   % (row.slot, _shown(row.name), field))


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
    if entry["kind"] == android_emulator.KIND:
        return _emulator_row(path, entry, where)
    if entry["kind"] == android_device.KIND:
        return _android_device_row(path, entry, where)
    _refuse_fields(path, entry, where, ("udid", "serial") + EMULATOR_ONLY_FIELDS)
    for field in TEXT_FIELDS:
        if not _is_text(entry.get(field)):
            raise files.Unreadable(path, "%s: no %s" % (where, field))
    runtime_id = entry.get("runtime_id")
    if "runtime_id" in entry and not (isinstance(runtime_id, str) and ios_simulator.is_identifier(runtime_id)):
        raise files.Unreadable(path, "%s: runtime_id is not 1 to 128 characters from A-Z a-z 0-9 . _ -" % where)
    return Row(entry["slot"], entry["kind"], entry["name"], entry["model"], entry["runtime"], runtime_id, None,
               _on_request(path, entry, where), None, None, None, None)


def _on_request(path, entry, where):
    on_request = entry.get("on_request", False)
    if not isinstance(on_request, bool):
        raise files.Unreadable(path, "%s: on_request is not true or false" % where)
    return on_request


def _device_row(path, entry, where):
    if not _is_text(entry.get("name")):
        raise files.Unreadable(path, "%s: no name" % where)
    _refuse_fields(path, entry, where, SIMULATOR_ONLY_FIELDS + ("on_request", "serial") + EMULATOR_ONLY_FIELDS)
    if not ios_device.is_udid(entry.get("udid")):
        raise files.Unreadable(path, "%s: udid is not 1 to 64 characters from A-Z a-z 0-9 -" % where)
    return Row(entry["slot"], entry["kind"], entry["name"], None, None, None, entry["udid"], False, None, None, None,
               None)


def _android_device_row(path, entry, where):
    if not _is_text(entry.get("name")):
        raise files.Unreadable(path, "%s: no name" % where)
    _refuse_fields(path, entry, where, SIMULATOR_ONLY_FIELDS + ("udid", "on_request") + EMULATOR_ONLY_FIELDS)
    if not android_device.is_serial(entry.get("serial")):
        raise files.Unreadable(path, "%s: serial is not 1 to 64 characters from A-Z a-z 0-9" % where)
    return Row(entry["slot"], entry["kind"], entry["name"], None, None, None, None, False, None,
               android_device.DEFAULT_SERVER_PORT, None, entry["serial"])


def _emulator_row(path, entry, where):
    if not android_emulator.is_name(entry.get("name")):
        raise files.Unreadable(path, "%s: name is not 1 to 64 characters from A-Z a-z 0-9 . _ -" % where)
    _refuse_fields(path, entry, where, SIMULATOR_ONLY_FIELDS + ("udid", "serial"))
    if not android_emulator.is_console_port(entry.get("console_port")):
        raise files.Unreadable(path, "%s: console_port is not an even whole number from %d to %d" % (
            where, android_emulator.FIRST_CONSOLE_PORT, android_emulator.LAST_CONSOLE_PORT))
    if not android_emulator.is_server_port(entry.get("adb_server_port")):
        raise files.Unreadable(path, "%s: adb_server_port is not a whole number from %d to %d, outside %d and %d to %d"
                               % (where, android_emulator.LOWEST_SERVER_PORT, android_emulator.HIGHEST_SERVER_PORT,
                                  android_emulator.DEFAULT_SERVER_PORT, android_emulator.RESERVED_PORTS[0],
                                  android_emulator.RESERVED_PORTS[-1]))
    system_image = entry.get("system_image")
    if "system_image" in entry and not android_emulator.is_system_image(system_image):
        raise files.Unreadable(path, "%s: system_image is not three parts joined by /, each 1 to 64 characters "
                                     "from A-Z a-z 0-9 . _ - and none . or .." % where)
    return Row(entry["slot"], entry["kind"], entry["name"], None, None, None, None,
               _on_request(path, entry, where), entry["console_port"], entry["adb_server_port"], system_image, None)


def _refuse_fields(path, entry, where, fields):
    """Raises `files.Unreadable` naming the row when `entry` carries any of `fields`, which its kind has not."""
    for field in fields:
        if field in entry:
            raise files.Unreadable(path, "%s: an %s row carries no %s" % (where, entry["kind"], field))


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
