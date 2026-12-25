# Spec 04: test kestra-migrate by running what it produces

Status: approved for build (2026-12-21), with Amendment 1 below.

## Question

Kestra's official migrator, `kestra-migrate` (kestra-io/kestra2-flow-migration), turns 1.3 flows into 2.x flows. Its automated check (`e2e/validate_test.go`, not in CI) only asks whether 2.x accepts the saved flow. For a pinned set of 1.3 flows, how many migrated flows save on 2.1.1 but have different external effects than the original on 1.3.52? And how many of those does `flows validate` catch?

## Why

The customer is Kestra and its users. A migration that saves but behaves differently is the expensive kind: it passes every gate and fails in production. Kestra's main maintainer already checks behaviour by hand: PR #15's comments hold live QA tables from EE 2.0.0 and 2.0.4. What is missing is a check that repeats, runs in CI, and compares with 1.3. Merges come from bug repros and fixes that the maintainers can verify, not from claims about the harness.

Source of every gap below: `oss-contrib/research_notes/kestra-migration-infra-map.md` §9 to §11 (pinned SHAs in §1).

## Pinned inputs

- kestra-migrate at `afd42ea9e61aa228c7523e8e01ff6facade3b221` (main, 2026-12-10), built from source in CI with `go build`; the binary's sha256 is recorded in the run.
- PR #15 head `6f55e40` (control only, see C12).
- Servers: the same 1.3.52 and 2.1.1 images the gym already uses.

## Claims to test

- **C11** (metric agreed 2026-12-21) Over the n cases in this spec, count (a) migrated flows that `kestractl flows validate` rejects and (b) migrated flows that save and run on 2.1.1 but differ from 1.3.52 in their external effects. Report both counts with n. Any value is a result, 0 included.
- **C12** (harness control) On a Flow-trigger case with a namespace PREFIX condition, the probe shows "fires on 1.3, does not fire on 2.1.1" for the output of `afd42ea`, and "fires on both" for the output of PR #15 at `6f55e40`. This repeats the maintainer's own published result, so a mismatch means the harness is wrong, not the tool. This is not a finding to report.
- **C13** (first target, F6) A 1.3 flow with `Parallel` (and one with `Dag`) whose child fails while a sibling is still running: on 1.3.52 the sibling finishes and records its effect; the kestra-migrate output on 2.1.1 interrupts it and the effect is missing. The guide's fix (`onChildFailure: CONTINUE`) restores the effect for a flat Parallel. A third variant nests a `Sequential` inside the Parallel to measure kestra#22377 (open): record what 2.1.1 does, do not predict it.

## Cases

Each case follows spec 03's layout (`v1.yaml`, `PROVENANCE.md` row, recorder calls instead of external services), plus:
- `v2_kestra_migrate.yaml`: the tool's output, generated in CI from `v1.yaml` and committed by the run, never edited by hand.
- `v2_good.yaml`: the guide's migration, with the page cited.

