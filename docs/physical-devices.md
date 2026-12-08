# Physical devices

A pool can hold physical iPhones and iPads, as `ios-device` rows, and physical Android phones and
tablets, as `android-device` rows. [`spec.md`](spec.md) gives each row's keys; this page says what a
lease of one means and how to use it.

## What a lease of a physical device is

- **Leased only when asked for.** A physical device is leased only by `--kind ios-device`,
  `--kind android-device` or `--slot N`, with `acquire` or `run`. A bare `acquire`, a bare `run`,
  `--kind android-emulator` and the Claude Code adapter's session start never lease one.
- **The lease is what keeps two consumers off one device.** RoboLease cannot create, erase, boot or
  shut down hardware, and nothing stops a process that ignores the lease. On an iPhone, on one Mac,
  two test runs at once were seen not to queue: one of them failed.
- **Giving it back leaves the device as it is.** `release` does nothing to the device, with or
  without `--no-shutdown`: what the holder installed or started on it stays until the holder
  removes it.
- **A lease survives the device dropping off.** A physical device's lease is never reaped as
  vanished, so a device that reboots or is unplugged while held stays leased to its holder. It is
  reaped only when its holder is gone or its time limit passes, as any lease is
  ([`cli.md`](cli.md#waiting-renewing-and-reaping)).
- **Exit 3 says why.** When no physical device can be leased, `acquire` and `run` exit 3 and list
  the slots they considered, each with who holds it or why it is unavailable. An agent tells the
  person rather than fixing the device.
- **Leave the device's setup alone.** Never pair, unpair, rename or erase a device. For an Android
  device, never pair, connect or disconnect it, switch it to `usb` or `tcpip`, or reboot it into
  another mode.

## iPhones and iPads

The row's device is the physical device of the row's `udid` in `xcrun devicectl list devices`. Its
lease prints that UDID as `device_id`, and `run` gives it to the command as `ROBOLEASE_DEVICE_ID`.
Name the device by it: `--device <id>` for `xcrun devicectl device`, and `-destination id=<id>` for
`xcodebuild`.

`status` shows a device that cannot be used now as `unavailable`, with the reason: `not paired`,
`developer mode off`, `not connected`, or `device service unreachable` when `devicectl` did not
answer. When a device the request could take reads `not connected`, `acquire` and `run` first ask
it once for its lock state, then read the listing again. The call is meant to wake a device paired
over the network that is asleep; whether it does was never measured.

`xcrun devicectl`, and `xcodebuild` on a project with a package dependency, were seen not to run in a
sandboxed shell, on one Mac with Xcode 27.2. There `robolease status` shows each physical device that
is neither leased nor reserved as `unavailable`, `device service unreachable`, and a request for one
exits 4.

This page's commands, on a spec with one iPhone row, slot 20, and the iPhone connected:

```sh
mkdir -p ~/.config/robolease
cat > ~/.config/robolease/pool.json <<'EOF'
{"schema": 1, "default_runtime": "iOS 27.2",
 "devices": [
   {"slot": 20, "kind": "ios-device", "name": "Test iPhone", "udid": "00000000-0000-0000-0000-000000000001"}
 ]}
EOF
robolease acquire --kind ios-device --owner my-script
robolease release --owner my-script
```

`acquire` leases slot 20 and prints its UDID as `device_id`, and `release` gives it back. Without
`--kind ios-device`, the same `acquire` would exit 4: this spec has no simulator.

## Android phones and tablets

The row's device is the device of the row's `serial` on the machine's default adb server, on port
5037. RoboLease reads that server's device list over a socket and runs no `adb` itself, so it never
starts, stops or restarts the server. Write the serial as `adb devices` lists it; on the phone tried, on
one Mac, it equalled what `adb shell getprop ro.serialno` printed.

The lease carries `serial` and `adb_server_port`, which is `5037`. Reach the device only as
`adb -P 5037 -s <serial>`. `run` sets `ANDROID_SERIAL` to the serial and `ANDROID_ADB_SERVER_PORT` to
`5037` for its command.

Never run `adb kill-server` or `adb start-server`: RoboLease leaves that server to whoever started
it, and other tools on the machine may be using it.
With no server running, a request for an Android device exits 4 naming it: an agent asks the person
to start it, outside a sandbox. A sandboxed shell was seen reading the server's device list, on one
Mac.

`status` shows a device that cannot be used now as `unavailable`, with the reason: `not authorized`,
`offline`, `not ready`, `not connected`, or `adb server unreachable`.

## The Claude Code adapter's guard

The Claude Code adapter's guard refuses a `devicectl`, `xcodebuild` or `adb` command aimed at a
device the session does not hold. It is not access control: it reads only the commands Claude Code
shows it. [`adapters/claude-code/README.md`](../adapters/claude-code/README.md#the-guard) gives its
rules, and [`limits.md`](limits.md) what was never run on a real device.
