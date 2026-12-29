"""Run one 1.3 flow and its migrated version on real servers and say if they still do the same thing.

    kmgym check original.yaml migrated.yaml --input customer=acme
    kmgym check original.yaml migrated.yaml --fires failed.yaml --silent other.yaml
    kmgym check original.yaml migrated.yaml --from 2025-12-01 --to 2026-02-01

The second form is for flows with a Flow trigger (docs/specs/08-flow-triggers.md), the third for flows with a
Schedule trigger (docs/specs/09-schedules.md).
Exit codes: 0 same, 1 different, 2 no verdict (the run says nothing about the migration).
"""
import argparse
import base64
import datetime as dt
import difflib
import http.client
import itertools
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
from typing import NamedTuple

import yaml

from kmgym import k3, probe, schedules
from kmgym.compare import compare_runs
from kmgym.record import HTTP_REQUEST, PLUGIN_TYPE, RECORDER_URL, CannotRecord, judged, notes, record

OLD_IMAGE = "kestra/kestra:v1.3.52"
NEW_IMAGE = "kestra/kestra:v2.1.1"
SAME, DIFFERENT, NO_VERDICT = 0, 1, 2
READY_S = 300
DOCKER_S = 120
QUIET_S = 1  # wait after an execution ends, so a late call is not counted for the next run
MAX_BODY = 10_000_000
HOST_ALIAS = "kmgym-recorder"

FLOW_TRIGGER = "io.kestra.plugin.core.trigger.Flow"
SCHEDULE = k3.SCHEDULE
CONDITION = "io.kestra.plugin.core.condition."
# 2.x ignores a trigger window that has ended until a loop deletes it, every 60 s (spec 08). `--silent` opens one, so
# with a short window `--fires` has to wait until it is gone. With a longer one at most one repeat can be missed.
SHORT_WINDOW_S = 150
WINDOW_GONE_S = 70  # after the end of the window: 60 s for the loop and 10 s to spare
WINDOW_KEYS = {"window", "lookback", "every"}
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)(?:\.\d+)?S)?)?", re.I)

MAX_DATES = schedules.MAX_DATES
SHOWN_DATES = 10
RUNS_ON = "https://github.com/kestra-io/kestra/issues/22366"
# Added to the recorder address in schedule mode, and taken out again by the recorder. What follows the address in the
# file of the user starts with "/" or "?", so the two cannot be confused.
ID_TAG = "-{{ execution.id }}"
CONTROL = "control-"  # before the id in the calls of our own control flow, which also runs live once a day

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


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, (dict, list)):
        for part in [*node, *node.values()] if isinstance(node, dict) else node:
            yield from _strings(part)


def load_flow(path, allowed, recorded=None, new=False):
    """Return (source, flow), or raise NoVerdict if this command cannot test the flow safely.

    With a list for `recorded`, outside tasks are replaced by calls to the recorder and added to it (spec 14).
    """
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
                         and triggers[0].get("type") in (FLOW_TRIGGER, SCHEDULE)):
        raise NoVerdict(f"{path}: these 'triggers' are not supported yet, only a single one of type {FLOW_TRIGGER} "
                        f"or {SCHEDULE}. Remove that section to test only the tasks")
    if _has_schedule(flow):
        _refuse_schedule(path, flow)
    for item in _inputs(flow):
        for kind in (item.get("type"), item.get("itemType")):
            if str(kind).upper() in REFUSED_INPUTS:
                raise NoVerdict(f"{path}: input {item.get('id')!r} has type {kind}, which is not supported. "
                                "Replace it with a STRING input and a harmless value in both files")
    if recorded is not None:
        try:
            source, tasks = record(source, allowed, new)
        except CannotRecord as error:
            raise NoVerdict(f"{path}: --record does not work here: {error}") from error
        recorded += tasks
        flow = yaml.safe_load(source)
    runs = judged(flow, allowed) if recorded and new else flow
    _refuse_outside_calls(path, runs, allowed)
    # The text of a recorded task is quoted once more, which can hide a use from a search in the source.
    found = next(filter(None, map(NEEDS_SETUP.search, _strings(runs))), None) if recorded else NEEDS_SETUP.search(source)
    if found:
        raise NoVerdict(f"{path}: the flow uses {found.group(1).rstrip('.(')!r}, which the test server does not have. "
                        "Replace it with a fixed value in both files")
    return source, flow


def _has_schedule(flow):
    return bool(flow.get("triggers")) and flow["triggers"][0]["type"] == SCHEDULE


