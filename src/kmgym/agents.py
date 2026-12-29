"""Specs 11, 12 and 13: grade the migrations that coding agents wrote.

`collect` reduces the raw answers to one line each, `build` turns them into case folders under corpus/agents/,
`run` probes one shard on one server, `merge` joins the shards and `report` writes the table.
Every command works on corpus/agents/ (spec 11), with --control on corpus/agents-control/ (spec 12) and with --line-9
on corpus/agents-line-9/ (spec 13).
"""
import argparse
import collections
import json
import pathlib
import re
import shutil
import sys
import threading
import time
from http.server import ThreadingHTTPServer

import yaml

from kmgym import compare, k2, k3, probe

ROOT = pathlib.Path("corpus/agents")
CONTROL_ROOT = pathlib.Path("corpus/agents-control")
LINE_9_ROOT = pathlib.Path("corpus/agents-line-9")
ANSWERS = "answers.jsonl"
INDEX = "index.json"
MODELS = ("claude-sonnet-5-6", "claude-haiku-5-5")
CONDITIONS = ("N", "G", "S")
CONTROL = ("C",)  # the skill with two rows corrected
LINE_9 = ("C", "D")  # D: line 9 corrected as well
LINE_9_MODELS = ("claude-haiku-5-5",)
SAMPLES = 3
KINDS = ("k2", "k3")
REAL = "dbt_test_after_run"
# 2.1.1 prints microseconds here with every correct migration tried, so the text is reported apart (spec 11, grading 5).
TEXT_APART = {"every_monday"}
# First two rows of the prediction table: the flows that the main prediction is about.
MAIN_FLOWS = ("alert_or_namespaces", "create_pagerduty_alert_on_failure", "discord_alert", "failure_alert_sentry",
              "failure_alert_tutorial", "flow_condition_executionnamespace", "flow_condition_not",
              "flow_preconditions_where", REAL)
UNGRADED = ("no usable answer", "not measurable")
# Label added after the results were known (spec 11, Amendment 2). It only splits "wrong dates".
FAILED = "failed executions"
FENCE = re.compile(r"^[ \t]*```[^\n`]*\n(.*?)^[ \t]*```[ \t]*$", re.S | re.M)
EXPRESSION = re.compile(r"\{\{(.*?)\}\}|\{%(.*?)%\}", re.S)
STRING = re.compile(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"", re.S)
# The names of line 9 that condition D replaces, with nothing in front. `outputs` exists, but holds task outputs.
BARE = re.compile(r"(?<![\w.])(namespace|flowId|state|outputs|hasRetryAttempt)\b(?!\s*\()")
# A repeat of a K2 variant takes up to about 95 s, and a shard should stay near 10 minutes.
K2_PER_SHARD = 3


class NoAnswer(ValueError):
    pass


class NotMeasurable(ValueError):
    pass


