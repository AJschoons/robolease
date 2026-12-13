# The commands

RoboLease is two commands. `robolease` takes and gives back leases; any consumer may run it.
`robolease-admin` manages the pool and is the maintainer's. [`spec.md`](spec.md) is the reference
for the pool spec both commands read.

## Every command

`robolease --version` and `robolease-admin --version` print the command's name and version.
`--help` on its own prints the command's verbs; anything else that is not a verb is exit 2.

Every verb answers `--help`: it prints the verb's usage, what it does and its options, exits 0, and
reads and writes nothing. A `--help` anywhere among the verb's own arguments wins over the rest of
the line; for `run`, a `--help` after `--` belongs to the command. `-h` is a usage error, and so is
an abbreviated option.

What most verbs share:

- `--spec PATH`: the pool spec; else the file `ROBOLEASE_SPEC` names; else
  `~/.config/robolease/pool.json`.
- `--listing PATH`: a saved `xcrun simctl list -j` document to read in place of a live listing, `-`
  for standard input. Without it, a command runs `xcrun simctl list -j` itself and keeps what it
  read in the listing cache. `acquire`, `run`, `release` and `robolease-admin release` use a cache
  under five minutes old that lists a device in its place, and a listing that fails falls back to
  the cache at any age;
  `converge` and `init` use no cache.
- The lease store, the listing cache and the emulators' logs live in the state directory:
  `ROBOLEASE_STATE_DIR`, else `~/.local/state/robolease`.
- An owner is 1 to 128 characters from `A-Z a-z 0-9 . _ : -`. `--owner` names it, else
  `ROBOLEASE_OWNER`.
- Every verb but `rules`, `init`, `unreserve`, `repair` and `run --devices 0` reaps the leases whose
  holders are gone (below) when it reaches the store; a request refused for want of a pool exits
  first.

## `robolease acquire`

Leases one pool device to an owner and prints the lease as one line of JSON. Asking again as the
same owner renews the lease it holds and prints it again; a lease on a slot marked `on_request` is
renewed only by asking for its slot. An owner holding a simulator that asks with a `--runtime` its
simulator is not on moves instead: it is granted a simulator on that runtime and gives up the old
lease, whose simulator is left running. When no simulator on that runtime is free, it exits 3 and
keeps the lease it holds; with `--wait`, it first waits in the queue for one, and exits 3 when the
wait ends with none free.

```
robolease acquire [--spec PATH] [--listing PATH] [--owner OWNER] [--runtime RUNTIME] [--wait SECONDS]
                  [--cwd PATH] [--owner-pid PID] [--ttl SECONDS] [--inherit] [--kind KIND] [--slot N]
```

| Option | What it does |
|---|---|
| `--owner OWNER` | Who holds the lease. Required, here or in `ROBOLEASE_OWNER` |
| `--kind KIND` | The kind of device: `ios-simulator`, the default, `ios-device`, `android-emulator` or `android-device` |
| `--runtime RUNTIME` | A simulator whose runtime's name contains RUNTIME, letter case aside, so `7.1` matches `iOS 27.1`; else the spec's `default_runtime`. Not taken with `--slot`, or with a `--kind` other than `ios-simulator` |
| `--slot N` | Slot N alone, of whatever kind. The only way to lease a slot marked `on_request` |
| `--wait SECONDS` | When no device is free, wait in the queue up to SECONDS instead of exiting 3 |
| `--cwd PATH` | The folder the lease records; else the current one. `status` shows its last part |
| `--owner-pid PID` | The owner's process. The lease is reaped once that process is gone; when its start time cannot be read, `--ttl` applies instead. 0, the default, names none |
| `--ttl SECONDS` | With no process to watch, the lease is reaped SECONDS after its last renewal; 43200, 12 hours, by default |
| `--inherit` | First take over the held leases of other owners that record this `--owner-pid` and its start time. Needs an `--owner-pid` other than 0 |

