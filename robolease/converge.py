"""`robolease-admin converge`: the steps that would make the listed simulators match the spec, and
carrying them out. It deletes only an off-spec device, the one available device that carries a
row's name and matches no row, and only when no lease names it, it is not booted, and its row can
be created again. For an emulator row it creates the AVD the row's `system_image` declares, and
never changes or removes an AVD that exists."""
import collections
import os
import stat

from robolease import broker
from robolease.drivers import android_emulator, ios_simulator

# What a row's create would be called with.
Target = collections.namedtuple("Target", "type_id runtime_id")
# A step, one per printed line. A device waits for one of the reasons below; `owner` is the
# holder's name when the reason is HELD, else None.
Create = collections.namedtuple("Create", "row target")
Delete = collections.namedtuple("Delete", "row device_id")
DeviceWaits = collections.namedtuple("DeviceWaits", "row device_id reason owner")
RowWaits = collections.namedtuple("RowWaits", "row")
Skipped = collections.namedtuple("Skipped", "row reason")
SharedName = collections.namedtuple("SharedName", "row device_ids")
AmbiguousRuntime = collections.namedtuple("AmbiguousRuntime", "row runtime_ids")
RuntimeIdMisnamed = collections.namedtuple("RuntimeIdMisnamed", "row")
# What converge finds and only reports. `owner` is the holder's name when a lease names the device.
Oversized = collections.namedtuple("Oversized", "row device_id owner")
SizeUnknown = collections.namedtuple("SizeUnknown", "row device_id")
# `device_ids` are the available devices on it that carry no row's name; `is_empty` is whether no
# device at all is listed on it.
Retired = collections.namedtuple("Retired", "runtime device_ids is_empty")

# An emulator row's steps. `ini` and `folder` are the AVD's two paths; `path` is the one of them
# that exists alone.
AvdCreate = collections.namedtuple("AvdCreate", "row")
AvdSkipped = collections.namedtuple("AvdSkipped", "row reason")
AvdNoImage = collections.namedtuple("AvdNoImage", "row")
AvdOtherImage = collections.namedtuple("AvdOtherImage", "row ini folder")
AvdInTheWay = collections.namedtuple("AvdInTheWay", "row path")

BYTES_PER_GB = 10 ** 9
RETIRABLE_PREFIX = "iOS "

NO_DEVICE_TYPE = "no-device-type"
NO_RUNTIME = "no-runtime"
NO_RUNTIME_ID = "no-runtime-id"
NO_IMAGE = "no-image"
NO_CPU = "no-cpu"
HELD = "held"
BOOTED = "booted"
ROW_CANNOT_BE_MADE = "row-cannot-be-made"

# Steps `--check` does not count as a difference from the spec.
NOT_DRIFT = (Skipped, AvdSkipped, AvdNoImage, AvdOtherImage)
# Steps after which the pool is not converged.
UNSETTLED = (DeviceWaits, RowWaits, SharedName, AmbiguousRuntime, RuntimeIdMisnamed, AvdInTheWay)


def plan(rows, document, holders):
    """The steps for every row, in slot order. `holders` maps a device id to the owner of the
    lease that names it, read before this command reaped."""
    devices = [device for device in ios_simulator.devices_in(document) if device.available]
    runtimes = [runtime for runtime in ios_simulator.runtimes_in(document) if runtime.available]
    device_types = ios_simulator.device_types_in(document)
    steps = []
    for row in rows:
        steps.extend(steps_for(row, rows, devices, runtimes, device_types, holders))
    return steps


def steps_for(row, rows, devices, runtimes, device_types, holders):
    named = [device for device in devices if device.name == row.name]
    if len(named) > 1:
        return [SharedName(row, [device.device_id for device in named])]
    target = target_of(row, runtimes, device_types)
    if not named:
        return [Create(row, target) if isinstance(target, Target) else target]
    device = named[0]
    if any(broker.matches(one, device) for one in rows):
        return []
    if device.device_id in holders:
        return [DeviceWaits(row, device.device_id, HELD, holders[device.device_id]), RowWaits(row)]
    if device.booted:
        return [DeviceWaits(row, device.device_id, BOOTED, None), RowWaits(row)]
    if not isinstance(target, Target):
        return [DeviceWaits(row, device.device_id, ROW_CANNOT_BE_MADE, None), target]
    return [Delete(row, device.device_id), Create(row, target)]


def target_of(row, runtimes, device_types):
    """The row's Target, or the step that says why it cannot be created."""
    type_ids = [device_type.identifier for device_type in device_types if device_type.name == row.model]
    if not type_ids:
        return Skipped(row, NO_DEVICE_TYPE)
    if row.runtime_id is not None:
        named = [runtime for runtime in runtimes if runtime.identifier == row.runtime_id]
        if not named:
            return Skipped(row, NO_RUNTIME_ID)
        if named[0].name != row.runtime:
            return RuntimeIdMisnamed(row)
        return Target(type_ids[0], row.runtime_id)
    named = [runtime for runtime in runtimes if runtime.name == row.runtime]
    if not named:
        return Skipped(row, NO_RUNTIME)
    if len(named) > 1:
        return AmbiguousRuntime(row, [runtime.identifier for runtime in named])
    return Target(type_ids[0], named[0].identifier)