def _refuse_schedule(path, flow):
    trigger = flow["triggers"][0]
    for key in ("id", "cron"):
        if not isinstance(trigger.get(key), str) or not trigger[key]:
            raise NoVerdict(f"{path}: the Schedule trigger needs a text '{key}'")
    if trigger.get("allowConcurrent", False) is not False:
        raise NoVerdict(f"{path}: 'allowConcurrent' is not supported, because the calls of two dates could mix. "
                        "Remove it in both files")
    if any(item.get("disabled", False) is not False for item in (flow, trigger)):
        raise NoVerdict(f"{path}: the flow or its trigger is 'disabled', so it would not start. Remove that in both files")


def _moment(option, text):
    """A --from or --to in UTC. Kestra gets the edges to the second, but whole minutes are enough to choose them."""
    try:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d(T\d\d:\d\dZ)?", text, re.ASCII):
            raise ValueError
        at = dt.datetime.strptime(text, "%Y-%m-%dT%H:%MZ" if "T" in text else "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        raise NoVerdict(f"{option} needs a date such as 2025-12-01, or a time in UTC such as 2025-12-01T20:00Z, "
                        f"not {text!r}") from None
    if at.year < 1970:
        raise NoVerdict(f"{option} {text} is before 1970")
    if at.timestamp() > time.time():
        raise NoVerdict(f"{option} {text} is in the future. Only past dates can be replayed")
    return at


def load_window(args, *flows):
    """Return (from, to) for flows with a Schedule trigger, or None for others. `flows` is a list of (path, flow)."""
    scheduled = [path for path, flow in flows if _has_schedule(flow)]
    if not scheduled:
        if args.start is not None or args.end is not None:
            raise NoVerdict("--from and --to are for flows with a Schedule trigger, and neither flow has one")
        return None
    if len(scheduled) < len(flows):
        raise NoVerdict(f"only {scheduled[0]} has a Schedule trigger, so there is nothing to replay on the other side. "
                        "Remove the 'triggers' in both files to test only the tasks")
    if args.fires or args.silent:
        raise NoVerdict("--fires and --silent are for flows with a Flow trigger, and these have a Schedule trigger")
    if args.input:
        raise NoVerdict("--input cannot be used for a flow with a trigger, because the trigger supplies the inputs")
    if args.start is None or args.end is None:
        raise NoVerdict("a flow with a Schedule trigger needs --from and --to: the past dates to test, in UTC. Choose "
                        "them so that the flow should run on some of the dates and, if it has conditions, not on others. "
                        "For a schedule that runs once a day or less: --from 2025-12-01 --to 2026-02-01")
    start, end = _moment("--from", args.start), _moment("--to", args.end)
    if start >= end:
        raise NoVerdict(f"--from {args.start} is not before --to {args.end}")
    return start, end


def _http_uris(root):
    """The `uri` values of all http.Request tasks and of their plugin defaults, as YAML nodes with their position."""
    nodes, seen, found = [root], set(), {}
    while nodes:
        node = nodes.pop()
        if id(node) in seen:  # an alias, which can also point back to its own parent
            continue
        seen.add(id(node))
        if isinstance(node, yaml.SequenceNode):
            nodes += node.value
        elif isinstance(node, yaml.MappingNode):
            nodes += [value for _, value in node.value]
            entries = {key.value: value for key, value in node.value if isinstance(key, yaml.ScalarNode)}
            if getattr(entries.get("type"), "value", None) != HTTP_REQUEST:
                continue
            defaults = entries.get("values")
            if isinstance(defaults, yaml.MappingNode):
                entries["values"] = next((value for key, value in defaults.value if key.value == "uri"), None)
            for value in (entries.get("uri"), entries.get("values")):
                if isinstance(value, yaml.ScalarNode):
                    found[value.start_mark.index] = value
    return [found[at] for at in sorted(found, reverse=True)]


def tag_requests(source, url):
    """`source` with the address of the recorder, and with the id of the execution in it for every http.Request.

    An address where the id cannot be placed without changing anything else stays without one. Its calls are then
    assigned by time.
    """
    def plain(text):
        return RECORDER_URL.sub(url, text)

    def without_tag(text):
        return yaml.safe_load(text.replace(url + ID_TAG, url))

    tagged = source
    for node in _http_uris(yaml.compose(source, Loader=yaml.SafeLoader)):  # the last one first, so positions stay right
        start, end = node.start_mark.index, node.end_mark.index
        match = RECORDER_URL.search(source, start, end)
        if not match:
            continue
        if node.style is None and match.start() == start:  # without quotes, "{" is not allowed everywhere
            new = json.dumps(url + ID_TAG + node.value[match.end() - start:], ensure_ascii=False)
            tried = tagged[:start] + new + tagged[end:]
        else:
            tried = tagged[:match.start()] + url + ID_TAG + tagged[match.end():]
        try:
            loaded = yaml.safe_load(plain(tried))
        except yaml.YAMLError:
            continue
        wanted = yaml.safe_load(plain(source))
        if _tags_outside_requests(loaded) or without_tag(plain(tried)) != wanted:
            continue
        tagged = tried
    return plain(tagged)


