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


def run(source, flow_id):
    source = re.sub(r"^id: .*$", f"id: {flow_id}", source, count=1, flags=re.M)
    body = source.encode()
    result = {"validate": call("POST", "/flows/validate", body, "application/x-yaml")}
    status, created = call("POST", "/flows", body, "application/x-yaml")
    result["save_status"] = status
    if status >= 300:
        return {**result, "outcome": "REJECTED", "detail": created}
    with LOCK:
        EFFECTS.clear()
    boundary = "probe"
    status, execution = call("POST", f"/executions/gym/{flow_id}", f"--{boundary}--\r\n".encode(),
                             f"multipart/form-data; boundary={boundary}")
    if status >= 300 or not isinstance(execution, dict):
        return {**result, "outcome": "NOT_STARTED", "detail": execution}
    state, deadline = None, time.time() + 90
    while time.time() < deadline:
        _, execution = call("GET", f"/executions/{execution['id']}")
        state = execution.get("state", {}).get("current")
        if state in TERMINAL:
            break
        time.sleep(0.5)
    time.sleep(1)  # late effects would mean work outlives the execution
    with LOCK:
        effects = list(EFFECTS)
    return {**result, "outcome": state if state in TERMINAL else "TIMEOUT", "effects": effects}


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
        results[name] = [run(path.read_text(), f"{flow_id}-{n}") for n in range(args.repeats)]
        for item in results[name]:
            print(name, json.dumps(item)[:1500], flush=True)
    pathlib.Path(args.out).write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
