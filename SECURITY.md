# Security

## Reporting a vulnerability

Please report a vulnerability privately, through GitHub: on this repository's Security tab, choose
**Report a vulnerability**. Please don't open a public issue for it.

Fixes go into the latest release.

## Signed commits and tags

Every commit on `main` since December 1, 2026, and every release tag from `v0.1.0` on, carry an SSH
signature. The commits before that date aren't signed, and they stay as they are. A GitHub ruleset
on `main` requires signed commits and blocks force pushes and deletion, and a ruleset on `v*` tags
blocks deleting them.

[`.github/allowed_signers`](.github/allowed_signers) holds the signing key. From a clone on `main`,
with Git 2.34 or newer, these check the `v0.1.2` tag and the newest commit:

```sh
git -c gpg.ssh.allowedSignersFile=.github/allowed_signers verify-tag v0.1.2
git -c gpg.ssh.allowedSignersFile=.github/allowed_signers verify-commit HEAD
```

Each prints a line starting `Good "git" signature` and exits 0. `verify-commit` on a commit from
before December 1 exits 1.

A signers file read from the repository it vouches for shows only that the key hasn't changed. For
a second source, compare its key with the one GitHub lists for the account, at
<https://api.github.com/users/AJschoons/ssh_signing_keys>.

## How each install is pinned

Each of the three ways to install in [`docs/install.md`](docs/install.md), and the Claude Code
plugin, is pinned to the release tag. The formula in the tap `ajschoons/tap` also names the hash of
the tag's tarball.

## The trust model

A lease keeps tools that ask for one off each other's devices. It is not access control: nothing
stops a process that ignores it, and the Claude Code adapter's guard reads only the commands the
harness shows it. [`docs/limits.md`](docs/limits.md) lists what RoboLease does not do.

## What RoboLease runs and touches

- It runs `xcrun simctl`, `xcrun devicectl`, `adb`, `emulator`, and `ps`, and under `robolease run`,
  the command you give it. It signals only processes it started or a lease recorded: `run` passes
  `SIGINT`, `SIGTERM`, and `SIGHUP` on to its command, a tool call that runs past its time limit
  and an emulator whose start failed are killed, and an emulator a lease recorded gets `SIGKILL`
  only while its start time is the one recorded.
- It writes the pool spec only from `robolease-admin init`. Its state folder,
  `~/.local/state/robolease` by default, holds the lease store, its lock, a cached device listing,
  each emulator's log, and the copy of the store `robolease-admin repair --apply` makes.
  `robolease-admin converge --apply` creates and deletes simulators, and writes a new AVD's files in
  the AVD home. Ending an emulator's lease saves its snapshot. Reading a physical iPhone's listing
  uses a temporary folder. The Claude Code adapter adds `export` lines to the session's
  environment file.
- Any process of the same user can read and change the spec and the state folder. That's the
  cooperative model again.
- Its own code opens one network connection, to this Mac's adb server on localhost, and only when
  the pool declares an Android phone, and sends nothing anywhere else. It never calls `sudo`.
- At run time it needs nothing outside Python's standard library.
