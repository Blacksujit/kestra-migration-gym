"""Run one 1.3 flow and its migrated version on real servers and say if they still do the same thing.

    kmgym check original.yaml migrated.yaml --input customer=acme
    kmgym check original.yaml migrated.yaml --fires failed.yaml --silent other.yaml

The second form is for flows with a Flow trigger (docs/specs/08-flow-triggers.md).
Exit codes: 0 same, 1 different, 2 no verdict (the run says nothing about the migration).
"""
import argparse
import base64
import http.client
import json
import os
import pathlib
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

from kmgym import probe
from kmgym.compare import compare_runs

OLD_IMAGE = "kestra/kestra:v1.3.52"
NEW_IMAGE = "kestra/kestra:v2.1.1"
SAME, DIFFERENT, NO_VERDICT = 0, 1, 2
READY_S = 300
DOCKER_S = 120
QUIET_S = 1  # wait after an execution ends, so a late call is not counted for the next run
MAX_BODY = 10_000_000
HOST_ALIAS = "kmgym-recorder"

FLOW_TRIGGER = "io.kestra.plugin.core.trigger.Flow"
CONDITION = "io.kestra.plugin.core.condition."
# 2.x ignores a trigger window that has ended until a loop deletes it, every 60 s (spec 08). `--silent` opens one, so
# with a short window `--fires` has to wait until it is gone. With a longer one at most one repeat can be missed.
SHORT_WINDOW_S = 150
WINDOW_GONE_S = 70  # after the end of the window: 60 s for the loop and 10 s to spare
WINDOW_KEYS = {"window", "lookback", "every"}
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)(?:\.\d+)?S)?)?", re.I)

RECORDER_URL = re.compile(r"http://(?:localhost|127\.0\.0\.1):9000(?=[/?\"'\s]|$)", re.M)
PLUGIN_TYPE = re.compile(r"[a-zA-Z]\w*(\.\w+)+")
HTTP_REQUEST = "io.kestra.plugin.core.http.Request"
CORE = "io.kestra.plugin.core."
ALLOWED = {HTTP_REQUEST} | {CORE + name for name in (
    "debug.Echo", "debug.Return", "log.Log", "output.OutputValues",
    "execution.Assert", "execution.Exit", "execution.Fail", "execution.Labels",
    "execution.SetVariables", "execution.UnsetVariables",
    "flow.AllowFailure", "flow.Dag", "flow.EachParallel", "flow.EachSequential", "flow.ForEach", "flow.If",
    "flow.Loop", "flow.LoopUntil", "flow.Parallel", "flow.Pause", "flow.Sequential", "flow.Sleep",
    "flow.Switch", "flow.WaitFor", "flow.WorkingDirectory",
)}
# These need something the fresh test server does not have. Both versions would fail in the same way,
# which would look like "same".
NEEDS_SETUP = re.compile(r"\{[{%][^{}]*?(?<![\w.])(secret\(|kv\(|http\(|read\(\s*['\"]|envs\.|globals\.)")


# A FILE needs an upload, and a SECRET would end up in the recorded calls.
REFUSED_INPUTS = {"FILE", "SECRET"}


class NoVerdict(Exception):
    """The run says nothing about the migration. The text says why and what to do."""


class NotStarted(NoVerdict):
    """Kestra refused to start the flow with these inputs. For the migrated flow that is a difference."""

    def __init__(self, answer):
        super().__init__(f"Kestra refused to start the flow: {_reason(answer)}")
        self.answer = answer


# --- the flow files ---------------------------------------------------------------------------------

