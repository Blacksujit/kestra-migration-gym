# Validated is not equivalent: grading workflow migrations by their recorded effects on real servers

Sujit Nirmal. Version 2, December 2026. Code and data: <https://github.com/Blacksujit/kestra-migration-gym>

Marks such as [C1] point to rows of the claims ledger, [`CLAIMS.md`](CLAIMS.md). Each row holds the evidence, the CI run, the sample size and the limits of one claim.

## Abstract

When a workflow engine changes its language between major versions, users have to migrate their workflows. The usual checks are that the new version accepts the migrated file and that a run ends in success. We show that both can hold while the workflow does something different. We built a harness that runs the original workflow on the old server and the migrated one on the new server, records the calls each makes to the outside, and compares the calls, their order and the end state. We apply it to Kestra 1.3.52 and 2.1.1.

On four broken and five correct migrations, checking only that the new version accepts the flow catches none of the four broken ones. Adding the end state catches one, and adding the recorded calls and their order catches all four. We then ran the output of Kestra's official migration tool on the tool's own test flows. Of 80 flows, 53 behaved like the originals and 27 did not: behaviour was the same for 16 of 17 flows started by hand, 16 of 36 flows with a Flow trigger, 20 of 26 scheduled flows, and the one webhook flow. The 20 flows with a Flow trigger that differ were saved but never started. We traced most of the differences to a small number of causes. One was already known to the maintainers. We reported three others and an operator precedence change. A separate error in Kestra's own migration instructions for coding agents was fixed after our report. The flows are the maintainers' test flows, so these counts are not a failure rate for user workflows. In the one flow we took from a real upgrade, the tool's output also never started, without a warning.

## 1. Problem

A workflow engine runs flows: files that list tasks, their order and the events that start them. Flows send messages, move files and start jobs, so what matters about a flow is what it does outside the engine.

Kestra 2.x renames and restructures parts of its flow language. `ForEach` becomes `Loop`, trigger `conditions` become a `when` expression, and some defaults change. A flow must be rewritten by hand, by a tool, or by a coding agent. Two signals then suggest that the rewrite is right: 2.x saves the flow, and a run ends `SUCCESS`.

Neither signal says that the flow still does the same thing. In one of our cases, a three-level nested loop was migrated with the mapping given in Kestra's own agent skill. Kestra 2.1.1 accepted it and ran it to `SUCCESS`, but the two outer loop values were swapped in every call [C8]:

| | end state | calls |
|---|---|---|
| original on 1.3.52 | `SUCCESS` | `A-m1-x` `A-m1-y` `A-m2-x` `A-m2-y` ... |
| migrated on 2.1.1 | `SUCCESS` | `m1-A-x` `m1-A-y` `m2-A-x` `m2-A-y` ... |

We ask three questions:

1. Which checks does a grader need to tell correct migrations from broken ones?
2. What does the official migration tool change in the behaviour of flows, and why?
3. Does such a change also occur in a flow from a real upgrade?

This paper contributes:

- a harness that runs both versions of a flow on real servers and compares their recorded effects (section 2);
- a test of which checks matter, on nine migrations and by mutation of the grader (section 3);
- a study of the official tool on its own test flows, with the cause of most differences, and of one flow from a real upgrade (section 4);
- a record of what failed on the way, in our approach and in our harness, and what we changed (section 5).

## 2. Method

![The original flow is migrated, outside services are replaced by recorder calls in both versions, each version runs on its own Kestra server, and the grader compares the recorded runs.](figures/figure1.png)

**Figure 1.** The harness. Both versions run on real servers, several times each, and only the records reach the grader.

### 2.1 Running and recording

Each flow runs on a real Kestra server, started from the public Docker image in a CI job: 1.3.52 for the original and 2.1.1 for the migration. A small HTTP server, the recorder, runs next to it. Tasks that would call an outside service are replaced by calls to the recorder. The replacement is made after the migration tool has run, and in the same way in both versions, so the tool sees the original flow. Each replacement in the tool's test flows is stored as a diff next to the flow.

We compare calls to the recorder, not Kestra's logs or API output, because the log and API formats differ between the two versions.

