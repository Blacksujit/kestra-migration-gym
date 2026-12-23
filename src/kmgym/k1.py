"""K1 of spec 04 (Amendment 10): corpus flows without a trigger, run on both versions with the rewritten tasks kept.

`build` turns the tool outputs into case folders under corpus/k1/, `run` runs them on one server
and `merge` checks that both result files are complete.
"""
import argparse
import datetime
import difflib
import json
import pathlib
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from typing import NamedTuple

import yaml

from kmgym import k2, probe

ROOT = "corpus/k1"
LOG_TASKS = {"io.kestra.plugin.core.log.Log", "io.kestra.plugin.core.debug.Echo"}
LOG_TRIES = 10  # one second apart
_GENERATED = {"v1.yaml", "v2_observed_kestra_migrate.yaml", "kestra_migrate.log", "ADAPTATION.diff", "source.txt", "keys.json",
              "namespaces.json", "runs.json"}
_STORAGE_URI = re.compile(r"kestra://[^\s\"']+")
_FOREIGN_URL = re.compile(r"https?://(?!localhost[:/])[^\s\"']+")
RECORDER = "http://localhost:9000"
# Public sites the corpus flows call. Only the host changes, so the path still tells the calls apart.
HOSTS = ("https://dummyjson.com", "https://reqres.in", "https://testpages.eviltester.com", "https://www.google.com")
PAUSE = "io.kestra.plugin.core.flow.Pause"
PRODUCTS = b'{"products": [{"id": 1, "title": "one"}]}'
END_TASK = """\
  - id: kmgym_end
    type: io.kestra.plugin.core.http.Request
    method: POST
    uri: "http://localhost:9000/e?m=kmgym_end&x={{ execution.id }}"
    contentType: text/plain
    body: reached
"""
# OSS lists only namespaces that hold a flow, so a namespace a flow names must get one first.
NAMESPACE_FLOW = """\
id: {id}
namespace: {namespace}
tasks:
  - id: log
    type: io.kestra.plugin.core.log.Log
    message: never started
"""


class Case(NamedTuple):
    name: str
    runs: dict = {"default": {}}  # run name -> inputs
    end: str = "reached"  # what kmgym_end sends
    swaps: tuple = ()  # (old, new), each exactly once in the flow
    dropped: str = ""  # gate 1: why v1 cannot serve as a reference
    moved: bool = False  # Amendment 11: has a Schedule trigger, but only a task or an input changed, so it is started by hand
    keys: dict = {}  # KV key -> time to live, written to the flow's namespace before each run
    namespaces: tuple = ()  # other namespaces the flow names, which must exist on the server


