"""K2 of spec 04: the Flow-trigger flows of the kestra-migrate corpus, run on both versions.

`build` turns the tool outputs into case folders under corpus/k2/ (never the hand-written upstreams),
`plan` prints the CI matrix and `merge` joins the probe shards.
"""
import argparse
import difflib
import json
import pathlib
import re
import sys

import yaml

from kmgym import probe

PINNED_CORPUS = "kestra-io/kestra2-flow-migration@afd42ea9e61aa228c7523e8e01ff6facade3b221"
FLOW_TRIGGER = "io.kestra.plugin.core.trigger.Flow"
EXPECTED_SELECTED = 39
# Amendment 6.
EXCLUDED = {
    "original-condition-flows/flow_multiple_preconditions_deadline.yaml":
        "can only fire between midnight and 09:00 UTC, so the result would depend on when CI runs",
    "original-condition-flows/bad_example.yaml":
        "its conditions contradict each other, so no upstream satisfies it",
}
# Case name -> raw v1 outcome, for cases whose v1 did not behave on 1.3.52 (gate 1).
GATE1_DROPPED = {
    "flow_execution_outputs": "v1 NOT_TRIGGERED on 1.3.52 in both repeats, its negative NOT_TRIGGERED (CI run 51023405281)",
}
SHARDS = {"v1": 5, "v2": 14}

_CORE_SINKS = {"io.kestra.plugin.core.log.Log", "io.kestra.plugin.core.debug.Echo", "io.kestra.plugin.core.debug.Return"}
_NOTIFICATION = re.compile(r"(Execution|IncomingWebhook|MailSend|notify|Notification)$|notifications?\.", re.I)
MESSAGE_KEYS = ("message", "messageText", "payload", "text", "body", "format")
# Properties that change whether or how often a task runs: a plain recorder call would not keep them.
_CONTROL_KEYS = {"runIf", "disabled", "retry", "timeout", "allowFailure", "allowWarning", "tasks"}
_GENERATED = ("v1.yaml", "v2_observed_kestra_migrate.yaml", "v2_good_pr15.yaml", "kestra_migrate.log",
              "kestra_migrate_pr15.log", "ADAPTATION.diff", "source.txt")
_UPSTREAMS = ("upstream.yaml", "upstream_neg.yaml", "upstream_2.yaml")
# Variants written by hand, by case (Amendment 7). Any other file that build did not write is an error.
CONTROLS = {"flow_condition_executionflow": ("v2_good_trigger_states.yaml",)}


class BuildError(ValueError):
    pass


def is_sink(task_type):
    return task_type in _CORE_SINKS or bool(_NOTIFICATION.search(task_type))


def _tasks_span(lines):
    """Line range of the top-level `tasks:` block, without the blank lines and top-level comments after it."""
    starts = [i for i, line in enumerate(lines) if re.match(r"tasks:\s*(#.*)?$", line.rstrip("\r\n"))]
    if len(starts) != 1:
        raise BuildError(f"expected one top-level tasks: block, found {len(starts)}")
    start = starts[0]
    end = start + 1
    while end < len(lines) and (not lines[end].strip() or lines[end].startswith((" ", "\t", "#", "- "))):
        end += 1
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].startswith("#")):
        end -= 1
    return start, end


def _tasks_block(source):
    lines = source.splitlines(keepends=True)
    start, end = _tasks_span(lines)
    return "".join(lines[start:end])


def _body(task):
    messages = [k for k in MESSAGE_KEYS if k in task and "secret(" not in str(task[k])]
    if len(messages) > 1:
        raise BuildError(f"{task['id']}: two messages ({', '.join(messages)})")
    if messages:
        return str(task[messages[0]])
    lines = []
    for key, value in task.items():
        dumped = json.dumps(value, default=str)
        if key in ("id", "type") or "secret(" in dumped or not ("{{" in dumped or "{%" in dumped):
            continue
        if not isinstance(value, str):
            raise BuildError(f"{task['id']}: templated property {key} is not a string")
        lines.append(f"{key}={value}")
    if not lines:
        raise BuildError(f"{task['id']}: nothing to send")
    return "\n".join(lines)


def _recorder_task(task):
    if not is_sink(task["type"]):
        raise BuildError(f"{task['id']}: {task['type']} is not a sink")
    control = sorted(_CONTROL_KEYS & set(task))
    if control:
        raise BuildError(f"{task['id']}: cannot keep {', '.join(control)}")
    return (
        f"  - id: {task['id']}\n"
        "    type: io.kestra.plugin.core.http.Request\n"
        "    method: POST\n"
        f'    uri: "http://localhost:9000/e?m={task["id"]}&x={{{{ execution.id }}}}"\n'
        "    contentType: text/plain\n"
        f"    body: {json.dumps(_body(task), ensure_ascii=False)}\n"
    )


