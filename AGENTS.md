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
| `robolease/converge.py` | `robolease-admin converge`'s plan: what to create, what to delete, and what waits; it also finds oversized devices and retired runtimes, which converge only reports |
| `robolease/broker.py` | Pool membership, selection, reaping and the lease rules; knows no platform |
| `robolease/runner.py` | The `run` wrapper's process side: its signals, starting the command, waiting for it while renewing, and the exit status that follows |
| `robolease/liveness.py` | Whether a lease's owner pid is provably gone, from `kill(pid, 0)` and `ps -o lstart=` |
| `robolease/spec.py` | Reads and validates the pool spec |
| `robolease/store.py` | The lease store and its lock, and the read of each entry that finds what `robolease-admin repair` sets aside |
| `robolease/listing.py` | Where the device listing comes from: `--listing`, a live fetch, or the listing cache |
| `robolease/files.py` | Reading, replacing and creating the JSON files, and the one error, exit 5, for a file that cannot be read or is malformed |
| `robolease/starter.py` | The spec `robolease-admin init` writes: rows adopted from listed devices, and the default runtime when there are none |
| `robolease/exits.py` | The exit codes every command shares, 7 being an error no other code names |
| `robolease/drivers/` | One module per device kind; `ios_simulator.py` reads `xcrun simctl list -j` and runs `simctl shutdown`, `create` and `delete`; `android_emulator.py` lists the AVDs in the AVD home, creates one from a system image, starts an emulator, polls it with `adb` and stops it, both tools by full path under the SDK |
| `robolease/emulators.py` | Starting a granted emulator lease's device and stopping a released one's, outside the store's lock, with the lease's state written under it at each step |
| `bin/` | Shims that run either command from a checkout with no install |
| `assets/` | The art: the hero, the maker's mark and the plain mark, each a light and a dark SVG that the README and the adapter's page show, and `social-preview.png`, the 1280×640 image for the repository's GitHub settings |
| `adapters/claude-code/` | The Claude Code adapter, a plugin: `.claude-plugin/plugin.json`, and `hooks/hooks.json`, which runs the hook script at session start and session end, and runs the guard script before each shell command or simulator-tool call |
| `adapters/claude-code/scripts/robolease_hook.py` | The hook script: reads the harness's payload; at session start, under `ROBOLEASE_AUTO=force` runs `robolease acquire` by its command name, and otherwise, unless `ROBOLEASE_AUTO` is `off` or a take-over below applies: a start after compaction whose session id holds a simulator in `robolease status --json` returns that simulator's context block, and any other start prints nothing; at session end starts `robolease release` detached; unless `ROBOLEASE_AUTO` is `off`, a session end for `/clear` or `/resume` starts `robolease release --keep-pid-evidence`, and a session start for either, with the session's process found, runs `acquire --inherit` when `robolease status --json` shows a simulator lease recording that process (under `force`, without reading it); imports nothing from `robolease` |
| `adapters/claude-code/scripts/robolease_guard.py` | The guard script, a `PreToolUse` hook: refuses a command aimed at a simulator the session does not hold, reading what it holds from `robolease status --json`; for a session that holds no simulator or physical device, unless `ROBOLEASE_AUTO` is `off`, a command refused for aiming at a simulator first runs a bare `robolease acquire` and is judged again with that device held; allows by printing nothing; imports nothing from `robolease` |
| `adapters/claude-code/scripts/robolease_walk.py` | The owner walk both scripts import from their own folder: the pid of the nearest ancestor that is the session's process, read with `ps`; run by nothing; when it cannot be imported, because it is missing, does not compile or raises, each script goes on as when it finds no session process; imports nothing from `robolease` |
| `adapters/claude-code/settings-snippet.json` | The same hooks for a `settings.json`, with `/path/to/robolease` for the checkout |
| `adapters/claude-code/skills/robolease/SKILL.md` | The adapter's skill: where the session's device id is, and what to do without one |
| `adapters/claude-code/README.md` | The adapter's page: installing it, its variables, its limits |
| `adapters/claude-code/assets/logo-mark.png` | The plain mark as a 512×512 PNG, the plugin's `icon` in `plugin.json`; Anthropic's plugin directory reads it and Claude Code does not |
| `.claude-plugin/marketplace.json` | The marketplace file that lists the adapter as the plugin `robolease` |
| `skills/robolease/SKILL.md` | The usage skill, in the open Agent Skills format, for an agent of any harness on a Mac that has a pool: run `robolease rules` first, choose an owner, `run` or `acquire` and `release`; it restates no per-kind rule |
| `skills/robolease-setup/SKILL.md` | The setup skill, for an agent asked to set RoboLease up on a Mac and in a project: it writes the spec by hand and runs a `robolease-admin` line only after the person's yes, or hands it to them |
| `docs/agents.md` | Where the two skills are, how a harness gets them, and the onboarding prompt a person pastes into an agent |
| `SECURITY.md` | The security page: reporting a vulnerability, what is signed and the two commands that check it, how installs are pinned, the trust model, and what RoboLease runs and touches |
| `.github/allowed_signers` | One line in OpenSSH's allowed-signers form naming the key that signs commits and tags; the one tracked file the personal-details check lets name a GitHub noreply address |
| `tools/check_personal_details.py` | The personal-details check |
| `tests/` | `unittest` suites, `test_*.py`, and the runner `tests/run.sh` |
| `tests/support.py` | `scratch_env`, the environment every suite's subprocess runs in |
| `tests/fake_xcrun.py` | The fake `xcrun` the lease suites put on `PATH`, and `FakeXcrun`, which drives it |
| `tests/fake_android.py` | The fake Android SDK the emulator suites name by `ANDROID_HOME`, its `emulator` and `adb`, and `FakeAndroid`, which drives them |
| `tests/fake_ps.py` | The fake `ps` the lease suites put on `PATH`, and `FakePs`, which sets the start time it reports for a pid |
| `tests/lease_harness.py` | `LeaseTestCase`: a scratch directory per test, with a fake `xcrun` and a fake `ps`, and `given_spec`, `given_store` and `given_cache` to write a spec, a store and a listing cache into it |
| `tests/lease_harness.py` → `AndroidTestCase` | `LeaseTestCase` plus the fake Android SDK, every fake emulator killed at cleanup, and the start poll made short |
| `tests/lease_harness.py` → `AndroidRunTestCase` | `AndroidTestCase` for `run --kind android-emulator`: the limits made short, two Android rows, a probe as the command, and a run started in the background |
| `tests/lease_harness.py` → `HookTestCase` | `LeaseTestCase` plus the hook script and the guard script: a recording `robolease` and `bin/` on `PATH`, an environment file, `session_start` and `session_end` to run the hook script with a payload, and `guard` and `guard_command` to run the guard with one that `bash_payload` or `tool_payload` builds |

