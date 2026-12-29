# Spec 13: the skill with line 9 corrected as well
Status: prediction written 2026-12-29, before any call with this text.

## Question
In spec 12 two rows of the vendor's skill were corrected (condition C). Haiku 5.5 still wrote 7 of 27 triggers that never start, and 6 of them use a bare `namespace`. Line 9 of the skill still lists that name. Is line 9 the cause of these 6? We had this idea after seeing the answers, so it needs a test of its own.

## Method
Condition D: C with one more change, in the list of names for a Flow trigger on line 9. The new names are those of the table in the migration guide.

| | text |
|---|---|
| C | Flow → `namespace`, `flowId`, `state`, `labels`, `outputs`, `hasRetryAttempt` |
| D | Flow → `flow.namespace`, `flow.id`, `labels`, `execution.state`, `execution.outputs`, `execution.attemptNumber` |

sha256 of D: a11f46038e5a236c83888fdd9af090e35aee27f21102f713c9583f11cc798e91

The row `HasRetryAttempt` of the skill also uses a bare name. It stays, because none of the 9 flows has that condition.

Model: Haiku 5.5 only. Sonnet 5.6 was right in 27 of 27 with C, so nothing is left to improve. Flows, prompt, call, grading and repeats: as in spec 12. C is asked again, in turn with D, so that a change of the model over time cannot explain a difference. 9 flows x 3 answers x 2 conditions = 54 calls.

## Prediction
Counted in answers, not flows, because in spec 12 the rule "2 of 3" hid most of the errors.
1. D: no answer uses a bare `namespace` or `state` in a `when`.
2. D: at most 1 of 27 answers never starts. (One answer of spec 12 kept `trigger.outputs`, which D does not address.)
3. C, asked again: at least 3 of 27 never start.

| result | reading |
|---|---|
| all three hold | line 9 is the cause of the bare names |
| 3 fails | C varies too much between runs, the comparison shows nothing about line 9 |
| 3 holds, D has 2 or more wrong answers, or a bare name | line 9 is not the cause, or not the only one |

How the answers are counted (`line_9_rows` in `src/kmgym/agents.py`, written before any call):
- A bare name is `namespace` or `state` inside `{{ }}` or `{% %}` of any `when` under `triggers`, with no dot in front and not in quotes. On the answers of spec 12 this rule finds the 6 with `namespace` and the 5 with `state`, and none of the 47 right ones.
- "Wrong" in the table is every verdict other than "same", also an answer that starts but does something else. Answers that could not be graded are not wrong and are named in the report.

The result is reported in every case.

## What it cannot show
27 answers per condition are few. 1 against 7 wrong answers would be a clear direction, not a measured rate. The limits of specs 11 and 12 hold here too.

## Order of work
1. This spec, the runner and the grader are pushed before the first call.
2. 54 calls, then the answers and one CI run.
3. The result is added below. Later changes to this spec are dated amendments.