def _tags_outside_requests(flow):
    """An alias can use the same text in another place, where the id does not belong."""
    def count(node):
        if isinstance(node, str):
            return node.count(ID_TAG)
        if isinstance(node, dict):
            return sum(map(count, [*node, *node.values()]))
        return sum(map(count, node)) if isinstance(node, list) else 0
    in_requests = 0
    for item in _dicts(flow):
        if item.get("type") == HTTP_REQUEST:
            values = item.get("values") if isinstance(item.get("values"), dict) else {}
            in_requests += count(item.get("uri")) + count(values.get("uri"))
    return count(flow) != in_requests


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
    """Return (fires, silent) as (source, flow) pairs. `silent` can be None, and both are without a trigger.

    The two can share a namespace and id, for a trigger that looks at an output or a label of one flow (spec 10)."""
    if not any(flow.get("triggers") for _, flow in flows):
        if args.fires or args.silent:
            raise NoVerdict("--fires and --silent are for flows with a Flow trigger, and neither flow has one")
        return None, None
    if not args.fires:
        raise NoVerdict("a flow with a Flow trigger needs --fires FILE: a small flow that starts yours when it ends")
    if args.input:
        raise NoVerdict("--input cannot be used for a flow with a trigger, because the trigger supplies the inputs")
    taken, loaded = {_key(flow) for _, flow in flows}, []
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
        if _key(flow) in taken:
            raise NoVerdict(f"{path}: your own flow has the same namespace and id. Give this one its own id")
        if loaded and loaded[0][0] == source:
            raise NoVerdict(f"{path}: --fires and --silent are the same flow, so it cannot both start yours and not")
        loaded.append((source, flow))
    return loaded


def _key(flow):
    return flow["namespace"], flow["id"]


def _refuse_outside_calls(path, flow, allowed):
    in_trigger = list(_dicts(flow.get("triggers")))
    defaults = flow.get("pluginDefaults") if isinstance(flow.get("pluginDefaults"), list) else []
    for item in _dicts(flow):
        kind = item.get("type")
        if not isinstance(kind, str) or not PLUGIN_TYPE.fullmatch(kind):
            continue
        name = f"{path}: {item.get('id') or 'an entry without an id'} ({kind})"
        if any(item is entry for entry in defaults):
            name = f"{path}: the pluginDefaults of {kind}"
        if any(item is part for part in in_trigger) and (kind in (FLOW_TRIGGER, SCHEDULE) or kind.startswith(CONDITION)):
            continue
        if kind not in allowed:
            raise NoVerdict(f"{name} could touch a real service, and this command runs the flow several times. "
                            "Add --record to compare what it is given without running it, replace it with a call to "
                            f"http://localhost:9000/, or add --allow-task {kind} if it is safe to run")
        if kind == HTTP_REQUEST:
            values = item.get("values") if isinstance(item.get("values"), dict) else {}
            for uri in (item.get("uri"), values.get("uri")):
                if uri is not None and not (isinstance(uri, str) and RECORDER_URL.match(uri)):
                    raise NoVerdict(f"{name} calls {uri!r}. Point it at http://localhost:9000/ so nothing real is called")


# --- the recorder -----------------------------------------------------------------------------------

class Call(NamedTuple):
    text: str
    execution: str | None  # from ID_TAG
    at: float  # when it arrived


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
        at, prefix = time.time(), f"/{self.server.token}"
        if not self.path.startswith(prefix):
            self.send_error(404)
            return
        tag = re.match(r"(?:-([^/?]*))?", self.path[len(prefix):])
        url = urllib.parse.urlsplit(self.path[len(prefix) + tag.end():])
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
            self.server.calls.append(Call(f"{text} {body}" if body else text, tag[1], at))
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

    def take_calls(self):
        with self.lock:
            calls, self.calls = self.calls, []
        if self.problem:
            raise NoVerdict(self.problem)
        return calls

    def forget(self):
        """Drop what came after the last `take_calls`: the late calls of a server that is gone."""
        with self.lock:
            self.calls, self.problem = [], None

    def take(self):
        return [call.text for call in self.take_calls()]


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
    recorder.forget()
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
        self.one_id = _share_id(fires, silent)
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

    def _run_upstream(self, upstream, ids):
        source, flow = upstream
        if self.one_id:
            _save_upstream("PUT", source, flow)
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