def _dicts(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _dicts(value)
    elif isinstance(node, list):
        for value in node:
            yield from _dicts(value)


def load_flow(path, allowed):
    """Return (source, flow), or raise NoVerdict if this command cannot test the flow safely."""
    try:
        source = pathlib.Path(path).read_text(encoding="utf-8-sig")
        flow = yaml.safe_load(source)
    except (OSError, UnicodeDecodeError) as error:
        raise NoVerdict(f"cannot read {path}: {error}") from error
    except (yaml.YAMLError, ValueError, RecursionError) as error:
        raise NoVerdict(f"{path} is not valid YAML: {error}") from error
    if not isinstance(flow, dict):
        raise NoVerdict(f"{path} is not a Kestra flow: expected id, namespace and tasks at the top level")
    for key in ("id", "namespace"):
        if not isinstance(flow.get(key), str) or not re.fullmatch(r"[\w.-]+", flow[key]):
            raise NoVerdict(f"{path}: the flow needs a plain text '{key}' at the top level")
    triggers = flow.get("triggers")
    if triggers and not (isinstance(triggers, list) and len(triggers) == 1 and isinstance(triggers[0], dict)
                         and triggers[0].get("type") == FLOW_TRIGGER):
        raise NoVerdict(f"{path}: these 'triggers' are not supported yet, only a single one of type {FLOW_TRIGGER}. "
                        "Remove that section to test only the tasks")
    for item in _inputs(flow):
        for kind in (item.get("type"), item.get("itemType")):
            if str(kind).upper() in REFUSED_INPUTS:
                raise NoVerdict(f"{path}: input {item.get('id')!r} has type {kind}, which is not supported. "
                                "Replace it with a STRING input and a harmless value in both files")
    _refuse_outside_calls(path, flow, allowed)
    found = NEEDS_SETUP.search(source)
    if found:
        raise NoVerdict(f"{path}: the flow uses {found.group(1).rstrip('.(')!r}, which the test server does not have. "
                        "Replace it with a fixed value in both files")
    return source, flow


def _inputs(flow):
    """The declared inputs. A malformed section is left for Kestra to judge."""
    section = flow.get("inputs")
    return [item for item in section if isinstance(item, dict)] if isinstance(section, list) else []


def parse_inputs(options, *flows):
    """Return [(name, value)] from the NAME=VALUE options. `flows` is a list of (path, flow).

    Kestra ignores a name it does not know, so a typing mistake has to be found here.
    """
    given = {}
    for option in options:
        name, equals, value = option.partition("=")
        if not equals:
            raise NoVerdict("--input needs NAME=VALUE, and one of them has no '='")
        if name in given:
            raise NoVerdict(f"--input {name} is given twice. One command tests one set of values")
        try:
            value.encode()
        except UnicodeEncodeError:
            raise NoVerdict(f"the value of --input {name} is not valid text in the encoding of this terminal") from None
        given[name] = value
    for path, flow in flows:
        declared = [str(item.get("id")) for item in _inputs(flow)]
        for name in given:
            if name not in declared:
                raise NoVerdict(f"{name!r} is not an input of {path}. Its inputs are: {', '.join(declared) or 'none'}. "
                                "Both flows must have every input that is given")
    return list(given.items())


def window_seconds(flow):
    """The shortest window written in the triggers of a flow, or None. Without one, Kestra uses a day."""
    found = []
    for item in _dicts(flow.get("triggers")):
        for key in WINDOW_KEYS & item.keys():
            match = DURATION.fullmatch(item[key]) if isinstance(item[key], str) else None
            if match and any(match.groups()):
                days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
                found.append(((days * 24 + hours) * 60 + minutes) * 60 + seconds)
    return min(found, default=None)


def load_upstreams(args, allowed, *flows):
    """Return (fires, silent) as (source, flow) pairs. `silent` can be None, and both are without a trigger."""
    if not any(flow.get("triggers") for _, flow in flows):
        if args.fires or args.silent:
            raise NoVerdict("--fires and --silent are for flows with a Flow trigger, and neither flow has one")
        return None, None
    if not args.fires:
        raise NoVerdict("a flow with a Flow trigger needs --fires FILE: a small flow that starts yours when it ends")
    if args.input:
        raise NoVerdict("--input cannot be used for a flow with a trigger, because the trigger supplies the inputs")
    taken, loaded = {(flow["namespace"], flow["id"]) for _, flow in flows}, []
    for path in (args.fires, args.silent):
        if path is None:
            loaded.append(None)
            continue
        source, flow = load_flow(path, allowed)
        for key in ("triggers", "inputs"):
            if flow.get(key):
                raise NoVerdict(f"{path}: a file for --fires or --silent cannot have '{key}'")
        if RECORDER_URL.search(source):
            raise NoVerdict(f"{path}: a file for --fires or --silent cannot call http://localhost:9000/, "
                            "because its calls would look like calls of your flow")
        if (flow["namespace"], flow["id"]) in taken:
            raise NoVerdict(f"{path}: another of the given flows has the same namespace and id. Give this one its own id")
        taken.add((flow["namespace"], flow["id"]))
        loaded.append((source, flow))
    return loaded


def _refuse_outside_calls(path, flow, allowed):
    in_trigger = list(_dicts(flow.get("triggers")))
    for item in _dicts(flow):
        kind = item.get("type")
        if not isinstance(kind, str) or not PLUGIN_TYPE.fullmatch(kind):
            continue
        name = f"{path}: {item.get('id') or 'an entry without an id'} ({kind})"
        if any(item is part for part in in_trigger) and (kind == FLOW_TRIGGER or kind.startswith(CONDITION)):
            continue
        if kind not in allowed:
            raise NoVerdict(f"{name} could touch a real service, and this command runs the flow several times. "
                            f"Replace it with a call to http://localhost:9000/, or add --allow-task {kind} "
                            "if it is safe to run")
        if kind == HTTP_REQUEST:
            values = item.get("values") if isinstance(item.get("values"), dict) else {}
            for uri in (item.get("uri"), values.get("uri")):
                if uri is not None and not (isinstance(uri, str) and RECORDER_URL.match(uri)):
                    raise NoVerdict(f"{name} calls {uri!r}. Point it at http://localhost:9000/ so nothing real is called")


# --- the recorder -----------------------------------------------------------------------------------

class _Handler(BaseHTTPRequestHandler):
    timeout = 30

    def _body(self):
        if "chunked" not in (self.headers.get("Transfer-Encoding") or "").lower():
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_BODY:
                raise ValueError("body too large")
            return self.rfile.read(size)
        body = b""
        while size := int(self.rfile.readline().split(b";")[0], 16):
            if len(body) + size > MAX_BODY:
                raise ValueError("body too large")
            body += self.rfile.read(size)
            self.rfile.readline()
        while self.rfile.readline().strip():
            pass
        return body

    def _record(self):
        prefix = f"/{self.server.token}"
        if not self.path.startswith(prefix):
            self.send_error(404)
            return
        url = urllib.parse.urlsplit(self.path[len(prefix):])
        try:
            body = self._body().decode("utf-8", "replace")
        except (ValueError, OSError) as error:
            self.server.problem = f"a call could not be recorded: {error}"
            self.send_error(400)
            return
        # Decoded, so a different but equal URL encoding in the two versions is not a difference.
        query = "&".join(f"{k}={v}" for k, v in urllib.parse.parse_qsl(url.query, keep_blank_values=True))
        text = f"{self.command} {urllib.parse.unquote(url.path) or '/'}" + (f"?{query}" if query else "")
        with self.server.lock:
            self.server.calls.append(f"{text} {body}" if body else text)
        self.send_response(200)
        self.send_header("Content-Length", "0" if self.command == "HEAD" else "2")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b"ok")

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _record

    def log_message(self, *args):
        pass


