# Android

RoboLease leases Android emulators, as `android-emulator` rows, and physical Android phones and
tablets, as `android-device` rows. [`physical-devices.md`](physical-devices.md) covers the phones;
this page covers the emulators. [`spec.md`](spec.md#android-emulator) gives an emulator row's keys.

## What was run on a real machine

On one Mac, emulator slots were created by `robolease-admin converge --apply` from an installed
`arm64-v8a` system image and leased with `--kind android-emulator`, by `acquire` and by `run`; and a
phone was leased with `--kind android-device` and with `--slot`. [`limits.md`](limits.md) says what
was not run.

## The SDK and the AVDs

An emulator row names an AVD. Its slot's device is that AVD when `<name>.ini` is a file in the AVD
home: `ANDROID_AVD_HOME` when it is set and not empty, else `$ANDROID_USER_HOME/avd`, else
`~/.android/avd`. The tools are `emulator/emulator` and `platform-tools/adb` under the SDK:
`ANDROID_HOME`, else `ANDROID_SDK_ROOT`, else `~/Library/Android/sdk`.

A row with a `system_image` gets its AVD from `robolease-admin converge --apply` when it has none,
if the image is installed and its last part is `arm64-v8a` or `x86_64`; otherwise converge prints
the row as skipped. `converge` never deletes or edits an AVD that exists, and
`converge --check` exits 0 for an AVD made from another image than its row's `system_image`: check
an AVD's image yourself when it matters.

A spec whose rows are all emulators still needs `default_runtime`, the runtime a simulator request
gets, though it has no simulator.

## A lease starts the emulator

`acquire --kind android-emulator` and `run --kind android-emulator` lease an emulator slot and
start its emulator, headless, behind the row's own adb server on its `adb_server_port`, then wait
until the emulator is usable. `--slot N` on an emulator slot does the same; a request with neither
`--kind` nor `--slot` never gets an emulator. The emulator's output goes
to `emulator-slot-<N>.log` in the state directory.

The lease carries `serial`, `emulator-<console_port>`, and `adb_server_port`. Reach the emulator only
as `adb -P <adb_server_port> -s <serial>`. `run` sets `ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT`
for its command, so a bare `adb` in that command reaches the leased emulator. Never run
`adb kill-server` or `adb shell reboot -p`, and never use another serial: other consumers use
emulators on the same machine.

When the lease is released, when `run`'s command ends, or when a reap takes the lease back, its
emulator is stopped, and its snapshot is saved first when the start had finished. So `--no-shutdown` is refused for an emulator lease.

A start that fails is exit 6: the emulator it launched is killed, and no lease of the request is
left. `--wait` does not retry it. The message names the slot's log when the emulator was launched.

## The sandbox

An emulator was seen not to start from a sandboxed shell, on one Mac: `acquire` there is exit 6. An
agent whose shell is sandboxed asks a person to run the command outside the sandbox and does not
retry it inside. On that Mac, a Claude Code session whose settings exclude `robolease acquire` from the
sandbox leased and started an emulator, and a `release` from inside the sandbox stopped it.

## The Claude Code adapter's guard

On a machine whose `robolease status` shows an Android slot, the Claude Code adapter's guard judges
`adb` and `emulator` commands against the leases the session holds. It is not access control: it reads only the commands Claude Code shows
it. [`adapters/claude-code/README.md`](../adapters/claude-code/README.md#the-guard) gives its rules.
