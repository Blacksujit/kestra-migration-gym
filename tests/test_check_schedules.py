"""kmgym check for flows with a Schedule trigger (spec 09), without Docker. The fakes of test_check.py, plus a replay."""
import datetime as dt
import json
import pathlib
import re
import types
import urllib.request

import pytest
import yaml
from test_check import FLOW, World, run  # noqa: F401  (run is a fixture)

from kmgym import check, k3, probe, schedules

OLD, NEW = check.OLD_IMAGE, check.NEW_IMAGE
NOW = 1798300000.0  # 2026-12-26
CRON = FLOW + "triggers:\n  - id: s\n    type: io.kestra.plugin.core.trigger.Schedule\n    cron: '0 11 * * *'\n"
CONDITIONS = CRON + "    conditions:\n      - type: io.kestra.plugin.core.condition.Weekend\n"
WHEN = CRON + "    when: \"{{ isWeekend(trigger.date) }}\"\n"
DAYS = [f"2025-12-0{day}T11:00:00Z" for day in range(1, 7)]
WINDOW = ("--from", "2025-12-01", "--to", "2025-12-07")


def on(*dates, calls=("a",), state="SUCCESS", **more):
    return [{"date": date, "calls": list(calls), "state": state, **more} for date in dates]


class Schedules(World):
    """`plans[image]` lists per server what the replay of the user's flow starts. One date takes one second."""

    def __init__(self, old=(on(*DAYS),), new=(on(*DAYS),), before=6, control=schedules.THREE, skew=0):
        super().__init__()
        self.now, self.plans, self.before, self.control, self.skew = NOW, {OLD: list(old), NEW: list(new)}, before, control, skew
        self.flows, self.rows, self.queue, self.active, self.windows, self.n = {}, {}, [], None, [], 0
        self.render = True

    def call(self, method, path, body=None, content_type=None):
        if (method, path) == ("POST", "/flows"):
            flow = yaml.safe_load(body)
            if flow["id"] == "ready":
                self.flows, self.rows, self.queue = {}, {}, []  # a new server
                return 200, {}
            self.flows[flow["id"]] = flow
            return super().call(method, path, body) if flow["id"] == "mine" else (200, {})
        if method == "PUT":
            asked = json.loads(body)
            self.active = asked["flowId"]
            self.windows.append((self.image, path, self.active, asked["backfill"]))
            plans = self.plans[self.image]
            self.queue = {"control": lambda: on(*self.control, calls=["x"]),
                          "dates-before-conditions": lambda: on(*(f"{d}" for d in self.many(self.before)), calls=[]),
                          "mine": lambda: list(plans.pop(0) if len(plans) > 1 else plans[0])}[self.active]()
            self.last = self.now
            return 200, {}
        if path.startswith("/triggers/"):
            running = self.active == path.rsplit("/", 1)[1] and (self.queue or self.now - self.last < 1)
            return 200, {"results": [{"backfill": {"start": "x"} if running else None}]}
        if path.startswith("/executions?"):
            page = int(re.search(r"page=(\d+)", path)[1])
            rows = [{"id": e, "state": {"current": r["state"]}} for e, r in self.rows.items() if f"flowId={r['flow']}&" in path]
            return 200, {"total": len(rows), "results": rows[(page - 1) * 100:page * 100]}
        execution = path.rsplit("/", 1)[1]
        if method == "GET" and execution in self.rows:
            row = self.rows[execution]
            stamps = [("CREATED", row["created"]), *([(row["state"], row["ended"])] if row["ended"] else [])]
            return 200, {"trigger": {"variables": {"date": row["date"]}}, "state": {"current": row["state"], "histories": [
                {"state": s, "date": dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()} for s, t in stamps]}}
        return super().call(method, path, body, content_type)

    @staticmethod
    def many(count):
        return [(dt.datetime(2025, 12, 1) + dt.timedelta(minutes=m)).strftime(schedules.SECOND) for m in range(count)]

    def sleep(self, seconds):
        self.now += seconds
        if seconds < 1 or not self.queue:
            return
        item, execution = self.queue.pop(0), f"id{self.n}x"
        self.n, self.last = self.n + 1, self.now
        created = self.now - 0.5 + self.skew
        ended = None if item["state"] == "RUNNING" else self.now - 0.1 + self.skew + item.get("longer", 0)
        self.rows[execution] = {"flow": self.active, "date": item["date"], "state": item["state"], "created": created, "ended": ended}
        sender = item.get("sender", execution)
        tag = "-control-" if self.active == "control" else "-"
        for call in item["calls"]:
            path = "/control" if self.active == "control" else f"/e?m={call.format(me=execution)}"
            self.send((tag + sender if sender and self.render else "") + path)

    def send(self, rest):
        port, token = self.recorder.server_address[1], self.recorder.token
        urllib.request.urlopen(f"http://127.0.0.1:{port}/{token}{rest}", timeout=5).read()


