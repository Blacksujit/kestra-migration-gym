# Claims ledger

Status: `proven` = CI-run evidence and an `assert` behind it; `supported` = evidence exists but with a stated gap; `open` = not yet tested. See `docs/ML_FACTORY.md`.

| id | claim | evidence | n and limits | status |
|---|---|---|---|---|
| C1 | A migrated flow can be accepted by Kestra 2.1.1 and end in the same state as on 1.3, yet produce different external effects. | CI runs 50784414100 (replay) and 50787475741 (live); `notebooks/01_the_problem.ipynb` | 3 of 4 bad migrations, both upstream-sourced ones among them (`cases/PROVENANCE.md`); existence only, not a rate | proven |
| C2 | A grader that checks only "saves and ends in the same state" misses broken migrations. | `notebooks/02_the_grader.ipynb`, `src/kmgym/ablation.py`; data from CI run 50784414100 | 4 bad, 5 good variants; saves-only (G0) catches 0 of 4, plus end state (G1) 1 of 4, full grader 4 of 4; existence only | proven |
| C3 | An end-state check without the pinned known change rejects correct migrations. | `notebooks/02_the_grader.ipynb`; data from CI run 50784414100 | same data; G1 rejects 2 of 5 good variants, both `allow_failure`; one pinned change only | proven |
| C4 | Effects compared as a set are not enough; order is needed. | `notebooks/02_the_grader.ipynb`; data from CI run 50784414100 | one case (`sequential_order`); G3 catches 3 of 4 bad variants | proven |
| C5 | Every check in `kmgym.compare` is needed: removing any one makes an attack test fail. | `scripts/mutation.py`, `results/mutation/2026-12-21.md`, notebook 02 | 9 of 9 mutants killed; attack tests are hand-written. CI re-runs the script on every push and fails if the committed table changes | proven |
| C6 | Both documented 2.x migrations of `allowFailure` inside a loop end `SUCCESS` where 1.3 ended `WARNING`. | CI run 50784414100; kestra#22705 | 2 migrations tried; we do not claim no migration exists | supported |
| C7 | Of five related benchmarks, none grades a migration by comparing external effects, their order and end state across real runs of the old and new version. | `papers/SYNTHESIS.md` | five papers, no systematic search | supported |
| C8 | A mapping in Kestra's own agent migration skill produced a flow that 2.1.1 accepts and runs to `SUCCESS` with the outer loop values swapped. We found no earlier issue or PR for it (searched 2026-12-16). | `cases/PROVENANCE.md`; `nested_parents` in CI run 50784414100; [agent-skills#80](https://github.com/kestra-io/agent-skills/issues/80), fixed by [#81](https://github.com/kestra-io/agent-skills/pull/81) | one bug in one skill; shows the gym finds real bugs, not how often | proven |
| C12 | The harness reproduces kestra-migrate's own known Flow-trigger bug: a 1.3 Flow trigger with an `ExecutionNamespace` PREFIX condition fires on 1.3.52; the output of release 2.6.14 saves on 2.1.1 but never fires; the output of the open fix (PR #15) fires. | `cases/flow_trigger_prefix` (from the tool's corpus at `afd42ea`); CI runs 50855266042 (`results/2026-12-21_run50855266042/`) and 50857195806; [kestra2-flow-migration#15](https://github.com/kestra-io/kestra2-flow-migration/pull/15) at `6f55e40` | one case, 2 repeats per run, 2 runs; a harness control repeating the maintainer's own result (EE 2.0.4) on OSS 2.1.1, not a finding of ours. The PR's stated cause (`ParserException` on the `when`) is not in the 2.1.1 server log; execution logs were not read. No negative case (upstream outside the prefix) | proven |

## Gaps before any paper

- Provenance is recorded in `cases/PROVENANCE.md`: 2 of 4 bad variants trace to upstream reports, 2 are written by us. More cases should come from real migrations.
- 4 cases. A rate needs more cases and, ideally, real migrated flows.
- Real blueprints gave no cases (spec 03, Amendment 1; `cases/SAMPLE.md`): of 690 blueprint flows, 288 use a changed construct, but 0 are testable with recorder-only observation. They call real services or only print.
- Real migration issues gave no cases (`cases/SAMPLE_ISSUES.md`): of 122 issues in `kestra-io/kestra` and `kestra-io/agent-skills` since the v2.0.0 release, 17 show a flow, 0 are in scope, 4 need review, and the 2 behind existing cases (agent-skills#68, #80) do not pass the filter. Public reports of migration mistakes are rare, so demand for a migration grader is not shown by issues.
- The Parallel/Dag `onChildFailure` change (spec 04, C13) gave no case: on these flows 1.3.52 already ended the execution `FAILED` at once and never started the waiting sibling, the same observable result as 2.1.1 (CI run 50848516171; spec 04, Amendment 3). The guide's "in 1.x, the other tasks kept running" held only for a task already running in the worker.
- No model baselines: whether models make these mistakes is open.
- C7 needs a systematic search, not five papers.
