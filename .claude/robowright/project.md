# Project hook — robolease (this repository)

In-repo hook, per the Robowright worker handbook's `PROJECT-HOOK.md`, resolution rule 1: it travels
with every checkout. Fourteen sections, fixed order; a section that does not apply says
`None in this repository.`

This file is the maintainer's development workflow. Nothing the tool ships — the package, the docs,
the skill, the adapter — reads it or names Robowright.

Commands in §2 to §5 verified on 2026-11-26 at 4d18ee7. A row that
names a unit is written by that unit and does not exist before it; that unit's change re-verifies
the row and updates this line. Learning-topics list: none.
Every `robolease-004-claude-adapter` row of §5, those `robolease-004-claude-adapter-polish` added
included, verified on 2026-11-27 on a branch based at c72daba.
Every `robolease-005-guard` row of §5, and the session-start, install-forms and packaging rows it
changed, verified on 2026-11-27 on a branch based at e3e04ff.
Every `robolease-015-clear-keep` row of §5 verified on 2026-11-27 on a branch based at b52d444.
Every `robolease-006-reserve` row of §5 verified on 2026-11-27 on a branch based at a6d2ce7.
The Android real-device rules of §7, and the emulator trap of §12, verified on 2026-11-27 on a
branch based at a82e4a1; the rule on an `adb` client of another version is read, not run.
Every `robolease-010-android-lease` and `robolease-021-android-rebase` row of §5 verified on
2026-11-30 on a branch based at 70cb7cf.
Every `robolease-017-dogfood-fixes` row of §5, and the install-forms, `converge --check` and
retired-runtimes rows it changed, verified on 2026-11-28 on a branch based at 8c1c234.
The two lock sentences of §7, rewritten by `robolease-018-parallel-ios-followup`, read against the
launcher's lock loop on 2026-11-29 on a branch based at 3648fa3. `robolease-010-android-lease`'s
session took and released the Android lock. The iOS take ran on 2026-11-29 on that branch. The `simctl` rule of §7 rests
on `robolease-016-parallel-ios`, which ran `simctl` cycles at once on separately leased scratch
devices, and on that branch's spike, which ran one such cycle in each mixed round beside builds and
tests.
The physical iOS device rules of §7, and the `devicectl` trap of §12, verified on 2026-11-29 on a
branch based at 9a3158b, by a check that ran `list devices`, `device info` `lockState`, `details`, `apps` and
`processes`, `device process launch` and `terminate`,
`device reboot`, `device uninstall app`, and `xcodebuild -showdestinations`, `build-for-testing` and
`test-without-building` against the device, each with the Owner's yes in the session. No pairing
change has run under them.
Every `robolease-013-ios-device-lease` row of §5 verified on 2026-11-30 on a branch based at
8e3fa4f. §7's sentence on pre-authorized test-device actions was exercised once, by a reboot, on
that branch.
Every `robolease-019-on-request-slots` row of §5 verified on 2026-11-30 on a branch based at
69dd1eb.
Every `robolease-022-guard-heredoc` row of §5 verified on 2026-11-30 on a branch based at
70cb7cf.
Every `robolease-025-on-demand-lease` row of §5 verified on 2026-12-01 on a branch based at
eb8863a.
Every `robolease-026-guard-quoted-text` row of §5 verified on 2026-12-02 on a branch based at
27c94d0.
Every `robolease-011-android-pool-care` row of §5 verified on 2026-12-05 on a branch based at
7e9b87b.
Every `robolease-014-android-device-lease` row of §5 verified on 2026-12-05 on a branch based at
ab0831e. The physical Android device rules of §7 were written against that branch's real-phone check:
a socket read of `host:version`, `-P 5037 -s <serial>` on every command, one reboot, and the lock;
the install, launch and terminate pre-authorization was not run.
Every `robolease-029-phone-server-guard` row of §5 verified on 2026-12-06 on a branch based at
97a2e6c.
Every `robolease-009-release` row of §5 verified on 2026-12-07 on a branch based at 6993d42.
Every `robolease-030-store-hardening` row of §5 verified on 2026-12-08 on a branch based at 3b411e0.
Every `robolease-034-security-and-agent-skills` row of §5 verified on 2026-12-10 on a branch based at
8b9781d.
Every `robolease-035-release-0-1-1` row of §5 verified on 2026-12-10 on a branch based at 96b468a.
Every `robolease-036-release-0-1-2` row of §5 verified on 2026-12-10 on a branch based at 3a09ca4.

## 1 · Identity

| | |
|---|---|
| Origin | Set when the remote exists. An in-repo hook needs no match line |
| Main clone | Wherever this checkout is; every path below is relative to `git rev-parse --show-toplevel` |
| Base ref | `main` |
| Artifact ids | Package `robolease`; commands `robolease` and `robolease-admin` |

**Clients**

None in this repository.

**A machine may run the tool from this repo's main clone** (a pinned checkout). A session running
from a worktree edits a copy nothing runs until the Owner accepts the change.

## 2 · Preflight extras

- `git status --short` on the main clone is empty, or every line is explained in the ledger. A
  dirty main clone is not this session's to touch; note it and continue.
- `/usr/bin/python3 -c 'import sys; print(sys.version_info[:2])'` prints `(3, 9)`. Anything else:
  the Python 3.9 floor is unproven on this machine. Say so in the ledger and in the change
  description, and continue; it does not block.
- The personal-details check is wired: `/usr/bin/python3 tools/check_personal_details.py` exists
  and exits 0 over the worktree. `tests/run.sh` also runs it with `--commits main..HEAD`. Missing →
  stop, `verification-failed`.

## 3 · Worktree

Worktrees live inside the repo at `.worktrees/<slug>`, excluded by `.gitignore`.

```sh
git worktree add -b robowright/<slug> "$(git rev-parse --show-toplevel)/.worktrees/<slug>" main
```

- Branch `robowright/<slug>`, `<slug>` matching the session directory's; unit N of a stack is
  `robowright/<slug>-u<N>`.
- Teardown: removing the worktree and deleting the branch are Owner-only; hand the Owner the
  commands.

## 4 · Build

No compiled product. The build step is a syntax pass over every changed script, redirected to
`<session_dir>/evidence/build-<unit>.log`. The Python line compiles in memory and writes nothing:
`py_compile` writes bytecode under Apple's `sys.pycache_prefix` in `~/Library/Caches`, which a
sandboxed session cannot write. It also covers the extensionless shims under `bin/`.

```sh
git diff --name-only --diff-filter=d <base>..HEAD -- '*.py' bin | xargs -r /usr/bin/python3 -c 'import sys; [compile(open(f, encoding="utf-8").read(), f, "exec") for f in sys.argv[1:]]'; echo "EXIT=$?"
git diff --name-only --diff-filter=d <base>..HEAD -- '*.sh' | xargs -r -n1 bash -n; echo "EXIT=$?"
```

