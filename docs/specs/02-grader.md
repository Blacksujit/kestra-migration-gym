# Spec 02: what does the grader need to check, and does it?

Status: approved for build. Evidence: `notebooks/02_the_grader.ipynb`.

## Question

Which checks does a migration grader need to separate correct from broken Kestra 1.3 to 2.x migrations, and does each check in `kmgym.compare` actually matter?

## Claims to test

- **C2** On the committed run, a grader that checks only "saves and ends in the same state" misses broken migrations that the full grader catches.
- **C3** An end-state check without the pinned known change rejects correct migrations.
- **C4** Comparing effects as a set is not enough; order is needed for at least one case.
- **C5** Every check in `kmgym.compare` is necessary: removing any one of them lets at least one attack test pass.

## Experiment 1: grader ablation (C2, C3, C4)

Graders, each adding one check to the previous one:

| id | accepts a variant when |
|---|---|
| G0 | every run saved (`save_status < 300`) |
| G1 | G0 and every end state equals the 1.3 end state |
| G2 | G0 and every end state equals the pinned state if one exists, else the 1.3 end state |
| G3 | G2 and every run's effects equal the reference effects as a multiset |
| G4 | G2 and every run's effects equal the reference effects in order (this is `kmgym.compare`) |

Input: `results/2026-12-21_run50784414100/` only. Output per grader: bad variants caught (x/4), good variants wrongly rejected (y/5), and the per-variant verdicts.

Acceptance:
- Code in `src/kmgym/ablation.py`, a pure function of the two run dicts; no I/O except a `main()` that prints a markdown table.
- A test proves G4 gives the same verdict as `compare_runs` for every variant in the committed run (so the ablation cannot drift from the real grader).
- Unit tests for each grader on hand-made records, each failing for the right reason.

## Experiment 2: mutation analysis (C5)

Mutants of `compare.py`, one check removed each:

1. no save check; 2. order compared as a set; 3. no end-state check; 4. no pinned state; 5. no deterministic-reference check; 6. no empty-reference check; 7. only the first repeat checked; 8. bad variants never flagged; 9. no input validation.

Acceptance:
- `scripts/mutation.py` applies each mutant to a copy of the package in a temp dir, runs `tests/test_grader_attacks.py` against that copy, and never modifies files in the repo (checked: `git status` clean after it runs).
- Output: a markdown table, mutant to killed yes/no and the first failing test, written to `results/mutation/<date>.md` and committed.
- A surviving mutant fails the script with exit 1 (it means a missing test, or a check that is not needed; either is a finding, recorded in CLAIMS.md).

## Evidence: notebook 02

Order: question; the five graders in one table; the ablation result table and the per-variant verdicts; one line per claim C2 to C4 with an `assert` behind it; the mutation table read from the committed file; known limits (from the attack test docstring and README).
Same hygiene as notebook 01: replay only, outputs committed, executed by `tests/test_notebooks.py`.

## Out of scope

New cases, model baselines, live runs. Rates across real-world migrations: n = 4 bad, 5 good is an existence proof only.
