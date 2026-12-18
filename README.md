# kmgym

## What this is

Migrated Kestra flows can validate and end `SUCCESS` yet behave differently.
This repo runs the old flow on Kestra 1.3, the migrated flow on Kestra 2.x, and compares the external effects they produce.

## Quickstart

- `make demo` is planned.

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
