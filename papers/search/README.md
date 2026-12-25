# Search for claim C7: status 2026-12-25, NOT finished

Protocol: `docs/specs/05-c7-search.md`, committed (3339e3c) before the search ran.

| step | count |
|---|---|
| rows returned by 8 queries on arXiv and OpenAlex | 961 |
| after merging duplicates | 813 |
| kept on title | 99 |
| due for full text by rule 4 of the protocol | 47 |
| full text read for the equivalence check | 2 |
| full text searched for how old and new are run and compared, not read in full | 28 |
| full text not obtained | 15 |

`records.json` holds every record, `screening.json` the record numbers kept and the A to E mark of each abstract, in that order (y yes, n no, u unclear from the abstract). A mark is a reading of the abstract, not a verdict on the paper.

**Weak recall.** The queries return 2 of the 5 papers already in `papers/` (T2J-Bench and RepoMod-Bench). MigrationBench, CodePivot and Chat2Workflow are missed.

## The closest work so far

- **A Metamodel for Reengineering CI/CD Pipelines** (record 146, doi 10.1109/models67397.2025.00026; read as the anonymous manuscript at dreflo.github.io/auto-cicd-migration, which may differ from the published version). It migrates CircleCI pipelines to GitHub Actions, really runs the original and the generated pipeline, and compares cleaned logs and artifacts (section 6.3). Five example projects; only one produced artifacts. A yes, B yes, C yes, D partly (commands in logs, and artifacts in one case), E not established. The text describes no automatic grader, repeats or outside recorder, in the part read.
- **A Platform Independent Framework for Smart Home Automation Migration** (record 174, master's thesis, 2026, doi 10.5281/zenodo.20487846). It migrates automations between Home Assistant and OpenHAB. A yes, B yes, C no, so D and E no. Its "migration run traces" are logs of the translator (import, model, exports, push), not of automations running. Equivalence is judged by comparing the models before and after a round trip. The thesis says "Static signatures cannot verify all runtime behavior". It does not make C7 false.

So "nobody runs the old and the new pipeline and compares them" must not be claimed: record 146 does. What may still be new is recording outside effects, their order and the end state, automatically and over repeats. That is not decided until the steps below are done. C7 in `paper/CLAIMS.md` is unchanged: it speaks only of the five papers.

## Found by searching 28 more full texts

Verdicts and reasons are under `full_text_searched` in `screening.json` (y yes, p partly, n no or not found, u not established). None has A to E all yes. The ones that limit what C7 may say:

- **SWE Refactor Bench** (record 489, arXiv 2608.23564): A, C and D yes for program code. It runs the original and the migrated repository and compares what comes out, including installation trees. By the decision rule this narrows C7 to workflows. D is a judgement: check it.
- **Accelerating Migration of Ab Initio Data Pipelines to Spark** (record 126): A, B and C yes, D partly. A validation module compares the outputs of the old and the new pipeline. The text gives no comparison results.
- **Journey of Migrating Millions of Queries** (record 8): A and C yes, B and D partly. It compares checksums of query results on two engine versions.
- **A Model-Driven Approach for (Re)Engineering CI/CD Pipelines** (record 399): the thesis version of record 146, same evidence.
- **Beyond a Green Test Suite** (record 550): a design, never run by its authors, that compares the sequence of writes of two builds. The idea of comparing writes and their order is therefore not new.
- Records 284 and 356 recommend running old and new side by side and comparing stored output. The practice is known in industry; they report no run.

## Deviations from the protocol

- 28 full texts were searched with keywords and read around the hits, not read in full. A "no" there means "not found".
- Titles were read cut at 108 to 125 characters. The title screen was not repeated with full titles.
- The A to E marks were written in a second pass over the 99 full abstracts, after records 146 and 174 had been read in full. The marks of those two follow their abstracts; the verdicts above follow the texts.
- Several kept records have no abstract in the index (for example 121, 134, 296, 300, 308, 390, 551, 738).

## Left to do

1. Read records 489, 126 and 8 in full and confirm their marks. Try again for the 15 texts not obtained (reasons in `screening.json`); 546, 798, 439 and 394 matter most. A text that cannot be obtained is listed as not read, never as a no. 483 and 488 already have notes in `papers/`.
2. Judge the web supplement: arXiv 2608.23146 (scientific applications to workflows), arXiv 2609.23925 (MCPGen), and the SSCAD paper on Nextflow and Airflow translation (sol.sbc.org.br, article 46666).
3. Follow the related work of record 146.
4. Apply the decision rule, with Amendment 1 of the spec, and update C7.
