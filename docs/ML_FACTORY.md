# ML factory: how work moves in this repo

Every result goes through the same eight stages. A stage is done only when its gate passes.

| # | stage | output | gate |
|---|---|---|---|
| 1 | Question | one sentence in a spec under `docs/specs/` | the question can be answered yes or no, or with a number, from data we can collect |
| 2 | Prior work and gap | a written search (queries, sources, date, what was not read) and one sentence naming the gap | someone else can repeat the search; one published paper could prove the sentence wrong |
| 3 | Spec | claims to test, acceptance criteria, what is out of scope | written before code; reviewed against the claims ledger |
| 4 | Data | raw run output in `results/<date>_run<id>/` | produced by CI against real Kestra servers; never edited by hand; run id recorded |
| 5 | Grader | code in `src/kmgym/` + tests | attack tests pass; every check in the grader is killed by at least one mutant test |
| 6 | Experiment | a script or function that reads only committed data | deterministic: same data, same output; no hidden state, no network |
| 7 | Evidence | a notebook that runs the experiment | every number in its text comes from a cell output or an `assert`; CI executes it |
| 8 | Claim | a row in `paper/CLAIMS.md` | links to the evidence; states n and limits; status is `proven`, `supported` or `open` |

## Rules

- No claim without a row in `paper/CLAIMS.md`, and no row without evidence that CI runs.
- Small n is stated next to every number. An existence proof is not a rate.
- A negative or surprising result is recorded, not dropped.
- Model output (papers notes, drafts) is checked against its source before it becomes evidence.
- Changes reach `main` only through a branch whose CI is green.