# Every flow Amendment 10 selects. `build` fails if the corpus gives another set.
CASES = {
    "additional-test-cases/canceled-state.yaml": Case("canceled_state", dropped="v1 fails on 1.3.52, the purge task cannot read "
                                                                        "`CANCELED`: Unrecognized token 'CANCELED'"),
    "additional-test-cases/echo-to-log.yaml": Case("echo_to_log"),
    "additional-test-cases/myflow.yaml":
        Case("myflow", end="beverage={{ inputs.beverage }} quantity={{ inputs.quantity }}"),
    "additional-test-cases/output-types.yaml": Case("output_types"),
    "additional-test-cases/retry-scope.yaml": Case("retry_scope"),
    "additional-test-cases/state-to-kv.yaml": Case("state_to_kv"),
    "original-condition-flows/guarded_ingest.yaml":
        Case("guarded_ingest", {"noon": {"environment": "prod", "run_date": "2026-01-15T12:00:00Z"},
                                "night": {"environment": "prod", "run_date": "2026-01-15T03:00:00Z"}}),
    "original-condition-flows/simple_check.yaml":
        Case("simple_check", {"kestra": {"name": "kestra"}, "other": {"name": "other"}}),
    "original-condition-flows/task_run_if_simple.yaml":
        Case("task_run_if_simple", {"true": {"run_task": "true"}, "false": {"run_task": "false"}},
             end="{{ outputs.conditional_task.value ?? 'skipped' }}"),
    "sanitychecks/blueprints/business-processes.yaml": Case("business_processes", swaps=(("PT5M", "PT5S"),)),
    "sanitychecks/plugins/core/fetch.yaml": Case("fetch"),
    "sanitychecks/plugins/core/pause.yaml": Case("pause"),
    "sanitychecks/plugins/core/request-basicauth-deprecated.yaml": Case("request_basicauth_deprecated"),
    "sanitychecks/plugins/core/request.yaml": Case("request_core"),
    "sanitychecks/plugins/plugin-fs/request.yaml": Case("request_plugin_fs"),
    "example-blueprints/kv-store-purge.yaml":
        Case("kv_store_purge", moved=True, keys={"kmgym_expired": "PT1S", "kmgym_live": "PT1H"},
             end="purged={{ outputs.purge_kv.size }} live={{ kv('kmgym_live') }}",
             namespaces=("company",)),
    "sanitychecks/blueprints/microservices-and-apis.yaml":
        Case("microservices_and_apis", {"up": {"server_uri": f"{RECORDER}/health"},
                                        "unreachable": {"server_uri": "http://localhost:9"}},
             swaps=(("https://kestra.io", f"{RECORDER}/health"),), moved=True),
    "sanitychecks/blueprints/runif-task-attribute.yaml":
        Case("runif_task_attribute", {"true": {"run_everything": "true"}, "false": {"run_everything": "false"}}, moved=True),
}
# Variants written by hand, by case. Any other file that build did not write is an error.
CONTROLS = {"fetch": {"v2_good_tasks_id.yaml"}}


