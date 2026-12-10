# Agent skills

RoboLease has two skills for coding agents, in the open
[Agent Skills format](https://agentskills.io/specification), so any agent that reads skills can use
them, not only Claude Code:

| Skill | For |
|---|---|
| [`skills/robolease`](../skills/robolease/SKILL.md) | An agent on a Mac that already has a pool: lease a device, use it, give it back |
| [`skills/robolease-setup`](../skills/robolease-setup/SKILL.md) | An agent asked to set RoboLease up on a Mac and wire it into a project |

The setup skill has the agent read and write, and hands you every `robolease-admin` line to run
yourself, since `robolease-admin converge --apply` creates and deletes simulators on your Mac.

## Getting them into a harness

Copy a skill's folder from this repository into the folder your harness reads skills from.
`.agents/skills/` is the
[convention several harnesses share](https://agentskills.io/client-implementation/adding-skills-support),
and Claude Code reads `.claude/skills/` in a project and `~/.claude/skills/` for every project
([its documentation](https://code.claude.com/docs/en/skills)).

Both skills are on `main` and in no release yet, so a Homebrew or `pipx` install of 0.1.0 doesn't
include them. Copy them from here.

Using Claude Code? [The adapter](../adapters/claude-code/README.md) comes with its own skill, and
leases a session its simulator for you.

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
4. Hand me the `robolease-admin converge` lines, and I'll run them myself.
5. Check it with `robolease status` and `robolease run`.
6. Add a short block to this project's agent instructions saying simulators are leased through
   RoboLease and to run `robolease rules` first, and copy skills/robolease/SKILL.md to where you
   read skills.
```

## Another harness

To lease a device at session start and give it back at session end in a harness other than Claude
Code, see [`writing-an-adapter.md`](writing-an-adapter.md).
