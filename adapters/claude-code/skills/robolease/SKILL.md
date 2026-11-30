---
name: robolease
description: Which iOS simulator this session may use, and what to do when it has none. Use before aiming any tool at an iOS simulator: boot, build, test.
---

# RoboLease

Simulators on this machine are shared by every session through a pool. A session that started
in an iOS project already holds one pool device: the session-start context block, headed
`RoboLease: this session holds an iOS simulator`, names it and gives its device id. The same id
is usually in `$ROBOLEASE_DEVICE_ID` in your shell commands, but that variable may be missing; the context block is the source to trust.

- **The context block names a device:** aim every tool at that id.
- **The context block says no device was free:** use no simulator, and tell the person.
- **There is no RoboLease context block:** the session was told of no device, because it did not
  start in an iOS project, leasing is turned off, or the lease failed. Use no simulator you do
  not hold. When the task needs one, get it by hand as `robolease rules` says. For one command,
  `robolease run -- <command>` leases a device to it and gives the device back when the command
  ends. For a device kept across commands, `robolease acquire --owner "$ROBOLEASE_OWNER"` leases
  one to this session; aim every tool at the `device_id` it prints. When `$ROBOLEASE_OWNER` is
  empty, or `acquire` or `run` exits 3 or 4, tell the person.

`robolease rules` prints the rules for using a leased device, getting one by hand, and giving it
back. Run it before doing any of those.

## Slots by number

`--slot <N>` on `acquire` or `run` leases slot N alone. A slot the pool marks on request is leased
only that way: session start, a bare `acquire` and a bare `run` never get one. Lease by slot only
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

## What is refused

A command aimed at a device this session does not hold is refused before it runs: `simctl` naming
no simulator you hold, or naming `booted`, `all` or another device; `simctl` `create`, `erase` and
`delete`; `xcrun devicectl device` other than `info` naming no physical device you hold as `--device <id>`;
every `devicectl` subcommand but `list`, `help` and `device`, `manage` and `diagnose` included; `xcodebuild` aimed at a device you do not hold, or `test` with
no `-destination`; `killall Simulator`; `robolease-admin`. The refusal names the devices you hold,
or the `acquire` line when you hold none: use that. When a refusal is wrong, tell the person.
