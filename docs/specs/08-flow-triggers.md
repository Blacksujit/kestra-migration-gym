# Spec 08: flows with a Flow trigger in `kmgym check`

Status: approved (2026-12-25). The three questions about the servers are answered by runs 51831003296 and 51833777288. The command is built (`check.py`), and its four CI cases gave the expected exit codes in run 51843132497.

## Question

Can someone check that a migrated flow still starts when another flow ends, and only then?

## Why

`kmgym check` refuses every flow with `triggers`. That is where most differences were: of the maintainers' test flows, 20 of 36 with a Flow trigger never started after the migration, against 1 of 17 different among flows started by hand (paper, section 5). Many of them are failure alerts. An alert that never starts looks the same as a week without failures.

Flow triggers come first. Schedules need a backfill over a window that depends on the cron, and one test flow took about 20 minutes on 1.3.52. Webhooks had one test flow and no difference. Each gets its own spec.

## The command

```
kmgym check original.yaml migrated.yaml --fires failed.yaml --silent other.yaml
```

- `--fires FILE`: a small flow that should start yours when it ends, for example one that fails in the right namespace.
- `--silent FILE`: a small flow that should not, for example one that fails in another namespace.
- The user writes both. The same two files run on both versions.
- `--fires` is required for a flow with a trigger. Without `--silent` the check still runs, and the output says: "not tested: whether the flow starts when it should not".

## One run

1. Before the flow is saved: a control flow with a Flow trigger must start on this server. Otherwise "it did not start" proves nothing.
2. Save the flow and the two files, wait 10 s so that the trigger is registered.
3. Run `--silent` to its end, wait 10 s. If the trigger of either flow has a window shorter than 150 s, wait the length of the window plus 70 s instead, on both versions, and say so in the output (reason below). Without `--silent` the same wait comes between two runs of `--fires`.
4. Run `--fires` to its end, wait up to 60 s for the flow to start and end, then 5 s for a second start.
5. Repeat 3 and 4 (`--repeats`, default 2).

The waits are the ones of the Flow trigger tests (spec 04, amendments 6 to 9). Each start is assigned to `--fires` or `--silent` by the execution id in its trigger data, not by time.

An alert often contains the id of the failed execution, which is new on every run. The ids of the executions in this run, and timestamps, are replaced by `<upstream>`, `<execution>` and `<time>` before comparing, and the output says so.

## Verdicts

| what happens | verdict |
|---|---|
| the original does not start after `--fires` | `no verdict`: the file does not match the trigger |
| the original starts after `--silent` | `no verdict`: the file is not a silent one |
| the migrated flow never starts after `--fires` | `different` |
| the migrated flow starts after `--silent` | `different` |
| the migrated flow starts in some runs and not in others | `no verdict`, with the advice to use more `--repeats` |
| it starts a different number of times, or its calls or end state differ | `different` |
| one of the two files is refused by a version, or does not end | `no verdict` |
| the control flow does not start, or a start cannot be assigned | `no verdict` |

The fifth row is there because one test flow missed one of two repeats on 2.1.1 and then started in 12 of 12 extra runs. We do not know why (paper, section 5.4), so one miss is not enough to blame a migration.

## Not in this version

- Schedules, webhooks and other triggers, and flows with more than one trigger: refused with a clear message. In our corpus 1 of 36 flows has more than one.
- Triggers that wait for two flows. 2 of 36 need that. They would come out as "the original does not start", so the message mentions it.
- `--input` for a flow with a trigger: refused, because the trigger supplies the inputs.
- `--fires` and `--silent` files that have inputs or triggers, or that call the recorder. The rules for allowed tasks apply to them too. The two files can have the same namespace and id if they differ (spec 10).
- Writing the two files for the user.

## Confirmed on real servers

Runs 51831003296 and 51833777288, Kestra 1.3.52 and 2.1.1, three rounds per case and run (`src/kmgym/triggers.py`, records in `results/2026-12-26_run<id>/triggers`). Both runs gave the same answers. A round runs the silent flow, waits 10 s, then runs the flow that should start ours.

