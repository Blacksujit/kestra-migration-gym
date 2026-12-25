"""Does a Flow trigger with the default window (one day) miss starts just after midnight?

The 5 s window of `triggers.py` showed that 2.1.1 ignores an ended window for a while. This asks the same about the
window that most flows have. The server runs in a time zone where midnight is a few minutes away:

    midnight.py --zone       prints MIDNIGHT (epoch seconds) and ZONE for the server, as lines for $GITHUB_ENV
    midnight.py --major v2   runs the test on a server that was started with that zone

Five flows that differ only in their id each wait for one flow of their own. Before midnight each of them has to start
once. Then an unrelated flow runs, which opens a window for all five. After midnight their flows run at different times.

Predictions, written before the first run:
- 1.3: all five start after midnight.
- 2.x: a loop deletes ended windows every 60 s, at a moment we do not know. The flows before that moment do not start,
  the ones after it do. So the misses come first, never after a start, and the last flow (75 s) starts. The first one
  (3 s) starts only if the loop ran in those seconds, about 1 run in 10. No miss in several runs = the gap is not there.
"""
import argparse
import datetime
import json
import os
import pathlib
import threading
import time

from kmgym import probe, triggers

AFTER_S = [3, 15, 30, 45, 75]  # start of each flow, in seconds after midnight
LEAD_S = 7 * 60  # server start, five starts and the unrelated flow have to fit before midnight
SPARE_S = 5  # the unrelated flow has to end this long before midnight
DAY_S = 24 * 3600
ZONE_FLOW = """id: midnight-zone
namespace: kmgym.midnight
tasks:
  - id: send
    type: io.kestra.plugin.core.http.Request
    method: POST
    uri: "http://localhost:9000/e?m=zone&x={{ execution.id }}"
    contentType: text/plain
    body: "{{ now() }}"
"""
SILENT = f"id: midnight-silent\nnamespace: {triggers.OTHER}\ntasks:\n  - id: work\n    {triggers.LOG}\n"


