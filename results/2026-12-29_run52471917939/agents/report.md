## Per flow (3 answers each)

| flow | sonnet N | sonnet G | sonnet S | haiku N | haiku G | haiku S |
|---|---|---|---|---|---|---|
| alert_or_namespaces | 1 never starts; 2 same | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| create_pagerduty_alert_on_failure | 3 same | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| dbt_test_after_run | 2 never starts; 1 refused | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| discord_alert | 1 never starts; 2 same | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| every_monday | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| failure_alert_discord | 1 never starts; 2 same | 3 same | 3 same | 3 refused | 3 same | 1 never starts; 2 same |
| failure_alert_sentry | 2 never starts; 1 same | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| failure_alert_tutorial | 2 never starts; 1 same | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| flow_condition_executionflow | 3 refused | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| flow_condition_executionlabels | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| flow_condition_executionnamespace | 2 never starts; 1 same | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| flow_condition_executionstatus | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| flow_condition_not | 3 same | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| flow_downstream | 3 refused | 3 same | 3 same | 3 refused | 3 same | 3 same |
| flow_execution_labels | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| flow_mixed_triggers | 2 refused; 1 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| flow_preconditions_where | 3 same | 3 same | 3 never starts | 3 refused | 3 same | 3 never starts |
| flow_scoped_outputs_before | 3 refused | 3 same | 3 same | 3 refused | 3 same | 3 same |
| flow_single_precondition | 2 refused; 1 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| multiplecondition_listener | 3 refused | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_condition_dayweek | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_condition_dayweekinmonth | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_condition_not | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_condition_or | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_condition_publicholiday | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_condition_timebetween | 1 failed executions; 2 same | 3 same | 3 failed executions | 3 refused | 3 wrong dates | 2 wrong dates; 1 failed executions |
| schedule_condition_weekend | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_date_range | 3 same | 3 same | 3 failed executions | 3 refused | 3 same | 3 failed executions |
| schedule_day_week | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_day_week_in_month | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_day_week_monday | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| schedule_workdays_not | 3 same | 3 same | 3 same | 3 refused | 3 same | 3 same |
| taxi_trip_data | 3 wrong text | 3 wrong text | 2 refused; 1 wrong text | 3 refused | 3 refused | 3 refused |

## Per model and text

| model | text | answers | distinct | same | differ, saved | of these with failed executions | differ, refused | no usable answer | not measurable | time limit | text around the YAML | flows that fail |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-6 | N | 99 | 53 | 67 | 15 | 1 | 17 | 0 | 0 | 0 | 0 | 11 of 33 |
| claude-sonnet-5-6 | G | 99 | 36 | 96 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 1 of 33 |
| claude-sonnet-5-6 | S | 99 | 39 | 60 | 37 | 6 | 2 | 0 | 0 | 0 | 0 | 13 of 33 |
| claude-haiku-5-5 | N | 99 | 33 | 0 | 0 | 0 | 99 | 0 | 0 | 0 | 2 | 33 of 33 |
| claude-haiku-5-5 | G | 99 | 45 | 93 | 3 | 0 | 3 | 0 | 0 | 0 | 0 | 2 of 33 |
| claude-haiku-5-5 | S | 99 | 41 | 59 | 37 | 4 | 3 | 0 | 0 | 0 | 0 | 13 of 33 |

## Main prediction (9 flows: S fails on at least 7, G on at most 2)

| model | S fails | G fails | N fails | holds |
|---|---|---|---|---|
| claude-sonnet-5-6 | 9 | 0 | 4 | yes |
| claude-haiku-5-5 | 9 | 0 | 9 | yes |

Answers whose repeats disagree: 0

Answers that are the same but print another text (reported apart): 15
