# Where each broken migration comes from

| case / bad variant | source | upstream status (checked 2026-12-21) |
|---|---|---|
| `nested_parents/v2_bad_skill_mapping` | The `parents[n]` to `item.parents[n]` mapping in Kestra's agent skill `upgrading-instances/references/foreach-to-loop.md`. Found by this gym. | Reported as [agent-skills#80](https://github.com/kestra-io/agent-skills/issues/80); fixed by the maintainers in [agent-skills#81](https://github.com/kestra-io/agent-skills/pull/81), merged 2026-12-16. |
| `sequential_order/v2_bad_default_concurrency` | `ForEach` renamed to `Loop` without `concurrencyLimit: 1`. The same mistake by a migration agent was reported by another user in [agent-skills#68](https://github.com/kestra-io/agent-skills/issues/68). The [migration guide](https://kestra.io/docs/migration-guide/v2.0.0/foreach-loop) says to add `concurrencyLimit: 1`. | #68 closed 2026-12-11. |
| `plugin_defaults/v2_bad_dropped` | Written by us: a plugin default lost during migration. Hypothetical. | none |
| `allow_failure/v2_bad_dropped_guard` | Written by us: the `AllowFailure` guard dropped during migration. Hypothetical. | none |
| `flow_trigger_prefix/v1` | `input-flows/example-blueprints/flow-condition-executionnamespace.yaml` in [kestra-io/kestra2-flow-migration](https://github.com/kestra-io/kestra2-flow-migration) at `afd42ea`: Slack task replaced by a recorder call, `# extend:` block dropped, trigger kept as written. `upstream.yaml` is written by us. Variants come from `kestra-migrate` 2.6.14 and from PR #15 built at its head. | [PR #15](https://github.com/kestra-io/kestra2-flow-migration/pull/15), head `6f55e403f371abf78e7aa8fcaa160544271f7f01`. |

The `allow_failure` good variants end `SUCCESS` instead of `WARNING` on 2.1.1: [kestra#22705](https://github.com/kestra-io/kestra/issues/22705), open on 2026-12-21.

The Parallel and Dag `onChildFailure` cases (spec 04, C13) were removed after CI run 50848516171: see spec 04, Amendment 3.
