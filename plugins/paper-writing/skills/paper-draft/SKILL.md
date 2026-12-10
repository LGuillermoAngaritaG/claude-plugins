---
name: paper-draft
description: "Writes or updates the outline of a research paper (02_reports/02_draft/draft.md): a binding bullet outline of the argument with the abstract plan, an introduction that goes from the general topic to the specific topic, prior work, the gap and numbered contributions, materials and methods, results and discussion with one subsection per contribution, conclusions that answer each contribution, end matter, and a table of figures and tables with their source scripts. Use when asked to draft, outline, restructure or plan a paper's argument, or to check that the conclusions answer the introduction. Bullets only: the wording lives in the manuscript."
argument-hint: "[repo path] [journal or focus]"
---

# paper-draft

The draft is the paper's argument as a bullet outline. It stays binding while the paper is written: a change of structure goes into the draft first, and the wording lives only in the manuscript (`02_reports/03_paper`).

- **File:** `02_reports/02_draft/draft.md` in the paper repo.
- **Holds:** the title, the headings and their order, the bullets, the list of figures and tables.
- **Never holds:** final wording or tasks.

## Steps

1. Find the repo root and read `AGENTS.md`, the plan (question, journal and its limits), the report (results and their status), the stage READMEs, `refs.bib`, the current draft, and the headings of the manuscript if one exists.
2. Choose the contributions C1, C2, ... Each one must rest on at least one checked or provisional result in the report. Mark a contribution that rests only on provisional results with `(provisional)`. A rejected result never supports a contribution.
3. Write each section from the template.
   - **Introduction:** general topic, then specific topic, then how others solved this or similar problems, then what is still missing, then the contributions.
   - **Methods:** take from the menu only what this paper needs.
   - **Results and Discussion:** check the method first, then one subsection per contribution, then Limitations.
   - **Conclusions:** one per contribution, in the same order, with no new results.
4. Fill the table of figures and tables: number, the message in one sentence, the script that makes it (a stage path), and its status (exists or to make).
5. Give every number in a bullet its source:
   - computed values: the report section or the stage output;
   - instrument specifications: the record in `00_raw`;
   - literature values: a key in `refs.bib`. Check that the key exists.

   A missing number becomes `[DATA]` or `[AUTHOR]`.
6. **Check consistency:**
   - every contribution appears in the Introduction, in Results and Discussion, and in the Conclusions, in the same order;
   - every display named in Results and Discussion is in the table;
   - every `[DATA]` and `[AUTHOR]` flag has a task in the plan. If one does not, list it for `paper-writing:paper-plan`.
7. If the manuscript's structure differs from the draft, list the differences in the report back. The draft is binding, but do not edit the manuscript unless asked.
8. Report back: contributions and the results behind each one, changes from the previous draft, open flags, and differences from the manuscript.

## Rules

- Bullets, not prose.
- Never invent a reference. Cite only keys in `refs.bib` or sources you have read. A missing one is `[AUTHOR: reference for ...]` or a literature task in the plan.
- The abstract stays a list of bullets until the results it reports are checked. Write it last.
- Respect the journal limits from the plan (words, abstract, highlights, required sections).
- Keep the author's bullets and headings unless asked to change them. Propose changes in the report back.
- Links and paths are repo-relative.

## Methods menu

- **Experimental:** rig; instruments and calibration; operating points; acquisition; processing; uncertainty.
- **Simulation:** geometry; physical models; mesh; boundary conditions; numerical set-up; mesh and time-step independence; validation.
- **Mixed:** how measured and simulated quantities were matched (same operating point, same location, same processing).

## Template

```
# <Working title>
Journal: <name and limits>

## Abstract (write last)
* Context · gap · method · main results with numbers · meaning
Keywords: ...
Highlights (if the journal asks): 3 to 5 bullets

## 1 Introduction
* General topic
* Specific topic
* How others solved the problem or similar problems
* What is still missing
* What this paper does: C1 ..., C2 ..., C3 ...

## 2 Materials and Methods
* Materials
* Methodology
* Sections from the menu, as needed

## 3 Results and Discussion
* 3.1 Check of the method (validation, uncertainty)
* 3.2 <Result for C1>: figure or table · what it shows · what it means · literature · its limit
* 3.3 <Result for C2>: ...
* 3.N Limitations

## 4 Conclusions
* C1 answered: ...
* C2 answered: ...
* One line of future work that follows from a limitation

## End matter
Funding · Author contributions (CRediT) · Competing interests · Declaration of generative AI use · Data and code availability · Acknowledgments

## Figures and tables
| # | Message (one sentence) | Source script | Status |
|---|---|---|---|

Flags: [AUTHOR] only the author can answer · [DATA] work not done
```
