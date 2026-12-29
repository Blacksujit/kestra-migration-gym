<img src="assets/banner.svg" width="100%" alt="Two trains with a green signal each. The one for Kestra 1.3 pulls the wagons A, m1, x. The one for Kestra 2.x pulls m1, A, x, and a magnifying glass is on the first wagon that is not the same.">

# Does your migrated Kestra flow still do the same thing?

Kestra 2.x saves it, and the run ends `SUCCESS`. That does not tell you if the flow still sends the same calls.

[![check](https://github.com/Blacksujit/kestra-migration-gym/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/Blacksujit/kestra-migration-gym/actions/workflows/check.yml)
[![license](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

`kmgym check` runs your original flow on Kestra 1.3 and the migrated one on 2.x, records what each of them sends out, and shows you the difference.

## Quick start

You need Python 3.10 or newer, [pipx](https://pipx.pypa.io) and Docker. Tested on Linux only.

```
pipx install git+https://github.com/Blacksujit/kestra-migration-gym
kmgym check --record original.yaml migrated.yaml
```

With `--record`, a task that could touch a real service, such as Slack or a database, is not run. Its properties go to a local recorder instead, and those are compared. Your files are not changed, and `{{ secret('X') }}` is sent as the name `X`, not as a value.

This is the output for [a flow that posts to Slack](tests/flows/record/alert_v1.yaml) and [a migration of it](tests/flows/record/alert_v2_unbracketed.yaml) that forgot one pair of brackets:

```
original                                           migrated
  POST /tell_team payload={                        POST /tell_team payload={
!   "text": "Orders are late: PAYMENTS"              "text": "Orders are late: payments"
  POST /refresh password=<secret DB_PASSWORD> ...  POST /refresh password=<secret DB_PASSWORD> ...
  POST /refresh password=<secret DB_PASSWORD> ...  POST /refresh password=<secret DB_PASSWORD> ...
  ended SUCCESS                                    ended SUCCESS

verdict: different
```

The exit code is 0 for `same`, 1 for `different` and 2 for `no verdict`, so you can use it in a script. The first run downloads two Kestra images. After that, a flow like this one takes about 30 seconds.

Flows with inputs, Flow triggers and schedules work too: see the [guide](docs/guide.md).

**No Docker?** [Notebook 01](notebooks/01_the_problem.ipynb) replays a stored run, without any server.

## What can go wrong

This is a real run, and the one in the picture above. The values of two nested loops changed places:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
  <img src="assets/hero-light.svg" width="800" alt="The same flow on two versions of Kestra. The original on 1.3.52 is saved, ends SUCCESS and calls A-m1-x, A-m1-y, A-m2-x. The migrated flow on 2.1.1 is saved, ends SUCCESS and calls m1-A-x, m1-A-y, m2-A-x. Verdict: different.">
</picture>

2.x saved every one of these migrated flows. Each was run on real servers.

| what happens on 2.x | how the run looks | where it comes from |
|---|---|---|
| The values of nested loops change places | `SUCCESS` | Kestra's skill for coding agents, now fixed ([#80](https://github.com/kestra-io/agent-skills/issues/80)) |
| `a ?? b \| upper` gives another value | `SUCCESS` | the expression language changed ([#77](https://github.com/kestra-io/kestra2-flow-migration/issues/77)) |
| A flow that starts after another flow never starts | no run at all | `kestra-migrate` 2.6.14 ([#15](https://github.com/kestra-io/kestra2-flow-migration/pull/15), [#73](https://github.com/kestra-io/kestra2-flow-migration/issues/73)) and the skill ([#84](https://github.com/kestra-io/agent-skills/issues/84)) |
| A schedule also runs on weekends and holidays | `SUCCESS` | `kestra-migrate` 2.6.14 ([#75](https://github.com/kestra-io/kestra2-flow-migration/issues/75)) |
| A loop runs its steps at the same time, not in order | `SUCCESS` | a migration agent, reported by another user ([#68](https://github.com/kestra-io/agent-skills/issues/68)) |
| A default from `pluginDefaults` is lost | `SUCCESS` | written by us as a test |
| The `AllowFailure` around a task is lost | `FAILED` | written by us as a test |

**Check this one before you upgrade:** 1.3.52 reads `a ?? b | f` as `(a ?? b) | f`, and 2.x reads it as `a ?? (b | f)`. Write the brackets, and both versions give the 1.3.52 value.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/how-dark.svg">
  <img src="assets/how-light.svg" width="800" alt="original.yaml runs on Kestra 1.3.52 and migrated.yaml on Kestra 2.1.1. Their calls, the order of the calls and the end state are compared, and the verdict is same, different or no verdict.">
</picture>

1. Each version gets a fresh server in Docker, which is removed at the end.
2. Each flow runs twice. If the original does not do the same thing both times, there is no verdict.
3. The calls, their order and the end state are compared. A flow that only the new version refuses, or that never starts there, is `different`.

[Notebook 00](notebooks/00_how_it_works.ipynb) follows one flow through every step.

## The work, notebook by notebook

Each notebook holds its code and its output, and reads the stored records of real runs. You can read them on GitHub, or run them with Python only.

| notebook | question | answer |
|---|---|---|
| [00 How it works](notebooks/00_how_it_works.ipynb) | How does a flow get a verdict? | One flow, from the original file to the verdict |
| [01 The problem](notebooks/01_the_problem.ipynb) | Can a migrated flow end `SUCCESS` and still be wrong? | Yes: a loop runs its steps at the same time, not in order |
| [02 The grader](notebooks/02_the_grader.ipynb) | Which checks find a broken migration? | "2.x saves it" finds 0 of 4, the end state 1, the calls and their order all 4 |
| [03 The official tool](notebooks/03_the_official_tool.ipynb) | Does the output of `kestra-migrate` behave the same? | 53 of 80 test flows do |
| [04 Before you upgrade](notebooks/04_before_you_upgrade.ipynb) | What should I look for in my own flows? | Nine things, with code that scans a folder |

The work on coding agents has no notebook yet. Its tables are in [the results](docs/results.md#coding-agents).

## What we found

- **The official tool.** We ran the output of `kestra-migrate` 2.6.14 on 80 of the tool's own test flows. 53 behaved like the original, and 20 of the other 27 never start.
- **Coding agents.** Two Claude models migrated 33 flows that start on a trigger, three times each. With Kestra's migration guide, 189 of 198 answers behaved like the original. With Kestra's skill for coding agents it was 119 of 198, mostly because of a few wrong lines in the skill ([#84](https://github.com/kestra-io/agent-skills/issues/84)).
- **Which checks matter.** We graded 4 broken migrations. "2.x saves it" catches none of them, adding the end state catches 1, and adding the calls and their order catches all 4.

These flows are not a random sample, so none of this is a failure rate for real migrations. Tables, causes and runs are in [the results](docs/results.md). Every number has a row in [`paper/CLAIMS.md`](paper/CLAIMS.md) with its CI run and sample size.

## Limits

- One version jump: Kestra 1.3.52 to 2.1.1. Other images can be given with `--old-image` and `--new-image`, but we have not tested them.
- Recorded tasks are not run. You see what they were given, not what the service would have done with it.
- `--record` refuses a flow in which another task reads the output of a recorded task. It says so and gives no verdict.
- Only Flow and Schedule triggers, and one trigger per flow.
- `same` covers the inputs and dates you ran, not all of them.

## Contributing

Real cases are what this repo needs most. If a migration changed your flow without telling you, [open an issue](https://github.com/Blacksujit/kestra-migration-gym/issues/new/choose) with the two flows. To change the code, see [CONTRIBUTING.md](CONTRIBUTING.md).

Apache-2.0. Flows in `corpus/` are adapted from [kestra-io/kestra2-flow-migration](https://github.com/kestra-io/kestra2-flow-migration); see [`NOTICE`](NOTICE). This is an independent project, not affiliated with Kestra.