- **Verdict**: the two `EXIT=` lines, both `0`. Read by the `log-reader` agent or by `grep '^EXIT='`.
- **Build output directory**: none; `run.json.build_output` stays `""`.
- **Hang**: none possible; both commands finish in seconds. No output after 60 s is a machine problem.
- **Infrastructure failure**: `/usr/bin/python3` or `bash` missing. Not a verdict; stop `verification-failed`.
- **Gate command**: None in this repository.

## 5 · Tests

One runner, `tests/run.sh` (written by `robolease-000-bootstrap`), runs every `unittest` suite
under `tests/` with `/usr/bin/python3` from the repo root and ends with the personal-details
check over the whole tree and over `main..HEAD`, redirected to a log. Each unit that adds a suite
adds its row:

| Suite | Command | Ships in |
|---|---|---|
| Entry points | `/usr/bin/python3 -m unittest tests.test_entry_points` | `robolease-000-bootstrap` |
| Personal-details check | `/usr/bin/python3 -m unittest tests.test_check_personal_details` | `robolease-000-bootstrap` |
| Personal-details check: `--added`, what each commit of a range added | `/usr/bin/python3 -m unittest tests.test_check_added` | `robolease-009-release` |
| Runner | `/usr/bin/python3 -m unittest tests.test_runner` | `robolease-000-bootstrap` |
| The pages' `sh` fences: each run against the fakes, or skipped with a reason | `/usr/bin/python3 -m unittest tests.test_docs` | `robolease-009-release` |
| Packaging and instructions | `/usr/bin/python3 -m unittest tests.test_packaging` | `robolease-000-bootstrap` |
| Verbs at the entry point | `/usr/bin/python3 -m unittest tests.test_cli_verbs` | `robolease-001-ios-lease` |
| `acquire` | `/usr/bin/python3 -m unittest tests.test_acquire` | `robolease-001-ios-lease` |
| `status` | `/usr/bin/python3 -m unittest tests.test_status` | `robolease-001-ios-lease` |
| Reaping | `/usr/bin/python3 -m unittest tests.test_reaping` | `robolease-001-ios-lease` |
| `release` | `/usr/bin/python3 -m unittest tests.test_release` | `robolease-001-ios-lease` |
| Listing sources | `/usr/bin/python3 -m unittest tests.test_listing` | `robolease-001-ios-lease` |
| Unreadable state | `/usr/bin/python3 -m unittest tests.test_state_errors` | `robolease-001-ios-lease` |
| `run`'s line | `/usr/bin/python3 -m unittest tests.test_run_usage` | `robolease-002-run-wrapper` |
| Unwritable state | `/usr/bin/python3 -m unittest tests.test_unwritable_state` | `robolease-002-run-wrapper` |
| Several leases per owner | `/usr/bin/python3 -m unittest tests.test_several_leases` | `robolease-002-run-wrapper` |
| `run`: the grant | `/usr/bin/python3 -m unittest tests.test_run_grant` | `robolease-002-run-wrapper` |
| `run`: the command's environment | `/usr/bin/python3 -m unittest tests.test_run_environment` | `robolease-002-run-wrapper` |
| `run`: exit status and giving back | `/usr/bin/python3 -m unittest tests.test_run_exit` | `robolease-002-run-wrapper` |
| `run`: signals and a killed wrapper | `/usr/bin/python3 -m unittest tests.test_run_signals` | `robolease-002-run-wrapper` |
| `run`: renewal | `/usr/bin/python3 -m unittest tests.test_run_renewal` | `robolease-002-run-wrapper` |
| `--wait`'s line and what never waits | `/usr/bin/python3 -m unittest tests.test_wait_usage` | `robolease-002-run-wrapper` |
| The wanted runtime's form | `/usr/bin/python3 -m unittest tests.test_runtime_form` | `robolease-002-run-wrapper` |
| Waiting that ends in a grant | `/usr/bin/python3 -m unittest tests.test_wait_grant` | `robolease-002-run-wrapper` |
| Waiting that times out | `/usr/bin/python3 -m unittest tests.test_wait_timeout` | `robolease-002-run-wrapper` |
| First come, first served | `/usr/bin/python3 -m unittest tests.test_queue_order` | `robolease-002-run-wrapper` |
| Dead, dropped and re-added tickets | `/usr/bin/python3 -m unittest tests.test_ticket_aging` | `robolease-002-run-wrapper` |
| A signalled waiter | `/usr/bin/python3 -m unittest tests.test_wait_signals` | `robolease-002-run-wrapper` |
| The queue in the store | `/usr/bin/python3 -m unittest tests.test_ticket_store` | `robolease-002-run-wrapper` |
| `status` shows the queue | `/usr/bin/python3 -m unittest tests.test_status_waiting` | `robolease-002-run-wrapper` |
| `converge`'s line | `/usr/bin/python3 -m unittest tests.test_converge_usage` | `robolease-003-spec-converge` |
| `converge`: spec, store, listing and cache | `/usr/bin/python3 -m unittest tests.test_converge_sources` | `robolease-003-spec-converge` |
| `converge`: what it creates | `/usr/bin/python3 -m unittest tests.test_converge_create` | `robolease-003-spec-converge` |
| `converge`: what it deletes and what waits | `/usr/bin/python3 -m unittest tests.test_converge_delete` | `robolease-003-spec-converge` |
| `converge`: the store it saves | `/usr/bin/python3 -m unittest tests.test_converge_store` | `robolease-003-spec-converge` |
| A row's `runtime_id` | `/usr/bin/python3 -m unittest tests.test_runtime_id` | `robolease-003-spec-converge` |
| `converge --check` | `/usr/bin/python3 -m unittest tests.test_converge_check` | `robolease-003-spec-converge` |
| `converge`: oversized devices | `/usr/bin/python3 -m unittest tests.test_converge_size` | `robolease-003-spec-converge` |
| `converge`: retired runtimes | `/usr/bin/python3 -m unittest tests.test_converge_retired` | `robolease-003-spec-converge` |
| `bloat_gb`'s form | `/usr/bin/python3 -m unittest tests.test_bloat_gb` | `robolease-003-spec-converge` |
| `robolease-admin`'s lines | `/usr/bin/python3 -m unittest tests.test_admin_usage` | `robolease-003-spec-converge` |
| `init` | `/usr/bin/python3 -m unittest tests.test_init` | `robolease-003-spec-converge` |
| `init --prefix` | `/usr/bin/python3 -m unittest tests.test_init_adopt` | `robolease-003-spec-converge` |
| `release --force` | `/usr/bin/python3 -m unittest tests.test_force_release` | `robolease-003-spec-converge` |
| `reap` | `/usr/bin/python3 -m unittest tests.test_reap` | `robolease-003-spec-converge` |
| The queue the admin verbs save | `/usr/bin/python3 -m unittest tests.test_admin_tickets` | `robolease-003-spec-converge` |
| A name on two spec rows | `/usr/bin/python3 -m unittest tests.test_shared_row_name` | `robolease-003-spec-converge-polish` |
| `rules` | `/usr/bin/python3 -m unittest tests.test_rules` | `robolease-004-claude-adapter` |
| Session start: a payload it cannot use | `/usr/bin/python3 -m unittest tests.test_session_start_payload` | `robolease-004-claude-adapter` |
| Session start: the owner walk | `/usr/bin/python3 -m unittest tests.test_session_start_owner_walk` | `robolease-004-claude-adapter` |
| Session start: a grant, its forms, the environment file | `/usr/bin/python3 -m unittest tests.test_session_start_grant` | `robolease-004-claude-adapter` |
| Session start: no device, a start that cannot lease | `/usr/bin/python3 -m unittest tests.test_session_start_refusals` | `robolease-004-claude-adapter` |
| The plugin's manifests | `/usr/bin/python3 -m unittest tests.test_plugin_manifest` | `robolease-004-claude-adapter` |
| `release` marks before it fetches | `/usr/bin/python3 -m unittest tests.test_release_order` | `robolease-004-claude-adapter` |
| Session end gives the devices back | `/usr/bin/python3 -m unittest tests.test_session_end_release` | `robolease-004-claude-adapter` |
| Session end within its wait | `/usr/bin/python3 -m unittest tests.test_session_end_wait` | `robolease-004-claude-adapter` |
| The install forms, the marketplace file, the skill | `/usr/bin/python3 -m unittest tests.test_install_forms` | `robolease-004-claude-adapter` |
| An abandoned release finished | `/usr/bin/python3 -m unittest tests.test_abandoned_release_finish` | `robolease-004-claude-adapter` |
| An abandoned release `status` and `converge` leave | `/usr/bin/python3 -m unittest tests.test_abandoned_release_left` | `robolease-004-claude-adapter` |
| An abandoned release beside other commands | `/usr/bin/python3 -m unittest tests.test_abandoned_release_concurrent` | `robolease-004-claude-adapter` |
| Session start: the owner line on every path and the file's last newline | `/usr/bin/python3 -m unittest tests.test_session_start_owner_line` | `robolease-004-claude-adapter` |
| Session start: no free device, the block and a `systemMessage` | `/usr/bin/python3 -m unittest tests.test_session_start_no_free_device` | `robolease-004-claude-adapter` |
| Session start and end: a NUL in the payload | `/usr/bin/python3 -m unittest tests.test_session_payload_nul` | `robolease-004-claude-adapter` |
| Session start: the folder made absolute and normal | `/usr/bin/python3 -m unittest tests.test_session_start_folder_normal` | `robolease-004-claude-adapter` |
| The guard: `simctl` | `/usr/bin/python3 -m unittest tests.test_guard_simctl` | `robolease-005-guard` |
| The guard: `xcodebuild` | `/usr/bin/python3 -m unittest tests.test_guard_xcodebuild` | `robolease-005-guard` |
| The guard: `killall`, `pkill`, `robolease` and `robolease-admin` | `/usr/bin/python3 -m unittest tests.test_guard_other_commands` | `robolease-005-guard` |
| The guard: segments and opaque text | `/usr/bin/python3 -m unittest tests.test_guard_segments` | `robolease-005-guard` |
| The guard: what it reads before it judges | `/usr/bin/python3 -m unittest tests.test_guard_payload` | `robolease-005-guard` |
| The guard: what the session holds, and the reason | `/usr/bin/python3 -m unittest tests.test_guard_held_ids` | `robolease-005-guard` |
| The guard: no pool, and a `status` it cannot read | `/usr/bin/python3 -m unittest tests.test_guard_unreadable_status` | `robolease-005-guard` |
| The guard: the simulator tool's input | `/usr/bin/python3 -m unittest tests.test_guard_tool_input` | `robolease-005-guard` |
| `acquire --inherit` | `/usr/bin/python3 -m unittest tests.test_acquire_inherit` | `robolease-015-clear-keep` |
| `release --keep-pid-evidence` | `/usr/bin/python3 -m unittest tests.test_release_keep_pid_evidence` | `robolease-015-clear-keep` |
| Session end on `/clear` and `/resume` | `/usr/bin/python3 -m unittest tests.test_session_end_clear` | `robolease-015-clear-keep` |
| Session start after `/clear` and `/resume` | `/usr/bin/python3 -m unittest tests.test_session_start_inherit` | `robolease-015-clear-keep` |
| `/clear` and `/resume` keep the session's device | `/usr/bin/python3 -m unittest tests.test_session_clear_keeps_device` | `robolease-015-clear-keep` |
| `reserve` | `/usr/bin/python3 -m unittest tests.test_reserve` | `robolease-006-reserve` |
| A reserved slot is granted to no request | `/usr/bin/python3 -m unittest tests.test_reserved_not_granted` | `robolease-006-reserve` |
| A reservation every command keeps | `/usr/bin/python3 -m unittest tests.test_reservation_stays` | `robolease-006-reserve` |
| `unreserve` | `/usr/bin/python3 -m unittest tests.test_unreserve` | `robolease-006-reserve` |
| Reservations in the store | `/usr/bin/python3 -m unittest tests.test_reservation_store` | `robolease-006-reserve` |
| A guard command with its script missing | `/usr/bin/python3 -m unittest tests.test_guard_missing_script` | `robolease-017-dogfood-fixes` |
| A verb's `--help` | `/usr/bin/python3 -m unittest tests.test_verb_help` | `robolease-017-dogfood-fixes` |
| A device row | `/usr/bin/python3 -m unittest tests.test_device_row` | `robolease-013-ios-device-lease` |
| `acquire` of a device, by kind and by slot | `/usr/bin/python3 -m unittest tests.test_device_acquire` | `robolease-013-ios-device-lease` |
| The device listing | `/usr/bin/python3 -m unittest tests.test_device_listing` | `robolease-013-ios-device-lease` |
| `status` of a device slot | `/usr/bin/python3 -m unittest tests.test_device_status` | `robolease-013-ios-device-lease` |
| Releasing a device leaves it alone | `/usr/bin/python3 -m unittest tests.test_device_release` | `robolease-013-ios-device-lease` |
| Reaping a device lease | `/usr/bin/python3 -m unittest tests.test_device_reaping` | `robolease-013-ios-device-lease` |
| `converge` beside a device row | `/usr/bin/python3 -m unittest tests.test_device_converge` | `robolease-013-ios-device-lease` |
| Nothing `devicectl` wrote is printed | `/usr/bin/python3 -m unittest tests.test_device_printed_text` | `robolease-013-ios-device-lease` |
| Why a device is unavailable | `/usr/bin/python3 -m unittest tests.test_device_reasons` | `robolease-013-ios-device-lease` |
| The wake call | `/usr/bin/python3 -m unittest tests.test_device_wake` | `robolease-013-ios-device-lease` |
| Waiting for a device | `/usr/bin/python3 -m unittest tests.test_device_waiting` | `robolease-013-ios-device-lease` |
| A device holder asks again | `/usr/bin/python3 -m unittest tests.test_device_owner_again` | `robolease-013-ios-device-lease` |
| `run` with a device | `/usr/bin/python3 -m unittest tests.test_device_run` | `robolease-013-ios-device-lease` |
| The maintainer's verbs on a device slot | `/usr/bin/python3 -m unittest tests.test_device_admin` | `robolease-013-ios-device-lease` |
| The guard: `devicectl` reads | `/usr/bin/python3 -m unittest tests.test_guard_devicectl_reads` | `robolease-013-ios-device-lease` |
| The guard: `devicectl` at a held device, and how it is named | `/usr/bin/python3 -m unittest tests.test_guard_devicectl_held` | `robolease-013-ios-device-lease` |
| The guard: `devicectl` refused for every session | `/usr/bin/python3 -m unittest tests.test_guard_devicectl_refused` | `robolease-013-ios-device-lease` |
| The guard: what each kind of held device allows | `/usr/bin/python3 -m unittest tests.test_guard_devicectl_kinds` | `robolease-013-ios-device-lease` |
| The guard: the refusal names what is held by kind | `/usr/bin/python3 -m unittest tests.test_guard_devicectl_reason` | `robolease-013-ios-device-lease` |
| The guard: its base paths for `devicectl` | `/usr/bin/python3 -m unittest tests.test_guard_devicectl_unchanged` | `robolease-013-ios-device-lease` |
| The instructions carry the device facts | `/usr/bin/python3 -m unittest tests.test_device_instructions` | `robolease-013-ios-device-lease` |
| Held-out examples for the device guard and instructions | `/usr/bin/python3 -m unittest tests.test_device_held_out` | `robolease-013-ios-device-lease` |
| A row's `on_request` | `/usr/bin/python3 -m unittest tests.test_on_request_row` | `robolease-019-on-request-slots` |
| A bare request never gets an on-request slot | `/usr/bin/python3 -m unittest tests.test_on_request_bare` | `robolease-019-on-request-slots` |
| `acquire --slot` on any slot | `/usr/bin/python3 -m unittest tests.test_slot_request` | `robolease-019-on-request-slots` |
| A slot request beside the owner's other leases | `/usr/bin/python3 -m unittest tests.test_slot_owner_again` | `robolease-019-on-request-slots` |
| Waiting for a slot, and what a slot ticket holds back | `/usr/bin/python3 -m unittest tests.test_slot_queue` | `robolease-019-on-request-slots` |
| `run --slot`, `status` and the guard beside on-request slots | `/usr/bin/python3 -m unittest tests.test_on_request_run_status` | `robolease-019-on-request-slots` |
| The maintainer's verbs on an on-request slot | `/usr/bin/python3 -m unittest tests.test_on_request_admin` | `robolease-019-on-request-slots` |
| The guard: a here-document body that is only data | `/usr/bin/python3 -m unittest tests.test_guard_heredoc` | `robolease-022-guard-heredoc` |
| The Android row's form | `/usr/bin/python3 -m unittest tests.test_android_spec_row` | `robolease-010-android-lease` |
| `--kind` | `/usr/bin/python3 -m unittest tests.test_android_kind` | `robolease-010-android-lease` |
| An AVD's membership and the AVD listing | `/usr/bin/python3 -m unittest tests.test_android_membership` | `robolease-010-android-lease` |
| Starting an emulator | `/usr/bin/python3 -m unittest tests.test_android_start` | `robolease-010-android-lease` |
| Stopping an emulator on `release` | `/usr/bin/python3 -m unittest tests.test_android_stop` | `robolease-010-android-lease` |
| `status` on an emulator slot | `/usr/bin/python3 -m unittest tests.test_android_status` | `robolease-010-android-lease` |
| Where the Android SDK is | `/usr/bin/python3 -m unittest tests.test_android_sdk` | `robolease-010-android-lease` |
| `robolease-admin` on an emulator slot | `/usr/bin/python3 -m unittest tests.test_android_admin` | `robolease-010-android-lease` |
| A start that fails | `/usr/bin/python3 -m unittest tests.test_android_failed_start` | `robolease-010-android-lease` |
| A start cut short by a signal or a force release | `/usr/bin/python3 -m unittest tests.test_android_start_cut_short` | `robolease-010-android-lease` |
| A stop's limits | `/usr/bin/python3 -m unittest tests.test_android_stop_limits` | `robolease-010-android-lease` |
| Reaping an emulator lease | `/usr/bin/python3 -m unittest tests.test_android_reaping` | `robolease-010-android-lease` |
| An abandoned start | `/usr/bin/python3 -m unittest tests.test_android_abandoned_start` | `robolease-010-android-lease` |
| The owner asks again | `/usr/bin/python3 -m unittest tests.test_android_owner_asks_again` | `robolease-010-android-lease` |
| `run` with emulators | `/usr/bin/python3 -m unittest tests.test_android_run` | `robolease-010-android-lease` |
| `run`: a start that fails | `/usr/bin/python3 -m unittest tests.test_android_run_failed_start` | `robolease-010-android-lease` |
| `run`: waiting starts do not age | `/usr/bin/python3 -m unittest tests.test_android_run_waiting_starts` | `robolease-010-android-lease` |
| A grant does not age while its command stops abandoned leases | `/usr/bin/python3 -m unittest tests.test_android_grant_during_stops` | `robolease-010-android-lease` |
| Other runs and the Android variables | `/usr/bin/python3 -m unittest tests.test_android_run_other_runs` | `robolease-010-android-lease` |
| A killed wrapper's emulator | `/usr/bin/python3 -m unittest tests.test_android_run_killed` | `robolease-010-android-lease` |
| Waiting for an emulator, and tickets' kind | `/usr/bin/python3 -m unittest tests.test_android_wait` | `robolease-010-android-lease` |
| The Android facts in `rules` | `/usr/bin/python3 -m unittest tests.test_android_instructions` | `robolease-010-android-lease` |
| A row of each kind, and `on_request` on an Android row | `/usr/bin/python3 -m unittest tests.test_three_kind_row` | `robolease-021-android-rebase` |
| A kind request never gets an on-request Android slot | `/usr/bin/python3 -m unittest tests.test_android_on_request_kind` | `robolease-021-android-rebase` |
| `--slot` on an Android slot | `/usr/bin/python3 -m unittest tests.test_android_slot_request` | `robolease-021-android-rebase` |
| The owner asks again for an Android slot | `/usr/bin/python3 -m unittest tests.test_android_slot_owner_again` | `robolease-021-android-rebase` |
| The queue across three kinds | `/usr/bin/python3 -m unittest tests.test_three_kind_queue` | `robolease-021-android-rebase` |
| `run` and `release` across three kinds | `/usr/bin/python3 -m unittest tests.test_three_kind_run_release` | `robolease-021-android-rebase` |
| `status` across three kinds | `/usr/bin/python3 -m unittest tests.test_three_kind_status` | `robolease-021-android-rebase` |
| Reaping across three kinds | `/usr/bin/python3 -m unittest tests.test_three_kind_reaping` | `robolease-021-android-rebase` |
| The maintainer's verbs and the guard across three kinds | `/usr/bin/python3 -m unittest tests.test_three_kind_admin` | `robolease-021-android-rebase` |
| Three kinds in `rules`, the help and the two texts | `/usr/bin/python3 -m unittest tests.test_three_kind_rules` | `robolease-021-android-rebase` |
| The guard leases a simulator at a session's first need | `/usr/bin/python3 -m unittest tests.test_guard_first_need_lease` | `robolease-025-on-demand-lease` |
| The guard's answers where it leases nothing | `/usr/bin/python3 -m unittest tests.test_guard_first_need_unchanged` | `robolease-025-on-demand-lease` |
| Session start on demand, `force` and `off` | `/usr/bin/python3 -m unittest tests.test_session_start_on_demand` | `robolease-025-on-demand-lease` |
| Session end in any folder | `/usr/bin/python3 -m unittest tests.test_session_end_any_folder` | `robolease-025-on-demand-lease` |
| A switch start takes a held simulator over, or leases nothing | `/usr/bin/python3 -m unittest tests.test_session_switch_take_over` | `robolease-025-on-demand-lease` |
| `/clear` across a first-need lease and across nothing held | `/usr/bin/python3 -m unittest tests.test_session_switch_round_trip` | `robolease-025-on-demand-lease` |
| Session start after compaction | `/usr/bin/python3 -m unittest tests.test_session_compact_start` | `robolease-025-on-demand-lease` |
| The guard: a quoted `grep` pattern is text, and every other command is decided as at the base | `/usr/bin/python3 -m unittest tests.test_guard_quoted_text` | `robolease-026-guard-quoted-text` |
| The guard: a device named by a shell variable, and the first-need refusal's owner | `/usr/bin/python3 -m unittest tests.test_guard_refusal_words` | `robolease-026-guard-quoted-text` |
| Session start: a start that leases nothing prints nothing, and the blocks name no `/clear` | `/usr/bin/python3 -m unittest tests.test_session_start_silent` | `robolease-026-guard-quoted-text` |
| A walk file that cannot be loaded | `/usr/bin/python3 -m unittest tests.test_walk_file_unloadable` | `robolease-026-guard-quoted-text` |
| An Android row's `system_image`: its form, the kinds that refuse it, and `status` as without it | `/usr/bin/python3 -m unittest tests.test_android_system_image_row` | `robolease-011-android-pool-care` |
| `converge` for an Android row with no AVD: would create, created, the config it writes, skipped, no image | `/usr/bin/python3 -m unittest tests.test_android_converge_create` | `robolease-011-android-pool-care` |
| `converge` never changes an existing AVD and stops at a lone `.ini` or `.avd` | `/usr/bin/python3 -m unittest tests.test_android_converge_existing` | `robolease-011-android-pool-care` |
| An AVD create that fails leaves no `.ini`; a missing AVD home is made | `/usr/bin/python3 -m unittest tests.test_android_converge_failed` | `robolease-011-android-pool-care` |
| `converge --check` for Android rows | `/usr/bin/python3 -m unittest tests.test_android_converge_check` | `robolease-011-android-pool-care` |
| `converge` on an Android-only spec runs no `xcrun`; a mixed spec prints simulator lines first | `/usr/bin/python3 -m unittest tests.test_android_converge_sources` | `robolease-011-android-pool-care` |
| The AVD home's search order | `/usr/bin/python3 -m unittest tests.test_avd_home` | `robolease-011-android-pool-care` |
| Membership read from the AVD home's `.ini` files | `/usr/bin/python3 -m unittest tests.test_avd_home_listing` | `robolease-011-android-pool-care` |
| The guard: `adb` in the held form, and what counts as held | `/usr/bin/python3 -m unittest tests.test_guard_android_held` | `robolease-011-android-pool-care` |
| The guard: `adb`, `emulator` and `avdmanager` refused, and the reasons | `/usr/bin/python3 -m unittest tests.test_guard_android_refused` | `robolease-011-android-pool-care` |
| The guard: Android reads every session runs | `/usr/bin/python3 -m unittest tests.test_guard_android_every_session` | `robolease-011-android-pool-care` |
| The guard: Android tools with no emulator slot, and a `status` it cannot read | `/usr/bin/python3 -m unittest tests.test_guard_android_status` | `robolease-011-android-pool-care` |
| The guard: the word test for an Android tool, and opaque text | `/usr/bin/python3 -m unittest tests.test_guard_android_words` | `robolease-011-android-pool-care` |
| The guard: an emulator's AVD name is never a held simulator | `/usr/bin/python3 -m unittest tests.test_guard_android_simulator_ids` | `robolease-011-android-pool-care` |
| The adapter's texts carry the Android rules | `/usr/bin/python3 -m unittest tests.test_guard_android_texts` | `robolease-011-android-pool-care` |
| The exit-6 message names the log only when the emulator was launched | `/usr/bin/python3 -m unittest tests.test_android_exit_6_message` | `robolease-011-android-pool-care` |
| An emulator a killed start left with no record is ended by console command, its AVD checked | `/usr/bin/python3 -m unittest tests.test_android_unrecorded_emulator` | `robolease-011-android-pool-care` |
| `status` for an Android-only spec reads no simulator listing | `/usr/bin/python3 -m unittest tests.test_android_only_status` | `robolease-011-android-pool-care` |
| `status` with simulator rows as at the base | `/usr/bin/python3 -m unittest tests.test_android_status_as_at_base` | `robolease-011-android-pool-care` |
| `rules` and `AGENTS.md` carry the Android pool's row key, converge and the `adb` form | `/usr/bin/python3 -m unittest tests.test_android_pool_care_texts` | `robolease-011-android-pool-care` |
| No command lists AVDs by process | `/usr/bin/python3 -m unittest tests.test_android_no_avd_list` | `robolease-011-android-pool-care` |
| An AVD home that cannot be read reaps nothing as vanished | `/usr/bin/python3 -m unittest tests.test_android_unreadable_avd_home` | `robolease-011-android-pool-care` |
| An Android device row's form | `/usr/bin/python3 -m unittest tests.test_android_device_row` | `robolease-014-android-device-lease` |
| `acquire` of an Android device, by kind and by slot, and what other requests get | `/usr/bin/python3 -m unittest tests.test_android_device_acquire` | `robolease-014-android-device-lease` |
| Why an Android device is unavailable | `/usr/bin/python3 -m unittest tests.test_android_device_reasons` | `robolease-014-android-device-lease` |
| The default adb server's device listing, and when it cannot be read | `/usr/bin/python3 -m unittest tests.test_android_device_listing` | `robolease-014-android-device-lease` |
| `status` of an Android device slot | `/usr/bin/python3 -m unittest tests.test_android_device_status` | `robolease-014-android-device-lease` |
| Releasing an Android device leaves it alone | `/usr/bin/python3 -m unittest tests.test_android_device_release` | `robolease-014-android-device-lease` |
| Reaping an Android device lease | `/usr/bin/python3 -m unittest tests.test_android_device_reaping` | `robolease-014-android-device-lease` |
| Waiting for an Android device | `/usr/bin/python3 -m unittest tests.test_android_device_waiting` | `robolease-014-android-device-lease` |
| An Android device holder asks again | `/usr/bin/python3 -m unittest tests.test_android_device_owner_again` | `robolease-014-android-device-lease` |
| `run` with an Android device | `/usr/bin/python3 -m unittest tests.test_android_device_run` | `robolease-014-android-device-lease` |
| The maintainer's verbs on an Android device slot | `/usr/bin/python3 -m unittest tests.test_android_device_admin` | `robolease-014-android-device-lease` |
| Nothing the adb server wrote is printed | `/usr/bin/python3 -m unittest tests.test_android_device_printed_text` | `robolease-014-android-device-lease` |
| The guard: a held phone's serial in the held form, and what counts as a held phone | `/usr/bin/python3 -m unittest tests.test_guard_android_device_held` | `robolease-014-android-device-lease` |
| The guard: `adb` at a phone not held, or not in the held form | `/usr/bin/python3 -m unittest tests.test_guard_android_device_refused` | `robolease-014-android-device-lease` |
| The guard: a phone holder's reboot, server and transport commands; an emulator's pair judged by the emulator rules | `/usr/bin/python3 -m unittest tests.test_guard_android_device_life` | `robolease-014-android-device-lease` |
| The guard: a phone's slot alone brings the Android rules in | `/usr/bin/python3 -m unittest tests.test_guard_android_device_status` | `robolease-014-android-device-lease` |
| The guard: the refusal names held phones, and never a phone request | `/usr/bin/python3 -m unittest tests.test_guard_android_device_reason` | `robolease-014-android-device-lease` |
| The instructions for a physical Android device, by token | `/usr/bin/python3 -m unittest tests.test_android_device_instructions` | `robolease-014-android-device-lease` |
| Held-out examples for the guard on an Android phone | `/usr/bin/python3 -m unittest tests.test_android_device_held_out` | `robolease-014-android-device-lease` |
| The guard: a held phone's words past `wait-for-`, behind `shell` options, `exec-out` and `exec-in`; the `emulator` start refusal on a pool with no emulator slot | `/usr/bin/python3 -m unittest tests.test_guard_android_device_words` | `robolease-029-phone-server-guard` |
| An error no handler names: one line and exit 7, the debug traceback, `run`'s give-back, and the exits kept | `/usr/bin/python3 -m unittest tests.test_internal_error` | `robolease-030-store-hardening` |
| A lease of a kind this version does not know: kept, holding its slot, never reaped, inherited or given back by its owner, removed by `release --force`; the kind form | `/usr/bin/python3 -m unittest tests.test_unknown_kind_lease` | `robolease-030-store-hardening` |
| `status` for a slot such a lease holds: `leased`, `lease_kind`, nothing else of the lease | `/usr/bin/python3 -m unittest tests.test_unknown_kind_status` | `robolease-030-store-hardening` |
| A top-level key and a ticket of a kind this version does not know are kept | `/usr/bin/python3 -m unittest tests.test_unknown_store_entries` | `robolease-030-store-hardening` |
| The pages on what this version does not know | `/usr/bin/python3 -m unittest tests.test_unknown_kind_pages` | `robolease-030-store-hardening` |
| `robolease-admin repair`: the dry run, `--apply`'s copy and save, what it sets aside and keeps, a newer store left alone, and the exit-5 line that names it | `/usr/bin/python3 -m unittest tests.test_repair` | `robolease-030-store-hardening` |
| The pages on `repair`, the exit-5 rule, and the guard's loop, wrapper and variable gaps | `/usr/bin/python3 -m unittest tests.test_repair_pages` | `robolease-030-store-hardening` |
| The security page and the signers file: the recipe, the trust model's words, no address, the bound; one line in the allowed-signers form | `/usr/bin/python3 -m unittest tests.test_security_page` | `robolease-034-security-and-agent-skills` |
| The two agent skills and the agents page: the format's front matter, the bounds, only verbs and options the parsers have, `robolease-admin` the person's, the setup skill's fences run, the prompt | `/usr/bin/python3 -m unittest tests.test_agent_skills` | `robolease-034-security-and-agent-skills` |
| `robolease-admin skills`: the copy, a file with the same bytes, a file in the way and `--replace`, symbolic links, where the skills are found, a folder it cannot write, no pool state, help that names no harness | `/usr/bin/python3 -m unittest tests.test_admin_skills` | `robolease-035-release-0-1-1` |
| Every `SKILL.md` in the checkout, found by walking it: front matter of `key: value` lines only, each value clear of the shapes YAML refuses in a plain scalar, the format's name and description bounds | `/usr/bin/python3 -m unittest tests.test_skill_front_matter` | `robolease-036-release-0-1-2` |
| Personal-details check, whole tree | `/usr/bin/python3 tools/check_personal_details.py`; the runner also runs it with `--commits main..HEAD` | `robolease-000-bootstrap` |

