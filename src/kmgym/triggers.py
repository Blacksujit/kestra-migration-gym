"""Start flows with a Flow trigger several times on both versions, to answer the open questions of spec 08
before building on them.

The expected answers were written before the first run; None means "no prediction".
"""
import argparse
import json
import pathlib
import threading
import time

from kmgym import probe

ROUNDS = 3
END_WAIT_S = 20  # a flow that starts itself, or a late start, shows up here
NAMESPACE = "kmgym.triggers"
UP, OTHER = "kmgym.up", "kmgym.other"
LOG = "type: io.kestra.plugin.core.log.Log\n    message: done"
FAIL = "type: io.kestra.plugin.core.execution.Fail"
# In every round: no start after the silent flow, one start after the other one.
AS_WANTED = {"rounds": [[0, 1]] * ROUNDS, "other": 0}

ONE_FLOW_V1 = """    preconditions:
      id: up
      flows:
        - namespace: kmgym.up
          flowId: {fires}
          states: [SUCCESS]
"""
ONE_FLOW_V2 = """    dependsOn:
      - namespace: kmgym.up
        flowId: {fires}
        states: [SUCCESS]
"""
SLIDING_V1 = ONE_FLOW_V1 + "      timeWindow:\n        type: SLIDING_WINDOW\n        window: {window}\n"
SLIDING_V2 = ONE_FLOW_V2 + "    window:\n      lookback: {window}\n"

CASES = {
    # name: (trigger on 1.3, trigger on 2.x, namespace of fires, (namespace, task) of silent, expected per version)
    # Question 1: one text for both versions.
    "control": ("    states: [SUCCESS]\n", "    states: [SUCCESS]\n", UP, (UP, FAIL),
                {"v1": AS_WANTED, "v2": AS_WANTED}),
    # Question 2: without a window both versions use one day.
    "window_day": (ONE_FLOW_V1, ONE_FLOW_V2, UP, (OTHER, LOG), {"v1": AS_WANTED, "v2": AS_WANTED}),
    "window_hour": (SLIDING_V1.replace("{window}", "PT1H"), SLIDING_V2.replace("{window}", "PT1H"), UP, (OTHER, LOG),
                    {"v1": AS_WANTED, "v2": AS_WANTED}),
    # The silent flow opens a window that ends before the other flow does. 1.3.52 replaces an ended window at
    # once. 2.1.1 ignores it until a loop that runs every 60 s deletes it. From its source we expect at least one
    # missed start in three rounds; which one depends on the loop, so there is no exact prediction.
    "window_short": (SLIDING_V1.replace("{window}", "PT5S"), SLIDING_V2.replace("{window}", "PT5S"), UP, (OTHER, LOG),
                     {"v1": AS_WANTED, "v2": None}),
    # Question 3: the flow's own runs match its trigger too.
    "own_namespace": ("""    states: [SUCCESS]
    conditions:
      - type: io.kestra.plugin.core.condition.ExecutionNamespace
        namespace: kmgym.triggers
""", """    dependsOn:
      - namespace: kmgym.triggers
        states: [SUCCESS]
""", NAMESPACE, (OTHER, LOG), {"v1": AS_WANTED, "v2": AS_WANTED}),
}


def flow_id(name):
    return "triggers-" + name.replace("_", "-")


def flow(name, major):
    trigger = CASES[name][0 if major == "v1" else 1].replace("{fires}", f"{flow_id(name)}-fires")
    return f"""id: {flow_id(name)}
namespace: {NAMESPACE}
tasks:
  - id: work
    {LOG}
triggers:
  - id: listen
    type: io.kestra.plugin.core.trigger.Flow
{trigger}"""


def upstream(name, kind):
    namespace, task = (CASES[name][2], LOG) if kind == "fires" else CASES[name][3]
    return f"id: {flow_id(name)}-{kind}\nnamespace: {namespace}\ntasks:\n  - id: work\n    {task}\n"


def save(source, saved):
    status, answer = probe.call("POST", "/flows", source.encode(), "application/x-yaml")
    if status >= 300:
        raise probe.HarnessError(f"flow was not saved: {status} {str(answer)[:1000]}")
    saved.append(probe._flow_key(source))


def start(source):
    status, execution = probe.start_execution(*probe._flow_key(source))
    if status >= 300 or not isinstance(execution, dict) or "id" not in execution:
        raise probe.HarnessError(f"flow was not started: {status} {str(execution)[:500]}")
    state = probe.wait_state(execution["id"])
    if state == "TIMEOUT":
        raise probe.HarnessError(f"execution {execution['id']} did not end")
    return execution["id"], state


def look(name, started_by):
    """Add the runs that are new since the last look, each with the id of the execution that started it."""
    for execution in probe._downstream(NAMESPACE, flow_id(name)):
        if execution not in started_by:
            started_by[execution] = probe._upstream_of(execution)


def count(rounds, started_by):
    """Starts per round after the silent and the other flow, and starts that belong to neither."""
    owners = list(started_by.values())
    known = {execution for pair in rounds for execution in pair}
    return {"rounds": [[owners.count(execution) for execution in pair] for pair in rounds],
            "other": sum(owner not in known for owner in owners)}


def run_case(name, major):
    saved, rounds, started_by, record = [], [], {}, {"upstream_states": []}
    silent, fires = upstream(name, "silent"), upstream(name, "fires")
    try:
        for source in (flow(name, major), silent, fires):
            save(source, saved)
        time.sleep(probe.REGISTER_WAIT_S)
        for _ in range(ROUNDS):
            silent_id, silent_state = start(silent)
            time.sleep(probe.NEGATIVE_WAIT_S)
            fires_id, fires_state = start(fires)
            rounds.append((silent_id, fires_id))
            record["upstream_states"].append([silent_state, fires_state])
            began = time.time()
            look(name, started_by)
            while fires_id not in started_by.values() and time.time() < began + probe.TRIGGER_WAIT_S:
                time.sleep(1)
                look(name, started_by)
            time.sleep(probe.SETTLE_S)
        time.sleep(END_WAIT_S)
        look(name, started_by)
        record["got"] = count(rounds, started_by)
        record["states"] = [probe.wait_state(execution) for execution in started_by]
    except (probe.HarnessError, OSError) as error:
        record.update(got=None, error=str(error))
    finally:
        failed = [f for f in (probe.delete_flow(*key) for key in saved) if f]
        if failed:  # a trigger that is still saved could start in the next case
            record.update(got=None, delete_failed=failed)
    return {**record, "started_by": started_by, "round_ids": rounds}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--major", choices=["v1", "v2"], required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    probe.wait_ready()
    probe.wait_executor()
    records, wrong = {}, []
    for name, (*_, expected) in CASES.items():
        records[name] = {"expected": expected[args.major], **run_case(name, args.major)}
        got = records[name]["got"]
        if got is None or expected[args.major] not in (None, got):
            wrong.append(name)
        print(name, json.dumps(records[name])[:2000], flush=True)
        # kept if the job is cut off
        pathlib.Path(args.out).write_text(json.dumps(records, indent=1) + "\n", encoding="utf-8")
    if wrong:
        raise SystemExit(f"not as predicted, or no answer: {', '.join(wrong)}")


if __name__ == "__main__":
    main()