`robolease rules` prints the usage rules for any agent; it reads nothing and names no harness. A
harness reaches RoboLease only through the commands: the Claude Code hook script and guard script
run `robolease` from `PATH` as a subprocess, exit 0 whatever happens, and put before the agent only
fixed text and lease fields they have checked against their forms.

The version lives in `robolease/__init__.py` and nowhere else; `pyproject.toml` reads it from there.
A new package directory under `robolease/` is added to `packages` in `pyproject.toml`.

`docs/spec.md` and `docs/cli.md` are the complete reference for the pool spec and for both
commands.

The pool spec is a JSON file: `--spec`, else `ROBOLEASE_SPEC`, else `~/.config/robolease/pool.json`.
For example:

```json
{"schema": 1, "default_runtime": "iOS 27.2",
 "devices": [{"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"}]}
```

A listed device belongs to the pool only when it is available and its name, its model and its
runtime each equal a row's `name`, `model` and `runtime`. Every row needs `kind`, one of
`ios-simulator`, `ios-device`, `android-emulator` and `android-device`; this file describes the
`ios-simulator`, `android-emulator` and `android-device` rows. `slot` is a positive integer, unique
in the file. A row's `name` is unique in the file too, compared exactly, case included; a spec in
which two rows carry one name is exit 5 from every command that reads it.

A row may also carry `runtime_id`, a runtime's identifier such as
`com.apple.CoreSimulator.SimRuntime.iOS-27-2`; then a device matches it only on that runtime,
which is how a row picks between two installed runtimes with one name.

An `android-emulator` row names an AVD and two ports, and carries no `model`, `runtime` or
`runtime_id`:

