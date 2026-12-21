"""Run flow variants on one Kestra server and record what each one does to the outside world.

Flows call a local HTTP recorder, so behaviour is compared through side effects and their order,
not through Kestra's API or log format, which differ between 1.3 and 2.x.
"""
import argparse
import base64
import json
import pathlib
import re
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
EFFECTS, LOCK = [], threading.Lock()


class Recorder(BaseHTTPRequestHandler):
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


def start_execution(namespace, flow_id):
    boundary = "probe"
    return call("POST", f"/executions/{namespace}/{flow_id}", f"--{boundary}--\r\n".encode(),
                f"multipart/form-data; boundary={boundary}")


def wait_state(execution_id):
    state, deadline = None, time.time() + 90
    while time.time() < deadline:
        _, execution = call("GET", f"/executions/{execution_id}")
        state = execution.get("state", {}).get("current")
        if state in TERMINAL:
            return state
        time.sleep(0.5)
    return "TIMEOUT"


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--major", choices=["v1", "v2"], required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 9000), Recorder).serve_forever,
                     daemon=True).start()
    wait_ready()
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
