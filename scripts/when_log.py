"""Which logs show that the `when` of a Flow trigger cannot be rendered?

The migration guide says: a WARN on the upstream execution and, from 2.0.6, an ERROR on the flow that owns the trigger.
For each `when`, this saves one flow with that trigger, runs the upstream once and stores both logs. No verdicts.
"""
import argparse
import json
import pathlib
import sys
import time

from kmgym import probe

WAIT_S = 20
UPSTREAM = """id: upstream
namespace: company.analytics.probe
tasks:
  - id: value
    type: io.kestra.plugin.core.debug.Return
    format: "true"
outputs:
  - id: ok
    type: STRING
    value: "{{ outputs.value.value }}"
"""
DOWNSTREAM = """id: downstream
namespace: company.team
tasks:
  - id: log
    type: io.kestra.plugin.core.log.Log
    message: started
triggers:
  - id: after_upstream
    type: io.kestra.plugin.core.trigger.Flow
"""
ENTRY = "    dependsOn:\n      - states: [SUCCESS]\n        when: \"%s\"\n"
TRIGGER = "    when: \"%s\"\n"
CASES = {
    "control": ENTRY % "{{ flow.namespace | startsWith('company.analytics') }}",
    "skill-namespace": ENTRY % "{{ namespace | startsWith('company.analytics') }}",
    "skill-outputs": ENTRY % "{{ outputs.ok == 'true' }}",
    "line-9-on-trigger": TRIGGER % "{{ state == 'SUCCESS' and (namespace | startsWith('company.analytics')) }}",
    "tool-namespace": ENTRY % "{{ trigger.namespace startsWith 'company.analytics' }}",
    "tool-outputs": ENTRY % "{{ trigger.outputs.ok == 'true' }}",
}


def get(path):
    status, body = probe.call("GET", path)
    if status != 200:
        raise SystemExit(f"GET {path}: {status} {str(body)[:500]}")
    return body


def save(source):
    status, body = probe.call("POST", "/flows", source.encode(), "application/x-yaml")
    return status, body


def short(entry):
    return {key: entry.get(key) for key in ("level", "namespace", "flowId", "triggerId", "executionId", "message")}


def one(name, trigger):
    up_id, down_id = f"up-{name}", f"down-{name}"
    result = {"trigger": trigger}
    try:
        status, body = save(probe.with_id(DOWNSTREAM, down_id) + trigger)
        result["save_status"] = status
        if status >= 300:
            return {**result, "save_reply": body}
        status, body = save(probe.with_id(UPSTREAM, up_id))
        if status >= 300:
            raise SystemExit(f"{name}: the upstream was not saved: {status} {body}")
        time.sleep(probe.REGISTER_WAIT_S)
        _, execution = probe.start_execution("company.analytics.probe", up_id)
        result["upstream_state"] = probe.wait_state(execution["id"])
        time.sleep(WAIT_S)
        found = probe.find_execution("company.team", down_id)
        result["downstream"] = found and found["state"]["current"]
        result["upstream_log"] = [short(e) for e in get(f"/logs/{execution['id']}")]
        everything = get("/logs/search?size=200&sort=timestamp:desc")
        result["owner_log"] = [short(e) for e in everything["results"] if e.get("flowId") == down_id]
        result["log_lines_on_server"] = everything.get("total")
        return result
    finally:
        probe.delete_flow("company.team", down_id)
        probe.delete_flow("company.analytics.probe", up_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()
    probe.wait_ready()
    probe.wait_executor()
    results = {}
    for name, trigger in CASES.items():
        results[name] = one(name, trigger)
        print(name, json.dumps(results[name], indent=1), flush=True)
        args.out.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    # Without a control that starts, a missing log line would say nothing.
    return 0 if results["control"].get("downstream") == "SUCCESS" else 1


if __name__ == "__main__":
    sys.exit(main())