- **Verdict lines**: `Ran N tests in …` then `OK`, or `FAILED (failures=F, errors=E)`; exit code
  `0` / `1`. Counts are test cases. `tests/run.sh` prints one line per suite and ends `EXIT=<n>`.
  Read by `log-reader` or `tail -3`; never a grep for a test name.
- **Scoping**: `/usr/bin/python3 -m unittest <module>.<Class>.<test>` from the repo root; a unit
  that adds no suite runs none scoped and still owes the whole-suite run below.
- **Hang**: every suite fakes `xcrun`, `adb` and `emulator` and runs in a scratch `HOME`, so each
  finishes in about a minute or less. No line for 120 s is a hang. Kill, re-run once; twice is a
  gate failure.
- **Infrastructure failure**: `/usr/bin/python3` missing. Not a verdict.
- **Whole suite** = `tests/run.sh`.
- **Source-file patterns** (a commit touching any owes the whole suite): `*.py`, `*.sh`, and any
  `*.json` the package or an adapter loads. Markdown and evidence owe nothing.

## 6 · Kind checks

- **`behavior`**: the `bdd` standard — `worker-spec` writes the behavior table and failing tests
  from the brief before the implementation; red evidence before the first implementing commit. For
  a behavior ported from an earlier tool, the expected values come from the characterization table
  the brief cites, never from the earlier tool's code.
