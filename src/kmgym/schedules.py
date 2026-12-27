"""Replay past dates of flows with a Schedule trigger, one flow at a time, to answer the open questions of spec 09
before building on them.

The expected answers were written before the first run. A key that is missing from them means "no prediction".
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import threading
import time
import urllib.parse
from http.server import ThreadingHTTPServer
from typing import NamedTuple

from kmgym import k3, probe

REPEATS = 2  # with the same flow id on one server, which is question 1
MAX_DATES = 200  # of the spec; a replay that reaches one more is cut off
GONE_S = 5  # the trigger of a deleted flow must be away this long, because the scheduler can write it once more
SECOND = "%Y-%m-%dT%H:%M:%SZ"

FLOW = """\
id: {id}
namespace: company.team

tasks:
{tasks}
triggers:
  - id: schedule
    type: io.kestra.plugin.core.trigger.Schedule
    cron: "@hourly"
"""
CALL = """\
  - id: {id}
    type: io.kestra.plugin.core.http.Request
    method: POST
    uri: "http://localhost:9000/e?m={id}&f={{{{ flow.id }}}}&x={{{{ execution.id }}}}"
    contentType: text/plain
    body: "{{{{ trigger.date | date('yyyy-MM-dd HH:mm', timeZone='UTC') }}}} {id}"