class Recorder(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, host):
        super().__init__((host, 0), _Handler)
        self.token, self.lock, self.calls, self.problem = secrets.token_hex(8), threading.Lock(), [], None
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://{HOST_ALIAS}:{self.server_address[1]}/{self.token}"

    def take(self):
        with self.lock:
            calls, self.calls = self.calls, []
        if self.problem:
            raise NoVerdict(self.problem)
        return calls


def start_recorder():
    """Listen only where the container can reach it, not on the network of this machine."""
    if sys.platform.startswith("linux"):
        gateway = docker("network", "inspect", "bridge", "-f", "{{(index .IPAM.Config 0).Gateway}}", check=False)
        try:
            return Recorder(gateway.stdout.strip() or "127.0.0.1")
        except OSError:
            pass  # Docker Desktop on Linux: the bridge is inside its VM, which forwards to 127.0.0.1
    return Recorder("127.0.0.1")


# --- the servers ------------------------------------------------------------------------------------

def docker(*args, check=True, env=None):
    try:
        done = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=DOCKER_S, env={**os.environ, **(env or {})})
    except FileNotFoundError:
        raise NoVerdict("Docker is not installed, or 'docker' is not on the PATH") from None
    except subprocess.TimeoutExpired:
        raise NoVerdict(f"'docker {args[0]}' did not answer within {DOCKER_S} s") from None
    if check and done.returncode != 0:
        raise NoVerdict(f"'docker {args[0]}' failed: {done.stderr.strip()[:1000]}")
    return done


