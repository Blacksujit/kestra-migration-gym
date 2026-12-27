# Spec 09: flows with a Schedule trigger in `kmgym check`

Status: approved (2026-12-27). The command is built (`check.py`), and its five CI cases gave the expected exit codes in run 52127566313, see [The command on real servers](#the-command-on-real-servers). Before that, `src/kmgym/schedules.py` ran the open questions on real servers twice (2026-12-27), see [Answers](#answers). Two things changed because of them: which date a call belongs to, and each repeat now gets its own server, which is what question 1 said to do if the same id does not work. The first of these changed once more before the build: calls are matched by execution id (approved on 2026-12-27), see [Calls are matched by id](#calls-are-matched-by-id).

## Question

Can someone check that a migrated flow still runs on the same dates, and does the same thing on each of them?

## Why

Before this spec, `kmgym check` refused every flow with a Schedule trigger. In our test of `kestra-migrate`, 3 of 26 scheduled flows ran on extra dates after the migration, with no warning ([#75](https://github.com/kestra-io/kestra2-flow-migration/issues/75), [#76](https://github.com/kestra-io/kestra2-flow-migration/issues/76)). Three more ran on the right dates and sent different text. An extra run on a holiday is easy to miss: the flow is green, only the day is wrong.

The K3 test (spec 04, amendment 11) already replays past dates on both versions. This spec brings that into the command, for a flow we have not seen before.

## The command

```
kmgym check original.yaml migrated.yaml --from 2025-12-01 --to 2026-02-01
```

- `--from` and `--to` are dates, or times such as `2025-12-31T20:00Z`. Both are UTC and in the past. `--from` is included, `--to` is not.
- Both are required for a flow with a Schedule trigger, and refused for any other flow. The user has to choose them, because the dates decide what is tested: a flow that skips holidays needs a window with a holiday in it. The error message suggests the two months above for a schedule that runs once a day or less. They contain weekends, two month ends and public holidays.
- At most 200 dates of the cron, before conditions. More is `no verdict`, with the advice to choose a shorter window.

## One run

Each run has its own server, because deleting a flow can shut down 1.3.52 (answer 1). The user's flow comes last and is not deleted: the server is removed instead.

1. A control flow, daily and without conditions, is replayed over three fixed days. It must start on exactly those three dates. Otherwise "it did not start" proves nothing.
2. On the old version only, if the original has conditions: a flow with the same cron and time zone, without the conditions, is replayed over the window. It gives the number of dates before conditions. It stops at 201.
3. Save the user's flow, wait until its trigger is registered, and replay the window.
4. The replay is over when the server says so and no new date came for 20 s. The limit is 1500 s, as in K3. `--timeout` stays the limit for one execution.
5. Repeat on a new server (`--repeats`, default 2). Step 2 is only done in the first run.

The replay is Kestra's own backfill: `PUT /triggers` on 1.3, `PUT /triggers/backfill/create` on 2.x. It is requested from one second before `--from` to one second before `--to`. The two versions store the start of a backfill differently (`currentDate` is the start on 1.3.52, and one nanosecond earlier on 2.1.1), so a date exactly on the edge might be treated differently for a reason that has nothing to do with the migration.

## What is compared

For each date: the date, the end state, and the calls in their order. The date comes from the trigger data of the execution, in UTC and to the second.

- **Which calls belong to which date.** A trigger is locked until its execution has ended, on both versions, unless it sets `allowConcurrent: true` (source: `AbstractScheduler` at v1.3.52, `TriggerScheduler` at v2.1.1). So the executions do not overlap. A call of an `http.Request` task carries the id of its execution and belongs to that one. This includes the calls of `afterExecution`, which arrive after the end of their execution. A call without an id, which only a task type given with `--allow-task` can send, belongs to the execution that started last before it. If two executions overlap, a call has an id that the server does not know, or a call without an id arrives before the first execution, the result is `no verdict`. Calls of `afterExecution` that come more than 20 s after the last date are missed, and the output says so for flows with this section.
- **Times are compared.** For Flow triggers every timestamp in a call is replaced by `<time>`. Here that would hide a wrong `trigger.date`, so only execution ids are replaced. A flow that sends the current time gives a different result on each run, and that is `no verdict` already.
- **Dates after `--to` on 2.x.** A backfill with a `when` runs on from its end to today ([kestra#22366](https://github.com/kestra-io/kestra/issues/22366), open on 2026-12-27). These dates are left out, and the output says so. Without a `when` the bug does not occur, so there they count as a difference. The server is removed as soon as the window is done.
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
- `allowConcurrent` with any value but `false`: refused, with the advice to remove it in both files.
- A flow or trigger with `disabled`, and a trigger without a text `id` or `cron`: refused. Added during the build.
- `--input`: refused, because the trigger supplies the inputs. `--fires` and `--silent`: refused, they are for Flow triggers.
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

## Answers

The first run is CI run 52093608723 on 1.3.52 and 2.1.1, 26 replays on each. Raw records: `results/2026-12-27_run52093608723`, recounted by `tests/test_schedules.py`. All 26 gave an answer on 2.1.1, and 19 of 26 on 1.3.52. The second is CI run 52096461363, the same 52 replays with a longer wait before each one: `results/2026-12-27_run52096461363`. 26 of 26 gave an answer on 2.1.1, and 24 of 26 on 1.3.52. Every answer of both runs was as predicted. Numbers below are from the first run unless they say otherwise.

1. **The same id again: yes on 2.1.1. Not reliably on 1.3.52, so each repeat gets a new server.** The trigger of a deleted flow stays on the server for a while. In 11 of the 26 replays on 1.3.52 it was still there when the flow was saved again, and 7 of those 11 gave no answer: six backfills never started, one was refused because the table was locked. All 15 replays without an old trigger worked. On 2.1.1 the old trigger was there 6 times and did no harm.
   The likely cause, from reading the source and not traced on a server: the scheduler removes the trigger in a listener, some time after the request to delete the flow has returned. We took the old trigger for the new one and requested the backfill too early. This is a fault of our test, not of a migration. The probe now waits until the old trigger has been gone for 5 s.
   In the second run this wait worked in all 10 replays on 1.3.52 where the old trigger went away. In another one it never did: 60 s after `schedule_date_range` was deleted, the server gave up waiting for a lock on the row of that trigger, treated this as a fatal error and shut down (`kestra-v1-rare-shutdown.log`). What held the lock was not traced. It is a frequent cron with a rare condition, the slow case of question 4. K3 saw the same kind of shutdown once (spec 04, amendment 11). No wait on our side can prevent it, so the command does not delete the user's flow. The same shutdown came back in run 52132034038, so the probe now also uses a new server for each repeat of this flow.
2. **No overlap: yes.** 0 overlaps in 45 replays with an answer. Without `afterExecution`, every call arrived inside its own execution, but the smallest distance to an edge was only about 4 ms.
3. **Shifted edges: yes on both.** Without the shift, 2.1.1 also runs the date on `--to`. The second run shows the same for 1.3.52, where both replays had no answer in the first one. So the shift is needed on both versions.
4. **Time.** About 1 s per date, plus 20 s of waiting at the end: 43 dates took 65 s on 1.3.52, 62 dates 85 to 89 s on 2.1.1, 96 dates about 2 minutes on both. The slow case is a frequent cron with a rare condition: `schedule_date_range` took 355 s and 374 s on 1.3.52 (once in each run) and 71 to 80 s on 2.1.1 (both runs).
5. **`afterExecution`: the trigger stays locked.** The calls of `afterExecution` arrived about 2 s after the end of their execution, and the next date started only after them. Measured three times on 1.3.52 and four times on 2.1.1 in both runs together, with 6 dates each.
6. **Stopping at 201 dates: the server survives.** Four times on each version in both runs together, and the control flow still gave its three dates afterwards. One of the four on 1.3.52 has no answer in the second run: an execution ended in the second in which the flow was deleted, and the search did not return it. The command stops there with `no verdict` and does not read the executions, so this cannot happen to it.

**Changed after this run, approved on 2026-12-27.** The first version of this spec said that a call belongs to the execution that was running, and that a call between two executions is `no verdict`. That would refuse every flow whose `afterExecution` sends something. Now a call belongs to the execution that started last before it. This was right for all 3,966 calls of both runs.

### Calls are matched by id

Approved on 2026-12-27, before the command was built. The time rule compares two clocks: that of the recorder, on the user's machine, and that of the server, in the container. On Linux they are the same clock, and that is all the two runs show. Docker Desktop on Windows and macOS runs containers in a virtual machine with its own clock. In the 3,966 calls of both runs, the closest call arrived 6 ms after the start of its execution (median 29 ms). If the clock of the container is ahead by more than that, a call goes to the date before, and the command could say `different` for a correct migration. We have not seen this happen, and have not tested on Docker Desktop.

So the command puts `{{ execution.id }}` into the recorder address of every `http.Request` `uri` that it sends to the server, and the recorder takes it out again. The user's files, the output and the records do not show it. The command already requires these addresses to start with the literal `http://localhost:9000`, so the id never ends up inside another expression. Both versions fill in the id at this place: the control flow sends it too, and the command gives `no verdict` if it is missing.

Calls without an id keep the time rule, and with it the limit above. The output says so when there are any.

### The command on real servers

CI run 52127566313 on commit 091c1ca, 1.3.52 and 2.1.1, two servers per version. The records are in `results/2026-12-27_run52127566313`, and `tests/test_check_schedules.py` computes the verdicts from them again. `too-many` stops before there is a record. The times are for the whole command, with the download of the images.

| case | exit code | output | time |
|---|---|---|---|
| good | 0 | 62 dates before conditions, 43 original, 43 migrated | 8 min 58 s |
| extra-days | 1 | 62 before conditions, 43 original, 62 migrated | 9 min 54 s |
| extra-hours | 1 | 168 before conditions, 56 original, 63 migrated | 12 min 3 s |
| never | 2 | the original never starts in the window | 3 min 8 s |
| too-many | 2 | more than 200 dates | 4 min 42 s |

On 2.1.1 the replay ran on after `--to` in all three cases that reached it, and 20 or 21 dates were left out. Every call had an id, so none was assigned by time.

Decided during the build:

- The id is placed by the position of each `uri` in the YAML, and only if the parsed flow is otherwise unchanged. Where that is not possible (an escaped address, or an alias that is also used elsewhere), those calls go by time and the output says so.
- With `afterExecution`, the command waits 20 s after the last date has ended, otherwise 1 s. The control flow does not wait once its three dates are there.
- A migrated flow with more than 200 dates is `no verdict`, even if the original had fewer.

Known limit: Docker Desktop is not tested.

### Short windows

Four CI cases replay one or two weekend dates, and the migrated flow runs only on workdays. In `skipped-one` and `skipped-two` the original runs every day, so the expected answer is `different`. In `never-one` and `never-two` the original also runs only on workdays, so it is `no verdict` with "never starts between".

Predictions, written before the first run and based on reading the source of 1.3.52:

- `skipped-one` and `skipped-two`: as expected. With a `when`, 2.1.1 runs on after the end, so the command sees the replay.
- `never-one` and `never-two`: may fail with "the backfill never started". On 1.3.52 a replay in which every date fails its conditions ends in the first round of the scheduler, however many dates it has. The command reads the trigger every 0.2 s and can miss that. The exit code would still be 2, only the explanation would be wrong.

The first run, 52162242343 on commit 9c8b575, showed that the first prediction was wrong:

- `skipped-one` and `skipped-two` failed on 2.1.1 with "the backfill never started", so the command gave no verdict on a migrated flow that never runs. 2.1.1 does run on: it started a workday about every second, 91 of them from 2025-12-08 on, until the command gave up after 90 s. But the trigger did not show a backfill in that time, and the command ignored dates after the end.
- `never-one` failed with the same message on 1.3.52, as predicted, and `never-two` passed.

Two changes in the code since then. A date after the end now also proves that the replay ran. And 1.3.52 answers the request with the first date that passes the conditions, so if that is after the end, the command knows that the window has no dates.

With these changes all four cases gave the expected answer in run 52164694043 on commit a22e8b6. In `never-one` the server log shows that the reply made the difference: in both repeats the trigger never showed a backfill, and the command went on without waiting for one. (The message of commit a22e8b6 says that 2.1.1 runs one date after the end. That is wrong, see above.)

## Code

In `check.py`, next to the Flow trigger code. The parts of `k3.Backfill` that request, follow and page through a replay are reused; where K3 needs its own recorder format or fixed windows, they are split off, and the K3 records must still give the same report. `compare.py` does not change: a record holds one line per date with its end state, followed by the calls of that date.

## Tests

- **Without Docker**: each row of the table; a date on each edge; dates after the end with and without a `when`; a live date; 200 and 201 dates; an overlap; a call of `afterExecution` between two executions; a call without an id before the first execution; a clock of the container that is seconds ahead or behind changes nothing for calls with an id; a call with an unknown id; the id does not show up in the output or the records; a wrong `trigger.date` in a call is found; `--to` before `--from`, in the future, or not a date; every refusal happens before Docker is used; flows without a Schedule behave as today.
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
