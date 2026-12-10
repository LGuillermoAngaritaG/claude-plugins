---
name: paper-report
description: "Writes or updates the internal research report of a paper (02_reports/01_report/report.md): the complete record of materials, methods, results, discussion and conclusions, with every result linked to its output in 01_processed, its status (checked, provisional or rejected) and its limits. Use when asked to write, update or extend the report, record a new result, summarize everything done so far, or index the analyses. It is not the paper: it also keeps negative and rejected results."
argument-hint: "[repo path] [stage or result to add]"
---

# paper-report

The report is the full record of what was done and found, in one place, so nothing has to be rediscovered. It is not the paper: it keeps everything, including dead ends, and it can grow as long as it needs to.

- **File:** `02_reports/01_report/report.md` in the paper repo.
- **Holds:** materials, methods and findings, each with a link to its output and its limits.
- **Never holds:** tasks (they go in the plan) or polished paper prose.

## Steps

1. Find the repo root and read `README.md`, `AGENTS.md`, the plan (for the question), the current report, `00_raw/README.md` (the data manifest), and every stage README in `01_processed` (list the folders first).
2. **Materials.** Build the data table from the manifest and the stage inputs: each record or case used, and each one excluded with the reason. Add the set-up (rig, instruments and calibration, or geometry, solver and hardware) and the software with versions.
3. **Methods.** Write one subsection per stage, in pipeline order: purpose, inputs, steps, command, and a link to the stage README. Add verification, validation and uncertainty: repeatability, calibration, mesh or time-step independence, sensitivity.
4. **Results.** Write one subsection per question or comparison. For each finding:
   - take the number from the stage output itself, not from another document. Open the output file and check that the value matches;
   - give units and uncertainty;
   - link the output, figure or table;
   - set the status:
     - **checked**: reproduced with the stage command, or confirmed by an independent check;
     - **provisional**: an output exists but has not been reproduced or checked;
     - do not re-run a stage unless the user asks. A result this run did not reproduce keeps the status it already had, or is provisional if it had none;
     - **rejected**: shown wrong or superseded; keep it, with the reason and the link;
   - carry the limits from the stage README with the value. A verdict copied without its caveat changes the conclusion.
5. **Discussion.** Say what the results mean together, the other explanations, the comparison with the literature (cite only keys in `refs.bib` or sources you have read), the limitations and the open questions.
6. **Conclusions.** Number them. Separate what the evidence supports from what it does not, or does not yet.
7. **Agent findings** in `03_agents` go in only when a stored output in a stage folder backs them. Leave the others where they are and list them in the report back as candidates.
8. **Check before finishing:**
   - every result has a link, a status and its limits;
   - every link resolves (`test -e` on each path);
   - there are no absolute paths and no tasks;
   - every number in Results matches its source output.
9. Report back: sections added or changed, values checked against their outputs, stage folders with no README, and candidate findings left in `03_agents`. Suggest running `paper-writing:paper-plan` for any work this turned up.

## Rules

- Summarize each stage README and link it; do not copy it.
- Keep negative and rejected results. They are the main reason the report exists separately from the paper.
- Never invent a number, a reference or a method step. Write `[DATA]` for work not done and `[AUTHOR]` for what only the author can answer.
- Keep the author's existing text. Change it only where it contradicts a stored output, and say so in the report back.
- Links are repo-relative. Update "Last updated" on every edit.

## Template

```
# Report: <working title>
Last updated: YYYY-MM-DD · Plan: ../00_plan/plan.md

## 0 Overview
Question, short background, key papers.

## 1 Materials
### 1.1 Data inventory
| ID | Source (00_raw/...) | Conditions | Used or excluded (why) |
|---|---|---|---|
### 1.2 Set-up
Rig, instruments and calibration | geometry, models, solver, hardware.
### 1.3 Software and versions

## 2 Methods
### 2.x <Stage name>   (one per 01_processed stage, in pipeline order)
Purpose · inputs · steps · command · link to the stage README
### 2.y Verification, validation and uncertainty

## 3 Results
### 3.x <Question or comparison>
Finding (numbers with units and uncertainty) · link to the output · status: checked | provisional | rejected · limits

## 4 Discussion
What the results mean together · other explanations · comparison with the literature · limitations · open questions

## 5 Conclusions
1. Supported: ...
2. Not supported, or still open: ...

## Appendix
A. Index of analyses: one line per stage folder (path, question, status)
B. Symbols and units
```