def pull(image):
    if docker("image", "inspect", image, check=False).returncode == 0:
        return
    say(f"Downloading {image} (only the first time)")
    if subprocess.run(["docker", "pull", image], stdout=sys.stderr).returncode != 0:
        raise NoVerdict(f"cannot download {image}. Check the image name and the network")


class Server:
    """One Kestra container, reachable from this machine only, with a password made for this run."""

    def __init__(self, image, log_path=None):
        self.image, self.log_path = image, log_path
        self.name = f"kmgym-{secrets.token_hex(8)}"
        self.password = f"Aa1-{secrets.token_urlsafe(24)}"

    def __enter__(self):
        config = ("kestra:\n  server:\n    basic-auth:\n"
                  f"      username: admin@kestra.io\n      password: \"{self.password}\"\n")
        try:
            # The value goes through the environment, so it does not show up in the process list.
            docker("run", "-d", "--name", self.name, "-p", "127.0.0.1::8080",
                   "--add-host", f"{HOST_ALIAS}:host-gateway", "-e", "KESTRA_CONFIGURATION",
                   self.image, "server", "local", env={"KESTRA_CONFIGURATION": config})
            address = docker("port", self.name, "8080/tcp").stdout.split()
            if not address:
                raise NoVerdict(f"{self.image} stopped right after it started:\n{self.logs()[-2000:]}")
            probe.BASE = f"http://{address[0]}/api/v1/main"
            probe.AUTH = "Basic " + base64.b64encode(f"admin@kestra.io:{self.password}".encode()).decode()
            self._wait_ready()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *exc):
        try:
            if self.log_path:
                self.log_path.write_text(self.logs(), encoding="utf-8")
        except (OSError, NoVerdict) as error:
            say(f"warning: the server log was not saved: {error}")
        try:
            done = docker("rm", "-f", "-v", self.name, check=False)
            problem = done.stderr.strip() if done.returncode and "No such container" not in done.stderr else ""
        except NoVerdict as error:
            problem = str(error)
        if problem:
            say(f"warning: could not remove the container. Run: docker rm -f -v {self.name}\n{problem}")

    def logs(self):
        done = docker("logs", self.name, check=False)
        return (done.stdout + done.stderr).replace(self.password, "<password>")

    def _wait_ready(self):
        deadline, last = time.time() + READY_S, None
        while time.time() < deadline:
            try:
                last = probe.call("GET", "/flows/search?size=1")
                if last[0] == 200:
                    return
            except (OSError, http.client.HTTPException) as error:
                last = repr(error)
            if docker("inspect", "-f", "{{.State.Running}}", self.name, check=False).stdout.strip() != "true":
                raise NoVerdict(f"{self.image} stopped while starting:\n{self.logs()[-2000:]}")
            time.sleep(2)
        raise NoVerdict(f"{self.image} was not ready after {READY_S} s. Last answer: {str(last)[:300]}")


# --- running a flow ---------------------------------------------------------------------------------

def _start(namespace, flow_id, inputs=()):
    status, execution = probe.start_execution(namespace, flow_id, inputs)
    if status in (400, 422):
        raise NotStarted(execution)
    if status >= 300 or not isinstance(execution, dict) or "id" not in execution:
        raise NoVerdict(f"Kestra did not start the flow: {status} {str(execution)[:500]}")
    return execution["id"]


def _wait_end(execution_id, timeout):
    deadline = time.time() + timeout
    while True:
        state = probe._execution(execution_id).get("state", {}).get("current")
        if state in probe.TERMINAL:
            break
        if time.time() >= deadline:
            raise NoVerdict(f"an execution was still {state} after {timeout} s. "
                            "Use --timeout if the flow needs longer")
        time.sleep(0.5)
    time.sleep(QUIET_S)
    return state


def _execute(namespace, flow_id, timeout, inputs=()):
    return _wait_end(_start(namespace, flow_id, inputs), timeout)


