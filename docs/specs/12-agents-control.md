# Spec 12: the skill with two rows corrected
Status: prediction written 2026-12-29, before any call with the corrected text.

## Question
In spec 11, 54 of 54 migrations written with the vendor's skill (S) were saved by 2.1.1 and never started. With the official guide (G), 54 of 54 behaved like the original. We blamed two rows of the skill. But the guide differs from the skill in much more: it is about seven times as long and has more examples. Are the two rows the cause?

## Method
One new condition, C: the skill file of spec 11 (agent-skills 1366d3cda2, trigger-conditions.md) with only these two rows changed.

| line | S | C |
|---|---|---|
| 36, `ExecutionNamespace` (PREFIX) | `when: "{{ namespace \| startsWith('…') }}"` | `when: "{{ flow.namespace \| startsWith('…') }}"` |
| 38, `ExecutionOutputs` | `when` with `outputs.<key>` | `when` with `execution.outputs.<key>` |

`scripts/agents_run.py` makes the change (`CORRECTIONS`) and stops if the result does not have sha256 f1428c510574251df2d6a7c698f41cf55ecb0ace10161de362f9b12ca2a9d709.

One wrong sentence stays in the text on purpose. Line 9 lists the context of a Flow trigger as `namespace`, `flowId`, `state`, `labels`, `outputs`, `hasRetryAttempt`. So C contradicts itself, and an agent may still follow that line. Correcting it too would change three things at once.

Flows: the 9 flows of the main prediction of spec 11 (`MAIN_FLOWS`). Models, prompt, call, 3 samples, grading and repeats: as in spec 11 with its amendments. 9 x 3 x 2 = 54 calls. No pilot, because the pipeline is the same.

## Prediction
C fails on 0 of the 9 flows, for each model. "Fails" means that at least 2 of 3 samples differ from the original.

What each result will mean, per model (S failed on 9 of 9, G on 0):
| C fails on | reading |
|---|---|
| 0 to 2 flows | the two rows are the cause, the length of the guide is not needed to explain the difference |
| 3 to 6 flows | the two rows explain a part, the rest is open |
| 7 to 9 flows | the two rows do not explain it, and the claim that they do is withdrawn |

The prediction holds only at 0. The result is reported in every case.

## What it cannot show
- S and G are not asked again. All three conditions were run on the same day with the same model IDs, but C a few hours later. A change of the models in between cannot be excluded. It would have to turn 54 of 54 around.
- It says nothing about the 24 other flows of spec 11.
- The other limits of spec 11 hold here too: one vendor, two models of one maker, no shell, no server and no docs server.

## Order of work
1. This spec, the runner and the grader are pushed before the first call.
2. 54 calls, then the answers and one CI run (`agents-control.yml`).
3. The result is added below. Later changes to this spec are dated amendments.
