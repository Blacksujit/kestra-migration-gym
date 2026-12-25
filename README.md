# kestra-migration-gym

**Your migrated workflow validates and ends `SUCCESS`. Does it still do the same thing?**

This repo runs a Kestra flow on 1.3 and its migrated version on 2.x, records what each one does to the outside world, and compares the two: which calls were made, in which order, and how the run ended.

One example from a real run. A three-level nested loop was migrated with the mapping from Kestra's own agent skill. Kestra 2.1.1 accepted the result and ran it to `SUCCESS`:

| | end state | what the flow sent |
|---|---|---|
| original on 1.3.52 | `SUCCESS` | `A-m1-x` `A-m1-y` `A-m2-x` `A-m2-y` ... |
| migrated on 2.1.1 | `SUCCESS` | `m1-A-x` `m1-A-y` `m2-A-x` `m2-A-y` ... |

The two outer loop values are swapped, and nothing in Kestra says so. We reported it ([agent-skills#80](https://github.com/kestra-io/agent-skills/issues/80)) and the maintainers fixed it ([#81](https://github.com/kestra-io/agent-skills/pull/81)).

## Try it in a minute

Needs only Python 3.10 or newer. It replays the stored records of a real CI run:

```
git clone https://github.com/Blacksujit/kestra-migration-gym
cd kestra-migration-gym
pip install -e .
python -m kmgym.compare results/2026-12-21_run50784414100/v1.json results/2026-12-21_run50784414100/v2.json
```

For the explained version, install the notebook extras and open [notebook 01](notebooks/01_the_problem.ipynb):

```
pip install -e ".[notebooks]" jupyterlab
jupyter lab notebooks/01_the_problem.ipynb
```

## What we found

We ran the output of Kestra's official migration tool, `kestra-migrate` 2.6.14, on the tool's own test flows. "Same" means the same recorded behaviour on 2.1.1 as the original had on 1.3.52.

| flows | same | what differs in the rest |
|---|---|---|
| started by hand | 16 of 17 | `logs.Fetch` sometimes counts its own log line |
| Flow triggers | 16 of 36 | 20 never fire: 18 from a known bug with an open fix ([#15](https://github.com/kestra-io/kestra2-flow-migration/pull/15)), 2 from a moved `states` filter ([#73](https://github.com/kestra-io/kestra2-flow-migration/issues/73)) |
| schedules | 20 of 26 | 3 run on extra dates ([#75](https://github.com/kestra-io/kestra2-flow-migration/issues/75), [#76](https://github.com/kestra-io/kestra2-flow-migration/issues/76)), 3 send different text |
| webhook | 1 of 1 | |

These are the maintainers' test flows, not user flows, so the numbers are not a failure rate for real migrations. Many flows are close copies of each other.

Also worth knowing before you upgrade: Kestra 2.x reads `a ?? b | f` as `a ?? (b | f)`, while 1.3.52 reads it as `(a ?? b) | f`. The flow saves and succeeds on both and can produce a different value. Brackets around the `??` part give the 1.3.52 value on both ([#77](https://github.com/kestra-io/kestra2-flow-migration/issues/77)).

The full study, with diagrams, method, failures and limits, is in the [paper draft](paper/paper.md).

Every number above has a row in [`paper/CLAIMS.md`](paper/CLAIMS.md) with its CI run, sample size and limits.

## Why "it validates" is not enough

We wrote or collected 4 broken and 5 correct migrations and graded them with more and more checks:

- checking only that 2.x saves the flow catches 0 of the 4 broken ones
- adding the end state catches 1 of 4
- adding the recorded calls and their order catches 4 of 4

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

## Test your own flow

Needs Python and Docker. Tested on Linux only.

1. In both versions of your flow, replace each task that touches the outside world with an HTTP request to `http://localhost:9000/`, with whatever you want to compare in the URL or body.
2. Run:

```
kmgym check original.yaml migrated.yaml
```

It runs each flow twice on a fresh Kestra server and prints the calls side by side. This is a real result, for a migration that left `??` without brackets:

```
original                                  migrated
! GET /e?m=start-NIGHTLY                  GET /e?m=start-nightly
  GET /e?m=charge-o1                      GET /e?m=charge-o1
  ...
  ended SUCCESS                           ended SUCCESS

verdict: different
```

The exit code is 0 for `same`, 1 for `different` and 2 for `no verdict`, with the reason. The first run downloads two Kestra images. After that, a short flow takes about half a minute.

Flows with triggers or inputs are not supported yet. Tasks that could touch a real service are refused unless you allow them; see `kmgym check --help`.

If a migration changed your flow without telling you, please [open an issue](https://github.com/Blacksujit/kestra-migration-gym/issues) with the two flows. Real cases are what this repo needs most.

## Limits

- One product (Kestra) and one version jump (1.3.52 to 2.1.1).
- The corpus is the migration tool's own test flows. Tasks that call real services are replaced by recorder calls.
- Only recorded calls, their order and the end state are compared. A flow that hard-codes the expected calls scores as correct.
- On a case without a pinned state, a run record copied from 1.3 cannot be told apart from a real 2.x run.
- No results yet on how often AI models make these mistakes.

## Layout

- `cases/`: hand-made cases with their sources
- `corpus/`: flows from kestra-migrate's test set, with every exclusion listed in the `SAMPLE.md` files
- `results/`: raw records of the CI runs
- `src/kmgym/`: the command (`check.py`), the runner for the repo's cases (`probe.py`) and the grader (`compare.py`)
- `paper/CLAIMS.md`: each claim, its evidence and its limits

## Licence

Apache-2.0. Flows in `corpus/` are adapted from [kestra-io/kestra2-flow-migration](https://github.com/kestra-io/kestra2-flow-migration); see [`NOTICE`](NOTICE). This is an independent project, not affiliated with Kestra.