class Recorder(probe.Recorder):
    """Also keeps method, path, Authorization and arrival time, and plays the sites in HOSTS.
    A flow's own requests carry no execution id: K1 runs one execution at a time, so they belong to that one."""

    def _answer(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        chunked = "Transfer-Encoding" in self.headers
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
        authorization = self.headers.get("Authorization", "")
        with probe.LOCK:
            probe.RAW.append({"method": self.command, "m": query.get("m", [self.path])[0],
                              "body": "<chunked body, not read>" if chunked else body,
                              "execution": query.get("x", [""])[0], "authorization": authorization,
                              "at": time.time()})
        status, reply, kind = 200, b"ok", "text/plain"
        if chunked:
            status = 501
        elif "basic-auth" in self.path and not authorization:
            status, reply = 401, b"no"
        elif self.command == "GET" and self.path.startswith("/products"):
            reply, kind = PRODUCTS, "application/json"
        self.send_response(status)
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="kmgym"')
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    do_GET = do_POST = _answer


def _types(node):
    if isinstance(node, dict):
        if isinstance(node.get("type"), str) and "." in node["type"]:
            yield node["type"]
        for value in node.values():
            yield from _types(value)
    elif isinstance(node, list):
        for value in node:
            yield from _types(value)


def selected(source, moved=False):
    """No trigger, no secret, and only core tasks or sinks. A moved flow must have a trigger instead."""
    flow = yaml.safe_load(source)
    if bool(flow.get("triggers")) != moved or "secret(" in source:
        return False
    return all(t.startswith("io.kestra.plugin.core.") or k2.is_sink(t) for t in _types(flow))


def _replace(text, swaps):
    for old, new in [*((host, RECORDER) for host in HOSTS), *swaps]:
        text = text.replace(old, new)
    return text


def adapt(source, end_body="reached", swaps=()):
    """Point the public addresses at the recorder, apply the swaps and append the end task; every other byte stays."""
    for old, _ in swaps:
        if source.count(old) != 1:
            raise k2.BuildError(f"{old!r} is in the flow {source.count(old)} times, expected once")
    source = _replace(source, swaps)
    foreign = _FOREIGN_URL.findall(source)
    if foreign:
        raise k2.BuildError(f"the flow would still call {foreign}")
    end_task = END_TASK if end_body == "reached" else END_TASK.replace("body: reached", f"body: {json.dumps(end_body)}")
    lines = source.splitlines(keepends=True)
    _, end = k2._tasks_span(lines)
    head = "".join(lines[:end])
    adapted = head + ("" if head.endswith("\n") else "\n") + end_task + "".join(lines[end:])
    before, after = yaml.safe_load(source), yaml.safe_load(adapted)
    if after["tasks"][:-1] != before["tasks"] or after["tasks"][-1]["id"] != "kmgym_end":
        raise k2.BuildError("the end task did not land at the end of the task list")
    return adapted


def changed_lines(before, after):
    diff = difflib.ndiff(before.splitlines(), after.splitlines())
    return [line for line in diff if line.startswith(("- ", "+ "))]


def build(pool_dir, out_dir, cases=CASES, controls=CONTROLS):
    pool_dir, out_dir = pathlib.Path(pool_dir), pathlib.Path(out_dir)
    rows = {r["path"]: r for r in json.loads((pool_dir / "pool.json").read_text(encoding="utf-8")) if r["rewritten"]}
    sources = {path: k2._read(pool_dir / "inputs" / path) for path in rows}
    found = {path for path, source in sources.items() if selected(source)}
    expected = {path for path, case in cases.items() if not case.moved}
    if found != expected:
        raise k2.BuildError(f"selection changed: new {sorted(found - expected)}, gone {sorted(expected - found)}")
    unfit = sorted(p for p in set(cases) - expected if p not in sources or not selected(sources[p], moved=True))
    if unfit:
        raise k2.BuildError(f"moved flows that are gone or do not fit K1: {unfit}")
    for path, case in cases.items():
        if case.dropped:
            continue
        source, release = sources[path], k2._read(pool_dir / "outputs" / path)
        v1, v2 = (adapt(text, case.end, case.swaps) for text in (source, release))
        if changed_lines(v1, v2) != [_replace(line, case.swaps) for line in changed_lines(source, release)]:
            raise k2.BuildError(f"{path}: the adaptation changed what the tool rewrote")
        folder = out_dir / case.name
        folder.mkdir(parents=True, exist_ok=True)
        diff = difflib.unified_diff(source.splitlines(), v1.splitlines(), f"original/{path}", f"adapted/{path}",
                                    lineterm="")
        for name, text in {
            "v1.yaml": v1,
            "v2_observed_kestra_migrate.yaml": v2,
            "kestra_migrate.log": rows[path]["log"],
            "ADAPTATION.diff": "\n".join(diff) + "\n",
            "source.txt": f"input-flows/{path}\n{k2.PINNED_CORPUS}\n",
            "runs.json": json.dumps(case.runs, indent=2) + "\n",
        }.items():
            k2._write(folder / name, text)
        if case.keys:
            k2._write(folder / "keys.json", json.dumps(case.keys, indent=2) + "\n")
        if case.namespaces:
            k2._write(folder / "namespaces.json", json.dumps(case.namespaces) + "\n")
    built = {case.name for case in cases.values() if not case.dropped}
    out_dir.mkdir(parents=True, exist_ok=True)
    stray = [p.name for p in out_dir.iterdir() if p.name not in built | {"SAMPLE.md"}]
    stray += [f"{name}/{p.name}" for name in built for p in (out_dir / name).iterdir()
              if p.name not in _GENERATED | controls.get(name, set())]
    if stray:
        raise k2.BuildError(f"files that build did not write, remove them: {sorted(stray)}")
    k2._write(out_dir / "SAMPLE.md", "\n".join([
        "# K1 sample",
        "",
        f"Generated by `kmgym.k1 build` from {k2.PINNED_CORPUS}: every pool flow with no trigger, no secret and only",
        f"core or sink tasks. {len(expected)} selected, {len(built)} built. {len(cases) - len(expected)} of the built flows were moved here from K3: they have",
        "a Schedule trigger, but the tool changed only a task or an input, so they are started by hand.",
        "",
        "| corpus path | case | status |",
        "|---|---|---|",
        *(f"| {p} | {c.name} | {f'dropped at gate 1: {c.dropped}' if c.dropped else 'built'} |" for p, c in sorted(cases.items())),
        "",
    ]))
    print(f"selected: {len(cases)}, built: {len(built)}")


def write_keys(namespace, keys):
    """Write each key with its time to live, then wait until the PT1S ones have expired."""
    for key, ttl in keys.items():
        request = urllib.request.Request(f"{probe.BASE}/namespaces/{namespace}/kv/{key}", data=b'"yes"', method="PUT",
                                         headers={"Authorization": probe.AUTH, "Content-Type": "text/plain", "ttl": ttl})
        with urllib.request.urlopen(request, timeout=60):  # an HTTP error is an OSError: run_case records it as a fault
            pass
    if keys:
        time.sleep(3)


def add_namespaces(namespaces, flow_id, saved):
    """Save a flow that never runs in each namespace. `saved` collects (namespace, flow id) for the clean-up."""
    for namespace in namespaces:
        body = NAMESPACE_FLOW.format(id=f"{flow_id}-ns", namespace=namespace).encode()
        status, reply = probe.call("POST", "/flows", body, "application/x-yaml")
        if status >= 300:
            raise probe.HarnessError(f"cannot create namespace {namespace}: {status} {str(reply)[:300]}")
        saved.append((namespace, f"{flow_id}-ns"))


def start_and_wait(namespace, flow_id, inputs):
    """(status, reply). With wait=true both versions answer when the execution ends, flow outputs included."""
    boundary = "kmgym-k1"
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
             for key, value in inputs.items()]
    body = "".join(parts) + f"--{boundary}--\r\n"
    return probe.call("POST", f"/executions/{namespace}/{flow_id}?wait=true", body.encode(),
                      f"multipart/form-data; boundary={boundary}")