def sizes(rows, document, bloat_gb, holders):
    """Oversized and SizeUnknown for every slot's one device, in slot order; nothing without a
    `bloat_gb`. `holders` maps a device id to its lease's owner."""
    if bloat_gb is None:
        return []
    found = []
    for slot in broker.resolve(rows, ios_simulator.devices_in(document)):
        device = broker.device_of(slot)
        if device is None:
            continue
        size = None if device.data_path is None else folder_size(os.path.dirname(device.data_path))
        if size is None:
            found.append(SizeUnknown(slot.row, device.device_id))
        elif size > bloat_gb * BYTES_PER_GB:
            found.append(Oversized(slot.row, device.device_id, holders.get(device.device_id)))
    return found


def folder_size(path):
    """The sum of the sizes of the regular files under `path`, links not followed, skipping a part
    gone before the walk reaches it; None when it is not a folder or a part of it cannot be read."""
    try:
        if not stat.S_ISDIR(os.lstat(path).st_mode):
            return None
        total = 0
        for folder, _, names in os.walk(path, onerror=_raise_unless_gone):
            for name in names:
                try:
                    status = os.lstat(os.path.join(folder, name))
                except FileNotFoundError:
                    continue
                if stat.S_ISREG(status.st_mode):
                    total += status.st_size
        return total
    except OSError:
        return None


def _raise_unless_gone(error):
    if not isinstance(error, FileNotFoundError):
        raise error


def retired(rows, document):
    """Every available `iOS ` runtime no row names: by its identifier a row with `runtime_id`, by
    its name a row without. A spec with no rows retires nothing."""
    if not rows:
        return []
    named_ids = {row.runtime_id for row in rows if row.runtime_id is not None}
    named_names = {row.runtime for row in rows if row.runtime_id is None}
    names = {row.name for row in rows}
    devices = ios_simulator.devices_in(document)
    found = []
    for runtime in ios_simulator.runtimes_in(document):
        if (not runtime.available or not runtime.name.startswith(RETIRABLE_PREFIX)
                or runtime.identifier in named_ids or runtime.name in named_names):
            continue
        on_it = [device for device in devices if device.runtime_id == runtime.identifier]
        found.append(Retired(runtime, [device.device_id for device in on_it
                                       if device.available and device.name not in names], not on_it))
    return found


def is_converged(steps):
    return not any(isinstance(step, UNSETTLED) for step in steps)


def carry_out(steps, timeout):
    """Deletes, in the order planned, then creates, one `simctl` call at a time; a row whose
    delete failed is not created. Returns (step, whether it succeeded, the new device's id) for
    every create and delete, in the order they were tried."""
    done = []
    failed_rows = set()
    for step in steps:
        if isinstance(step, Delete):
            is_deleted = ios_simulator.delete(step.device_id, timeout)
            if not is_deleted:
                failed_rows.add(step.row.slot)
            done.append((step, is_deleted, None))
    for step in steps:
        if isinstance(step, Create) and step.row.slot not in failed_rows:
            is_created, new_id = ios_simulator.create(step.row.name, step.target.type_id,
                                                      step.target.runtime_id, timeout)
            done.append((step, is_created, new_id))
    return done


def avd_plan(rows):
    """One step or none for every emulator row, in slot order, from the AVD home and the SDK. A row's
    AVD exists only as the lease sees it: listed by its exact name, beside its exact `.avd` folder."""
    listed = {avd.name for avd in android_emulator.list_avds() or []}
    entries = android_emulator.home_entries()
    steps = []
    for row in rows:
        is_whole = row.name in listed and row.name + android_emulator.AVD_SUFFIX in entries
        step = avd_step(row, is_whole)
        if step is not None:
            steps.append(step)
    return steps


def avd_step(row, is_whole):
    """`is_whole` when the row's AVD is listed and its folder is there. Any other path at either
    name, a folder at the `.ini`'s or a name of another letter case included, is in the way."""
    ini, folder = android_emulator.ini_path(row.name), android_emulator.folder_path(row.name)
    if is_whole:
        if row.system_image is None or android_emulator.image_of(row.name) == android_emulator.image_value(
                row.system_image):
            return None
        return AvdOtherImage(row, ini, folder)
    if os.path.lexists(ini) or os.path.lexists(folder):
        return AvdInTheWay(row, ini if os.path.lexists(ini) else folder)
    if row.system_image is None:
        return AvdNoImage(row)
    if not os.path.isdir(android_emulator.image_folder(row.system_image)):
        return AvdSkipped(row, NO_IMAGE)
    if android_emulator.cpu_of(row.system_image) is None:
        return AvdSkipped(row, NO_CPU)
    return AvdCreate(row)


def create_avds(steps):
    """Creates each planned AVD in turn. Returns (step, the reason it failed or None) for each."""
    return [(step, android_emulator.create(step.row.name, step.row.system_image))
            for step in steps if isinstance(step, AvdCreate)]
