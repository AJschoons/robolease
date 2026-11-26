# Working in this repository

RoboLease is a command-line tool, in Python, that leases simulators and devices to coding agents.
These are the rules for changing it.

## Python

- Run everything with `/usr/bin/python3`, never a bare `python3`: on a Mac the one on `PATH` is
  often a newer Homebrew build, and the floor is Python 3.9. Shebangs say `#!/usr/bin/python3`.
- Python 3.9 has no `match` statement, no `tomllib`, and no `X | Y` in an annotation evaluated at
  run time.
- Standard library only. A third-party import is a new dependency, and that is the maintainer's
  call, not yours.

## Layout

| Path | What it is |
|---|---|
| `robolease/` | The package. `cli.py` is the `robolease` command, `admin.py` is `robolease-admin` |
| `robolease/broker.py` | Pool membership, selection, reaping and the lease rules; knows no platform |
| `robolease/runner.py` | The `run` wrapper's process side: its signals, starting the command, waiting for it while renewing, and the exit status that follows |
| `robolease/liveness.py` | Whether a lease's owner pid is provably gone, from `kill(pid, 0)` and `ps -o lstart=` |
| `robolease/spec.py` | Reads and validates the pool spec |
| `robolease/store.py` | The lease store and its lock |
| `robolease/listing.py` | Where the device listing comes from: `--listing`, a live fetch, or the listing cache |
| `robolease/files.py` | Reading and replacing the JSON files, and the one error, exit 5, for a file that cannot be read or is malformed |
| `robolease/exits.py` | The exit codes every command shares |
| `robolease/drivers/` | One module per device kind; `ios_simulator.py` reads `xcrun simctl list -j` and runs `simctl shutdown` |
| `bin/` | Shims that run either command from a checkout with no install |
| `tools/check_personal_details.py` | The personal-details check |
| `tests/` | `unittest` suites, `test_*.py`, and the runner `tests/run.sh` |
| `tests/support.py` | `scratch_env`, the environment every suite's subprocess runs in |
| `tests/fake_xcrun.py` | The fake `xcrun` the lease suites put on `PATH`, and `FakeXcrun`, which drives it |
| `tests/fake_ps.py` | The fake `ps` the lease suites put on `PATH`, and `FakePs`, which sets the start time it reports for a pid |
| `tests/lease_harness.py` | `LeaseTestCase`: a scratch directory per test, with a fake `xcrun` and a fake `ps`, and `given_spec`, `given_store` and `given_cache` to write a spec, a store and a listing cache into it |

The version lives in `robolease/__init__.py` and nowhere else; `pyproject.toml` reads it from there.
A new package directory under `robolease/` is added to `packages` in `pyproject.toml`.

The pool spec is a JSON file: `--spec`, else `ROBOLEASE_SPEC`, else `~/.config/robolease/pool.json`.
For example:

```json
{"schema": 1, "default_runtime": "iOS 27.2",
 "devices": [{"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"}]}
```

A listed device belongs to the pool only when it is available and its name, its model and its
runtime each equal a row's `name`, `model` and `runtime`. Every row needs `kind`, and
`ios-simulator` is the only kind. `slot` is a positive integer, unique in the file.

`robolease run [--devices N] [--runtime R] [--wait SECONDS] [--ttl SECONDS] [--no-shutdown]
[--spec PATH] [--listing PATH] -- command [argument…]` leases N pool devices, 1 by default, to the wrapper and
runs the command with `ROBOLEASE_DEVICE_IDS` (the device ids joined by commas),
`ROBOLEASE_DEVICE_ID` (the first of them) and `ROBOLEASE_SLOTS` (the slot numbers joined by
commas), all in slot order; `--devices 0` leases nothing and removes all three. Once the command
has started, the exit status is its own, 128 + N when signal N killed it. When the command ends, however it ends, every lease the run was granted goes back, and its
device is shut down unless `--no-shutdown` is given. A wrapper killed with `SIGKILL` gives nothing
back: the next `acquire`, `release`, `status` or `run` that reaches the store reaps its leases once
its pid is gone, or, when its start time could not be read, once `--ttl` seconds (600 by default)
pass after its last renewal.

Without `--wait`, `run` and `acquire` exit 3 at once when too few pool devices are free. With
`--wait SECONDS` they join a queue in the store instead and try again about once a second, until
they are granted or SECONDS pass, then exit 3. The queue is first come, first served: a request is
granted only from free devices whose runtime no request queued ahead of it wants, and a request
with no `--wait` stands behind every queued one. So a request can be refused while a device is
free; its message counts the queued requests ahead of it that want those devices, and `status` lists them under `waiting`.

## Tests

`tests/run.sh` is the one whole-suite command. From the repository root it runs each
`tests/test_*.py` suite as `/usr/bin/python3 -m unittest tests.<module>`, printing
`<module>: OK` or `<module>: FAILED (…)` for each, then runs the personal-details check over the
tracked files and over the commits in `main..HEAD`. Its last line is `EXIT=0` or `EXIT=1`, and that
is also its exit status. One suite: `/usr/bin/python3 -m unittest tests.<module>`.

A test that starts a subprocess must give it a scratch `HOME`, and a test that needs an external
tool (`xcrun`, `adb`, `emulator`) must put a fake of it on `PATH`. A test must not read or write
the real `HOME`, and must not touch a real simulator or device.

## Nothing personal

This repository will be public with its whole history. Use invented examples only: no
home-directory path with a real user name, no real email address, no real device identifier, no
session id, no measurement from a real run, no name of a person, employer or private repository.
Placeholders such as `/Users/you/`, `someone@example.com` and
`00000000-0000-0000-0000-000000000001` are fine.

`/usr/bin/python3 tools/check_personal_details.py` scans the tracked files;
`--commits <range>` scans that range's commit messages and author and committer emails instead.
It prints `deny-list: <n> entries` or `deny-list: none` first, then one line per hit, and exits 0
when clean, 1 with hits, and 2 on a usage error or an unknown range. Beyond its built-in rules it
reads a local deny-list, one string per line, from the file `ROBOLEASE_DENYLIST` names, else from
`info/personal-denylist` in the git common directory. That file is never committed. The check is a
tripwire, not a review: an invented example is still your job.

## Commits

Subject `<area>: <what changed>`, lowercase, no period, e.g. `tests: the runner`. The body says
why.