For each run we store whether the server saved the flow, the end state, and the recorded calls in order of arrival.

### 2.2 Comparing

The original's runs are the reference. A migration counts as the same when, in every repeat:

1. the new server saves it;
2. it ends in the reference state, or in a different state that we have pinned by name as a known version change;
3. it makes the same calls in the same order.

This is a statement about the tested runs, not a proof that the two flows are equivalent.

The reference is checked too. If its repeats disagree, or if it made no calls, the case is not graded as a pass. An error in the harness is reported as an error, never as a difference. A run that hits the time limit gives no result.

Algorithm 1 gives the core of the procedure. A run record `r` holds `saved`, `state` and `calls`, where `calls` is an ordered list. `O` holds the records of the original and `M` those of the migration.

```
Algorithm 1: grade a migration by its recorded effects
input:  O, M    run records of the original and of the migration
        pin     the end state of a known version change, or none
output: same, different or not gradable

1  if any record in O or M is malformed, a harness error
   or cut off by the time limit:                         return not gradable
2  if the records in O differ in state or calls:            return not gradable
3  ref = O[1]
4  if ref.calls is empty:                                   return not gradable
5  want = pin if there is one, else ref.state
6  if M is empty:                                           return different
7  for each r in M:
8      if not r.saved or r.state != want:                   return different
9      if r.calls != ref.calls (as ordered lists):          return different
10 return same
```

Flows started by another flow get one more check: a run that should not start the flow must not start it, on either version.

There is one pinned change. Neither of the two migrations we tried for `allowFailure` inside a loop keeps the 1.3 end state `WARNING`; both end `SUCCESS` [C6].

### 2.3 Flows started by events

Many flows are started by an event, so we also test whether they start when they should, and only then.

- **Flow triggers** start a flow when another flow finishes. Each case gets one upstream run that should start it and one that should not. If the second starts the original, the case is not graded.
- **Schedules** are tested by backfill: the server replays a fixed past window and we record the date of each run. Windows were fixed before any run. A control flow without a condition must fire on every tick of its window.
- **Webhooks** are called with a matching body, a different value, a missing key, no body, and a wrong webhook key.

### 2.4 The evaluations

| evaluation | question | data | runs of each | measure |
|---|---|---|---|---|
| grader ablation (3.1) | which checks separate good from broken? | 9 migrations of 4 flows | 2 | broken caught, correct rejected |
| grader mutation (3.2) | is every check needed? | 13 weakened graders | 1 | weakened graders detected |
| validation (4.1) | does validation find what the tool misses? | 126 flows rewritten by the tool | 1 | rejected without a warning |
| started by hand (4.2) | same behaviour? | 17 flows | at least 10, one flow 120 over two CI runs | calls, order, end state |
| Flow trigger (4.2) | does it start when it should, and only then? | 36 flows | 2 | started or not, message text |
| schedule (4.2) | same dates, same text? | 26 flows | 2 | dates and text |
| webhook (4.2) | same calls accepted? | 1 flow, 5 kinds of call | 5 | started or not |
| one real upgrade (4.2) | does it start when it should, and only then? | 1 flow, 2 migrations | 2 | started or not |
| operators (4.3) | same value? | 17 expressions | 1 | rendered value |

### 2.5 Keeping the results honest

Predictions for the schedule, webhook and operator tests, the flows started by hand and the flow from a real upgrade were written down before the first run. For the Flow triggers, the validation counts and the count of flows that can be saved, there was no written prediction. Wrong predictions and dropped cases are recorded in the repository. Raw records are committed, and tests recompute the published counts from them.

Runs in which the harness failed are not used as evidence. Section 5 lists them.

### 2.6 Use of AI tools

An AI coding assistant (Claude Code, Anthropic) was used throughout this study. It searched for and screened related work, proposed cases and specifications, wrote most of the harness and test code, started runs, helped to read the results, drafted the text and checked its numbers against the ledger. The author made the architectural decisions and chose the approaches, often between alternatives that the assistant proposed, and is responsible for the content.

No language model takes part in the grading: verdicts come from a deterministic program. This, the predictions, the ledger and the automated tests limit the effect of wrong output. They do not protect against a badly chosen case, or a wrong idea shared by the specification and the code.

