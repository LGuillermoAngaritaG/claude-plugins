---
name: paper-plan
description: "Writes or updates the plan of a research paper (02_reports/00_plan/plan.md): working title, a summary with the research question, target journal, scope and next milestone, and the task list grouped as literature review, methodology, results, analysis, conclusions, and writing and submission, each task marked to do, in progress, blocked or done with a link to its output. Use when asked to make, update or review the paper plan, track progress, list what is left to do, or find what is blocked. Two printed pages at most."
argument-hint: "[repo path] [what changed]"
---

# paper-plan

The plan says, in two printed pages (about 1,000 words), what the paper is, where it stands and what comes next. It is the only task list of the paper.

- **File:** `02_reports/00_plan/plan.md` in the paper repo. If the folder is missing, create it, or run `paper-writing:paper-structure` for the whole layout.
- **Holds:** the working title, the summary, the tasks and their status.
- **Never holds:** results, numbers or paper text. Those live in the report, the draft and the paper, and the plan links to them.

## Steps

1. Find the repo root (`git rev-parse --show-toplevel`) and read `README.md`, `AGENTS.md`, the current plan, `02_reports/01_report/report.md`, `02_reports/02_draft/draft.md`, the stage READMEs in `01_processed`, and the recent files in `03_agents`.
2. Collect tasks from:
   - the current plan: keep every task the author wrote, and never drop one silently;
   - `[DATA]` and `[AUTHOR]` flags in the draft, the report and the manuscript (grep for them);
   - results the report marks as provisional;
   - stage folders without a README or without outputs;
   - open items in agent notes and reviews in `03_agents`. Copy them into the plan as tasks and leave the notes as they are;
   - what the user says has changed.
3. Set each status from evidence, not from memory:
   - `[x]` done: open the linked output and check it exists;
   - `[~]` in progress: a partial output or a recent commit exists;
   - `[!]` blocked: name what is missing and who can supply it;
   - `[ ]` to do: everything else.
4. Write the plan from the template below. Keep the author's wording for the title, the question and the scope. Write `[AUTHOR]` where something only the author can give is missing, and list it under "0 Needs the author".
5. Check the length with `wc -w`. Over about 1,000 words, shrink each finished milestone to one line under "Finished milestones" with a link. Git keeps the full list. Never move tasks into `03_agents`.
6. Report back: tasks added, each status change with its evidence, and the items that need the author.

## Rules

- One line per task. Start with a verb and name the output: `Run the mesh study on three meshes -> 01_processed/05_mesh_study/README.md`.
- **Results** means producing numbers, figures and tables. **Analysis** means deciding what they mean: validation, comparison with the literature, other explanations.
- The title is a working title until submission.
- The summary states the research question, not a conclusion. Add the claim only once the report supports it.
- Journal: name and limits (word limit, abstract limit, highlights, required format), or `[AUTHOR]` if none is chosen.
- Do not change the author's title, question, scope or journal unless asked. Propose changes in the report back instead.
- Links are repo-relative. Update "Last updated" on every edit.

## Template

```
# <Working title>

## Summary
- Research question:
- Expected contribution:
- Target journal: <name> (<word limit>, <abstract limit>, <highlights?>, <required format>)
- Scope: in: ... / out: ...
- Stage: outline | analysis | writing | submitted | revision
- Next milestone: <what> by <date>
- Last updated: YYYY-MM-DD

## Tasks
Status: [ ] to do · [~] in progress · [!] blocked (reason) · [x] done (link)

### 0 Needs the author
- [ ] ...

### 1 Literature review
### 2 Methodology            (data, experiments, simulations, processing)
### 3 Results                (run the analyses, make figures and tables)
### 4 Analysis               (interpret, validate, compare with the literature)
### 5 Conclusions
### 6 Writing and submission (draft, paper, internal review, journal files, reviewer replies)

### Finished milestones
- YYYY-MM-DD <milestone>: <link>
```