def _share_id(fires, silent):
    return silent is not None and _key(fires[1]) == _key(silent[1])


def _save_upstream(method, source, flow):
    path = "/flows" if method == "POST" else f"/flows/{flow['namespace']}/{flow['id']}"
    status, answer = probe.call(method, path, source.encode(), "application/x-yaml")
    if status >= 300:
        raise NoVerdict(f"Kestra did not save {flow['id']}, a file for --fires or --silent: {_reason(answer)}")


def _run_triggered(flow, upstreams, silent_wait, recorder, repeats, timeout):
    fires, silent = upstreams
    _save_upstream("POST", *fires)
    if silent and not _share_id(fires, silent):  # with one id, each file is saved again just before it runs
        _save_upstream("POST", *silent)
    time.sleep(probe.REGISTER_WAIT_S)
    runs = TriggerRuns(flow, fires, silent, silent_wait, recorder, timeout)
    records = []
    for n in range(repeats):
        say(f"  run {n + 1} of {repeats}")
        records.append({"save_status": 200, **runs.round()})
    return records


def _save(source):
    """Return the record of a flow that Kestra refuses, or None if it was saved."""
    status, answer = probe.call("POST", "/flows", source.encode(), "application/x-yaml")
    if status in (400, 422):
        return {"save_status": status, "outcome": "REJECTED", "detail": answer}
    if status >= 300:
        raise NoVerdict(f"Kestra could not save the flow: {status} {str(answer)[:500]}")
    return None


class Replay(k3.Backfill):
    """The replay of one saved flow over a window. K3 follows a replay by the calls of its own flows, and this one by
    the executions on the server, because the flow of a user does not have to call anything on every date."""

    def __init__(self, source, flow, window, major, timeout, expected=None):
        # Not super().__init__: it only accepts the fixed windows of K3.
        self.source, self.flow_id, self.namespace, self.major = source, flow["id"], flow["namespace"], major
        self.trigger, self.timeout, self.expected = flow["triggers"][0], timeout, expected
        # One second earlier: both versions also run a date that is exactly on the end (spec 09, answer 3).
        self.window = k3.Window(*((at - dt.timedelta(seconds=1)).strftime(schedules.SECOND) for at in window),
                                first="", step=None, cron="")
        self.settle = k3.QUIET_S if flow.get("afterExecution") else QUIET_S
        self.requested = self.seen = False
        self.count, self.ended = 0, None
        self.runs, self.first_seen, self.last_end = {}, {}, 0
        self.saved_at = self.quiet_since = time.time()

    def _sent(self):
        """The executions by kind, in the place of the calls that K3 counts."""
        by_kind = {"window": [], "after_end": [], "live": []}
        for execution, state in k3._executions(self.namespace, self.flow_id).items():
            run = self.runs.get(execution)
            if run is None or run["ended"] is None:
                run = self.runs[execution] = schedules.run_of(execution)
                run["kind"] = self._kind(run["date"][:16].replace("T", " "))
                now = time.time()
                since = self.first_seen.setdefault(execution, now)
                if run["kind"] == "window":
                    if run["ended"] is not None:
                        self.last_end = now
                    elif now - since > self.timeout:
                        raise NoVerdict(f"an execution was still {state} after {self.timeout} s. "
                                        "Use --timeout if the flow needs longer")
            run["state"] = state
            by_kind[run["kind"]].append(run)
        return by_kind

    def _request(self):
        reply = super()._request()
        # 1.3 answers with the first date that passes the conditions. If that is after the end, the replay has no dates
        # and is over within a second, so it may never be seen running.
        first = reply.get("nextExecutionDate") if self.major == "v1" and isinstance(reply, dict) else None
        if first and schedules.moment(first) > schedules.moment(self.window.end):
            self.seen = True

    def _finished(self):
        over = super()._finished()
        if self.count > MAX_DATES:
            raise NoVerdict(f"{self.flow_id} starts on more than {MAX_DATES} dates between --from and --to. "
                            "Choose a shorter window")
        if self.expected and self.ended and self.count >= self.expected:
            return True
        return over

    def run(self):
        """Replay the window and return the executions by kind."""
        try:
            while not self._finished():
                time.sleep(1 if self.seen else 0.2)  # the replay of a few dates can be over within a second
            while True:
                runs = self._sent()
                if all(run["ended"] is not None for run in runs["window"]) and time.time() - self.last_end >= self.settle:
                    return runs
                time.sleep(1)
        except probe.HarnessError as error:
            raise NoVerdict(f"the replay of {self.flow_id} gave no answer: {error}") from error


