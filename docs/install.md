# Installing RoboLease

RoboLease 0.1.2 is two commands, `robolease` and `robolease-admin`, for macOS. It needs Python 3.9
or newer and nothing outside Python's standard library. Leasing simulators needs Xcode's
`xcrun simctl`, leasing Android emulators needs the Android SDK, and leasing an Android phone needs
an `adb` server running on its default port, 5037.

There are three ways to install it. Each is pinned to the release's tag, `v0.1.2`.

## Homebrew

With Homebrew installed, the formula is in the tap `ajschoons/tap`, the repository
`AJschoons/homebrew-tap`:

```sh
brew tap ajschoons/tap
brew install ajschoons/tap/robolease
```

Homebrew requires a tap it does not maintain itself to be trusted before it installs from it;
installing a formula by its full name, as above, trusts that formula alone
([Homebrew's documentation](https://docs.brew.sh/Tap-Trust)).

## pipx

With `pipx` installed, this installs the two commands from the repository at the tag:

```sh
pipx install git+https://github.com/AJschoons/robolease@v0.1.2
pipx ensurepath
```

The build fetches setuptools from PyPI. pipx puts the two commands in `~/.local/bin` by default, and
`pipx ensurepath` adds that folder to the `PATH` of new terminals when it is missing there, so open
a new terminal after it. Then `robolease --version` prints `robolease 0.1.2`.

## A pinned checkout

A clone of the repository at the tag runs as it is, with nothing to build. Its `bin/robolease` and
`bin/robolease-admin` run with the system's `/usr/bin/python3`.

```sh
git clone --branch v0.1.2 https://github.com/AJschoons/robolease
```

From the folder holding the clone, put its `bin` on `PATH`:

```sh
export PATH="$PWD/robolease/bin:$PATH"
robolease --version
robolease-admin --version
```

They print `robolease 0.1.2` and `robolease-admin 0.1.2`.

## The Claude Code adapter

Only the checkout includes the Claude Code adapter, in `adapters/claude-code`. A `pipx` or Homebrew
install has the two commands and no `adapters/` folder. The adapter's hooks run `robolease` from
`PATH`, so either install serves them; the adapter itself comes from the repository, as a Claude
Code plugin, at the same tag:

```sh
claude plugin marketplace add AJschoons/robolease#v0.1.2
claude plugin install robolease@robolease
```

These two commands are Claude Code's, from
[its documentation](https://code.claude.com/docs/en/plugins/install).
[`adapters/claude-code/README.md`](../adapters/claude-code/README.md) is the adapter's page.

## The agent skills

RoboLease has two skills for coding agents.
[The agents page](agents.md#getting-them-into-a-harness) gives four ways to get them into your
harness, one of which works with any of the installs above.
