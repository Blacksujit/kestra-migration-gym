| case | variant | 2.x saves it | state 1.3 / 2.x | same effects | same order |
|---|---|---|---|---|---|
| control_daily | v2_good | True | SUCCESS / SUCCESS | True | True |
| control_every_5_minutes | v2_good | True | SUCCESS / SUCCESS | True | True |
| control_hourly | v2_good | True | SUCCESS / SUCCESS | True | True |
| every_monday | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | False | False |
| sanity_every_monday | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | False | False |
| sanity_schedule_condition_datetimebetween | v2_observed_kestra_migrate | True | NO_EXECUTION / NO_EXECUTION | True | True |
| sanity_schedule_condition_dayweek | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| sanity_schedule_condition_dayweekinmonth | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| sanity_schedule_condition_not | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| sanity_schedule_condition_or | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| sanity_schedule_condition_publicholiday | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| sanity_schedule_condition_timebetween | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | False | False |
| sanity_schedule_condition_weekend | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_condition_datetimebetween | v2_observed_kestra_migrate | True | NO_EXECUTION / NO_EXECUTION | True | True |
| schedule_condition_dayweek | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_condition_dayweekinmonth | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_condition_not | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_condition_or | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_condition_publicholiday | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_condition_timebetween | v2_good_exclusive | True | SUCCESS / SUCCESS | True | True |
| schedule_condition_timebetween | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | False | False |
| schedule_condition_weekend | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_date_range | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_day_week | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_day_week_in_month | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_day_week_monday | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_public_holiday | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_weekend | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | True | True |
| schedule_workdays_not | v2_good_not | True | SUCCESS / SUCCESS | True | True |
| schedule_workdays_not | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | False | False |
| taxi_trip_data | v2_observed_kestra_migrate | True | SUCCESS / SUCCESS | False | False |
observed: every_monday/v2_observed_kestra_migrate: different
observed: sanity_every_monday/v2_observed_kestra_migrate: different
observed: sanity_schedule_condition_datetimebetween/v2_observed_kestra_migrate: same
observed: sanity_schedule_condition_dayweek/v2_observed_kestra_migrate: same
observed: sanity_schedule_condition_dayweekinmonth/v2_observed_kestra_migrate: same
observed: sanity_schedule_condition_not/v2_observed_kestra_migrate: same
observed: sanity_schedule_condition_or/v2_observed_kestra_migrate: same
observed: sanity_schedule_condition_publicholiday/v2_observed_kestra_migrate: same
observed: sanity_schedule_condition_timebetween/v2_observed_kestra_migrate: different
observed: sanity_schedule_condition_weekend/v2_observed_kestra_migrate: same
observed: schedule_condition_datetimebetween/v2_observed_kestra_migrate: same
observed: schedule_condition_dayweek/v2_observed_kestra_migrate: same
observed: schedule_condition_dayweekinmonth/v2_observed_kestra_migrate: same
observed: schedule_condition_not/v2_observed_kestra_migrate: same
observed: schedule_condition_or/v2_observed_kestra_migrate: same
observed: schedule_condition_publicholiday/v2_observed_kestra_migrate: same
observed: schedule_condition_timebetween/v2_observed_kestra_migrate: different
observed: schedule_condition_weekend/v2_observed_kestra_migrate: same
observed: schedule_date_range/v2_observed_kestra_migrate: same
observed: schedule_day_week/v2_observed_kestra_migrate: same
observed: schedule_day_week_in_month/v2_observed_kestra_migrate: same
observed: schedule_day_week_monday/v2_observed_kestra_migrate: same
observed: schedule_public_holiday/v2_observed_kestra_migrate: same
observed: schedule_weekend/v2_observed_kestra_migrate: same
observed: schedule_workdays_not/v2_observed_kestra_migrate: different
observed: taxi_trip_data/v2_observed_kestra_migrate: different
