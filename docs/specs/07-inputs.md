# Spec 07: flows with inputs in `kmgym check`

Status: approved (2026-12-25). The questions about the servers are answered (run 51825111130) and `kmgym check --input` is built; its run on real servers in CI is still open.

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
- One command tests one set of values. The command itself prints the names that were sent, not the values. A value can still show up where the flow sends it (the recorded calls) and in Kestra's own message, such as `Cannot convert value 'many' to Integer`. Both are shown unchanged, because hiding them would hide the difference. The help text says not to use a real secret.

## Verdicts

| what happens | verdict |
|---|---|
| 1.3 refuses the values, or a required one is missing | `no verdict`, with Kestra's message |
| 1.3 accepts the values and 2.x refuses them | `different`, with Kestra's message |
| any answer other than 400 or 422 to the start (401, 404, 5xx) | `no verdict` |
| a name in `--input` is not an input of the original flow | `no verdict`, before Docker is used |
| the name is missing in the migrated flow only | `no verdict`, before Docker is used: a renamed input needs a decision by the user |

## Not in this version

- `FILE` and `SECRET` inputs: refused with a clear message. A secret would end up in the recorded calls.
- Different values for the two versions, and several sets of values in one command.
- Triggers. The message for them stays as it is.

## Confirmed on real servers

Run 51825111130, Kestra 1.3.52 and 2.1.1, each case twice with the same result (`src/kmgym/inputs.py`, records in `results/2026-12-25_run51825111130/inputs`). In the first run (51824713915) every started flow failed, because the probe sent its text with a content type that no other flow here uses. That run is not used.

1. Both versions take inputs as form fields named after the input, also for a name with a dot. Quotes, line breaks, non-ASCII text and a 40,000 character value arrive unchanged. `SELECT`, `FLOAT`, `DATETIME`, `JSON` and `ARRAY` work as text.
2. Both answer 422 for a missing required input, a wrong `INT` and a wrong `SELECT` value. 1.3 puts the reason in `message`, 2.x in `detail`.
3. Both ignore a field that is not an input of the flow, without an error. So a typing mistake in `--input` would go unnoticed: the command has to check the names itself, before Docker is used.
4. When a name is sent twice, both use the last value.

Two answers differ between the versions:

| sent | 1.3.52 | 2.1.1 |
|---|---|---|
| `maybe` for a boolean input | starts, and reads it as `false` | refuses it (422) |
| an empty value for a required text input | refuses it as missing (422) | starts, with an empty text |

An empty value for an `INT` with a default gives the default on both.

The table of verdicts covers these answers and stays as it is. One addition: `_refusal` in `check.py` reads only `message` today, so for 2.x it prints the whole answer. It has to read `detail` too.

## Tests

- **Without Docker**: each row of the table; `=` , quotes, line breaks and non-ASCII text in a value; a value that contains the form boundary; an empty value; the same name twice (refused); the command does not print the values or pass them to Docker; flows without inputs send exactly the same request as today.
- **Real servers, in CI**: a flow with a required input, a default and a `BOOLEAN` input, with one correct and one broken migration (a changed default). Expected: 0 and 1. Also a missing required input (2) and `maybe` for the boolean, which only 2.x refuses (1). The flow sends one call as POST, which so far is tested only against the recorder.
- **Old behaviour**: the six commands in `check.yml` keep their exit codes.

## Done when

The CI flows give the expected exit codes, and the README line "Flows with triggers or inputs are not supported yet" is changed and shown to the user before merging.
