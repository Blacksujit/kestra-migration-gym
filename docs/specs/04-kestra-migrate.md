# Spec 04: test kestra-migrate by running what it produces

Status: draft, awaiting the user's approval (2026-12-21).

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