A bare request, with no `--kind` and no `--slot`, leases a simulator, and never one on a slot marked
`on_request`. A physical device, `ios-device` or `android-device`, is leased only by its `--kind` or
its `--slot`. Lease by slot only when the project's instructions or a person name the slot: exit 3
from a request with no `--slot` is never a reason to try `--slot`. A `--slot` lease is held beside
any other lease the owner holds.

An `android-emulator` lease starts its emulator, headless, behind the row's own adb server, and
`acquire` prints the lease once the emulator is usable. A start that fails is exit 6, and no lease
is left. An emulator was seen not to start from a sandboxed shell.

**The lease it prints** is one JSON object with these keys:

| Key | Value |
|---|---|
| `schema` | `1` |
| `slot`, `kind`, `name` | The slot's row |
| `device_id` | The device's id: a simulator's UDID, a physical device's UDID or serial, an emulator's AVD name |
| `runtime` | The row's runtime; `null` for a kind with none |
| `owner` | The owner |
| `evidence` | What reaps the lease: `{"type": "pid", "pid": …, "started": …}`, or `{"type": "ttl", "seconds": …}` |
| `cwd` | The folder it records |
| `acquired_at`, `renewed_at` | Seconds since the epoch |
| `state` | `held` |
| `releasing_at` | `null` |
| `serial`, `adb_server_port` | Android leases only: reach the device as `adb -P <adb_server_port> -s <serial>` |
| `starting_at`, `emulator` | `android-emulator` leases only: `null`, and the emulator's `pid` and `started` |

## `robolease run`

Leases devices to itself, runs one command with them, and gives every lease back when the command
ends, however it ends.

```
robolease run [--spec PATH] [--listing PATH] [--devices N] [--runtime RUNTIME] [--wait SECONDS]
              [--ttl SECONDS] [--no-shutdown] [--kind KIND] [--slot N] -- command [argument ...]
```

| Option | What it does |
|---|---|
| `--devices N` | How many devices to lease, 1 by default. `0` leases none |
| `--kind KIND`, `--slot N`, `--runtime RUNTIME`, `--wait SECONDS` | As for `acquire`. `--slot` leases one device and is not taken with another `--devices` |
| `--ttl SECONDS` | When the wrapper's start time cannot be read, it renews its leases while the command runs, and they are reaped SECONDS after the last renewal; 600 by default |
| `--no-shutdown` | Leave the devices running when the command ends. Refused for `android-emulator` |

The owner is `run-<pid>`, the wrapper's process id, and its leases are reaped once that process is
gone. `--listing -` is not taken: standard input is the command's.

The command gets the leased devices in its environment, each list in slot order and joined by
commas:

| Variable | Value |
|---|---|
| `ROBOLEASE_DEVICE_IDS` | Every device id |
| `ROBOLEASE_DEVICE_ID` | The first device id |
| `ROBOLEASE_SLOTS` | Every slot number |
| `ROBOLEASE_SERIALS`, `ROBOLEASE_ADB_SERVER_PORTS` | Android leases only: every serial and adb server port |
| `ANDROID_SERIAL`, `ANDROID_ADB_SERVER_PORT` | Android leases only: the first lease's |

`run` first removes all five `ROBOLEASE_` variables above from the command's environment, so
`--devices 0` leaves none of them set. A run with no Android lease sets neither
`ROBOLEASE_SERIALS` nor `ROBOLEASE_ADB_SERVER_PORTS`, and leaves the caller's `ANDROID_` variables
as they were.

Once the command has started, `run` exits with the command's own exit status, 128 + N when signal N
killed it. `SIGINT`, `SIGTERM` and `SIGHUP` are passed on to the command. A command that is not
found is exit 127, and one that cannot be run is exit 126. A signal that arrives before the command
starts ends the run with 128 + N. Otherwise a run that does not start its command exits as `acquire`
does: 2, 3, 4, 5, 6 or 7.

```sh
robolease run -- sh -c 'echo "slot $ROBOLEASE_SLOTS"; exit 9'
```

With slot 1 leased to it, that command prints `slot 1`, and `run` exits 9.

## `robolease release`

Gives back the owner's leases.

```
robolease release [--spec PATH] [--listing PATH] [--owner OWNER] [--slot N] [--no-shutdown] [--keep-pid-evidence]
```

