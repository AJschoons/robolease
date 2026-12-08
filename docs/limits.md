# Limits

What RoboLease does not do, and what was never run. A statement here about a platform is what was
seen on one Mac, not what Apple or Google documents.

## What a lease does not do

- **Leasing is cooperative.** A lease keeps other RoboLease users off a device; nothing stops a
  process that ignores it. The [Claude Code adapter](../adapters/claude-code/README.md)'s guard reads
  only the commands Claude Code routes through it, so a script or another tool reaches a device
  unseen, and so do the forms of a command it reads but does not judge. Among the commands it does not refuse are
  `adb -P <port> -s <serial> shell ' ' reboot` and `shell '' reboot` in the same form, for a held
  Android phone.
- **The guard does not judge a command inside a loop or a conditional, behind a wrapper, or named by
  a variable.** For a session that does not hold the simulator, the guard refuses
  `xcrun simctl boot <udid>` and allows each of `for d in 1; do xcrun simctl boot <udid>; done`,
  `if true; then xcrun simctl boot <udid>; fi`, `nice xcrun simctl boot <udid>`,
  `timeout 5 xcrun simctl boot <udid>` and `T=xcrun; $T simctl boot <udid>`, where a shell variable
  holds the tool's name.
- **State carries from one holder to the next.** RoboLease does not reset a device between leases,
  so an app or a file one holder left is there for the next.
- **`--wait` has no cap.** A batch of requests that each wait, such as the shards of one test run,
  can between them hold most of the pool: nothing caps what waiting requests take.
- **A physical device is leased, never managed.** RoboLease cannot create, erase, boot or shut down
  hardware.
- **An older `robolease` leaves alone what it does not know.** It reads a lease store holding a
  lease of a kind it does not know and keeps that lease: it never grants its slot, reaps it, or
  gives it back when its owner releases.
  A spec row of a kind it does not know is still exit 5, and so is a store, or an entry in one,
  whose `schema` it does not know; `robolease-admin repair` leaves such a store as it is. An entry of
  a kind it knows, with `schema` 1, that a newer version changed so that it is no longer in the
  version-1 shape is exit 5 too, and `robolease-admin repair --apply` sets it aside.

## Simulators

- Several `xcrun simctl` calls at once were said to crash CoreSimulatorService. That was not seen on
  Xcode 27.2, with each caller on its own leased simulator. Several callers on one simulator at
  once were not tried.
- [`orchestrators.md`](orchestrators.md) gives what running builds and tests at once was seen to
  need, and what it did not try. Beyond its "Not tested" list: tests ran beside a build in only a
  few rounds, the small project's tests beside the full app's build; and every session in those
  runs was a process that one script started, never an agent session a harness ran.

## iPhones and iPads

- Only iPhones were leased on a real machine; an iPad was not tried.
- Never measured: a device with Developer Mode off, one that does not trust the Mac, re-pairing, a
  passcode-locked device, a device connected only by cable being unplugged while held, and whether
  the lock-state call wakes a sleeping device paired over the network. The reasons `not paired` and
  `developer mode off` rest on fields of `devicectl`'s listing never seen in those states.
- For a physical iPhone or iPad, the Claude Code adapter's guard judges `devicectl` and
  `xcodebuild` only. Other tools that reach a physical device are not judged.
- Which sandbox settings would let `devicectl` run in a sandboxed shell is untested.

## Android

- A spec whose rows are all emulators still needs `default_runtime`.
- `robolease-admin converge --check` exits 0 for an AVD made from another image than its row's
  `system_image`.
- A phone on a second adb server, on any port but 5037, was never tried.
- A phone's wireless-debugging name cannot be declared: a row's `serial` is letters and digits, and
  the name seen for wireless debugging is not. With wireless debugging on beside a cable, the phone
  was seen listed under both, and its slot stayed on its cable serial. A phone reached only over
  wireless debugging was not tried.
- Installing, launching and stopping an app on a held phone were never run.
- Only an Android phone was leased on a real machine; an Android tablet was not tried.
- A sandboxed shell read the adb server's device list on one Mac; other sandbox settings were not
  tried.
