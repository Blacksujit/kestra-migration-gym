"""K3 of spec 04 (Amendment 11): corpus flows with a Schedule trigger, backfilled over a fixed window on both versions.

`build` turns the tool outputs into case folders under corpus/k3/, `run` backfills them on one server
and `merge` checks that both result files are complete and that the control flows fired on every tick.
"""
import argparse
import collections
import datetime as dt
import difflib
import json
import pathlib
import re
import sys
import threading
import time
import urllib.parse
from http.server import ThreadingHTTPServer
from typing import NamedTuple

import yaml

from kmgym import k1, k2, probe

ROOT = "corpus/k3"
SCHEDULE = "io.kestra.plugin.core.trigger.Schedule"
OBSERVED = "v2_observed_kestra_migrate"
MINUTE = "%Y-%m-%d %H:%M"
AT_ONCE = 8  # flows on one server; with 12, 1.3.52 needed 8 s per tick instead of 1 (Amendment 11)
QUIET_S = 20  # no new date for this long after the backfill ended
BEGIN_S = 90
DEADLINE_S = 1500  # 1.3.52 needs about 1150 s for both repeats of schedule_date_range (Amendment 11)
EXECUTIONS_END_S = 60
_GENERATED = {"v1.yaml", f"{OBSERVED}.yaml", "kestra_migrate.log", "ADAPTATION.diff", "source.txt"}


class Window(NamedTuple):
    start: str
    end: str
    first: str  # first tick of the control flow
    step: dt.timedelta
    cron: str  # of the control flow


WINDOWS = {
    "daily": Window("2025-12-01T00:00:00Z", "2026-02-01T00:00:00Z", "2025-12-01 11:00", dt.timedelta(days=1), "0 11 * * *"),
    "hourly": Window("2025-12-29T00:30:00Z", "2026-01-05T00:30:00Z", "2025-12-29 01:00", dt.timedelta(hours=1), "@hourly"),
    "every_5_minutes": Window("2025-12-31T20:02:00Z", "2026-01-01T04:02:00Z", "2025-12-31 20:05", dt.timedelta(minutes=5),
                              "*/5 * * * *"),
}


class Case(NamedTuple):
    name: str
    v1: int  # predicted number of dates, written in Amendment 11 before the first run
    v2: int


def _both(stem, v1, v2):
    """A flow that is in the corpus twice, as a blueprint and as its sanity check."""
    name = stem.replace("-", "_")
    return {f"example-blueprints/{stem}.yaml": Case(name, v1, v2),
            f"sanitychecks/blueprints/{stem}.yaml": Case(f"sanity_{name}", v1, v2)}


def _original(name, v1, v2):
    return {f"original-condition-flows/{name}.yaml": Case(name, v1, v2)}


CASES = {
    **_both("every-monday", 2, 2),
    **_both("schedule-condition-datetimebetween", 0, 0),
    **_both("schedule-condition-dayweek", 9, 9),
    **_both("schedule-condition-dayweekinmonth", 2, 2),
    **_both("schedule-condition-not", 53, 53),
    **_both("schedule-condition-or", 18, 18),
    **_both("schedule-condition-publicholiday", 2, 2),
    **_both("schedule-condition-timebetween", 56, 63),
    **_both("schedule-condition-weekend", 17, 17),
    **_original("schedule_date_range", 49, 49),
    **_original("schedule_day_week", 24, 24),
    **_original("schedule_day_week_in_month", 2, 2),
    **_original("schedule_day_week_monday", 9, 9),
    **_original("schedule_public_holiday", 2, 2),
    **_original("schedule_weekend", 17, 17),
    **_original("schedule_workdays_not", 43, 62),
    "sanitychecks/blueprints/taxi-trip-data.yaml": Case("taxi_trip_data", 2, 2),
}
# The other Schedule flows with only core or sink tasks. `build` fails if the corpus holds one that is in neither list.
NOT_K3 = {
    "additional-test-cases/calendar-custom-date.yaml": "2.1.1 refuses the output, with a warning; counted in C11(a)",
    "example-blueprints/copy-flows-to-new-tenant.yaml": "uses secret() against a real API",
    "example-blueprints/kv-store-purge.yaml": "K1: only a task changed",
    "sanitychecks/blueprints/microservices-and-apis.yaml": "K1: only a task changed",
    "sanitychecks/blueprints/runif-task-attribute.yaml": "K1: only an input changed",
}
# Variants written by hand, by case, with the number of dates they must give.
CONTROLS = {"schedule_workdays_not": {"v2_good_not.yaml": 43},
            "schedule_condition_timebetween": {"v2_good_exclusive.yaml": 56}}

