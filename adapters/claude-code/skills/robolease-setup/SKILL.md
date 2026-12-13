---
name: robolease-setup
description: Set up RoboLease on a Mac and in a project, so coding agents lease simulators from a shared pool. Use when asked to install, set up or onboard RoboLease, to give a project's agents their own simulators, or to stop agents fighting over one simulator.
---

# Setting up RoboLease

RoboLease is two commands. Agents run `robolease` to lease a device and give it back.
`robolease-admin`, the maintainer's command, keeps the pool's simulators matching the pool spec, the
JSON file that declares them. Its `converge --apply` creates and deletes simulators on the person's
Mac.

You do the reading and the writing. **Every `robolease-admin` line waits on the person's yes**:
show them the line in a fence of its own, then run it once they agree, or wait while they run it and
tell you what it printed. Installing RoboLease and its Claude Code plugin is the person's call too.
Work through the steps in order; each ends on what shows it is done.

## 1. Check it is installed

```sh
robolease --version
```

When the command is missing, show the person the three ways to install in `docs/install.md`
(https://github.com/AJschoons/robolease/blob/v0.1.3/docs/install.md): Homebrew, `pipx`, or a checkout
pinned to the release tag. They choose, and install it themselves or ask you to. Done when
`robolease --version` prints a version.

## 2. Agree the pool with the person

```sh
xcrun simctl list devicetypes
xcrun simctl list runtimes
```

These list the models and runtimes this Mac has. Agree with the person how many simulators the pool
holds, and the model and runtime of each. Some Xcodes list two runtimes of one name, one of them for
a single model. Done when you have a model and a runtime, each as these commands print it, for every
simulator, and for a runtime whose name is listed twice, the agreed one's identifier, the last word
of its line.

## 3. Write the spec

The spec lives at `~/.config/robolease/pool.json`. When a file is already there, stop and ask the
person: it is their pool. Otherwise write it, with the agreed model and runtime in place of these:

```sh
mkdir -p ~/.config/robolease
set -o noclobber
cat > ~/.config/robolease/pool.json <<'EOF'
{"schema": 1, "default_runtime": "iOS 27.2",
 "devices": [{"slot": 1, "kind": "ios-simulator", "name": "Pool Sim 1", "model": "iPhone 17 Pro", "runtime": "iOS 27.2"}]}
EOF
set +o noclobber
```

`noclobber` makes the write fail rather than replace a file that is there, and the last line turns it
off again. Each simulator is one row: give each its own `slot`, 1, 2, 3 and so on, and its own
`name`, such as `Pool Sim 2`. A row whose runtime's name is listed twice also carries `"runtime_id"`,
the identifier from step 2. `default_runtime` is the runtime a request gets when it names none. `docs/spec.md`
(https://github.com/AJschoons/robolease/blob/v0.1.3/docs/spec.md) has every key, and the rows for
Android emulators and physical devices. Done when the file holds a row for every agreed simulator.

## 4. Create the simulators, with the person's yes

Show the person this dry run, and run it on their yes; it creates and deletes nothing.

```text
robolease-admin converge
```

Read what it printed with them. When it is what you agreed and they say yes, run this line, or hand
it to them:

```text
robolease-admin converge --apply
```

Done when `--apply` printed a `created` line per row, or the dry run had nothing to create or delete.

## 5. Check a lease

```sh
robolease status
robolease run -- sh -c 'echo "leased $ROBOLEASE_DEVICE_ID"'
```

`status` lists each slot. `run` leases a simulator to the command, which prints its id, and gives it
back. Done when the last line reads `leased` and an id.

## 6. Tell the project's agents

Add this block to the project's agent instructions: `AGENTS.md`, or the file this harness reads.

```markdown
## Simulators and devices

Simulators, emulators and devices on this Mac are shared through RoboLease. Before using one, run
`robolease rules` and follow what it prints.
```

Then copy the usage skill, `skills/robolease/SKILL.md`
(https://github.com/AJschoons/robolease/blob/v0.1.3/skills/robolease/SKILL.md), into the folder the
harness reads skills from, as `robolease/SKILL.md` there: `.agents/skills/` is the convention
several harnesses share, and Claude Code reads `.claude/skills/`. In Claude Code, ask the person
first whether they will install the adapter of step 7: it brings its own skill, so with it the copy
is skipped. Done when the block is in the instructions, and the skill is in that folder or the
person chose the adapter.

## 7. Wire the harness

- Claude Code: point the person at the adapter's page, `adapters/claude-code/README.md`
  (https://github.com/AJschoons/robolease/blob/v0.1.3/adapters/claude-code/README.md). It leases a
  simulator when a session first needs one and gives it back when the session ends. Installing it
  is the person's.
- Any other harness: `docs/writing-an-adapter.md`
  (https://github.com/AJschoons/robolease/blob/v0.1.3/docs/writing-an-adapter.md) shows how to lease
  at session start and give the device back at session end.

Done when you have given the person the link for their harness.
