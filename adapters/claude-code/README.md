<picture><source media="(prefers-color-scheme: dark)" srcset="../../assets/logo-mark-dark.svg"><img src="../../assets/logo-mark-light.svg" width="64" height="64" alt="The RoboLease mark: a robot's head in a ring"></picture>

# RoboLease for Claude Code

This adapter gives each Claude Code session its own simulator from the RoboLease pool. By default a
session gets:

- one pool simulator, leased the first time it aims a command at a simulator
- a guard that refuses a command aimed at a device the session does not hold
- its simulator given back when the session ends, unless `/clear` or `/resume` keeps it

It needs `robolease` on the `PATH` that Claude Code runs hooks with
([`docs/install.md`](../../docs/install.md) installs it). [Install](#install) adds the adapter,
[How it works](#how-it-works) says what each hook does, and
[When a session leases](#when-a-session-leases), [The guard](#the-guard),
[The sandbox](#the-sandbox), and [Limits](#limits) cover the rest.

## Install

As a plugin, from a checkout of this repository:

```sh
claude plugin marketplace add /path/to/robolease
claude plugin install robolease@robolease
```

Or for one session, without installing: `claude --plugin-dir /path/to/robolease/adapters/claude-code`.

Or as hooks in a `settings.json`: copy the `hooks` object from
[`settings-snippet.json`](settings-snippet.json) into the file, with `/path/to/robolease` replaced
by the checkout's path. This form has no skills.

The `claude plugin` commands, `--plugin-dir` and the `settings.json` hooks shape are Claude
Code's, from its documentation; this repository's tests do not run them.

## How it works

By default this adapter leases a Claude Code session one pool simulator when the session first aims
a command at a simulator ([When a session leases](#when-a-session-leases) gives the other
settings), gives it back when the session ends, and refuses commands aimed at a simulator the
session does not hold. In the terminal CLI, `/clear` keeps the session's simulator, booted, under
the session id that follows, when its lease records the session's process; the desktop app's
`/clear` does not ([When a session leases](#when-a-session-leases)). It is three hooks and two
skills:

- **Session start**, on demand, leases nothing in any folder, and prints nothing unless it has a
  simulator to name or a failure to report. After `/clear` or `/resume`, unless `ROBOLEASE_AUTO` is `off`, it takes over a simulator
  lease that records the session's process, and tells the session its id; after compaction it tells
  the session the id of the simulator it holds. Under `ROBOLEASE_AUTO=force` it runs
  `robolease acquire` at every start; see [When a session leases](#when-a-session-leases).
- **The guard** is set to run before each shell command and each call to the desktop app's simulator
  tool, and refuses one aimed at a device the session does not hold. When the session holds nothing
  and the command is aimed at a simulator, the guard first leases the session a simulator; see
  [The guard](#the-guard).
- **Session end** starts `robolease release` for the session, waits for it at most one second,
  and lets it finish on its own after that. Each device it gives back is shut down. On `/clear`
  or `/resume`, unless `ROBOLEASE_AUTO` is `off`, it keeps each lease that records a process, and
  the session start that follows, under the new session id, takes over the leases that record that
  session's process: after `/clear` in the terminal CLI, the same device, still booted; after the
  interactive `/resume`, which has not been run, the same is expected. `/clear` and `/resume` are
  told apart by the
  `reason` and `source` fields in the hooks' input, which Claude Code's hooks documentation
  (https://code.claude.com/docs/en/hooks) lists; that is from the documentation, not run here.
- **The `robolease` skill** tells the agent what each session-start block means, where its device id
  is, and what to do when there is no block.
- **The `robolease-setup` skill** is for an agent asked to set RoboLease up on a Mac and wire it into
  a project. It is a copy of the repository's [`skills/robolease-setup`](../../skills/robolease-setup/SKILL.md).

Neither session start nor the guard ever leases a slot the pool spec marks `"on_request": true`, a
physical device, an Android emulator or an Android phone; only `acquire` or `run` asked for one by
`--slot` or `--kind` leases one.

The hook script reaches RoboLease only by running the `robolease` command. **`robolease` must be
on the `PATH` that Claude Code runs hooks with**; without it, a session start under `force` shows a
message, session end does nothing, and the guard refuses every command that touches a device.

**When the path the hooks name holds no checkout**, because it was moved or deleted, the guard
refuses nothing and says nothing: each guard command checks for the guard script and exits 0
without running anything when it is not there. Session start and session end fail, so the session
is told nothing and leases nothing, and the person sees the hook's error. This is not the case of a `robolease`
missing from `PATH` above. That a hook's error is shown to the person, and that a tool call goes
ahead when its hook exits 0 and prints nothing, are Claude Code's, from its documentation.

That Claude Code shows a hook's message to the person, and that the exports below reach the
session's later shell commands, are Claude Code's, from its documentation; this repository's
tests check what the hook prints and writes.

## When a session leases

`ROBOLEASE_AUTO` decides, whatever the session's folder holds:

- **Unset, or any value but `off` and `force`: on demand.** Session start leases nothing, and prints
  nothing unless it has a simulator to name or a failure to report. The first command the session aims at a simulator, while it
  holds no device, makes the guard run `robolease acquire` for it: the command is refused once, and
  the refusal names the device now leased; a command aimed at that very device runs. When no pool
  simulator can be leased, the command is refused, the refusal says so, and the session's next
  simulator command asks again. The guard never waits for a device.
- **`force`.** Session start runs `robolease acquire` for the session. On a grant, the session is
  told the device's id and how to aim `simctl` and `xcodebuild` at it. When no pool device is free,
  the session is told to use no simulator, and the person sees one message saying so. When
  `acquire` fails, the person sees one message and the session gets no device. When `acquire`
  grants a lease the hook cannot read, the lease is held until session end, the session is not told
  its device, and the person sees one message. A session that holds nothing still leases on demand.
- **`off`.** Nothing is leased for the session: not at session start, not by the guard. The guard
  still refuses commands aimed at a device the session does not hold, and when the session holds
  none its refusal names the `acquire` line.

Letter case is ignored. With `ROBOLEASE_GUARD=off` the guard neither refuses nor leases, so on
demand nothing leases at a first command.

**After `/clear` or `/resume`**, on demand, session start looks for the session's process; when it
finds it, it reads `robolease status --json`, taking at most 10 seconds. When it shows a simulator leased with the session process's pid as its evidence,
session start runs `robolease acquire --inherit`, which makes the new session id the owner of every
held lease that records that process, and the session is told the simulator's id as under `force`.
Under `force`, a switch start runs `acquire --inherit` whenever it finds the session's process,
without reading `status` first. Otherwise it leases nothing and prints nothing. At session end
`ROBOLEASE_AUTO` decides only whether the session end of a `/clear` or `/resume` leaves held the
leases that record a process; any other session end gives the leases back whatever it says.

In the terminal CLI, `/clear` was seen, on one Mac, to keep a lease that records the session's
process this way. In the desktop app, `/clear` was seen to start a new session, whose start the hook
cannot tell from any other: nothing is taken over, and the new session leases at its first
simulator command. The interactive `/resume` keeping the device has not been run.

**After compaction**, on demand, session start reads `robolease status --json`, taking at most 10
seconds. When the session's id holds a simulator, the session is told that simulator's id and how
to aim `simctl` and `xcodebuild` at it, written out, with no `acquire`; it is not told of
`$ROBOLEASE_DEVICE_ID`, since the hook cannot know whether the session's shell has it. Otherwise
session start prints nothing.

| Variable | Effect |
|---|---|
| `ROBOLEASE_AUTO` | `off`, `force`, or on demand, as above |
| `ROBOLEASE_RUNTIME` | The runtime to ask for, e.g. `iOS 26.5`, at session start and by the guard; unset or empty, the pool's default |

When Claude Code gives the hook its `CLAUDE_ENV_FILE`, the hook writes these into it, and the
session's later shell commands get them:

| Variable | Value |
|---|---|
| `ROBOLEASE_OWNER` | The session's id, the owner of its leases; set at every session start, leased or not, when the id is 1 to 128 of `A-Z a-z 0-9 . _ : -` |
| `ROBOLEASE_DEVICE_ID` | The leased device's id; set only when session start is granted a device: under `force`, or by a take-over after `/clear` or `/resume` |

**A device the guard leases is not in `$ROBOLEASE_DEVICE_ID`.** The guard cannot change the
session's environment, so the id reaches the agent only in the guard's refusal, and the agent writes
it out in later commands. `robolease run` sets its own `ROBOLEASE_DEVICE_ID` for the command it wraps.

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
- `adb` unless it is written `adb -P <port> -s <serial> <subcommand> …`, with `-P` and `-s` before
  the subcommand, each once, in either order and with no other option there, naming the adb server
  port and serial of one emulator or phone the session holds; and, in that form for an emulator,
  `kill-server`, `start-server`, `reconnect`, `connect`, `disconnect`, `pair`, `emu kill`, `reboot`
  and `shell reboot`, since the lease owns the emulator's life. A bare `adb devices` is refused: it
  starts the default adb server. `adb version`, `adb help`, `adb --version` and `adb --help` run
  whatever the session holds. A held emulator is one `status` shows leased to the session; one still
  `starting` is not held yet. `ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT` written before the
  command count for nothing.
- For a held phone, an `android-device` slot, the form is `adb -P 5037 -s <serial> <subcommand> …`:
  a phone is on the machine's default adb server, and its serial is held as written, letter case
  included. In that form `reboot` alone runs, since the phone comes back by itself; `reboot` with
  any further word, `reboot-bootloader`, `reboot-fastboot` and `shell reboot` are refused, since
  another mode or a power-off needs hands at the phone; and `kill-server`, `start-server`,
  `reconnect`, `connect`, `disconnect`, `pair`, `emu kill`, `usb`, `tcpip`, `attach` and `detach`
  are refused, since each acts on the server every tool shares or re-points the phone's transport.
  Each of those refused is refused after `wait-for-…` words too, and a device command whose first
  word is `reboot` is refused behind `shell` and its options, `exec-out` or `exec-in`, as in `shell -t reboot` or
  `exec-out reboot bootloader`.
- `emulator` with anything but `-list-avds`, `-version` or `-help` alone, since starting one is
  RoboLease's.
- `avdmanager` with `create`, `delete` or `move` as any of its words.

The last four apply only on a machine whose `robolease status` shows an Android emulator slot or an
Android phone slot; on one with neither, `adb`, `emulator` and `avdmanager` run as written, in any
form.

On such a machine, a command that names one of these tools is read as a simulator command is: one
run through a wrapper given an option, such as `sudo -u nobody`, `env -i` or `env -`, or by `eval`,
`bash`, `sh`, `zsh` or `xargs`, is refused, even in the form above, and so is `command -v adb`.

The guard also refuses text it cannot read, such as `$(…)`, a backquote, a here-string, `$'…'`,
`eval` or `bash -c`, when it names one of these tools. For the Android tools, on such a machine or
when `status` cannot be read, a command run in one of the ways above is refused when its own words
hold a word starting `adb`, `emulator` or `avdmanager` (an assignment's value included, a serial such
as `emulator-5600` aside), and text the guard cannot read at all is refused when any of it does.
Other commands on the same line do not count, and the guard follows no variable from one command
to the next. So `echo $(date) adb`, `sudo -u nobody grep adb notes.md` and
`sh -c 'grep adb notes'` are refused, and `adb -P 5701 -s emulator-5600 shell getprop && bash
scripts/check.sh` runs. A here-document that names one of the simulator tools is refused too when
its body could run, or when the guard cannot tell where the body ends.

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

A backslash before `(`, `)`, `;`, `|`, `&`, `<`, `>`, `{` or `}`, such as `\|` or `\(`, is text the
guard cannot read when it names one of these tools, with one exception: a quoted pattern of `grep`,
`egrep`, `fgrep` or `rg` is not refused for what it names, so `grep -n 'simctl\|xcodebuild' notes.md`
runs. The guard judges such a command as if each quoted pattern holding such a backslash were a
plain word, and the rest of the command as any command. The exception holds only when the command
word is `grep`, `egrep`, `fgrep` or `rg` as written, with no path, wrapper or assignment before it;
every such backslash is inside one of those quoted patterns; every quote is closed; and, outside a
here-document's body, the command holds no `#`, backslash at a line's end, `$(`, `${`, backtick, `$'`
or `$"`, and no `<<` but one here-document's, with the pattern after its closing line; that
here-document is judged as above.

Everything else stays text the guard cannot read when it names a tool above: quoted punctuation on
its own, such as `tr -d '()'` or the `';'` that ends `find … -exec`; a `#`, `$(`, backtick, `$'`,
`$"` or `<<` inside the quotes; a `${` outside a here-document's body, such as `"${FILE}"`; a `#` or a
continued line beside the pattern; text handed to `eval`,
`sh -c`, `bash -c`, `zsh -c` or `xargs`; and a pattern of any other command, such as `sed` or `awk`.
Alternation written without the backslash, `grep -E 'simctl|xcodebuild'`, runs.

`$ROBOLEASE_DEVICE_ID` counts as a held simulator for `simctl` while the session holds one, and as
a held device for `xcodebuild` while it holds any; it never counts for `devicectl`. It is the only
variable the guard counts: a session that holds a device and names it by another shell variable,
such as `"$UDID"`, in a `simctl` command other than `create`, `clone`, `delete`, `erase`, `rename`,
`upgrade` and `runtime`, an `xcodebuild` destination or a `devicectl device` command other than
`info` is refused, and the refusal says the guard does not read shell variables and to write the id
into the command. Every command in a line joined by `&&`, `;` or `|` is judged, and one refusal
refuses the line. `robolease` itself runs, `robolease run -- <command>` included, unless it holds
text the guard cannot read. For the desktop app's simulator tool, a call whose `udid` is a held
simulator runs, and a call naming any other `udid` or a `device` is refused.

In text the guard reads, an Android tool is a command whose command word, after any `NAME=value`
assignments and the wrappers `xcrun`, `env`, `command`, `exec`, `time`, `nohup` and `sudo` given no
option, is `adb`, `emulator` or `avdmanager`, in any letter case, written alone or as the last part
of a path, as the simulator tools are found. The name inside a longer word, or as another command's
argument, as in `echo emulator-5600` or `grep -nE 'emulator|adb' notes.md`, is not one.

The refusal says why, and names the device the session holds, or the `acquire` line when it
holds none and the guard did not lease one; a refusal because the guard itself failed says only
that. The guard learns what the session holds from `robolease status --json`. When `status` exits
4, because the machine has no pool spec or none of its devices is listed, the guard refuses nothing.
When it cannot read what the session holds, because `robolease` is missing, fails or takes more than
10 seconds, it refuses every command that touches a device, and leases nothing.

A refusal of an `adb` command not aimed at a held emulator or phone, or of an Android tool run
through a form the guard does not judge or in text it cannot read, names each emulator and phone the
session holds as `adb -P <port> -s <serial>`. When it holds neither, it names
`robolease acquire --kind android-emulator --owner <session id>`, which leases and starts an
emulator, on a machine whose `status` shows an emulator slot or cannot be read, and no `acquire`
line otherwise: the guard never tells a session to lease a phone, which is leased only when a task
asks for one. A refusal of `kill-server`, `reboot` and the like, of an `emulator` start, or of
`avdmanager`, names no emulator or phone; one of an `emulator` start names
`robolease acquire --kind android-emulator` on a machine whose `status` shows an emulator slot or
cannot be read, and no `acquire` line otherwise. The guard never leases an emulator, and a
sandboxed shell cannot start one: run that line outside the sandbox, or ask the person to.

**Leasing at first need.** When the session holds no simulator or physical device, its session id
is 1 to 128 of `A-Z a-z 0-9 . _ : -`, `ROBOLEASE_AUTO` is not `off`, and a command is refused for being aimed
at a simulator (`xcrun simctl` naming no held simulator, an `xcodebuild` destination or
`xcodebuild test` with none, or the simulator tool), the guard runs `robolease acquire --owner <session id> --cwd <folder>`, with `--owner-pid` when it finds
the session's process and `--runtime` from `ROBOLEASE_RUNTIME`, and waits at most 20 seconds for it.
It then judges the command again with that device held, once. A command aimed at the new device runs;
any other is refused, and the refusal names the device now leased to the session and the session
id it is leased under, the owner `robolease release --owner` takes. When `acquire`
exits 3, the refusal says the pool had no simulator to lease. When `acquire` fails another way, the
refusal is the one for a session that holds nothing. A command refused for any other reason, such as
`killall Simulator` or `robolease-admin`, leases nothing. In the judgment after a lease
`$ROBOLEASE_DEVICE_ID` does not count as the new device, since the shell does not have it.

The guard is not access control. It sees only the commands Claude Code routes through the hook,
and a script, another tool or a command in another form reaches the simulator unseen. A refused
command it should have allowed can be passed in another form, or the person turns the guard off.

| Variable | Effect |
|---|---|
| `ROBOLEASE_GUARD` | `off`, in any letter case, in the guard's environment: the guard neither refuses nor leases. Unset or anything else: it is on |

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
  `status` or `run` reaps its lease once the session's process is gone, or, when the hook or the
  guard that leased it could not find that process, 12 hours after the lease was last renewed. Its
  device is not shut down.
- A release cut short, such as session end's `release` killed before its shutdown, leaves the
  lease `releasing`. After 120 seconds the next `acquire`, `run`, `release`,
  `robolease-admin release --force` or `robolease-admin reap` shuts that device down and frees the
  slot; `status` and `robolease-admin converge` leave it.
- When the session start after a `/clear` or `/resume` does not take the kept lease over, because
  `acquire` fails, `status` cannot be read, `robolease` is not on the `PATH`, or session start does
  not find the session's process this time, the lease stays with the old session id until the
  session's process exits and the lease is reaped; its device is not shut down then. `robolease status` shows it, and
  `robolease release --owner <old session id>` gives it back.
- A lease that records no process lives by a time limit, so `/clear` and `/resume` give it back
  and shut its device down, as session end does, and the session that follows holds no simulator
  until its first simulator command leases one: a lease gotten by hand, and a lease session start
  or the guard took when it did not find the session's process. The guard was seen to find the
  session's process in a real Claude Code session, on one Mac; when it does not, every `/clear`
  costs the session its simulator.
- After a lease the guard took, `$ROBOLEASE_DEVICE_ID` is empty in the session's shell, yet the guard
  counts the word as the held simulator in later commands, as it does for every held simulator. Such
  a command is allowed and its tool gets an empty device argument. Write the id out.
- `robolease acquire --owner "$ROBOLEASE_OWNER"` run by hand in a session that already holds its
  device renews that lease onto a time limit; `/clear` or `/resume` then gives the device back.
- A session resumed at launch, with `--resume` or `--continue`, is expected to be a new process,
  which has not been observed: no lease records that process, so on demand session start leases
  nothing. The interactive `/resume` keeping the device has not been run in a real session. On `/clear`,
  session end's hook was seen finishing before session start's on one Claude Code version; the
  documentation read does not state the order. The terminal CLI was seen keeping a lease that
  records the session's process; this repository's tests keep it in either order.
