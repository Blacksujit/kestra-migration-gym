# Spec 07: flows with inputs in `kmgym check`

Status: approved (2026-12-25). The section "To confirm on real servers" comes first; nothing in `kmgym check` is built before it.

## Question

Can someone check a flow that takes inputs, without editing the inputs out of it?

## Why

`kmgym check` refuses every flow that has `inputs` or `triggers`. Inputs come first because they need one more thing from the user (the values) and no new way to start a flow. They are also part of what a migration changes: the migrated flows in `corpus/k1` use `BOOL` where the originals use `BOOLEAN`. Triggers need waiting rules and a check that the flow does not start when it should not, so they get their own spec.

## The command

```
kmgym check original.yaml migrated.yaml --input customer=acme --input limit=5
```

- `--input NAME=VALUE` can be given several times. The text after the first `=` is sent as it is.
- The same values go to both versions, in every run.
- An input that is not given keeps its default from the flow. Defaults are part of the comparison.
- One command tests one set of values. The output prints the names that were sent, not the values.

## Verdicts

| what happens | verdict |
|---|---|
| 1.3 refuses the values, or a required one is missing | `no verdict`, with Kestra's message |
| 1.3 accepts the values and 2.x refuses them | `different`, with Kestra's message |
| a server error (5xx) on either side | `no verdict` |
| a name in `--input` is not an input of the original flow | `no verdict`, before Docker is used |
| the name is missing in the migrated flow only | `no verdict`, before Docker is used: a renamed input needs a decision by the user |

## Not in this version

- `FILE` and `SECRET` inputs: refused with a clear message. A secret would end up in the recorded calls.
- Different values for the two versions, and several sets of values in one command.
- Triggers. The message for them stays as it is.

## To confirm on real servers before building

Docker is not installed on the development machine, so this needs one run in Actions.

1. Both versions take inputs as form fields named after the input.
2. The status code and message for a missing required input and for a value of the wrong type, on both versions.
3. What each version does with a field that is not an input of the flow.

If an answer differs from the table above, this spec is changed first.

## Tests

- **Without Docker**: each row of the table; `=` , quotes, line breaks and non-ASCII text in a value; a value that contains the form boundary; an empty value; the same name twice (refused); values do not appear in the output or in the process list of Docker; flows without inputs send exactly the same request as today.
- **Real servers, in CI**: a flow with a required input, a default and a `BOOLEAN` input, with one correct and one broken migration (a changed default). Expected: 0 and 1. The flow sends one call as POST, which so far is tested only against the recorder.
- **Old behaviour**: the six commands in `check.yml` keep their exit codes.

## Done when

The CI flows give the expected exit codes, and the README line "Flows with triggers or inputs are not supported yet" is changed and shown to the user before merging.
