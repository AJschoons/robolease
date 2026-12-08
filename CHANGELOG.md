# Changelog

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
