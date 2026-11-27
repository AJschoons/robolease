"""The starter spec `robolease-admin init` writes: rows adopted from the devices a listing shows,
and the runtime a spec with no rows names as its default."""
import collections
import re

from robolease import spec
from robolease.drivers import ios_simulator

BLOAT_GB = 10
IOS_PREFIX = "iOS "
EXAMPLE_NAME = "Example Sim 1"
EXAMPLE_MODEL = "iPhone 17 Pro"
NUMBER = "([1-9][0-9]*)"


def adopted_rows(document, prefix):
    """One row per available device named `<prefix> <n>`, as slot n, with `runtime_id` when two
    available runtimes share its runtime's name. A device whose model, runtime or needed runtime
    identifier a spec would refuse gets no row, so the spec loads. Returns the rows in slot order
    and the names that more than one available device carries, which get no row."""
    form = re.compile(re.escape(prefix) + " " + NUMBER)
    found = [device for device in ios_simulator.devices_in(document)
             if device.available and form.fullmatch(device.name)]
    carriers = collections.Counter(device.name for device in found)
    runtime_names = collections.Counter(runtime.name for runtime in ios_simulator.runtimes_in(document)
                                        if runtime.available)
    rows = []
    for device in found:
        is_shared_runtime = runtime_names[device.runtime] > 1
        if carriers[device.name] > 1 or not device.model or not device.runtime:
            continue
        if is_shared_runtime and not ios_simulator.is_identifier(device.runtime_id):
            continue
        row = {"slot": int(form.fullmatch(device.name).group(1)), "kind": ios_simulator.KIND,
               "name": device.name, "model": device.model, "runtime": device.runtime}
        if is_shared_runtime:
            row["runtime_id"] = device.runtime_id
        rows.append(row)
    shared = sorted(name for name, count in carriers.items() if count > 1)
    return sorted(rows, key=lambda row: row["slot"]), shared


def newest_ios_runtime(document):
    """The name of the available `iOS ` runtime whose version, the numbers in its name, is highest;
    None when there is none."""
    names = [runtime.name for runtime in ios_simulator.runtimes_in(document)
             if runtime.available and runtime.name.startswith(IOS_PREFIX)]
    if not names:
        return None
    return max(names, key=lambda name: tuple(int(part) for part in re.findall(r"[0-9]+", name)))


def spec_document(rows, default_runtime):
    return {"schema": spec.SCHEMA, "default_runtime": default_runtime, "bloat_gb": BLOAT_GB, "devices": rows}


def example_row(default_runtime):
    return {"slot": 1, "kind": ios_simulator.KIND, "name": EXAMPLE_NAME, "model": EXAMPLE_MODEL,
            "runtime": default_runtime}
