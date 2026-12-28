# Spec 10: a flow from a real upgrade

Status: done (2026-12-28). All predictions held in CI run 52278303470, see [Result](#result). The files are in `corpus/real/dbt_test_after_run/`, the two cases in the `triggers` job of `check.yml`.

## Question

Someone upgraded a flow from 1.x to 2.x by hand. Does the original, their version and the output of `kestra-migrate` start in the same cases?

## The flow

`03_dbt_test.yml` of harikesavb/Real-Time-Stock-Market-Pipeline (MIT). It starts after `02_dbt_run` ends in SUCCESS, but only if that flow's output `emit_downstream_trigger` is `'true'`. The dbt task is replaced by a recorder call, and the trigger is kept as written.

| file | condition on the output |
|---|---|
| `v1.yaml` | `ExecutionOutputs`: `trigger.outputs.emit_downstream_trigger == 'true'` |
| `v2_author.yaml` | `when`: `execution.outputs.emit_downstream_trigger == 'true'` |
| `v2_observed_kestra_migrate.yaml` | `when`: `trigger.outputs.emit_downstream_trigger == 'true'` |

`kestra-migrate` 2.6.14 copies the expression unchanged, exits with 0 and prints no warning. `--check` calls the result v2-compatible. The unadapted flow gives the same trigger.

## Prediction, written before any run

| file | version | after output 'true' | after output 'false' |
|---|---|---|---|
| v1 | 1.3.52 | starts | does not start |
| v2_author | 2.1.1 | starts | does not start |
| v2_observed_kestra_migrate | 2.1.1 | never starts | does not start |

Reasons, all read and not run:

- `ExecutionOutputs.java` at v1.3.52 puts the flow outputs under `trigger.outputs`.
- `DependsOn` in `Flow.java` at v2.1.1 renders `when` with the context of the upstream execution, where the flow outputs are under `execution.outputs`. A `when` that cannot be rendered counts as "not matched" (`FlowTriggerService.java`).
- The migration guide (trigger-conditions-redesign, read 2026-12-28) replaces `trigger.outputs.<key>` with `execution.outputs.<key>`.

The open fix kestra2-flow-migration#15 changes the names the tool generates itself. Its diff does not touch expressions copied from `ExecutionOutputs`.

## What the check needs first

`upstream.yaml` and `upstream_neg.yaml` are the same flow with a different output, so they have the same namespace and id. `kmgym check` used to refuse that. It now accepts it when the two files differ, and saves each one again with PUT just before it runs, as `_save_upstream` in `probe.py` does. `--fires` or `--silent` with the id of the user's own flow stays refused.

## Expected exit codes in CI

| migrated flow | exit code | the output must say |
|---|---|---|
| `v2_author.yaml` | 0 | `verdict: same` |
| `v2_observed_kestra_migrate.yaml` | 1 | `The migrated flow never started after --fires.` |

The text matters: a flow that 2.1.1 refuses also gives exit code 1, and that is not the prediction.

If v1 does not start on 1.3.52, the case is dropped and recorded. One flow says nothing about how common this is.

## Result

CI run 52278303470 on commit e8299c4, job `triggers`. Two repeats per version and command, and v1 is part of both commands. The records are in `results/2026-12-28_run52278303470`, and `tests/test_check_triggers.py` computes the verdicts from them again.

| file | version | after output 'true' | after output 'false' | exit code |
|---|---|---|---|---|
| v1 | 1.3.52 | started, 4 of 4 | did not start, 0 of 4 | |
| v2_author | 2.1.1 | started, 2 of 2 | did not start, 0 of 2 | 0, `verdict: same` |
| v2_observed_kestra_migrate | 2.1.1 | never started, 0 of 2 | did not start, 0 of 2 | 1, `The migrated flow never started after --fires.` |

The migrated flow was saved without an error, and the server log shows that the upstream flow ended in SUCCESS each time. For a flow that never starts, the 'false' column shows nothing.

The two v2 files differ only in the expression and in the order of the keys, so the expression makes the difference. Why 2.1.1 does not match it is still read from the source: the server log has no message about it.