- **`tests`**: the `load-bearing-tests` skill; one mutation per new test that must redden it.
- **`docs`**: `doc-gate` through the `reviewer-docs` agent on every prose file the unit added or
  rewrote, ledger under `<session_dir>/reviews/`. A skill file also passes the
  `writing-for-agents` skill's checks.
- **`refactor`**: every row of `git diff -M --name-status <base>..HEAD` is `R100` or `D`, or the
  brief names the row; then the whole suite.
- **`ui`**: None in this repository.

## 7 · Device

**The suites need none.** They fake `xcrun`, `adb` and `emulator` and use a scratch `HOME`;
`run.json.locks` is `[]` for a unit with no real-device check.

**A real-device check runs only when the brief asks for one**, and then under these rules:

- It touches only devices it created itself, named `RoboLease Test <n>`, and deletes them before
  handoff and on an early stop. It never boots, shuts down, erases or deletes any other device.
- The pool spec and the lease store it uses are under the session's scratch directory, passed by
  the tool's own flag or environment override. It never reads or writes the machine's real spec or
  store.
- One `simctl` command at a time on any one device. Commands run at once only on devices each held
  by a separate lease. Never `simctl shutdown all`, `simctl erase all` or `killall Simulator`.
- Evidence (the command, its output, a `simctl list` before and after) goes to
  `<session_dir>/evidence/<unit>/`.
