"""Render the same Pebble expressions on both versions, to isolate the operator change in kestra#16127.

`??`, `???` and `isIn` bind tighter than `|`, `~` and `+` on 1.3.52 (precedence 120) and looser on 2.x (30).
The expected values were written before the first run; None means "no prediction".
"""
import argparse
import json
import pathlib
import time

from kmgym import probe

DAY = "2025-12-01T08:00:00Z"
CASES = {
    # name: (expression, expected on 1.3.52, expected on 2.1.1)
    "date_plain": ("vars.day ?? vars.other | date('yyyy-MM', timeZone='UTC')", "2025-12", DAY),
    "date_group_left": ("(vars.day ?? vars.other) | date('yyyy-MM', timeZone='UTC')", "2025-12", "2025-12"),
    "date_group_right": ("vars.day ?? (vars.other | date('yyyy-MM', timeZone='UTC'))", DAY, DAY),
    "date_fallback": ("vars.missing ?? vars.day | date('yyyy-MM', timeZone='UTC')", "2025-12", "2025-12"),
    "date_undefined_op": ("vars.day ??? vars.other | date('yyyy-MM', timeZone='UTC')", "2025-12", DAY),
    "upper_plain": ("vars.name ?? 'none' | upper", "BOB", "bob"),
    "upper_group_left": ("(vars.name ?? 'none') | upper", "BOB", "BOB"),
    "date_add_plain": ("vars.day ?? vars.other | dateAdd(-1, 'DAYS')", None, DAY),
    "date_add_group_left": ("(vars.day ?? vars.other) | dateAdd(-1, 'DAYS')", None, None),
    "concat_plain": ("'a-' ~ vars.missing ?? 'x'", "a-x", "x"),
    "concat_group": ("'a-' ~ (vars.missing ?? 'x')", "a-x", "a-x"),
    "plus_plain": ("vars.five ?? 1 + 1", "6", "5"),
    "plus_group": ("(vars.five ?? 1) + 1", "6", "6"),
    "filter_first": ("vars.items | first ?? 'none'", None, "p"),
    "filter_first_group": ("(vars.items | first) ?? 'none'", "p", "p"),
    "is_in_filter": ("vars.name | upper isIn ['BOB']", None, "true"),
    "control": ("vars.name | upper", "BOB", "BOB"),
}


def flow(name, expression):
    return f"""id: precedence
namespace: kmgym.precedence
variables:
  day: "{DAY}"
  other: "2024-06-15T00:00:00Z"
  name: bob
  five: 5
  items: ["p", "q"]
tasks:
  - id: send
    type: io.kestra.plugin.core.http.Request
    method: POST
    uri: "http://localhost:9000/e?m={name}&x={{{{ execution.id }}}}"
    contentType: text/plain
    body: "[{{{{ {expression} }}}}]"
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--major", choices=["v1", "v2"], required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    server = probe.ThreadingHTTPServer(("0.0.0.0", 9000), probe.Recorder)
    probe.threading.Thread(target=server.serve_forever, daemon=True).start()
    probe.wait_ready()
    probe.wait_executor()
    records, wrong = {}, []
    for name, (expression, v1, v2) in CASES.items():
        with probe.LOCK:
            probe.RAW.clear()
        result = probe.run(flow(name, expression), "precedence-" + name.replace("_", "-"))
        time.sleep(0.5)
        with probe.LOCK:
            bodies = [r["body"] for r in probe.RAW if r["m"] == name]
        expected = v1 if args.major == "v1" else v2
        got = bodies[0][1:-1] if len(bodies) == 1 else None
        records[name] = {"expression": expression, "expected": expected, "got": got, "bodies": bodies,
                         "outcome": result["outcome"], "detail": result.get("detail")}
        if expected is not None and got != expected:
            wrong.append(name)
        print(f"{name:22} {result['outcome']:8} expected={expected!r} got={got!r}  {expression}", flush=True)
    pathlib.Path(args.out).write_text(json.dumps(records, indent=1) + "\n", encoding="utf-8")
    if wrong:
        raise SystemExit(f"not as predicted: {', '.join(wrong)}")


if __name__ == "__main__":
    main()
