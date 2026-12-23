"""K4 of spec 04 (Amendment 12): the corpus flow with a Webhook condition, called with matching and other requests.

`build` turns the tool output into case folders under corpus/k4/, `run` calls the webhooks on one server
and `merge` checks that both result files are complete and that the control flow started when it had to.
"""
import argparse
import difflib
import json
import pathlib
import sys
import threading
import time
from http.server import ThreadingHTTPServer

import yaml

from kmgym import k1, k2, k3, probe

ROOT = "corpus/k4"
WEBHOOK = "io.kestra.plugin.core.trigger.Webhook"
OBSERVED = "v2_observed_kestra_migrate"
END_S = 90
FLOW = "original-condition-flows/webhook_expression_condition.yaml"
CASES = {FLOW: "webhook_expression_condition"}
# (name, body, right key). A body of None sends no body at all.
CALLS = (("match", b'{"hello":"world"}', True), ("other value", b'{"hello":"other"}', True),
         ("key missing", b"{}", True), ("no body", None, True), ("wrong key", b'{"hello":"world"}', False))
CONTROL_STARTS = [1, 1, 1, 1, 0]  # without a condition, every call with the right key starts one execution
CONTROL_FLOW = """\
id: control
namespace: company.team

tasks:
  - id: hello
    type: io.kestra.plugin.core.log.Log
    message: every call

triggers:
  - id: webhook
    type: io.kestra.plugin.core.trigger.Webhook
    key: kmgymcontrol
"""


def selected(source):
    """One Webhook trigger with conditions, no secret, and only core tasks or sinks."""
    flow = yaml.safe_load(source)
    triggers = flow.get("triggers") or []
    if len(triggers) != 1 or triggers[0].get("type") != WEBHOOK or not triggers[0].get("conditions"):
        return False
    return "secret(" not in source and all(t.startswith("io.kestra.plugin.core.") or k2.is_sink(t) for t in k1._types(flow))


def build(pool_dir, out_dir, cases=CASES):
    pool_dir, out_dir = pathlib.Path(pool_dir), pathlib.Path(out_dir)
    rows = {r["path"]: r for r in json.loads((pool_dir / "pool.json").read_text(encoding="utf-8")) if r["rewritten"]}
    sources = {path: k2._read(pool_dir / "inputs" / path) for path in rows}
    found = {path for path, source in sources.items() if selected(source)}
    if found != set(cases):
        raise k2.BuildError(f"selection changed: new {sorted(found - set(cases))}, gone {sorted(set(cases) - found)}")
    control = k1.adapt(CONTROL_FLOW)
    folders = {"control": {"v1.yaml": control, "v2_good.yaml": control}}
    for path, name in cases.items():
        source, release = sources[path], k2._read(pool_dir / "outputs" / path)
        v1, v2 = k1.adapt(source), k1.adapt(release)
        if k1.changed_lines(v1, v2) != k1.changed_lines(source, release):
            raise k2.BuildError(f"{path}: the adaptation changed what the tool rewrote")
        diff = difflib.unified_diff(source.splitlines(), v1.splitlines(), f"original/{path}", f"adapted/{path}", lineterm="")
        folders[name] = {
            "v1.yaml": v1,
            f"{OBSERVED}.yaml": v2,
            "kestra_migrate.log": rows[path]["log"],
            "ADAPTATION.diff": "\n".join(diff) + "\n",
            "source.txt": f"input-flows/{path}\n{k2.PINNED_CORPUS}\n",
        }
    for folder, files in folders.items():
        (out_dir / folder).mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            k2._write(out_dir / folder / name, text)
    stray = [p.name for p in out_dir.iterdir() if p.name not in folders]
    stray += [f"{folder}/{p.name}" for folder, files in folders.items() for p in (out_dir / folder).iterdir()
              if p.name not in files]
    if stray:
        raise k2.BuildError(f"files that build did not write, remove them: {sorted(stray)}")
    print(f"built: {len(cases)}, controls: 1")