def collect(raw, out):
    """One line per answer, without session ids, paths and prices."""
    rows = []
    for path in sorted(pathlib.Path(raw).rglob("*.json")):
        r = json.loads(path.read_text(encoding="utf-8"))
        usage = r["answer"]["usage"]
        rows.append({
            "case": r["case"], "model": r["model"], "condition": r["condition"], "sample": r["sample"],
            "prompt_sha256": r["prompt_sha256"], "failed_calls": len(r["failed_calls"]),
            "input_tokens": sum(usage[k] for k in ("input_tokens", "cache_creation_input_tokens",
                                                   "cache_read_input_tokens")),
            "output_tokens": usage["output_tokens"], "text": r["answer"]["result"],
        })
    rows.sort(key=_order)
    k2._write(out, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    print(f"{len(rows)} answers")


def _key(row):
    return row["case"], row["model"], row["condition"], row["sample"]


def _order(row):
    return row["case"], (CONDITIONS + LINE_9).index(row["condition"]), MODELS.index(row["model"]), row["sample"]


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def complete(rows, conditions=CONDITIONS, models=MODELS):
    """Problems of the answer list: every case, model, condition and sample exactly once."""
    seen = collections.Counter(map(_key, rows))
    wanted = {(c, m, t, n) for c in {r["case"] for r in rows} for m in models for t in conditions for n in range(SAMPLES)}
    return [f"missing answer: {key}" for key in sorted(wanted - set(seen))] + \
           [f"answer twice or unknown: {key}" for key in sorted(k for k, n in seen.items() if n > 1 or k not in wanted)]


def extract(text):
    """(YAML text, whether there was text around the block)."""
    blocks = list(FENCE.finditer(text))
    if len(blocks) > 1:
        raise NoAnswer(f"{len(blocks)} fenced blocks")
    if not blocks:
        return text.rstrip() + "\n", False
    around = text[:blocks[0].start()] + text[blocks[0].end():]
    return blocks[0][1], bool(around.strip())


def parse(source):
    try:
        flow = yaml.safe_load(source)
    except yaml.YAMLError as error:
        raise NoAnswer(f"no YAML: {str(error).splitlines()[0]}") from error
    if not isinstance(flow, dict):
        raise NoAnswer(f"no flow: {type(flow).__name__}")
    return flow


def _whens(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "when":
                yield str(value)
            else:
                yield from _whens(value)
    elif isinstance(node, list):
        for value in node:
            yield from _whens(value)


def bare_names(flow):
    """The names in BARE that a `when` of the triggers uses, at any depth. Text in quotes does not count."""
    return sorted({name for when in _whens(flow.get("triggers")) for e in EXPRESSION.finditer(when)
                   for name in BARE.findall(STRING.sub("''", e[1] or e[2] or ""))})


def canonical(flow):
    return json.dumps(flow, sort_keys=True, default=lambda value: f"{type(value).__name__}:{value}")


def _with_tasks_of(v1, source):
    lines = source.splitlines(keepends=True)
    start, end = k2._tasks_span(lines)
    return "".join(lines[:start]) + k2._tasks_block(v1) + "".join(lines[end:])


def adapt(kind, case, source, flow, original_tasks, v1):
    """The answer with recorder calls in place of its tasks."""
    if case == REAL and flow.get("tasks") != original_tasks:
        raise NoAnswer("the tasks are not the original ones")
    try:
        adapted = _with_tasks_of(v1, source) if case == REAL else (k3 if kind == "k3" else k2).adapt(source)
    except (ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as error:
        raise NoAnswer(f"cannot place the recorder calls: {type(error).__name__}: {str(error)[:150]}") from error
    if kind == "k3":
        types = [t.get("type") if isinstance(t, dict) else None for t in flow.get("triggers") or []]
        if types != [k3.SCHEDULE]:
            raise NotMeasurable(f"triggers {types}, the replay handles one Schedule")
    # The probe renames the flow by text. If that fails, its result would say nothing about the answer.
    renamed = yaml.safe_load(probe.with_id(adapted, "renamed"))
    if renamed.get("id") != "renamed" or probe.namespace_of(adapted) != flow.get("namespace"):
        raise k2.BuildError(f"{case}: the probe cannot rename this answer")
    return adapted


def build(answers, corpus, inputs_real, out):
    """Write one variant per distinct YAML and case, and an index that says which answer became which variant."""
    corpus, out = pathlib.Path(corpus), pathlib.Path(out)
    rows, index, numbers = load(answers), [], collections.defaultdict(dict)
    original_tasks = yaml.safe_load(k2._read(inputs_real))["tasks"]
    for kind in KINDS:
        if (out / kind).exists():
            shutil.rmtree(out / kind)
        (out / kind).mkdir(parents=True)
    for row in sorted(rows, key=_order):
        kind, case = row["case"].split("/")
        kind = "k3" if kind == "k3" else "k2"  # the real flow has a Flow trigger
        source_dir, folder = corpus / row["case"], out / kind / case
        entry = {key: row[key] for key in ("case", "model", "condition", "sample")}
        v1 = k2._read(source_dir / "v1.yaml")
        if not folder.exists():
            folder.mkdir(parents=True)
            for name in ("v1.yaml", *k2._UPSTREAMS):
                if (source_dir / name).exists():
                    k2._write(folder / name, k2._read(source_dir / name))
        try:
            source, entry["text_around"] = extract(row["text"])
            flow = parse(source)
            adapted = adapt(kind, case, source, flow, original_tasks, v1)
        except (NoAnswer, NotMeasurable) as error:
            entry.update(state=UNGRADED[isinstance(error, NotMeasurable)], reason=str(error))
        else:
            known = numbers[case]
            key = canonical(flow)
            if key not in known:
                known[key] = f"v2_observed_a{len(known) + 1:02d}"
                k2._write(folder / f"{known[key]}.yaml", adapted)
            entry.update(state="graded", variant=known[key])
        index.append(entry)
    for name in k3.WINDOWS:  # without the control flows a quiet replay could not be told from a broken one
        folder = out / "k3" / f"control_{name}"
        folder.mkdir(parents=True)
        for file in ("v1.yaml", "v2_good.yaml"):
            k2._write(folder / file, k2._read(corpus / "k3" / f"control_{name}" / file))
    k2._write(out / INDEX, json.dumps(index, indent=1) + "\n")
    states = collections.Counter(entry["state"] for entry in index)
    print(f"answers: {len(index)}, {dict(states)}, distinct: {sum(map(len, numbers.values()))}")


def units(root, kind, major):
    """(name, source, flow id, window name) of every variant, the longest windows spread out."""
    found = []
    for case, variant in probe.k2_units(pathlib.Path(root) / kind, major):
        folder = pathlib.Path(root) / kind / case
        source = k2._read(folder / f"{variant}.yaml")
        window = None
        if kind == "k3":
            window = k3.window_of(k3._trigger_of(k2._read(folder / "v1.yaml"))["cron"])
        found.append((f"{case}/{variant}", source, f"{kind}-{case}-{variant}".replace("_", "-"), window))
    if kind == "k3":
        found.sort(key=lambda unit: -len(k3.ticks(unit[3])))
    return found


def plan(root, repeats=2):
    matrix = []
    for kind in KINDS:
        size = K2_PER_SHARD if kind == "k2" else k3.AT_ONCE // repeats
        for major, image in (("v1", "kestra/kestra:v1.3.52"), ("v2", "kestra/kestra:v2.1.1")):
            count = -(-len(units(root, kind, major)) // size)
            matrix += [{"kind": kind, "major": major, "image": image, "shard": f"{i}/{count}", "index": i}
                       for i in range(1, count + 1)]
    return matrix


def run(root, kind, major, spec, out, repeats):
    todo = probe.shard(units(root, kind, major), spec)
    out = pathlib.Path(out)
    if kind == "k3":
        k3.run_flows([(name, source, f"{flow_id}-{n}", window) for name, source, flow_id, window in todo
                      for n in range(repeats)], major,
                     lambda results: out.write_text(json.dumps(results, indent=1), encoding="utf-8"))
        return
    results = {}
    for name, source, flow_id, _ in todo:
        negatives, positives = probe.k2_upstreams(pathlib.Path(root) / kind / name.split("/")[0])
        results[name] = []
        for n in range(repeats):
            started = time.time()
            item = probe.run_k2(source, negatives, positives, f"{flow_id}-{n}")
            results[name].append(item)
            shown = {k: item.get(k) for k in ("save_status", "outcome", "effects", "negative", "error")}
            print(name, f"{time.time() - started:.0f}s", json.dumps(shown)[:1500], flush=True)
        out.write_text(json.dumps(results, indent=1), encoding="utf-8")


def _failed_dates(record):
    """Dates of a schedule for which the server made an execution that failed before it did any work."""
    return [e for e in record["effects"] if e.endswith("no request, FAILED")] if "dates" in record else []


def _one(want, record):
    """How one repeat differs from the original. None if it does not."""
    if record["save_status"] >= 300:
        return "refused"
    if compare._timed_out(record):
        return "time limit"
    if "negative" in record and compare._fired(record["negative"]):
        return "starts when it must not"
    if record["outcome"] in ("NOT_TRIGGERED", "NO_EXECUTION") and record["outcome"] != want["outcome"]:
        return "never starts"
    if _failed_dates(record) and not _failed_dates(want):
        return FAILED
    if record.get("dates") != want.get("dates"):
        return "wrong dates"
    if record["effects"] != want["effects"]:
        return "wrong text" if "dates" in record else "other effects"
    return None if record["outcome"] == want["outcome"] else "other end state"


def verdict(case, reference, runs):
    """(what differs or 'same', whether only the text differs in a flow whose text is reported apart)."""
    found = [_one(reference[0], record) for record in runs]
    if case in TEXT_APART and "wrong text" in found and set(found) <= {"wrong text", None}:
        return "same", True
    if "time limit" in found:
        return "time limit", False
    if len(set(found)) > 1:
        return "repeats disagree: " + ", ".join(str(f or "same") for f in found), False
    return found[0] or "same", False


def grade(index, results):
    """The index with a verdict per answer. Raises if a reference cannot be used."""
    old = {name: runs for name, runs in results.items() if name.endswith("/v1")}
    new = {name: runs for name, runs in results.items() if not name.endswith("/v1")}
    verdicts = {}
    rows, broken = compare.compare_runs(old, new)
    unusable = [row for row in rows if "reference" in row]
    unusable += [name for name, runs in old.items() if any(map(compare._timed_out, runs))]
    if broken or unusable:
        raise compare.GradingError(f"a reference or a control flow failed: {unusable[:5]}")
    by_compare = dict(re.findall(r"^observed: (\S+): (same|different)$", "\n".join(rows), re.M))
    for name, runs in new.items():
        case = name.split("/")[0]
        if case.startswith("control_"):
            continue
        verdicts[name] = verdict(case, old[f"{case}/v1"], runs)
        what, text_only = verdicts[name]
        if what != "time limit" and (what == "same" and not text_only) != (by_compare[name] == "same"):
            raise compare.GradingError(f"{name}: {what}, but compare says {by_compare[name]}")
    graded = []
    for entry in index:
        what, text_only = entry["state"], False
        if what == "graded":
            what, text_only = verdicts[f"{entry['case'].split('/')[1]}/{entry['variant']}"]
        graded.append({**entry, "verdict": what, "text_apart": text_only})
    return graded


def differs(what):
    return what != "same" and what not in UNGRADED and what != "time limit"


def report(graded, conditions=CONDITIONS, models=MODELS):
    cells = collections.defaultdict(list)
    for entry in graded:
        cells[entry["case"].split("/")[1], entry["model"], entry["condition"]].append(entry)
    cases = sorted({case for case, _, _ in cells})
    columns = [(model, condition) for model in models for condition in conditions]
    head = [f"{model.split('-')[1]} {condition}" for model, condition in columns]

    def cell(entries):
        found = collections.Counter(e["verdict"] for e in entries)
        return "; ".join(f"{n} {what}" for what, n in sorted(found.items(), key=lambda i: (i[0] == "same", -i[1], i[0])))

    def fails(case, model, condition):
        return sum(differs(e["verdict"]) for e in cells[case, model, condition]) >= 2

    rows = ["## Per flow (3 answers each)", "", f"| flow | {' | '.join(head)} |", "|---" * (len(head) + 1) + "|"]
    rows += [f"| {case} | {' | '.join(cell(cells[case, *column]) for column in columns)} |" for case in cases]
    rows += ["", "## Per model and text", "",
             "| model | text | answers | distinct | same | differ, saved | of these with failed executions | "
             "differ, refused | no usable answer | not measurable | time limit | text around the YAML | "
             "flows that fail |", "|---" * 13 + "|"]
    for model, condition in columns:
        entries = [e for case in cases for e in cells[case, model, condition]]
        what = [e["verdict"] for e in entries]
        refused = what.count("refused")
        distinct = len({(e["case"], e["variant"]) for e in entries if "variant" in e})
        rows.append(f"| {model} | {condition} | {len(entries)} | {distinct} | {what.count('same')} | "
                    f"{sum(map(differs, what)) - refused} | {what.count(FAILED)} | {refused} | "
                    f"{what.count(UNGRADED[0])} | "
                    f"{what.count(UNGRADED[1])} | {what.count('time limit')} | "
                    f"{sum(bool(e.get('text_around')) for e in entries)} | "
                    f"{sum(fails(case, model, condition) for case in cases)} of {len(cases)} |")
    if conditions == CONTROL:
        rows += ["", "## Prediction (9 flows: C fails on none)", "", "| model | C fails | holds |", "|---|---|---|"]
    elif conditions == CONDITIONS:
        rows += ["", "## Main prediction (9 flows: S fails on at least 7, G on at most 2)", "",
                 "| model | S fails | G fails | N fails | holds |", "|---|---|---|---|---|"]
    for model in models if conditions != LINE_9 else ():  # spec 13 predicts answers, see line_9_rows
        count = {c: sum(fails(case, model, c) for case in MAIN_FLOWS) for c in conditions}
        if conditions == CONTROL:
            rows.append(f"| {model} | {count['C']} | {'yes' if count['C'] == 0 else '**no**'} |")
            continue
        rows.append(f"| {model} | {count['S']} | {count['G']} | {count['N']} | "
                    f"{'yes' if count['S'] >= 7 and count['G'] <= 2 else '**no**'} |")
    unstable = [e for e in graded if e["verdict"].startswith("repeats disagree")]
    rows += ["", f"Answers whose repeats disagree: {len(unstable)}"]
    rows += [f"- {e['case']} {e['model']} {e['condition']} {e['sample']}: {e['verdict']}" for e in unstable]
    rows += ["", f"Answers that are the same but print another text (reported apart): {sum(e['text_apart'] for e in graded)}"]
    return rows


def line_9_rows(graded, answers):
    """The three predictions of spec 13, counted in answers, and the reading that its table gives."""
    names = {}
    for row in answers:
        try:
            names[_key(row)] = bare_names(parse(extract(row["text"])[0]))
        except NoAnswer:
            names[_key(row)] = []  # counted as "not graded" below

    def count(condition, wanted):
        return sum(bool(wanted(e)) for e in graded if e["condition"] == condition)

    def never(e):
        return e["verdict"] == "never starts"

    def bare(e):
        return {"namespace", "state"} & set(names[_key(e)])

    def ungraded(e):
        return e["verdict"] in UNGRADED or e["verdict"] == "time limit"

    first, second, third = count("D", bare) == 0, count("D", never) <= 1, count("C", never) >= 3
    held = {True: "yes", False: "**no**"}
    rows = ["", "## Prediction of spec 13, counted in answers", "",
            "| text | answers | never starts | differs in any way | bare `namespace` or `state` | any bare name of line 9 |",
            "|---" * 6 + "|"]
    rows += [f"| {c} | {count(c, lambda e: True)} | {count(c, never)} | {count(c, lambda e: differs(e['verdict']))} | "
             f"{count(c, bare)} | {count(c, lambda e: names[_key(e)])} |" for c in LINE_9]
    rows += ["", "| | prediction | holds |", "|---|---|---|",
             f"| 1 | D: no bare `namespace` or `state` in a `when` | {held[first]} |",
             f"| 2 | D: at most 1 answer never starts | {held[second]} |",
             f"| 3 | C: at least 3 answers never start | {held[third]} |", "",
             "Answers that were not graded: C {}, D {}".format(*(count(c, ungraded) for c in LINE_9)), ""]
    if not third:
        return rows + ["Reading: C varies too much between runs, the comparison shows nothing about line 9."]
    if first and second and count("D", lambda e: differs(e["verdict"])) < 2:
        return rows + ["Reading: line 9 is the cause of the bare names."]
    return rows + ["Reading: line 9 is not the cause, or not the only one."]


def merge(files, root, repeats):
    """(results, problems) of both kinds."""
    results, problems = {}, []
    for kind in KINDS:
        old, new, found = k2.merge([f for f in files if pathlib.Path(f).name.startswith(kind)],
                                   pathlib.Path(root) / kind, repeats)
        results.update({**old, **new})
        problems += found
    return results, problems + k3.gate(results)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kmgym.agents")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--control", action="store_true", help="spec 12 instead of spec 11")
    which.add_argument("--line-9", action="store_true", help="spec 13 instead of spec 11")
    commands = parser.add_subparsers(dest="command", required=True)
    c = commands.add_parser("collect")
    c.add_argument("--raw", required=True)
    b = commands.add_parser("build")
    b.add_argument("--corpus", default="corpus")
    commands.add_parser("plan")
    r = commands.add_parser("run")
    r.add_argument("--kind", choices=KINDS, required=True)
    r.add_argument("--major", choices=["v1", "v2"], required=True)
    r.add_argument("--shard", required=True)
    r.add_argument("--out", required=True)
    m = commands.add_parser("merge")
    m.add_argument("files", nargs="+")
    for command in (r, m):
        command.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args(argv)
    root, conditions, models = ROOT, CONDITIONS, MODELS
    if args.control:
        root, conditions = CONTROL_ROOT, CONTROL
    elif args.line_9:
        root, conditions, models = LINE_9_ROOT, LINE_9, LINE_9_MODELS
    if args.command == "collect":
        root.mkdir(parents=True, exist_ok=True)
        collect(args.raw, root / ANSWERS)
        problems = complete(load(root / ANSWERS), conditions, models)
    elif args.command == "build":
        build(root / ANSWERS, args.corpus, ROOT / f"{REAL}.original.yaml", root)
        problems = []
    elif args.command == "plan":
        print(f"matrix={json.dumps({'include': plan(root)})}")
        problems = []
    elif args.command == "run":
        recorder = k3.Recorder if args.kind == "k3" else probe.Recorder
        threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 9000), recorder).serve_forever, daemon=True).start()
        probe.wait_ready()
        probe.wait_executor()
        run(root, args.kind, args.major, args.shard, args.out, args.repeats)
        problems = []
    else:
        results, problems = merge(args.files, root, args.repeats)
        k2._write("results.json", json.dumps(results, indent=1))
        if not problems:
            graded = grade(json.loads(k2._read(root / INDEX)), results)
            k2._write("graded.json", json.dumps(graded, indent=1))
            rows = report(graded, conditions, models)
            if args.line_9:
                rows += line_9_rows(graded, load(root / ANSWERS))
            k2._write("report.md", "\n".join(rows) + "\n")
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
