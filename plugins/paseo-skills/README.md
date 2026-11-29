# paseo-skills

The `orca-skills` pair for Paseo: two skills that run other agents as Paseo subagents of your session. Paseo notifies your session when each one finishes. Nothing polls. Find the agents in the Subagents track near the message box; they get no tab of their own.

```
claude plugin install paseo-skills@guille-plugins
```

- `/paseo-skills:council <question>` asks the same question to several models in parallel, checks the claims it uses, has one member critique the draft, then writes one synthesis. Follow-ups go to the same agents. Test runs are opt-in, each member in its own worktree.
- `/paseo-skills:director <job>` hands the job to a worker in its own worktree, has a reviewer from another model family check it (at most 2 rounds), sends back only the needed fixes, then commits and merges. It pushes or opens pull requests only when you ask.

| Skill | Name | Provider | Model | Effort | Mode |
| --- | --- | --- | --- | --- | --- |
| council | fable | claude | claude-fable-5-2 | high | auto |
| council | astra | codex | gpt-6.2-astra | high | auto |
| council | gemini | antigravity | gemini-4-neon | high | auto |
| director | worker | codex | gpt-6.2-sol | high | auto |
| director | reviewer | claude | claude-opus-5-5 | xhigh | auto |

## Configuration

The defaults are replaced on plugin updates. To change them for good, copy them to `~/.claude/paseo-skills/` and edit the copies; the skills read those first. The same works for `worker-rules.md`, which is pasted into every worker and reviewer brief.

```bash
mkdir -p ~/.claude/paseo-skills
cp <plugin dir>/skills/council/council.conf <plugin dir>/skills/director/director.conf ~/.claude/paseo-skills/
```

Each line is `name-or-role provider model effort mode`, with `-` for the model's default effort (or for the mode of a provider without modes). `#` comments a line out.

## Needs

- A session started inside Paseo, with its MCP tools, and the `paseo` skill that Paseo installs.
- The providers you configure, logged in (Claude, Codex and Antigravity for the defaults).

## Known limits

- The "do not edit" rule for council members and reviewers is an instruction, not a sandbox.
- In `auto` mode many edits and commands go through without asking; a request comes only for some actions. The session answers requests that stay inside the brief and asks you about the rest.
