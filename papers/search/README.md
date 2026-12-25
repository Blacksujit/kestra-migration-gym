# Search for claim C7: status 2026-12-25, NOT finished

Protocol: `docs/specs/05-c7-search.md`, committed (3339e3c) before the search ran.

| step | count |
|---|---|
| rows returned by 8 queries on arXiv and OpenAlex | 961 |
| after merging duplicates | 813 |
| kept on title | 99 |
| full text read for the equivalence check | 2 |

`records.json` holds every record, `screening.json` the record numbers kept.

**Weak recall.** The queries return 2 of the 5 papers already in `papers/` (T2J-Bench and RepoMod-Bench). MigrationBench, CodePivot and Chat2Workflow are missed.

## The closest work so far

- **A Metamodel for Reengineering CI/CD Pipelines** (record 146, doi 10.1109/models67397.2025.00026; read as the anonymous manuscript at dreflo.github.io/auto-cicd-migration, which may differ from the published version). It migrates CircleCI pipelines to GitHub Actions, really runs the original and the generated pipeline, and compares cleaned logs and artifacts (section 6.3). Five example projects; only one produced artifacts. A yes, B yes, C yes, D partly (commands in logs, and artifacts in one case), E not established. The text describes no automatic grader, repeats or outside recorder, in the part read.
- **A Platform Independent Framework for Smart Home Automation Migration** (record 174, master's thesis, 2026, doi 10.5281/zenodo.20487846). It migrates automations between Home Assistant and OpenHAB. A yes, B yes, C no, so D and E no. Its "migration run traces" are logs of the translator (import, model, exports, push), not of automations running. Equivalence is judged by comparing the models before and after a round trip. The thesis says "Static signatures cannot verify all runtime behavior". It does not make C7 false.

So "nobody runs the old and the new pipeline and compares them" must not be claimed: record 146 does. What may still be new is recording outside effects, their order and the end state, automatically and over repeats. That is not decided until the steps below are done. C7 in `paper/CLAIMS.md` is unchanged: it speaks only of the five papers.

## Deviations from the protocol

- Titles were read cut at 108 to 125 characters, and abstracts over 900 characters as their first 330 and last 520.
- The A to E marks of the 99 abstracts were not written down one by one.
- Several kept records have no abstract in the index (for example 121, 134, 296, 300, 308, 390, 551, 738).

## Left to do

1. Record A to E for all 99, then read the full texts the protocol asks for. Likely ones: 8, 22, 114, 126, 388, 459, 546, 550, 569, 798.
2. Judge the web supplement: arXiv 2608.23146 (scientific applications to workflows), arXiv 2609.23925 (MCPGen), and the SSCAD paper on Nextflow and Airflow translation (sol.sbc.org.br, article 46666).
3. Follow the related work of record 146.
4. Apply the decision rule, with Amendment 1 of the spec, and update C7.
