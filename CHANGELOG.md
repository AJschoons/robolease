# Changelog

## 0.1.3

- `robolease-admin converge` no longer prints a line that would delete a runtime, or a simulator on
  it, when that runtime shares its name with a row's runtime, such as a second runtime of one name
  that some Xcodes list for a single model. It still lists that runtime, with its identifier when
  that is in its form.
- The setup skill, `robolease-setup`, has the agent show each `robolease-admin` line and run it only
  after the person's yes, or hand it to them. For a runtime whose name is listed twice it records
  the identifier and writes it into the row as `runtime_id`. Its links name the release's tag, not
  `main`.
- With no lease yet, the Claude Code plugin's `robolease` skill leases a simulator first with
  `robolease acquire`.
- When the guard refuses a command for text it cannot read, it names the forms it cannot read and
  says to run the tool as a command of its own.
- `docs/install.md` adds `pipx ensurepath` to the `pipx` install. The Homebrew formula's caveats
  tell a Claude Code plugin user to skip the skill links.

## 0.1.2

- The Claude Code plugin's `robolease` skill had a description that is not valid YAML, for a `: `
  inside it. A reader that parses a skill's front matter as YAML skipped the skill, and
  `npx skills add` is one such reader. The description now reads as YAML and says what it said
  before.

## 0.1.1

- Two skills for coding agents, in the open Agent Skills format: `robolease`, for an agent on a Mac
  that has a pool, and `robolease-setup`, for an agent asked to set RoboLease up. `docs/agents.md`
  says how to get them into a harness.
- `robolease-admin skills --to DIR` copies both skills into a folder; after an upgrade,
  `--replace` brings the copies up to date. It is one of four ways the skills reach a harness: the
  Claude Code plugin, which now brings the setup skill too; Homebrew, which installs them in the
  formula's share folder; `npx skills add`; and `robolease-admin skills`, which works with every
  install.
- `SECURITY.md` says how to report a vulnerability, what is signed and how to check it.
  `.github/allowed_signers` holds the key that signs the commits on `main` and the release tags.
- When `robolease-admin repair --apply` cannot save the store, it removes the copy it just made and
  leaves the store as it was. A copy it cannot remove is named as left behind.
- `robolease release` names a lease of a kind it does not know that it leaves whether that lease is
  held, releasing or starting, where it named only a held one, and says the lease is left as it is.
  `acquire --slot` on such a lease that is starting is refused as it is on a held one.
- `robolease-admin repair` on a store whose `schema` is below 1 says it has a schema this version
  does not read, rather than that a newer version wrote it. It still leaves that store as it was.
- The package's license is the SPDX expression `MIT`, which needs setuptools 77.0.3 or newer to
  build.

## 0.1.0

The first release.

- `robolease`: `acquire`, `status`, `release`, `run`, and `rules`. A lease is held by an owner and
  renewed by asking again, or moved to another simulator by asking for another runtime; `run` leases devices to one command and gives them back when it ends;
  `--wait` queues a request, first come, first served.
- `robolease-admin`: `converge` creates and deletes simulators until they match the spec, and
  creates an Android emulator's AVD from its system image; `init` writes a starter spec;
  `release --force` takes a lease back from whoever holds it, and `reap` drops the leases whose
  holders are gone; `reserve` keeps a slot from every request until `unreserve` ends it.
- An error that no other exit code names is exit 7 from either command, with one line that names
  the command and the error's type; `ROBOLEASE_DEBUG` prints the traceback instead.
- A lease of a kind this version does not know keeps its slot, and nothing is done to its device
  until `robolease-admin release --force` removes it. `status --json` names its kind as
  `lease_kind`. A queued request of such a kind holds back no other request, and a top-level key
  the lease store does not know is kept.
- `robolease-admin repair` names the entries of a lease store that this version cannot read, and
  with `--apply` copies the store and saves it without them. Exit 5 from a store it can mend names
  it.
- Four kinds of pool slot: `ios-simulator`, `ios-device`, `android-emulator`, and
  `android-device`. A simulator or emulator slot may be marked `on_request`, so that it is leased
  only by its number.
- The Claude Code adapter: by default, a session leases a simulator at its first simulator command
  and gives it back when it ends, and a guard refuses a command aimed at a device the session does
  not hold.
