# kestra-migration-gym

**Your migrated workflow validates and ends `SUCCESS`. Does it still do the same thing?**

This repo runs a Kestra flow on 1.3 and its migrated version on 2.x, records the calls each one makes, and compares the calls, their order and the end state.

One real result: a nested loop, migrated with the mapping from Kestra's own agent skill. Kestra 2.1.1 accepted it and ran it to `SUCCESS`, with the two outer loop values swapped:

| | end state | what the flow sent |
|---|---|---|
| original on 1.3.52 | `SUCCESS` | `A-m1-x` `A-m1-y` `A-m2-x` `A-m2-y` ... |
| migrated on 2.1.1 | `SUCCESS` | `m1-A-x` `m1-A-y` `m2-A-x` `m2-A-y` ... |

We reported it ([agent-skills#80](https://github.com/kestra-io/agent-skills/issues/80)) and the maintainers fixed it ([#81](https://github.com/kestra-io/agent-skills/pull/81)).

## Test your own flow

Needs Python 3.10 or newer and Docker. Tested on Linux only.

```
git clone https://github.com/Blacksujit/kestra-migration-gym
cd kestra-migration-gym
pip install -e .
```

In both versions of your flow, replace each task that touches the outside world with an HTTP request to `http://localhost:9000/`, with whatever you want to compare in the URL or body. Then run:

```
kmgym check original.yaml migrated.yaml
```

It runs each flow twice on a fresh Kestra server. This is a real result, for a migration that left `??` without brackets:

```
original                                  migrated
! GET /e?m=start-NIGHTLY                  GET /e?m=start-nightly
  GET /e?m=charge-o1                      GET /e?m=charge-o1
  ...
  ended SUCCESS                           ended SUCCESS

verdict: different
```

The exit code is 0 for `same`, 1 for `different` and 2 for `no verdict`. The first run downloads two Kestra images. After that, a short flow takes about half a minute.

If the flow has inputs, give their values with `--input customer=acme`, once per input. Inputs you leave out keep their defaults. Inputs of type `FILE` or `SECRET` are not supported yet. Tasks that could touch a real service are refused unless you allow them; see `kmgym check --help`.

If the flow starts when another flow ends (a Flow trigger), write a small flow that should start yours and one that should not, and give both:

```
kmgym check original.yaml migrated.yaml --fires failed.yaml --silent other.yaml
```

This is a real result for a failure alert, migrated by `kestra-migrate` 2.6.14:

```
original                                  migrated
! POST /e?m=send&x=<execution> ...        -
! ended SUCCESS                           did not start
The migrated flow never started after --fires.

verdict: different
```

This takes about two and a half minutes, or four and a half if the migrated flow never starts. A trigger with a window under 150 seconds takes longer. `--silent` is optional.

If the trigger looks at an output or a label of the other flow, both files can have the same id and namespace and differ only in that value.

If the flow runs on a schedule (a Schedule trigger), choose a period in the past. Both versions then replay the dates in it:

```
kmgym check original.yaml migrated.yaml --from 2025-12-01 --to 2026-02-01
```

This is a real result for a flow that should skip weekends and public holidays, migrated by `kestra-migrate` 2.6.14:

```
dates before conditions: 62
original: 43 dates     migrated: 62 dates
! Sat 2025-12-06 11:00 UTC   only migrated
! Sun 2025-12-07 11:00 UTC   only migrated
...
! Thu 2025-12-25 11:00 UTC   only migrated
...

verdict: different
```

The period decides what is tested, so choose one with dates on which the flow should not run, such as a holiday. It can hold up to 200 dates of the cron, `--from` is included, `--to` is not, and both are in UTC. In our CI this took 9 to 12 minutes for 43 to 63 dates, with the download of both images.

Other triggers, and flows with more than one trigger, are not supported yet.

**No Docker?** Replay the stored records of a CI run instead, or open [notebook 01](notebooks/01_the_problem.ipynb):

```
python -m kmgym.compare results/2026-12-21_run50784414100/v1.json results/2026-12-21_run50784414100/v2.json
```

## What we found

We ran the output of Kestra's official migration tool, `kestra-migrate` 2.6.14, on the tool's own test flows. "Same" means the same recorded behaviour on 2.1.1 as the original had on 1.3.52.

| flows | same | what differs in the rest |
|---|---|---|
| started by hand | 16 of 17 | `logs.Fetch` sometimes counts its own log line |
| Flow triggers | 16 of 36 | 20 never fire: 18 from a known bug with an open fix ([#15](https://github.com/kestra-io/kestra2-flow-migration/pull/15)), 2 from a moved `states` filter ([#73](https://github.com/kestra-io/kestra2-flow-migration/issues/73)) |
| schedules | 20 of 26 | 3 run on extra dates ([#75](https://github.com/kestra-io/kestra2-flow-migration/issues/75), [#76](https://github.com/kestra-io/kestra2-flow-migration/issues/76)), 3 send different text |
| webhook | 1 of 1 | |

This is not a failure rate for real migrations: these are the maintainers' test flows, and many are close copies of each other.

**Check before you upgrade:** 2.x reads `a ?? b | f` as `a ?? (b | f)`, 1.3.52 as `(a ?? b) | f`. The flow succeeds on both and can produce a different value. Write `(a ?? b) | f` to get the 1.3.52 value on both ([#77](https://github.com/kestra-io/kestra2-flow-migration/issues/77)).

We also graded 4 broken and 5 correct migrations. Checking only that 2.x saves the flow catches 0 of the 4 broken ones, adding the end state catches 1, and adding the calls and their order catches all 4.

<details>
<summary>All 9 variants, from <a href="https://github.com/Blacksujit/kestra-migration-gym/actions/runs/50784414100">CI run 50784414100</a></summary>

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

The `allow_failure` good variants end `SUCCESS` instead of `WARNING` because neither documented migration keeps that state ([kestra#22705](https://github.com/kestra-io/kestra/issues/22705)). The grader pins this one change. Two of the four broken variants come from upstream reports and two are written by us: see [`cases/PROVENANCE.md`](cases/PROVENANCE.md).

</details>

Method, failures and full limits are in the [paper](paper/paper.md). Every number here has a row in [`paper/CLAIMS.md`](paper/CLAIMS.md) with its CI run and sample size.

## Limits

- One product and one version jump: Kestra 1.3.52 to 2.1.1.
- Tasks that call real services are replaced by recorder calls. Only calls, their order and the end state are compared.
- A flow that hard-codes the expected calls scores as correct. On a case without a pinned state, a run record copied from 1.3 cannot be told apart from a real 2.x run.
- No results yet on how often AI models make these mistakes.

## Contributing

If a migration changed your flow without telling you, please [open an issue](https://github.com/Blacksujit/kestra-migration-gym/issues) with the two flows. Real cases are what this repo needs most.

Apache-2.0. Flows in `corpus/` are adapted from [kestra-io/kestra2-flow-migration](https://github.com/kestra-io/kestra2-flow-migration); see [`NOTICE`](NOTICE). This is an independent project, not affiliated with Kestra.