```json
{"slot": 11, "kind": "android-emulator", "name": "Example_AVD_1", "console_port": 5600, "adb_server_port": 5701}
```

`name` is 1 to 64 characters from `A-Z a-z 0-9 . _ -`, and the row's device is the AVD of that name
when `<name>.ini` is a regular file in the AVD home: `ANDROID_AVD_HOME` when set and not empty, else
`$ANDROID_USER_HOME/avd`, else `~/.android/avd`; `ANDROID_EMULATOR_HOME` and `ANDROID_SDK_HOME` are
not read. An AVD home that does not exist lists no AVD; one that cannot be read leaves every Android
slot `missing`, except a reserved slot, which reads `reserved`. `console_port` is an even number from 5600
to 5682; `adb_server_port` is from 1024 to 65535, not 5037 and not from 5554 to 5683. Each port is on
one row only. The tools are `emulator/emulator` and `platform-tools/adb` under `ANDROID_HOME`, else
`ANDROID_SDK_ROOT`, else `~/Library/Android/sdk`.

An `android-emulator` row may also carry `system_image`, the image's folder under the SDK's
`system-images/` as three parts joined by `/`, each 1 to 64 characters from `A-Z a-z 0-9 . _ -` and
none `.` or `..`, such as `android-37.0/google_apis_playstore/arm64-v8a`; a row of another kind with
it is exit 5. `robolease-admin converge --apply` creates the AVD of a row that has none from its
`system_image`, writing `<name>.avd/config.ini` first and `<name>.ini` last; a row whose image is not
installed, or whose image's last part is neither `arm64-v8a` nor `x86_64`, is printed as skipped, and a
row with no `system_image` as having no AVD. Converge never
deletes or edits an existing AVD: one whose image is not the row's is reported with its two paths,
and a lone `<name>.ini` or `<name>.avd` in the way is exit 1. For a spec with an Android row and no
simulator row, `status` and `converge` read no simulator listing, and `status`'s `source` is `none`.

`acquire --kind android-emulator` and `run --kind android-emulator` lease Android emulators, and a
request has one kind. An Android lease is printed with `serial` (`emulator-<console_port>`) and
`adb_server_port`.
`acquire` and `run` start its emulator headless behind the row's own adb server and wait until it is
usable, its output in `emulator-slot-<N>.log` in the state directory. Every way the lease ends stops
the emulator, saving its snapshot first when the start had finished, so `--no-shutdown` on an Android
lease is exit 2. A start that fails is exit 6, its own emulator killed unsaved and no lease of the
request left; `--wait` does not retry it. Its message names the slot's log only when the emulator
was launched, and otherwise says it was not. A shell in a sandbox cannot start one: after exit 6
there, an agent asks a person to run the command outside the sandbox and does not retry it inside.
An agent uses the device only through the lease's `adb_server_port` and `serial`, as
`adb -P <adb_server_port> -s <serial>`, and never runs `adb kill-server`, `adb shell reboot -p` or
`adb` on another serial. On a machine whose `status` shows an Android slot, the Claude Code guard
refuses an `adb` command it reads that reaches a device in any other form or names an emulator the
session does not hold, and refuses even in that form `kill-server`, `start-server`, `reconnect`,
`connect`, `disconnect`, `pair`, `emu kill`, `reboot` and `shell reboot`; `adb version`, `adb help`,
`adb --version` and `adb --help` run for every session. It reads Android commands as it reads
simulator commands, so it follows no variable from one command to the next. It is not access
control: see the adapter README.

An `android-device` row declares a physical Android phone or tablet by its serial, and carries no
`udid`, `model`, `runtime`, `runtime_id`, `on_request`, `console_port`, `adb_server_port` or
`system_image`:

```json
{"slot": 30, "kind": "android-device", "name": "Example Phone", "serial": "EXAMPLE0SERIAL1"}
```

