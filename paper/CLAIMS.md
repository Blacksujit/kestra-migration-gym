# Claims ledger

Status: `proven` = CI-run evidence and an `assert` behind it; `supported` = evidence exists but with a stated gap; `open` = not yet tested. See `docs/ML_FACTORY.md`.

| id | claim | evidence | n and limits | status |
|---|---|---|---|---|
| C1 | A migrated flow can be accepted by Kestra 2.1.1 and end in the same state as on 1.3, yet produce different external effects. | CI runs 50784414100 (replay) and 50787475741 (live); `notebooks/01_the_problem.ipynb` | 3 of 4 hand-written bad migrations; existence only, not a rate | proven |
| C2 | A grader that checks only "saves and ends in the same state" misses broken migrations. | `notebooks/02_the_grader.ipynb`, `src/kmgym/ablation.py`; data from CI run 50784414100 | 4 bad, 5 good variants; saves-only (G0) catches 0 of 4, plus end state (G1) 1 of 4, full grader 4 of 4; existence only | proven |
| C3 | An end-state check without the pinned known change rejects correct migrations. | `notebooks/02_the_grader.ipynb`; data from CI run 50784414100 | same data; G1 rejects 2 of 5 good variants, both `allow_failure`; one pinned change only | proven |
| C4 | Effects compared as a set are not enough; order is needed. | `notebooks/02_the_grader.ipynb`; data from CI run 50784414100 | one case (`sequential_order`); G3 catches 3 of 4 bad variants | proven |
| C5 | Every check in `kmgym.compare` is needed: removing any one makes an attack test fail. | `scripts/mutation.py`, `results/mutation/2026-12-21.md`, notebook 02 | 9 of 9 mutants killed; attack tests are hand-written. CI asserts the committed file, but does not re-run the script, so the file can go stale | supported |
| C6 | Both documented 2.x migrations of `allowFailure` inside a loop end `SUCCESS` where 1.3 ended `WARNING`. | CI run 50784414100; kestra#22705 | 2 migrations tried; we do not claim no migration exists | supported |
| C7 | Of five related benchmarks, none grades a migration by comparing external effects, their order and end state across real runs of the old and new version. | `papers/SYNTHESIS.md` | five papers, no systematic search | supported |

## Gaps before any paper

- Where each bad variant comes from (a real migration tool, a documented mistake, or written by us) is not recorded per case. Needed before C1 can be called realistic.
- 4 cases. A rate needs more cases and, ideally, real migrated flows.
- No model baselines: whether models make these mistakes is open.
- C7 needs a systematic search, not five papers.
