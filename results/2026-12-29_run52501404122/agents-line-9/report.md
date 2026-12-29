## Per flow (3 answers each)

| flow | haiku C | haiku D |
|---|---|---|
| alert_or_namespaces | 1 never starts; 2 same | 3 same |
| create_pagerduty_alert_on_failure | 3 same | 3 same |
| dbt_test_after_run | 2 never starts; 1 same | 3 same |
| discord_alert | 3 same | 3 same |
| failure_alert_sentry | 2 never starts; 1 same | 3 same |
| failure_alert_tutorial | 3 same | 3 same |
| flow_condition_executionnamespace | 3 same | 3 same |
| flow_condition_not | 2 never starts; 1 same | 3 same |
| flow_preconditions_where | 3 same | 3 same |

## Per model and text

| model | text | answers | distinct | same | differ, saved | of these with failed executions | differ, refused | no usable answer | not measurable | time limit | text around the YAML | flows that fail |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | C | 27 | 14 | 20 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 3 of 9 |
| claude-haiku-5-5 | D | 27 | 14 | 27 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 of 9 |

Answers whose repeats disagree: 0

Answers that are the same but print another text (reported apart): 0

## Prediction of spec 13, counted in answers

| text | answers | never starts | differs in any way | bare `namespace` or `state` | any bare name of line 9 |
|---|---|---|---|---|---|
| C | 27 | 7 | 7 | 5 | 5 |
| D | 27 | 0 | 0 | 0 | 0 |

| | prediction | holds |
|---|---|---|
| 1 | D: no bare `namespace` or `state` in a `when` | yes |
| 2 | D: at most 1 answer never starts | yes |
| 3 | C: at least 3 answers never start | yes |

Answers that were not graded: C 0, D 0

Reading: line 9 is the cause of the bare names.