CONTROL_FLOW = """\
id: control
namespace: company.team

tasks:
  - id: hello
    type: io.kestra.plugin.core.log.Log
    message: every tick

triggers:
  - id: schedule
    type: io.kestra.plugin.core.trigger.Schedule
    cron: "{cron}"
"""


def ticks(name):
    """Every date the control flow of a window must fire on."""
    window = WINDOWS[name]
    at, end, found = dt.datetime.strptime(window.first, MINUTE), window.end[:16].replace("T", " "), []
    while at.strftime(MINUTE) <= end:
        found.append(at.strftime(MINUTE))
        at += window.step
    return found


def window_of(cron):
    for name, window in WINDOWS.items():
        if cron == window.cron:
            return name
    if re.fullmatch(r"\d+ \d+ \S+ \S+ \S+", cron):
        return "daily"  # at most one tick a day
    raise k2.BuildError(f"no window is fixed for the cron {cron!r}")


def _trigger_of(source):
    triggers = yaml.safe_load(source).get("triggers") or []
    if len(triggers) != 1 or triggers[0]["type"] != SCHEDULE:
        raise k2.BuildError(f"expected one Schedule trigger, found {[t['type'] for t in triggers]}")
    return triggers[0]


def selected(source):
    """A Schedule trigger, no Flow trigger, and only core tasks or sinks."""
    flow = yaml.safe_load(source)
    types = {t.get("type") for t in flow.pop("triggers", None) or []}
    if SCHEDULE not in types or k2.FLOW_TRIGGER in types:
        return False
    return all(t.startswith("io.kestra.plugin.core.") or k2.is_sink(t) for t in k1._types(flow))


def adapt(source):
    """The K2 recorder calls, which also send the flow id and the trigger date in UTC."""
    adapted = k2.adapt(source)
    for old, new in (('&x={{ execution.id }}"\n', '&f={{ flow.id }}&x={{ execution.id }}"\n'),
                     ('\n    body: "', "\n    body: \"{{ trigger.date | date('yyyy-MM-dd HH:mm', timeZone='UTC') }} ")):
        if adapted.count(old) != len(yaml.safe_load(source)["tasks"]):
            raise k2.BuildError(f"cannot place {new!r} once per task")
        adapted = adapted.replace(old, new)
    return adapted


def build(pool_dir, out_dir, cases=CASES, not_k3=NOT_K3, controls=CONTROLS):
    pool_dir, out_dir = pathlib.Path(pool_dir), pathlib.Path(out_dir)
    rows = {r["path"]: r for r in json.loads((pool_dir / "pool.json").read_text(encoding="utf-8")) if r["rewritten"]}
    sources = {path: k2._read(pool_dir / "inputs" / path) for path in rows}
    found, listed = {path for path, source in sources.items() if selected(source)}, {*cases, *not_k3}
    if found != listed:
        raise k2.BuildError(f"selection changed: new {sorted(found - listed)}, gone {sorted(listed - found)}")
    folders = {}
    for path, case in cases.items():
        source, release = sources[path], k2._read(pool_dir / "outputs" / path)
        if not k2.survives(source, release):
            raise k2.BuildError(f"{path}: rewrite inside a sink")
        window_of(_trigger_of(source)["cron"])
        adapted = adapt(source)
        diff = difflib.unified_diff(source.splitlines(), adapted.splitlines(), f"original/{path}", f"adapted/{path}",
                                    lineterm="")
        folders[case.name] = {
            "v1.yaml": adapted,
            f"{OBSERVED}.yaml": adapt(release),
            "kestra_migrate.log": rows[path]["log"],
            "ADAPTATION.diff": "\n".join(diff) + "\n",
            "source.txt": f"input-flows/{path}\n{k2.PINNED_CORPUS}\n",
        }
    for name, window in WINDOWS.items():
        flow = adapt(CONTROL_FLOW.format(cron=window.cron))
        folders[f"control_{name}"] = {"v1.yaml": flow, "v2_good.yaml": flow}
    for folder, files in folders.items():
        (out_dir / folder).mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            k2._write(out_dir / folder / name, text)
    stray = [p.name for p in out_dir.iterdir() if p.name not in {*folders, "SAMPLE.md"}]
    stray += [f"{folder}/{p.name}" for folder, files in folders.items() for p in (out_dir / folder).iterdir()
              if p.name not in files and p.name not in controls.get(folder, ())]
    if stray:
        raise k2.BuildError(f"files that build did not write, remove them: {sorted(stray)}")
    k2._write(out_dir / "SAMPLE.md", "\n".join([
        "# K3 sample",
        "",
        f"Generated by `kmgym.k3 build` from {k2.PINNED_CORPUS}: every pool flow with a Schedule trigger, no Flow",
        f"trigger and only core or sink tasks. {len(listed)} found, {len(cases)} built, plus one control flow per window.",
        "",
        "| corpus path | case | status |",
        "|---|---|---|",
        *(f"| {p} | {cases[p].name} | built |" if p in cases else f"| {p} | | {not_k3[p]} |" for p in sorted(listed)),
        "",
    ]))
    print(f"found: {len(listed)}, built: {len(cases)}, controls: {len(WINDOWS)}")


