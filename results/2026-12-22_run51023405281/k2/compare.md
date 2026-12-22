| case | variant | 2.x saves it | state 1.3 / 2.x | same effects | same order |
|---|---|---|---|---|---|
| flow_condition_executionnamespace | v2_good_pr15 | True | SUCCESS / SUCCESS | True | True |
| flow_condition_executionnamespace | v2_observed_kestra_migrate | True | SUCCESS / NOT_TRIGGERED | False | False |
| flow_downstream | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| flow_execution_outputs | v2_observed_kestra_migrate | reference had no effects: NOT_TRIGGERED | | | |
observed: flow_condition_executionnamespace/v2_observed_kestra_migrate: different
observed: flow_downstream/v2_observed_kestra_migrate: same