- **Lock**: `ios-build`, added to `run.json.locks` by the brief. It protects simulator state shared
  by every session on the machine. The launcher only refuses to start a second holder; it never
  creates or removes the lock. The session takes it before its first device or build command, and
  again on every resume, and releases it at finish and on every stop. A rotation keeps it: the
  rotated session finds it already held under its own directory. The Robowright iOS plugin's
  lock section (its §6) says how, and what a failed take means.

**An Android real-device check** runs only when the brief asks for one, under these rules:

- It touches only AVDs it created itself, named `RoboLease_Test_<n>`, in an AVD home under the
  session's scratch directory, named by `ANDROID_AVD_HOME` on every `emulator` command that starts
  an emulator or lists the check's AVDs. Its before-and-after listing of the user's AVDs reads and
  starts nothing. It deletes its AVDs before handoff and on an early stop. It never starts, stops,
  wipes or deletes another AVD, and never writes the user's AVD directory.
- It stops only emulators it started, by console command (`adb emu kill`) or by the pid it holds;
  never by process name, never with `adb kill-server` on a server it did not start, and never by
  powering the guest off (`adb shell reboot -p`), which can save a snapshot the AVD then cannot
  boot from.
- It names its own adb server port, with `adb -P <port>` on every `adb` command that reaches a
  server and `ANDROID_ADB_SERVER_PORT` in every emulator's environment, unless the brief asks for a
  command without them to see what it does. An emulator started without that variable announces
  itself to the default server. It picks console ports above adb's default scan range: an adb server
  that starts after an emulator in that range lists it, whatever server the emulator was told of. It
  never starts, uses or kills the default adb server; the one exception is `adb devices` against it,
  named by its port, when the brief allows it and a server already listens there. What that server
  lists may include the user's own devices; the evidence keeps their serials out of anything the
  repository holds.
