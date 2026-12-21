# Paper outline (working draft)

Working title: Validated is not equivalent: grading workflow migrations by their effects on real servers.

Each section may cite only claims from `CLAIMS.md` with status `proven` or `supported`, with n stated.

1. **Problem.** Workflow engines change their DSL between major versions. A migrated flow that validates and ends `SUCCESS` can still do something different (C1).
2. **Method.** Run the original on the old server and the migration on the new one; record outside effects through an HTTP recorder; compare save status, end state, effects and their order across repeats. Known version changes are pinned explicitly.
3. **Which checks matter.** Grader ablation (C2 to C4) and mutation analysis (C5).
4. **Related work.** Code-migration benchmarks that run code; workflow generation run on real platforms; the gap (C7).
5. **Limits.** Few hand-written cases, one engine, one version jump, effects-only grading can be gamed by hard-coding effects.
6. **Next.** More cases from real flows, model baselines, other engines.

Not started: writing. C1 to C5 and C8 are `proven`; the first draft waits for more cases (see the gaps in `CLAIMS.md`).
