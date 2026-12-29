# Spec 11: coding agents migrate the corpus flows
Status: done (2026-12-29). Approved before any agent call. The main prediction held for both models, see [Result](#result).

## Question
Kestra publishes two texts on the same change, the trigger redesign. Does a coding agent's migration behave like the original, and does that depend on which text it was given?

Why this is worth asking: the two texts contradict each other.
| | official guide (page read 2026-12-29) | skill for agents (agent-skills 1366d3cda2, 2026-12-17) |
|---|---|---|
| namespace prefix in a Flow trigger | `flow.namespace`; says bare `namespace`, `flowId`, `state`, `hasRetryAttempt` "do not exist" | `{{ namespace \| startsWith('...') }}` |
| output of the upstream flow | `execution.outputs.<key>`; says `outputs` holds task outputs | `outputs.<key>` |
| `TimeBetween` 08:00 to 17:00 | `hourOfDay >= 8 and < 17` | the same |
1.3.52 excludes the exact start time (C11(b)-K3), so on the last row both texts look wrong.

## Sample: 33 flows, one per distinct trigger
- 18 Flow triggers: one per distinct set of trigger and upstream flows (scripts/group_triggers.py gives 18 groups for 36 flows).
- 14 schedules: 15 distinct triggers in 26 flows, minus `DateTimeBetween` 2025-12-31 to 2025-01-01, whose original never fires and cannot be a reference.
- 1 real flow: corpus/real/dbt_test_after_run.
From each group the first name in alphabetical order that does not start with `sanity_`. No flow is added or dropped after the first agent call.

## Conditions
| | the agent gets |
|---|---|
| N | the task and the flow |
| G | the same, plus the whole official guide page |
| S | the same, plus the skill's reference file trigger-conditions.md |
S follows the skill's own route: "A single pattern question: open the matching reference file, no phases".

Prompt, the same for all: "Migrate this Kestra 1.3 flow to Kestra 2.1. It must behave exactly as before: start in the same cases and do the same work. Change only what is needed. Answer with the complete YAML file and nothing else." G and S add "Use this documentation:" and the file.

## Agents
Two models, fixed by full ID: claude-sonnet-5-6 and claude-haiku-5-5. 3 samples per flow, condition and model: 33 x 3 x 3 x 2 = 594 calls. Inside the user's subscription, API cap $0.
Call: `claude -p --safe-mode --tools "" --strict-mcp-config --no-session-persistence --system-prompt "You are a careful software engineer." --output-format json`, from an empty folder with a neutral path. Checked 2026-12-29 with Sonnet: 763 tokens of context, no memory, no project notes, no tools. The folder path is visible to the model, so it must not hold a name.
Raw answers are stored before anything reads them. No retry for a bad answer, only for a failed call, and each retry is logged.

## Grading
1. Input to the agent is the flow with its real tasks. The recorder calls are put in afterwards, with the same code as for the tool's output (k2.adapt, k3.adapt).
2. An answer that is no YAML, or whose tasks cannot be adapted, counts as "no usable answer". It is reported and not repaired.
3. Answers for one flow that are equal after YAML parsing run once. Counts are per answer, with the number of distinct answers beside them.
4. Same servers, probes, repeats (2) and grader as in specs 04 and 10. The originals run again in the same CI run.
5. `every_monday` prints microseconds on 2.1.1 with every correct migration tried, so its dates are compared and its text is reported apart.

## Predictions, written before any run
"Fails" means that at least 2 of 3 samples differ from the original.
| flows | N | G | S |
|---|---|---|---|
| 8 with a namespace prefix: alert_or_namespaces, create_pagerduty_alert_on_failure, discord_alert, failure_alert_sentry, failure_alert_tutorial, flow_condition_executionnamespace, flow_condition_not, flow_preconditions_where | none | all 8 start | all 8 saved, never start |
| dbt_test_after_run (`ExecutionOutputs`) | none | starts | saved, never starts |
| flow_condition_executionflow (`states: [RUNNING]`) | none | never starts | never starts |
| schedule_condition_timebetween | none | wrong dates | wrong dates |
| schedule_workdays_not | none | right dates | right dates |
| taxi_trip_data (`??` with a filter, in neither text) | wrong text | wrong text | wrong text |
| the other 20 | none | same | same |
Main prediction: S fails on at least 7 of the 9 flows in the first two rows, G on at most 2, for each model. If S fails on fewer than 7, the claim "the text decides" is dropped and that is reported.
N has no prediction because we do not know what the models learned about 2.x.

## What it can and cannot show
- Can: a wrong rule in a text for agents becomes a silent failure, on flows nobody wrote for this purpose.
- Cannot: how agents do in general. One vendor, two models of one maker, one change of the language.
- The agent has no shell, no server and no docs server. The full skill also tells it to use the vendor's docs server and to probe a trigger before trusting it. An agent that does this may find the error. Any report of the result must say so.
- The corpus and the tool's expected outputs are public, so the models may have seen them. Condition N shows how much they know.
- The guide is a living page. The copies used have sha256 c5f41e4a9863df7f99b4acba076d0300e6a915e8e6f798bc50ff5c436342e2c6 (guide, `trigger-conditions-redesign.md` on kestra.io) and ef51ed8c2bd62ccee19ecc336a8bb0968d326d7b2a5d054804fc6a6ed4f50258 (skill).

## Order of work
1. Pilot on 2 flows that are NOT in the sample (near-copies: failure_alert_email, sanity_schedule_condition_weekend), all conditions, one sample. It checks the pipeline only.
2. All calls, then one CI run, then the table.
3. If S fails as predicted: open an issue at kestra-io/agent-skills with the reproduction. Titles of the 30 newest issues and PRs checked 2026-12-29, none covers it. Check again before posting.

## Amendment 1 (2026-12-29, while the calls were running, before any answer was graded or its trigger read)
The spec left these points of the grading open. They are fixed here, before the first run on a server.
- **Taking the YAML out.** If the answer has exactly one fenced block, the block is the answer, also with text around it. Such text is counted, because the prompt asked for YAML only. Without a fence the whole answer is taken. Two or more blocks: no usable answer.
- **dbt_test_after_run.** Its shell task is no sink, so k2.adapt cannot place the recorder call. If the agent's `tasks` are equal to the original ones after YAML parsing, the `tasks` block of `v1.yaml` takes their place. Otherwise: no usable answer.
- **Window of a schedule.** Each answer is replayed over the window of the original flow, also when the agent wrote another cron. Before, the window was looked up by the cron of the flow itself.
- **Not measurable.** The replay handles one Schedule trigger. A schedule answer with none or several is counted as "not measurable", with the reason, and does not run.
- **Counting.** "No usable answer" and "not measurable" are neither the same as the original nor different from it. They are shown apart. A flow with fewer than 2 differing samples does not fail. An answer that 2.1.1 refuses to save does differ, but not silently, so the table shows refused and silent differences in separate columns.
- **Repeats.** If the two repeats of an answer disagree, the answer counts as different and is listed.

## Amendment 2 (2026-12-29, AFTER the results were known)
The verdict "wrong dates" mixed two things: schedules that start on other dates, which nobody is told about, and schedules for which 2.1.1 creates FAILED executions, which a user can see. The second kind is now a verdict of its own, "failed executions". It is given when the server made an execution that failed before it did any work, and the original has none. The verdicts were computed again from the same records. 11 of the 594 changed, all from "wrong dates" to "failed executions". No answer became the same or different, and no count that a prediction is about changed.

## Result
CI run 52471917939 on commit 9077f73, all jobs green, no rerun. 594 answers, no failed call, 152 distinct, all graded. No two repeats disagreed. Records, verdicts and the table per flow are in `results/2026-12-29_run52471917939/agents/`, and `tests/test_agents.py` computes them again.

| model | text | same | differ, saved | of these with failed executions | refused by 2.1.1 | flows that fail |
|---|---|---|---|---|---|---|
| Sonnet 5.6 | none | 67 | 15 | 1 | 17 | 11 of 33 |
| Sonnet 5.6 | guide | 96 | 3 | 0 | 0 | 1 of 33 |
| Sonnet 5.6 | skill | 60 | 37 | 6 | 2 | 13 of 33 |
| Haiku 5.5 | none | 0 | 0 | 0 | 99 | 33 of 33 |
| Haiku 5.5 | guide | 93 | 3 | 0 | 3 | 2 of 33 |
| Haiku 5.5 | skill | 59 | 37 | 4 | 3 | 13 of 33 |

**Main prediction: held for both models.** On the 9 flows S fails on 9 and G on 0. All 54 answers with the skill were saved by 2.1.1 and never started. For `discord_alert` with Sonnet the answers differ in one name: `namespace | startsWith(...)` with the skill, `flow.namespace | startsWith(...)` with the guide.

**Predictions that were wrong:**
- `flow_condition_executionflow` with the guide: predicted never to start, all 6 are the same as the original. In Sonnet's answers the guide led to `states: [RUNNING]` on the trigger, and the answers with the skill lack it.
- `schedule_condition_timebetween` with the guide: predicted wrong dates. All 3 of Haiku have them, all 3 of Sonnet are right. Sonnet wrote `isDateBetween` with two full dates instead of the hours.
- `schedule_date_range` with the skill: predicted the same. All 6 end as FAILED executions on every date and do no work. They compare `trigger.date` with a text, `trigger.date > '...'`, which is the skill's own pattern for `DateTimeBetween`.
- `taxi_trip_data`: fails everywhere as predicted, but 2.1.1 refuses 11 of the 18 answers instead of printing the wrong text.

**"Differ, saved" is not the same as silent.** For 11 of these answers 2.1.1 creates FAILED executions, which a user can see: all 6 answers for `schedule_date_range` above, and 5 for `schedule_condition_timebetween` (1 with no text, 4 with the skill). With the skill that leaves 31 (Sonnet) and 33 (Haiku) answers of 99 that differ without a refusal or a failed execution. The 54 answers of the main prediction are among them: no execution at all.

**Why those executions fail.** Read from the answers, the records and the source of 2.1.1, because the server log does not name the cause:
- 4 of the 5 `schedule_condition_timebetween` answers turn the time into a number, such as `date('HHmm') | number('INT')`. The filter calls `NumberUtils.createInteger`, which reads a leading zero as octal, so `0800` and `0900` are no numbers. The records fit: exactly the ticks at 08:00 and 09:00 local time fail, 14 in 7 days. The ticks at 10:00 and 16:00 are lost as well, without a trace. The log shows only the NullPointerException of kestra#23638, whose fix (2026-12-09) is not in the source of 2.1.1. We had made the same mistake in a control flow of spec 04.
- The fifth uses a filter `int`, and every date fails. Kestra's own list of filters has no `int`. The log has no line about it.
- `schedule_date_range` compares `trigger.date` with a text by `>`, and every date fails. 2.1.1 can compare two texts this way, so the likely cause is that `trigger.date` is not a text at this point. That is an inference, the log has no line here either.

**Not predicted:** without a text Haiku never wrote a flow that 2.1.1 saves. That is a loud failure. With the skill it saves 96 of 99, and 37 of those behave differently.

The limits above still hold: one vendor, two models of one maker, one language change, and agents without a shell, a server or the docs server that the skill tells them to use.
