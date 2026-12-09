# Orchestrators

This page is for a tool that runs several agent sessions on one Mac: their building and testing at
once, naming each job's owner, and leases that outlive the process that took them.

## Running builds at once

What follows was observed on one Mac, with Xcode 27.2 and the iOS 27.2 runtime, and at most three
sessions at once. It is not a claim about other Xcode versions, other Macs or more sessions. In that
setting, a tool that ran several agent sessions on one Mac could let them build at the same time,
and test at the same time, with no machine-wide build lock, when each session had its own copy of
the project and its own leased simulator.

Each session was a separate process, started together with the others by one script. The builds
were `xcodebuild build-for-testing` of a small project and of a full app. The tests were
`xcodebuild test-without-building` and `xcodebuild test` of the small project only.

### What each session isolates

- **A simulator, by lease.** The session runs its command under `robolease run --devices 1 -- …`,
  or holds a device from `robolease acquire`, and names only that device, by its id:
  `-destination id=<id>` for `xcodebuild`, and the id for `xcrun simctl`. `robolease run` gives
  the command that id as `ROBOLEASE_DEVICE_ID`.
- **A project path.** A copy, a clone or a git worktree of its own. Xcode chose a different default
  build folder for each path, worktrees of one repository included, and the same folder each time
  for the same path, so each session built in its own folder with no `-derivedDataPath`.

Nothing more was needed. While sessions built at once, from copies, from clones or from worktrees
of one repository, no build failed. While they booted, installed, launched, screenshotted,
terminated and shut down their own simulators at once, CoreSimulatorService kept running and an
idle simulator none of them touched stayed booted. Each test run stayed on its own leased
simulator. A session's build succeeded while a second session ran its tests and a third drove its
simulator, and three sessions that each built and then tested at once with `xcodebuild test` all
passed.

### What stays shared

- **Caches at the top of Xcode's DerivedData folder**, `ModuleCache.noindex`,
  `SDKExplicitPrecompiledModules` and `CompilationCache.noindex`, and **SwiftPM's manifest
  cache**. Builds wrote to all of them. No error came from them while builds ran at once. Three
  clean builds at once also succeeded with the module cache moved to an empty folder by
  `MODULE_CACHE_DIR=<folder>/ModuleCache.noindex` and `SDK_STAT_CACHE_DIR=<folder>` on the
  `xcodebuild` line: of the small project, and once of the full app. The module cache's
  `Session.modulevalidation` file stayed in the shared folder. The other caches stayed shared and
  not empty, though those builds still added entries to `SDKExplicitPrecompiledModules`; no build
  setting the build lists moved that cache.
- **The Mac's cores and memory.** Building the full app, each build took longer with others beside
  it, and the builds together finished sooner than one after another.
- **The simulator device set and CoreSimulatorService.** No run had two sessions act on one
  simulator, and none ran `xcrun simctl shutdown all`, `erase all` or `killall Simulator`. The
  Claude Code adapter's guard refuses all three when an agent types them as a shell command,
  unless `ROBOLEASE_GUARD` is `off`, the machine has no pool spec or none of its devices is
  listed, or the guard's script is missing from the path the adapter's hooks name. It does not see
  them inside a script the agent runs, through another tool, or in a form it does not read.

In the sandbox the agent's own commands ran in, `xcodebuild` could not resolve Swift packages, a
local one included, so every build and test in these runs ran outside the sandbox.

### Not tested

- Builds at once while `SDKExplicitPrecompiledModules` or `CompilationCache.noindex` is empty.
- More than three sessions, or two sessions on one simulator.
- Tests of the full app at once.
- Anything a test suite keeps outside the build folder and the simulator, such as recorded
  snapshots. A repository that keeps such a store decides for itself whether its tests may run at
  once.

Where a session cannot have its own simulator and its own project path, run one build at a time.

## Who owns a lease

Every lease has an owner, a name the caller chooses, 1 to 128 characters from
`A-Z a-z 0-9 . _ : -`. A tool that runs many jobs on one Mac gives each job its own owner, with
`--owner` or `ROBOLEASE_OWNER`. Then `robolease status` shows which job holds which device,
`robolease release --owner <job>` gives back that job's devices and no other, and a job that runs a
bare `acquire` again under its owner renews the lease it holds rather than taking a second device.

```sh
export ROBOLEASE_OWNER=job-41
robolease acquire
robolease acquire
robolease status
robolease release
```

Both `acquire` lines print a lease of the same slot, and `status` shows that one slot held by
`job-41`.
`robolease run` takes no owner: it names its own, `run-<pid>` after its process id.

## A lease that outlives the process that took it

Every lease records what reaps it, its evidence, from the `acquire` that took or last renewed it:

- **A process.** With `--owner-pid PID`, the lease is reaped once that process is gone. A tool that
  hands one device to a chain of short jobs passes its own pid, so the lease outlives each job and
  ends with the tool. When that process's start time cannot be read, `--ttl` applies instead.
- **A time limit.** With no `--owner-pid`, the lease is reaped `--ttl` seconds after its last
  renewal, 12 hours by default. A longer job renews by running the same `acquire` again before then.

A renewal records the evidence of the call that renews it, so renewing without `--owner-pid` puts a
lease that recorded a process onto a time limit.

When one long-lived process changes the owner name it works under, as when a session
restarts under a new id, `acquire --inherit` carries its leases across. Given the new
owner and the process's pid, it first takes over every held lease of another owner that records the
same process, by pid and start time, and then acquires as any `acquire` does, renewing the lease it
now holds. `release --keep-pid-evidence` is the other half: run under the old owner, it gives back
only the leases that record no process, and leaves held those an `--inherit` can take over.

```sh
robolease acquire --owner session-a --owner-pid "$PPID"
robolease release --owner session-a --keep-pid-evidence
robolease acquire --owner session-b --owner-pid "$PPID" --inherit
robolease status
```

The lease stays on one slot throughout, and `status` ends with it held by `session-b`.
[`cli.md`](cli.md#robolease-acquire) is the reference for each option.