## 3. Which checks matter

### 3.1 Adding one check at a time

We used four original flows, with four broken and five correct migrations. Two broken migrations come from upstream reports: the loop mapping above, and a `ForEach` renamed to `Loop` without the setting that keeps it sequential. We wrote the other two: a lost plugin default and a dropped failure guard. Each variant ran twice.

We graded the same recorded runs with five graders, each stricter than the one before [C2, C3, C4]:

| grader | bad caught | good wrongly rejected |
|---|---|---|
| G0 | 0/4 | 0/5 |
| G1 | 1/4 | 2/5 |
| G2 | 1/4 | 0/5 |
| G3 | 3/4 | 0/5 |
| G4 | 4/4 | 0/5 |

- G0 asks only whether 2.x saves the flow.
- G1 adds the end state.
- G2 is G1 with the pinned state change.
- G3 adds the calls, in any order.
- G4 adds the order of the calls. This is the grader we use.

Three of the four broken migrations are saved, end in the same state as the original, and make different calls [C1]. Only G4 catches the loop that lost its sequential setting: it makes the right calls in the wrong order. Checking the end state without the pinned change is worse than it looks, because it rejects two correct migrations.

In one case (`allow_failure`) we changed our own labels after seeing results: a migration first labelled correct was relabelled broken and then correct again, and we pinned the change of end state from `WARNING` to `SUCCESS`. The result that an end-state check rejects two correct migrations depends on that decision [C3].

### 3.2 Removing one check at a time

We also removed each check from the grader in turn, thirteen in total, and ran a set of attack tests against each weakened version. The tests imitate wrong or malformed results, such as missing calls, swapped order, or one bad repeat among good ones. Every one of the thirteen weakened graders failed at least one test [C5]. We wrote the attacks by hand, so this shows that each check does some work, not that the grader cannot be fooled.

## 4. The official migration tool

### 4.1 Flows

Kestra provides a migration tool, `kestra-migrate`. We tested release 2.6.14 on the test flows in its repository, at commit `afd42ea`. Of 413 files, the tool rewrites 126.

We first checked validation alone. Of the 126 rewritten flows, 2.1.1 accepts 105 and rejects 17, and 4 were left out because their originals are already invalid on our 1.3.52 server. The tool itself warns about all 17 rejected flows [C11(a)]. So on these flows, validation told us nothing that the tool had not already said.

We also sent the original flows to 2.1.1 without migrating them. For 108 of the 122 flows that the tool rewrites and that save on 1.3.52, the original cannot be saved on 2.1.1. The step that changes only the engine does not exist for them [C16].

We then ran the flows we could test with a recorder. Flows that need a real outside service were left out. Every exclusion in the groups below is listed with its reason in the repository.

![Of 413 test flows the tool rewrites 126. Check 1: 105 accepted, 17 rejected, 4 left out. Check 2, same behaviour: 16 of 17 started by hand, 16 of 36 with a Flow trigger, 20 of 26 on a schedule, 1 of 1 by webhook.](figures/figure2.png)

**Figure 2.** What happened to the tool's test flows. The first check finds nothing that the tool had not warned about. The second finds the differences explained below.

### 4.2 Results

| how the flow starts | tested | same behaviour | claim |
|---|---|---|---|
| by hand | 17 | 16 | [C11(b)-K1] |
| Flow trigger | 36 | 16 | [C11(b)-K2] |
| schedule | 26 | 20 | [C11(b)-K3] |
| webhook | 1 | 1 | [C11(b)-K4] |

Many of these flows are close copies of each other, so causes say more than counts.