| Option | What it does |
|---|---|
| `--owner OWNER` | Whose leases; else `ROBOLEASE_OWNER` |
| `--slot N` | Give back slot N's lease only |
| `--no-shutdown` | Leave the simulators running. Refused for an `android-emulator` lease |
| `--keep-pid-evidence` | Give back only the leases that record no process |

A simulator is shut down, and an emulator is stopped, saving its snapshot first. A physical device
is left as it is: what its holder installed or started on it stays. A reservation stays. An owner
with no lease is exit 0, and so is a release with no spec, which gives back what the store holds.

A lease of a kind this version does not know is not given back, whatever its state:
`release` leaves it as it is, names its slot in one line on standard error, and exits 0. With
`--keep-pid-evidence`, that line is printed only for such a lease that records no process.
`robolease-admin release --force --slot N` removes it.

## `robolease status`

Shows every slot in the pool and who holds it, then `<free> of <total> slots free`.

```
robolease status [--spec PATH] [--listing PATH] [--json]
```

A slot's state is one of:

| State | Means |
|---|---|
| `free` | Its device can be leased |
| `leased` | An owner holds it |
| `starting` | Its emulator is being started for an owner |
| `releasing` | It is being given back |
| `reserved` | The maintainer reserved it (`robolease-admin reserve`) |
| `missing` | No listed device matches its row |
| `ambiguous` | More than one listed device matches its row |
| `unavailable` | A physical device that is not usable now; the line gives why |

