---
name: robolease
description: Which iOS simulator, Android emulator or Android phone this session may use, and what to do when it has none. Use before aiming any tool at an iOS simulator, an Android emulator or an Android phone, to boot, build, test or run adb.
---

# RoboLease

Simulators on this machine are shared by every session through a pool. A session usually starts
holding none, with no RoboLease context block, and is leased one when it first aims `xcrun simctl`,
`xcodebuild` or the simulator tool at a simulator.

**No RoboLease context block** is the usual start. When the task needs a simulator, lease it first:
`robolease acquire --owner "$ROBOLEASE_OWNER"` prints the `device_id` it leased to this session.
Aim every tool at that id, written out: as the device argument of `xcrun simctl`, and as
`-destination id=<id>` for `xcodebuild`. `$ROBOLEASE_DEVICE_ID` is not set for that device, so
write the id out. A session that skips that step has its first simulator command refused once, and
the refusal names the device id RoboLease has just leased to it: run the command again with that id.

A context block, when there is one:

- **`RoboLease: this session holds an iOS simulator`:** the block names the device and gives its
  id; aim every tool at that id. The same id may be in `$ROBOLEASE_DEVICE_ID`, but that variable
  may be missing; the context block is the source to trust.
- **`RoboLease: no iOS simulator for this session`:** no pool device was free. Use no simulator,
  and tell the person.

**A refusal that names a device** this session holds, or has just been leased: aim the command at
that id (one of them, when it names several) and run it again. **A refusal that says the pool had
no simulator to lease:** use no simulator, and tell the person. Another simulator command later
asks for one again.

**When nothing leases for you:** a refusal that names the `acquire` line, with no device leased,
means RoboLease leased this session nothing.
`ROBOLEASE_GUARD=off` for the session means nothing refuses or leases, so a simulator command runs
on whatever it names. In either case use no simulator you do not hold, and when the task needs
one, get it by hand as `robolease rules` says. For
one command, `robolease run -- <command>` leases a device to it and gives the device back when the
command ends. For a device kept across commands, `robolease acquire --owner "$ROBOLEASE_OWNER"`
leases one to this session; aim every tool at the `device_id` it prints. When `$ROBOLEASE_OWNER` is
empty, or `acquire` or `run` exits 3 or 4, tell the person.

`robolease rules` prints the rules for using a leased device, getting one by hand, and giving it
back. Run it before doing any of those.

## Slots by number

`--slot <N>` on `acquire` or `run` leases slot N alone. A slot the pool marks on request is leased
only that way: session start, the guard, a bare `acquire` and a bare `run` never get one. Lease by slot only
when the project's instructions or the person name the slot. Exit 3 from a request without
`--slot` is never a reason to try `--slot`.

## Physical iPhones and iPads

A session never gets a physical device unless it asks for one:
`robolease acquire --kind ios-device --owner "$ROBOLEASE_OWNER"` leases a free one, and
`--slot <N>` in place of `--kind ios-device` leases slot N. Lease one only when the task needs
real hardware. Aim every tool at the `device_id` the lease prints: `xcrun devicectl device … --device <id>`,
with the id written out, since the guard refuses `$ROBOLEASE_DEVICE_ID` for `devicectl`, and
`xcodebuild -destination id=<id>`.

When `acquire` exits 3 for a physical device, its message lists each slot with who holds it or
why it is unavailable (not connected, not paired, developer mode off): tell the person that.

`xcrun devicectl` was seen not to run in a sandboxed shell, nor `xcodebuild` on a project with a
package dependency; `acquire` then exits 4 and reports the device service unreachable. Tell the
person rather than retrying.

## Android emulators

A session never gets an emulator unless it asks for one:
`robolease acquire --kind android-emulator --owner "$ROBOLEASE_OWNER"` leases a free one and starts
it, and prints its `serial` and `adb_server_port`. A sandboxed shell cannot start an emulator: when
`acquire` exits 6 there, ask the person to run it outside the sandbox, and do not retry it inside.

Write every `adb` command as `adb -P <adb_server_port> -s <serial> <subcommand> …`, with both
values written out: the guard reads no `ANDROID_SERIAL` or `ANDROID_ADB_SERVER_PORT`. Run the
Android command itself as the command, or behind `env`, `time` or `sudo` given no option. A command
run by `bash`, `sh`, `zsh`, `eval` or `xargs`, or behind a wrapper given an option, such as `sudo -u`
or `env -S`, is refused when its own words name `adb`, `emulator` or `avdmanager`. A line holding
`$(…)`, a backquote, `$'`, `$"`, or a here-document other than one `cat` or `tee` only writes, is
refused whole when any word in it names one of those tools: run the Android command in a shell call
without them. Never run
`adb kill-server`, `start-server`, `reconnect`, `connect`, `disconnect`, `pair`, `emu kill`,
`reboot` or `shell reboot`, a bare `adb devices`, or `emulator` with anything but `-list-avds`,
`-version` or `-help`: the lease starts and stops the emulator.
`robolease release --owner "$ROBOLEASE_OWNER"` gives it back and stops it.

## Android phones and tablets

A session never gets a physical Android device unless it asks for one:
`robolease acquire --kind android-device --owner "$ROBOLEASE_OWNER"` leases a free one, and
`--slot <N>` in place of `--kind android-device` leases slot N. Lease one only when the task needs
real hardware. The lease prints its `serial` and `adb_server_port`: write every `adb` command as
`adb -P <adb_server_port> -s <serial> <subcommand> …`, both written out, as for an emulator. Giving
it back leaves the phone as it is, so remove what you installed before you release it.

The phone is on this machine's default adb server, on port 5037, which RoboLease never starts or
stops. Never run `adb kill-server` or `adb start-server`, nor `connect`, `disconnect`, `pair`,
`usb`, `tcpip`, `attach`, `detach`, `shell reboot`, `reboot-bootloader`, `reboot-fastboot` or `reboot`
with a mode; `reboot` alone restarts it.

When `acquire` exits 4 and its message names the adb server, that server could not be read: tell the
person, who starts it outside a sandbox. When `acquire` exits 3 for an Android phone, its message
lists each slot with who holds it or why it is unavailable (not connected, not authorized, offline,
not ready): tell the person that.

## What is refused

A command aimed at a device this session does not hold is refused before it runs: `simctl` naming
no simulator you hold, or naming `booted`, `all` or another device; `simctl` `create`, `erase` and
`delete`; `xcrun devicectl device` other than `info` naming no physical device you hold as `--device <id>`;
every `devicectl` subcommand but `list`, `help` and `device`, `manage` and `diagnose` included; `xcodebuild` aimed at a device you do not hold, or `test` with
no `-destination`; `killall Simulator`; `robolease-admin`; and, where the pool has an emulator
or phone slot, `adb` other than its four reads (`version`, `help`, `--version`, `--help`) unless
written in the form above for an emulator or phone you hold, `emulator` other than its three
reads, and `avdmanager` `create`, `delete` and `move`. The refusal names the devices you hold, the simulator it
has just leased you, or, when you hold none, the `acquire` line it prints, if any: use that. When a refusal is wrong,
tell the person.
