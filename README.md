<img src="assets/banner.svg" width="100%" alt="Two trains with a green signal each. The one for Kestra 1.3 pulls the wagons A, m1, x. The one for Kestra 2.x pulls m1, A, x, and a magnifying glass is on the first wagon that is not the same.">

<h1 align="center">kestra-migration-gym</h1>

<p align="center"><b>A test harness for Kestra migrations. Find out if your migrated flow still does the same thing.</b></p>

<p align="center">
  <a href="https://github.com/Blacksujit/kestra-migration-gym/actions/workflows/check.yml"><img src="https://github.com/Blacksujit/kestra-migration-gym/actions/workflows/check.yml/badge.svg?branch=main" alt="check"></a>
  <a href="https://github.com/Blacksujit/kestra-migration-gym/releases"><img src="https://img.shields.io/github/v/release/Blacksujit/kestra-migration-gym" alt="release"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10 or newer"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0 license"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/guide.md">Guide</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="#notebooks">Notebooks</a> ·
  <a href="docs/results.md">Results</a> ·
  <a href="https://blackshadow.hashnode.dev/testing-a-workflow-migration-on-real-servers">Blog</a> ·
  <a href="#contributing">Contributing</a>
</p>

## A real upgrade that saved and never ran

A public data pipeline on GitHub has a flow that starts when its upstream flow ends with the output `emit_downstream_trigger` set to `'true'`. We ran the original on Kestra 1.3.52 and two upgrades of it on 2.1.1:

| version of the flow | 2.x saves it | starts after the upstream flow |
|---|---|---|
| original, on 1.3.52 | | yes |
| the author's own upgrade | yes | yes, `verdict: same` |
| output of `kestra-migrate` 2.6.14 | yes | **never** |

`kestra-migrate` exited with 0, printed no warning, and its `--check` called the result v2-compatible. The whole difference is one name in the trigger condition: the tool kept `trigger.outputs.emit_downstream_trigger`, and on 2.x it has to be `execution.outputs.emit_downstream_trigger`, as the migration guide says. Nothing fails and nothing is logged. The downstream flow just stops running.

```
original                                          migrated
! POST /e?m=run_dbt_tests&x=<execution> dbt test  -
! ended SUCCESS                                   did not start
The migrated flow never started after --fires.

verdict: different
```

That is one flow, so it shows the problem exists, not how often it happens. The files, the predictions written before the run and the CI records are in [spec 10](docs/specs/10-real-upgrade.md).

## Why this exists

You move a flow from Kestra 1.3 to 2.x. It saves, it runs, it ends `SUCCESS`. Then somebody notices that the Slack message has the wrong text, or that the nightly job has not started for a week.

A green run tells you that nothing crashed. It does not tell you that the flow still does its job. `kmgym check` runs both versions of your flow on real Kestra servers, writes down every call they make, and shows you where they differ.

## Features

- **Real servers.** Your flow runs on Kestra itself, not on a simulation of it.
- **Safe for flows that touch real services.** With `--record`, tasks such as a Slack message or a database query are written down, not run.
- **Triggers too.** Inputs, flows that start after another flow, and schedules replayed over past dates.
- **Made for CI.** Exit code 0 for `same`, 1 for `different`, 2 for `no verdict`, so a failed check can block a merge.
- **It does not guess.** If two runs cannot be compared, it tells you why.

## Quick start

