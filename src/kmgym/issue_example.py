"""Run the flows of the issue draft about ended windows exactly as they are written there.

`triggers.py` and `midnight.py` found the gap with their own flows. Someone who reads the issue copies its flows, so
those have to show it too. This also asks two things the other tests did not: is it the same on Postgres, which real
installations use, and on the image of the `develop` branch?

One round is step 2 of the issue (10 s) and then its control (75 s). Every ended execution opens a window, also the
ones of this test, so each half begins 75 s after the last one ended.

Predictions, written before the first run, the same for all servers:
- 75 s: `downstream` starts once in every round.
- 10 s: it does not start, unless the loop that deletes ended windows runs in the 5 s between the end of the window and
  `upstream`, about 1 round in 12. So at least 2 of 3 rounds miss it. If none does, the issue is wrong for that server.
"""
import argparse
import json
import os
import pathlib
import time

from kmgym import probe, triggers

ROUNDS = 3
SOON_S, LATE_S = 10, 75
DOWNSTREAM = """id: downstream
namespace: company.team
tasks:
  - id: log
    type: io.kestra.plugin.core.log.Log
    message: triggered
triggers:
  - id: ft
    type: io.kestra.plugin.core.trigger.Flow
    window:
      lookback: PT5S
    dependsOn:
      - namespace: company.team
        flowId: upstream
        states: [SUCCESS]
"""
UPSTREAM, UNRELATED = (f"""id: {name}
namespace: company.team
tasks:
  - id: log
    type: io.kestra.plugin.core.log.Log
    message: done
""" for name in ("upstream", "unrelated"))


def look(started_by):
    for execution in probe._downstream("company.team", "downstream"):
        if execution not in started_by:
            started_by[execution] = probe._upstream_of(execution)


def half(wait_s, started_by):
    """The id of the `upstream` run. A start is waited for as long as in the other tests."""
    triggers.start(UNRELATED)
    time.sleep(wait_s)
    execution, _ = triggers.start(UPSTREAM)
    began = time.time()
    look(started_by)
    while execution not in started_by.values() and time.time() < began + probe.TRIGGER_WAIT_S:
        time.sleep(1)
        look(started_by)
    time.sleep(LATE_S)
    look(started_by)
    return execution


def problem(got):
    """What contradicts the prediction, or None."""
    if got is None:
        return "no answer"
    if got["other"]:
        return "a start belongs to no `upstream` run"
    if any(late != 1 for _, late in got["rounds"]):
        return "`downstream` did not start once after 75 s, so a miss after 10 s says nothing"
    soon = [n for n, _ in got["rounds"]]
    if any(n not in (0, 1) for n in soon) or soon.count(0) < len(soon) - 1:
        return f"starts after 10 s: {soon}"
    return None


def run():
    saved, rounds, started_by, record = [], [], {}, {}
    try:
        for source in (UPSTREAM, UNRELATED, DOWNSTREAM):
            triggers.save(source, saved)
        time.sleep(probe.REGISTER_WAIT_S)
        for _ in range(ROUNDS):
            rounds.append([half(wait_s, started_by) for wait_s in (SOON_S, LATE_S)])
        record["got"] = triggers.count(rounds, started_by)
    except (probe.HarnessError, OSError) as error:
        record.update(got=None, error=str(error))
    finally:
        failed = [f for f in (probe.delete_flow(*key) for key in saved) if f]
        if failed:
            record["delete_failed"] = failed
    return {**record, "round_ids": rounds, "started_by": started_by, "problem": problem(record["got"])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    probe.wait_ready()
    probe.wait_executor()
    record = {"image": os.environ.get("IMAGE_DIGEST"), "database": os.environ.get("DATABASE"), **run()}
    pathlib.Path(args.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=1))
    if record["problem"]:
        raise SystemExit(f"not as predicted, or no answer: {record['problem']} {record.get('error', '')}")


if __name__ == "__main__":
    main()
