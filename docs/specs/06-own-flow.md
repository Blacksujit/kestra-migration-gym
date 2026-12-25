# Spec 06: check your own flow with one command

Status: draft, waiting for approval. Nothing is built.

## Question

Can someone who has one 1.3 flow and its migrated version get a verdict with one command, without editing this repo or starting a server by hand?

## Why

Today it takes four manual steps: copy both files into `cases/`, start 1.3, run the probe (which also runs every case in the repo), then do it all again for 2.x. The steps were followed once in full on a flow that is not in the repo: Actions run 51802436004. They work: the correct migration came out `same` and one that leaves `??` without brackets came out `different`. The 2.x probe took 3 min 16 s, mostly on the cases of this repo. The README says "stop it, start 2.x", but starting 2.x under the same container name fails until the old container is removed.

## The command

```
kmgym check original.yaml migrated.yaml
```

It checks both files, starts Kestra 1.3.52, runs the original twice, stops it, does the same with 2.1.1 and the migrated flow, then prints both lists of calls and one verdict. The containers are removed at the end, also after an error or Ctrl-C.

| exit code | verdict | meaning |
|---|---|---|
| 0 | `same` | same calls, same order, same end state |
| 1 | `different` | the first difference is printed; also when 2.x refuses the migrated flow |
| 2 | `no verdict` | the run says nothing about the migration; the reason and what to do are printed |

Options: `--old-image`, `--new-image`, `--repeats` (default 2), `--timeout` per execution (default 90 s), `--out DIR` (keeps the raw records and both server logs).

`no verdict` covers: the original is refused by 1.3, sends nothing, or gives a different result on each run; an execution hits the time limit; Docker is missing or not running; a server does not start; any harness error.

## Bugs in the current code that this must fix

Checked on 2026-12-25 by calling `compare_runs` with made-up records.

1. **A false `same`.** If both flows hit the 90 second limit, both records say `TIMEOUT` and the grader prints `same`. A time limit must give `no verdict`. No file in `results/` contains `TIMEOUT`, so no published number changes.
2. **The exit code hides the answer.** `kmgym.compare` exits 0 when your flow is `different`, and also when it has no verdict. That is right for the repo's own observed cases, so `kmgym.compare` keeps it and `kmgym check` uses the table above.
3. **POST calls are lost.** The plain runner records only GET. A flow that sends POST looks like it sent nothing. `check` records method, path, query and body.

## Safety

- **Real services.** The flow runs four times. Before starting anything, `check` lists each task and refuses the flow if a task type is not on a short allowed list (flow control, log, debug, HTTP to the recorder). It is a guard against mistakes, not a sandbox. `--allow-task TYPE` permits one more type by name.
- **Open server.** `probe.yml` uses host networking and a password that is in this repo. That is fine on a throwaway CI machine. On a laptop it would let others on the network run code. `check` publishes Kestra on `127.0.0.1` only, on a free port, with a random password for each run.
- **Only its own containers.** Names are unique to the run. `check` never removes a container it did not start.

## Networking

The flow keeps calling `http://localhost:9000/...`, as the README says today. With no host networking, `localhost` inside the container is the container itself, so `check` replaces that address in both flows with one that reaches the recorder. The same replacement is made on both sides and is printed. This should also work with Docker Desktop on macOS and Windows, but only Linux is tested in CI, and the README will say so.

## Not in version 1

Flow triggers, schedules, webhooks, inputs, subflows, namespace files, secrets, and replacing real calls automatically. `check` stops with a clear message when it sees one it can detect. Two flows that send calls in random order get `no verdict`, since order is part of the check.

## Tests

- **Without Docker** (fake Docker and fake Kestra): every exit code and every `no verdict` reason; Docker missing; server never ready; port taken; Ctrl-C; clean-up after each failure; a refused task type; invalid YAML; a file with no namespace; an existing container with a similar name is left alone.
- **Grader**: `TIMEOUT` on one side and on both. A new mutant that removes the check must be killed.
- **Real servers, in CI**: `nested_parents` with its good and its broken migration, and the new flow from run 51802436004 with both migrations. Expected: 0, 1, 0, 1.
- **Old behaviour**: `kmgym.probe` and `kmgym.compare` give the same output as before on all committed results.

## Done when

A person with Docker and Python runs the install and the one command from the README on a clean Linux machine and gets a verdict. Then the README section "Test your own flow" is rewritten around it and shown to the user before merging.