def next_midnight(now):
    """The first full minute at least LEAD_S away, and the offset in seconds that makes it midnight."""
    midnight = -(-(int(now) + LEAD_S) // 60) * 60
    offset = -midnight % DAY_S
    return midnight, offset - DAY_S if offset > DAY_S // 2 else offset


def zone_name(offset):
    hours, minutes = divmod(abs(offset) // 60, 60)
    return f"GMT{'-' if offset < 0 else '+'}{hours:02}:{minutes:02}"


def flow_id(after):
    return f"midnight-{after:02}"


def flow(after, major):
    trigger = (triggers.ONE_FLOW_V1 if major == "v1" else triggers.ONE_FLOW_V2).replace("{fires}", f"{flow_id(after)}-fires")
    return f"""id: {flow_id(after)}
namespace: {triggers.NAMESPACE}
tasks:
  - id: work
    {triggers.LOG}
triggers:
  - id: listen
    type: io.kestra.plugin.core.trigger.Flow
{trigger}"""


def fires(after):
    return f"id: {flow_id(after)}-fires\nnamespace: {triggers.UP}\ntasks:\n  - id: work\n    {triggers.LOG}\n"


def check_zone(midnight, saved):
    """Without this, a server that ignores the zone has no midnight here, and nothing would be missed."""
    with probe.LOCK:
        probe.RAW.clear()
    triggers.save(ZONE_FLOW, saved)
    triggers.start(ZONE_FLOW)
    time.sleep(1)
    with probe.LOCK:
        bodies = [r["body"] for r in probe.RAW if r["m"] == "zone"]
    if len(bodies) != 1:
        raise probe.HarnessError(f"the server did not send its time: {bodies}")
    zone = datetime.datetime.fromisoformat(bodies[0]).tzinfo
    local = datetime.datetime.fromtimestamp(midnight, zone)
    if (local.hour, local.minute, local.second) != (0, 0, 0):
        raise probe.HarnessError(f"midnight of the test is {local.isoformat()} on the server")
    return bodies[0]


def look(started_by):
    for after in AFTER_S:
        for execution in probe._downstream(triggers.NAMESPACE, flow_id(after)):
            if execution not in started_by:
                started_by[execution] = [after, probe._upstream_of(execution)]


def wait_for(wanted, started_by):
    """Wait until each of these executions has started a flow, or the usual limit is over."""
    began = time.time()
    look(started_by)
    while (not set(wanted) <= {owner for _, owner in started_by.values()}
           and time.time() < began + probe.TRIGGER_WAIT_S):
        time.sleep(1)
        look(started_by)


def count(ids, started_by):
    """Starts of each flow by its own flow, before and after midnight, and starts that belong to neither."""
    starts = [tuple(start) for start in started_by.values()]
    wanted = {phase: [(after, execution) for after, execution in zip(AFTER_S, ids[phase])] for phase in ids}
    known = {start for phase in wanted.values() for start in phase}
    return {**{phase: [starts.count(start) for start in wanted[phase]] for phase in wanted},
            "other": sum(start not in known for start in starts)}


def problem(major, got):
    """What contradicts the prediction, or None."""
    if got is None:
        return "no answer"
    if got["before"] != [1] * len(AFTER_S):
        return "a flow did not start exactly once before midnight, so its result after midnight says nothing"
    if got["other"]:
        return "a start belongs to no flow of the test"
    after = got["after"]
    if major == "v1":
        return None if after == [1] * len(AFTER_S) else "1.3 did not start every flow once"
    if any(n not in (0, 1) for n in after) or after != sorted(after) or after[-1] != 1:
        return "the misses are not all before the starts, or the last flow did not start"
    return None


def run(major, midnight):
    saved, started_by, record = [], {}, {"midnight": midnight, "after_s": AFTER_S}
    ids = {"before": [], "after": []}
    try:
        record["server_time"] = check_zone(midnight, saved)
        for source in [s for after in AFTER_S for s in (flow(after, major), fires(after))] + [SILENT]:
            triggers.save(source, saved)
        time.sleep(probe.REGISTER_WAIT_S)
        ids["before"] = [triggers.start(fires(after))[0] for after in AFTER_S]
        wait_for(ids["before"], started_by)
        triggers.start(SILENT)
        record["silent_ended_s"] = round(time.time() - midnight, 1)
        if record["silent_ended_s"] > -SPARE_S:
            raise probe.HarnessError(f"too late: the unrelated flow ended {record['silent_ended_s']} s after midnight")
        record["ended_s"] = []
        for after in AFTER_S:
            time.sleep(max(0, midnight + after - time.time()))
            ids["after"].append(triggers.start(fires(after))[0])
            record["ended_s"].append(round(time.time() - midnight, 1))
        wait_for(ids["after"], started_by)
        time.sleep(triggers.END_WAIT_S)
        look(started_by)
        record["got"] = count(ids, started_by)
    except (probe.HarnessError, OSError) as error:
        record.update(got=None, error=str(error))
    finally:
        failed = [f for f in (probe.delete_flow(*key) for key in saved) if f]
        if failed:
            record["delete_failed"] = failed
    return {**record, "ids": ids, "started_by": started_by, "problem": problem(major, record["got"])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zone", action="store_true")
    parser.add_argument("--major", choices=["v1", "v2"])
    parser.add_argument("--out")
    args = parser.parse_args()
    if args.zone:
        midnight, offset = next_midnight(time.time())
        print(f"MIDNIGHT={midnight}\nZONE={zone_name(offset)}")
        return
    if not args.major or not args.out:
        parser.error("--major and --out are needed to run the test")
    threading.Thread(target=probe.ThreadingHTTPServer(("0.0.0.0", 9000), probe.Recorder).serve_forever,
                     daemon=True).start()
    probe.wait_ready()
    probe.wait_executor()
    record = run(args.major, int(os.environ["MIDNIGHT"]))
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=1))
    if record["problem"]:
        raise SystemExit(f"not as predicted, or no answer: {record['problem']} {record.get('error', '')}")


if __name__ == "__main__":
    main()