def _check_connection(recorder):
    """Before the flow runs: the executor works and the container can reach the recorder."""
    source = (f"id: ready\nnamespace: kmgym.ready\ntasks:\n  - id: call\n    type: {HTTP_REQUEST}\n"
              f"    uri: \"{recorder.url}/ready\"\n")
    status, body = probe.call("POST", "/flows", source.encode(), "application/x-yaml")
    if status >= 300:
        raise NoVerdict(f"the test server did not save a simple flow: {status} {str(body)[:500]}")
    state = _execute("kmgym.ready", "ready", 90)
    calls = recorder.take()
    if state != "SUCCESS" or calls != ["GET /ready"]:
        raise NoVerdict(f"a flow in the container could not call the recorder on this machine (it ended {state}). "
                        "A firewall may block traffic from Docker containers to the host")


def _check_trigger(recorder):
    """A flow that listens to every flow has to start here. Otherwise "it did not start" proves nothing."""
    source = (f"id: control\nnamespace: kmgym.ready\ntasks:\n  - id: log\n    type: {CORE}log.Log\n    message: ok\n"
              f"triggers:\n  - id: listen\n    type: {FLOW_TRIGGER}\n    states: [SUCCESS]\n")
    status, body = probe.call("POST", "/flows", source.encode(), "application/x-yaml")
    if status >= 300:
        raise NoVerdict(f"the test server did not save a simple flow with a trigger: {status} {str(body)[:500]}")
    time.sleep(probe.REGISTER_WAIT_S)
    _execute("kmgym.ready", "ready", 90)
    deadline = time.time() + probe.TRIGGER_WAIT_S
    while not probe._downstream("kmgym.ready", "control"):
        if time.time() >= deadline:
            raise NoVerdict("a simple flow with a Flow trigger did not start on the test server, so this run cannot "
                            "tell if yours works. Try again")
        time.sleep(1)
    # It listens to every flow, so it must be gone before the user's flows are saved.
    if failed := probe.delete_flow("kmgym.ready", "control"):
        raise NoVerdict(f"the test server did not delete a simple flow: {failed}")
    recorder.take()


class TriggerRuns:
    """Run --silent and then --fires, and assign each start of the flow to one of them by the id in its trigger."""

    def __init__(self, flow, fires, silent, silent_wait, recorder, timeout):
        self.flow, self.fires, self.silent, self.silent_wait = flow, fires, silent, silent_wait
        self.recorder, self.timeout = recorder, timeout
        self.fires_ids, self.silent_ids, self.seen, self.markers = [], [], set(), []

    def _new_starts(self):
        """The new starts of the flow, each as (True if --fires started it, end state)."""
        starts = []
        for execution in probe._downstream(self.flow["namespace"], self.flow["id"]):
            if execution in self.seen:
                continue
            owner = probe._upstream_of(execution)
            if owner in self.fires_ids[:-1] or (owner in self.fires_ids and not self.firing):
                raise NoVerdict(f"the flow started more than {probe.TRIGGER_WAIT_S} s after --fires had ended, "
                                "too late to say which calls belong to it")
            if owner not in self.fires_ids + self.silent_ids:
                raise NoVerdict(f"the flow was started by execution {owner}, which is neither --fires nor --silent")
            self.seen.add(execution)
            self.markers.append((execution, "<execution>"))
            starts.append((owner in self.fires_ids, _wait_end(execution, self.timeout)))
        return starts

    def _run_upstream(self, flow, ids):
        try:
            execution = _start(flow["namespace"], flow["id"])
        except NotStarted as error:
            raise NoVerdict(f"{flow['id']}: {error}") from error
        ids.append(execution)
        self.markers.append((execution, "<upstream>"))
        _wait_end(execution, self.timeout)

    def _calls(self):
        return [probe._mark(call, self.markers) for call in self.recorder.take()]

    def round(self):
        self.firing, starts, silent_calls = False, [], []
        if self.silent:
            self._run_upstream(self.silent, self.silent_ids)
            time.sleep(self.silent_wait)
            starts += self._new_starts()
            silent_calls = self._calls()
        elif self.fires_ids and self.silent_wait > probe.NEGATIVE_WAIT_S:
            time.sleep(self.silent_wait)  # the last round can have opened a window too
        self.firing = True
        self._run_upstream(self.fires, self.fires_ids)
        deadline = time.time() + probe.TRIGGER_WAIT_S
        while True:
            starts += self._new_starts()
            if any(by_fires for by_fires, _ in starts) or time.time() >= deadline:
                break
            time.sleep(1)
        time.sleep(probe.SETTLE_S)  # a second start
        starts += self._new_starts()

        def outcome(wanted):
            return "+".join(sorted(state for by_fires, state in starts if by_fires == wanted)) or "NOT_TRIGGERED"
        record = {"outcome": outcome(True), "effects": self._calls()}
        if self.silent:
            record["negative"] = {"outcome": outcome(False), "effects": silent_calls}
        return record