def _small_flow(name, trigger, task):
    """A flow of our own with a Schedule trigger, saved on the server."""
    flow = {"id": name, "namespace": "kmgym.ready", "tasks": [{"id": "only", **task}],
            "triggers": [{"id": "schedule", "type": SCHEDULE, **trigger}]}
    source = yaml.safe_dump(flow, sort_keys=False, width=1000)
    return source, flow, _save(source)


def _check_replay(recorder, major):
    """A daily flow has to start on its three dates, with its id in the calls. Otherwise "it did not start" proves
    nothing."""
    uri = f"{recorder.url}{ID_TAG.replace('-', '-' + CONTROL, 1)}/control"
    source, flow, refused = _small_flow("control", {"cron": "0 11 * * *"}, {"type": HTTP_REQUEST, "uri": uri})
    if refused:
        raise NoVerdict(f"the test server did not save a simple flow with a trigger: {_reason(refused['detail'])}")
    window = [schedules.moment(at) for at in (schedules.CONTROL.start, schedules.CONTROL.end)]
    runs = Replay(source, flow, window, major, 90, expected=len(schedules.THREE)).run()["window"]
    if sorted(run["date"] for run in runs) != schedules.THREE:
        raise NoVerdict("a simple flow with a Schedule trigger did not start on exactly its three dates on the test "
                        "server, so this run cannot tell if yours works. Try again")
    if sorted(call.execution or "" for call in recorder.take_calls()) != sorted(CONTROL + run["id"] for run in runs):
        raise NoVerdict("the test server did not put the id of the execution into the calls of a simple flow, so this "
                        "run cannot tell which call belongs to which date")


def _has_conditions(flow):
    return any(item.get(key) for item in (flow, flow["triggers"][0]) for key in ("conditions", "scheduleConditions", "when"))


def _dates_before_conditions(flow, window, major):
    trigger = {key: flow["triggers"][0][key] for key in ("cron", "timezone", "withSeconds") if key in flow["triggers"][0]}
    source, small, refused = _small_flow("dates-before-conditions", trigger, {"type": f"{CORE}log.Log", "message": "ok"})
    if refused:
        raise NoVerdict(f"the old version refused the schedule of the original flow: {_reason(refused['detail'])}")
    return len(Replay(source, small, window, major, 90).run()["window"])


def _assign(calls, runs):
    """Return (calls by execution id, number of calls that were assigned by time)."""
    ordered = sorted(runs, key=lambda run: run["created"])
    found, by_time = {run["id"]: [] for run in ordered}, 0
    for call in calls:
        owner = call.execution
        if owner is None:
            started = [run for run in ordered if run["created"] <= call.at]
            if not started:
                raise NoVerdict("a call without an execution id arrived before the first execution, so it is not clear "
                                "which date it belongs to")
            owner = started[-1]["id"]
            by_time += started[-1]["kind"] == "window"
        elif owner.startswith(CONTROL):
            continue
        elif owner not in found:
            raise NoVerdict(f"a call came from execution {owner}, which is not one of this flow")
        found[owner].append(call.text)
    return found, by_time


def _replay_record(replay, recorder):
    replay.run()
    calls = recorder.take_calls()  # before the executions are read, so the server knows every sender
    runs = replay._sent()
    everything = [run for kind in runs.values() for run in kind]
    ordered = sorted(everything, key=lambda run: run["created"])
    for before, after in zip(ordered, ordered[1:]):
        if "window" in (before["kind"], after["kind"]) and (before["ended"] is None or before["ended"] > after["created"]):
            raise NoVerdict(f"the executions of {before['date']} and {after['date']} overlap, so it is not clear which "
                            "calls belong to which date")
    found, by_time = _assign(calls, everything)
    dates = []
    for run in sorted(runs["window"], key=lambda run: (run["date"], run["created"])):
        texts = found[run["id"]]
        for other in everything:
            texts = [text.replace(other["id"], "<execution>") for text in texts]
        dates.append({"date": run["date"], "outcome": run["state"], "effects": texts})
    return {"save_status": 200, "outcome": "+".join(sorted({date["outcome"] for date in dates})) or "NOT_TRIGGERED",
            "effects": [line for date in dates for line in (f"{date['date']} {date['outcome']}", *date["effects"])],
            "dates": dates, "after_end": len(runs["after_end"]), "live": len(runs["live"]), "by_time": by_time}


