# RoboLease

RoboLease leases iOS simulators, Android emulators, and physical iPhones, iPads, and Android phones
to whoever asks for one: a coding agent's session, a script or test runner, or a person. A lease is
exclusive: no two owners hold the same device at once.

It is two commands for macOS that need Python 3.9 or newer and nothing outside its standard library:

- `robolease` takes and gives back leases, and runs a command with a device leased to it.
- `robolease-admin` is the maintainer's: it creates the pool's simulators, reserves slots, and
  takes leases back by force.

## Install

From a checkout pinned to a release tag, which runs with `/usr/bin/python3`:

```sh
git clone --branch v0.1.0 https://github.com/AJschoons/robolease
export PATH="$PWD/robolease/bin:$PATH"
```

[`docs/install.md`](docs/install.md) has the other two ways, `pipx` and Homebrew, and what each
leaves out.

## A first lease

The pool is declared in a JSON file, the spec, at `~/.config/robolease/pool.json` unless
`ROBOLEASE_SPEC` or `--spec` names another. This one declares two simulators, slots 1 and 2. Use
a model and a runtime installed on your Mac: `xcrun simctl list devicetypes` and
`xcrun simctl list runtimes` list them, and `robolease-admin init --prefix TEXT` writes a spec with a
row for each simulator the Mac already has named `TEXT <n>`
([`docs/cli.md`](docs/cli.md#robolease-admin-init)).

```sh
mkdir -p ~/.config/robolease
cat > ~/.config/robolease/pool.json <<'EOF'
{"schema": 1, "default_runtime": "iOS 27.2",
 "devices": [
   {"slot": 1, "kind": "ios-simulator", "name": "Pool Sim 1", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"},
   {"slot": 2, "kind": "ios-simulator", "name": "Pool Sim 2", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"}
 ]}
EOF
```

`converge` makes the simulators match the spec. Without `--apply` it prints what it would create
and creates nothing; with it, it creates them. `status` then lists both slots, ending `2 of 2 slots free`.

```sh
robolease-admin converge
robolease-admin converge --apply
robolease status
```

`acquire` leases a free device to an owner, a name you choose of up to 128 letters, digits, `.`,
`_`, `:`, and `-`, and prints the lease as one line of JSON with its `device_id`, `slot`, `name`,
and `runtime`. Name the device by that `device_id`, for
example `xcodebuild -destination id=<device_id>`.

```sh
robolease acquire --owner my-script
```

`release` gives the owner's leases back and shuts their simulators down. A lease taken this way
that is never released is reaped once 12 hours have passed since it was last renewed.

```sh
robolease release --owner my-script
robolease status
```

`run` does all three around one command: it leases a device, gives the command its id in
`ROBOLEASE_DEVICE_ID`, and gives the device back when the command ends, exiting with the command's
own exit status.

```sh
robolease run -- sh -c 'echo "leased $ROBOLEASE_DEVICE_ID"'
```

`robolease rules` prints the rules an agent follows with a leased device.

## Agents

By default, the Claude Code adapter leases a simulator to a session at the session's first simulator command
and gives it back when the session ends. Its guard refuses a command aimed at a device the session
does not hold. [`adapters/claude-code/README.md`](adapters/claude-code/README.md) is its page.

## What a lease is not

A lease is an agreement between the tools that ask for one. It is not access control: nothing
stops a process that ignores it, and the guard reads only the commands the harness shows it.
[`docs/limits.md`](docs/limits.md) lists the rest of what RoboLease does not do and what was never
run.

## More

- [`docs/install.md`](docs/install.md): the three ways to install, and where the Claude Code adapter
  comes from.
- [`docs/spec.md`](docs/spec.md): the pool spec, every key of every kind of row.
- [`docs/cli.md`](docs/cli.md): both commands, every verb and option, the exit codes, and the
  environment.
- [`docs/physical-devices.md`](docs/physical-devices.md): leasing iPhones, iPads, and Android phones
  and tablets.
- [`docs/android.md`](docs/android.md): Android emulators, and what was run on a real machine.
- [`docs/orchestrators.md`](docs/orchestrators.md): several agent sessions building and testing on
  one Mac at once, naming each job's owner, and leases that outlive the process that took them.
- [`docs/writing-an-adapter.md`](docs/writing-an-adapter.md): connecting another harness to
  RoboLease.
- [`docs/limits.md`](docs/limits.md): what RoboLease does not do, and what was never run.
- [`CHANGELOG.md`](CHANGELOG.md): what each release changed.
- [`AGENTS.md`](AGENTS.md): the rules for changing this repository.

RoboLease is released under the MIT License; see [`LICENSE`](LICENSE).