def _run_triggered(flow, upstreams, silent_wait, recorder, repeats, timeout):
    fires, silent = upstreams
    for source, upstream in filter(None, upstreams):
        status, answer = probe.call("POST", "/flows", source.encode(), "application/x-yaml")
        if status >= 300:
            raise NoVerdict(f"Kestra did not save {upstream['id']}, a file for --fires or --silent: {_reason(answer)}")
    time.sleep(probe.REGISTER_WAIT_S)
    runs = TriggerRuns(flow, fires[1], silent and silent[1], silent_wait, recorder, timeout)
    records = []
    for n in range(repeats):
        say(f"  run {n + 1} of {repeats}")
        records.append({"save_status": 200, **runs.round()})
    return records


def run_flow(image, source, flow, recorder, repeats, timeout, log_path=None, inputs=(), upstreams=None, silent_wait=0):
    """Return one record per run, in the format that kmgym.compare reads."""
    pull(image)
    say(f"Starting {image}")
    try:
        with Server(image, log_path):
            _check_connection(recorder)
            if upstreams:
                _check_trigger(recorder)
            body = RECORDER_URL.sub(recorder.url, source).encode()
            status, answer = probe.call("POST", "/flows", body, "application/x-yaml")
            if status in (400, 422):
                rejected = {"save_status": status, "outcome": "REJECTED", "detail": answer}
                if upstreams and upstreams[1]:
                    rejected["negative"] = {"outcome": "REJECTED"}
                return [rejected]
            if status >= 300:
                raise NoVerdict(f"Kestra could not save the flow: {status} {str(answer)[:500]}")
            if upstreams:
                return _run_triggered(flow, upstreams, silent_wait, recorder, repeats, timeout)
            records = []
            for n in range(repeats):
                say(f"  run {n + 1} of {repeats}")
                try:
                    state = _execute(flow["namespace"], flow["id"], timeout, inputs)
                except NotStarted as error:
                    return [*records, {"save_status": status, "outcome": "NOT_STARTED", "detail": error.answer}]
                records.append({"save_status": status, "outcome": state, "effects": recorder.take()})
            return records
    except (probe.HarnessError, OSError, http.client.HTTPException) as error:
        raise NoVerdict(f"lost contact with {image}: {error}") from error


# --- the verdict ------------------------------------------------------------------------------------

def _reason(answer):
    """Kestra's own explanation: 1.3 puts it in `message`, 2.x in `detail`."""
    text = (answer.get("message") or answer.get("detail")) if isinstance(answer, dict) else None
    return str(text or answer)[:1500]


def _started_after_silent(records):
    return any(r.get("negative", {}).get("outcome") not in (None, "NOT_TRIGGERED", "REJECTED") for r in records)


def _not_started(records):
    return next((r for r in records if r["outcome"] == "NOT_STARTED"), None)