def run_schedule(image, major, source, flow, window, recorder, repeats, timeout, out=None):
    """Return one record per run. Each run has its own server: deleting a flow can shut down 1.3.52 (spec 09)."""
    pull(image)
    records = []
    try:
        for n in range(repeats):
            say(f"Starting {image}, run {n + 1} of {repeats}")
            with Server(image, out / f"kestra-{major}-{n + 1}.log" if out else None):
                _check_connection(recorder)
                _check_replay(recorder, major)
                before = None
                if major == "v1" and n == 0 and _has_conditions(flow):
                    say("  counting the dates before conditions")
                    before = _dates_before_conditions(flow, window, major)
                refused = _save(tag_requests(source, recorder.url))
                if refused:
                    return [refused]
                say("  replaying the dates")
                records.append(_replay_record(Replay(source, flow, window, major, timeout), recorder))
                if before is not None:
                    records[-1]["before_conditions"] = before
    except (probe.HarnessError, OSError, http.client.HTTPException) as error:
        raise NoVerdict(f"lost contact with {image}: {error}") from error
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

def _plain(text):
    """The text without anything that can control a terminal, such as colours or a change of the reading direction."""
    return "".join(c if c.isprintable() and c != "\\" else json.dumps(c)[1:-1] for c in text)


def _reason(answer):
    """Kestra's own explanation: 1.3 puts it in `message`, 2.x in `detail`."""
    text = (answer.get("message") or answer.get("detail")) if isinstance(answer, dict) else None
    return "\n".join(map(_plain, str(text or answer)[:1500].split("\n")))


def _started_after_silent(records):
    return any(r.get("negative", {}).get("outcome") not in (None, "NOT_TRIGGERED", "REJECTED") for r in records)


def _not_started(records):
    return next((r for r in records if r["outcome"] == "NOT_STARTED"), None)


def _check_saved(records):
    if records[0]["outcome"] == "REJECTED":
        raise NoVerdict(f"the original flow was refused by the old version: {_reason(records[0]['detail'])}")


def _check_calls(record):
    if not record["effects"]:
        raise NoVerdict(f"the original flow ended {record['outcome']} without calling the recorder. "
                        "Add calls to http://localhost:9000/ where it touches the outside world")


def check_reference(records):
    """The original has to be usable before it is worth starting the second server."""
    _check_saved(records)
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
    _check_calls(records[0])


def _compare(old, new):
    rows, _ = compare_runs({"flow/v1": old}, {"flow/v2_observed": new})
    if rows[-1] not in ("observed: flow/v2_observed: same", "observed: flow/v2_observed: different"):
        raise NoVerdict(rows[-1])
    return rows[-1].endswith(": same")


def _call_rows(left, right):
    """The rows for one call. Of a call with more lines, such as a recorded task, only the lines that differ."""
    if left == right and "\n" in left:
        return [(left.split("\n")[0] + " ...",) * 2]
    if "\n" not in (left or "") + (right or ""):
        return [(left, right)]
    a, b = ((text or "").split("\n") if text is not None else [] for text in (left, right))
    rows = [(a[0], b[0])] if a and b and a[0] == b[0] else []
    for kind, i, k, m, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if kind != "equal":
            rows += itertools.zip_longest(a[i:k], b[m:n])
    return rows


def _table(want, got):
    rows = []
    for left, right in itertools.zip_longest(want["effects"], got["effects"]):
        for left, right in _call_rows(left, right):
            mark = "  " if left == right else "! "
            # Without this, two long lines that differ late would look the same.
            skip = len(os.path.commonprefix([left or "", right or ""])) - 40 if left != right else 0
            left, right = ("..." + x[skip:] if x is not None and skip > 100 else x for x in (left, right))
            rows.append((mark, *("-" if x is None else _plain(x)[:200] for x in (left, right))))
    ended = "did not start" if got["outcome"] == "NOT_TRIGGERED" else f"ended {got['outcome']}"
    rows.append(("  " if want["outcome"] == got["outcome"] else "! ", f"ended {want['outcome']}", ended))
    width = min(60, max(38, *(len(left) for _, left, _ in rows)))
    return [f"{'original':<{width + 2}}  migrated", *(f"{mark}{left:<{width}}  {right}" for mark, left, right in rows)]


def verdict(old, new):
    """Return (same, lines). kmgym.compare decides; this only explains."""
    same = _compare(old, new)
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
    lines = _table(want, got)
    if all(missed):
        lines.append("The migrated flow never started after --fires.")
    if silent_started:
        lines.append("The migrated flow started after --silent. The original did not.")
    if any(r != new[0] for r in new):
        lines.append("The migrated flow does not do the same thing on each run.")
    if same and want["outcome"] != "SUCCESS":
        lines.append(f"Note: the original flow ended {want['outcome']}. Check that this is what it does in real use.")
    return same, lines


