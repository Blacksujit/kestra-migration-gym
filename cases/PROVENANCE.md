# Where each broken migration comes from

| case / bad variant | source | upstream status (checked 2026-12-21) |
|---|---|---|
| `nested_parents/v2_bad_skill_mapping` | The `parents[n]` to `item.parents[n]` mapping in Kestra's agent skill `upgrading-instances/references/foreach-to-loop.md`. Found by this gym. | Reported as [agent-skills#80](https://github.com/kestra-io/agent-skills/issues/80); fixed by the maintainers in [agent-skills#81](https://github.com/kestra-io/agent-skills/pull/81), merged 2026-12-16. |
| `sequential_order/v2_bad_default_concurrency` | `ForEach` renamed to `Loop` without `concurrencyLimit: 1`. The same mistake by a migration agent was reported by another user in [agent-skills#68](https://github.com/kestra-io/agent-skills/issues/68). The [migration guide](https://kestra.io/docs/migration-guide/v2.0.0/foreach-loop) says to add `concurrencyLimit: 1`. | #68 closed 2026-12-11. |
| `plugin_defaults/v2_bad_dropped` | Written by us: a plugin default lost during migration. Hypothetical. | none |
| `allow_failure/v2_bad_dropped_guard` | Written by us: the `AllowFailure` guard dropped during migration. Hypothetical. | none |

The `allow_failure` good variants end `SUCCESS` instead of `WARNING` on 2.1.1: [kestra#22705](https://github.com/kestra-io/kestra/issues/22705), open on 2026-12-21.

| case / variant | source | upstream status (checked 2026-12-21) |
|---|---|---|
| `parallel_child_failure/v2_observed_guide` | The "After" block of the [Parallel and Dag onChildFailure guide](https://kestra.io/docs/migration-guide/v2.0.0/parallel-dag-on-child-failure) (kestra-io/docs `ce76b0c83b99b1b7d21447570fec9ac946e7203f`): `onChildFailure: CONTINUE` on the Parallel. Observed, not graded: [kestra#22377](https://github.com/kestra-io/kestra/issues/22377) reports that CONTINUE still stops Sequential branches. | kestra#22377 open |
| `dag_child_failure/v2_good` | The guide's Dag example (same page): `onChildFailure: CONTINUE` on the Dag. 2.1.1 is past 2.0.8, where the Dag default became FAIL. | none |