"""
SLEEP = "  - id: sleep\n    type: io.kestra.plugin.core.flow.Sleep\n    duration: PT2S\n"
FAIL = "  - id: fail\n    type: io.kestra.plugin.core.execution.Fail\n"


def _call(name):
    return CALL.format(id=name)


FLOWS = {
    "one_call": FLOW.format(id="schedules-one-call", tasks=_call("only")),
    # The last call is the last task, so it is as close to the end of the execution as a call can be.
    "slow": FLOW.format(id="schedules-slow", tasks=_call("first") + SLEEP + _call("last")),
    "errors": FLOW.format(id="schedules-errors",
                          tasks=_call("first") + FAIL + "\nerrors:\n" + SLEEP + _call("handler")),
    "after": FLOW.format(id="schedules-after",
                         tasks=_call("first") + "\nafterExecution:\n" + SLEEP + _call("afterwards")),
}


class Case(NamedTuple):
    v1: str  # a name in FLOWS, or a path under corpus/k3
    v2: str
    start: str  # --from, included
    end: str  # --to, not included
    expected: dict  # per version
    shift: int = 1  # seconds that both edges are requested earlier
    limit: int | None = None  # stop and delete the flow when it has started on this many dates


CLEAN = {"overlaps": 0, "outside": 0, "not_ended": 0, "other_date_in_call": 0,  # questions 1 and 2
         "not_last_started": 0}
SIX = [f"2025-12-29T{hour:02}:00:00Z" for hour in range(6)]
THREE = [f"2025-12-0{day}T11:00:00Z" for day in (1, 2, 3)]
DAILY, HOURLY, MINUTES = (k3.WINDOWS[name] for name in ("daily", "hourly", "every_5_minutes"))


def _same(expected):
    return {"v1": expected, "v2": expected}


def _hand(flow, expected, **options):
    """A flow of this file: hourly, with a date on each edge of the window."""
    return Case(flow, flow, "2025-12-29T00:00:00Z", "2025-12-29T06:00:00Z", _same(expected), **options)


def _corpus(name, window, v1, v2, variant=k3.OBSERVED):
    """A flow of the K3 test, in its window. The numbers of dates are those of run 51326006321."""
    return Case(f"{name}/v1", f"{name}/{variant}", window.start, window.end,
                {"v1": {**CLEAN, "count": v1}, "v2": {**CLEAN, "count": v2}})


CONTROL = Case("control_daily/v1", "control_daily/v2_good", "2025-12-01T00:00:00Z", "2025-12-04T00:00:00Z",
               _same({**CLEAN, "dates": THREE}))

# One server per group, and one flow at a time on it.
GROUPS = {
    "replay": {
        "control": CONTROL,
        # Question 3. The second case shows whether the shift is needed at all.
        "edges": _hand("one_call", {**CLEAN, "dates": SIX}),
        "edges_not_shifted": _hand("one_call", CLEAN, shift=0),
        # Question 2.
        "slow": _hand("slow", {**CLEAN, "dates": SIX}),
        "errors": _hand("errors", {**CLEAN, "dates": SIX}),
        # Question 5: `afterExecution` runs when the execution has its end state. Is the trigger still locked then?
        "after": _hand("after", {"dates": SIX, "overlaps": 0, "not_ended": 0, "other_date_in_call": 0,
                                "not_last_started": 0}),
    },
    # Question 4. The flows of the CI table in the spec, and the slowest one of K3.
    "time": {
        "workdays": _corpus("schedule_workdays_not", DAILY, 43, 62),
        "time_between": _corpus("schedule_condition_timebetween", HOURLY, 56, 63),
        "never": _corpus("schedule_condition_datetimebetween", DAILY, 0, 0),
        "every_5_minutes": _corpus("control_every_5_minutes", MINUTES, 96, 96, "v2_good"),
    },
    "rare": {"date_range": _corpus("schedule_date_range", MINUTES, 49, 49)},
    # Question 6: the spec stops at one date too many, and deletes a flow while its replay runs. 1.3.52 once shut
    # down when a flow was deleted while others ran (spec 04), so this has its own server, and the control shows
    # whether that server still works.
    "cut_off": {
        "cut_off": Case("control_every_5_minutes/v1", "control_every_5_minutes/v2_good", DAILY.start, DAILY.end,
                        _same({}), limit=MAX_DATES + 1),
        "control": CONTROL,
    },
}


def source_of(name):
    if name in FLOWS:
        return FLOWS[name]
    return (pathlib.Path(k3.ROOT) / f"{name}.yaml").read_text(encoding="utf-8")


def moment(text):
    """A time as Kestra writes it: up to 9 decimals, which Python 3.10 cannot read, and maybe a [zone]."""
    text = re.sub(r"\.(\d+)", lambda m: f".{m[1][:6]:0<6}", re.sub(r"\[.*\]$", "", text)).replace("Z", "+00:00")
    at = dt.datetime.fromisoformat(text)
    if at.tzinfo is None:
        raise probe.HarnessError(f"a time without a zone: {text}")
    return at


def earlier(text, seconds):
    return (moment(text) - dt.timedelta(seconds=seconds)).strftime(SECOND)


class Recorder(probe.Recorder):
    """The recorder of K3, which also keeps the time of arrival."""

    def do_POST(self):
        at = time.time()
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
        with probe.LOCK:
            probe.RAW.append({"m": query.get("m", [self.path])[0], "body": body, "at": at,
                              "execution": query.get("x", [""])[0], "flow": query.get("f", [""])[0]})
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")


def run_of(execution_id):
    """When an execution ran and for which date, as the server recorded it."""
    execution = probe._execution(execution_id)
    state = execution.get("state") or {}
    histories = state.get("histories") or []
    date = ((execution.get("trigger") or {}).get("variables") or {}).get("date")
    if not histories or not date:
        raise probe.HarnessError(f"execution {execution_id} has no history or no trigger date: {str(execution)[:500]}")
    ended = next((moment(h["date"]).timestamp() for h in histories if h["state"] in probe.TERMINAL), None)
    return {"id": execution_id, "date": moment(date).astimezone(dt.timezone.utc).strftime(SECOND),
            "created": moment(histories[0]["date"]).timestamp(), "ended": ended, "state": state.get("current")}


def judge(runs, calls):
    """Could the calls be assigned to the dates by time alone? The execution id in each call has the answer."""
    ordered = sorted(runs, key=lambda run: run["created"])
    ended = [run for run in ordered if run["ended"] is not None]
    gaps = [after["created"] - before["ended"] for before, after in zip(ordered, ordered[1:])
            if before["ended"] is not None]
    outside, wrong, not_last, spare = 0, 0, 0, []
    for call in calls:
        owners = [run for run in ended if run["created"] <= call["at"] <= run["ended"]]
        own = [run for run in owners if run["id"] == call["execution"]]
        outside += not own
        started = [run["id"] for run in ordered if run["created"] <= call["at"]]
        not_last += started[-1:] != [call["execution"]]
        wrong += any(run["id"] != call["execution"] for run in owners)
        spare += [min(call["at"] - run["created"], run["ended"] - call["at"]) for run in own]
    dates = {run["id"]: run["date"][:16].replace("T", " ") for run in runs}
    return {"count": len(runs), "dates": sorted(run["date"] for run in runs),
            "overlaps": sum(gap < 0 for gap in gaps), "outside": outside, "in_another_run": wrong,
            "not_last_started": not_last,
            "not_ended": len(runs) - len(ended),
            "other_date_in_call": sum(dates.get(call["execution"]) != call["body"][:16] for call in calls),
            "smallest_gap_s": min(gaps, default=None), "smallest_spare_s": min(spare, default=None)}


class Replay(k3.Backfill):
    """One replay of K3 in a free window. The flow id is used again, so older executions are told apart by their id."""

    def __init__(self, source, window, major, limit=None):
        super().__init__(source, probe._flow_key(source)[1], major)
        self.window, self.limit = k3.Window(*window, first="", step=None, cron=""), limit
        self.older = {}

    def look_before(self):
        """What the server still knows about a flow with this id that was deleted."""
        self.older = k3._executions(self.namespace, self.flow_id)
        status, reply = probe.call("GET", f"/triggers/{self.namespace}/{self.flow_id}")
        self.record["before"] = {"executions": len(self.older), "trigger": [status, str(reply)[:1000]]}

    def wait_until_gone(self):
        """1.3.52 removes the trigger some time after the flow. A new flow with the same id is then taken for registered
        too early, and loses its backfill when the old trigger goes (run 52093608723)."""
        began, seen, gone_at = time.time(), False, None
        while True:
            now = time.time()
            if self._state() is not None:
                seen, gone_at = True, None
            elif gone_at is None:
                gone_at = now
            if gone_at is not None and (not seen or now - gone_at >= GONE_S):
                break
            if now - began > k3.BEGIN_S:
                raise probe.HarnessError(f"the server still has the trigger of the deleted flow after {k3.BEGIN_S} s")
            time.sleep(1)
        self.record["before"]["gone_s"] = round(gone_at - began, 1)

    def _sent(self):
        return {kind: [e for e in sent if e["execution"] not in self.older] for kind, sent in super()._sent().items()}

    def _finished(self):
        over = super()._finished()
        if self.limit and self.count >= self.limit:
            self.record["cut_off_at"] = self.count
            return True
        if self.count and "first_call_s" not in self.record:
            self.record["first_call_s"] = round(time.time() - self.saved_at, 1)
        if self.ended and "replay_s" not in self.record:
            self.record["replay_s"] = round(self.ended - self.saved_at, 1)
        return over

    def _collect(self):
        deadline = time.time() + k3.EXECUTIONS_END_S
        while True:
            states = {e: s for e, s in k3._executions(self.namespace, self.flow_id).items() if e not in self.older}
            if all(s in probe.TERMINAL for s in states.values()) or time.time() > deadline:
                break
            time.sleep(1)
        runs = {"window": [], "after_end": [], "live": []}
        for execution in states:
            run = run_of(execution)
            runs[self._kind(run["date"][:16].replace("T", " "))].append(run)
        with probe.LOCK:
            calls = [e for e in probe.RAW if e["flow"] == self.flow_id and e["execution"] not in self.older]
        in_window = {run["id"] for run in runs["window"]}
        unknown = [e for e in calls if e["execution"] not in states]
        if unknown:
            raise probe.HarnessError(f"calls of executions that the search does not return: {unknown[:5]}")
        self.record.update(got=judge(runs["window"], [e for e in calls if e["execution"] in in_window]),
                           after_end=len(runs["after_end"]), live=len(runs["live"]),
                           states=sorted({run["state"] for run in runs["window"]}), runs=runs, calls=calls)

    def _failed(self, error):
        self.record.update(got=None, error=str(error) or repr(error))


def replay(case, major):
    began = time.time()
    unit = Replay(source_of(getattr(case, major)), (earlier(case.start, case.shift), earlier(case.end, case.shift)),
                  major, case.limit)
    try:
        unit.look_before()
        unit.wait_until_gone()
        unit.start()
        while not unit.poll():
            time.sleep(1)
        unit.finish()
        if unit.record.get("outcome") == "REJECTED":
            unit._failed(f"the flow was refused: {unit.record['save_status']} {str(unit.record['detail'])[:500]}")
    except (probe.HarnessError, OSError) as error:
        unit._delete()
        unit._failed(error)
    unit.record["seconds"] = round(time.time() - began, 1)
    return unit.record


def as_expected(got, expected):
    return got is not None and all(got[key] == value for key, value in expected.items())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--major", choices=["v1", "v2"], required=True)
    parser.add_argument("--group", choices=list(GROUPS), required=True)
    parser.add_argument("--repeats", type=int, choices=range(1, REPEATS + 1), default=REPEATS)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 9000), Recorder).serve_forever, daemon=True).start()
    probe.wait_ready()
    probe.wait_executor()
    records, wrong = {}, []
    for name, case in GROUPS[args.group].items():
        expected = case.expected[args.major]
        records[name] = {"expected": expected, "repeats": []}
        for n in range(args.repeats):
            record = replay(case, args.major)
            records[name]["repeats"].append(record)
            if not as_expected(record["got"], expected):
                wrong.append(f"{name} {n + 1}")
            shown = {k: v for k, v in record.items() if k not in ("runs", "calls", "validate")}
            print(name, n + 1, json.dumps(shown)[:3000], flush=True)
            # kept if the job is cut off
            pathlib.Path(args.out).write_text(json.dumps(records, indent=1) + "\n", encoding="utf-8")
    if wrong:
        raise SystemExit(f"not as predicted, or no answer: {', '.join(wrong)}")


if __name__ == "__main__":
    main()
