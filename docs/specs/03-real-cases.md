# Spec 03: cases from real migrations

Status: approved for build (2026-12-21).

## Question

Do real Kestra 1.3 flows, when migrated the documented way and the naive way, behave differently on 2.1.1 even though both versions save and end in the same state? Of the sampled flows that use a construct that changed in 2.x, how many have a naive migration like that?

## Why

All 4 current cases were written by us to show a known change. 2 of their 4 bad variants trace to upstream reports (`cases/PROVENANCE.md`). A paper needs cases that come from flows people actually wrote, and a count with a denominator, not a hand-picked set.

## Claims to test

- **C9** (new) Of N sampled real 1.3 flows that use a construct changed in 2.x, k have a naive migration that 2.1.1 saves and runs to the same end state as 1.3, but with different external effects. Report k/N with the exclusions. Any value of k is a result, k = 0 included.
- **C10** (new) Of the sampled flows that Kestra's own blueprint migration (#265, #277) changed, how many does the grader accept? Every rejection is checked by hand against the guide before it is reported. It is reported upstream only after the user approves.
- **C1**: n grows from 4 cases to 4 + the new ones.
- **C2 to C4**: rerun the ablation (`src/kmgym/ablation.py`) on the new run and update the counts. The ablation code does not change.

## Sampling rule (fixed before any case is mined)

