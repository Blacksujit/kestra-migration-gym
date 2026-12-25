# Search for claim C7: finished 2026-12-25, with the limits below

Protocol: `docs/specs/05-c7-search.md`, committed (3339e3c) before the search ran.

| step | count |
|---|---|
| rows returned by 8 queries on arXiv and OpenAlex | 961 |
| after merging duplicates | 813 |
| kept on title | 99 |
| due for full text by rule 4 of the protocol | 47 |
| full text read for the equivalence check | 5 |
| full text searched for how old and new are run and compared, not read in full | 25 |
| full text not obtained | 15 |

`records.json` holds every record, `screening.json` the record numbers kept and the A to E mark of each abstract, in that order (y yes, n no, u unclear from the abstract). A mark is a reading of the abstract, not a verdict on the paper.

**Weak recall.** The queries return 2 of the 5 papers already in `papers/` (T2J-Bench and RepoMod-Bench). MigrationBench, CodePivot and Chat2Workflow are missed.

## The closest work so far

- **A Metamodel for Reengineering CI/CD Pipelines** (record 146, doi 10.1109/models67397.2025.00026; read as the anonymous manuscript at dreflo.github.io/auto-cicd-migration, which may differ from the published version). It migrates CircleCI pipelines to GitHub Actions, really runs the original and the generated pipeline, and compares cleaned logs and artifacts (section 6.3). Five example projects; only one produced artifacts. A yes, B yes, C yes, D partly (commands in logs, and artifacts in one case), E not established. The text describes no automatic grader, repeats or outside recorder, in the part read.
- **A Platform Independent Framework for Smart Home Automation Migration** (record 174, master's thesis, 2026, doi 10.5281/zenodo.20487846). It migrates automations between Home Assistant and OpenHAB. A yes, B yes, C no, so D and E no. Its "migration run traces" are logs of the translator (import, model, exports, push), not of automations running. Equivalence is judged by comparing the models before and after a round trip. The thesis says "Static signatures cannot verify all runtime behavior". It does not make C7 false.

So "nobody runs the old and the new pipeline and compares them" must not be claimed: record 146 does. What may still be new is recording outside effects, their order and the end state, automatically and over repeats. C7 in `paper/CLAIMS.md` now rests only on that part.

## Found in 28 more full texts

Records 8, 126 and 489 were then read in full (`full_text_verdicts` in `screening.json`), the other 25 only searched (`full_text_searched`). Verdicts and reasons are in those two places (y yes, p partly, n no or not found, u not established). None has A to E all yes. The ones that limit what C7 may say:

- **SWE Refactor Bench** (record 489, arXiv 2608.23564): A, C and D yes for program code. It runs the original and the migrated repository and compares what comes out, including installation trees. By the decision rule this narrows C7 to workflows. D is a judgement, kept after reading in full: installation trees and, in one counterexample, files left on disk are stored state.
- **Accelerating Migration of Ab Initio Data Pipelines to Spark** (record 126): A, B and C yes, D partly. A validation module compares the outputs of the old and the new pipeline. The text gives no comparison results, only that validation was performed. Read in full, marks unchanged.
- **Journey of Migrating Millions of Queries** (record 8): A and C yes, B partly, D no. It compares checksums of query results on two engine versions. D was partly after the keyword search and is no after reading in full: a result checksum is a return value, and the writes are not said to be compared.
- **A Model-Driven Approach for (Re)Engineering CI/CD Pipelines** (record 399): the thesis version of record 146, same evidence.
- **Beyond a Green Test Suite** (record 550): a design, never run by its authors, that compares the sequence of writes of two builds. The idea of comparing writes and their order is therefore not new.
- Records 284 and 356 recommend running old and new side by side and comparing stored output. The practice is known in industry; they report no run.

## Deviations from the protocol

- 25 full texts were searched with keywords and read around the hits, not read in full. A "no" there means "not found".
- Titles were read cut at 108 to 125 characters. The title screen was not repeated with full titles.
- The A to E marks were written in a second pass over the 99 full abstracts, after records 146 and 174 had been read in full. The marks of those two follow their abstracts; the verdicts above follow the texts.
- Several kept records have no abstract in the index (for example 121, 134, 296, 300, 308, 390, 551, 738).

## Web supplement (outside the counts)

- **An AI-Assisted Migration Framework for Transforming Legacy Scientific Applications into Reusable Cloud-Based Workflows** (arXiv 2608.23146; validation section read, rest searched). A yes, B partly, C yes, D partly, E not found. It turns a program or notebook into a workflow, runs both, and reports identical output files and results for two applications. The original is not a workflow, and the text describes no automatic grader. C7 names it.
- **MCPGen** (arXiv 2609.23925; searched). A no: it generates, orders and extends workflows, it does not migrate them.
- **Can Large Language Models Engineer Parallel Workflows?** (SSCAD, article 46666; abstract only, the site returned a web page instead of the PDF). It converts workflows between systems and checks whether the result executes, and executes in parallel. The abstract does not say that outputs of the original and the converted workflow are compared. Not read, so not a no.
- Related work of record 146, taken from the thesis version (record 399, chapter 3, start of the chapter searched with keywords): a review of model-driven work for DevOps. No work found there that runs an old and a new pipeline and compares them.

## Decision

No paper read or searched has A to E all yes, so C7 is not shown false. Record 489 narrows it to workflows. Records 146 and 126 and arXiv 2608.23146 must be named (Amendment 1). C7 therefore rests on one part only: comparing recorded outside effects together with their order and the end state. It says "we found none", never "none exists".

## Not done

- 15 due texts were not obtained (reasons in `screening.json`); 546, 798, 439 and 394 matter most. They are not counted as a no.
- 25 texts were searched, not read in full. Recall is weak (2 of 5 known papers).
