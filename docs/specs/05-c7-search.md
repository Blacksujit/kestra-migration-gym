# Spec 05: a systematic search for claim C7

Written 2026-12-25, before any search result was read. Only hit counts were looked at, to size the queries.

## Question

Does any published work grade the migration of an existing workflow, pipeline or configuration by running the old and the new version and comparing what they do outside themselves (effects, their order, end state)?

C7 today says none of five papers does. Those five were not picked by a search.

## Sources

- arXiv API, abstract field, any date. Every hit is kept, up to 200 per query.
- OpenAlex API, title and abstract, published 2015 or later. The first 100 by relevance per query.
- A supplement, reported apart from the counts: web searches, and the related work of any paper that meets three or more criteria.

The eight queries are in `scripts/c7_search.py`. They cover workflow equivalence, workflow engine migration, configuration and CI migration, code migration benchmarks, differential testing and traffic replay, effect-based grading, workflow generation, and DSL or breaking-change migration.

## Criteria

Each candidate is judged on five yes/no points:

- **A** The subject is changing an existing artifact to a new version, platform or language (not writing a new one).
- **B** The artifact is a workflow, pipeline, orchestration or configuration (not general program code).
- **C** The original and the migrated version are both really executed.
- **D** The verdict compares observed effects outside the program (calls, writes, messages, stored state), not only return values, tests or text.
- **E** The verdict also compares the order of effects or the end state of the run.

## Screening

1. Merge by arXiv id, DOI and normalised title.
2. Title screen: keep a title if A could be true, or if it could be a benchmark or test method that grades by execution. When unsure, keep.
3. Abstract screen: mark A to E as yes, no or unclear.
4. Full text is read for every paper where A is yes and at least two of B, C, D are yes or unclear.
5. The verdict and a one-line reason for each full-text paper are recorded by hand.

## Decision rule

- A paper with A to E all yes: C7 is false and is rewritten to say so, naming the paper.
- A paper with A, C and D yes for program code or services but not B: C7 is narrowed to workflows, naming the paper.
- Neither: C7 stays, with the search date, sources and counts as its limits. The claim is then "we found none", never "none exists".

## Checks

- Known items: how many of the five papers already in `papers/` the queries return. A low number is reported as weak recall.
- `papers/search/` holds the raw records, so the counts can be recomputed without the network. A test asserts them.

## Limits known in advance

One screener (a model, with the user able to check every decision in the file). English queries. Two indexes. OpenAlex is cut at 100 per query. Industry tools are often not published as papers, so the web supplement matters for them.

## Amendment 1 (2026-12-25): A, B and C yes, D or E only partly

Written after records 146 and 174 were read, so it is not blind. It is needed for record 146; record 174 fails C and is not affected.

- A paper with A, B and C yes, and D or E partly or not established: C7 is not false, but it must name the paper and say exactly what the paper compares. The claim may then rest only on the parts that differ.
