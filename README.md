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

## Limits

- Four hand-written cases only.
- One product (Kestra).
- One version jump (1.3 to 2.x).
- No model baselines yet.
- The grader compares effects only. A flow that hard-codes the reference effects scores as correct.
- On a case without a pinned state, a run record copied from 1.3 is indistinguishable from a real 2.x run.