1. A Flow trigger with only `states: [SUCCESS]` is the same text for both versions, and both start it once per round. This is the control flow. It listens to every flow on the server, so it is deleted before the user's flow is saved.
2. With a window of one day (the default) or one hour, both versions start the flow once in every round and never after the silent flow.
3. A flow whose trigger matches its own namespace starts once per round and never starts itself.

One answer differs between the versions: a window of 5 s. Starts after the flow that should start ours, with the same trigger in every row:

| before that flow | 1.3.52 | 2.1.1 |
|---|---|---|
| the silent flow, 10 s earlier | 6 of 6 | 0 of 6 |
| the silent flow, 75 s earlier | 3 of 3 | 3 of 3 |
| no silent flow | 3 of 3 | 3 of 3 |

The first row is from both runs, the other two are from the second run, with the prediction written before it. So on 2.1.1 the silent flow does prevent the start, and only for a limited time. This fits what we read in the source: any ended execution opens a window, and on 2.1.1 a window that has ended is ignored until a loop deletes it, every 60 s, while 1.3.52 replaces it at once. The runs do not show the loop itself.

The default window of one day has the same gap just after midnight (run 51836764749, `src/kmgym/midnight.py`, three new servers per version, 1.3.53 and 2.1.2). Five flows without a `window` each started once before midnight, then an unrelated flow ran. After midnight their flows ran at different times:

| seconds after midnight | 3 | 15 | 30 | 45 | 75 |
|---|---|---|---|---|---|
| 1.3.53, starts in 3 servers | 3 | 3 | 3 | 3 | 3 |
| 2.1.2, starts in 3 servers | 0 | 0 | 1 | 1 | 3 |

On 2.1.2 no start was missed after the first one that worked, which fits a loop that runs every 60 s. A check that runs over midnight of the server can therefore be wrong on 2.x.

For `kmgym check` this means that `--silent` itself can prevent the start after `--fires` on 2.x when the window is short. That is why step 3 waits longer then: until the window has ended, up to 60 s until the loop runs, and 10 s to spare. For the 5 s window that was tested this is 75 s. The first decision (2026-12-26) was 75 s for every window shorter than 75 s. That is too short for a window of 60 s, which can end 60 s after `--silent` and then stay for another 60 s, so the wait now depends on the window. With a window of 150 s or more, two repeats cannot both fall into the gap, and one miss is `no verdict`. Only the 5 s window was run on real servers; the rest follows from the source. The check gets slower for these flows, but it does not blame the migration for something `--silent` caused.

## Code

In `check.py`, because the steps share its errors, recorder and start and wait functions, using `_downstream` and `_upstream_of` from `probe.py`. `compare.py` already grades a `negative` part in a record, so its rules should not change. Records and results of earlier runs stay as they are.

## Tests

- **Without Docker**: each row of the table; a late start after `--silent`; the longer wait for a short window, and only then; two starts for one run; the id replacement; a search error is never read as "did not start"; every refusal happens before Docker is used; flows without triggers behave as today.
- **Real servers, in CI**, with `corpus/k2/slack_failure_alert`:

| migrated flow | files | expected exit code |
|---|---|---|
| output of the open fix #15 | right | 0 |
| output of `kestra-migrate` 2.6.14 (never starts) | right | 1 |
| a version without the namespace filter (starts too often) | right | 1 |
| output of the open fix #15 | swapped | 2 |

Run 51843132497, with 1.3.52 and 2.1.1, gave these four exit codes. Without the download of the images, the third took 2 min 25 s and the second 4 min 22 s, because the check waits 60 s in each run for a start that never comes. No case has a short window, so the longer wait of step 3 is tested with fakes only.

- **Old behaviour**: the 11 commands in `check.yml` keep their exit codes. They did in the same run.

## Done when

The CI flows give the expected exit codes, the run time per flow is measured and written in the README, and the README text is shown to the user before merging.
