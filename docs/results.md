# Results

Every number here has a row in [`paper/CLAIMS.md`](../paper/CLAIMS.md) with its CI run, sample size and limits. "Same" always means the same recorded calls, order and end state on Kestra 2.1.1 as the original had on 1.3.52.

## The official migration tool

We ran the output of `kestra-migrate` 2.6.14 on the tool's own test flows.

| flows | same | what differs in the rest |
|---|---|---|
| started by hand | 16 of 17 | `logs.Fetch` sometimes counts its own log line |
| Flow triggers | 16 of 36 | 20 never fire: 18 from a known bug with an open fix ([#15](https://github.com/kestra-io/kestra2-flow-migration/pull/15)), 2 from a moved `states` filter ([#73](https://github.com/kestra-io/kestra2-flow-migration/issues/73)) |
| schedules | 20 of 26 | 3 run on extra dates ([#75](https://github.com/kestra-io/kestra2-flow-migration/issues/75), [#76](https://github.com/kestra-io/kestra2-flow-migration/issues/76)), 3 send different text |
| webhook | 1 of 1 | |

This is not a failure rate for real migrations: these are the maintainers' test flows, and many are close copies of each other. [Notebook 03](../notebooks/03_the_official_tool.ipynb) counts them again from the raw records.

## Coding agents

Two Claude models migrated 33 flows that start on a trigger (18 after another flow, 14 on a schedule, and one from a real upgrade), three times with each of three texts: a short request only, Kestra's migration guide, or Kestra's skill for coding agents.

| model | no text | guide | skill |
|---|---|---|---|
| Sonnet 5.6 | 67 of 99 same | 96 of 99 same | 60 of 99 same |
| Haiku 5.5 | 0 of 99 same | 93 of 99 same | 59 of 99 same |

On the 9 flows for which we expected the skill to fail, 54 of 54 answers with the skill never start, and 54 of 54 with the guide behave like the original. After we corrected two rows of the skill, 47 of 54 did. A third line causes most of the rest. We reported this in [agent-skills#84](https://github.com/kestra-io/agent-skills/issues/84).

The agents had no shell and no server to test on, and both models come from one maker. Specs [11](specs/11-agents.md), [12](specs/12-agents-control.md) and [13](specs/13-agents-line-9.md) have the method and the predictions, including the ones that were wrong. [Notebook 05](../notebooks/05_coding_agents.ipynb) recounts these numbers from the raw records.

## Which checks matter

We graded 4 broken and 5 correct migrations. Checking only that 2.x saves the flow catches 0 of the 4 broken ones, adding the end state catches 1, and adding the calls and their order catches all 4.

From [CI run 50784414100](https://github.com/Blacksujit/kestra-migration-gym/actions/runs/50784414100):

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

The `allow_failure` good variants end `SUCCESS` instead of `WARNING` because neither documented migration keeps that state ([kestra#22705](https://github.com/kestra-io/kestra/issues/22705)). The grader pins this one change. Two of the four broken variants come from upstream reports and two are written by us: see [`cases/PROVENANCE.md`](../cases/PROVENANCE.md).

The grader can be fooled. A flow that hard-codes the expected calls scores as correct. On a case without a pinned state, a run record copied from 1.3 cannot be told apart from a real 2.x run.

## More

- [Notebooks](../notebooks/README.md): the same results step by step, from the stored records.
- [Paper](../paper/paper.md): method, failures and full limits.
- [Specs](specs): what we planned before each experiment, and what came out.
