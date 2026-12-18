# Synthesis of five papers (from the notes only)

## (a) Overview

| paper | domain | how correctness is graded | uses real execution? | uses an LLM judge? |
|---|---|---|---|---|
| T2J-Bench (2605.29054) | PyTorch to JAX, whole repos | Run the migrated code offline and compare to outputs frozen from the original; a hard gate for fake independence | Yes | No (none described) |
| MigrationBench (2505.09569) | Java 8 to 17, whole repos | Maven build and tests pass, plus file checks (class version, test names and count, dependency versions) | Yes (build and tests), but only approximates behavior | No |
| RepoMod-Bench (2602.22518) | Translating CLI and REST projects between languages | Hidden black-box tests against the built program; tests first pass 100% on the original | Yes | No |
| CODEPIVOT (2604.18027) | Single-file code translation, used for training | Run the translated program on test inputs and compare outputs; used as a training reward | Yes | No |
| Chat2Workflow (2604.19667) | Generating Dify/Coze workflows from chat | Import the workflow into real Dify, run test inputs; text outputs judged by an LLM | Yes | Yes, for text outputs and logic checks |

## (b) What is common
- All five grade by running something, not by reading code. Four do it with tests or output comparison.
- All five find a gap between "it builds or looks valid" and "it behaves right". Chat2Workflow shows it most directly (pass vs resolve), and MigrationBench shows it when tests are skipped.
- Several guard against cheating: hidden tests, no wrapper around the old program, no deleting tests, a gate that zeroes fake results.

## (c) Is "grading workflow/config migration by comparing real run behavior" covered?
Partly. T2J-Bench and RepoMod-Bench compare real behavior of an old and a new implementation, but for code (tensors, command-line and API outputs), not for workflow YAML. Chat2Workflow handles workflow YAML run on a real platform, but it generates new workflows from chat and does not migrate an existing one, and it compares to expected outputs, not to a run of the old workflow. None of the five compares outside effects, step order or end state across two real runs.
## (d) Three risks to our idea
1. Flakiness: real servers, time and retries can make two runs of the same flow differ. Only CODEPIVOT (run twice, drop unstable) touches this, lightly.
2. Comparison is harder than in the papers. Their methods compare numbers or command outputs. We must compare effects, order and end state, and decide which differences are allowed (new field names, new defaults).
3. Reference cost and trust: we have to run the old flow on a real old server and the new flow on a real new server for every task, and the old run must itself be shown stable. RepoMod-Bench required 100% pass on the original, and MigrationBench reported false negatives from server throttling, so our setup could be slow and noisy.