@pytest.fixture
def go(run, monkeypatch):  # noqa: F811
    def start(world, *args, old=CRON, new=CRON, window=WINDOW):
        clock = types.SimpleNamespace(time=lambda: world.now, sleep=world.sleep)
        for module in (k3, probe, schedules):
            monkeypatch.setattr(module, "time", clock)
        return run(world, *window, *args, old=old, new=new)
    return start


def test_same(go, tmp_path):
    world = Schedules()
    code, out, err = go(world, "--out", str(tmp_path / "kept"))
    assert code == 0 and out.endswith("verdict: same\n"), err
    assert "original: 6 dates     migrated: 6 dates\n" in out and "GET /e?m=a" in out
    assert "the time zone" in out and "Left out" not in out and "conditions keep" not in out
    names = sorted(p.name for p in (tmp_path / "kept").iterdir())
    assert names == ["kestra-v1-1.log", "kestra-v1-2.log", "kestra-v2-1.log", "kestra-v2-2.log", "v1.json", "v2.json"]
    record = json.loads((tmp_path / "kept/v1.json").read_text())[0]
    assert record["effects"][:2] == ["2025-12-01T11:00:00Z SUCCESS", "GET /e?m=a"]


def test_each_run_has_its_own_server_and_a_window_one_second_earlier(go):
    world = Schedules()
    go(world, old=CONDITIONS, new=WHEN)
    assert [c[0] for c in world.commands].count("run") == 4
    mine = [w for w in world.windows if w[2] == "mine"]
    assert [(image, path) for image, path, *_ in mine] == [(OLD, "/triggers")] * 2 + [(NEW, "/triggers/backfill/create")] * 2
    assert all(w[3] == {"start": "2025-11-30T23:59:59Z", "end": "2025-12-06T23:59:59Z"} for w in mine)
    assert [w[2] for w in world.windows].count("dates-before-conditions") == 1


@pytest.mark.parametrize("new, message", [
    ([on(*DAYS, "2025-12-06T12:00:00Z")], "! Sat 2025-12-06 12:00 UTC   only migrated"),
    ([on(*DAYS[1:])], "! Mon 2025-12-01 11:00 UTC   only original"),
    ([[]], "migrated: 0 dates"),
    ([on(*DAYS[:5]) + on(DAYS[5], calls=["b"])], "Sat 2025-12-06 11:00 UTC:"),
    ([on(*DAYS, calls=["a", "c"])], "! -"),
    ([on(*DAYS, state="FAILED")], "ended FAILED"),
    ([on(*DAYS[1:]), on(*DAYS[1:5])], "not start on the same dates in each run"),
    # Without a `when`, 2.x stops at the end, so a later date is a difference.
    ([on(*DAYS, "2025-12-07T11:00:00Z")], "! Sun 2025-12-07 11:00 UTC   only migrated"),
])
def test_different(go, new, message):
    code, out, err = go(Schedules(new=new))
    assert code == 1 and message in out and out.endswith("verdict: different\n"), err


