---
name: paper-structure
description: "Sets up or repairs the folder structure of a research paper repository: 00_raw, 01_processed (one folder per stage), 02_reports (plan, report, draft, paper, presentation), 03_agents and 04_archive, plus the root README.md, AGENTS.md and the raw-data manifest. Use when starting a new paper repo, when asked to organize, tidy, restructure or check a paper's files and folders, or to add a processing stage folder. On an existing repo it proposes every move and rename and waits for approval before touching a file."
argument-hint: "[repo path] [check | new-stage <name>]"
---

# paper-structure

One repository per paper. Every file has one home and every document has one job, so a person or an agent can pick the paper up without reconciling several versions of its status or its results. This skill creates that layout, checks a repo against it, and adds stage folders.

## The layout

```
README.md        what the paper is, layout, build command, how to restore large files
AGENTS.md        one page of rules for agents (CLAUDE.md and GEMINI.md only point to it)
.gitignore
00_raw/          data as recorded or received; never edited; README.md = data manifest
01_processed/    one folder per stage: 00_<stage>/, 01_<stage>/, ...
02_reports/
  00_plan/         plan.md     (skill paper-writing:paper-plan)
  01_report/       report.md   (skill paper-writing:paper-report)
  02_draft/        draft.md    (skill paper-writing:paper-draft)
  03_paper/        manuscript source (main.typ or main.tex), refs.bib, 00_sections/, 01_template/
  04_presentation/ slides, posters
  05_submission/   only when submitting: highlights, cover letter, reviewer replies, upload files
03_agents/       log.md, 00_reviews/, 01_checks/, 02_notes/
04_archive/      dropped items, NN_<item>_<date>/; README.md has one line each: what, when, why
```

## Who owns what

| Document | In charge of | Never holds |
|---|---|---|
| Plan | tasks: done, next, waiting on the author | results, paper text |
| Report | everything done and found, each with a link to its output and its limits | tasks |
| Draft | the argument: title, headings, bullets, list of figures | final wording |
| Paper | the wording | structure that is not in the draft |
| 03_agents | nothing official: notes, reviews, checks, logs | the only copy of a task or a result |

Information moves one way: raw data or a manual observation, then a stage folder in `01_processed`, then a report entry, then a draft bullet, then a paper sentence.

## Folder rules

1. Fixed folders and stage folders have two digits and an underscore: the layout above, `01_processed/NN_<stage>/`, `03_agents/NN_<kind>/` and `04_archive/NN_<item>_<date>/`. Inside `03_agents/NN_<kind>/`, names start with the date instead (rule 11). Folders received from outside (journal templates, solver case trees, datasets as delivered) and dated folders moved in whole keep their own names.
2. Never renumber a folder once something links to it. A new stage takes the next free number.
3. Name a stage by what it does (`03_spectra`), not by its date. Git keeps the dates.
4. Raw is data as recorded or as received. Anything made from it, by script or by hand, is processed. Geometry or validation data received from others is raw; meshes, case files and solver output made for this paper are processed stages.
5. `00_raw` is read-only. Scripts and agents never write there.
6. A stage folder holds its script (or a written manual procedure), a `README.md` and its outputs. Large outputs that a script can regenerate are gitignored.
7. Each figure lives once, next to the script that makes it. The manuscript reads it from there. For Typst, build with the repo as root (`typst compile --root . 02_reports/03_paper/main.typ`) and use paths that start with `/`, such as `/01_processed/04_figures/spectra.svg`. Figures made by hand (diagrams, photos, tracings) live in their own stage, `01_processed/NN_diagrams/`, whose README says how each was made. Copy figures out flat only for the journal upload, into `05_submission`.
8. One manuscript and one `refs.bib`, both in `02_reports/03_paper`. Git tags mark versions of that manuscript (submitted, revised). A manuscript the paper no longer follows goes whole into `04_archive`, committed first if it never was.
9. Paths in documents and scripts are relative to the repo root, with forward slashes. Never a drive letter, a home folder or a temp folder. Data that lives outside the repo is listed in `00_raw/README.md` with its location, and scripts read that location from one environment variable. Data from another git repo is listed with that repo's commit, and with a note if its working tree had uncommitted changes then.
10. `04_archive` keeps whole items you dropped but want to find again. It is not a backup: git keeps versions of text.
11. `03_agents` file names carry the date, the topic and the agent: `2026-11-05_review_codex.md`. `log.md` is dated and append-only.
12. Commit `README.md`, `AGENTS.md` and the four documents from day one. Build products (`02_reports/03_paper/*.pdf`) are gitignored.

## Templates

### Stage README (`01_processed/NN_<stage>/README.md`)

```
# <stage name>

Question: what this stage answers or produces
Input: the files or stages it reads (repo-relative paths)
Command: the exact command, run from the repo root
Result: what it found or made, with numbers and units
Limits: what the result does not show; known confounds
```

A manual step (tracing in ImageJ, reading values off a display) uses the same README and writes its steps under Command.

### Data manifest (`00_raw/README.md`)

```
# Raw data

| ID | What | Where (repo path or external location) | Size | In git | Recorded or received (date, by whom) |
|---|---|---|---|---|---|
```

Write only what you checked. Read dates from inside the files (instrument headers, internal file names), not from file system dates, which are often copy dates. A location you could not reach is marked "not verified" with the date; an unknown cell is `[AUTHOR]`.

### Root `AGENTS.md`

Fill it for the paper and keep it under one page. It holds rules only: no status, no results.