1. Source: `kestra-io/blueprints` at commit `f4973437f402c055ce87f81e7d202a14c54b9370` (2026-08-28). It is the last commit before Kestra migrated the blueprints to 2.0 in [blueprints#265](https://github.com/kestra-io/blueprints/pull/265) and [#277](https://github.com/kestra-io/blueprints/pull/277), both merged 2026-09-07, the day of the v2.0.0 release. It was chosen before mining, replacing the 2025-12-31 commit first proposed, because it holds every 1.x-era flow.
2. Changed constructs: the list in `kestra-io/agent-skills` at commit `1366d3cda23092cd28c8b2cd7370eba148e65912`, `skills/upgrading-instances/references/` (`foreach-to-loop.md`, `removed-constructs.md`, `plugin-defaults.md`, `trigger-conditions.md`) and the guide under `kestra.io/docs/migration-guide/v2.0.0/`. Record the date the guide was read.
3. Selection: every blueprint flow whose YAML uses at least one changed construct, found by a script (`scripts/sample_blueprints.py`) that reads the pinned tree through `gh api` and writes `cases/SAMPLE.md`. It records each selected path, its construct and its outcome. Nothing is picked by hand.
4. Exclusions are allowed only for these reasons, each written in `SAMPLE.md`: needs a secret or a paid service with no recorder stand-in; needs a plugin that is missing from either test image; is not a runnable flow (template, fragment). Every other selected flow becomes a case or a recorded failure.
5. If more than 15 flows are selected, take a seeded random 15 (seed recorded) and keep the rest listed as not run.

## Building a case

- `v1.yaml`: the blueprint, adapted only to run in CI. An external call (Slack, email, a database, an HTTP API) becomes an `http.Request` to the recorder (`http://localhost:9000/e?m=...`) that carries the same payload. Inputs get defaults. The adaptation is written as a unified diff in `cases/<name>/ADAPTATION.diff`. No other change is allowed.
- `v2_good.yaml`: the migration the guide or the agent-skills reference documents, with the reference and section cited in `PROVENANCE.md`.
- `v2_bad_naive.yaml`: the smallest change that makes 2.1.1 save the flow, made by the same rules for every case: rename the removed type to its 2.x replacement, rename expressions (`taskrun.value` to `item.value`, etc.), and add nothing else. Each rule comes from the guide. This is the variant C9 counts.
- `v2_upstream.yaml`: the same blueprint at commit `da4f83501129db3f6e7328c81b95e47b14b4ac24` (after #265 and #277). This is the migration Kestra's maintainers made, with the same adaptation applied. It is graded like any other variant but is not labelled good or bad in advance: its verdict is a result (claim C10). If the blueprint was removed or renamed in that commit, record that in `SAMPLE.md`.
- More `v2_bad_*` variants only when an issue, PR or guide warning documents that mistake (with a link). Never invented.
- One row per case in `cases/PROVENANCE.md`: blueprint path and commit, adaptation diff, sources for good and bad.

## Gates

A case is admitted only if all of these hold:
1. `v1` saves and runs on real 1.3.52 to the same end state, with the same effects, in every repeat (the reference is deterministic). If it does not, record it in `SAMPLE.md` as "unstable on 1.3" and drop it.
2. `v1` records at least one effect.
3. `v2_good` passes the full grader on real 2.1.1. If it fails, that is a finding: record it, keep the case and check whether a pinned known change explains it (as with kestra#22705). Never fix it by editing the grader.
4. A CI run id records the result in `results/<date>_run<id>/`. Nothing is edited by hand.

## Experiment

- One CI probe run over all cases (old and new), committed raw.
- `ablation.py` on the new run: G0 to G4 counts for each case.
- C9: k/N from `SAMPLE.md` and the run, computed by a function with a test, not counted by hand.

## Evidence

A short section in notebook 02, or notebook 03 if it would change notebook 02's story. It shows the sample table, the C9 count with n, the updated ablation table, and an `assert` per number. Replay only.

## CI budget

`probe.py` runs every case. The probe job has a 20-minute timeout. Measure the job time after each batch of 3 cases. If it goes past 12 minutes, split the cases across a job matrix before adding more. Do not raise the timeout.

## Out of scope

Model baselines (spec 04), the systematic related-work search, cover image. Claims about flows outside the blueprint sample: blueprints are examples, not production flows. This limit is stated next to C9.

## Delegation

Sampling script, adaptation and drafts: a Sonnet subagent in a worktree, from `drafts/cc-brief-07-real-cases.md`. I check each provenance link and adaptation diff myself before CI runs.

## Amendment 1 (2026-12-21): blueprints gave no cases; sample migration issues instead

**Blueprint result (recorded as a negative result, not dropped).** `scripts/sample_blueprints.py` scanned 690 blueprint flows. 288 use a changed construct, 232 need a secret or service with no recorder stand-in, and 53 were held for review. Only 3 were selected, and all 3 were excluded at adaptation (`cases/SAMPLE.md`). The held flows were also checked by hand. The ForEach ones with scripts only print or write temp files, so they would fail gate 2 (no external effect) even with every plugin present. A one-off CI run (50800838912) showed that a script task runs on both images only when the Docker socket is mounted. So with the gym's current observation (recorder calls only), 0 of the 288 blueprints are testable. Blueprints are demos: they either call real services or only print. This limit is stated next to any claim built on cases.

**New source (rule fixed before any issue is read).**
1. Pool: issues in `kestra-io/kestra` and `kestra-io/agent-skills`, created on or after 2026-09-07 (the v2.0.0 release), that match the GitHub search `migration` or `upgrade` or `migrate`. The issues are listed by `gh api search/issues` on the mining date, and the date and totals are recorded.
2. Mechanical filter: the body or a comment contains a YAML block with a top-level `tasks:` key.
3. Classification by hand, written per issue in `cases/SAMPLE_ISSUES.md`. An issue is in if both hold: (a) it reports a flow that behaved differently, failed, or needed a change when moved from 1.x to 2.x; (b) the flow can be rebuilt from the issue text without inventing tasks. Every other issue gets a reason. Issues already behind a case (agent-skills#68, #80) are counted and marked `already a case`.
4. Cases follow "Building a case" above. `v2_bad_*` is the migration the reporter says broke (it is documented by the issue itself). `v2_good` is the fix from the maintainers' reply or the guide; if there is none, the case has no good variant and says so. The adaptation rules and gates are unchanged.
5. C9 becomes: of the N in-scope issues that pass the gates, k have a broken migration that 2.1.1 saves and runs to the same end state as 1.3 with different effects. The denominator is issues, and the limit is stated: these are reported problems, a sample biased toward failures, not a rate over all migrations. C10 (blueprint upstream migrations) is dropped for now, with the reason above.