**Flow triggers that never fire (20 flows).** For 18 flows the cause is a bug that the maintainers already knew. With the output of their open fix, all 18 behave as on 1.3.52. We had used this bug beforehand to check that the harness can see a known failure [C12]. For the other 2, near-copies of each other, the tool moves the filter `states: [RUNNING]` from the trigger into a nested entry. The default filter on the trigger then removes `RUNNING`, and the flow never starts. The tool prints no warning. Putting the filter back on the trigger fixes it [C11(b)-K2]. We reported this as [#73](https://github.com/kestra-io/kestra2-flow-migration/issues/73) and proposed a fix in [#74](https://github.com/kestra-io/kestra2-flow-migration/pull/74).

**Schedules that run too often (3 flows).** Two near-copies use `TimeBetween`. The tool writes `>=` where 1.3.52 leaves out the exact start time, giving 63 runs instead of 56 in our window ([#76](https://github.com/kestra-io/kestra2-flow-migration/issues/76)). One flow uses `Not` with two conditions, and the migrated version ran on 62 dates instead of 43 ([#75](https://github.com/kestra-io/kestra2-flow-migration/issues/75)). The tool warns about neither. A corrected expression restores the original dates in both cases [C11(b)-K3].

**Schedules that send different text (3 flows).** Two near-copies print the trigger date with microseconds on 2.1.1; we did not establish why. The third builds a wrong file address, because of the operator change below [C11(b)-K3].

**A flow that sometimes counts its own log line (1 flow).** This flow reads its own logs and expects exactly two lines. On 2.1.1 the log-reading task first writes a line of its own, and sometimes counts it: 8 of 120 runs failed for this reason. With the task limited to the two intended log sources, 0 of 120 did. The original is not fully stable either: 1 of 120 runs on 1.3.52 counted one line and failed [C11(b)-K1].

**Webhook.** The migrated flow starts for the same calls as the original. A call that does not match is answered with status 409 on 1.3.52 and 204 on 2.1.1. This comes from Kestra, not from the tool, and we do not count it as a difference [C11(b)-K4].

**One flow from a real upgrade.** Outside the tool's test flows, we took one flow that its author had upgraded by hand. It starts after another flow, if an output of that flow is `'true'`. The author's version starts in the same cases as the original. The tool's version never starts: it copies `trigger.outputs` into the new condition, where 2.x expects `execution.outputs`, and prints no warning. We predicted this before the run [C15]. This is one flow, not a rate.

### 4.3 An operator that changed meaning

Kestra 2.x reads `a ?? b | f` as `a ?? (b | f)`, while 1.3.52 reads it as `(a ?? b) | f`. When `a` exists, the filter `f` is applied on 1.3.52 and skipped on 2.x. The flow saves and succeeds on both. `~` and `+` are affected in the same way. Brackets around `a ?? b` give the 1.3.52 value on both versions.

The tool leaves such expressions unchanged. Four of its test flows contain one, and it calls three of them compatible with 2.x [C14]. We reported this as [#77](https://github.com/kestra-io/kestra2-flow-migration/issues/77).

### 4.4 What happened upstream

The loop mapping in the agent skill was fixed by the maintainers after our report ([agent-skills#80](https://github.com/kestra-io/agent-skills/issues/80), [#81](https://github.com/kestra-io/agent-skills/pull/81)) [C8]. A Kestra maintainer reproduced #73 on 1.3.52 and 2.1.1 and agreed with the direction of the fix. As of 29 December 2026, pull request #74 has not been reviewed, and issues #75, #76 and #77 are open without a reply, so those three findings are not confirmed by the maintainers.

### 4.5 What we looked for and did not find

- We searched 690 public Kestra example flows for more test cases. 288 use a construct that changed, but none can be tested with a recorder alone: they call real services or only print.
- We searched 122 issues in two Kestra repositories. None gave a new case. Public reports of migration mistakes are rare, so we cannot show from issues that users ask for such a grader.
- The migration guide describes a change in how parallel tasks react to a failure. In our test flows both versions gave the same recorded result.

### 4.6 How this can be used

- **Teams that upgrade Kestra.** The causes above are a list of things to look for: Flow triggers that filter on state, `TimeBetween` and `Not` conditions, and `??` followed by a filter. A trigger that silently stops firing is the costly case, because no failed run points to it. In our tests this hit failure alerts: an alert that never fires looks the same as a week without failures.
- **Maintainers of the migration tool.** The runs repeat in CI, so the harness can show whether a fix restores the 1.3 behaviour. It did so for the maintainers' open fix, for 18 of 18 flows [C11(b)-K2].
- **People who evaluate coding agents.** The grader gives a verdict from behaviour, without a reference solution to compare text with.

This is not a finished product. A user's own flow has to be adapted by hand, so that its outside calls go to the recorder, and nobody outside this project has yet used the harness on their own flows, as far as we know.

### 4.7 Migrations written by language models

We gave 33 flows to two models, Claude Sonnet 5.6 and Claude Haiku 5.5, with no text, with the vendor's migration guide, or with the vendor's skill for coding agents. The two texts disagree on how a Flow trigger reads the namespace and the outputs of the upstream flow. On the 9 flows that use one of these, named before the run, 54 of 54 answers with the skill were saved by 2.1.1 and never started, and 54 of 54 with the guide behaved like the original [C17].

With only the two rows of the skill corrected, 47 of 54 answers behaved like the original. We had predicted that no flow would fail. That held for Sonnet and failed for Haiku, where 7 of 27 answers never started. Six of these use a name that another sentence of the skill still lists. We then tested that sentence, with a prediction written before the calls. Haiku answered again with it left as it was (7 of 27 never started) and with it corrected (0 of 27) [C18].

The models had no tools, no server and no access to the documentation server that the skill tells an agent to use.

## 5. What failed, and what we changed

### 5.1 Finding test cases

We tried four sources before we had enough cases:

| approach | result | what we did next |
|---|---|---|
| write cases by hand, from upstream reports and our own ideas | 4 flows, 9 migrations | enough to test the grader, too few to say anything about a tool |
| search 690 public example flows | 288 use a changed construct, 0 can be tested with a recorder alone | recorded as a negative result |
| search 122 public issues | 0 new cases | recorded as a negative result |
| use the migration tool's own test flows | 126 rewritten flows | the study in section 4 |

### 5.2 The harness

A harness that runs real servers can produce differences of its own. These did. Most would have looked like a finding, and one hid a test that showed nothing:

| what we saw | cause | what we changed |
|---|---|---|
| a trigger was missed in the first run on a fresh server | the flow was saved just before the server's executor had started; the API already answered | run one plain flow to its end before saving any case |
| the first event came about 40 ms after the flow was saved | a trigger that is not registered yet cannot fire, so "did not fire" proved nothing | wait 10 s after saving; the earlier negative results are not used |
| a search reported one execution but returned an empty list | most likely an index that lagged behind; not reproduced on its own | repeat the search up to 5 times, then report a harness error, never "did not fire" |
| schedule runs hit the time limit, then the server shut down | very slow ticks on 1.3.52, whose cause we did not isolate, then a database lock timeout while deleting a flow | at most 8 flows per server, delete at the end on 1.3.52, a longer limit |
| a flow failed on both versions and the job still passed | a namespace that the flow needs did not exist | create it, and fail the job when an original never reaches its end |
| our own corrected schedule gave 35 dates instead of 56 | Kestra reads a number with a leading zero as octal | rewrite the expression in our control; predictions unchanged |

The first two rows changed how we read every trigger result. "It did not fire" is evidence only when the server was ready, the trigger was registered, and a run that should fire it was tried.

### 5.3 Our own predictions

- We expected the log-reading flow to fail on 2.1.1 because of missing credentials, as the tool's warning suggests. That was wrong. It fails because it sometimes counts its own log line [C11(b)-K1].
- We expected a difference in how parallel tasks react to a failure, because the migration guide describes one. Both versions gave the same recorded result, so we removed the cases.
- All schedule date counts came out as predicted, but we did not foresee the three flows that send different text [C11(b)-K3].

### 5.4 Still unsolved

One trigger flow missed one of two repeats on 2.1.1, before we added the wait. It then fired in 12 of 12 extra runs, 6 of them without the wait. So the wait does not explain the miss, and we do not know the cause [C11(b)-K2].

## 6. Related work

We searched arXiv and OpenAlex with eight queries, under a protocol fixed beforehand, and screened 813 records. We found no published work that grades the migration of a workflow by running the old and the new version and comparing recorded outside effects together with their order and the end state [C7].

This is a weak "not found". The queries returned only 2 of 5 papers we already knew, 15 of the 47 papers due for full reading could not be obtained, and 25 were searched by keyword only. A language model did the screening.

**Running old and new and comparing something is not new.** Zhu et al. [14] run two versions of an application on the same requests and compare the responses and the database states. Gulzar et al. [15] study how differential testing is used at Google. Godefroid et al. [16] compare the responses of 17 versions of Azure networking APIs and find 14 regressions. They change the client or the service, one at a time, and advise against comparing old with old to new with new directly. They consider versions that are meant to be compatible. For most flows that the tool rewrites, the old flow cannot be saved on the new engine [C16], so only the direct comparison is left. Our search missed all three; we found them later. da Gião et al. [1] migrate CircleCI pipelines to GitHub Actions, run both, and compare cleaned logs and artifacts on five projects. Kukkuhalli [2] compares the output data of Ab Initio pipelines and their Spark versions. Soveizi et al. [3] turn scientific programs into workflows and compare output files for two applications. Saito et al. [4] replay customer queries on two versions of a query engine and compare checksums of the results. The idea of comparing the sequence of writes also exists: Josey and Poosala [5] propose it for dependency upgrades, as a design that they have not yet tested.

**Known techniques we build on.** Running two versions on the same input and comparing them is differential testing [12]. Removing parts of a program to see whether the tests notice is mutation analysis [13]. We did not invent either. We apply them to migrated workflows and to the grader itself.

**Code migration benchmarks run the code.** SWE Refactor Bench [6] is the closest: it records the behaviour of the original repository and checks the migrated one against it. T2J-Bench [7] compares migrated programs with outputs frozen from the original. RepoMod-Bench [8] runs hidden tests that pass on the original. MigrationBench [9] relies on builds and tests. CodePivot [10] uses output comparison as a training reward.

**Workflow generation.** Chat2Workflow [11] imports generated workflows into a real platform and runs them, but there is no earlier version to compare with.

**Upgrades.** Zhang et al. [17] study 123 upgrade failures in distributed systems, most with symptoms that are easy to see. We look at failures without such symptoms. Maraschi and Collina [18] predict whether a workflow run that is already in flight may continue on new code, without executing it. We test fresh runs of a finished rewrite, so the two complement each other.

What we add is the combination, for workflows: outside effects, their order and the end state, compared automatically over repeated runs on both real servers.

## 7. Limits

- **One engine, one version jump.** We tested only Kestra 1.3.52 to 2.1.1.
- **Almost no user flows.** Except for one [C15], the flows in section 4 are the maintainers' test flows, chosen by them to exercise the tool. The counts are not a failure rate.
- **Few hand-made cases.** Section 3 shows that such failures exist and that the checks can catch them. Four broken migrations cannot show how common they are, and two of the four are our own inventions.
- **Replaced tasks.** Tasks that call real services become recorder calls. Errors inside those tasks are not seen.
- **Effects only.** A difference that causes no recorded call, no change in order and no change of end state is missed. The webhook status is an example that we recorded but do not grade.
- **The grader can be gamed.** A flow that hard-codes the expected calls passes. In a case without a pinned state, a record copied from 1.3 cannot be told apart from a real 2.x run. This matters if the grader is used to score or train models.
- **Few repeats.** Trigger and schedule cases ran twice per version. One missed trigger remains unexplained (section 5.4).

## 8. Reproducing the results

The stored records can be graded again with Python 3.10 or newer, without Docker:

```
git clone https://github.com/Blacksujit/kestra-migration-gym
cd kestra-migration-gym
pip install -e .
python -m kmgym.compare results/2026-12-21_run50784414100/v1.json results/2026-12-21_run50784414100/v2.json
python -m kmgym.ablation results/2026-12-21_run50784414100/v1.json results/2026-12-21_run50784414100/v2.json
```

Live runs use the workflows in `.github/workflows/`, on the images `kestra/kestra:v1.3.52` and `kestra/kestra:v2.1.1`.

| result | CI run |
|---|---|
| nine migrations (section 3) | 50784414100 |
| validation of the tool's output | 50894621701 |
| known trigger bug, as a control | 50855266042 |
| flows started by hand | 51359309258 and 51168718138 |
| Flow triggers | 51038192972 |
| schedules | 51326006321 |
| webhook | 51359736616 |
| operator precedence | 51333716967 |
| one flow from a real upgrade | 52278303470 |

The mutation test of section 3.2 is `scripts/mutation.py`.

## 9. Future work

- **More real migrations.** Pairs of flows from actual upgrades are what this study lacks most.
- **Language models.** We have results for two models on one change of the language (section 4.7), not for models in general or for agents that can run a server. The harness can grade their output as it is, but the weaknesses in section 7 should be addressed first.
- **Other engines.** The method needs two versions that can run side by side and a way to record effects. We have not tried it elsewhere.

## References

1. H. da Gião, V. Amaral, G. Engels, A. Flores, R. Pereira, S. Sauer, J. Cunha. A Metamodel for Reengineering CI/CD Pipelines. MODELS 2025. doi:10.1109/models67397.2025.00026. We read the anonymous manuscript, which may differ from the published version.
2. S. H. Kukkuhalli. Accelerating Migration of Ab Initio Data Pipelines to Spark Through End to End Automation. Journal of Engineering and Applied Sciences Technology, 2023. doi:10.47363/jeast/2023(5)e146.
3. N. Soveizi, S. Tesselaar, H. R. Brouwer, Z. Zhao. An AI-Assisted Migration Framework for Transforming Legacy Scientific Applications into Reusable Cloud-Based Workflows. arXiv:2608.23146, 2026.
4. T. L. Saito et al. Journey of Migrating Millions of Queries on The Cloud. 2022. doi:10.1145/3531348.3532177, arXiv:2205.08664.
5. R. Josey, C. Poosala. Beyond a Green Test Suite: Trace-Replay Equivalence Verification for AI-Authored Dependency Upgrades. 2026. doi:10.5281/zenodo.24077359.
6. D. Hong et al. SWE Refactor Bench: Can Coding Agents Complete a Long-Horizon, Whole-Repository Stack Migration? arXiv:2608.23564, 2026.
7. T. Feng et al. T2J-Bench: Benchmarking Coding Agents on Execution-Grounded PyTorch-to-JAX Repository Migration. arXiv:2605.29054, 2026.
8. X. Li et al. RepoMod-Bench: A Benchmark for Code Repository Modernization via Implementation-Agnostic Testing. arXiv:2602.22518, 2026.
9. L. Liu et al. MigrationBench: Repository-Level Code Migration Benchmark from Java 8. arXiv:2505.09569, 2025.
10. S. Li et al. CodePivot: Bootstrapping Multilingual Transpilation in LLMs via Reinforcement Learning without Parallel Corpora. arXiv:2604.18027, 2026.
11. Y. Zhong et al. Chat2Workflow: A Benchmark for Generating Executable Visual Workflows with Natural Language. arXiv:2604.19667, 2026.
12. W. M. McKeeman. Differential Testing for Software. Digital Technical Journal 10(1), 100-107, 1998.
13. R. A. DeMillo, R. J. Lipton, F. G. Sayward. Hints on Test Data Selection: Help for the Practicing Programmer. Computer 11(4), 1978. doi:10.1109/C-M.1978.218136.
14. K. Zhu, M. Whittaker, S. Petrovic, R. Grandl, S. Ghemawat. Vive la Différence: Practical Diff Testing of Stateful Applications. Proceedings of the VLDB Endowment 18(7), 2018-2030, 2025. doi:10.14778/3734839.3734841.
15. M. A. Gulzar, Y. Zhu, X. Han. Perception and Practices of Differential Testing. ICSE-SEIP 2019, 71-80. doi:10.1109/ICSE-SEIP.2019.00016.
16. P. Godefroid, D. Lehmann, M. Polishchuk. Differential Regression Testing for REST APIs. ISSTA 2020, 312-323. doi:10.1145/3395363.3397374.
17. Y. Zhang et al. Understanding and Detecting Software Upgrade Failures in Distributed Systems. SOSP 2021, 116-131. doi:10.1145/3477132.3483577. We read sections 1 to 3.2 and parts of 3.3 and 6.1.
18. L. Maraschi, M. Collina. A Telemetry-Driven Model for Quantifying Upgrade Risk in Durable Workflow Execution. arXiv:2607.13617, 2026. We read sections 1 to 3, 12, 13 and the limitations.