def _call(namespace, flow_id, key, call, known):
    """Send one request, then return its line and the evidence. `known` holds the executions of earlier calls."""
    name, body, right_key = call
    status, reply = probe.call("POST", f"/executions/webhook/{namespace}/{flow_id}/{key if right_key else 'wrong' + key}",
                               body, "application/json" if body is not None else None)
    if right_key and status == 404:
        raise probe.HarnessError(f"{name}: the webhook was not found: {str(reply)[:300]}")

    def started():
        return {i: s for i, s in k3._executions(namespace, flow_id).items() if i not in known}

    begin = time.time()
    while True:
        new, waited = started(), time.time() - begin
        if new and all(state in probe.TERMINAL for state in new.values()):
            break
        if not new and waited > probe.NEGATIVE_WAIT_S:
            break
        if waited > END_S:
            raise probe.HarnessError(f"{name}: executions did not end: {new}")
        time.sleep(0.5)
    time.sleep(1)  # a second execution of the same call would start right after the first
    new = started()
    if not new and isinstance(reply, dict) and reply.get("id"):
        raise probe.HarnessError(f"{name}: the server reported execution {reply['id']}, but the search does not find it")
    with probe.LOCK:
        sent = [e for e in probe.RAW if e["execution"] not in known]
    if any(e["execution"] not in new for e in sent):
        raise probe.HarnessError(f"{name}: effect from another execution: {sent}")
    known.update(new)
    line = " ".join([f"{name}: {len(new)} started", *sorted(new.values()), *(f"sent {e['m']} {e['body']}" for e in sent)])
    # The status is evidence and never compared: the versions answer a call that does not match differently.
    return line, {"call": name, "status": status, "reply": reply, "executions": new, "sent": sent}


def run_case(source, flow_id):
    source = probe.with_id(source, flow_id)
    namespace, key = probe.namespace_of(source), yaml.safe_load(source)["triggers"][0]["key"]
    body = source.encode()
    record = {"validate": probe.call("POST", "/flows/validate", body, "application/x-yaml")}
    status, reply = probe.call("POST", "/flows", body, "application/x-yaml")
    record["save_status"] = status
    if status >= 300:
        return {**record, "outcome": "REJECTED", "detail": reply}
    with probe.LOCK:
        probe.RAW.clear()
    known, effects, calls = {}, [], []
    record["calls"] = calls
    try:
        for call in CALLS:
            line, raw = _call(namespace, flow_id, key, call, known)
            effects.append(line)
            calls.append(raw)
        record.update(outcome="+".join(sorted(set(known.values()))) or "NO_EXECUTION", effects=effects)
    except (probe.HarnessError, OSError) as error:
        record.update(outcome="ERROR", effects=[], error=str(error) or repr(error))
    finally:
        failed = probe.delete_flow(namespace, flow_id)
        if failed:
            record["delete_failed"] = failed
            record.setdefault("error", f"flow was not deleted: {failed}")
    return record


def run_all(root, major, repeats, out):
    results = {}
    for case, variant in probe.k2_units(root, major):
        name = f"{case}/{variant}"
        source = (pathlib.Path(root) / case / f"{variant}.yaml").read_text(encoding="utf-8")
        results[name] = []
        for n in range(repeats):
            record = run_case(source, f"k4-{name.replace('/', '-').replace('_', '-')}-{n}")
            results[name].append(record)
            print(name, json.dumps({k: record.get(k) for k in ("save_status", "outcome", "effects", "error")}),
                  [c["status"] for c in record.get("calls", [])], flush=True)
        pathlib.Path(out).write_text(json.dumps(results, indent=2), encoding="utf-8")  # kept if the job is cut off


def control_problems(results):
    """A control that misses a call means the harness cannot see executions, so 0 started would prove nothing."""
    problems = []
    for name, records in results.items():
        if not name.startswith("control/"):
            continue
        for i, record in enumerate(records):
            starts = [len(c["executions"]) for c in record.get("calls", [])]
            sent = [len(c["sent"]) for c in record.get("calls", [])]
            if starts != CONTROL_STARTS or sent != CONTROL_STARTS:
                problems.append(f"{name} run {i}: started {starts}, sent {sent}, expected {CONTROL_STARTS}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kmgym.k4")
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build")
    b.add_argument("--pool", required=True)
    b.add_argument("--out", default=ROOT)
    r = commands.add_parser("run")
    r.add_argument("--major", choices=["v1", "v2"], required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--repeats", type=int, default=5)
    m = commands.add_parser("merge")
    m.add_argument("files", nargs="+")
    m.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args(argv)
    if args.command == "build":
        build(args.pool, args.out)
    elif args.command == "run":
        threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 9000), k1.Recorder).serve_forever, daemon=True).start()
        probe.wait_ready()
        probe.wait_executor()
        run_all(ROOT, args.major, args.repeats, args.out)
    else:
        v1, v2, problems = k2.merge(args.files, ROOT, args.repeats)
        problems += control_problems({**v1, **v2})
        for name, data in (("v1.json", v1), ("v2.json", v2)):
            k2._write(name, json.dumps(data, indent=2))
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
