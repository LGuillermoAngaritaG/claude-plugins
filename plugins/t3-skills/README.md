# t3-skills

The `paseo-skills` pair for T3 Code: two skills that run other agents as T3 Code child tasks of your thread (`delegate_task`). Each child gets its own child thread, and T3 Code wakes your thread when it finishes. Nothing polls.

```
claude plugin install t3-skills@guille-plugins
```

- `/t3-skills:council <question>` asks the same question to several models in parallel, checks the claims it uses, has one model critique the draft, then writes one synthesis. Follow-ups go to the same child threads. Test runs are opt-in, each member in its own worktree.
- `/t3-skills:director <job>` hands the job to a worker in its own worktree, has a reviewer from another model family check it (at most 2 rounds), sends back only the needed fixes, then commits and merges. It pushes or opens pull requests only when you ask.

| Skill | Name | Provider | Model | Effort |
| --- | --- | --- | --- | --- |
| council | fable | claudeAgent | claude-fable-5-2 | effort=high |
| council | astra | codex | gpt-6.2-astra | reasoningEffort=high |
| council | gemini | antigravity | gemini-4-neon | thought_level=high |
| director | worker | codex | gpt-6.2-sol | reasoningEffort=high |
| director | reviewer | claudeAgent | claude-opus-5-5 | effort=xhigh |

## Configuration

The defaults are replaced on plugin updates. To change them for good, copy them to `~/.claude/t3-skills/` and edit the copies; the skills read those first. The same works for `worker-rules.md`, which is pasted into every worker and reviewer brief.

```bash
mkdir -p ~/.claude/t3-skills
cp <plugin dir>/skills/council/council.conf <plugin dir>/skills/director/director.conf ~/.claude/t3-skills/
```

Each line is `name-or-role provider model effort`. `provider` is a T3 provider instance id and `effort` is `option=value`, because the option name differs per provider: `effort` (Claude), `reasoningEffort` (Codex), `thought_level` (Antigravity). Use `-` for the model's default. `#` comments a line out. The ids come from T3 Code's `orchestrator_capabilities`.

## Needs

- A Claude session started inside T3 Code, with its `t3-code` MCP tools.
- The providers you configure, enabled and logged in inside T3 Code (Claude, Codex and Antigravity for the defaults).

## Known limits

- Children run in your thread's runtime mode. The "do not edit" rule for council members and reviewers is an instruction, not a sandbox.
- The session can answer a child's questions, but not its permission approvals; those wait in the child thread for you.
- Reviewers run in your thread's folder and work in the worker's worktree by absolute path; a content fingerprint before and after each review catches edits they should not make.
