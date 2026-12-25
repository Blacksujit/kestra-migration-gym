"""Run flow variants on one Kestra server and record what each one does to the outside world.

Flows call a local HTTP recorder, so behaviour is compared through side effects and their order,
not through Kestra's API or log format, which differ between 1.3 and 2.x.
"""
import argparse
import base64
import json
import pathlib
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = "http://localhost:8080/api/v1/main"
AUTH = "Basic " + base64.b64encode(b"admin@kestra.io:Admin1234!").decode()
TERMINAL = {"SUCCESS", "WARNING", "FAILED", "KILLED", "CANCELLED", "RETRIED", "SKIPPED"}
TRIGGER_WAIT_S = 60
REGISTER_WAIT_S = 10  # a trigger the server has not registered yet cannot fire (Amendment 7)
NEGATIVE_WAIT_S = 10
SETTLE_S = 5
SEARCH_PAGE = 100
SEARCH_TRIES = 5  # one second apart
EFFECTS, LOCK = [], threading.Lock()
RAW = []  # K2 effects: what was sent and by which execution
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(Z|[+-]\d\d:\d\d)")


class Recorder(BaseHTTPRequestHandler):
    def do_POST(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
        with LOCK:
            RAW.append({"m": query.get("m", [self.path])[0], "body": body, "execution": query.get("x", [""])[0]})
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def do_GET(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        with LOCK:
            EFFECTS.append(query.get("m", [self.path])[0])
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


def call(method, path, body=None, content_type=None):
    request = urllib.request.Request(BASE + path, data=body, method=method)
    request.add_header("Authorization", AUTH)
    if content_type:
        request.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            status, raw = response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read().decode()
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw


def wait_ready(seconds=300):
    deadline, last = time.time() + seconds, None
    while time.time() < deadline:
        try:
            last = call("GET", "/flows/search?size=1")
            if last[0] == 200:
                return
        except OSError as error:
            last = repr(error)
        time.sleep(3)
    raise SystemExit(f"Kestra not ready after {seconds}s, last response: {last}")


def with_id(source, flow_id):
    return re.sub(r"^id: .*$", f"id: {flow_id}", source, count=1, flags=re.M)


def namespace_of(source):
    match = re.search(r"^namespace: *(\S+)", source, re.M)
    if not match:
        raise SystemExit("flow has no top-level namespace")
    return match.group(1).strip("\"'")


def form(fields):
    """(body, content type) of a multipart form. `fields` is a list of (name, value) pairs of text."""
    parts = [(name.encode(), value.encode()) for name, value in fields]
    if any(re.search(rb'[\r\n"]', name) for name, _ in parts):
        raise ValueError("a form field name cannot contain quotes or line breaks")
    boundary = b"probe"
    while any(boundary in value for _, value in parts):  # a value must not be able to end its own field
        boundary = b"probe" + secrets.token_hex(16).encode()
    body = b"".join(b'--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (boundary, name, value)
                    for name, value in parts)
    return body + b"--%s--\r\n" % boundary, f"multipart/form-data; boundary={boundary.decode()}"


def start_execution(namespace, flow_id, inputs=()):
    return call("POST", f"/executions/{namespace}/{flow_id}", *form(inputs))


def wait_state(execution_id):
    state, deadline = None, time.time() + 90
    while time.time() < deadline:
        _, execution = call("GET", f"/executions/{execution_id}")
        state = execution.get("state", {}).get("current")
        if state in TERMINAL:
            return state
        time.sleep(0.5)
    return "TIMEOUT"


READY_FLOW = """id: ready
namespace: kmgym.ready
tasks:
  - id: log
    type: io.kestra.plugin.core.log.Log
    message: ready
"""


def wait_executor():
    """Run one flow to its end. The API answers before the executor has started, and a trigger saved in
    that gap can be lost for good (run 51153312653, Amendment 9)."""
    status, body = call("POST", "/flows", READY_FLOW.encode(), "application/x-yaml")
    if status >= 300:
        raise SystemExit(f"executor check: the flow was not saved: {status} {str(body)[:300]}")
    try:
        status, execution = start_execution("kmgym.ready", "ready")
        if status >= 300 or not isinstance(execution, dict):
            raise SystemExit(f"executor check: the flow was not started: {status} {str(execution)[:300]}")
        state = wait_state(execution["id"])
        if state != "SUCCESS":
            raise SystemExit(f"executor check: the flow ended as {state}, not SUCCESS")
    finally:
        failed = delete_flow("kmgym.ready", "ready")
    if failed:
        raise SystemExit(f"executor check: the flow was not deleted: {failed}")


def run(source, flow_id):
    source = with_id(source, flow_id)
    namespace = namespace_of(source)
    body = source.encode()
    result = {"validate": call("POST", "/flows/validate", body, "application/x-yaml")}
    status, created = call("POST", "/flows", body, "application/x-yaml")
    result["save_status"] = status
    if status >= 300:
        return {**result, "outcome": "REJECTED", "detail": created}
    with LOCK:
        EFFECTS.clear()
    status, execution = start_execution(namespace, flow_id)
    if status >= 300 or not isinstance(execution, dict):
        return {**result, "outcome": "NOT_STARTED", "detail": execution}
    state = wait_state(execution["id"])
    time.sleep(1)  # late effects would mean work outlives the execution
    with LOCK:
        effects = list(EFFECTS)
    return {**result, "outcome": state, "effects": effects}


class SearchFailed(Exception):
    pass


def find_execution(namespace, flow_id):
    """First execution of a flow, or None. GET /executions?namespace&flowId exists on 1.3 and 2.x.
    Raises SearchFailed on any other reply, so an API error is never read as "not triggered"."""
    query = urllib.parse.urlencode({"namespace": namespace, "flowId": flow_id, "size": 10})
    status, found = call("GET", f"/executions?{query}")
    if status != 200 or not isinstance(found, dict) or not isinstance(found.get("results"), list):
        raise SearchFailed({"status": status, "body": found})
    return found["results"][0] if found["results"] else None


def delete_flow(namespace, flow_id):
    try:
        status, detail = call("DELETE", f"/flows/{namespace}/{flow_id}")
    except OSError as error:
        return {"flow": flow_id, "status": None, "detail": repr(error)}
    return None if status < 300 else {"flow": flow_id, "status": status, "detail": detail}


def run_trigger(source, upstream_source, flow_id):
    """Run a flow that only fires after another flow's execution: save both, execute the upstream,
    then wait up to TRIGGER_WAIT_S for the downstream to start."""
    source, upstream_source = with_id(source, flow_id), with_id(upstream_source, f"{flow_id}-up")
    saved = []
    try:
        result = _trigger_steps(source, upstream_source, flow_id, saved)
    finally:
        failed = [f for f in (delete_flow(ns, fid) for ns, fid in saved) if f]
    return {**result, "delete_failed": failed} if failed else result


def _trigger_steps(source, upstream_source, flow_id, saved):
    namespace, upstream_namespace = namespace_of(source), namespace_of(upstream_source)
    upstream_id = f"{flow_id}-up"
    body = source.encode()
    result = {"validate": call("POST", "/flows/validate", body, "application/x-yaml")}
    status, created = call("POST", "/flows", body, "application/x-yaml")
    result["save_status"] = status
    if status >= 300:
        return {**result, "outcome": "REJECTED", "detail": created}
    saved.append((namespace, flow_id))
    status, created = call("POST", "/flows", upstream_source.encode(), "application/x-yaml")
    if status >= 300:
        return {**result, "outcome": "UPSTREAM_REJECTED", "detail": created}
    saved.append((upstream_namespace, upstream_id))
    with LOCK:
        EFFECTS.clear()
    status, execution = start_execution(upstream_namespace, upstream_id)
    if status >= 300 or not isinstance(execution, dict):
        return {**result, "outcome": "UPSTREAM_NOT_STARTED", "detail": execution}
    result["upstream_outcome"] = wait_state(execution["id"])
    outcome, deadline = "NOT_TRIGGERED", time.time() + TRIGGER_WAIT_S
    while True:
        try:
            found = find_execution(namespace, flow_id)
        except SearchFailed as error:
            return {**result, "outcome": "SEARCH_FAILED", "detail": error.args[0]}
        if found:
            outcome = wait_state(found["id"])
            break
        if time.time() >= deadline:
            break
        time.sleep(1)
    time.sleep(1)  # late effects would mean work outlives the execution
    with LOCK:
        effects = list(EFFECTS)
    return {**result, "outcome": outcome, "effects": effects}


class HarnessError(Exception):
    """The run says nothing about the flow. Never to be read as an outcome."""


def _execution(execution_id):
    status, found = call("GET", f"/executions/{execution_id}")
    if status != 200 or not isinstance(found, dict):
        raise HarnessError(f"cannot read execution {execution_id}: {status} {str(found)[:300]}")
    return found


def _downstream(namespace, flow_id):
    query = urllib.parse.urlencode({"namespace": namespace, "flowId": flow_id, "size": SEARCH_PAGE})
    for attempt in range(SEARCH_TRIES):
        if attempt:
            time.sleep(1)
        status, found = call("GET", f"/executions?{query}")
        if status != 200 or not isinstance(found, dict) or not isinstance(found.get("results"), list):
            raise HarnessError(f"execution search failed: {status} {str(found)[:300]}")
        results = found["results"]
        total = found.get("total", len(results))
        if total <= len(results):
            break
        if len(results) >= SEARCH_PAGE:
            raise HarnessError(f"execution search failed: {total} executions do not fit one page")
        # The total can be ahead of the results for a moment (run 51049072620), so read it again.
    else:
        raise HarnessError(f"execution search failed: it returned {len(results)} of {total} executions, "
                           f"{SEARCH_TRIES} times in a row")
    if any(r.get("flowId") != flow_id or r.get("namespace") != namespace for r in results):
        raise HarnessError("execution search failed: it returned executions of other flows")
    return [r["id"] for r in results]


def _upstream_of(execution_id):
    variables = (_execution(execution_id).get("trigger") or {}).get("variables") or {}
    return variables.get("executionId")


def _mark(text, markers):
    for value, marker in markers:
        text = text.replace(value, marker)
    # taskrun.startDate and the like differ on every run; the zone suffix is kept so a format change still shows.
    return TIMESTAMP.sub(r"<time>\1", text)


def _flow_key(source):
    return namespace_of(source), re.search(r"^id: *(\S+)", source, re.M).group(1)


def _save_upstream(source, saved):
    """A negative that differs in state, label or output keeps the positive's id, so it is updated in place."""
    ns, fid = _flow_key(source)
    method, path = ("PUT", f"/flows/{ns}/{fid}") if (ns, fid) in saved else ("POST", "/flows")
    status, body = call(method, path, source.encode(), "application/x-yaml")
    if status >= 300:
        raise HarnessError(f"upstream was rejected: {status} {str(body)[:500]}")
    if method == "POST":
        saved.append((ns, fid))


def _k2_steps(namespace, flow_id, negatives, positives, saved, result, register_wait):
    current = {}
    for source in [*negatives, *positives]:
        if _flow_key(source) not in current:
            _save_upstream(source, saved)
            current[_flow_key(source)] = source
    time.sleep(register_wait)
    with LOCK:
        RAW.clear()
    phases, upstreams = {}, result["upstreams"]
    for phase, sources in (("negative", negatives), ("positive", positives)):
        for source in sources:
            ns, fid = _flow_key(source)
            if current[ns, fid] != source:
                _save_upstream(source, saved)
                current[ns, fid] = source
            status, execution = start_execution(ns, fid)
            if status >= 300 or not isinstance(execution, dict):
                raise HarnessError(f"upstream was not started: {status} {str(execution)[:500]}")
            phases[execution["id"]] = phase
            state = wait_state(execution["id"])
            upstreams.append({"flow": f"{ns}.{fid}", "phase": phase, "id": execution["id"], "state": state})
            if state == "TIMEOUT":
                raise HarnessError(f"upstream {ns}.{fid} did not end")
        if phase == "negative":
            time.sleep(NEGATIVE_WAIT_S)
    deadline, triggered_by = time.time() + TRIGGER_WAIT_S, {}
    while True:
        for execution_id in _downstream(namespace, flow_id):
            if execution_id not in triggered_by:
                triggered_by[execution_id] = _upstream_of(execution_id)
        if any(phases.get(u) == "positive" for u in triggered_by.values()) or time.time() >= deadline:
            break
        time.sleep(1)
    time.sleep(SETTLE_S)
    for execution_id in _downstream(namespace, flow_id):
        upstream = triggered_by.get(execution_id) or _upstream_of(execution_id)
        if upstream not in phases:
            raise HarnessError(f"downstream {execution_id} was triggered by {upstream}, which matches neither phase")
        result["executions"].append({"id": execution_id, "state": wait_state(execution_id),
                                     "phase": phases[upstream], "upstream": upstream})
    time.sleep(1)  # late effects would mean work outlives the execution
    with LOCK:
        raw = list(RAW)
    by_execution = {e["id"]: e for e in result["executions"]}
    markers = [(u["id"], "<upstream_neg>" if u["phase"] == "negative" else "<upstream>") for u in upstreams]
    markers += [(e, "<execution>") for e in by_execution] + [(flow_id, "<flow>")]
    sent = {"negative": [], "positive": []}
    for effect in raw:
        execution = by_execution.get(effect["execution"])
        result["raw_effects"].append({**effect, "phase": execution and execution["phase"]})
        if not execution:
            raise HarnessError(f"effect from an unknown execution: {effect}")
        sent[execution["phase"]].append(_mark(f"{effect['m']} {effect['body']}", markers))
    for phase, effects in sent.items():
        states = sorted(e["state"] for e in result["executions"] if e["phase"] == phase)
        record = {"outcome": "+".join(states) or "NOT_TRIGGERED", "effects": effects}
        result.update(record if phase == "positive" else {"negative": record})


def run_k2(source, negatives, positives, flow_id, register_wait=REGISTER_WAIT_S):
    """Save the downstream and its upstreams, run the negative upstreams, then the positive ones, and
    attribute every downstream execution and effect to a phase through the upstream execution id."""
    source = with_id(source, flow_id)
    namespace = namespace_of(source)
    body = source.encode()
    result = {"validate": call("POST", "/flows/validate", body, "application/x-yaml")}
    status, created = call("POST", "/flows", body, "application/x-yaml")
    result["save_status"] = status
    if status >= 300:
        return {**result, "outcome": "REJECTED", "detail": created, "negative": {"outcome": "REJECTED"}}
    saved = [(namespace, flow_id)]
    result.update(register_wait_s=register_wait, upstreams=[], executions=[], raw_effects=[])
    try:
        _k2_steps(namespace, flow_id, negatives, positives, saved, result, register_wait)
    except (HarnessError, OSError) as error:
        result.update(outcome="ERROR", effects=[], negative={"outcome": "ERROR", "effects": []}, error=str(error))
    finally:
        failed = [f for f in (delete_flow(ns, fid) for ns, fid in saved) if f]
        if failed:
            result["delete_failed"] = failed
            result.setdefault("error", f"flows were not deleted: {failed}")
    return result


def k2_upstreams(folder):
    """(negative upstreams, positive upstreams). With two upstreams, the first alone is the negative."""
    def read(name):
        return (folder / name).read_text(encoding="utf-8")

    if (folder / "upstream_neg.yaml").exists():
        return [read("upstream_neg.yaml")], [read("upstream.yaml")]
    if (folder / "upstream_2.yaml").exists():
        return [read("upstream.yaml")], [read("upstream_2.yaml")]
    raise SystemExit(f"{folder}: no negative upstream (upstream_neg.yaml or upstream_2.yaml)")


def k2_units(root, major):
    """(case, variant) pairs, variant first so round-robin shards spread the slow tool outputs evenly."""
    root = pathlib.Path(root)
    cases = sorted(p.name for p in root.iterdir() if p.is_dir())
    pilot = root / "PILOT"
    if pilot.exists():
        wanted = pilot.read_text(encoding="utf-8").split()
        unknown = sorted(set(wanted) - set(cases))
        if unknown:
            raise SystemExit(f"{pilot}: unknown cases {unknown}")
        cases = sorted(wanted)
    units = [(case, path.stem) for case in cases for path in (root / case).glob(f"{major}*.yaml")]
    return sorted(units, key=lambda unit: (unit[1], unit[0]))


def shard(units, spec):
    match = re.fullmatch(r"(\d+)/(\d+)", spec)
    if not match or not 1 <= int(match[1]) <= int(match[2]):
        raise SystemExit(f"--shard must be i/n with 1 <= i <= n, got {spec!r}")
    return units[int(match[1]) - 1::int(match[2])]


def main_k2(args):
    root = pathlib.Path("corpus/k2")
    results = {}
    out = pathlib.Path(args.out)
    for case, variant in shard(k2_units(root, args.major), args.shard):
        name = f"{case}/{variant}"
        negatives, positives = k2_upstreams(root / case)
        source = (root / case / f"{variant}.yaml").read_text(encoding="utf-8")
        flow_id = "k2-" + name.replace("/", "-").replace("_", "-")
        results[name] = []
        for n in range(args.repeats):
            started = time.time()
            item = run_k2(source, negatives, positives, f"{flow_id}-{n}", register_wait=args.register_wait)
            results[name].append(item)
            shown = {k: item.get(k) for k in ("save_status", "outcome", "effects", "negative", "error")}
            print(name, f"{time.time() - started:.0f}s", json.dumps(shown)[:1500], flush=True)
        out.write_text(json.dumps(results, indent=2))  # kept if the job is cut off


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--major", choices=["v1", "v2"], required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--k2", action="store_true")
    parser.add_argument("--shard", default="1/1")
    parser.add_argument("--register-wait", type=int, help=f"K2 pilot only; default {REGISTER_WAIT_S}")
    args = parser.parse_args()
    if args.register_wait is None:
        args.register_wait = REGISTER_WAIT_S
    elif not args.k2:
        parser.error("--register-wait needs --k2")
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 9000), Recorder).serve_forever,
                     daemon=True).start()
    wait_ready()
    wait_executor()
    if args.k2:
        return main_k2(args)
    results = {}
    for path in sorted(pathlib.Path("cases").glob(f"*/{args.major}*.yaml")):
        name = f"{path.parent.name}/{path.stem}"
        flow_id = name.replace("/", "-").replace("_", "-")
        upstream = path.parent / "upstream.yaml"
        if upstream.exists():
            results[name] = [run_trigger(path.read_text(), upstream.read_text(), f"{flow_id}-{n}")
                             for n in range(args.repeats)]
        else:
            results[name] = [run(path.read_text(), f"{flow_id}-{n}") for n in range(args.repeats)]
        for item in results[name]:
            print(name, json.dumps(item)[:1500], flush=True)
    pathlib.Path(args.out).write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