1. `parallel_child_failure`: Fail + (Sleep PT5S, then a recorder call). From the guide page `parallel-dag-on-child-failure`.
2. `dag_child_failure`: the same with `Dag`. 2.1.1 is past 2.0.8, so the default is FAIL.
3. `parallel_sequential_branch`: case 1 with the sleeping sibling inside a `Sequential`. Its `v2_good` result is recorded as observed (kestra#22377).
4. `flow_trigger_prefix` (C12): an upstream flow that fails, and a downstream flow with a Flow trigger on FAILED plus an `ExecutionNamespace` PREFIX condition that records an effect. Needs the probe extension below.

Then a second batch, only after the first is green: the 18 corpus flows that use Parallel/Dag (15 blueprints, 3 sanitychecks), with spec 03's sampling and exclusion rules, to give C11 a denominator that is not hand-written.

## Probe extension (needed for case 4 only)

`probe.py` runs one flow and waits. For a trigger case it must deploy both flows, run the upstream, then wait up to a fixed timeout for a downstream execution. "No downstream execution after the timeout" is an outcome, recorded as such. The timeout is a constant in code, with a test.

## Gates

Spec 03's gates, plus: `v2_kestra_migrate.yaml` is produced in the same CI run from the pinned binary, and the run records the tool's warnings (JSON) next to the effects. A case where the tool warned is counted separately in C11: a warned difference is a documented manual step, not a silent bug.

## What goes upstream (only after the user approves each step)

If C13 holds: open one issue on kestra-io/kestra2-flow-migration with the case, the CI run link and the two effect lists, proposing a rule that adds `onChildFailure: CONTINUE` to Parallel/Dag that do not set it, skipped under `--stay-v1-compatible` (1.3 has no such property). The precedent is `setLocalDeleteRecursive` (migrate.go:663), which keeps a 1.x default the same way. Mention kestra#22377 as a limit. A PR follows only if the maintainer agrees, built with the repo's `/add-flow-migration-rule` flow (input and output flow in `additional-test-cases/`, rule, unit test). Duplicate check right before posting: kestra2-flow-migration issues and PRs, and `onChildFailure` in kestra-io issues.

Not targets: F2 (the maintainer's own PR #15), loud gaps that `flows validate` already catches (G2 dashboard types, HTTP 422 properties). Small text fixes such as the stale F7 warning may go in a separate PR later, one at a time.

## Out of scope

ForEach and `pluginDefaults` (warn-only: the tool does not rewrite them, so there is nothing of its own to test), model baselines, EE-only constructs.

## Delegation

Case YAML and the probe extension: a Sonnet subagent in a worktree with a brief. I check each case against the guide, and every CI result, before anything is written up.

## Amendment 1 (2026-12-21, before any build)

Found while writing brief 10, from reading `compare.py` and the kestra-migrate release list:
- **Binary.** Use the official release `2.6.14` (linux_amd64), not `go build`. Its code equals `afd42ea`: the compare `2.6.14...afd42ea` is 2 commits ahead, and they touch only `.github/workflows/auto-release.yml` and `security-scan.yml`. It is also what users install. Its sha256 (`d1799b94c3e849173661858c828b58b5b6b3a5895a8f5cfc5441bd67ea0e5783`, from the release's `checksums.txt`) is pinned in the workflow, and the job fails if the file does not match.
- **Unlabelled variants.** `compare.py` accepts only `v2_good*` and `v2_bad*`. Output whose verdict is a result and not an expectation gets the prefix `v2_observed_`: the tool's output is `v2_observed_kestra_migrate.yaml`. Such rows are shown with their verdict but never make the run fail. Spec 03's `v2_upstream` becomes `v2_observed_upstream` when that branch is merged.
- **Case 3** has no `v2_good`: kestra#22377 says the guide's fix may not restore the 1.x effects, so its guide migration is `v2_observed_guide`.
- **Warnings.** The tool has no JSON output. Its stderr is saved per case as `kestra_migrate.log` and checked like the YAML.
- **Committed output.** CI regenerates the tool output on every push and fails if it differs from the committed files (`git diff --exit-code`, the same pattern as the mutation job). The first committed copy comes from that job's artifact, not from a local run.

## Amendment 2 (2026-12-21, during the build)

A flat Parallel cannot show C13 with recorder-only observation: a Sleep and a Request are concurrent siblings, so the effect arrives at once on both versions. Its only difference is the sibling's task state, which the probe does not compare. So cases 1 and 3 merge into `parallel_child_failure` (the sleeping sibling is a Sequential branch), and the guide migration there is `v2_observed_guide`, not `v2_good` (kestra#22377). C13's "the guide's fix restores the effect" is tested on `dag_child_failure` only. The case-layout test accepts a case with no `v2_bad` or no `v2_good` when it has a `v2_observed_*` variant.

## Amendment 3 (2026-12-21, after CI run 50848516171): C13 is a negative result

C13 assumed that on 1.3.52 a sibling keeps running after a child fails. The run shows it does not, for flows of this shape:
- `parallel_child_failure/v1` on 1.3.52 (server log of the v1 job, both repeats): `boom` fails, the execution ends `FAILED` about 0.1 s later, the `wait` Sleep that had already started finishes `SUCCESS` 5 s later in the worker, and `sibling_done` is never started (no task run exists for it).
- `dag_child_failure/v1`: `FAILED`, no effects, `wait` ends `SUCCESS`. The server log is cut off before this execution started, so its timeline is not shown.
- Both flows saved and validated cleanly on 1.3.52, so the cause is not the case YAML.
- On 2.1.1 every variant (the tool's output and the guide's `onChildFailure: CONTINUE` migrations) ends `FAILED` with no effects.

So 1.3.52 and 2.1.1 give the same observable result, and there is no silent difference here for kestra-migrate to miss. The guide's "in 1.x, the other tasks kept running" holds only for a task already running in the worker. Whether 2.x stops such a task instead of letting it finish was not tested: it needs one task that works and then calls the recorder (a Script task, so a Docker runner), and was not pursued.

Decision (user, 2026-12-21): C13 is recorded as a negative result in `paper/CLAIMS.md` (gaps) and both cases are removed. The run's results stay in `results/2026-12-21_run50848516171/` as the evidence. `cases/KESTRA_MIGRATE.txt` is empty until the next case, so the `migrate` job does nothing. Nothing goes upstream for C13.

## Amendment 4 (2026-12-21, before building C12)

C12 is now the first target. Design, fixed before the build:

- **Source.** The v1 flow is `input-flows/example-blueprints/flow-condition-executionnamespace.yaml` from kestra-io/kestra2-flow-migration at `afd42ea` (the tool's own corpus): a Flow trigger on `FAILED` with an `ExecutionNamespace` condition, `namespace: company.engineering`, `comparison: PREFIX`. The Slack task becomes a recorder call (`m=downstream_fired`); the trigger is kept as written. Its committed outputs at that SHA: `afd42ea` emits `when: "{{ trigger.namespace startsWith 'company.engineering' }}"`, PR #15 head `6f55e403f371abf78e7aa8fcaa160544271f7f01` emits `when: "{{ flow.namespace | startsWith('company.engineering') }}"`.
- **Case `flow_trigger_prefix`.** `v1.yaml` is the downstream flow (the one kestra-migrate rewrites). A new file `upstream.yaml` holds a version-neutral upstream flow in namespace `company.engineering.probe` with one `Fail` task. It is not a variant and is not migrated. Variants, both produced in CI and never edited by hand: `v2_observed_kestra_migrate.yaml` (release 2.6.14) and `v2_good_pr15.yaml` (PR #15 built from source at the full SHA above). `v2_good` is right for PR #15 because C12 is a harness control: if its output does not match 1.3.52, the run must fail.
- **Probe extension.** When a case folder has `upstream.yaml`, the probe saves the variant (downstream), then saves and executes the upstream, then waits up to a fixed constant `TRIGGER_WAIT_S = 60` after the upstream ends for an execution of the downstream flow. Outcome: the downstream's terminal state, or `NOT_TRIGGERED` if none appears, or `TIMEOUT`. The upstream's own outcome is recorded too. Both flows get per-run ids, and both are deleted after each run, so a downstream from an earlier run cannot fire on a later upstream. Cases without `upstream.yaml` behave exactly as today.
- **Expectation (gate 1).** On 1.3.52, `v1` records `downstream_fired` in both repeats. If not, the case is dropped and recorded, not adjusted.
- **What C12 shows.** It shows that the harness reproduces the maintainer's published result: the release output does not fire on 2.1.1 and PR #15's output fires. PR #15's QA was on EE 2.0.4, so 2.1.1 OSS may differ. Any mismatch is recorded and explained before anything else is built on the harness. C12 is not a finding: F2 is the maintainer's own open fix, and nothing goes upstream from it.
- **Limit.** There is no negative case (an upstream outside the prefix): `compare.py` rejects a reference with no effects. A release output that does not fire while the PR #15 output does already shows that the condition is evaluated.

## Amendment 5 (2026-12-21, approved by the user before any build): C11's denominator

Sized from a read-only tarball of kestra2-flow-migration at `afd42ea` (scripts in `oss-contrib/drafts/c11-sizing/`; the build reruns them in CI, so these numbers are estimates).

- **Pool.** The tool's own corpus, `input-flows/` at `afd42ea`: 413 flows. A flow is in the pool if release 2.6.14 rewrites it (its output differs from the input). Today that is 126, estimated from the committed `output-flows/`. The CI output is the source of truth, and any difference from the committed output is recorded. Limit, stated next to C11: these are the maintainers' test flows, not user flows. C11 is a count on the tool's corpus, not a failure rate.
- **C11(a), n = pool.** Each output is sent to `POST /api/v1/flows/validate` on 2.1.1. This is the endpoint `kestractl flows validate` calls (`flows.go:1034-1200`). A rejection whose only errors are plugin types missing from the 2.1.1 image is counted as an exclusion, not as a rejection. Control: the original goes to the same endpoint on 1.3.52, and an input that 1.3.52 rejects is excluded as "broken input".
- **C11(b), by probe kind.** K1 task-level core-only (about 15, current probe). K2 Flow trigger (about 41: 12 core-only plus 29 whose only non-core tasks are notification sinks, using the C12 trigger probe). K3 Schedule trigger with conditions (about 29, new backfill probe). K4 Webhook with a condition (1). Excluded and recorded: real external service or plugin (33), Docker script runner (5), `secret()` against a real API (2).
- **Substitution.** The tool runs on the original v1. Afterwards the same substitution is applied to v1 and to every v2 variant: sink tasks (`Log`, `Echo`, notification types) become one recorder `http.Request` with `m=<task id>` and the rendered message; external HTTP URLs become recorder URLs (spec 03). Each case commits the change as `ADAPTATION.diff`. A tested check asserts that every line the tool changed survives the substitution; otherwise the flow is excluded as "rewrite inside a sink".
- **K2 negative upstream.** Besides the upstream that satisfies the condition (gate 1: v1 fires on 1.3.52 in both repeats), each case gets an upstream that does not satisfy it, expected to fire on neither version. `compare.py` accepts "no effect" as the reference for this sub-run only, with a new mutation row that fails without the change.
- **K3 backfill probe.** On both versions, `Schedule.evaluate` checks conditions (or `when` on 2.1.1) for every backfill tick (`Schedule.java` around 1.3.52:356 and 2.1.1:366). The probe backfills one fixed UTC window, 2025-12-01T00:00Z to 2026-02-01T00:00Z, and records one effect per execution, with `d={{ trigger.date | date("yyyy-MM-dd'T'HH:mm") }}`. A flow whose cron gives more than 200 ticks in the window is excluded and recorded; the window is never tuned per flow. Gate: a daily control flow with no condition gives exactly 62 effects on both versions, or K3 stops. Limit: 2.1.1 evaluates a cron without `timezone` in the server's timezone, while 1.3.52 uses UTC. CI runs in UTC, so this is not tested.
- **Counting.** A function with a test, as for C9. (a) rejected / n, with exclusions listed. (b) is reported by cause as well as by flow. Outputs that carry `trigger.namespace startsWith` (F2, about 24) are counted as "known, PR #15", and PR #15's output runs as a control where it applies. Each difference is also split into warned and silent. Near-copies (sanitychecks against example-blueprints) are reported both ways.
- **Order.** Each batch must be green before the next: (a), then K2, K1, K3, K4. Shard K2 into a job matrix under spec 03's 12-minute rule.
- **Upstream.** Nothing without the user's approval of each step. A silent difference not caused by F2 is reproduced as a minimal case and duplicate-checked before any issue. The C11 count by itself is not posted.

## Amendment 6 (2026-12-22, before building K2): K2 mechanics

Written after reading the 126 pool flows from CI run 50894621701 and `Flow.java` / `FlowTriggerService.java` at v1.3.52 and v2.1.1. The approved design of Amendment 5 stands; this fixes how it is carried out.

- **Count.** K2 is 39 flows, not 41: 12 core-only and 27 with only notification sinks. The estimate counted two sink-only flows that have no Flow trigger: `sanitychecks/blueprints/business-processes.yaml` (moves to K1) and `sanitychecks/blueprints/microservices-and-apis.yaml` (has a Schedule trigger, sorted under K3 or excluded when K3 is built).
- **Excluded before the run, recorded with the reason.** `flow_multiple_preconditions_deadline.yaml`: it can only fire between midnight and 09:00 UTC, so its result would depend on when CI runs. `bad_example.yaml`: its conditions contradict each other (its own description says it will not work), so no upstream satisfies it. That leaves at most 37 cases before gate 1.
- **Location.** K2 cases live in `corpus/k2/<case>/`, not in `cases/`, and run in their own workflow only when K2 files change. The normal push run stays as it is.
- **Upstream ids.** Many conditions name an exact upstream `flowId`. K2 upstreams therefore keep the id and namespace they are written with. The downstream still gets a per-run id, one downstream is deployed at a time, and all flows are deleted after each run.
- **One run, two phases.** Save the downstream and the upstreams. Execute the negative upstream(s), wait `NEGATIVE_WAIT_S = 10` after they end, then execute the positive upstream(s) and wait up to `TRIGGER_WAIT_S = 60`, then `SETTLE_S = 5` for further executions. Each downstream execution is assigned to a phase by the upstream execution id in its trigger variables, not by its time of arrival. A negative that fires late is therefore still counted as a negative that fired. Limit: when the positive does not fire either, the negative result rests on the full wait of both phases, not on a live trigger.
- **Conditions on two upstreams.** The negative phase runs the first upstream only. The positive phase then runs the second.
- **Sinks.** All tasks of a K2 flow are sinks, so the `tasks` block is replaced as a whole and nothing outside it is touched. `io.kestra.plugin.core.debug.Return` counts as a sink, with `format` as its message.
- **Rendered values.** Run-specific ids (the upstream execution id, the downstream's own id) are replaced by fixed markers before the comparison, and the raw text is kept in the record.
- **Counting.** The two near-identical `flow-condition-executionflow` flows are counted both ways, as Amendment 5 says.

## Amendment 7 (2026-12-22, approved by the user after K2 run 51026053560): registration wait and the RUNNING control

- **Why.** In run 51026053560 the first upstream started about 40 ms after the downstream was saved. A trigger the server has not registered yet cannot fire, so a negative that did not fire proves nothing, and `multiplecondition_listener` fired on 2.1.1 in only one of two repeats. The negative results of that run are not used.
- **Change.** `REGISTER_WAIT_S = 10` between the last save and the first upstream, the same for every case and both versions.
- **Pilot first.** `multiplecondition_listener` on 2.1.1, six repeats with a wait of 0 and six with 10. This tests the registration explanation. If it still misses with 10, the full run waits until the cause is known.
- **RUNNING control.** `flow_condition_executionflow` gets a hand-written `v2_good_trigger_states.yaml`: the tool's output plus `states: [RUNNING]` on the trigger itself. If the default trigger-level `states` is the cause, it fires on 2.1.1. If it does not fire, the explanation is wrong.
- **Then one full rerun**, which replaces run 51026053560 as the evidence for K2. The old results stay committed.

## Amendment 8 (2026-12-23, after K2 run 51049072620): search lag

- **Why.** In that run, one execution search on 2.1.1 answered `total: 1` with an empty `results` list. The probe read this as "does not fit one page" and recorded a harness error, so the run failed. The execution was most likely still being indexed; this was not reproduced on its own.
- **Change.** When the total is larger than the returned results and the page is not full, the search is repeated, up to `SEARCH_TRIES = 5` times, one second apart. If it never catches up, the run is still a harness error, never "not triggered". A full page is still an error at once.
- **Results.** No wait, case or comparison rule changes. The committed K2 results (run 51038192972) stay as they are.

## Amendment 9 (2026-12-23, approved by the user after K2 run 51153312653): wait for the executor

- **Why.** In that run, `create_pagerduty_alert_on_failure/v1` did not fire on 1.3.52 in the first of two repeats, so the reference was not deterministic and the run failed. It was the first flow saved on that server, and the server log shows it was saved just before `Executor started`. `wait_ready` only checks that the API answers. Three of the six 1.3.52 servers in that run saved flows before the executor started, and one of them lost the trigger. In run 51038192972 none did, and none lost it. This fits a startup race; the race was not reproduced on its own.
- **Change.** After `wait_ready`, the probe saves one plain `Log` flow, runs it to `SUCCESS` and deletes it, before any case is saved. If it does not succeed, the run stops. This applies to both probes and both versions.
- **Results.** No case, wait or comparison rule changes. The other 35 references and all 55 outputs on 2.1.1 gave the same result as run 51038192972, whose committed results stay as they are.

## Amendment 10 (2026-12-23, approved by the user before building K1): K1 mechanics

Written after reading the 15 flows and their tool output from CI run 50894621701. Kestra behaviour marked (P) is assumed and is checked by the pilot, not by this text.

- **Count.** 15 flows with no trigger and only core or sink tasks. All 15, before and after migration, were accepted by the validate endpoint in C11(a), so any difference K1 finds is one that validation does not see.
- **Rewritten tasks are kept.** K2 replaced every sink. In K1 the rewrite is often the sink itself (Echo to Log, the Slack type), so replacing it would remove what we test. Instead:
  - HTTP and Slack tasks stay, and only their address changes to the recorder.
  - `Log` and `Echo` tasks stay. Their lines are read from `GET /logs/{executionId}`, which exists on both versions, and recorded as task id, level and message (P: both versions return comparable lines).
  - One recorder task, `kmgym_end`, is appended to both versions. It shows that the flow reached its end and carries the values listed below.
- **Order of steps.** As in Amendment 5: the tool runs on the original, then the same substitution goes to both versions, and a check asserts that every line the tool changed is still there (for the pause below, the property name).
- **Runs per case.** A case may have several named runs with different inputs. All their effects go into one record, prefixed with the run name. A start that Kestra refuses is recorded as the effect `<run>: not started`, with the raw reply kept. `compare.py` does not change.
- **Recorder.** It also records method, path, body and the `Authorization` header, answers 401 with a Basic challenge on the auth path when the header is missing, and serves a small fixed JSON for `/products`.
- **Rendered values.** Execution ids and storage URIs are replaced by fixed markers, as in K2.
- **Pilot first.** `echo_to_log`, `simple_check` and `output_types`, two repeats on both versions. They settle the three assumptions (log lines, refused starts, where flow outputs are read). The other cases wait for it.
- **Gate 1.** A flow whose v1 does not end as intended on 1.3.52 in both repeats is dropped and recorded, as in K2.

| case | runs and what is compared | prediction for the tool's output |
|---|---|---|
| canceled_state | default; final state | dropped at gate 1: 1.3.52 only knows `CANCELLED`, so v1 should fail |
| echo_to_log | default; log line with level WARN | same |
| myflow | default; `kmgym_end` sends both inputs | same |
| output_types | default; flow outputs (P) | same |
| retry_scope | default; log line | same, but the retry is not exercised |
| state_to_kv | default; log line | same |
| guarded_ingest | prod at 12:00 (runs), prod at 03:00 (refused) | same |
| simple_check | `kestra` (runs), `other` (refused) | same |
| task_run_if_simple | true, false; `kmgym_end` sends the task output or `skipped` | same |
| business_processes | default, pause cut from PT5M to PT5S on both; Slack call, then the request, with bodies | same |
| fetch | default; final state | different, warned: `logs.Fetch` needs credentials on 2.x |
| pause | default; `kmgym_end` arrives at least 1 s after the start | same |
| request_basicauth_deprecated | default; `Authorization` header | same |
| request (core) | default; request arrives | same, but the dropped idle timeout is not exercised |
| request (plugin-fs) | default; JSON assertion passes | same |

- **Fetch control.** A hand-written `v2_good_auth.yaml`: the tool's output plus an `auth:` block. If it matches 1.3.52, missing credentials are the cause.
- **Limits, stated with the result.** `retry_scope` and `request` (core) run the flow but not the property the tool changed. They are listed as "ran, change not exercised" and are not counted as evidence that the change is safe. The pause length of `business_processes` is shortened.
- **Not in K1.** kv-store-purge, runif-task-attribute, taxi-trip-data and microservices-and-apis have a Schedule trigger and are sorted when K3 is built.
- **Flow outputs.** Each run starts with `?wait=true`. In the source of both versions that reply carries the flow outputs. (P)
- **Code.** `src/kmgym/k1.py`, cases in `corpus/k1/`, own workflow `k1.yml`. `probe.py` and `compare.py` are not changed, so K2 does not rerun.

**Details fixed while building the other 12 cases (2026-12-23, before their first run).**

- **Addresses.** Only the host of a public address changes, in every place it appears (in `guarded_ingest` also in the check and its message). `build` refuses a flow that would still call another site.
- **Pause.** The table says "at least 1 s after the start". That time also holds the server's own delays, so a skipped pause could pass. Instead we take the time from the moment the task entered `PAUSED` to the next request, and record "never paused" if it never did. `business_processes` gets the same check with 5 s.
- **Requests of the flow itself** carry no execution id. K1 runs one execution at a time, so they are counted for that one.
- **Fetch control.** On 2.x each `logs.Fetch` also writes its own INFO line ("Kestra URL: ...") to the execution it reads. The flow asserts exactly 2 INFO lines, so `v2_good_auth` may find 3 and fail, or change from run to run. If so, credentials alone do not repair the flow, and the control's failure is a finding about `fetch`, to be read in the logs before it is claimed.

**After the first full run (51164269824, 2 repeats), written before the second run.**

- **The `fetch` prediction was wrong.** Every `Fetch` task succeeded on 2.1.1 without credentials; only `assert` failed. Tool output: SUCCESS, FAILED. The control with credentials: FAILED, SUCCESS. Missing credentials are not the cause on this server setup. We did not check why none are needed.
- **New hypothesis.** On 2.x each `Fetch` writes an INFO line ("Kestra URL: ...") to the execution it reads. If that line is stored before the read, `fetch_info` counts 3 lines instead of 2.
- **New control.** `v2_good_tasks_id.yaml` replaces `v2_good_auth.yaml`: the tool's output plus `tasksId: [log_info, log_warn]` on both `Fetch` tasks, which leaves out Fetch's own line. Prediction: it always succeeds, and every failed run of the tool's output has `fetch_info.size` = 3. A count below 2 would mean the two log lines were not stored yet, which is another cause.
- **More evidence and repeats.** The raw record now keeps all log lines and all task runs with state and outputs. They are not compared. Every case runs 10 times instead of 2.
- **canceled_state** failed on 1.3.52 in both repeats, as predicted. It stays in for this run only, to record the error, and is then dropped at gate 1.

**After the second run (51166284665, 10 repeats), written before the third.**

- **fetch is still open.** Tool output: 9 SUCCESS, 1 FAILED, on `fetch_info.size == 2`. Control: 10 SUCCESS. 2.1.1 does not return task outputs with the execution, so the counted size was not recorded. 10 out of 10 is weak evidence: at a failure rate of 1 in 10 it happens by luck about 35% of the time.
- **Third run.** The task outputs are read with `POST /executions/{id}/actions/eval`, and `fetch` alone runs 50 more times per variant. The hypothesis holds only if every failed run of the tool's output has size 3, every passed run has size 2, and the control never has size 3. Any other count is reported as a different cause.
- **canceled_state is dropped at gate 1.** v1 failed on 1.3.52 in 10 of 10 repeats: `Unrecognized token 'CANCELED'` in the purge task. The tool's output succeeded in 10 of 10 on 2.1.1, but there is no working original to compare it with.

**Result (run 51168718138, 10 repeats, 60 for `fetch`).**

- 13 of 14 flows behave the same. `fetch` differs. See C11(b)-K1 in `paper/CLAIMS.md`.
- **The `fetch` hypothesis holds.** All 4 failed runs of the tool's output counted 3 lines, all 56 passed runs counted 2, and the control never counted 3 (60 runs).
- **Not predicted:** the original failed once in 60 runs on 1.3.52, with a count of 1. The flow was already fragile there, for another reason. We therefore claim a new cause, not a higher failure rate.
- **Later plugin versions may differ.** plugin-kestra#254 (merged 2026-12-17) makes these tasks fail when no credentials resolve. We did not test a version that has it.

## Amendment 11 (2026-12-23, approved by the user before building K3): K3 mechanics

Written after reading the 31 Schedule flows with only core or sink tasks and their tool output from CI run 50894621701, and `Schedule.java` / `TriggerScheduler.java` at v1.3.52 and v2.1.1. (P) marks what is assumed and is checked by the run, not by this text.

- **Count.** 31 flows, sorted as follows:

| group | n | flows |
|---|---|---|
| K3, trigger with conditions | 25 | see the predictions below |
| K3, no condition, but the tool changed the trigger | 1 | taxi-trip-data (the deprecated `backfill` property is removed) |
| moved to K1, only a task or an input changed | 3 | kv-store-purge, runif-task-attribute, microservices-and-apis |
| excluded, uses `secret()` | 1 | copy-flows-to-new-tenant |
| excluded, 2.1.1 refuses the output, with a warning; already counted in C11(a) | 1 | calendar-custom-date |

- **Near copies.** 9 of the 25 are in both example-blueprints and sanitychecks, so 16 distinct flows. Both counts are given.
- **Tasks.** All 26 have only `Log` tasks, replaced by the K2 recorder. The effect is one line per execution with the trigger date.
- **Change to Amendment 5: three windows instead of one.** The 200-tick limit would exclude the four frequent flows, among them both `TimeBetween` flows, where we expect a difference. Windows are fixed here, before any run, by cron only, except the last, which is placed on the condition's own `after` date:
  - daily or slower: 2025-12-01T00:00Z to 2026-02-01T00:00Z, as before (62 daily ticks);
  - `@hourly`: 2025-12-29T00:30Z to 2026-01-05T00:30Z (168 ticks, none on an edge);
  - `*/5` (one flow): 2025-12-31T20:02Z to 2026-01-01T04:02Z (96 ticks). The `before` date of this flow, 2026-06-30, is not tested.
- **Gate.** A control flow without a condition runs in each window and must give exactly 62, 168 and 96 on both versions, or K3 stops.
- **kestra#22366.** On 2.1.1 a backfill with `when` runs on past its end. Dates after the window are counted apart and named as this known bug, not as a fault of the tool. A flow is finished when its backfill is gone or a date past the end arrives, and no new date came for 20 s. It is then deleted, otherwise the `*/5` flow would run about 52,000 times.
- **Flows that never fire.** The two `DateTimeBetween` blueprints have `after` later than `before`, so no date can match. Each record carries the line `backfill finished`, so the comparison still has an effect. 0 against 0 is weak evidence and is listed apart.
- **Gate 1 and repeats.** Two repeats. A v1 flow whose repeats differ is dropped and recorded.

| cases (near copies in brackets) | 1.3.52 | tool output on 2.1.1 |
|---|---|---|
| dayweek MONDAY (x2), schedule_day_week_monday | 9 | 9 |
| not MONDAY (x2) | 53 | 53 |
| MONDAY or THURSDAY (x2) | 18 | 18 |
| last SATURDAY (x2) | 2 | 2 |
| first MONDAY: every-monday, Berlin time (x2); schedule_day_week_in_month | 2 | 2 |
| public holiday FR (x2), schedule_public_holiday | 2 | 2 |
| weekend (x2), schedule_weekend | 17 | 17 |
| datetimebetween (x2) | 0 | 0 |
| schedule_day_week, hourly, THURSDAY | 24 | 24 |
| schedule_date_range, every 5 minutes | 49 | 49 |
| taxi-trip-data, monthly | 2 | 2 |
| **schedule_workdays_not** | 43 | **62** (known, issue #75) |
| **timebetween, hourly (x2)** | 56 | **63** |

- **Why `TimeBetween` should differ.** 1.3.52 uses `isAfter`, so a tick at exactly 08:00 is outside the window. The tool writes `hourOfDay(...) >= 8`, which includes it: one extra run a day, with no warning. The tool's own migration guide gives the same `>=` form. Source reading only, not run yet. No existing issue found on 2026-12-23.
- **Hand-written controls.** `schedule_workdays_not/v2_good_not` (`not A and not B`) must give 43. `timebetween/v2_good_exclusive` leaves out 08:00 and must give 56 (P: the exact Pebble form).
- **The 3 flows moved to K1** are started by hand, with the K1 code. runif: `run_everything` true and false. microservices: server answers 200, and server unreachable (the Slack task is the changed part). kv-store-purge: one expired and one live key, compare which keys are left. Prediction: same for all three.
- **Code.** `src/kmgym/k3.py`, cases in `corpus/k3/`, own workflow `k3.yml`, starting from `drafts/kestra-migrate-not/live.py`. `probe.py` and `compare.py` do not change.
- **Control corrected after run 51317244694, before the next run.** `timebetween/v2_good_exclusive` gave 35 dates, not 56. The fault is in our control: Kestra's `number('INT')` reads a leading zero as octal, so `080000` and `090000` (local time) cannot be parsed. Those two ticks a day became FAILED executions, and the ticks at 10:00 and 16:00 local time were lost, because 2.1.1 also evaluates the neighbouring dates and then fails with a NullPointerException (kestra#23638, already fixed upstream). The control now uses `date('1HHmmss')` and compares with 1080000 and 1170000. Windows and predictions are unchanged.
- **Harness changed after run 51343280959, before the next run.** `kv_store_purge` failed on both versions with "The namespace 'company' does not exist": the flow purges `system` and `company`, and OSS lists only namespaces that hold a flow. The harness now saves a flow that never runs in `company` and deletes it with the case. The run was green, so gate 1 now also fails when no repeat of a v1 run reaches the end task. The prediction is unchanged: same on both, with the end task sending `purged=1 live=yes`.
- **Harness changed after run 51317244694, before the next run.** The 1.3.52 half of that run failed, so none of it is evidence. With 12 flows on one server a tick took 7 to 8 s, and several backfills passed the 900 s limit. Then deleting a flow hit a lock timeout in the embedded database and the server shut down. An earlier run with 8 flows took 1 s per tick; there, all flows were registered before the first backfill and none was deleted. K3 now does the same: 8 servers per version, at most 8 flows on each, and on 1.3.52 the flows are deleted when all backfills are over. On 2.1.1 each flow is still deleted when it is finished, because of kestra#22366. Which of the differences caused the slowness was not tested. Windows, predictions and gates are unchanged.
- **Time limit raised after run 51322510939, before the next run.** 53 of the 54 variants gave the predicted number of dates in both repeats and all control flows fired on every tick. The run still failed, so it is not evidence: `schedule_date_range` on 1.3.52 had 32 of 49 dates when the 900 s limit was reached. The server log shows about 160 s for the first matching date of each repeat, then about 7 s per date, one date at a time for the whole server. This fits `Schedule.java` at v1.3.52, which looks for the previous matching date by going back up to 10 years, one cron tick at a time; for `*/5` that is about a million condition checks (source reading and log times, not profiled). At this pace both repeats need about 1150 s, so the limit is now 1500 s and the CI job limit 40 minutes. The same flow was also on the slow server of run 51317244694, so it, and not the number of flows, may have been the cause there. Windows, predictions and gates are unchanged.
- **Result, run 51326006321 (green).** All 54 variants gave the predicted number of dates and `TimeBetween` differs as predicted. Not predicted: `every_monday` (x2) and `taxi_trip_data` fire on the right dates but render `trigger.date` differently on 2.1.1. See C11(b)-K3 in `paper/CLAIMS.md`.
- **Result of the 3 flows moved to K1, run 51359309258.** Same on both versions in 10 of 10 repeats, as predicted. The end task of `kv_store_purge` sent `purged=1 live=yes` on both. Its compare job was first refused by GitHub billing; the rerun on 2026-12-25 is green. See C11(b)-K1 in `paper/CLAIMS.md`.

## Amendment 12 (2026-12-23, approved by the user before building K4): K4 mechanics
One flow: `original-condition-flows/webhook_expression_condition.yaml`. The tool moves its `Expression` condition to `when`.
- **Calls**, in this order, same on both versions, 5 repeats: body `{"hello":"world"}`; `{"hello":"other"}`; `{}` (key missing); no body; `{"hello":"world"}` with a wrong key. `POST /executions/webhook/{namespace}/{flowId}/{key}`; check the path on both tags before building.
- **Recorded per call:** HTTP status, number of executions started, end state, and the recorder call of an appended end task.
- **Prediction, before the first run:** only the first call starts an execution, on both versions. The HTTP status for a call that does not match may differ; it is recorded and reported, not graded as an effect.
- **Control:** the same flow without a condition must start on every call with the right key.
- **Code:** `src/kmgym/k4.py`, `corpus/k4/`, own workflow, reusing probe and the K1 recorder.
- **Read from source before the first run.** The path is the same at v1.3.52 and v2.1.1. For a call that does not match, `Webhook.java` answers 409 on 1.3.52 and 204 on 2.1.1.
- **Harness.** After each call the flow's executions are listed until the new one ends, or for 10 s if none starts. A 404 with the right key is a harness fault, not a result.
- **Result, run 51359736616.** As predicted: on both versions only the matching call starts an execution, in 5 of 5 repeats, and the control starts on all four calls with the right key. A call that does not match gets 409 on 1.3.52 and 204 on 2.1.1. Its compare job was first refused by GitHub billing; the rerun on 2026-12-25 is green. See C11(b)-K4 in `paper/CLAIMS.md`.
