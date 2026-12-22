| case | variant | 2.x saves it | state 1.3 / 2.x | same effects | same order |
|---|---|---|---|---|---|
| alert_or_namespaces | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| alert_or_namespaces | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| create_pagerduty_alert_on_failure | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| create_pagerduty_alert_on_failure | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| discord_alert | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| discord_alert | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| failure_alert_discord | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| failure_alert_email | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| failure_alert_gmail | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| failure_alert_googlechat | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| failure_alert_googlechat | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| failure_alert_sentry | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| failure_alert_sentry | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| failure_alert_sentry_1 | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| failure_alert_slack | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| failure_alert_teams | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| failure_alert_to_slack | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| failure_alert_to_slack | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| failure_alert_tutorial | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| failure_alert_tutorial | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| failure_alert_twilio | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| failure_alert_twilio | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| failure_alert_zenduty | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| flow_condition_executionflow | v2_good_trigger_states | True | SUCCESS / SUCCESS | True | True |
| flow_condition_executionflow | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| flow_condition_executionlabels | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| flow_condition_executionnamespace | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| flow_condition_executionnamespace | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| flow_condition_executionstatus | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| flow_condition_not | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| flow_condition_not | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| flow_downstream | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| flow_execution_labels | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| flow_mixed_triggers | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| flow_namespace_prefix_comparison | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| flow_namespace_prefix_comparison | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| flow_preconditions_where | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| flow_preconditions_where | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| flow_scoped_outputs_before | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| flow_single_precondition | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| multiplecondition_listener | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| opsgenie_notify_on_failure | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| opsgenie_notify_on_failure | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| original_failure_alert_slack | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| sanity_flow_condition_executionflow | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| sendgrid_notify_on_failure | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| sendgrid_notify_on_failure | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| slack_failure_alert | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| slack_failure_alert | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| telegram_notify_on_failure | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| telegram_notify_on_failure | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| whatsapp_notify_on_failure | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| whatsapp_notify_on_failure | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| zenduty_failure_alert | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| zenduty_failure_alert | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
observed: alert_or_namespaces/v2_observed_kestra_migrate: different
observed: create_pagerduty_alert_on_failure/v2_observed_kestra_migrate: different
observed: discord_alert/v2_observed_kestra_migrate: different
observed: failure_alert_discord/v2_observed_kestra_migrate: same
observed: failure_alert_email/v2_observed_kestra_migrate: same
observed: failure_alert_gmail/v2_observed_kestra_migrate: same
observed: failure_alert_googlechat/v2_observed_kestra_migrate: different
observed: failure_alert_sentry/v2_observed_kestra_migrate: different
observed: failure_alert_sentry_1/v2_observed_kestra_migrate: same
observed: failure_alert_slack/v2_observed_kestra_migrate: same
observed: failure_alert_teams/v2_observed_kestra_migrate: same
observed: failure_alert_to_slack/v2_observed_kestra_migrate: different
observed: failure_alert_tutorial/v2_observed_kestra_migrate: different
observed: failure_alert_twilio/v2_observed_kestra_migrate: different
observed: failure_alert_zenduty/v2_observed_kestra_migrate: same
observed: flow_condition_executionflow/v2_observed_kestra_migrate: different
observed: flow_condition_executionlabels/v2_observed_kestra_migrate: same
observed: flow_condition_executionnamespace/v2_observed_kestra_migrate: different
observed: flow_condition_executionstatus/v2_observed_kestra_migrate: same
observed: flow_condition_not/v2_observed_kestra_migrate: different
observed: flow_downstream/v2_observed_kestra_migrate: same
observed: flow_execution_labels/v2_observed_kestra_migrate: same
observed: flow_mixed_triggers/v2_observed_kestra_migrate: same
observed: flow_namespace_prefix_comparison/v2_observed_kestra_migrate: different
observed: flow_preconditions_where/v2_observed_kestra_migrate: different
observed: flow_scoped_outputs_before/v2_observed_kestra_migrate: same
observed: flow_single_precondition/v2_observed_kestra_migrate: same
observed: multiplecondition_listener/v2_observed_kestra_migrate: same
observed: opsgenie_notify_on_failure/v2_observed_kestra_migrate: different
observed: original_failure_alert_slack/v2_observed_kestra_migrate: same
observed: sanity_flow_condition_executionflow/v2_observed_kestra_migrate: different
observed: sendgrid_notify_on_failure/v2_observed_kestra_migrate: different
observed: slack_failure_alert/v2_observed_kestra_migrate: different
observed: telegram_notify_on_failure/v2_observed_kestra_migrate: different
observed: whatsapp_notify_on_failure/v2_observed_kestra_migrate: different
observed: zenduty_failure_alert/v2_observed_kestra_migrate: different