def check_reference(records):
    """The original has to be usable before it is worth starting the second server."""
    if records[0]["outcome"] == "REJECTED":
        raise NoVerdict(f"the original flow was refused by the old version: {_reason(records[0]['detail'])}")
    if refused := _not_started(records):
        raise NoVerdict(f"the old version did not start the original flow: {_reason(refused['detail'])}. "
                        "Give the values of its inputs with --input NAME=VALUE")
    if _started_after_silent(records):
        raise NoVerdict("the original flow starts after --silent, so that file is not one that should leave it alone")
    if all(r["outcome"] == "NOT_TRIGGERED" for r in records):
        raise NoVerdict("the original flow did not start after --fires, so that file does not match its trigger. "
                        "Compare the namespace, id, labels and end state. A trigger that waits for two flows is not "
                        "supported yet")
    if any(r != records[0] for r in records):
        shown = "\n".join(f"  run {n}: {r['outcome']} {json.dumps(r['effects'])[:600]}" for n, r in enumerate(records, 1))
        raise NoVerdict("the original flow does something different on each run, so there is nothing to compare with. "
                        f"Look for times, random values, execution ids or parallel tasks:\n{shown}")
    if not records[0]["effects"]:
        raise NoVerdict(f"the original flow ended {records[0]['outcome']} without calling the recorder. "
                        "Add calls to http://localhost:9000/ where it touches the outside world")


def verdict(old, new):
    """Return (same, lines). kmgym.compare decides; this only explains."""
    rows, _ = compare_runs({"flow/v1": old}, {"flow/v2_observed": new})
    if rows[-1] not in ("observed: flow/v2_observed: same", "observed: flow/v2_observed: different"):
        raise NoVerdict(rows[-1])
    same = rows[-1].endswith(": same")
    want = old[0]
    if new[0]["outcome"] == "REJECTED":
        return same, [f"The new version refused the migrated flow: {_reason(new[0]['detail'])}"]
    if refused := _not_started(new):
        return same, [f"The new version did not start the migrated flow: {_reason(refused['detail'])}"]
    silent_started, missed = _started_after_silent(new), [r["outcome"] == "NOT_TRIGGERED" for r in new]
    if any(missed) and not all(missed) and not silent_started:
        raise NoVerdict(f"the migrated flow started after --fires in {missed.count(False)} of {len(new)} runs. This "
                        "happened once to a correct migration, so it is not enough to blame this one. Use more --repeats")
    # Show a run that differs, if there is one.
    got = next((r for r in new if (r["outcome"], r["effects"]) != (want["outcome"], want["effects"])), new[0])
    lines = [f"{'original':<40}  migrated"]
    for n in range(max(len(want["effects"]), len(got["effects"]))):
        left, right = ((r["effects"][n] if n < len(r["effects"]) else None) for r in (want, got))
        mark = "  " if left == right else "! "
        # json.dumps keeps control characters in a recorded call away from the terminal.
        left, right = ("-" if x is None else json.dumps(x, ensure_ascii=False)[1:-1][:200] for x in (left, right))
        lines.append(f"{mark}{left:<38}  {right}")
    ended = "did not start" if got["outcome"] == "NOT_TRIGGERED" else f"ended {got['outcome']}"
    lines.append(f"{'  ' if want['outcome'] == got['outcome'] else '! '}{'ended ' + want['outcome']:<38}  {ended}")
    if all(missed):
        lines.append("The migrated flow never started after --fires.")
    if silent_started:
        lines.append("The migrated flow started after --silent. The original did not.")
    if any(r != new[0] for r in new):
        lines.append("The migrated flow does not do the same thing on each run.")
    if same and want["outcome"] != "SUCCESS":
        lines.append(f"Note: the original flow ended {want['outcome']}. Check that this is what it does in real use.")
    return same, lines


# --- the command ------------------------------------------------------------------------------------

def say(text):
    print(text, file=sys.stderr, flush=True)


def _out_dir(path):
    if path is None:
        return None
    out = pathlib.Path(path)
    try:
        out.mkdir(parents=True, exist_ok=True)
        if any(out.iterdir()):
            raise NoVerdict(f"{out} is not empty. Choose a new folder for --out")
    except OSError as error:
        raise NoVerdict(f"cannot use {out} for --out: {error}") from error
    return out


