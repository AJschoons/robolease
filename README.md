<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg"><img src="assets/logo-light.svg" width="160" height="160" alt="The RoboLease maker's mark: a robot's head inside a double-ringed seal that reads ROBOLEASE"></picture></p>

**A simulator pool for AI coding agents.** Run several agents on one Mac, each on its own simulator,
and keep your own simulators out of their hands.

<picture><source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg"><img src="assets/hero-light.svg" alt="A blueprint of one Mac's pool: a robot at a lending desk hands tagged simulators and devices from the pool to agent sessions, and each is given back when done."></picture>

You have three agents going on three branches, and they all reach for the booted iPhone. One
reinstalls the app in the middle of another's UI test. Another shuts the simulator down and erases
it. The third screenshots a screen that isn't its own. And the simulator you had open for debugging
is now running an agent's build.

RoboLease gives agents a pool of their own. Each agent leases a simulator, works on it alone, and
gives it back when it's done. Every agent follows the same rules, and `robolease rules` prints them.
The pool can also hold Android emulators and real iPhones, iPads, and Android phones.

With the Claude Code adapter, a guard checks each shell command before it runs and blocks the ones
aimed at a simulator the agent doesn't hold, including yours.
[It's a guardrail, not a lock](#what-a-lease-is-not): a script, or a command tucked inside a loop or
a wrapper, can still get through.

## Install

RoboLease is two commands for macOS, `robolease` and `robolease-admin`, and needs Python 3.9 or
newer.

```sh
brew install ajschoons/tap/robolease
```

[`docs/install.md`](docs/install.md) has the other two ways, `pipx` and a checkout pinned to the
release tag. The checkout runs as it is, with the system's `/usr/bin/python3`.

## Quick start

The pool is declared in a JSON file, the spec. This one declares one simulator. Use a model and a
runtime your Mac has: `xcrun simctl list devicetypes` and `xcrun simctl list runtimes` list them.

```sh
mkdir -p ~/.config/robolease
cat > ~/.config/robolease/pool.json <<'EOF'
{"schema": 1, "default_runtime": "iOS 27.2",
 "devices": [{"slot": 1, "kind": "ios-simulator", "name": "Pool Sim 1", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"}]}
EOF
```

`converge` prints what it would create, and with `--apply` creates it. `run` leases the simulator to
one command, gives it the id in `ROBOLEASE_DEVICE_ID`, and gives the device back when it ends.

```sh
robolease-admin converge
robolease-admin converge --apply
robolease status
robolease run -- sh -c 'echo "leased $ROBOLEASE_DEVICE_ID"'
```

[`docs/cli.md`](docs/cli.md) covers `acquire`, `release`, and every other verb.

## Agents

Using Claude Code? [The adapter's page](adapters/claude-code/README.md) covers installing it, what
each session gets, and how the guard works. For any other coding agent,
[`docs/agents.md`](docs/agents.md) has two skills and a prompt that sets RoboLease up.

## What a lease is not

A lease is an agreement between the tools that ask for one. It is not access control: nothing
stops a process that ignores it, and the guard reads only the commands the harness shows it.
[`docs/limits.md`](docs/limits.md) lists the rest of what RoboLease does not do and what was never
run.

## Documentation

| Page | What it answers |
|---|---|
| [`docs/install.md`](docs/install.md) | The three ways to install, and where the Claude Code adapter comes from |
| [`docs/spec.md`](docs/spec.md) | The pool spec, every key of every kind of row |
| [`docs/cli.md`](docs/cli.md) | Both commands, every verb and option, the exit codes, and the environment |
| [`docs/physical-devices.md`](docs/physical-devices.md) | Leasing iPhones, iPads, and Android phones and tablets |
| [`docs/android.md`](docs/android.md) | Android emulators, and what was run on a real machine |
| [`docs/orchestrators.md`](docs/orchestrators.md) | Several agent sessions building and testing on one Mac at once, naming each job's owner, and leases that outlive the process that took them |
| [`docs/agents.md`](docs/agents.md) | Skills for any coding agent, and a prompt that sets RoboLease up |
| [`docs/writing-an-adapter.md`](docs/writing-an-adapter.md) | Connecting another harness to RoboLease |
| [`docs/limits.md`](docs/limits.md) | What RoboLease does not do, and what was never run |
| [`SECURITY.md`](SECURITY.md) | Reporting a vulnerability, checking signatures, and what RoboLease runs and touches |
| [`CHANGELOG.md`](CHANGELOG.md) | What each release changed |
| [`AGENTS.md`](AGENTS.md) | The rules for changing this repository |

RoboLease is released under the MIT License; see [`LICENSE`](LICENSE).
