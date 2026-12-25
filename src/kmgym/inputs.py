"""Start flows with inputs on both versions, to confirm the assumptions of spec 07 before building on them.

The expected answers were written before the first run; None means "no prediction".
"""
import argparse
import json
import pathlib
import threading
import time

from kmgym import probe

REPEATS = 2
NAMESPACE = "kmgym.inputs"
TEXT = 'a=b "c" é\nline 2\r\n--probe--\r\n; name="limit"'
# `active` is BOOLEAN in a 1.3 flow and BOOL after the migration, as in corpus/k1.
BASIC = """inputs:
  - id: customer
    type: STRING
  - id: limit
    type: INT
    defaults: 5
  - id: active
    type: {bool}
    defaults: true
  - id: db.host
    type: STRING
    defaults: local
"""
BASIC_BODY = "[{{ inputs.customer }}][{{ inputs.limit }}][{{ inputs.active }}][{{ inputs.db.host }}]"
TYPES = """inputs:
  - id: pick
    type: SELECT
    values: [red, blue]
  - id: ratio
    type: FLOAT
  - id: day
    type: DATETIME
  - id: extra
    type: JSON
  - id: tags
    type: ARRAY
    itemType: STRING
"""
TYPES_BODY = "[{{ inputs.pick }}][{{ inputs.ratio }}][{{ inputs.day }}][{{ inputs.extra.k }}][{{ inputs.tags | join('+') }}]"
GIVEN = [("pick", "blue"), ("ratio", "1.5"), ("day", "2025-12-01T08:00:00Z"), ("extra", '{"k": "v"}'),
         ("tags", '["p", "q"]')]

CASES = {
    # name: (inputs section, body, fields, expected). Expected is "refused" (4xx), the text sent, or None.
    "defaults": (BASIC, BASIC_BODY, [("customer", "acme")], "[acme][5][true][local]"),
    "all_given": (BASIC, BASIC_BODY, [("customer", "acme"), ("limit", "7"), ("active", "false"), ("db.host", "far")],
                  "[acme][7][false][far]"),
    "special_text": (BASIC, BASIC_BODY, [("customer", TEXT)], f"[{TEXT}][5][true][local]"),
    "long_text": (BASIC, BASIC_BODY, [("customer", "x" * 40_000)], f"[{'x' * 40_000}][5][true][local]"),
    "missing_required": (BASIC, BASIC_BODY, [], "refused"),
    "wrong_int": (BASIC, BASIC_BODY, [("customer", "acme"), ("limit", "many")], "refused"),
    "wrong_bool": (BASIC, BASIC_BODY, [("customer", "acme"), ("active", "maybe")], None),
    "unknown_name": (BASIC, BASIC_BODY, [("customer", "acme"), ("ghost", "1")], None),
    "empty_text": (BASIC, BASIC_BODY, [("customer", "")], None),
    "empty_int": (BASIC, BASIC_BODY, [("customer", "acme"), ("limit", "")], None),
    "same_name_twice": (BASIC, BASIC_BODY, [("customer", "one"), ("customer", "two")], None),
    "types_given": (TYPES, TYPES_BODY, GIVEN, None),
    "wrong_choice": (TYPES, TYPES_BODY, [("pick", "green"), *GIVEN[1:]], "refused"),
}


def flow(name, major):
    inputs, body, _, _ = CASES[name]
    inputs = inputs.replace("{bool}", "BOOLEAN" if major == "v1" else "BOOL")
    return f"""id: {flow_id(name)}
namespace: {NAMESPACE}
{inputs}tasks:
  - id: send
    type: io.kestra.plugin.core.http.Request
    method: POST
    uri: "http://localhost:9000/e?m={name}&x={{{{ execution.id }}}}"
    contentType: text/plain
    body: "{body}"
"""


def flow_id(name):
    return "inputs-" + name.replace("_", "-")


def start(name):
    """One start: the answer of the server and, if it started, the end state and what the flow sent."""
    with probe.LOCK:
        probe.RAW.clear()
    status, answer = probe.start_execution(NAMESPACE, flow_id(name), CASES[name][2])
    record = {"status": status}
    if status >= 300 or not isinstance(answer, dict) or "id" not in answer:
        return {**record, "answer": answer, "got": "refused" if 400 <= status < 500 else "error"}
    record["state"] = probe.wait_state(answer["id"])
    time.sleep(1)
    with probe.LOCK:
        bodies = [r["body"] for r in probe.RAW if r["m"] == name]
    if record["state"] != "SUCCESS":
        record["log"] = str(probe.call("GET", f"/logs/{answer['id']}?minLevel=WARN")[1])[:3000]
    return {**record, "bodies": bodies, "got": bodies[0] if len(bodies) == 1 else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--major", choices=["v1", "v2"], required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    server = probe.ThreadingHTTPServer(("0.0.0.0", 9000), probe.Recorder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    probe.wait_ready()
    probe.wait_executor()
    records, wrong = {}, []
    for name, (*_, expected) in CASES.items():
        status, answer = probe.call("POST", "/flows", flow(name, args.major).encode(), "application/x-yaml")
        runs = [start(name) for _ in range(REPEATS)] if status < 300 else []
        records[name] = {"expected": expected, "save_status": status, "runs": runs}
        if status >= 300:
            records[name]["detail"] = answer
        answers = {r["got"] for r in runs}
        if len(answers) != 1 or (expected is not None and answers != {expected}):
            wrong.append(name)
        print(name, json.dumps(records[name])[:1500], flush=True)
    pathlib.Path(args.out).write_text(json.dumps(records, indent=1) + "\n", encoding="utf-8")
    if wrong:
        raise SystemExit(f"not as predicted, not saved or not repeatable: {', '.join(wrong)}")


if __name__ == "__main__":
    main()