`serial` is 1 to 64 characters from `A-Z a-z 0-9`, on one row only, compared exactly, case
included. Only `acquire` and `run` given `--kind android-device`, and `acquire --slot N` and
`run --slot N`, lease one; a bare request, `--kind android-emulator` and a session's start never do. The lease carries
`serial` and `adb_server_port`, which is 5037, and an agent reaches the device only as
`adb -P <adb_server_port> -s <serial>`. Ending the lease, however it ends, does nothing to the phone
or to the adb server, so what a holder installed or started stays until it removes it. The phone is
on the machine's default adb server, on port 5037, read over a socket with `host:devices-l`;
RoboLease never starts, stops or restarts it, and an agent never runs `adb kill-server` or
`adb start-server`. With that server unreadable, a request of the kind is exit 4, and the agent
tells the person, who starts it outside a sandbox.

Every verb of both commands answers `--help`: it prints the verb's usage, what the verb does and
one entry per option on standard output, and exits 0, reading no spec, store or listing, calling no
`xcrun` and writing nothing. A `--help` anywhere among the verb's own arguments wins over the rest
of the line; for `run`, a `--help` after `--` is the command's. `-h` is a usage error, as on the two
commands themselves, and so is any abbreviation of `--help`.

An error no handler of a verb names is exit 7, `exits.INTERNAL_ERROR`, from either command: one
line on standard error naming the command, `internal error` and the error's type, never its message
and no traceback unless one is asked for. A usage error stays 2, a file that cannot be used 5, and
a signal 128 + N. For `run`, such an error while the leases are given back after the command ended
is that one line, and the exit status is still the command's own.

`robolease-admin converge [--apply | --check] [--spec PATH]` is a dry run by default: it prints what it would
do and creates and deletes nothing, though it still refreshes the listing cache and reaps dead
leases. With `--apply` it creates the device a row is missing, with the row's name, model and
runtime. It deletes only a device that carries a row's name and does not match the row, and only
when no lease names it, it is not booted, and the row can be created again. A device whose name is
no row's name is never touched, and when several devices carry one row's name it prints their ids
and deletes none. Without `--check` it exits 1 when something waits, several devices carry a row's
name, a row's runtime name is ambiguous, a row's `runtime_id` names a runtime with another name,
or a `simctl` call failed. A row this Xcode cannot create, for want of its model or runtime, is
printed as skipped and leaves the exit status 0.

A spec may carry a top-level `bloat_gb`, a number greater than 0. With it, converge lists each pool
device whose folder, the parent of its `dataPath`, holds more than that many gigabytes (10⁹ bytes),
with the `xcrun simctl erase` line that would empty it and the owner of a lease on it; a size it
cannot read is printed as unknown. A retired runtime is an available runtime whose name
begins `iOS ` and that no row names. A row names a runtime by its `runtime_id` when it has one, else by its
`runtime` name. Converge without `--check` lists each, with an `xcrun simctl delete` line for the
devices on it that carry no row's name, or, when no device is on it and its image id can be read,
an `xcrun simctl runtime delete` line. A retired runtime whose name a row's `runtime` carries is
listed with its identifier too, when the identifier is in its form, and with no line that would
remove it or a device on it: it is the rows' own version, such as one Xcode ships for one model.
Converge never erases a device or removes a runtime, and neither finding changes the exit status above. `converge --check` creates, deletes and erases nothing: it prints
nothing and exits 0 when the simulators match the spec, and otherwise prints a short summary of what
differs and exits 1. A row to create, an off-spec device, several devices with a row's name, an
ambiguous runtime name, a `runtime_id` that names a runtime with another name and an oversized
device all differ; a skipped row, an unknown size and a retired runtime do not, and `--check` prints
no retired runtime.

`robolease-admin init [--prefix TEXT] [--spec PATH]` writes a spec, with `"bloat_gb": 10`, from a
live listing, and never overwrites: a file already at the path, or one that appears before the
write, is exit 5 and left as it was. With `--prefix TEXT` each available device named `TEXT <n>`,
`n` a whole number with no leading zero, becomes slot `n`'s row, unless the row would not load:
the device has no model or runtime name, or needs a `runtime_id` outside its form. A name more
than one device carries gets no row and is named on standard error. `default_runtime` is the lowest
slot's runtime; with no rows it is the newest available `iOS ` runtime, and an example row is
printed when that name is in the runtime form; when it is not, no example row is printed and a line
on standard error says so. With no such runtime, or no listing, it is exit 4 and no file.