def adapt(source):
    """Replace the whole tasks block with recorder calls; every other byte stays."""
    lines = source.splitlines(keepends=True)
    start, end = _tasks_span(lines)
    tasks = yaml.safe_load("".join(lines[start:end]))["tasks"]
    return "".join(lines[:start]) + "tasks:\n" + "".join(map(_recorder_task, tasks)) + "".join(lines[end:])


def survives(original, migrated):
    """Amendment 5: substitution replaces the tasks block, so a rewrite inside it would be lost."""
    return _tasks_block(original) == _tasks_block(migrated)


def has_flow_trigger(source):
    code = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("#"))
    if FLOW_TRIGGER not in code:
        return False
    return any(t.get("type") == FLOW_TRIGGER for t in yaml.safe_load(source).get("triggers") or [])


def case_names(paths):
    names = {}
    for path in paths:
        prefix = "sanity_" if path.startswith("sanitychecks/") else ""
        names[path] = prefix + pathlib.PurePosixPath(path).stem.replace("-", "_")
    taken = list(names.values())
    for path, name in names.items():
        # original-condition-flows/failure_alert_slack and example-blueprints/failure-alert-slack.
        if taken.count(name) > 1 and path.startswith("original-condition-flows/"):
            names[path] = f"original_{name}"
    if len(set(names.values())) != len(names):
        raise BuildError(f"case names are not unique: {sorted(names.values())}")
    return names


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def _pr15_output(folder):
    produced = [p for p in (folder / "out").rglob("*") if p.is_file()]
    if len(produced) != 1:
        raise BuildError(f"{folder}: expected one PR #15 output file, found {len(produced)}")
    return _read(produced[0])


def _write_case(folder, path, source, release, release_log, fixed, fixed_log):
    folder.mkdir(parents=True, exist_ok=True)
    for name in _GENERATED:
        (folder / name).unlink(missing_ok=True)
    adapted = adapt(source)
    _write(folder / "v1.yaml", adapted)
    _write(folder / "v2_observed_kestra_migrate.yaml", adapt(release))
    _write(folder / "kestra_migrate.log", release_log)
    diff = difflib.unified_diff(source.splitlines(keepends=True), adapted.splitlines(keepends=True),
                                f"original/{path}", f"adapted/{path}")
    _write(folder / "ADAPTATION.diff", "".join(d if d.endswith("\n") else d + "\n" for d in diff))
    _write(folder / "source.txt", f"input-flows/{path}\n{PINNED_CORPUS}\n")
    if fixed != release:
        _write(folder / "v2_good_pr15.yaml", adapt(fixed))
        _write(folder / "kestra_migrate_pr15.log", fixed_log)


def _unnamed_files(out_dir, cases, controls):
    found = [p.name for p in out_dir.iterdir() if p.is_file() and p.name not in ("SAMPLE.md", "PILOT")]
    for case in cases:
        allowed = {*_GENERATED, *_UPSTREAMS, *controls.get(case, ())}
        found += [f"{case}/{p.name}" for p in (out_dir / case).iterdir() if p.name not in allowed]
    return sorted(found)


