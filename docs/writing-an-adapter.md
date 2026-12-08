# Writing an adapter

An adapter connects a harness, the program an agent runs in, to RoboLease: it leases a device when
a session needs one, tells the agent the device's id, and gives the device back when the session
ends. This repository has one, for Claude Code, in `adapters/claude-code/`
([its page](../adapters/claude-code/README.md)). This page is for writing another.

## Reach RoboLease only through its commands

Run `robolease` from `PATH` as a subprocess, and read what it prints. Do not import its Python
package, and do not read or write its lease store: the commands are the interface, and
[`cli.md`](cli.md) is their reference. An adapter's hooks should end successfully whatever
`robolease` does, so a missing or failing `robolease` never stops the harness. The Claude Code
adapter's hooks exit 0 in every case.

## Lease

```
robolease acquire --owner <session id> --owner-pid <pid> --cwd <folder>
```

- **The owner** is the session's id, when it is 1 to 128 characters from `A-Z a-z 0-9 . _ : -`.
  It is what `release --owner` and `status` use to find the session's leases.
- **The pid** is the session's own long-lived process, never the hook's: a hook exits as soon as
  it has run, and a lease that records it would be reaped at once. The Claude Code adapter walks up
  the hook's parent processes, with `ps`, to the harness's process. When no such process is found,
  leave `--owner-pid` out: the lease then lives on a time limit, `--ttl`, 12 hours by default since
  its last renewal.
- **The folder** is the session's working folder; `status` shows its last part.

`acquire` prints the lease as one line of JSON ([`cli.md`](cli.md#robolease-acquire) gives every
key). On exit 3 no device is free: tell the agent to use none and to tell the person. On exit 4
the machine has no pool, and on 5 a file RoboLease reads is broken; on 6 an emulator did not start.
[`cli.md`](cli.md#exit-codes) lists every code.

Lease when the session first needs a device rather than at its start, when the harness lets you see
that moment: a session that never touches a device then holds none. The Claude Code adapter does this
in its guard.

## Tell the agent, safely

Whatever the adapter puts before the agent, the agent may act on. An owner or a folder in `status`
is text another session chose, and a device's name is whatever the spec says. Put before the agent
only fixed text and lease fields checked against their forms: the Claude Code adapter checks the
device id against `A-Z a-z 0-9 -`, 1 to 64 characters, the owner against the owner's form above,
the runtime and the device's name before it shows them. Point the agent at `robolease rules`, which prints the rules for using a
leased device and names no harness.

To learn what a session holds, read `robolease status --json` and match each slot's `owner`.

## Give it back

```
robolease release --owner <session id>
```

Run it when the session ends, without making the harness wait on it: the Claude Code adapter starts
it and waits at most one second. A session that is killed runs no end-of-session hook, so
`release` is a quick return, not the guarantee. What returns a dead session's devices is reaping:
the next `acquire`, `release`, `status` or `run` reaps a lease whose recorded process is gone, or
whose time limit has passed. A `release` killed partway leaves its lease `releasing`, and a later
`acquire`, `run` or `release` finishes it ([`cli.md`](cli.md#waiting-renewing-and-reaping)).

When the harness restarts a session in the same process under a new id, give back only the leases
that record no process, with `release --owner <old id> --keep-pid-evidence`, and take the rest over
under the new id with `acquire --owner <new id> --owner-pid <pid> --inherit`
([`orchestrators.md`](orchestrators.md#a-lease-that-outlives-the-process-that-took-it)).

## A guard is optional

A lease is an agreement between the tools that ask for one. The Claude Code adapter adds a guard, a
hook that refuses a shell command aimed at a device the session does not hold. It is not access
control: it sees only the commands the harness shows it.

## The commands together

An adapter's three calls, for a session `example-session` in the current folder, on a pool with a
free simulator:

```sh
robolease acquire --owner example-session --cwd "$PWD" > lease.json
robolease status --json > status.json
robolease release --owner example-session
```

`lease.json` holds the lease, owned by `example-session`; `status.json` shows its slot with that
owner; `release` gives the device back and shuts it down.