def _all_logs(execution_id):
    status, entries = probe.call("GET", f"/logs/{execution_id}")
    if status != 200 or not isinstance(entries, list):
        raise probe.HarnessError(f"cannot read logs of {execution_id}: {status} {str(entries)[:300]}")
    return entries


def read_logs(execution_id, task_ids):
    """Log lines of the given tasks, in time order. Logs are stored after the execution ends, so read until
    two reads agree."""
    if not task_ids:
        return []
    previous = None
    for _ in range(LOG_TRIES):
        lines = [e for e in _all_logs(execution_id) if e.get("taskId") in task_ids]
        if lines and lines == previous:
            break
        previous = lines
        time.sleep(1)
    return sorted(previous, key=lambda e: e["timestamp"])


def task_outputs(execution_id, task_runs):
    """Task outputs as evidence. 1.3 returns them with the task runs; 2.x does not, so ask it to render them."""
    found = {t["taskId"]: t["outputs"] for t in task_runs or [] if t.get("outputs")}
    if found or not task_runs:
        return found
    status, reply = probe.call("POST", f"/executions/{execution_id}/actions/eval", b"{{ outputs | toJson }}", "text/plain")
    try:
        return json.loads(reply["result"])
    except (KeyError, TypeError, ValueError):
        return {"unreadable": [status, reply]}


def pauses(source):
    """Pause task id -> its duration in seconds, under the 1.3 or the 2.x property name."""
    found = {}
    for task in yaml.safe_load(source)["tasks"]:
        if task["type"] == PAUSE:
            seconds = re.fullmatch(r"PT(\d+)S", str(task.get("pauseDuration", task.get("delay"))))
            found[task["id"]] = int(seconds[1]) if seconds else None
    return found