- The emulator runs outside the sandbox, through the permission gate (§12). Nothing else needs
  to: only `emulator`, and the check's own scripts that start it, go outside it.
- Every `adb` and `emulator` command uses the SDK's tools by full path: an `adb` client of another
  version restarts the server it reaches.
- Every emulator is headless: `-no-window -no-audio`.
- Evidence (every command, its output, and the AVD list and the listening ports before and after)
  goes to `<session_dir>/evidence/<unit>/`, and any file the run left outside its scratch directory
  is listed in the change description. An emulator writes files in the user's home whatever its
  AVD home, under the Android directory and beside it.
- **Lock**: `android-emulator`, added to `run.json.locks` by the brief. It protects the emulators,
  console ports and adb servers shared by every session on the machine. The launcher only refuses
  to start a second holder, at `<sessions root>/.android-emulator-lock`; it never creates or
  removes the lock. The session takes it before its first `emulator` or `adb` command, and again
  on every resume: `mkdir` of that path with no `-p`, then the session directory as the first line
  of `owner` inside it. It releases it at finish and on every stop, with `rm -rf` of that
  directory, only when `owner` names this session; a rotation keeps it, and the rotated session
  finds it already held. If the `mkdir` fails: `owner` names this
  session → continue; a live holder → stop; a stale holder → clear it, retake it, and note it in
  the ledger.

