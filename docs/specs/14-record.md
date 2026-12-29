# Spec 14: record outside tasks without editing the flow

Status: draft (2026-12-29). No code yet.

## Question

Can `kmgym check --record original.yaml migrated.yaml` give a verdict on a flow that calls real services, without the user editing it first?

## Why

Today `check` refuses a flow with such a task and asks the user to replace it by hand, in both files. That is the largest step between a real flow and a verdict.

Measured on the 413 test flows of kestra-migrate at `afd42ea`, by reading the files, nothing was run:

| flows | count |
|---|---|
| with at least one task that `check` does not run as it is (any `http.Request` counts) | 340 |
| of these, another part reads the outputs of such a task | 178 |
| trigger that `check` does not support | 16 |
| `FILE` or `SECRET` input | 1 |
| such a task holds other tasks | 1 |
| none of the four, so `--record` could take them | 149 |

The four reasons can overlap. The 149 is an upper limit: `secret(`, `kv(` and similar were not looked at. In the output of kestra-migrate, 29 of the 845 tasks have other properties than before, 14 of them other property names.

## What it does

Off by default, so nothing changes for a flow that works today. The message that refuses a task names the option.

With `--record`, every task that `check` would refuse becomes an `http.Request` in the copy that is sent to the server. The files of the user are never changed. The request is `POST http://localhost:9000/<task id>`, with one line `property=value` for each property, sorted. Values keep their expressions, so Kestra renders them and the recorder sees what the service would have been given.

- **Kept on the task, not sent:** `runIf`, `disabled`, `retry`, `timeout`, `allowFailure`, `allowWarning`, `logLevel`, `description`, and `dependsOn` in a Dag. They decide if and when the task runs.
- **Left out:** `version`, `workerGroup`, `workerSelector`, `taskCache`, `assets`, `logToFile`, `policyRefs`, `pluginDefaultsRef`. Shown in a note when they are used.
- **Secrets:** a value that is exactly `{{ secret('X') }}`, `{{ kv('X') }}`, `{{ envs.x }}` or `{{ globals.x }}` is sent as `<secret X>` and so on, so a changed name still shows. Any other use is refused as today.
- **`pluginDefaults` of the original:** merged into the recorded tasks first, by type or type prefix, `forced` ones on top. Otherwise a default that the tool moved into the task would look like a difference. An entry that also matches a task that is not recorded, or `http.Request`, is refused. The section in the migrated file is not touched, because 2.x has to judge it.
- **Different type or property names:** the type is not sent, and a changed type is shown in a note. Changed property names give `different`, with a line that names them, because the harness cannot know if they mean the same.

`check` prints the list of recorded tasks and says that the tasks themselves were not tested. `--out` also keeps the two flows as they were sent.

## Refused, with the reason and what to do

- Another part of the flow reads the outputs of a recorded task (`outputs.x`, `outputs['x']`), or uses `outputs[` with an expression. The recorder has no such output.
- A recorded task holds other tasks.
- A YAML merge key (`<<`) or an alias in a recorded task.
- After the replacement, the parsed flow is not the old one with only those tasks changed.

## How

Splice the text by node position, as `tag_requests` does, and put the new task in as one line of JSON, which is valid YAML. Do not dump the whole flow again: that could change other parts of the file. Read values from the YAML nodes, not from the loaded objects, so `yes`, dates and numbers stay as written.

## Tests

- Without Docker: each rule above, both list styles, a comment after a task, a file without a last newline, CRLF, nested tasks in `ForEach`, `If`, `Switch`, `Dag`, `errors` and `finally`. A property test: for every corpus flow, either a refusal or a parsed flow that differs only in the recorded tasks.
- Abuse: no task that is not allowed may be left in the flow that is sent. The existing refusal runs again on the result.
- Real servers in CI: a flow with a Slack task and an unedited secret, expected `same`; the same flow with `??` left without brackets, expected `different`; a flow whose `pluginDefaults` were dropped, expected `different`, and one where they were moved into the task, expected `same`.
- Old behaviour: every command in `check.yml` keeps its exit code without the option.

## Not in this version

Made-up outputs for recorded tasks (the 178 flows), and triggers other than Flow and Schedule.