def _by_date(record):
    """Date -> its runs. More than one run for a date is possible, and is then compared like any other difference."""
    found = {}
    for run in record["dates"]:
        found.setdefault(run["date"], []).append({"outcome": run["outcome"], "effects": run["effects"]})
    return found


def _shown(date):
    at = dt.datetime.strptime(date, schedules.SECOND)
    return at.strftime("%a %Y-%m-%d %H:%M:%S UTC" if at.second else "%a %Y-%m-%d %H:%M UTC")


def _first_change(want, got):
    """The first date that both have and on which they do not do the same, as (date, want, got)."""
    for date in sorted(want.keys() & got.keys()):
        if want[date] != got[date]:
            left, right = want[date], got[date]
            n = next((n for n, pair in enumerate(zip(left, right)) if pair[0] != pair[1]), min(len(left), len(right)))
            nothing = {"outcome": "NOT_TRIGGERED", "effects": []}
            return date, *(runs[n] if n < len(runs) else nothing for runs in (left, right))
    return None


def check_schedule_reference(records):
    _check_saved(records)
    if not any(record["dates"] for record in records):
        raise NoVerdict("the original flow never starts between --from and --to, so there is nothing to compare with. "
                        "Choose dates that contain one on which it should run")
    first = _by_date(records[0])
    for n, record in enumerate(records[1:], 2):
        other = _by_date(record)
        if apart := sorted(first.keys() ^ other.keys()):
            raise NoVerdict(f"the original flow does not start on the same dates in each run: {_shown(apart[0])} is only "
                            f"in one of run 1 and run {n}. Try again")
        if change := _first_change(first, other):
            shown = "\n".join(f"  run {run}: {r['outcome']} {json.dumps(r['effects'])[:600]}"
                              for run, r in ((1, change[1]), (n, change[2])))
            raise NoVerdict("the original flow does something different on each run, so there is nothing to compare "
                            f"with. Look for the current time, random values or parallel tasks. {_shown(change[0])}:\n{shown}")
    before = records[0].get("before_conditions")
    if before is not None and before < len(first):
        raise NoVerdict(f"the original flow starts on {len(first)} dates, but its schedule without the conditions only on "
                        f"{before}. This should not be possible. Try again")
    _check_calls({"outcome": records[0]["outcome"], "effects": [e for r in records[0]["dates"] for e in r["effects"]]})


def schedule_verdict(old, new):
    """`verdict` for flows with a Schedule trigger: first the dates, then what the flow did on them."""
    same = _compare(old, new)
    if new[0]["outcome"] == "REJECTED":
        return same, [f"The new version refused the migrated flow: {_reason(new[0]['detail'])}"]
    want, got = _by_date(old[0]), [_by_date(record) for record in new]
    everywhere = set(got[0]).intersection(*got)
    apart = sorted([*((date, "only original") for date in want if not any(date in run for run in got)),
                    *((date, "only migrated") for date in everywhere - want.keys())])
    change = next(filter(None, (_first_change(want, run) for run in got)), None)
    unsteady = sorted(set().union(*got) - everywhere)
    if not same and not apart and not change:
        raise NoVerdict(f"the migrated flow started on some dates in only a part of its runs, the first is "
                        f"{_shown(unsteady[0])}, and nothing else differs. That is not enough to blame the migration. "
                        "Use more --repeats")
    counts = " / ".join(str(n) for n in dict.fromkeys(map(len, got)))
    lines = []
    if "before_conditions" in old[0]:
        lines.append(f"dates before conditions: {old[0]['before_conditions']}")
    lines.append(f"original: {len(want)} dates     migrated: {counts} dates")
    lines += [f"! {_shown(date)}   {side}" for date, side in apart[:SHOWN_DATES]]
    if len(apart) > SHOWN_DATES:
        lines.append(f"  ... {len(apart) - SHOWN_DATES} more")
    if unsteady:
        lines.append("The migrated flow does not start on the same dates in each run.")
    if change:
        lines += ["", f"The first date on which the two do something different, {_shown(change[0])}:", *_table(*change[1:])]
    elif shared := sorted(want.keys() & got[0].keys()):
        lines += ["", f"Both do the same on every date that they share. The first, {_shown(shared[0])}:",
                  *_table(want[shared[0]][0], got[0][shared[0]][0])]
    failed = sum(run["outcome"] != "SUCCESS" for run in old[0]["dates"])
    if same and failed:
        lines.append(f"Note: the original flow did not end SUCCESS on {failed} of its dates. Check that this is what it "
                     "does in real use.")
    return same, lines