**A physical Android device check** runs only when the brief asks for one, under these rules:

- It addresses only the test devices the brief names, by `-P 5037 -s <serial>` on every `adb`
  command but `adb version`, which reaches no server, with the SDK's `adb` by full path.
- It never starts, kills or restarts the default adb server, and never runs `connect`,
  `disconnect`, `pair`, `usb`, `tcpip`, `root`, `detach` or `attach`.
- It runs an `adb` client at 5037 only after a socket read of `host:version` shows the server's
  version is the client's: an `adb` client of another version restarts the server it reaches. With
  nothing listening on 5037, its rows are `blocked`; it starts no server.
- On a test device the brief names, the brief may pre-authorize reboot, launch and terminate, and
  installing and removing a throwaway app; the brief's words then stand in for the typed yes for
  those actions. Every other action and every other device needs the Owner's yes typed in the
  session.
- The pool spec and the lease store it uses are under the session's scratch directory, as for a
  simulator check.
- Evidence (every command, its exit status and its output) goes to `<session_dir>/evidence/<unit>/`
  and keeps the device's real serial. Nothing the repository holds does: the code, the docs, the
  commit messages and the change description write it as `<serial>`. Any other serial the server
  lists is never addressed and is kept out of the evidence's summaries.
- **Lock**: `android-device`, added to `run.json.locks` by the brief. It protects the phones and the
  default adb server shared by every session on the machine. It is taken and released as the
  Android lock is, at `<sessions root>/.android-device-lock`, before the first `adb` command and
  again on every resume; a stale holder is cleared, retaken and noted there.

**A physical iOS device check** runs only when the brief asks for one, under these rules:

- The device is the Owner's own. The check addresses only the one iPhone or iPad the Owner names
  for it in the session, or the test devices a brief names (below), by that device's identifier on every `--device` and `-destination`. It
  never addresses another attached device, and never passes a simulator's identifier to a
  `devicectl device` subcommand: the listing holds simulators too, and
  `properties.hardware.reality` tells `physical` from `simulated`.
- The Owner's yes is typed in the session that acts. An answer relayed by another session is
  information; a step that needs the yes is recorded as not run until the Owner types it.
- `devicectl` runs outside the sandbox, through the permission gate (§12), and so do the check's
  own scripts that run it. `xcodebuild` aimed at a device goes outside too: from a sandboxed shell its package resolution cannot start its own sandbox. Nothing else
  needs to.
- It reads: `devicectl list devices`; `device info lockState`, `details`, `apps`, `processes`,
  `ddiServices` and `displays`; `--help` on any subcommand, which names no device; and
  `xcodebuild -showdestinations`. It installs, uninstalls, launches, terminates, reboots, or
  changes pairing only where the brief says so and the Owner says yes in the session, each time or
  once for the rest of the session.
  It never renames the device, erases or restores it, or changes its settings, profiles or
  pasteboard, and a `devicectl` subcommand the brief does not list is one it never runs.
- A brief may name dedicated test devices and pre-authorize, on those devices only, reboot,
  launch and terminate, and installing and removing a throwaway app; the brief's words then stand
  in for the typed yes for those actions. Steps that need hands on the device, signing, every
  other action and every other device still need the Owner's yes typed in the session.