def build(pool_dir, pr15_dir, out_dir, expected=EXPECTED_SELECTED, excluded=EXCLUDED, dropped=GATE1_DROPPED,
          controls=CONTROLS):
    pool_dir, pr15_dir, out_dir = map(pathlib.Path, (pool_dir, pr15_dir, out_dir))
    rows = json.loads((pool_dir / "pool.json").read_text(encoding="utf-8"))
    flows = {}
    for row in rows:
        if row["rewritten"]:
            source = _read(pool_dir / "inputs" / row["path"])
            if has_flow_trigger(source):
                flows[row["path"]] = (row, source)
    reasons, selected = {}, []
    for path, (_, source) in flows.items():
        types = [t["type"] for t in yaml.safe_load(source).get("tasks") or []]
        others = sorted({t for t in types if not is_sink(t)})
        if others or not types:
            reasons[path] = f"not a sink: {', '.join(others) or 'no tasks'}"
        else:
            selected.append(path)
    if len(selected) != expected:
        raise BuildError(f"selected {len(selected)} flows, expected {expected}: {selected}")
    unused = sorted(set(excluded) - set(selected))
    if unused:
        raise BuildError(f"named exclusions that match no selected flow: {unused}")
    names = case_names(list(flows))
    included = []
    for path in selected:
        row, source = flows[path]
        release = _read(pool_dir / "outputs" / path)
        fixed = _pr15_output(pr15_dir / path)
        if path in excluded:
            reasons[path] = excluded[path]
        elif not (survives(source, release) and survives(source, fixed)):
            reasons[path] = "rewrite inside a sink"
        elif names[path] in dropped:
            reasons[path] = f"dropped at gate 1: {dropped[names[path]]}"
        else:
            fixed_log = (pr15_dir / path / "stderr.log").read_text(encoding="utf-8", errors="replace")
            _write_case(out_dir / names[path], path, source, release, row["log"], fixed, fixed_log)
            included.append(path)
    out_dir.mkdir(parents=True, exist_ok=True)
    stale = sorted(p.name for p in out_dir.iterdir() if p.is_dir() and p.name not in {names[i] for i in included})
    if stale:
        raise BuildError(f"case folders that are no longer included, remove them by hand: {stale}")
    unnamed = _unnamed_files(out_dir, [names[i] for i in included], controls)
    if unnamed:
        raise BuildError(f"files that build did not write and nobody named, remove them: {unnamed}")
    table = [
        "# K2 sample",
        "",
        f"Generated by `kmgym.k2 build` from {PINNED_CORPUS}: every pool flow with a Flow trigger.",
        f"{len(flows)} with a Flow trigger, {len(selected)} with only sink tasks, {len(included)} included.",
        "",
        "| corpus path | case | status | reason |",
        "|---|---|---|---|",
        *(f"| {p} | {names[p]} | {'included' if p in included else 'excluded'} | {reasons.get(p, '')} |"
          for p in sorted(flows)),
        "",
    ]
    _write(out_dir / "SAMPLE.md", "\n".join(table))
    print(f"flow-trigger flows: {len(flows)}, selected: {len(selected)}, included: {len(included)}")
    for path, reason in sorted(reasons.items()):
        print(f"excluded {path}: {reason}")


def plan(corpus):
    pilot = (pathlib.Path(corpus) / "PILOT").exists()
    images = {"v1": "kestra/kestra:v1.3.52", "v2": "kestra/kestra:v2.1.1"}
    matrix = []
    for major, count in SHARDS.items():
        count = 1 if pilot else count
        matrix += [{"major": major, "image": images[major], "shard": f"{i}/{count}", "index": i}
                   for i in range(1, count + 1)]
    return matrix


def merge(shards, corpus, repeats):
    """(v1 results, v2 results, problems). A problem means the run is incomplete or the harness failed."""
    expected = {f"{case}/{variant}" for major in ("v1", "v2") for case, variant in probe.k2_units(corpus, major)}
    results, problems = {}, []
    for path in shards:
        for key, runs in json.loads(pathlib.Path(path).read_text(encoding="utf-8")).items():
            if key in results:
                problems.append(f"{key}: in more than one shard")
            results[key] = runs
    problems += [f"{key}: missing" for key in sorted(expected - set(results))]
    problems += [f"{key}: not in the corpus" for key in sorted(set(results) - expected)]
    for key in sorted(expected & set(results)):
        if len(results[key]) != repeats:
            problems.append(f"{key}: {len(results[key])} records, expected {repeats}")
        for i, record in enumerate(results[key]):
            if "error" in record:
                problems.append(f"{key} run {i}: {record['error']}")
            elif "ERROR" in (record["outcome"], record.get("negative", {}).get("outcome")):
                problems.append(f"{key} run {i}: harness error, not a result")
    v1 = {k: results[k] for k in sorted(results) if k.endswith("/v1")}
    v2 = {k: results[k] for k in sorted(results) if not k.endswith("/v1")}
    return v1, v2, problems


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kmgym.k2")
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build")
    b.add_argument("--pool", required=True)
    b.add_argument("--pr15", required=True)
    b.add_argument("--out", default="corpus/k2")
    p = commands.add_parser("plan")
    p.add_argument("--corpus", default="corpus/k2")
    m = commands.add_parser("merge")
    m.add_argument("shards", nargs="+")
    m.add_argument("--corpus", default="corpus/k2")
    m.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args(argv)
    if args.command == "build":
        build(args.pool, args.pr15, args.out)
    elif args.command == "plan":
        print(f"matrix={json.dumps({'include': plan(args.corpus)})}")
    else:
        v1, v2, problems = merge(args.shards, args.corpus, args.repeats)
        for name, data in (("v1.json", v1), ("v2.json", v2)):
            _write(name, json.dumps(data, indent=2))
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