def pause_lines(execution_id, expected, sent):
    """(effects, raw seconds). Counted from the moment the task entered PAUSED to the next request, because the time
    since the start also holds the server's own delays, which could hide a pause that did not happen."""
    if not expected:
        return [], {}
    task_runs = probe._execution(execution_id).get("taskRunList")
    if not isinstance(task_runs, list):
        raise probe.HarnessError(f"execution {execution_id} has no task runs")
    lines, raw = [], {}
    for task, seconds in expected.items():
        paused = [h["date"] for r in task_runs if r["taskId"] == task for h in r["state"]["histories"]
                  if h["state"] == "PAUSED"]
        if not paused:
            lines.append(f"pause {task}: never paused")
            continue
        # Python 3.10 only reads 3 or 6 decimals, Kestra writes up to 9.
        date = re.sub(r"\.(\d+)", lambda m: f".{m[1][:6]:0<6}", paused[0]).replace("Z", "+00:00")
        since = datetime.datetime.fromisoformat(date).timestamp()
        waits = [e["at"] - since for e in sent if e["at"] >= since]
        raw[task] = min(waits, default=None)
        held = bool(waits) and seconds is not None and raw[task] >= seconds
        lines.append(f"pause {task}: next request at least {seconds} s later: {held}")
    return lines, raw


def _one_run(name, inputs, namespace, flow_id, task_ids, expected_pauses):
    with probe.LOCK:
        probe.RAW.clear()
    status, reply = start_and_wait(namespace, flow_id, inputs)
    if 400 <= status < 500:
        return "NOT_STARTED", [f"{name}: not started"], {"status": status, "reply": reply}
    if status >= 300 or not isinstance(reply, dict) or "id" not in reply:
        raise probe.HarnessError(f"run {name}: unexpected reply to the start: {status} {str(reply)[:500]}")
    execution_id = reply["id"]
    state = probe.wait_state(execution_id)
    time.sleep(1)  # late effects would mean work outlives the execution
    with probe.LOCK:
        sent = list(probe.RAW)
    stray = [e for e in sent if e["execution"] not in ("", execution_id)]
    if stray:
        raise probe.HarnessError(f"run {name}: effect from another execution: {stray}")
    logs = read_logs(execution_id, task_ids)
    markers = [(execution_id, "<execution>"), (flow_id, "<flow>")]
    outputs = json.dumps(reply.get("outputs") or {}, sort_keys=True, ensure_ascii=False)
    lines = [" ".join(filter(None, ("sent", e["method"], e["m"], e["authorization"], e["body"]))) for e in sent]
    task_runs = probe._execution(execution_id).get("taskRunList")
    paused, waited = pause_lines(execution_id, expected_pauses, sent)
    lines += paused
    lines += [f"log {e['taskId']} {e.get('level')} {e.get('message')}" for e in logs]
    lines.append(f"outputs {outputs}")
    effects = [f"{name}: {_STORAGE_URI.sub('<storage uri>', probe._mark(line, markers))}" for line in lines]
    return state, effects, {"status": status, "execution": execution_id, "logs": logs, "sent": sent,
                            "outputs": reply.get("outputs"), "pause_seconds": waited,
                            # Never compared. Kept to explain a result: errors, task states and task outputs.
                            "all_logs": _all_logs(execution_id),
                            "task_runs": task_runs, "task_outputs": task_outputs(execution_id, task_runs)}


