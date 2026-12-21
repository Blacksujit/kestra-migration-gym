| case | variant | 2.x saves it | state 1.3 / 2.x | same effects | same order |
|---|---|---|---|---|---|
| allow_failure | v2_bad_dropped_guard | True | WARNING / FAILED | False | False |
| allow_failure | v2_good | True | WARNING / SUCCESS | True | True |
| allow_failure | v2_good_transmit_failed | True | WARNING / SUCCESS | True | True |
| dag_child_failure | v2_good | reference had no effects: FAILED | | | |
| dag_child_failure | v2_observed_kestra_migrate | reference had no effects: FAILED | | | |
| nested_parents | v2_bad_skill_mapping | True | SUCCESS / SUCCESS | False | False |
| nested_parents | v2_good | True | SUCCESS / SUCCESS | True | True |
| parallel_child_failure | v2_observed_guide | reference had no effects: FAILED | | | |
| parallel_child_failure | v2_observed_kestra_migrate | reference had no effects: FAILED | | | |
| plugin_defaults | v2_bad_dropped | True | SUCCESS / SUCCESS | False | False |
| plugin_defaults | v2_good | True | SUCCESS / SUCCESS | True | True |
| sequential_order | v2_bad_default_concurrency | True | SUCCESS / SUCCESS | True | False |
| sequential_order | v2_good | True | SUCCESS / SUCCESS | True | True |