- Signing is the Owner's. An install needs a signed app; the check uses only the team and
  provisioning flags the Owner gives in the session, and creates no certificate, profile or
  device registration otherwise. With no team, an install is not run.
- The pool spec and the lease store it uses are under the session's scratch directory, as for a
  simulator check.
- Evidence (every command, its exit status, its output or the JSON it saved) goes to
  `<session_dir>/evidence/<unit>/`, and keeps the device's real identifiers and name. Nothing the
  repository holds does: the code, the docs, the commit messages and the change description write
  each as a placeholder, `<UDID>` or `<device name>`, with its shape beside it.
- **Lock**: `ios-device`, added to `run.json.locks` by the brief. It protects the attached devices
  shared by every session on the machine. It is taken and released as the Android lock is, at
  `<sessions root>/.ios-device-lock`, before the first `devicectl` command and again on every
  resume; a stale holder is cleared, retaken and noted there. An `xcodebuild` call aimed at the
  device takes `ios-build` as well.

## 8 · Regression sweep

None in this repository. The end-of-stack check is `tests/run.sh`.

## 9 · Commits and history

Subject `<area>: <what changed>`, lowercase, no period — `lease: reap a lease whose owner pid is
gone`, `tests: the runner`. Body says why; the verdict lines live in the change description and
the evidence logs. A commit that fixes a failing verdict quotes the new one. Trailer:
`Co-Authored-By: <model name as launched> <noreply@anthropic.com>`. The commit tool is the machine
profile's. No history rewriting on `main`; fold-and-restack only on the session's own
`robowright/` branches, with a backup ref `backup/<slug>/<name>` first and
`git diff <backup> <rewritten>` empty for the tip after.

## 10 · Publishing

publish_strategy: local-branch

**Published means: a local branch in the Robowright Session's worktree, plus the Explainer's owner
brief in the project folder's owner-brief directory.**

**Nothing is pushed. No pull requests.**

**Accepting.** Finished work is integrated into local `main` only when the Owner accepts it. A
branch behind local `main` is rebased first; the script squashes it onto local `main`,
fast-forwards, and prints the worktree teardown, which is the Owner's too. **The Owner pushes.**
No role does.
Every accept is signed (`-S`), a direct build's `accept.sh --direct` line included: a checkout
updated under a signature check refuses an unsigned tip.

accept: ~/.claude/skills/lead/scripts/accept.sh -S --tip <tip> --message <session_dir>/prs/<unit>/commit-message.txt <session_dir> — the Owner runs it, `<tip>` the full id of the branch tip that was reviewed

**What a finished change carries.** One change description for the whole change, at
`<session_dir>/prs/<unit>.md`: what changed and why, how it was verified (verdict lines quoted),
and what is still owed. Plain Markdown, no pull-request template. Beside it, the squash message at
`<session_dir>/prs/<unit>/commit-message.txt`, following §9. **Review-size ceiling:** under 300
lines of core logic per change, a ceiling and not a target. **Base for the next brief:** local
`main`, always; a predecessor branch not yet in `main` is not a valid base.

Plus, for this repository: **a change that adds or rewrites text a user reads lists it in the
change description under a "copy for the Owner" heading** — README and docs passages, command
help, and error messages, each quoted with its file and line.

## 11 · Toolbelt map

None in this repository. No MCP servers: no brief here names one in `run.json.mcp`.

## 12 · Traps

- **A test never calls the real `xcrun`, `adb` or `emulator`, and never reads or writes the real
  `$HOME`.** A fake on `PATH` and a scratch `HOME`, every suite.
- **`python3` on `PATH` may be newer than 3.9.** Verdicts come from `/usr/bin/python3`. Python 3.9
  has no `tomllib`, no `match` statement, and no `X | Y` in an annotation evaluated at run time.
- **Standard library only.** A third-party import is a new dependency, which is the Owner's call.
- **This repository becomes public with its whole history.** From the first commit: invented
  examples only. No home-directory path with a real user name, no real device identifier, no
  session id, no measurement from a real run, no name of a person, employer or private repository.
  The personal-details check is a tripwire, not a review.
- **Robowright is named in this file and nowhere else.** The package, docs, skill and adapter
  never name it or read its paths.
- **A sandboxed shell may refuse a script's `simctl` subprocess** while allowing a direct
  `xcrun simctl` call. Unverified against the harness's docs. In a real-device check that failure
  is infrastructure, not a red.
- **The Android emulator does not run in a sandboxed shell**: it dies before it starts, `-version`
  included. `adb` does run there, against a server started inside the sandbox or outside it. A
  check runs `emulator` outside the sandbox, and an agent's `adb` calls need no exception.
- **`devicectl` does not run in a sandboxed shell**: `list devices` and `device info` fail with
  "Timed out waiting for CoreDeviceService to fully initialize", and the harness prints no
  sandbox-violation text that names what was refused. Outside the sandbox both answer at once.
- **`xcodebuild` on a project with a Swift package does not run in a sandboxed shell**: package
  resolution fails with "sandbox-exec: sandbox_apply: Operation not permitted" before any device is
  reached.
- **Two `xcodebuild test` runs on one physical device do not queue**: one of them fails with a
  launch error. The device's lease is what keeps them apart.
- **No committed `__pycache__`.** `.gitignore` covers it; a `.pyc` in `git status` is a finding.

## 13 · Naming

Slugs, not ticket keys.

| What | Form |
|---|---|
| Unit of work | `<project>-<NNN>-<slug>` — e.g. `robolease-001-ios-lease` |
| Base ref | `main` |
| Branch | `robowright/<slug>`; unit N of a stack `robowright/<slug>-u<N>` |
| Planner session | `planner-<slug>` |
| Lead session | `lead-<project>` |
| Worker session | `worker-<model>-<slug>` |
| Explainer session | `explainer-<slug>` |
| Attended task session | `task-<slug>` |

File names inside a session directory are constants: `BRIEF.md`, `run.json`, `LEDGER.md`,
`HANDOFF.md`, `HANDBACK.md`, `INTAKE.md`, `STOP`.

## 14 · Duties

Run after the profile's rows for the same point.

| Role | Extension point | Run |
|---|---|---|
| Planner | `planner.brief` | None in this repository. |
| Worker | `worker.preflight` | None in this repository. |
| Worker | `worker.unit-gate` | **The personal-details sweep**: `/usr/bin/python3 tools/check_personal_details.py` over the worktree, and with `--commits main..HEAD`, as the runner also runs it; a hit is a HOLD naming the file and line, or the commit and field |
| Worker | `worker.publish` | **The "copy for the Owner" check.** A change that adds or rewrites text a user reads carries the heading §10 requires; add it if it is missing |
| Lead | `lead.tick` | None in this repository. |
| Lead | `lead.intake` | None in this repository. |
| Lead | `lead.post-publish` | None in this repository. |
| Explainer | `explainer.publish` | None in this repository. |
| Reviewer | `reviewer.overlay` | None in this repository. |