def test_a_long_list_of_dates_is_cut(go):
    extra = [f"2025-12-0{d}T1{h}:00:00Z" for d in (1, 2) for h in range(2, 9)]
    assert "  ... 4 more\n" in go(Schedules(new=[on(*DAYS, *extra)]))[1]


@pytest.mark.parametrize("world, message", [
    (Schedules(old=[[]]), "never starts between --from and --to"),
    (Schedules(old=[on(*DAYS, calls=[])]), "without calling the recorder"),
    (Schedules(old=[on(*DAYS), on(*DAYS, calls=["b"])]), "different on each run"),
    (Schedules(old=[on(*DAYS), on(*DAYS[1:])]), "same dates in each run"),
    (Schedules(new=[on(*DAYS), on(*DAYS[1:])]), "Use more --repeats"),
    (Schedules(control=DAYS[:2]), "exactly its three dates"),
    (Schedules(new=[on(*DAYS[:2], longer=5)]), "overlap"),
    (Schedules(new=[on(*DAYS, sender="stranger")]), "from execution stranger"),
    (Schedules(old=[on(*DAYS, sender=None)], skew=5), "before the first execution"),
    (Schedules(new=[on(DAYS[0], state="RUNNING")]), "still RUNNING after 90 s"),
    (Schedules(old=[on(*Schedules.many(201))]), "more than 200 dates"),
])
def test_no_verdict(go, world, message):
    code, out, err = go(world)
    assert (code, out) == (2, "") and message in err


class Brief(Schedules):
    """The replay of the user's flow is over before anyone can see it running (CI run 52162242343)."""
    reply = {}

    def call(self, method, path, body=None, content_type=None):
        status, answer = super().call(method, path, body, content_type)
        if method == "PUT" and self.active == "mine":
            self.sleep(1)  # the first date has started before the first look
            return status, self.reply
        if path.startswith("/triggers/") and path.endswith("/mine"):
            return 200, {"results": [{"backfill": None}]}
        return status, answer


def test_a_migrated_flow_that_only_starts_after_the_end_is_different(go):
    code, out, err = go(Brief(new=[on("2025-12-08T11:00:00Z")]), new=WHEN)
    assert code == 1 and "original: 6 dates     migrated: 0 dates\n" in out and "Left out: 1 dates" in out, err


@pytest.mark.parametrize("first, message", [
    ("2025-12-08T11:00:00Z", "never starts between --from and --to"),
    ("2025-12-06T11:00:00Z", "the backfill never started"),
    (None, "the backfill never started"),
])
def test_1_3_says_itself_that_no_date_passes_the_conditions(go, first, message):
    world = Brief(old=[[]])
    world.reply = {"nextExecutionDate": first}
    code, out, err = go(world, old=CONDITIONS, new=WHEN)
    assert (code, out) == (2, "") and message in err


@pytest.mark.parametrize("late", ["call", "broken call"])
def test_a_late_call_of_the_previous_server_is_ignored(go, monkeypatch, late):
    """2.1.1 runs on after the end, so a call can still be on its way when the server is removed (CI run 52167304216)."""
    world = Schedules()
    docker = world.docker

    def remove_during_a_call(command, **more):
        if command[1] == "rm":
            if late == "call":
                world.send("-id999x/e?m=late")
            else:
                world.recorder.problem = "a call could not be recorded: timed out"
        return docker(command, **more)
    monkeypatch.setattr(world, "docker", remove_during_a_call)
    code, out, err = go(world)
    assert code == 0 and "late" not in out, err


def test_an_id_that_is_not_filled_in_is_no_verdict(go):
    world = Schedules()
    world.render = False
    assert "did not put the id" in go(world)[2]


def test_200_dates_are_allowed(go):
    many = on(*Schedules.many(200))
    assert go(Schedules(old=[many], new=[many]))[0] == 0