def check(args):
    allowed = ALLOWED | set(args.allow_task)
    old_source, old_flow = load_flow(args.original, allowed)
    new_source, new_flow = load_flow(args.migrated, allowed)
    if not RECORDER_URL.search(old_source):
        raise NoVerdict(f"{args.original} never calls http://localhost:9000/, so there is nothing to compare")
    fires, silent = load_upstreams(args, allowed, (args.original, old_flow), (args.migrated, new_flow))
    inputs = parse_inputs(args.input, (args.original, old_flow), (args.migrated, new_flow))
    silent_wait = probe.NEGATIVE_WAIT_S
    longest = max((w for w in map(window_seconds, (old_flow, new_flow)) if w is not None and w < SHORT_WINDOW_S), default=None)
    if longest is not None:
        silent_wait = longest + WINDOW_GONE_S
    out = _out_dir(args.out)
    docker("version", "--format", "{{.Server.Version}}")
    recorder = start_recorder()
    say("Calls to http://localhost:9000 are sent to the recorder of this run")
    if fires and silent_wait > probe.NEGATIVE_WAIT_S:
        say(f"The trigger has a window of {longest} s, so there is a wait of {silent_wait} s before --fires: 2.x can miss "
            "a start for up to 60 s after a window has ended")
    if inputs:
        say(f"Inputs sent to both versions: {', '.join(name for name, _ in inputs)}")
    try:
        records = []
        for major, image, source, flow in (("v1", args.old_image, old_source, old_flow),
                                           ("v2", args.new_image, new_source, new_flow)):
            log_path = out / f"kestra-{major}.log" if out else None
            records.append(run_flow(image, source, flow, recorder, args.repeats, args.timeout, log_path, inputs,
                                    (fires, silent) if fires else None, silent_wait))
            if out:
                (out / f"{major}.json").write_text(json.dumps(records[-1], indent=2), encoding="utf-8")
            if major == "v1":
                check_reference(records[0])
    finally:
        recorder.shutdown()
        recorder.server_close()
    same, lines = verdict(*records)
    print("\n".join(lines))
    if fires:
        print("Execution ids and times are shown as <upstream>, <execution> and <time>, and are not compared.")
        if not silent:
            print("Not tested: whether the flow starts when it should not (--silent).")
    print(f"\nverdict: {'same' if same else 'different'}")
    return SAME if same else DIFFERENT


def _at_least(minimum):
    def parse(text):
        value = int(text)
        if value < minimum:
            raise argparse.ArgumentTypeError(f"must be at least {minimum}")
        return value
    parse.__name__ = "number"
    return parse


def _parser():
    parser = argparse.ArgumentParser(prog="kmgym")
    command = parser.add_subparsers(dest="command", required=True).add_parser(
        "check", help="compare one flow with its migrated version",
        description="Run a Kestra 1.3 flow and its migrated version on real servers and compare what they do. "
                    "Exit codes: 0 same, 1 different, 2 no verdict.")
    command.add_argument("original", help="the flow for the old version")
    command.add_argument("migrated", help="the flow for the new version")
    command.add_argument("--input", action="append", default=[], metavar="NAME=VALUE",
                         help="value for an input of the flow, the same for both versions; can be given several times. "
                              "The other inputs keep their defaults. The value can show up in the output and in --out, "
                              "so do not use a real secret")
    command.add_argument("--fires", metavar="FILE",
                         help="for a flow with a Flow trigger: a small flow that starts yours when it ends")
    command.add_argument("--silent", metavar="FILE",
                         help="for a flow with a Flow trigger: a small flow that must not start yours when it ends")
    command.add_argument("--old-image", default=OLD_IMAGE, help="default: %(default)s")
    command.add_argument("--new-image", default=NEW_IMAGE, help="default: %(default)s")
    command.add_argument("--repeats", type=_at_least(2), default=2, help="runs per version, default %(default)s")
    command.add_argument("--timeout", type=_at_least(1), default=90, help="seconds per run, default %(default)s")
    command.add_argument("--allow-task", action="append", default=[], metavar="TYPE",
                         help="also run this task type; it is executed for real, several times")
    command.add_argument("--out", metavar="DIR", help="keep the records and server logs in a new folder")
    return parser


def _terminate(*_):
    raise SystemExit(143)  # so that `finally` still removes the container


def main(argv=None):
    args = _parser().parse_args(argv)
    signal.signal(signal.SIGTERM, _terminate)
    try:
        return check(args)
    except NoVerdict as error:
        print(f"no verdict: {error}", file=sys.stderr)
        return NO_VERDICT
    except KeyboardInterrupt:
        say("stopped")
        return 130


if __name__ == "__main__":
    sys.exit(main())
