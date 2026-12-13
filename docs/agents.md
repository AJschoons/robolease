# Agent skills

RoboLease has two skills for coding agents, in the open
[Agent Skills format](https://agentskills.io/specification), so any agent that reads skills can use
them, not only Claude Code:

| Skill | For |
|---|---|
| [`skills/robolease`](../skills/robolease/SKILL.md) | An agent on a Mac that already has a pool: lease a device, use it, give it back |
| [`skills/robolease-setup`](../skills/robolease-setup/SKILL.md) | An agent asked to set RoboLease up on a Mac and wire it into a project |

The setup skill has the agent read and write, and run a `robolease-admin` line only after your yes,
or hand it to you, since `robolease-admin converge --apply` creates and deletes simulators on your Mac.

## Getting them into a harness

- **Claude Code's plugin** brings the setup skill and its own usage skill, and leases a session its
  simulator for you; see [the adapter's page](../adapters/claude-code/README.md).
- **Homebrew** installs both in `$(brew --prefix)/opt/robolease/share/robolease/skills`, which stays
  put across upgrades. Link each one into your harness's folder, as in
  `ln -s $(brew --prefix)/opt/robolease/share/robolease/skills/robolease ~/.claude/skills/`.
- **`npx skills add AJschoons/robolease@v0.1.3`** is [another project's tool](https://github.com/vercel-labs/skills):
  `-g` installs for your user rather than one project, and `-a` names the agent, as in
  `npx skills add AJschoons/robolease@v0.1.3 -g -a claude-code`. It collects anonymous usage data,
  which `DISABLE_TELEMETRY=1` turns off.
- **`robolease-admin skills --to <folder>`** works with every install. It copies, so after an
  upgrade, run it again with `--replace`:

```sh
robolease-admin skills --to ~/.claude/skills
```

Or copy a skill's folder from this repository: `.agents/skills/` is the
[convention several harnesses share](https://agentskills.io/client-implementation/adding-skills-support), and Claude Code
reads `.claude/skills/` in a project and `~/.claude/skills/` for every project ([its documentation](https://code.claude.com/docs/en/skills)).

## An onboarding prompt

Paste this into a coding agent, in the project you want it to wire up. It works for an agent that
doesn't read skills too, since it carries the steps itself.

```text
Set up RoboLease on this Mac and wire it into this project. RoboLease is at
https://github.com/AJschoons/robolease: read skills/robolease-setup/SKILL.md there and follow it.
In short:
1. Check `robolease --version`. If it's missing, show me the install options in docs/install.md
   and wait while I install it.
2. List this Mac's simulator models and runtimes, and agree with me what the pool holds.
3. Write the spec at ~/.config/robolease/pool.json. If a file is already there, stop and ask me.
4. Show me each `robolease-admin converge` line, and run it only after my yes.
5. Check it with `robolease status` and `robolease run`.
6. Add a short block to this project's agent instructions saying simulators are leased through
   RoboLease and to run `robolease rules` first, and copy skills/robolease/SKILL.md to where you
   read skills.
```

## Another harness

To lease a device at session start and give it back at session end in a harness other than Claude
Code, see [`writing-an-adapter.md`](writing-an-adapter.md).