@pytest.mark.parametrize("before, code, message", [
    (6, 0, "Not tested: whether the conditions"), (201, 2, "more than 200 dates"), (5, 2, "should not be possible")])
def test_dates_before_conditions(go, before, code, message):
    got = go(Schedules(before=before), old=CONDITIONS, new=WHEN)
    assert got[0] == code and message in got[1] + got[2]


def test_dates_after_the_end_are_left_out_only_with_a_when(go):
    late = on(*DAYS, "2025-12-07T11:00:00Z", "2025-12-08T11:00:00Z")
    code, out, _ = go(Schedules(new=[late]), old=CONDITIONS, new=WHEN)
    assert code == 0 and "Left out: 2 dates after --to" in out


def test_a_live_date_is_left_out_on_both_versions(go):
    plan = [on(*DAYS, "2026-12-27T11:00:00Z", calls=["a"])]
    code, out, _ = go(Schedules(old=plan, new=plan))
    assert code == 0 and "original: 6 dates" in out and "Left out: 1 dates on which" in out


@pytest.mark.parametrize("skew", [-30, 30])
def test_the_clock_of_the_container_does_not_matter_for_calls_with_an_id(go, skew):
    plan = [[item for n, day in enumerate(DAYS) for item in on(day, calls=[f"day{n}"])]]
    code, out, _ = go(Schedules(old=plan, new=plan, skew=skew))
    assert code == 0 and "assigned to a date by their time" not in out


def test_calls_without_an_id_go_by_time_and_the_output_says_so(go):
    plan = [on(*DAYS, sender=None)]
    code, out, _ = go(Schedules(old=plan, new=plan))
    assert code == 0 and "6 calls had no execution id" in out


def test_ids_do_not_show_and_a_wrong_date_in_a_call_is_found(go, tmp_path):
    good = [[i for d in DAYS for i in on(d, calls=["{me}-" + d])]]
    bad = [[i for d in DAYS for i in on(d, calls=["{me}-" + d.replace("T11", "T10")])]]
    code, out, _ = go(Schedules(old=good, new=bad), "--out", str(tmp_path / "kept"))
    kept = (tmp_path / "kept/v1.json").read_text() + (tmp_path / "kept/v2.json").read_text()
    assert code == 1 and "<execution>-2025-12-01T10:00:00Z" in out and not re.search(r"id\d+x", out + kept)


def test_a_migrated_flow_that_is_refused_is_different(go):
    world = Schedules()
    world.save[NEW] = (422, {"detail": "bad cron"})
    code, out, _ = go(world)
    assert code == 1 and "refused the migrated flow: bad cron" in out


LISTEN = FLOW + "triggers:\n  - id: l\n    type: io.kestra.plugin.core.trigger.Flow\n"


@pytest.mark.parametrize("args, files, message", [
    ((), {}, "needs --from and --to"),
    (("--from", "2025-12-01"), {}, "needs --from and --to"),
    (("--from", "2025-12-07", "--to", "2025-12-01"), {}, "is not before"),
    (("--from", "2025-12-01", "--to", "2025-12-01"), {}, "is not before"),
    (("--from", "2025-12-01", "--to", "2099-01-01"), {}, "in the future"),
    (("--from", "2025-02-30", "--to", "2025-12-01"), {}, "needs a date such as"),
    (("--from", "2025-12-01T10:00", "--to", "2025-12-07"), {}, "needs a date such as"),
    (("--from", "1969-12-01", "--to", "2025-12-07"), {}, "before 1970"),
    (WINDOW, {"old": FLOW, "new": FLOW}, "neither flow has one"),
    (WINDOW, {"new": FLOW}, "has a Schedule trigger, so there is nothing to replay"),
    (WINDOW, {"new": LISTEN}, "has a Schedule trigger, so there is nothing to replay"),
    ((*WINDOW, "--input", "a=b"), {}, "--input cannot be used"),
    ((*WINDOW, "--fires", "x"), {}, "these have a Schedule trigger"),
    (WINDOW, {"new": CRON + "    allowConcurrent: true\n"}, "'allowConcurrent' is not supported"),
    (WINDOW, {"old": CRON + "    disabled: true\n"}, "is 'disabled'"),
    (WINDOW, {"old": CRON.replace("    cron: '0 11 * * *'\n", "")}, "needs a text 'cron'"),
])
def test_refused_before_docker_is_used(go, args, files, message):
    world = Schedules()
    code, _, err = go(world, window=args, **files)
    assert code == 2 and message in err and world.commands == []


