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
  not hold. When the task needs one, get it by hand as `robolease rules` says, with this session as
  the owner: `robolease acquire --owner "$ROBOLEASE_OWNER"`, then aim every tool at the
  `device_id` it prints. When `$ROBOLEASE_OWNER` is empty, or `acquire` exits non-zero, tell the
  person.

`robolease rules` prints the rules for using a leased device, getting one by hand, and giving it
back. Run it before doing any of those.