class Recorder(probe.Recorder):
    def do_POST(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
        with probe.LOCK:
            probe.RAW.append({"m": query.get("m", [self.path])[0], "body": body,
                              "execution": query.get("x", [""])[0], "flow": query.get("f", [""])[0]})
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")


def _executions(namespace, flow_id):
    """Execution id -> state, over all pages. The total can be ahead of the pages for a moment, so read again."""
    for _ in range(probe.SEARCH_TRIES):
        states, page, total = {}, 1, None
        while total is None or (page - 1) * probe.SEARCH_PAGE < total:
            query = urllib.parse.urlencode({"namespace": namespace, "flowId": flow_id, "page": page,
                                            "size": probe.SEARCH_PAGE, "sort": "state.startDate:asc"})
            status, found = probe.call("GET", f"/executions?{query}")
            if status != 200 or not isinstance(found, dict) or not isinstance(found.get("results"), list):
                raise probe.HarnessError(f"execution search failed: {status} {str(found)[:300]}")
            if any(r.get("flowId", flow_id) != flow_id for r in found["results"]):
                raise probe.HarnessError("execution search failed: it returned executions of other flows")
            states.update({r["id"]: r["state"]["current"] for r in found["results"]})
            total, page = found.get("total", len(states)), page + 1
        if len(states) == total:
            return states
        time.sleep(1)
    raise probe.HarnessError(f"execution search failed: it returned {len(states)} of {total} executions")


class Backfill:
    """One saved flow and its backfill. `poll` returns True once it is over, `finish` then completes `record`."""

    def __init__(self, source, flow_id, major, window=None):
        self.source, self.flow_id, self.major = probe.with_id(source, flow_id), flow_id, major
        self.namespace = probe.namespace_of(self.source)
        self.trigger = _trigger_of(self.source)
        self.window = WINDOWS[window or window_of(self.trigger["cron"])]
        self.record = {}
        self.saved = self.requested = self.seen = self.over = False
        self.count, self.ended = 0, None
        self.saved_at = self.quiet_since = time.time()

    def start(self):
        body = self.source.encode()
        self.record["validate"] = probe.call("POST", "/flows/validate", body, "application/x-yaml")
        status, reply = probe.call("POST", "/flows", body, "application/x-yaml")
        self.record["save_status"] = status
        if status >= 300:
            self.record.update(outcome="REJECTED", detail=reply)
        else:
            self.saved, self.saved_at = True, time.time()

    def registered(self):
        try:
            return not self.saved or self._state() is not None
        except (probe.HarnessError, OSError):
            return False  # `poll` reports it if it lasts

    def poll(self):
        if self.saved and not self.over:
            try:
                self.over = self._finished()
            except (probe.HarnessError, OSError) as error:
                self._failed(error)
                self.over = True
        return self.over or not self.saved

    def finish(self):
        if not self.saved:
            return
        self._delete()
        if "error" in self.record:
            return
        try:
            if "delete_failed" in self.record:
                raise probe.HarnessError(f"flow was not deleted: {self.record['delete_failed']}")
            self._collect()
        except (probe.HarnessError, OSError) as error:
            self._failed(error)

    def _failed(self, error):
        self.record.update(outcome="ERROR", effects=[], error=str(error) or repr(error))

    def _delete(self):
        if self.saved:
            self.saved = False
            failed = probe.delete_flow(self.namespace, self.flow_id)
            if failed:
                self.record["delete_failed"] = failed

    def _state(self):
        status, reply = probe.call("GET", f"/triggers/{self.namespace}/{self.flow_id}")
        if status != 200 or not isinstance(reply, dict):
            raise probe.HarnessError(f"cannot read the trigger: {status} {str(reply)[:300]}")
        rows = reply.get("results") or []
        return rows[0] if rows else None

    def _kind(self, date):
        """window: compared. after_end: kestra#22366, only possible with a `when`. live: the schedule itself."""
        if date >= dt.datetime.fromtimestamp(self.saved_at, dt.timezone.utc).strftime(MINUTE):
            return "live"
        after = date > self.window.end[:16].replace("T", " ")
        return "after_end" if after and "when" in self.trigger else "window"

    def _sent(self):
        with probe.LOCK:
            sent = [e for e in probe.RAW if e.get("flow") == self.flow_id]
        by_kind = {"window": [], "after_end": [], "live": []}
        for effect in sent:
            date = effect["body"][:16]
            if not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", date):
                raise probe.HarnessError(f"request without a trigger date: {effect}")
            by_kind[self._kind(date)].append(effect)
        return by_kind

    def _finished(self):
        now, state = time.time(), self._state()
        if not self.requested:
            if state:
                self._request()
            elif now - self.saved_at > BEGIN_S:
                raise probe.HarnessError("the trigger was not registered")
            return False
        sent = self._sent()
        running = bool(state and state.get("backfill"))
        # If every date fails the `when`, 2.1.1 only starts dates after the end, and the trigger may show no backfill.
        self.seen = self.seen or running or bool(sent["window"] or sent["after_end"])
        if not self.seen:
            if now - self.quiet_since > BEGIN_S:
                raise probe.HarnessError("the backfill never started")
            return False
        over = (state is not None and not running) or bool(sent["after_end"])
        if len(sent["window"]) != self.count:
            self.count, self.quiet_since = len(sent["window"]), now
        if over and self.ended is None:
            # The last date may start at the very moment the backfill ends, so the quiet time counts from here too.
            self.ended = self.quiet_since = now
        if over and now - self.quiet_since > QUIET_S:
            return True
        if now - self.saved_at > DEADLINE_S:
            raise probe.HarnessError(f"the backfill did not end: {self.count} dates after {DEADLINE_S} s")
        return False

    def _request(self):
        body = {"namespace": self.namespace, "flowId": self.flow_id, "triggerId": self.trigger["id"],
                "backfill": {"start": self.window.start, "end": self.window.end}}
        path = "/triggers" if self.major == "v1" else "/triggers/backfill/create"
        status, reply = probe.call("PUT", path, json.dumps(body).encode(), "application/json")
        if status >= 300:
            raise probe.HarnessError(f"the backfill was refused: {status} {str(reply)[:300]}")
        self.requested, self.quiet_since = True, time.time()
        return reply

    def _collect(self):
        deadline = time.time() + EXECUTIONS_END_S
        while True:
            executions = _executions(self.namespace, self.flow_id)
            if all(s in probe.TERMINAL for s in executions.values()) or time.time() > deadline:
                break
            time.sleep(1)
        sent = self._sent()
        lines = [e["body"] for e in sent["window"]]
        dates = [e["body"][:16] for e in sent["window"]]
        states = {executions.get(e["execution"], "NOT_FOUND") for e in sent["window"]}
        apart = {kind: [e["body"][:16] for e in sent[kind]] for kind in ("after_end", "live")}
        for execution_id in executions.keys() - {e["execution"] for effects in sent.values() for e in effects}:
            state = executions[execution_id]
            date = self._date_of(execution_id)
            kind = self._kind(date) if date else "window"
            if kind != "window":
                apart[kind].append(date)
                continue
            states.add(state)
            lines.append(f"{date or 'no date,'} no request, {state}")
        if states - probe.TERMINAL:
            raise probe.HarnessError(f"executions did not end or are unknown: {sorted(states)}")
        self.record.update(outcome="+".join(sorted(states)) or "NO_EXECUTION",
                           effects=sorted(lines) + ["backfill finished"], dates=sorted(dates),
                           after_end=sorted(apart["after_end"]), live=sorted(apart["live"]),
                           executions=dict(collections.Counter(executions.values())))

    @staticmethod
    def _date_of(execution_id):
        date = ((probe._execution(execution_id).get("trigger") or {}).get("variables") or {}).get("date")
        if not date:
            return None
        at = dt.datetime.fromisoformat(re.sub(r"\.\d+|\[.*\]$", "", date).replace("Z", "+00:00"))
        return at.astimezone(dt.timezone.utc).strftime(MINUTE)


def run_flows(units, major, save=lambda results: None):
    """units: (case/variant, source, flow id[, window name]). All flows are saved and registered before the first backfill starts."""
    if len(units) > AT_ONCE:
        raise ValueError(f"{len(units)} flows on one server, at most {AT_ONCE}: use more shards")
    results = {name: [] for name, *_ in units}
    active = [(name, Backfill(source, flow_id, major, *window)) for name, source, flow_id, *window in units]
    for _, backfill in active:
        backfill.start()
    deadline = time.time() + BEGIN_S
    while not all([b.registered() for _, b in active]) and time.time() < deadline:
        time.sleep(1)

    def finish(name, backfill):
        backfill.finish()
        results[name].append(backfill.record)
        shown = {k: backfill.record.get(k) for k in ("save_status", "outcome", "executions", "error")}
        print(name, len(backfill.record.get("dates", [])), json.dumps(shown)[:1000], flush=True)
        save(results)

    # 1.3.52 can shut down when a flow is deleted while others run, so there it waits until all are over.
    # 2.1.1 deletes at once: a backfill with a `when` runs on past its end (kestra#22366).
    over = []
    while active:
        for item in list(active):
            if item[1].poll():
                active.remove(item)
                if major == "v1":
                    over.append(item)
                else:
                    finish(*item)
        time.sleep(1)
    for item in over:
        finish(*item)
    return results


def units(root, major, repeats, spec="1/1"):
    """The flows of one shard. Both repeats of a variant stay together; the long windows are spread out."""
    found = []
    for case, variant in probe.k2_units(root, major):
        source = (pathlib.Path(root) / case / f"{variant}.yaml").read_text(encoding="utf-8")
        found.append((f"{case}/{variant}", source, f"k3-{case}-{variant}".replace("_", "-")))
    found.sort(key=lambda unit: -len(ticks(window_of(_trigger_of(unit[1])["cron"]))))
    return [(name, source, f"{flow_id}-{n}") for name, source, flow_id in probe.shard(found, spec) for n in range(repeats)]


def run_all(root, major, repeats, out, spec="1/1"):
    run_flows(units(root, major, repeats, spec), major,
              lambda results: pathlib.Path(out).write_text(json.dumps(results, indent=1), encoding="utf-8"))


def gate(results):
    """The control flows have no condition, so they must fire on every tick exactly once."""
    problems = []
    for name in WINDOWS:
        for key in (f"control_{name}/v1", f"control_{name}/v2_good"):
            if key not in results:
                problems.append(f"{key}: missing")
            for i, record in enumerate(results.get(key, [])):
                if record.get("dates") != ticks(name):
                    problems.append(f"{key} run {i}: {len(record.get('dates', []))} dates, expected {len(ticks(name))}")
    return problems


def report(results, cases=CASES, controls=CONTROLS):
    """How many dates each variant fired on, against the prediction, and which dates differ from 1.3.52."""
    rows = ["| case | variant | predicted | dates | as predicted | extra | missing | after the end (kestra#22366) |",
            "|---|---|---|---|---|---|---|---|"]

    def shown(dates):
        return f" {len(dates)}: {', '.join(sorted(dates)[:3])}{', ...' if len(dates) > 3 else ''} |" if dates else " |"

    for case in sorted(cases.values()):
        reference = set((results.get(f"{case.name}/v1") or [{}])[0].get("dates", []))
        predicted = {"v1": case.v1, OBSERVED: case.v2}
        predicted.update({f.removesuffix(".yaml"): n for f, n in controls.get(case.name, {}).items()})
        for variant, expected in predicted.items():
            records = results.get(f"{case.name}/{variant}", [])
            counts = [len(r.get("dates", [])) for r in records]
            fired = {date for r in records for date in r.get("dates", [])}
            ok = "yes" if counts and set(counts) == {expected} else "**no**"
            rows.append(f"| {case.name} | {variant} | {expected} | {'/'.join(map(str, counts))} | {ok} |"
                        f"{shown(fired - reference)}{shown(reference - fired)}"
                        f" {'/'.join(str(len(r.get('after_end', []))) for r in records)} |")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kmgym.k3")
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build")
    b.add_argument("--pool", required=True)
    b.add_argument("--out", default=ROOT)
    r = commands.add_parser("run")
    r.add_argument("--major", choices=["v1", "v2"], required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--repeats", type=int, default=2)
    r.add_argument("--shard", default="1/1")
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
        run_all(ROOT, args.major, args.repeats, args.out, args.shard)
    else:
        v1, v2, problems = k2.merge(args.files, ROOT, args.repeats)
        for name, data in (("v1.json", v1), ("v2.json", v2)):
            k2._write(name, json.dumps(data, indent=1))
        problems += gate({**v1, **v2})
        k2._write("report.md", "\n".join(report({**v1, **v2})) + "\n")
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