`--json` prints one object: `schema` (`1`), `source`, `slots`, `reaped` and `waiting`. `source` is
where the simulator listing came from: `simctl`, `cache`, `flag` for `--listing`, or `none`. Each of
`slots` has `slot`, `kind`, `name`, `model`, `runtime`, `state`, `device_id`, `booted`, `owner`,
`folder` (the last part of the holder's folder), `evidence`, `note`, `reserved_at`, `serial` and
`adb_server_port`, `null` where they have no value; a physical device's has `reason` too, and a slot
marked `on_request` has `"on_request": true`. A slot held by a lease of a kind this version does
not know is `leased`, or `reserved`, `missing` or `ambiguous` as for any slot; when `leased` it shows
that lease's `owner`, `folder` and `evidence` and has `lease_kind`, the lease's kind, and its
`serial` and `adb_server_port` are `null`. Each of `reaped` has `slot`, `owner` and `reason`.
Each of `waiting` has `owner`, `devices`, `runtime`, `queued_at`, `kind` and `slot`.

`status` exits 4 when there is no spec, or when it finds none of the spec's simulators and
emulators and the spec has no physical device row.

## `robolease rules`

Prints the rules an agent follows with a leased device. It reads nothing.

## Waiting, renewing and reaping

**The queue.** With `--wait SECONDS`, a request that finds too few devices free joins a queue in the
store and tries again about once a second until it is granted or SECONDS pass, then exits 3. The
queue is first come, first served: a request is granted only free devices whose runtime no request
queued ahead of it wants, and a request with no `--wait` stands behind every queued one. So a request can be
refused while a device is free; its message counts the queued requests ahead of it. A queued request
holds back only devices of its own kind. `status` lists the queue under `waiting`.

**Reaping.** A lease is reaped, and its slot freed, for the first of these that applies: its
simulator or emulator is no longer listed while others of its kind are (`vanished`; a physical
device's lease never is); the process it records is gone (`owner-gone`); it records no process, and
its `--ttl` has passed since its last renewal (`expired`). A release cut short is reaped once it has
been releasing for more than 120 seconds (`release-abandoned`), and an emulator start once it has
been starting for more than 300 (`start-abandoned`). A release cut short whose device is still listed, a start cut short that
recorded no emulator, and any emulator lease whose emulator may still be running are finished only by `acquire`, `run`, `release`, `robolease-admin release --force` and
`robolease-admin reap`, which shut the device down or stop the emulator first; `status` and
`robolease-admin converge` leave them as they are.

## `robolease-admin converge`

Makes the pool's simulators, and its emulators' AVDs, match the spec.

```
robolease-admin converge [--spec PATH] [--apply | --check]
```

Without an option it is a dry run: it prints what it would create and delete and changes no device,
though it refreshes the listing cache and reaps. With `--apply` it creates each missing device from
its row. It deletes only a simulator that carries a row's name and does not match the row, and only
when no lease names it, it is not booted, and the row can be created again. It never touches a
simulator whose name is no row's, and never deletes or edits an existing AVD. With `bloat_gb` in
the spec, it also lists each pool simulator larger than that, with the `xcrun simctl erase` line that
would empty it. It also lists retired runtimes, each an `iOS ` runtime no row names, with the lines
that would remove one. A runtime that shares its name with a row's runtime, such as the one Xcode
ships for a single model, is listed with its identifier when that is in its form, and with no such
line. It erases and removes neither.

It exits 1 when something waits, when several devices carry a row's name, when a row's runtime name
is ambiguous or its `runtime_id` names a runtime with another name, when an AVD's files are in the
way, or when a `simctl` call or an AVD create fails. A row this Mac cannot create is printed as
skipped and leaves the exit status 0. No spec, or a `simctl` listing that fails, is exit 4.

`--check` creates, deletes and erases nothing, though it too refreshes the listing cache and reaps.
It prints nothing and exits 0 when the devices match the spec, and
otherwise prints a summary and exits 1. An oversized simulator counts as a difference; a skipped
row, a retired runtime, and an AVD made from another image than its row's `system_image` do not.

## `robolease-admin init`

Writes a starter spec at the spec's path, with `"bloat_gb": 10`, from a live listing.

```
robolease-admin init [--spec PATH] [--prefix TEXT]
```

With `--prefix TEXT`, each available simulator named `TEXT <n>`, `n` a whole number with no leading
zero, becomes slot `n`'s row, unless the row would not load, and `default_runtime` is the lowest
slot's runtime; a name several simulators carry gets no row and is named on standard error. With no
rows, `default_runtime` is the newest available iOS runtime, and `init` prints an example row when
that runtime's name is in the form a runtime name takes. A file already at the path is exit 5,
left as it was. A listing that fails, or no iOS runtime, is exit 4 and no file.

## `robolease-admin release`

Takes slot N's lease back, whoever holds it, and names who held it.

```
robolease-admin release --force --slot N [--spec PATH] [--listing PATH] [--no-shutdown]
```

`--force` and `--slot N` are both required. The lease's device is shut down unless `--no-shutdown`
is given, which is refused for an `android-emulator` slot. A slot with no lease is exit 0. A
reservation stays. A lease of a kind this version does not know is removed and no device is touched;
the command says so.

## `robolease-admin reap`

Reaps as every command does, and prints each reaped lease's slot, owner and reason.

```
robolease-admin reap [--spec PATH] [--listing PATH]
```

## `robolease-admin repair`

Names what in the lease store this version cannot read, and with `--apply` sets it aside.

```
robolease-admin repair [--apply]
```

Without `--apply` it prints one line for each entry it would set aside: its list, its place in that
list counted from 1, its slot when it has one, and why. It changes nothing and exits 5. With `--apply` it first copies
`leases.json` byte for byte to `leases.json.before-repair-<seconds>` beside it, then saves the store
without those entries, prints the copy's path and each entry set aside, and exits 0. A copy's name
that is already taken, or a copy that cannot be made, is exit 5 with the store left as it was. If
the save fails after the copy is made, `repair` removes that copy, leaves the store as it was, and
exits 5; a copy it cannot remove is named as left behind.

It sets aside a lease, ticket or reservation that is not in the shape this version reads, both leases
on a slot that two leases name, both tickets that share one value, and of two reservations on one
slot the later one. A list that is not a list is set aside whole, and so is a file that is not a JSON
object or has no `schema` it can read; the store then starts empty. It keeps every sound entry in
its place, a lease or ticket of a kind this version does not know, and a top-level key it does not
know. A device whose lease is set aside is left as it is: `repair` runs no device command.

A store, or an entry in one, whose `schema` is a whole number above 1 was written by a newer
version: `repair` leaves the store as it is, makes no copy, says so, and exits 5. A `schema` below 1
is left the same way, and the line says only that this version does not read it. With nothing to set aside, or
no store, it says so and exits 0. It reads no spec and no listing, and reaps nothing.

## `robolease-admin reserve` and `robolease-admin unreserve`

```
robolease-admin reserve --slot N [--note TEXT] [--spec PATH] [--listing PATH]
robolease-admin unreserve --slot N
```

`reserve` keeps slot N from every request until `unreserve` ends it. A reservation never expires and
nothing reaps it. `--note` is 1 to 80 characters, each from space to `~`, which `status` shows
beside the slot. A slot already reserved is exit 0, left as it was. A slot with a lease is exit 3:
`robolease-admin release --force` takes it back first. A slot the spec has no row for is exit 2, and
no spec is exit 4.

`unreserve` exits 0 whether or not the slot was reserved. It reads no spec and no listing.

## `robolease-admin skills`

Copies the agent skills this install holds into a folder, one `<name>/SKILL.md` per skill.

```
robolease-admin skills --to DIR [--replace]
```

`--to DIR` is required and has no default: it is the folder the skills are copied into. It
makes `DIR` and each skill's folder when they are missing, prints the path of each file it writes,
and exits 0. A skill whose file already holds the same bytes is left as it is, and its line says it
is unchanged. A skill file that differs, say from an older install, stops the whole copy: nothing is
written, each such file is named, and it exits 5. With `--replace` it writes over those files and
no other. A symbolic link at `DIR/<name>` or `DIR/<name>/SKILL.md`, a file where a skill's folder
goes, or a folder where its `SKILL.md` goes stops the whole copy the same way, with or without
`--replace`: it is named, nothing is written, and it exits 5. A folder it cannot make or write is
one line and exit 5, and so is an install that holds no skills. An empty `DIR`, which
`--to "$X"` gives when `X` is unset, is a usage error, exit 2, and nothing is written.

The skills come from the installed package, or from the checkout's own `skills/` when it runs from
a checkout. It copies and never links, so after an upgrade `--replace` brings the copies up to
date. It reads no spec, no store, and no listing.

## Exit codes

| Code | Means |
|---|---|
| `0` | Done |
| `1` | `robolease-admin converge` only: something is left to do, or with `--check`, differs |
| `2` | A usage error: an option the verb does not take, a value out of its form, two options that do not go together, or a slot the spec has no row for |
| `3` | No device can be leased for the request now (`acquire`, `run`); a slot with a lease (`reserve`) |
| `4` | No pool: no spec, no device of the spec listed, no row of a requested physical kind, or a device listing that cannot be read |
| `5` | A file cannot be used: the spec, the store or a listing is malformed or unreadable, or `init` or `skills` finds a file in its way. The file is left as it was. When `robolease-admin repair` can mend the store, the line names it |
| `6` | An emulator did not start (`acquire`, `run`) |
| `7` | An internal error: something went wrong that no other code names. One line names the command and the error's type |

From `run`, 7 is the wrapper's own only before its command starts or while it runs. Once the command
has ended, `run` exits with the command's status, and a command may itself exit 7; an internal error
while the leases are given back is then one line on standard error.

## Environment

| Variable | Read by | Means |
|---|---|---|
| `ROBOLEASE_SPEC` | both commands | The spec's path, when `--spec` is not given |
| `ROBOLEASE_OWNER` | `acquire`, `release` | The owner, when `--owner` is not given |
| `ROBOLEASE_STATE_DIR` | both commands | The state directory |
| `ROBOLEASE_DEBUG` | both commands | Any non-empty value, `0` included, prints an internal error's Python traceback in place of its one line |
| `ANDROID_HOME`, `ANDROID_SDK_ROOT` | a command on a spec with an `android-emulator` row | The SDK, in that order; else `~/Library/Android/sdk` |
| `ANDROID_AVD_HOME`, `ANDROID_USER_HOME` | a command on a spec with an `android-emulator` row | The AVD home, as [`spec.md`](spec.md#android-emulator) says |

`run` sets the variables in its own section for its command.
