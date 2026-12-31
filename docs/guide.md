# Guide to `kmgym check`

```
kmgym check --record original.yaml migrated.yaml
```

- [Tasks that touch a real service](#tasks-that-touch-a-real-service)
- [Inputs](#inputs)
- [Flows that start after another flow](#flows-that-start-after-another-flow)
- [Flows on a schedule](#flows-on-a-schedule)
- [Verdicts and exit codes](#verdicts-and-exit-codes)
- [Keep the records](#keep-the-records)
- [Use it in CI](#use-it-in-ci)
- [Without Docker](#without-docker)

How the command works inside is in [the architecture](architecture.md).

## Tasks that touch a real service

Without `--record`, a flow with such a task is refused. You have two ways to go on.

**Let kmgym record them.** With `--record`, each of these tasks becomes a call to a local recorder, with one line for each property. Your files are not changed. Expressions are still worked out by Kestra, so the recorder sees what the service would have been given. The output ends with what this does not cover:

```
Recorded, not run: tell_team, never, refresh. Their properties were compared, the tasks themselves were not tested.
Not tested: never was never called by the original.
```

- `{{ secret('X') }}`, `{{ kv('X') }}`, `{{ envs.x }}` and `{{ globals.x }}` are sent as `<secret X>` and so on. A changed name still shows. Combined with a filter, such as `{{ secret('X') | upper }}`, they are refused.
- A password written directly in the flow is an ordinary value. It shows up in the output.
- If a property has a new name on 2.x, the verdict is `different`, with a line that names it. kmgym cannot know if both names mean the same.
- If another task reads the output of a recorded task, the flow is refused, because the recorder has no such output.

[Spec 14](specs/14-record.md) has all the rules.

**Or write the calls yourself.** In both files, replace the task with an HTTP request to `http://localhost:9000/`, with whatever you want to compare in the URL or body.

`--allow-task TYPE` runs a task type for real, several times. Use it only for tasks that are safe to repeat.

## Inputs

Give values with `--input customer=acme`, once per input. Both versions get the same values, and the other inputs keep their defaults. Do not use a real secret, because the value can show up in the output. Inputs of type `FILE` and `SECRET` are not supported yet.

## Flows that start after another flow

For a flow with a Flow trigger, write one small flow that should start yours and one that should not:

```
kmgym check original.yaml migrated.yaml --fires upstream.yaml --silent other.yaml
```

This is the output for [a flow from a real upgrade](../corpus/real/dbt_test_after_run), migrated by `kestra-migrate` 2.6.14, with its dbt task replaced by a call:

```
original                                          migrated
! POST /e?m=run_dbt_tests&x=<execution> dbt test  -
! ended SUCCESS                                   did not start
The migrated flow never started after --fires.

verdict: different
```

This takes about two and a half minutes, or four and a half if the migrated flow never starts. A trigger with a window under 150 seconds takes longer.

`--silent` is optional. Without it, nothing tests that your flow stays off when it should. If the trigger looks at an output or a label of the other flow, both small flows can have the same id and namespace and differ only in that value.

A trigger that waits for two flows is not supported yet.

## Flows on a schedule

For a flow with a Schedule trigger, choose a period in the past. Both versions replay the dates in it:

```
kmgym check original.yaml migrated.yaml --from 2025-12-01 --to 2026-02-01
```

This is the output for a flow that should skip weekends and public holidays, migrated by `kestra-migrate` 2.6.14:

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

The period decides what is tested, so choose one with dates on which the flow should not run, such as a holiday. It can hold up to 200 dates of the cron. `--from` is included, `--to` is not, and both are in UTC.

In our CI this took 9 to 12 minutes for 43 to 63 dates, with the download of both images.

## Verdicts and exit codes

| verdict | exit code | meaning |
|---|---|---|
| `same` | 0 | same calls, same order, same end state, in every run |
| `different` | 1 | something changed, the new version refuses the flow, or the flow never starts there |
| `no verdict` | 2 | nothing can be said, and the message says why |

The usual reasons for `no verdict`:

- The original does something different on each run. Look for times, random values and parallel tasks.
- The original does not work on 1.3.52, or needs an input.
- The flow uses something that is not supported yet.
- A run took longer than `--timeout`, which is 90 seconds unless you change it.

## Keep the records

`--out DIR` keeps the calls, the end states and the server logs of both versions in a new folder. With `--record` it also keeps the two flows as they were sent.

`kmgym check --help` lists every option.

## Use it in CI

`kmgym check` is a test harness: it gives a verdict and an exit code, so a testing team can run it on every change to their flows and block a merge that changes what a flow does. Keep the old and the new version of each flow side by side, with the same file name:

```
flows/1.x/orders.yaml   flows/2.x/orders.yaml
flows/1.x/alerts.yaml   flows/2.x/alerts.yaml
```

This script, `check-migrations.sh`, checks every pair and fails if any of them is `different` or gets `no verdict`:

```bash
#!/usr/bin/env bash
# Compare every flow in flows/1.x with the file of the same name in flows/2.x.
set -u
failed=0
for old in flows/1.x/*.yaml; do
  name=$(basename "$old" .yaml)
  rc=0
  kmgym check --record --out "kmgym-records/$name" "$old" "flows/2.x/$name.yaml" || rc=$?
  case $rc in
    0) echo "$name: same" ;;
    1) echo "$name: different"; failed=1 ;;
    *) echo "$name: no verdict"; failed=1 ;;
  esac
done
exit $failed
```

In GitHub Actions, the Ubuntu runners already have Docker and pipx:

```yaml
name: migration-check
on: [pull_request]
jobs:
  kmgym:
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - uses: actions/checkout@v4
      - run: pipx install git+https://github.com/Blacksujit/kestra-migration-gym@v0.1.0
      - run: bash check-migrations.sh
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: kmgym-records
          path: kmgym-records
```

- `--record` keeps the check safe on a shared runner: tasks that would call Slack, a database or another real service are compared by what they are given, and never run.
- `--out` keeps the calls and the server logs of every pair, so a reviewer can see what changed without running anything.
- Each pair starts two fresh servers. With the images downloaded, two simple pairs took under 2 minutes on one machine. Plan the timeout for the number of flows you check.
- To treat `no verdict` as a warning, not a failure, drop `failed=1` from the last case.

## Without Docker

Compare the stored records of a CI run, from a clone of this repo:

```
pip install -e .
python -m kmgym.compare results/2026-12-21_run50784414100/v1.json results/2026-12-21_run50784414100/v2.json
```

Or open one of the [notebooks](../notebooks/README.md).
