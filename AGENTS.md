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
| `bin/` | Shims that run either command from a checkout with no install |
| `tools/check_personal_details.py` | The personal-details check |
| `tests/` | `unittest` suites, `test_*.py`, and the runner `tests/run.sh` |

The version lives in `robolease/__init__.py` and nowhere else; `pyproject.toml` reads it from there.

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