`robolease-admin release --force --slot N [--no-shutdown] [--spec PATH] [--listing PATH]` takes
slot N's lease back whoever holds it, a gone holder's included, shuts down the device that lease
records unless `--no-shutdown` is given, and names who held it; a slot with no lease is exit 0.

`robolease-admin reap [--spec PATH] [--listing PATH]` reaps as any command does and prints each
reaped lease's slot, owner and reason, and exits 0. The only device it shuts down is that of a
release cut short, below.

`robolease-admin repair [--apply]` names each entry of the lease store that this version cannot
read: its list, its place in it counted from 1, its slot when it has one, and why; it changes nothing and exits 5.
With `--apply` it copies `leases.json` byte for byte to `leases.json.before-repair-<seconds>`, made
only where no file is, then saves the store without those entries and exits 0. It sets aside an
entry not in the version-1 shape, both of two leases on one slot or two tickets with one value, all
but the earliest of several reservations on one slot, a list that is not a list, and a file that is
not a JSON object with an integer `schema`. It keeps a lease or ticket of a kind this version does
not know and a top-level key it does not know. A store or entry whose `schema` is an integer other
than 1 it leaves as it is, exit 5. It takes no other option, reads no spec or listing, reaps nothing
and touches no device. When a verb's exit 5 comes from the store's own read and `repair --apply`
would mend it, the line names `robolease-admin repair`.

`robolease-admin reserve --slot N [--note TEXT] [--spec PATH] [--listing PATH]` reserves slot N for
the maintainer. A reservation never expires, nothing reaps it, and only
`robolease-admin unreserve --slot N` removes it. It is a claim on the slot number, not on a device:
it stands whether the slot's device is booted, shut down, missing from the listing or shared with
another row. With no spec, `reserve` is exit 4, and a slot the spec has no row for is exit 2.
It reaps as `status` does before it decides, so an abandoned Android start that recorded no emulator
stays on its slot, and `reserve` is exit 3 for it until `robolease-admin reap` or
`robolease-admin release --force` finishes it. A slot already reserved is exit 0, its reservation and
note left as they were. A slot with a lease on its number or on its device, held or releasing, is
exit 3, names the lease's owner and reserves nothing; `robolease-admin release --force` takes the
lease back first. Otherwise it stores the reservation with the time it was made and exits 0. A note
is 1 to 80 characters, each from space to `~`; any other note is exit 2.

`robolease-admin unreserve --slot N` removes slot N's reservation and exits 0; with none, it says so
and still exits 0. It reads no spec and no listing and reaps nothing. Neither verb boots, shuts
down, erases, creates or deletes a device.

A reserved slot's state is `reserved` in `status`, whatever its device does, and `status` shows its
note and the local time it was reserved, as `reserved at YYYY-MM-DD HH:MM`; in `status --json` they
are `note` and `reserved_at`, the latter in seconds since the epoch. `reserved_at` is null for a
slot that is not reserved, and `note` is null when it has none. No request is granted a reserved
slot: `acquire` and `run` count it as they count a held one, so too few free devices is exit 3, and
with `--wait` they wait until `unreserve` frees it. `robolease release` and
`robolease-admin release --force` leave a reservation as it is; `release --force` on a reserved slot
with no lease takes nothing back and names `unreserve`. A reservation on a slot the spec no longer
has stays stored, unshown by `status`, until `unreserve` removes it.

A `release` cut short leaves its lease `releasing`. Once it has been so for more than 120 seconds,
the next `acquire`, `run`, `release`, `robolease-admin release --force` or `robolease-admin reap`
that reaches the store finishes it: it shuts that lease's device down, `--no-shutdown` or not, and
then frees the slot. A `release --force` of that lease's own slot takes it back as above
instead. `status` and `robolease-admin converge` leave such a lease for one of those, and
converge never deletes its device. A `releasing` lease whose device is no longer listed is
dropped as `vanished`, with no shutdown, by any command.

The store keeps what this version does not know. A stored lease whose `kind` is 1 to 32 characters,
a lowercase letter and then lowercase letters, digits and `-`, and is not one of the four kinds is a
lease of a kind this version does not know: it holds its slot, and is never granted over, reaped,
renewed, inherited or given back; its owner's `release` leaves it, says so on standard error and
exits 0, and nothing is done to its device. `status` shows its slot `leased`, unless the slot is
reserved, missing or ambiguous, with `lease_kind` in `status --json`.
`robolease-admin release --force --slot N` removes it and touches no device. A ticket of such a kind
holds back no request, and expires when unpolled for 30 seconds as any ticket does; a top-level key
the store does not know is written back with its value. A `kind` outside that form is exit 5, and so is a `schema`
other than 1 on the store or on any entry.

