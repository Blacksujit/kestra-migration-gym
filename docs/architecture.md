# Architecture

`kmgym check` is one Python file, [`src/kmgym/check.py`](../src/kmgym/check.py), with two helpers: [`record.py`](../src/kmgym/record.py) for `--record` and [`compare.py`](../src/kmgym/compare.py) for the verdict. Everything else in `src/kmgym/` is the research harness behind [the results](results.md).

## The whole pipeline

From the original flow to the verdict. This is the diagram from [the blog post about building it](https://blackshadow.hashnode.dev/testing-a-workflow-migration-on-real-servers), which also covers six ways the test harness nearly gave a wrong answer.

<img src="../assets/how_it_works.svg" width="100%" alt="The original flow, written for Kestra 1.3, goes through the migration tool kestra-migrate 2.6.14 and becomes the migrated flow for Kestra 2.x. In both flows, outside calls such as Slack are adapted to go to the recorder. Kestra 1.3.52 runs the original and Kestra 2.1.1 runs the migrated flow. The recorder stores every call each flow makes. The run records say whether the flow was saved, how it ended, and which calls it made in which order. The grader compares the records and gives the verdict: same, different or no result.">

`kmgym check` starts in the middle: you bring both flows, however the migration was made. With `--record`, the adapt step is done for you.

## Inside `kmgym check`

Each box names the file that holds that part.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/architecture-dark.svg">
  <img src="../assets/architecture-light.svg" width="100%" alt="Your flows go to load (record.py), then to run (check.py), then to verdict (compare.py). Run talks to Kestra in Docker over the REST API: save, start, wait. Kestra 1.3.52 and then 2.1.1 each run in a container that is removed at the end. The flows in the container call the recorder, and the recorder passes every HTTP call to the verdict.">
</picture>

## What one check does

1. **Load.** `load_flow` reads both files and refuses what it cannot test safely: a task that could touch a real service, an `http.Request` that does not point at `http://localhost:9000/`, `secret()`, `kv()` and the like, `FILE` and `SECRET` inputs, and triggers other than one Flow or Schedule trigger. With `--record`, `record.py` first replaces each task that touches a real service with a call to the recorder that carries the task's properties. Your files are never changed: only the text that is sent to Kestra.
2. **Start the recorder.** A small HTTP server on this machine. On Linux it listens on the Docker bridge, not on your network, and its address has a random token in it. `http://localhost:9000` in your flows is replaced by that address. Every call is kept with its method, path, query and body, and, where the id can be added to the address, with the execution that made it.
3. **Start the old server.** `Server` runs `kestra/kestra:v1.3.52` with `server local`, a port bound to `127.0.0.1` and a password made for this run. Before your flow, a small flow checks that the container can reach the recorder. For a Flow trigger, a second small flow checks that triggers work on this server at all.
4. **Run the original.** The flow is saved with `POST /flows`, started and followed until it ends, at least twice (`--repeats`). With `--fires` and `--silent`, the upstream flows are run instead and each start of your flow is assigned to the one that caused it. With `--from` and `--to`, past dates are replayed, with a new server for every run.
5. **Check the original.** If the original was refused, did not start, called nothing, or did something different on each run, there is no reference. The check stops with `no verdict` before the second server is started.
6. **Start the new server and run the migration** in the same way on `kestra/kestra:v2.1.1`. A flow that 2.x refuses or never starts is recorded as such, because that is a difference too.
7. **Compare.** `compare.py` decides, and `verdict` in `check.py` only explains: the calls, their order and the end state of each run. The output shows the first run that differs, next to the original.

Each container is removed with its volumes as soon as its runs are done, also after an error or Ctrl+C. With `--out`, the records and the server logs are kept, with the password taken out.

## Why calls and not Kestra's API

The REST API, the log format and the execution model differ between 1.3 and 2.x, so reading them would compare two different things. A call to the recorder looks the same from both versions. If the calls, their order and the end state are the same, the flow did the same thing to the outside world. A flow that calls nothing gives no verdict, because there is nothing to compare.

## Exit codes

| code | meaning |
|---|---|
| 0 | `same` |
| 1 | `different`, also when 2.x refuses the migrated flow or never starts it |
| 2 | `no verdict`: Docker is missing, the original is not usable, or a run cannot be compared |

## The research harness

These modules ran the experiments in [the results](results.md). Each one has a workflow in [`.github/workflows/`](../.github/workflows), and its records are committed in [`results/`](../results). The tests count again from those records, so the numbers in the docs are checked against them.

| module | what it runs |
|---|---|
| [`probe.py`](../src/kmgym/probe.py) | the cases in [`cases/`](../cases) on one server, and the Flow-trigger part of the corpus |
| [`k1.py`](../src/kmgym/k1.py) to [`k4.py`](../src/kmgym/k4.py) | the output of `kestra-migrate` on its own test flows, in [`corpus/`](../corpus): no trigger, Flow, Schedule and Webhook triggers |
| [`c11.py`](../src/kmgym/c11.py) | which of those flows 2.x refuses to save |
| [`agents.py`](../src/kmgym/agents.py) | the migrations that coding agents wrote |
| [`ablation.py`](../src/kmgym/ablation.py) | which checks find a broken migration |
| [`triggers.py`](../src/kmgym/triggers.py), [`schedules.py`](../src/kmgym/schedules.py), [`inputs.py`](../src/kmgym/inputs.py), [`midnight.py`](../src/kmgym/midnight.py), [`precedence.py`](../src/kmgym/precedence.py), [`issue_example.py`](../src/kmgym/issue_example.py) | single questions about how one version behaves, asked before building on the answer |

Most experiments have a spec in [`specs/`](specs), with predictions written before the first run.

## Where things are

| folder | content |
|---|---|
| [`src/kmgym/`](../src/kmgym) | the command and the harness |
| [`tests/`](../tests) | tests that need no Docker, and the flows the command is tested with |
| [`cases/`](../cases) | one mistake each: an original, a good and a bad migration |
| [`corpus/`](../corpus) | flows from `kestra-migrate`, from coding agents and from one real upgrade |
| [`results/`](../results) | the records of the CI runs that the docs cite |
| [`notebooks/`](../notebooks) | the results with their code, readable on GitHub |
| [`scripts/`](../scripts) | one-off analyses, and [`images.py`](../scripts/images.py), which draws the images in [`assets/`](../assets) |
