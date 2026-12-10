# paper-writing

Four skills that write and keep up the documents of a research paper repository, one repo per paper. Ask an agent for any of them at any time; each one reads the repo, writes its own document and reports what it changed.

```
claude plugin install paper-writing@guille-plugins
```

- `/paper-writing:paper-structure` sets up the folders of a new paper repo, or checks an existing one and proposes a move list that it applies only after you approve it, from an undo point (a tagged commit and a SHA-256 list of every file it moves). `new-stage <name>` adds a processing stage folder with its README.
- `/paper-writing:paper-plan` writes `02_reports/00_plan/plan.md`: working title, summary, and the task list with to do, in progress, blocked and done, each status checked against the files. Two printed pages at most.
- `/paper-writing:paper-report` writes `02_reports/01_report/report.md`: materials, methods, results, discussion and conclusions, with every result linked to its output, its status (checked, provisional, rejected) and its limits. It keeps negative results.
- `/paper-writing:paper-draft` writes `02_reports/02_draft/draft.md`: the binding bullet outline of the paper, with numbered contributions that the conclusions answer one by one, and a table of figures with their source scripts.

## Who owns what

| Document | In charge of | Never holds |
|---|---|---|
| Plan | tasks: done, next, waiting on the author | results, paper text |
| Report | everything done and found, each with a link to its output and its limits | tasks |
| Draft | the argument: title, headings, bullets, list of figures | final wording |
| Paper (`02_reports/03_paper`) | the wording | structure that is not in the draft |
| `03_agents` | nothing official: notes, reviews, checks, logs | the only copy of a task or a result |

Information moves one way: raw data, a stage folder in `01_processed`, the report, the draft, the paper.

## Layout

```
README.md, AGENTS.md
00_raw/          as recorded or received; never edited
01_processed/    00_<stage>/ ... script + README + outputs
02_reports/      00_plan  01_report  02_draft  03_paper  04_presentation  (05_submission)
03_agents/       log.md  00_reviews/  01_checks/  02_notes/
04_archive/      dropped items, one README line each
```

## Known limits

- The skills write Markdown documents and assume a Typst or LaTeX manuscript in `02_reports/03_paper`. They do not write the manuscript's prose.
- No skill commits on its own; ask for a commit when you want one. `paper-structure` commits only the undo point and the moves you approved, and no skill pushes.