`robolease run [--kind KIND] [--devices N] [--runtime R] [--wait SECONDS] [--ttl SECONDS] [--no-shutdown]
[--spec PATH] [--listing PATH] -- command [argument…]` leases N pool devices, 1 by default, to the wrapper and
runs the command with `ROBOLEASE_DEVICE_IDS` (the device ids joined by commas),
`ROBOLEASE_DEVICE_ID` (the first of them) and `ROBOLEASE_SLOTS` (the slot numbers joined by
commas), all in slot order; `--devices 0` leases nothing and removes all three. With
`--kind android-emulator` it starts each emulator in slot order before the command, and the command
also gets `ROBOLEASE_SERIALS` and `ROBOLEASE_ADB_SERVER_PORTS` (joined by commas, in slot order), and
`ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT` for the first lease; every other run removes the two
`ROBOLEASE_` names and leaves the caller's `ANDROID_` variables as they were. Once the command
has started, the exit status is its own, 128 + N when signal N killed it. When the command ends, however it ends, every lease the run was granted goes back, and its
device is shut down unless `--no-shutdown` is given. A wrapper killed with `SIGKILL` gives nothing
back: the next `acquire`, `release`, `status` or `run` that reaches the store reaps its leases once
its pid is gone, or, when its start time could not be read, once `--ttl` seconds (600 by default)
pass after its last renewal. An Android lease whose emulator may still be running is the exception:
`status` and `converge` leave it as it is, and the next `acquire`, `release`, `run`,
`robolease-admin reap` or `robolease-admin release --force` stops its emulator and then removes it.
An Android lease the run was still starting is not reaped when its pid is gone: it waits until its
start is more than 300 seconds old. A start that recorded no emulator is then finished by one of
those commands, never by `status` or `converge`: it asks the slot's adb server for the AVD on the
lease's serial and sends `emu kill` only when that is the row's AVD, signalling no process; the slot's
adb server is then stopped, as at the end of every lease.

Without `--wait`, `run` and `acquire` exit 3 at once when too few pool devices are free. With
`--wait SECONDS` they join a queue in the store instead and try again about once a second, until
they are granted or SECONDS pass, then exit 3. The queue is first come, first served: a request is
granted only from free devices whose runtime no request queued ahead of it wants, and a request
with no `--wait` stands behind every queued one. So a request can be refused while a device is
free; its message counts the queued requests ahead of it that want those devices, and `status` lists them under `waiting`.
A queued request holds back only devices of its own kind; an Android request's place in the queue
records no runtime.

`robolease acquire --inherit` takes over the held leases of other owners that record the same pid
and start time as its own `--owner-pid`, rewriting only their owner, before the request is decided,
and the takeover is saved whatever `acquire` then answers, a refusal included; it then goes on as
for any owner, so it renews and prints the lowest-slot one that `--runtime` allows. It needs an
`--owner-pid` other than 0, else exit 2, and when that pid's start time cannot be read it takes over
nothing. `robolease release --keep-pid-evidence` gives back only those of the leases `--owner` and
`--slot` choose that record no pid; each one that records a pid stays held, its device not shut
down, whether or not that pid is alive.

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
`--added <range>` scans the lines and paths each commit of that range added, a merge's being those
new against every parent, and names each hit by the commit's short id, so a line a later commit
deleted is still found. It prints `deny-list: <n> entries` or `deny-list: none` first, then one line per hit, and exits 0
when clean, 1 with hits, and 2 on a usage error or an unknown range. Beyond its built-in rules it
reads a local deny-list, one string per line, from the file `ROBOLEASE_DENYLIST` names, else from
`info/personal-denylist` in the git common directory. That file is never committed. The check is a
tripwire, not a review: an invented example is still your job.

## Commits

Subject `<area>: <what changed>`, lowercase, no period, e.g. `tests: the runner`. The body says
why.
