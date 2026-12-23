# kmgym

## What this is

Migrated Kestra flows can validate and end `SUCCESS` yet behave differently.
This repo runs the old flow on Kestra 1.3, the migrated flow on Kestra 2.x, and compares the external effects they produce.

## Quickstart

Replay the stored results of a real CI run (needs only Python):

```
pip install -e .[notebooks] jupyterlab
python -m kmgym.compare results/2026-12-21_run50784414100/v1.json results/2026-12-21_run50784414100/v2.json
jupyter lab notebooks/01_the_problem.ipynb
```

Start with [notebook 01](notebooks/01_the_problem.ipynb). Live mode (`KMGYM_LIVE=1`) needs Docker on Linux.

## Findings so far

Real runs found the following differences in `cases/`:

- `nested_parents/`: loop value swap.
- `sequential_order/`: reversed order.
- `plugin_defaults/`: dropped default.
- `allow_failure/`: known upstream change, kestra#22705.

All 9 variants from [CI run 50784414100](https://github.com/Blacksujit/kestra-migration-gym/actions/runs/50784414100) (raw data in `results/2026-12-21_run50784414100/`). Every `v2_bad*` variant is saved by 2.x, and 3 of the 4 end in the same state as on 1.3, so only their effects show the difference. The `allow_failure` good variants end `SUCCESS` instead of `WARNING` because no 2.1.1 migration can keep that state (kestra#22705); the grader pins this change.

| case | variant | 2.x saves it | state 1.3 / 2.x | same effects | same order |
|---|---|---|---|---|---|
| allow_failure | v2_bad_dropped_guard | True | WARNING / FAILED | False | False |
| allow_failure | v2_good | True | WARNING / SUCCESS | True | True |
| allow_failure | v2_good_transmit_failed | True | WARNING / SUCCESS | True | True |
| nested_parents | v2_bad_skill_mapping | True | SUCCESS / SUCCESS | False | False |
| nested_parents | v2_good | True | SUCCESS / SUCCESS | True | True |
| plugin_defaults | v2_bad_dropped | True | SUCCESS / SUCCESS | False | False |
| plugin_defaults | v2_good | True | SUCCESS / SUCCESS | True | True |
| sequential_order | v2_bad_default_concurrency | True | SUCCESS / SUCCESS | True | False |
| sequential_order | v2_good | True | SUCCESS / SUCCESS | True | True |

## Limits

- The table above covers four hand-written cases. The other results, listed in [the claims ledger](paper/CLAIMS.md), use the test flows of the `kestra-migrate` maintainers. Neither is a sample of user flows.
- One product (Kestra).
- One version jump (1.3 to 2.x).
- No model baselines yet.
- The grader compares effects only. A flow that hard-codes the reference effects scores as correct.
- On a case without a pinned state, a run record copied from 1.3 is indistinguishable from a real 2.x run.
