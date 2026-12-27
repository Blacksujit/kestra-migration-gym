# Spec 09: flows with a Schedule trigger in `kmgym check`

Status: approved (2026-12-27). The command is not built. The open questions below are answered on real servers first, by `src/kmgym/schedules.py`. It has not run yet.

## Question

Can someone check that a migrated flow still runs on the same dates, and does the same thing on each of them?

## Why

`kmgym check` refuses every flow with a Schedule trigger. In our test of `kestra-migrate`, 3 of 26 scheduled flows ran on extra dates after the migration, with no warning ([#75](https://github.com/kestra-io/kestra2-flow-migration/issues/75), [#76](https://github.com/kestra-io/kestra2-flow-migration/issues/76)). Three more ran on the right dates and sent different text. An extra run on a holiday is easy to miss: the flow is green, only the day is wrong.

The K3 test (spec 04, amendment 11) already replays past dates on both versions. This spec brings that into the command, for a flow we have not seen before.

## The command

```
kmgym check original.yaml migrated.yaml --from 2025-12-01 --to 2026-02-01
```

- `--from` and `--to` are dates, or times such as `2025-12-31T20:00Z`. Both are UTC and in the past. `--from` is included, `--to` is not.
- Both are required for a flow with a Schedule trigger, and refused for any other flow. The user has to choose them, because the dates decide what is tested: a flow that skips holidays needs a window with a holiday in it. The error message suggests the two months above for a schedule that runs once a day or less. They contain weekends, two month ends and public holidays.
- At most 200 dates of the cron, before conditions. More is `no verdict`, with the advice to choose a shorter window.

## One run

1. A control flow, daily and without conditions, is replayed over three fixed days. It must start on exactly those three dates. Otherwise "it did not start" proves nothing.
2. On the old version only, if the original has conditions: a flow with the same cron and time zone, without the conditions, is replayed over the window. It gives the number of dates before conditions. It stops at 201.
3. Save the user's flow, wait until its trigger is registered, and replay the window.
4. The replay is over when the server says so and no new date came for 20 s. The limit is 1500 s, as in K3. `--timeout` stays the limit for one execution.
5. Repeat 3 and 4 (`--repeats`, default 2).

The replay is Kestra's own backfill: `PUT /triggers` on 1.3, `PUT /triggers/backfill/create` on 2.x. It is requested from one second before `--from` to one second before `--to`. The two versions store the start of a backfill differently (`currentDate` is the start on 1.3.52, and one nanosecond earlier on 2.1.1), so a date exactly on the edge might be treated differently for a reason that has nothing to do with the migration.

## What is compared

For each date: the date, the end state, and the calls in their order. The date comes from the trigger data of the execution, in UTC and to the second.

- **Which calls belong to which date.** A trigger is locked until its execution has ended, on both versions, unless it sets `allowConcurrent: true` (source: `AbstractScheduler` at v1.3.52, `TriggerScheduler` at v2.1.1). So the executions do not overlap, and a call belongs to the one that was running. If two do overlap, or a call falls between two, the result is `no verdict`.
- **Times are compared.** For Flow triggers every timestamp in a call is replaced by `<time>`. Here that would hide a wrong `trigger.date`, so only execution ids are replaced. A flow that sends the current time gives a different result on each run, and that is `no verdict` already.
- **Dates after `--to` on 2.x.** A backfill with a `when` runs on from its end to today ([kestra#22366](https://github.com/kestra-io/kestra/issues/22366), open on 2026-12-27). These dates are left out, and the output says so. Without a `when` the bug does not occur, so there they count as a difference. The flow is deleted as soon as the window is done.
- **Live dates.** An hourly flow can also start by itself while the check runs. Dates from the moment of saving are left out on both versions.

## Verdicts

| what happens | verdict |
|---|---|
| the original never starts in the window | `no verdict`: choose a window that contains a date on which it should run |
| the migrated flow starts on other dates in every run | `different`, with the extra and the missing dates |
| same dates, but other calls, another order or another end state | `different`, with the first date that differs |
| a date is there in one run of the migrated flow and missing in another, and nothing else differs | `no verdict`, with the advice to use more `--repeats` |
| same dates, calls and end states | `same` |
| 2.x refuses the migrated flow | `different`, as today |
| the control flow does not start on its three dates, or a limit is reached | `no verdict` |

For `different` dates the output shows the weekday, because that is usually the explanation (made-up layout, dates from K3):

```
dates before conditions: 62
original: 43 dates     migrated: 62 dates
! Sat 2025-12-06 11:00 UTC   only migrated
! Sun 2025-12-07 11:00 UTC   only migrated
  ... 17 more

verdict: different
```

If the original has conditions and ran on every date before conditions, they never said no in this window. The verdict stays, and the output says: "not tested: whether the conditions keep the flow from running". Choosing another window is then up to the user.

## Not in this version

- More than one trigger, or a Schedule next to another trigger: refused, as today.
- Only one of the two files has a Schedule trigger: refused before Docker is used, because there is nothing to replay on one side.
- `allowConcurrent: true`: refused, with the advice to remove it in both files.
- `--input`: refused, because the trigger supplies the inputs.
- Time zones of the server. Without `timezone`, 2.1.1 reads the cron in the time zone of the server and 1.3.52 in UTC (source reading, spec 04). The containers run in UTC, so this difference is not found. The output says so when the trigger has no `timezone`.
- What happens after downtime (`recoverMissedSchedules`) and `lateMaximumDelay`. A replay tests which dates match, not how late they start.
- Choosing the window for the user.

## Open questions, to answer on real servers first

1. Can the same flow be deleted, saved again with the same id and replayed again, on both versions? K3 used a new id for each repeat. Here the id must stay, because the flow can send it. If not, each repeat gets a new server.
2. Do the executions of a replay really not overlap, and does every call fall inside its execution? The clocks of the container and the recorder are the same on Linux.
3. Are the shifted edges right: a date on `--from` is there and one on `--to` is not, on both versions?
4. How long does one flow take alone? K3 ran 8 flows on each server. On 1.3.52 a frequent cron with a rare condition was slow: about 160 s before the first date.

Predictions: 1 yes, 2 yes, 3 yes on both. No prediction for 4.

Two more questions came up while the probe was written, before its first run. There is no prediction for them:

5. `afterExecution` tasks run when the execution already has its end state. Is the trigger still locked then? If not, their calls can fall into the next date, and "a call belongs to the one that was running" is wrong for flows that have this section.
6. Step 2 of a run stops at 201 dates and deletes a flow while its replay runs. Does the server survive that? 1.3.52 once shut down when a flow was deleted while other replays ran (spec 04, amendment 11).

## Code

In `check.py`, next to the Flow trigger code. The parts of `k3.Backfill` that request, follow and page through a replay are reused; where K3 needs its own recorder format or fixed windows, they are split off, and the K3 records must still give the same report. `compare.py` does not change: a record holds one line per date with its end state, followed by the calls of that date.

## Tests

- **Without Docker**: each row of the table; a date on each edge; dates after the end with and without a `when`; a live date; 200 and 201 dates; an overlap; a call between two executions; a wrong `trigger.date` in a call is found; `--to` before `--from`, in the future, or not a date; every refusal happens before Docker is used; flows without a Schedule behave as today.
- **Real servers, in CI**, with flows from `corpus/k3`. The expected dates are those of run 51326006321:

| original | migrated | window | expected |
|---|---|---|---|
| `schedule_workdays_not` | `v2_good_not` | 2025-12-01 to 2026-02-01 | 0, 43 dates each |
| `schedule_workdays_not` | output of `kestra-migrate` 2.6.14 | the same | 1, 19 extra dates |
| `schedule_condition_timebetween` | output of `kestra-migrate` 2.6.14 | 2025-12-29T00:30Z to 2026-01-05T00:30Z | 1, 7 extra dates |
| `schedule_condition_datetimebetween` | output of `kestra-migrate` 2.6.14 | 2025-12-29 to 2026-01-05 | 2, never starts |
| `control_every_5_minutes` | `v2_good` | 2025-12-01 to 2026-02-01 | 2, too many dates |

- **Old behaviour**: the commands already in `check.yml` keep their exit codes.

## Done when

The open questions are answered by a run, the CI flows give the expected exit codes, the time per flow is measured and written in the README, and the README text is shown to the user before merging.
