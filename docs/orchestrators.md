# Orchestrators

## Running builds at once

What follows was observed on one Mac, with Xcode 27.2 and the iOS 27.2 runtime, and at most three
sessions at once. It is not a claim about other Xcode versions, other Macs or more sessions. In that
setting, a tool that ran several agent sessions on one Mac could let them build at the same time,
and test at the same time, with no machine-wide build lock, when each session had its own copy of
the project and its own leased simulator.

Each session was a separate process, started together with the others by one script. The builds
were `xcodebuild build-for-testing` of a small project and of a full app. The tests were
`xcodebuild test-without-building` of the small project only.

### What each session isolates

- **A simulator, by lease.** The session runs its command under `robolease run --devices 1 -- …`,
  or holds a device from `robolease acquire`, and names only that device, by its id:
  `-destination id=<id>` for `xcodebuild`, and the id for `xcrun simctl`. `robolease run` gives
  the command that id as `ROBOLEASE_DEVICE_ID`.
- **A project path.** A copy or a clone of its own. Xcode chose a different default build folder
  for each path, and the same folder each time for the same path, so each copy built in its own
  folder with no `-derivedDataPath`. Git worktrees of one repository were given different folders
  too, but no build ran from one.

Nothing more was needed. While sessions built at once, no build failed. While they booted,
installed, launched, screenshotted, terminated and shut down their own simulators at once,
CoreSimulatorService kept running and an idle simulator none of them touched stayed booted. Each
test run stayed on its own leased simulator.

### What stays shared

- **Caches at the top of Xcode's DerivedData folder**, `ModuleCache.noindex` and
  `SDKExplicitPrecompiledModules`, and **SwiftPM's manifest cache**. Builds wrote to the module
  cache and the manifest cache, and a first build to the precompiled modules. No error came from
  them while builds ran at once, with the caches already filled by earlier builds.
- **The Mac's cores and memory.** Building the full app, each build took longer with others beside
  it, and the builds together finished sooner than one after another.
- **The simulator device set and CoreSimulatorService.** No run had two sessions act on one
  simulator, and none ran `xcrun simctl shutdown all`, `erase all` or `killall Simulator`. When
  the machine has a pool spec with a listed device and the guard is on, the Claude Code adapter's guard refuses all
  three when an agent types them, though not inside a script it runs.

In the sandbox the agent's own commands ran in, `xcodebuild` could not resolve Swift packages, a
local one included, so every build and test in these runs ran outside the sandbox.

### Not tested

- Builds at once while the shared module cache is empty.
- Builds at once from git worktrees of one repository.
- A build in one session while another tests or drives its simulator.
- More than three sessions, or two sessions on one simulator.
- Tests of the full app at once.
- Anything a test suite keeps outside the build folder and the simulator, such as recorded
  snapshots. A repository that keeps such a store decides for itself whether its tests may run at
  once.

Where a session cannot have its own simulator and its own project path, run one build at a time.