You need Python 3.10 or newer, [pipx](https://pipx.pypa.io) and Docker. So far it is tested on Linux only.

```
pipx install git+https://github.com/Blacksujit/kestra-migration-gym@v0.1.0
kmgym check --record original.yaml migrated.yaml
```

The first run downloads two Kestra images. After that, a simple flow takes about 30 seconds. Your files are never changed, and `{{ secret('X') }}` is sent as the name `X`, not as a value.

Here is the output for [a flow that posts to Slack](tests/flows/record/alert_v1.yaml) and [a migration of it](tests/flows/record/alert_v2_unbracketed.yaml) that forgot one pair of brackets:

```
original                                           migrated
  POST /tell_team payload={                        POST /tell_team payload={
!   "text": "Orders are late: PAYMENTS"              "text": "Orders are late: payments"
  POST /refresh password=<secret DB_PASSWORD> ...  POST /refresh password=<secret DB_PASSWORD> ...
  POST /refresh password=<secret DB_PASSWORD> ...  POST /refresh password=<secret DB_PASSWORD> ...
  ended SUCCESS                                    ended SUCCESS

verdict: different
```

The [guide](docs/guide.md) covers inputs, triggers, schedules and all options. No Docker at hand? [Notebook 01](notebooks/01_the_problem.ipynb) replays a stored run.

## For testing teams

Give `kmgym check` the old and the new version of each flow, and it works like any other test in your pipeline: it runs both on real Kestra servers, compares what they do, and passes or fails. A short script checks a whole folder of flows in GitHub Actions and keeps the records of every run as an artifact. The script and the workflow are in [Use it in CI](docs/guide.md#use-it-in-ci).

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

The parts of the command and the research harness are described in [the architecture](docs/architecture.md). How it was built, and six ways the test harness nearly gave a wrong answer, is in [this blog post](https://blackshadow.hashnode.dev/testing-a-workflow-migration-on-real-servers).

## Notebooks

If you want to see the work behind this, start here. Every notebook has its code and output saved, so you can read it on GitHub. To run one, you only need Python.

| notebook | question | answer |
|---|---|---|
| [00 How it works](notebooks/00_how_it_works.ipynb) | How does a flow get a verdict? | One flow, from the original file to the verdict |
| [01 The problem](notebooks/01_the_problem.ipynb) | Can a migrated flow end `SUCCESS` and still be wrong? | Yes: a loop runs its steps at the same time, not in order |
| [02 The grader](notebooks/02_the_grader.ipynb) | Which checks find a broken migration? | "2.x saves it" finds 0 of 4, the end state 1, the calls and their order all 4 |
| [03 The official tool](notebooks/03_the_official_tool.ipynb) | Does the output of `kestra-migrate` behave the same? | 53 of 80 test flows do |
| [04 Before you upgrade](notebooks/04_before_you_upgrade.ipynb) | What should I look for in my own flows? | Nine things, with code that scans a folder |
| [05 Coding agents](notebooks/05_coding_agents.ipynb) | Can a coding agent do the migration? | It depends on the text you give it: with Kestra's guide 189 of 198 answers behave the same, with its skill for agents 119 |

## What we found

- **The official tool.** We ran the output of `kestra-migrate` 2.6.14 on 80 of the tool's own test flows. 53 behaved like the original, and 20 of the other 27 never start.
- **Coding agents.** Two Claude models migrated 33 flows that start on a trigger, three times each. With Kestra's migration guide, 189 of 198 answers behaved like the original. With Kestra's skill for coding agents it was 119 of 198, mostly because of a few wrong lines in the skill ([#84](https://github.com/kestra-io/agent-skills/issues/84)).
- **Which checks matter.** We graded 4 broken migrations. "2.x saves it" catches none of them, adding the end state catches 1, and adding the calls and their order catches all 4.

These flows are not a random sample, so none of this is a failure rate for real migrations. Tables, causes and runs are in [the results](docs/results.md). Every number has a row in [`paper/CLAIMS.md`](paper/CLAIMS.md) with its CI run and sample size.

## Limitations

- One version jump: Kestra 1.3.52 to 2.1.1. Other images can be given with `--old-image` and `--new-image`, but we have not tested them.
- Recorded tasks are not run. You see what they were given, not what the service would have done with it.
- `--record` refuses a flow in which another task reads the output of a recorded task. It says so and gives no verdict.
- Only Flow and Schedule triggers, and one trigger per flow.
- `same` covers the inputs and dates you ran, not all of them.

## Contributing

The most useful thing you can send is a real case. If a migration changed your flow and nobody told you, [open an issue](https://github.com/Blacksujit/kestra-migration-gym/issues/new/choose) with the two flows. Code is welcome too: [CONTRIBUTING.md](CONTRIBUTING.md) shows how to run the tests and add a case.

## License

[Apache-2.0](LICENSE). To cite this project, use [CITATION.cff](CITATION.cff).

The flows in `corpus/` are adapted from [kestra-io/kestra2-flow-migration](https://github.com/kestra-io/kestra2-flow-migration), see [NOTICE](NOTICE). This is an independent project, not affiliated with Kestra.