```
# <working title>: rules for agents

Layout: 00_raw (read-only), 01_processed/NN_<stage>, 02_reports/{00_plan, 01_report, 02_draft, 03_paper, 04_presentation}, 03_agents, 04_archive.

- Tasks live only in 02_reports/00_plan/plan.md. Do not create other status or to-do files.
- A result lives in a stage folder of 01_processed with a README; the report links it.
- The draft (02_reports/02_draft/draft.md) binds the paper's structure. Prose lives only in 02_reports/03_paper.
- Notes, reviews and checks go in 03_agents as YYYY-MM-DD_<topic>_<agent>.md.
- Never edit 00_raw. Paths are repo-relative. Nothing the paper uses may live in a temp folder.
- Never guess a number or a reference: write [DATA] (work not done) or [AUTHOR] (only the author can answer).
- 04_archive holds <what, e.g. an earlier version of the paper>. Never reuse archived text, numbers or figures without checking them against the plan.
- Build: <command>. Environment: <how to install>.
- Skills: paper-writing:paper-plan, paper-writing:paper-report, paper-writing:paper-draft, paper-writing:paper-structure.
```

`CLAUDE.md` holds the single line `@AGENTS.md`. `GEMINI.md`, if used, holds one line pointing to `AGENTS.md`.

### `04_archive/README.md`

```
# Archive

State before the last reorganization: commit <sha>, tag <tag>.

| Item | Archived (date) | Why | Replaced by |
|---|---|---|---|

## Files that exist only here
<files with no identical copy (SHA-256) anywhere outside the archive, and how that was checked>
```

## Workflow

### New repo

1. Find the root with `git rev-parse --show-toplevel`. If the folder is not a git repo, ask before running `git init`.
2. Create the folders, the root `README.md`, `AGENTS.md`, `CLAUDE.md`, `.gitignore`, `00_raw/README.md`, `03_agents/log.md` and `04_archive/README.md`. Put a `.gitkeep` in each folder that stays empty, so git keeps it.
3. `.gitignore`: large raw files, regenerable outputs, build products (`/02_reports/03_paper/*.pdf`), `.env`.
4. Offer to run `paper-writing:paper-plan` next, then `paper-writing:paper-report` and `paper-writing:paper-draft` once there is something to record.

### Check an existing repo (`check`, or "organize this repo")

1. **Take stock, read-only:**
   - top-level folders against the layout;
   - tracked against untracked files (`git ls-files`, `git status --porcelain`);
   - unfinished git work: unpushed commits, an upload stopped halfway, changes already in progress. Changes in progress stay out of every commit this skill makes;
   - stage folders without a README;
   - files present in two places (same hash), especially figures and `refs.bib`;
   - more than one manuscript, or more than one task list (status, missing, pending or to-do files);
   - absolute paths in documents and scripts (grep for drive letters, `/Users/`, `/home/`, `Temp`);
   - files over 50 MB in git, other than split volumes that a large-file list (such as `LARGE_FILES.tsv`) accounts for.
2. **Find the current manuscript.** Never pick it by date. Compare each manuscript's title, central claim and data with the plan (or the author's stated question), then ask the author. Before proposing to archive one, compare its images by SHA-256 with every figure outside it, and list the ones found nowhere else for `04_archive/README.md`.
3. **Write the move list in phases.**
   - Documents first: `02_reports`, `03_agents`, `04_archive` and the root files.
   - Stage folders later, after the plan and the draft exist. Old stage folders keep their names until the paper uses them. A stage the paper uses then gets a number, its paths are fixed, and it is re-run.
   - For each move: old path, new path, reason, and the files that link to the old path. Grep each old path with both `/` and `\` separators, in tracked and untracked text files.
   - Name the undo point (step 5) in the list.
4. **Show the list and wait for approval.** Nothing is moved, renamed or deleted before that.
5. **Make the undo point.**
   - Commit the folders to be moved as they are, if they were never in git, and tag that commit `pre-reorg-<date>`.
   - Write a manifest of path, size and SHA-256 for every file to be moved, to a scratch folder.
   - Build each manuscript into a scratch folder, to compare with later.
6. **Apply it.**
   - Use `git mv` for tracked files, so history follows, and a plain move for untracked ones (`git mv` refuses them). Say which were which.
   - Commit the moves alone, with no content change. Before committing, check that `git diff --cached -M100% --name-status` shows only `R100`, and that every manifest hash matches at its new path.
   - Update the links in live files: README files, `AGENTS.md`, stage READMEs, scripts and the manuscript.
   - Moved history notes (in `03_agents` and `04_archive`) keep their content. Add one first line: ``> Moved from `<old path>` on <date>; paths inside are as of then.``
   - A run command recorded in a docstring or a README keeps its old path and gets a note with the new location. Retargeting it could make the next run write into the archive.
   - Before adding a line to a file, match its line endings. Count bytes (`tr -cd '\r' < f | wc -c` against `tr -cd '\n' < f | wc -c`). In Git Bash, `grep -c $'\r$'` hides carriage returns and gives wrong counts.
   - Grep again for every old path, with both separators, in tracked and untracked text files. Report the hits left on purpose.
   - Build every manuscript, new and archived, into a scratch folder with the repo as root, and compare with the builds from step 5.
   - Stage by explicit path, never `git add -A` or `git commit -a`, and check `git diff --cached --name-only` before each commit, so the changes in progress stay out.
7. **Write the first entry in `03_agents/log.md`:** the undo commit and tag, what moved, the checks and their results, and what was found but not fixed.

### Add a stage (`new-stage <name>`)

Take the next free number in `01_processed`, create the folder and its README from the template, and tell the user to run `paper-writing:paper-report` once the stage has a result.

## Report back

What was created or moved, the checks run and their output, every departure from the approved list, and what is left for the author. Commit only what the user approved, and never push.