TASK = "id: a\ntasks:\n  - type: io.kestra.plugin.core.http.Request\n    uri: "
REQUEST = "{type: io.kestra.plugin.core.http.Request, uri: "


@pytest.mark.parametrize("source, tags", [
    (TASK + '"http://localhost:9000/e?x={{ flow.id }}"  # http://localhost:9000/\n', 1),
    (TASK + "'http://127.0.0.1:9000'\n", 1),
    (TASK + "http://localhost:9000/é?a=1\n", 1),
    (TASK + ">-\n      http://localhost:9000/e\n", 1),
    ("tasks: [" + REQUEST + "http://localhost:9000/a}, " + REQUEST + "'http://localhost:9000/b'}]\n", 2),
    ("pluginDefaults:\n  - type: io.kestra.plugin.core.http.Request\n    values:\n      uri: http://localhost:9000/e\n", 1),
    # Not a request, or the same text is used in another place.
    ("tasks:\n  - type: io.kestra.plugin.core.log.Log\n    message: http://localhost:9000/e\n", 0),
    ("v: &u 'http://localhost:9000/e'\n" + TASK[6:] + "*u\n", 0),
])
def test_the_id_goes_only_into_the_address_of_a_request(source, tags):
    tagged = check.tag_requests(source, "http://r:1/t")
    assert tagged.count(check.ID_TAG) == tags and "localhost:9000" not in tagged
    assert yaml.safe_load(tagged.replace(check.ID_TAG, "")) == yaml.safe_load(check.RECORDER_URL.sub("http://r:1/t", source))


# --- the records of CI run 52127566313 --------------------------------------------------------------

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUN = ROOT / "results" / "2026-12-27_run52127566313"


def recorded(case):
    return [json.loads((RUN / case / f"{major}.json").read_text(encoding="utf-8")) for major in ("v1", "v2")]


@pytest.mark.parametrize("case, same, before, original, migrated, after_end", [
    ("good", True, 62, 43, 43, 21), ("extra-days", False, 62, 43, 62, 20), ("extra-hours", False, 168, 56, 63, 21)])
def test_the_recorded_run_gives_the_same_verdict_again(case, same, before, original, migrated, after_end):
    old, new = recorded(case)
    check.check_schedule_reference(old)
    found, lines = check.schedule_verdict(old, new)
    assert found is same
    assert lines[:2] == [f"dates before conditions: {before}", f"original: {original} dates     migrated: {migrated} dates"]
    assert max(record["after_end"] for record in new) == after_end
    assert [record["by_time"] for record in old + new] == [0] * 4


def test_the_recorded_original_that_never_starts():
    with pytest.raises(check.NoVerdict, match="never starts between"):
        check.check_schedule_reference(json.loads((RUN / "never" / "v1.json").read_text(encoding="utf-8")))


def test_the_schedule_example_in_the_guide_is_the_recorded_output():
    guide = (ROOT / "docs" / "guide.md").read_text(encoding="utf-8")
    example = next(block for block in guide.split("```") if "dates before conditions" in block)
    shown = [line for line in example.strip().splitlines() if line not in ("", "...")]
    same, lines = check.schedule_verdict(*recorded("extra-days"))
    assert not same and shown.pop() == "verdict: different"
    assert len(shown) == 5 and shown == [line for line in lines if line in shown]
