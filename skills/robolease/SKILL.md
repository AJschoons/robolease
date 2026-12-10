---
name: robolease
description: Lease an iOS simulator, an Android emulator or a physical device from this Mac's RoboLease pool before using it, and give it back after. Use before aiming any tool at a simulator, an emulator or a device, to boot, build, test, install, screenshot or run adb.
---

# RoboLease

Every agent on this Mac shares its simulators, emulators and devices through a RoboLease pool. Use a
device only while the pool leases it to you, and give it back when the task is done with it.

## First, the rules

```sh
robolease rules
```

Run it before you lease, use or give back a device, and follow what it prints. It covers every kind
of device the pool holds. Where it and this file differ, `robolease rules` is right.

In Claude Code, the RoboLease plugin brings its own skill: when the plugin is installed, follow that
one instead of this file. It is installed when the session's context holds a `## RoboLease:` block,
a command was refused with `RoboLease refused this command`, or the person says so. In Claude Code
with no sign either way, ask the person before you lease: the plugin leases a session its own
simulator, so a second lease of yours would hold a device nobody uses.

## Your owner name

Every lease has an owner, and every `acquire` and `release` names it.

- When `ROBOLEASE_OWNER` is set, it is your owner, and it stands in for `--owner`.
- Otherwise choose one now and write it out as `--owner <owner>` on every call: 1 to 128
  characters from `A-Z a-z 0-9 . _ : -`, such as `agent-` and a few words for the task. Choose one
  no other agent on this Mac would: asking again as the same owner renews the same lease, so two
  agents under one name share it.

Keep the same owner for the whole task: `release --owner` gives back the leases that owner holds.

## A device for one command

`robolease run` leases a simulator to one command and gives it back when the command ends. The
command finds the device's id in `ROBOLEASE_DEVICE_ID`, so put it inside `sh -c '…'`, in single
quotes, for the variable to be read inside the run:

```
robolease run -- sh -c 'xcodebuild test -scheme <scheme> -destination "id=$ROBOLEASE_DEVICE_ID"'
```

`run` names its own owner, so it takes no `--owner`.

## A device across several commands

```
robolease acquire --owner <owner>
```

It prints the lease as one line of JSON. Aim every tool at the device it names, written out, as
`robolease rules` says for that kind of device. Running the same line again renews the lease. For an
Android emulator or a physical device, `robolease rules` gives the `--kind` to ask for.

Give the device back as soon as the task is done with it:

```
robolease release --owner <owner>
```

A lease you leave behind keeps the device from every other agent until 12 hours after its last
renewal.

## Commands that are not yours

`robolease-admin` is the person's command: when a task needs it, hand them the line to run.

## When `acquire` or `run` exits non-zero

Use only a device you hold, and tell the person what the message said. `robolease rules` says
what each exit status means.
