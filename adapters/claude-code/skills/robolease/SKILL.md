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

A command aimed at a device this session does not hold is refused before it runs: `simctl` naming
no device you hold, or naming `booted`, `all` or another device; `simctl` `create`, `erase` and
`delete`; `xcodebuild` aimed at a device you do not hold, or `test` with no `-destination`;
`killall Simulator`; `robolease-admin`. The refusal names the device you hold, or the `acquire`
line when you hold none: use that. When a refusal is wrong, tell the person.

`robolease rules` prints the rules for using a leased device, getting one by hand, and giving it
back. Run it before doing any of those.
