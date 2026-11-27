# RoboLease for Claude Code

This adapter gives each Claude Code session that starts in an iOS project one pool simulator, and
gives it back when the session ends. It is two hooks and a skill:

- **Session start** runs `robolease acquire` for the session. On a grant, the session is told the
  device's id and how to aim `simctl` and `xcodebuild` at it. When no pool device is free, the
  session is told to use no simulator, and the person sees one message saying so. When `acquire`
  fails, the person sees one message and the session gets no device. When `acquire` grants a
  lease the hook cannot read, the lease is held until session end, the session is not told its
  device, and the person sees one message.
- **Session end** starts `robolease release` for the session, waits for it at most one second,
  and lets it finish on its own after that. Each device it gives back is shut down.
- **The skill** tells the agent where its device id is and what to do without one.

The hook script reaches RoboLease only by running the `robolease` command. **`robolease` must be
on the `PATH` that Claude Code runs hooks with**; without it, a session start that would lease
shows a message, and session end does nothing.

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
| `ROBOLEASE_AUTO` | `off`: never lease. `force`: lease in any folder. Unset or anything else: lease in an iOS project. Letter case is ignored. Session end ignores it |
| `ROBOLEASE_RUNTIME` | The runtime to ask for, e.g. `iOS 26.5`; unset or empty, the pool's default |

When Claude Code gives the hook its `CLAUDE_ENV_FILE`, the hook writes these into it, and the
session's later shell commands get them:

| Variable | Value |
|---|---|
| `ROBOLEASE_OWNER` | The session's id, the owner of its leases; set at every session start, leased or not, when the id is 1 to 128 of `A-Z a-z 0-9 . _ : -` |
| `ROBOLEASE_DEVICE_ID` | The leased device's id; set only on a grant |

`robolease run` sets its own `ROBOLEASE_DEVICE_ID` for the command it wraps.

## The sandbox

An agent that runs `robolease` or `simctl` itself from a sandboxed shell may need the setting
`sandbox.network.allowMachLookup` to include `com.apple.CoreSimulator.*`. That setting is
documented by Claude Code and untested here.

## Limits

- Leasing is cooperative. A lease keeps other RoboLease users off a device; it does not stop a
  session from using a device it does not hold.
- A session that is killed gives nothing back at its end. The next `acquire`, `release`,
  `status` or `run` reaps its lease once the session's process is gone, or, when session start
  could not find that process, 12 hours after the session last started. Its device is not
  shut down.
- A release cut short, such as session end's `release` killed before its shutdown, leaves the
  lease `releasing`. After 120 seconds the next `acquire`, `run`, `release`,
  `robolease-admin release --force` or `robolease-admin reap` shuts that device down and frees the
  slot; `status` and `robolease-admin converge` leave it.
