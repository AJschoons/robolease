# The pool spec

The spec is the JSON file that declares a machine's pool: one row per slot, each naming one device.
Every command that reads it takes it from `--spec PATH`, else from the file `ROBOLEASE_SPEC` names, else from
`~/.config/robolease/pool.json`. [`cli.md`](cli.md) is the reference for the commands that read it.

## The file

```json
{"schema": 1, "default_runtime": "iOS 27.2", "bloat_gb": 10,
 "devices": [
   {"slot": 1, "kind": "ios-simulator", "name": "Pool Sim 1", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"},
   {"slot": 2, "kind": "ios-simulator", "name": "Pool Sim 2", "model": "iPhone 17 Pro", "runtime": "iOS 27.2",
    "on_request": true}
 ]}
```

| Key | Required | Value |
|---|---|---|
| `schema` | yes | `1` |
| `default_runtime` | yes | A runtime's name, such as `iOS 27.2`: the runtime a simulator request gets when it names none. A spec with no simulator row still needs it |
| `devices` | yes | The rows, a list. Their order in the file does not matter: every command works in slot order |
| `bloat_gb` | no | A number greater than 0. `robolease-admin converge` then lists each pool simulator whose folder holds more than that many gigabytes (10⁹ bytes) |

## A row

Every row has `slot`, `kind` and `name`:

- `slot` is a whole number of 1 or more, on one row only.
- `kind` is one of `ios-simulator`, `ios-device`, `android-emulator` and `android-device`.
- `name` is on one row only, compared exactly, case included.

What else a row carries depends on its kind. A row that carries a key its kind refuses does not
load.

| Kind | Also requires | May carry | Refuses |
|---|---|---|---|
| `ios-simulator` | `model`, `runtime` | `runtime_id`, `on_request` | `udid`, `serial`, `console_port`, `adb_server_port`, `system_image` |
| `ios-device` | `udid` | | `model`, `runtime`, `runtime_id`, `on_request`, `serial`, `console_port`, `adb_server_port`, `system_image` |
| `android-emulator` | `console_port`, `adb_server_port` | `system_image`, `on_request` | `model`, `runtime`, `runtime_id`, `udid`, `serial` |
| `android-device` | `serial` | | `model`, `runtime`, `runtime_id`, `udid`, `on_request`, `console_port`, `adb_server_port`, `system_image` |

### `ios-simulator`

```json
{"slot": 1, "kind": "ios-simulator", "name": "Pool Sim 1", "model": "iPhone 17 Pro", "runtime": "iOS 27.2",
 "runtime_id": "com.apple.CoreSimulator.SimRuntime.iOS-27-2"}
```

A listed simulator is the row's device when it is available and its name, its model and its runtime's
name each equal the row's `name`, `model` and `runtime`. `name`, `model` and `runtime` are each
text that is not empty. `runtime_id`, a runtime's identifier of 1 to 128 characters from
`A-Z a-z 0-9 . _ -`, also requires the device to be on that runtime: it is how a row chooses between
two installed runtimes that carry one name.

A simulator or emulator slot is `missing` when no listed device matches it, and `ambiguous` when
more than one does. Neither is leased.

### `ios-device`

```json
{"slot": 20, "kind": "ios-device", "name": "Test iPhone", "udid": "00000000-0000-0000-0000-000000000001"}
```

A physical device, such as an iPhone or iPad. `udid` is 1 to 64 characters from `A-Z a-z 0-9 -`,
and on one row only, letter case aside. The row's device is the physical device of that UDID in
the device listing (`xcrun devicectl list devices`), compared letter case aside. It is usable when it is paired, its
developer mode is on and it is connected; otherwise `status` gives the first of `not paired`,
`developer mode off` and `not connected` that applies, or `device service unreachable` when the
listing cannot be read.

### `android-emulator`

```json
{"slot": 11, "kind": "android-emulator", "name": "Example_AVD_1", "console_port": 5600, "adb_server_port": 5701,
 "system_image": "android-37.0/google_apis_playstore/arm64-v8a"}
```

- `name` is an AVD's name: 1 to 64 characters from `A-Z a-z 0-9 . _ -`. The row's device is that
  AVD when `<name>.ini` is a regular file in the AVD home: `ANDROID_AVD_HOME` when it is set and not
  empty, else `$ANDROID_USER_HOME/avd`, else `~/.android/avd`.
- `console_port` is an even number from 5600 to 5682; the lease's serial is `emulator-<console_port>`.
- `adb_server_port` is the port of the adb server the row's emulator answers to: from 1024 to 65535,
  but not 5037 and not from 5554 to 5683.
- Each port is on one row only.
- `system_image` is the image's folder under the SDK's `system-images/`: three parts joined by `/`,
  each 1 to 64 characters from `A-Z a-z 0-9 . _ -` and none `.` or `..`. With it,
  `robolease-admin converge --apply` creates the row's AVD when there is none, if that image is
  installed and its last part is `arm64-v8a` or `x86_64`; otherwise converge prints the row as
  skipped. Converge never edits an existing AVD, and `converge --check` exits 0 for an AVD made from
  another image than the row's.

The SDK is `ANDROID_HOME`, else `ANDROID_SDK_ROOT`, else `~/Library/Android/sdk`.

### `android-device`

```json
{"slot": 30, "kind": "android-device", "name": "Example Phone", "serial": "EXAMPLE0SERIAL1"}
```

A physical device on adb, such as an Android phone or tablet. `serial` is 1 to 64 characters from `A-Z a-z 0-9`, on one row
only, compared exactly. The row's device is the one of that serial on the machine's default adb
server, on port 5037. It is usable in adb's `device` state; otherwise `status` gives
`not authorized`, `offline`, `not ready` or `not connected`, or `adb server unreachable` when that
server cannot be read.

## Slots leased only on request

`on_request` is `true` or `false`, `false` when absent, on an `ios-simulator` or `android-emulator`
row. A slot marked `true` is leased only by asking for its number, `--slot N`: a bare `acquire`, a
bare `run`, `--kind` and a session's start never get one. `status` shows such a slot with the words
`on request`, and `status --json` gives its entry `"on_request": true`.

Physical devices are leased only on request whatever the row says: an `ios-device` or
`android-device` slot is leased by `--slot N` or by `--kind` naming its kind, never by a bare
request.

## A spec that does not load

A spec that breaks any rule above makes every command that reads it exit 5, with a message naming
the file and what is wrong, and leaves the file as it was. Two rows with one name, for example:

```sh
cat > two-names.json <<'EOF'
{"schema": 1, "default_runtime": "iOS 27.2",
 "devices": [
   {"slot": 1, "kind": "ios-simulator", "name": "Pool Sim", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"},
   {"slot": 2, "kind": "ios-simulator", "name": "Pool Sim", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"}
 ]}
EOF
robolease status --spec two-names.json
```

With no file at the spec's path, `acquire`, `run` (but `run --devices 0`) and `status` exit 4, and
`robolease-admin init` writes a starter spec there.