def run_case(source, runs, flow_id, keys=None, namespaces=()):
    """Save one flow, run it once per named input set, and return a single record for `compare`."""
    source = probe.with_id(source, flow_id)
    namespace = probe.namespace_of(source)
    task_ids = {t["id"] for t in yaml.safe_load(source)["tasks"] if t["type"] in LOG_TASKS}
    body = source.encode()
    result = {"validate": probe.call("POST", "/flows/validate", body, "application/x-yaml")}
    status, created = probe.call("POST", "/flows", body, "application/x-yaml")
    result["save_status"] = status
    if status >= 300:
        return {**result, "outcome": "REJECTED", "detail": created}
    result["runs"] = {}
    states, effects, saved = [], [], [(namespace, flow_id)]
    try:
        add_namespaces(namespaces, flow_id, saved)
        for name, inputs in runs.items():
            write_keys(namespace, keys or {})
            state, seen, raw = _one_run(name, inputs, namespace, flow_id, task_ids, pauses(source))
            states.append(state)
            effects += seen
            result["runs"][name] = {"state": state, **raw}
        result.update(outcome="+".join(states), effects=effects)
    except (probe.HarnessError, OSError) as error:
        result.update(outcome="ERROR", effects=[], error=str(error) or repr(error))
    finally:
        failed = [f for f in (probe.delete_flow(*flow) for flow in saved) if f]
        if failed:
            result["delete_failed"] = failed
            result.setdefault("error", f"flow was not deleted: {failed}")
    return result


def unusable_references(v1):
    """Gate 1: a v1 run that started but never reached the end task shows nothing, even if 2.x fails the same way.
    One good repeat is enough here, because compare reports repeats that differ."""
    problems = []
    for key, records in v1.items():
        for name in sorted({name for r in records for name in r.get("runs", {})}):
            seen = [r["runs"][name] for r in records if name in r.get("runs", {})]
            if not any(run["state"] == "NOT_STARTED" or
                       run["state"] != "FAILED" and any(e["m"] == "kmgym_end" for e in run["sent"]) for run in seen):
                problems.append(f"{key} run {name}: no repeat reached the end task on 1.3 "
                                f"({'/'.join(sorted({run['state'] for run in seen}))}), so it is no reference")
    return problems


def run_all(root, major, repeats, out, only=None):
    results = {}
    units = [unit for unit in probe.k2_units(root, major) if only in (None, unit[0])]
    if not units:
        raise SystemExit(f"no case {only!r} for {major}")
    for case, variant in units:
        folder = pathlib.Path(root) / case
        source = (folder / f"{variant}.yaml").read_text(encoding="utf-8")
        runs = json.loads((folder / "runs.json").read_text(encoding="utf-8"))
        keys, namespaces = (json.loads(f.read_text(encoding="utf-8")) if f.exists() else empty
                            for f, empty in ((folder / "keys.json", {}), (folder / "namespaces.json", [])))
        name = f"{case}/{variant}"
        flow_id = "k1-" + name.replace("/", "-").replace("_", "-")
        results[name] = []
        for n in range(repeats):
            item = run_case(source, runs, f"{flow_id}-{n}", keys, namespaces)
            results[name].append(item)
            print(name, json.dumps({k: item.get(k) for k in ("save_status", "outcome", "effects", "error")})[:1500],
                  flush=True)
        pathlib.Path(out).write_text(json.dumps(results, indent=2), encoding="utf-8")  # kept if the job is cut off


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kmgym.k1")
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build")
    b.add_argument("--pool", required=True)
    b.add_argument("--out", default=ROOT)
    r = commands.add_parser("run")
    r.add_argument("--major", choices=["v1", "v2"], required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--repeats", type=int, default=2)
    r.add_argument("--only", help="run this case only")
    m = commands.add_parser("merge")
    m.add_argument("files", nargs="+")
    m.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args(argv)
    if args.command == "build":
        build(args.pool, args.out)
    elif args.command == "run":
        threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 9000), Recorder).serve_forever,
                         daemon=True).start()
        probe.wait_ready()
        probe.wait_executor()
        run_all(ROOT, args.major, args.repeats, args.out, args.only)
    else:
        v1, v2, problems = k2.merge(args.files, ROOT, args.repeats)
        problems += unusable_references(v1)
        for name, data in (("v1.json", v1), ("v2.json", v2)):
            k2._write(name, json.dumps(data, indent=2))
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