def schedule_notes(records, flows):
    """What was left out and what the run cannot tell."""
    old, everything = records[0][0], [record for runs in records for record in runs if "dates" in record]
    notes = ["Execution ids are shown as <execution>, and are not compared."]
    if after := max((record["after_end"] for record in everything), default=0):
        notes.append(f"Left out: {after} dates after --to. A replay of 2.x does not stop at its end ({RUNS_ON}).")
    if live := max((record["live"] for record in everything), default=0):
        notes.append(f"Left out: {live} dates on which the flow started by itself while the check ran.")
    if by_time := max((record["by_time"] for record in everything), default=0):
        notes.append(f"{by_time} calls had no execution id and were assigned to a date by their time. This can be wrong if "
                     "the clocks of this machine and of the container differ.")
    if any(flow.get("afterExecution") for flow in flows):
        notes.append(f"Calls of 'afterExecution' that come more than {k3.QUIET_S} s after the last date are missed.")
    if old.get("before_conditions") == len(old["dates"]):
        notes.append("Not tested: whether the conditions keep the flow from running. They never did between these dates.")
    if any("timezone" not in flow["triggers"][0] for flow in flows):
        notes.append("Not tested: the time zone of your server. A trigger without 'timezone' can depend on it, and the "
                     "test servers use UTC.")
    return notes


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
    old_tasks, new_tasks = ([], []) if args.record else (None, None)
    old_source, old_flow = load_flow(args.original, allowed, old_tasks)
    new_source, new_flow = load_flow(args.migrated, allowed, new_tasks, new=True)
    if not RECORDER_URL.search(old_source):
        raise NoVerdict(f"{args.original} never calls http://localhost:9000/, so there is nothing to compare")
    window = load_window(args, (args.original, old_flow), (args.migrated, new_flow))
    fires, silent = (None, None) if window else load_upstreams(
        args, allowed, (args.original, old_flow), (args.migrated, new_flow))
    inputs = parse_inputs(args.input, (args.original, old_flow), (args.migrated, new_flow))
    silent_wait = probe.NEGATIVE_WAIT_S
    longest = max((w for w in map(window_seconds, (old_flow, new_flow)) if w is not None and w < SHORT_WINDOW_S), default=None)
    if longest is not None:
        silent_wait = longest + WINDOW_GONE_S
    out = _out_dir(args.out)
    if out and args.record:
        for name, source in (("original", old_source), ("migrated", new_source)):
            (out / f"{name}-as-sent.yaml").write_text(source, encoding="utf-8")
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
            if window:
                records.append(run_schedule(image, major, source, flow, window, recorder, args.repeats, args.timeout, out))
            else:
                log_path = out / f"kestra-{major}.log" if out else None
                records.append(run_flow(image, source, flow, recorder, args.repeats, args.timeout, log_path, inputs,
                                        (fires, silent) if fires else None, silent_wait))
            if out:
                (out / f"{major}.json").write_text(json.dumps(records[-1], indent=2), encoding="utf-8")
            if major == "v1":
                (check_schedule_reference if window else check_reference)(records[0])
    finally:
        recorder.shutdown()
        recorder.server_close()
    same, lines = (schedule_verdict if window else verdict)(*records)
    print("\n".join(lines))
    if window:
        print("\n" + "\n".join(schedule_notes(records, (old_flow, new_flow))))
    if fires:
        print("Execution ids and times are shown as <upstream>, <execution> and <time>, and are not compared.")
        if not silent:
            print("Not tested: whether the flow starts when it should not (--silent).")
    if args.record and (lines := notes(old_tasks, new_tasks, records[0][0]["effects"])):
        print("\n" + "\n".join(lines))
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
    command.add_argument("--from", dest="start", metavar="DATE",
                         help="for a flow with a Schedule trigger: the first past date to replay, such as 2025-12-01 or "
                              "2025-12-01T20:00Z, in UTC")
    command.add_argument("--to", dest="end", metavar="DATE",
                         help="for a flow with a Schedule trigger: the end of the replay, in UTC and not included")
    command.add_argument("--old-image", default=OLD_IMAGE, help="default: %(default)s")
    command.add_argument("--new-image", default=NEW_IMAGE, help="default: %(default)s")
    command.add_argument("--repeats", type=_at_least(2), default=2, help="runs per version, default %(default)s")
    command.add_argument("--timeout", type=_at_least(1), default=90, help="seconds per run, default %(default)s")
    command.add_argument("--allow-task", action="append", default=[], metavar="TYPE",
                         help="also run this task type; it is executed for real, several times")
    command.add_argument("--record", action="store_true",
                         help="do not run tasks that could touch a real service: send their properties to the recorder "
                              "instead, and compare those. Your files are not changed")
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
