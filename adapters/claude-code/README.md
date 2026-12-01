# RoboLease for Claude Code

This adapter gives each Claude Code session that starts in an iOS project one pool simulator, and
gives it back when the session ends, and refuses commands aimed at a simulator the session does
not hold. `/clear` and the interactive `/resume` keep the session's device, booted, under the
session id that follows. It is three hooks and a skill:

- **Session start** runs `robolease acquire` for the session. On a grant, the session is told the
  device's id and how to aim `simctl` and `xcodebuild` at it. It never gets a slot the pool spec
  marks `"on_request": true`; only `--slot N` on `acquire` or `run` leases one. When no pool device
  is free, the session is told to use no simulator, and the person sees one message saying so.
  When `acquire` fails, the person sees one message and the session gets no device. When
  `acquire` grants a lease the hook cannot read, the lease is held until session end, the session
  is not told its device, and the person sees one message.
- **Session end** starts `robolease release` for the session, waits for it at most one second,
  and lets it finish on its own after that. Each device it gives back is shut down. On `/clear`
  or `/resume`, in a folder where session start would lease, it keeps each lease that records a
  process, and the session start that follows, under the new session id, takes over those that
  record that session's process: the same device, still booted. `/clear` and `/resume` are told
  apart by the `reason` and `source` fields in the hooks' input, which Claude Code's hooks
  documentation (https://code.claude.com/docs/en/hooks) lists.
- **The guard** is set to run before each shell command and each call to the desktop app's simulator
  tool, and refuses one aimed at a device the session does not hold; see [The guard](#the-guard).
- **The skill** tells the agent where its device id is and what to do without one.

The hook script reaches RoboLease only by running the `robolease` command. **`robolease` must be
on the `PATH` that Claude Code runs hooks with**; without it, a session start that would lease
shows a message, session end does nothing, and the guard refuses every command that touches a
device.

**When the path the hooks name holds no checkout**, because it was moved or deleted, the guard
refuses nothing and says nothing: each guard command checks for the guard script and exits 0
without running anything when it is not there. Session start and session end fail, so the session
starts with no device, and the person sees the hook's error. This is not the case of a `robolease`
missing from `PATH` above. That a hook's error is shown to the person, and that a tool call goes
ahead when its hook exits 0 and prints nothing, are Claude Code's, from its documentation.

That Claude Code shows a hook's message to the person, and that the exports below reach the
session's later shell commands, are Claude Code's, from its documentation; this repository's
tests check what the hook prints and writes.

## Install

As a plugin, from a checkout of this repository:

```sh
claude plugin marketplace add /path/to/robolease
claude plugin install robolease@robolease
```

Or for one session, without installing: `claude --plugin-dir /path/to/robolease/adapters/claude-code`.

Or as hooks in a `settings.json`: copy the `hooks` object from
[`settings-snippet.json`](settings-snippet.json) into the file, with `/path/to/robolease` replaced
by the checkout's path. This form has no skill.

The `claude plugin` commands, `--plugin-dir` and the `settings.json` hooks shape are Claude
Code's, from its documentation; this repository's tests do not run them.

## When a session leases

Session start leases when the session's folder is an iOS project: it, or one of its four nearest
parent folders, holds an `.xcodeproj`, an `.xcworkspace` or a `Package.swift`; or it has at most
four subfolders not starting with `.`, and one of them holds one.

| Variable | Effect |
|---|---|
| `ROBOLEASE_AUTO` | `off`: never lease. `force`: lease in any folder. Unset or anything else: lease in an iOS project. Letter case is ignored. At session end it decides only whether a `/clear` or `/resume` keeps the device; any other session end gives the leases back whatever it says |
| `ROBOLEASE_RUNTIME` | The runtime to ask for, e.g. `iOS 26.5`; unset or empty, the pool's default |

When Claude Code gives the hook its `CLAUDE_ENV_FILE`, the hook writes these into it, and the
session's later shell commands get them:

| Variable | Value |
|---|---|
| `ROBOLEASE_OWNER` | The session's id, the owner of its leases; set at every session start, leased or not, when the id is 1 to 128 of `A-Z a-z 0-9 . _ : -` |
| `ROBOLEASE_DEVICE_ID` | The leased device's id; set only on a grant |

`robolease run` sets its own `ROBOLEASE_DEVICE_ID` for the command it wraps.

## The guard

Before a shell command runs, the guard reads it and refuses it when it is aimed at a device the
session does not hold. It refuses:

- `xcrun simctl` naming no simulator the session holds, or naming `booted`, `all` or another device's
  id; and `simctl` `create`, `clone`, `delete`, `erase`, `rename`, `upgrade` and `runtime`, on any
  device. `simctl list` and `simctl help` run, unless they hold text it cannot read (below).
- `xcrun devicectl device` with anything but `info` after it, unless it names one physical device
  the session holds, once, as `--device <id>` or `--device=<id>`; and `devicectl` with any
  subcommand but `list`, `help` and `device`, or with an option before the subcommand. In a
  `devicectl device` command other than `info`, `-d` and any other single-dash word holding `d`, such
  as `-qd`, are refused, an app argument after `process launch` included.
  `devicectl list`, `devicectl help` and `devicectl device info` run whatever the session holds.
- `xcodebuild` with a `-destination` that is not `id=` a held device, a `generic/` destination or
  the Mac; and `xcodebuild test` with no `-destination`. A plain `xcodebuild build` runs.
- `killall` or `pkill` of a process named for the simulator, and `robolease-admin`.
- Text it cannot read, such as `$(…)`, `eval` or `bash -c`, when it names one of these tools. A
  here-document that names one is refused too when its body could run, or when the guard cannot
  tell where the body ends.

A here-document whose body `cat` or `tee` only writes, to a file or the terminal, is not refused
for what the body names. Each of these is needed, and the guard checks more:

- the command that takes the body starts with `cat` or `tee`, with no path, wrapper or assignment
  before it;
- the command holds one `<<` outside the body, its delimiter is letters, digits and `_`, and a line
  that is the delimiter alone closes the body;
- the body holds no `$`, backtick or backslash, unless the delimiter is quoted;
- outside the body, no `|` follows the `<<` and no `<(` or `>(` appears;
- the guard can read the rest of the command, with no `#`, `${`, `(` or `[` before the end of the
  `<<`'s line.

The commands before and after the body are judged as any command. Any other here-document is text
the guard cannot read.

`$ROBOLEASE_DEVICE_ID` counts as a held simulator for `simctl` while the session holds one, and as
a held device for `xcodebuild` while it holds any; it never counts for `devicectl`. Every command in a
line joined by `&&`, `;` or `|` is judged, and one refusal refuses the line. `robolease` itself
runs, `robolease run -- <command>` included, unless it holds text the guard cannot read. For the
desktop app's simulator tool, a call whose `udid` is a held simulator runs, and a call naming any
other `udid` or a `device` is refused.

The refusal says why, and names the device the session holds, or the `acquire` line when it
holds none; a refusal because the guard itself failed says only that. The guard learns what the
session holds from `robolease status --json`. When `status` exits 4, because the machine has no
pool spec or none of its devices is listed, the guard refuses nothing. When it cannot read what
the session holds, because `robolease` is missing, fails or takes more than 10 seconds, it refuses
every command that touches a device.

The guard is not access control. It sees only the commands Claude Code routes through the hook,
and a script, another tool or a command in another form reaches the simulator unseen. A refused
command it should have allowed can be passed in another form, or the person turns the guard off.

| Variable | Effect |
|---|---|
| `ROBOLEASE_GUARD` | `off`, in any letter case, in the guard's environment: the guard refuses nothing. Unset or anything else: it is on |

That a hook's refusal stops the command and is shown to the agent is Claude Code's, from its
documentation; whether hooks run for the desktop app's simulator tool is not stated in the
documentation read, and is untested here.

## The sandbox

An agent that runs `robolease` or `simctl` itself from a sandboxed shell may need the setting
`sandbox.network.allowMachLookup` to include `com.apple.CoreSimulator.*`. That setting is
documented by Claude Code and untested here.

`xcrun devicectl` was seen not to run in a sandboxed shell, on one Mac with Xcode 27.2: it timed
out waiting for its device service. `xcodebuild` failed there too, in package resolution; a project
with no package was not tried. `robolease status` then shows each physical device that is neither
leased nor reserved as unavailable, `device service unreachable`, and a leased or reserved one keeps
its state with that reason. A request for one exits 4. Which sandbox grants would let `devicectl`
run is untested.

## Limits

- Leasing is cooperative. A lease keeps other RoboLease users off a device, and the guard refuses
  the commands it can read; neither stops every way a session can use a device it does not hold.
- A session that is killed gives nothing back at its end. The next `acquire`, `release`,
  `status` or `run` reaps its lease once the session's process is gone, or, when session start
  could not find that process, 12 hours after the session last started. Its device is not
  shut down.
- A release cut short, such as session end's `release` killed before its shutdown, leaves the
  lease `releasing`. After 120 seconds the next `acquire`, `run`, `release`,
  `robolease-admin release --force` or `robolease-admin reap` shuts that device down and frees the
  slot; `status` and `robolease-admin converge` leave it.
- When the session start after a `/clear` or `/resume` does not take the kept lease over, because
  `acquire` fails, `robolease` is not on the `PATH`, or session start does not find the session's
  process this time, the lease stays with the old session id until the session's process exits
  and the lease is reaped; its device is not shut down then. `robolease status` shows it, and
  `robolease release --owner <old session id>` gives it back.
- A lease that records no process lives by a time limit, so `/clear` and `/resume` give it back
  and shut its device down, as session end does, and the session that follows is leased a device
  anew: a lease gotten by hand in a session that session start gave none, and a lease session
  start granted when it did not find the session's process.
- `robolease acquire --owner "$ROBOLEASE_OWNER"` run by hand in a session that already holds its
  device renews that lease onto a time limit; `/clear` or `/resume` then gives the device back.
- A session resumed at launch, with `--resume` or `--continue`, is expected to be a new process,
  which has not been observed: session start grants it a device as any session start does. The
  interactive `/resume` keeping the device has not been run in a real session. On `/clear`,
  session end's hook was seen finishing before session start's on one Claude Code version; the
  documentation read does not state the order, and either order keeps the device.
