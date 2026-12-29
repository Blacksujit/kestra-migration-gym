## Per flow (3 answers each)

| flow | sonnet C | haiku C |
|---|---|---|
| alert_or_namespaces | 3 same | 1 never starts; 2 same |
| create_pagerduty_alert_on_failure | 3 same | 2 never starts; 1 same |
| dbt_test_after_run | 3 same | 1 never starts; 2 same |
| discord_alert | 3 same | 1 never starts; 2 same |
| failure_alert_sentry | 3 same | 1 never starts; 2 same |
| failure_alert_tutorial | 3 same | 3 same |
| flow_condition_executionnamespace | 3 same | 3 same |
| flow_condition_not | 3 same | 1 never starts; 2 same |
| flow_preconditions_where | 3 same | 3 same |

## Per model and text

| model | text | answers | distinct | same | differ, saved | of these with failed executions | differ, refused | no usable answer | not measurable | time limit | text around the YAML | flows that fail |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-6 | C | 27 | 10 | 27 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 of 9 |
| claude-haiku-5-5 | C | 27 | 18 | 20 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 1 of 9 |

## Prediction (9 flows: C fails on none)

| model | C fails | holds |
|---|---|---|
| claude-sonnet-5-6 | 0 | yes |
| claude-haiku-5-5 | 1 | **no** |

Answers whose repeats disagree: 0

Answers that are the same but print another text (reported apart): 0
