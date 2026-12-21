# Sample of migration issues (spec 03, amendment 1)

Written by `scripts/sample_issues.py` from the cached API responses. The class and reason columns
come from the hand-written `CLASSIFICATION` in that script. Do not edit by hand.

- Mined: 2026-12-21
- Repos: `kestra-io/kestra`, `kestra-io/agent-skills`
- Searches: `is:issue <term> created:>=2026-09-07` for each term in `migration`, `upgrade`, `migrate`
- Filter: a fenced or indented block with a top-level `tasks:` key in the body or any comment
- Class: rule 3 of amendment 1. In scope if (a) a flow behaved differently, failed or needed a change
  from 1.x to 2.x, and (b) it can be rebuilt from the issue text without inventing tasks.

## Totals

| stage | count |
|---|---|
| search `migration` in `kestra-io/kestra` | 78 |
| search `upgrade` in `kestra-io/kestra` | 30 |
| search `migrate` in `kestra-io/kestra` | 21 |
| search `migration` in `kestra-io/agent-skills` | 4 |
| search `upgrade` in `kestra-io/agent-skills` | 4 |
| search `migrate` in `kestra-io/agent-skills` | 6 |
| issues in the pool (union by URL) | 122 |
| comments fetched | 895 |
| pass the mechanical filter | 17 |
| in the pool, already behind a case, not passing the filter | 2 (agent-skills#68, agent-skills#80) |
| class: in scope | 0 |
| class: out of scope | 13 |
| class: already a case | 0 |
| class: needs-review | 4 |

## Issues that passed the filter

| issue | title | yaml in | comments | class | reason |
|---|---|---|---|---|---|
| [kestra#19225](https://github.com/kestra-io/kestra/issues/19225) | 2.0: 1.x trigger `conditions`/`preconditions` are silently dropped on stored flows → Flow triggers fire on every execution | body | 1 | needs-review | 1.x flow shown (trigger conditions dropped on a stored flow), but the effect needs an in-place database upgrade and a firing trigger; no 2.x YAML exists to be the bad variant |
| [kestra#19502](https://github.com/kestra-io/kestra/issues/19502) | Kestra v2 trigger.date could not perform comparison datetime between | body | 6 | out of scope | 2.x Schedule flow shown, the 1.x DateTimeBetween flow is not; trigger flow, and the failure is the scheduler evaluating when: |
| [kestra#19673](https://github.com/kestra-io/kestra/issues/19673) | Disabling a flow from the UI is written into the flow source, so the next save or deploy re-enables it | comment 1 | 8 | out of scope | server behaviour of the Disable toggle, the same on 1.3 and 2.0; not a flow that changed between versions |
| [kestra#19700](https://github.com/kestra-io/kestra/issues/19700) | Logs fetch doesn't respect level parameter anymore on kestra v2.0 | body | 18 | needs-review | flow shown, Fetch ignores level on 2.0 and not on 1.3 (regression, fixed in plugin-kestra 2.4.0); the YAML is the same on both and the effect is a log read, not a recorder call |
| [kestra#19873](https://github.com/kestra-io/kestra/issues/19873) | Flow trigger with `dependsOn` silently skips an upstream execution after its window expires (2.0 regression) | body | 2 | out of scope | regression of a 2.x Flow trigger with dependsOn; the 1.x flow (preconditions) is only described, not shown, and triggers never fire in the probe |
| [kestra#20504](https://github.com/kestra-io/kestra/issues/20504) | Flow-level outputs are not returned by synchronous execution API with wait=true | body | 12 | needs-review | same flow on 1.3 and 2.0, wait=true response lost flow outputs (maintainer: regression, fixed); the difference is in an API response, not in a recorder effect |
| [kestra#20946](https://github.com/kestra-io/kestra/issues/20946) | Add WebSocket tasks for Core Plugin | body | 12 | out of scope | feature request for WebSocket tasks, no 1.x to 2.x change |
| [kestra#21109](https://github.com/kestra-io/kestra/issues/21109) | Execution hangs in RUNNING when a task with `retry` inside a `WorkingDirectory` exhausts its attempts (regression in 2.0) | body | 3 | needs-review | flow shown, 1.3.35 ends FAILED and runs errors, 2.0.6 hangs RUNNING (maintainer: regression); the YAML is the same on both, it uses Log and Fail only so it records no effect, and a hang never reaches a terminal state |
| [kestra#21131](https://github.com/kestra-io/kestra/issues/21131) | Three bugs found while reading the 2.0 queue, kill and flow trigger code | body | 4 | out of scope | three bugs found by reading code, no 1.x to 2.x flow comparison; split into #21343, #21344, #21345 |
| [kestra#21426](https://github.com/kestra-io/kestra/issues/21426) | Flow validation shows raw Jackson messages for unknown properties and task types | body, comment 4 | 5 | out of scope | error-message wording for unknown properties and types, no flow behaviour difference |
| [kestra#21512](https://github.com/kestra-io/kestra/issues/21512) | Parallel onChildFailure: docs say the default is CONTINUE, and the official fail-fast example fails at runtime | body | 5 | out of scope | docs bug: the Parallel example uses CANCELLED; no 1.x flow is shown, the example records no effect, the guide page already covers it |
| [kestra#21712](https://github.com/kestra-io/kestra/issues/21712) | [Migration] A task running during the 1.3 to 2.0 upgrade is never resubmitted, and the execution cannot be killed | body | 6 | out of scope | executions in flight across a server upgrade need a 1.3 server and its database, not a flow YAML change |
| [kestra#21785](https://github.com/kestra-io/kestra/issues/21785) | MailSend: multiple recipients in "to" fail with "Invalid TO address" since 1.3.44 | body, comment 7 | 7 | out of scope | regression between 1.3.34 and 1.3.44, not 1.x to 2.x; MailSend needs SMTP and secrets |
| [kestra#22510](https://github.com/kestra-io/kestra/issues/22510) | Polling trigger stays locked forever when the worker's job stream is closed by gRPC GOAWAY (`max_age`) during an evaluation | comment 5 | 5 | out of scope | Kafka polling trigger locked after a gRPC GOAWAY on 2.0.9; no 1.x comparison, needs Kafka |
| [kestra#22954](https://github.com/kestra-io/kestra/issues/22954) | executions.Query returns no rows when timeRange is set, while an equivalent startDate works | body | 6 | out of scope | reported on 1.3.33 (plugin-kestra 1.11.4 bug fixed in 2.1.0), not a 2.x break; needs the Kestra API and secrets |
| [kestra#23154](https://github.com/kestra-io/kestra/issues/23154) | onChildFailure log names the Parallel or Dag task instead of the sibling that failed | body, comment 5 | 5 | out of scope | wrong sibling id in a log line on develop; 2.0.x does not write that line, no 1.x flow change |
| [kestra#23944](https://github.com/kestra-io/kestra/issues/23944) | Exporting selected flows downloads the unpublished draft, not the live flow | body | 3 | out of scope | UI export of a draft flow, no 1.x to 2.x flow change |
