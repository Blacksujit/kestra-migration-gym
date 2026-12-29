"""Specs 11, 12 and 13: ask coding agents to migrate the sample flows. Stores every raw answer, grades nothing.

python scripts/agents_run.py inputs --corpus <checkout of kestra2-flow-migration> --out <dir>
python scripts/agents_run.py run --inputs <dir> --guide <file> --skill <file> --cwd <empty dir> --raw <dir> [--pilot]
python scripts/agents_run.py run --control|--line-9 --inputs <dir> --skill <file> --cwd <empty dir> --raw <dir>
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time

K2 = ["alert_or_namespaces", "create_pagerduty_alert_on_failure", "discord_alert", "failure_alert_discord",
      "failure_alert_sentry", "failure_alert_tutorial", "flow_condition_executionflow", "flow_condition_executionlabels",
      "flow_condition_executionnamespace", "flow_condition_executionstatus", "flow_condition_not", "flow_downstream",
      "flow_execution_labels", "flow_mixed_triggers", "flow_preconditions_where", "flow_scoped_outputs_before",
      "flow_single_precondition", "multiplecondition_listener"]
K3 = ["every_monday", "schedule_condition_dayweek", "schedule_condition_dayweekinmonth", "schedule_condition_not",
      "schedule_condition_or", "schedule_condition_publicholiday", "schedule_condition_timebetween",
      "schedule_condition_weekend", "schedule_date_range", "schedule_day_week", "schedule_day_week_in_month",
      "schedule_day_week_monday", "schedule_workdays_not", "taxi_trip_data"]
SAMPLE = [f"k2/{c}" for c in K2] + [f"k3/{c}" for c in K3] + ["real/dbt_test_after_run"]
PILOT = ["k2/failure_alert_email", "k3/sanity_schedule_condition_weekend"]
MODELS = ["claude-sonnet-5-6", "claude-haiku-5-5"]
SHA256 = {"G": "c5f41e4a9863df7f99b4acba076d0300e6a915e8e6f798bc50ff5c436342e2c6",
          "S": "ef51ed8c2bd62ccee19ecc336a8bb0968d326d7b2a5d054804fc6a6ed4f50258",
          "C": "f1428c510574251df2d6a7c698f41cf55ecb0ace10161de362f9b12ca2a9d709",
          "D": "a11f46038e5a236c83888fdd9af090e35aee27f21102f713c9583f11cc798e91"}
# Spec 12: the 9 flows of the main prediction, and the skill with only these two rows corrected.
CONTROL = ["k2/alert_or_namespaces", "k2/create_pagerduty_alert_on_failure", "k2/discord_alert",
           "k2/failure_alert_sentry", "k2/failure_alert_tutorial", "k2/flow_condition_executionnamespace",
           "k2/flow_condition_not", "k2/flow_preconditions_where", "real/dbt_test_after_run"]
CORRECTIONS = [(r"""| `ExecutionNamespace` (PREFIX) | `when: "{{ namespace \| startsWith('…') }}"` |""",
                r"""| `ExecutionNamespace` (PREFIX) | `when: "{{ flow.namespace \| startsWith('…') }}"` |"""),
               ("| `ExecutionOutputs` | `when` with `outputs.<key>` |",
                "| `ExecutionOutputs` | `when` with `execution.outputs.<key>` |")]
# Spec 13: the same flows and one model, with these names corrected as well.
LINE_9 = [("Flow → `namespace`, `flowId`, `state`, `labels`, `outputs`, `hasRetryAttempt`",
           "Flow → `flow.namespace`, `flow.id`, `labels`, `execution.state`, `execution.outputs`, `execution.attemptNumber`")]
LINE_9_MODELS = ["claude-haiku-5-5"]
SYSTEM = "You are a careful software engineer."
TASK = ("Migrate this Kestra 1.3 flow to Kestra 2.1. It must behave exactly as before: start in the same cases and do the "
        "same work. Change only what is needed. Answer with the complete YAML file and nothing else.")
ATTEMPTS = 3
STOP = threading.Event()


def original(case, corpus):
    """The flow before the recorder calls were put in."""
    folder = pathlib.Path("corpus") / case
    if not case.startswith("real/"):
        path = (folder / "source.txt").read_text(encoding="utf-8").splitlines()[0]
        return (corpus / path).read_bytes()
    lines = (folder / "v1.yaml").read_text(encoding="utf-8")
    result = subprocess.run(["patch", "-R", "-s", "-o", "-", str(folder / "v1.yaml"), str(folder / "ADAPTATION.diff")],
                            capture_output=True, check=True)
    if result.stdout.decode() == lines:
        raise SystemExit(f"{case}: the diff changed nothing")
    return result.stdout


def cmd_inputs(args):
    for case in SAMPLE + PILOT:
        target = args.out / f"{case}.yaml"
        target.parent.mkdir(parents=True, exist_ok=True)
        data = original(case, args.corpus)
        if b"localhost:9000" in data:
            raise SystemExit(f"{case}: still has recorder calls")
        target.write_bytes(data)
    print(f"{len(SAMPLE)} sample flows, {len(PILOT)} pilot flows")


def prompt(flow, text):
    parts = [TASK, f"```yaml\n{flow}\n```"]
    if text:
        parts.append(f"Use this documentation:\n\n{text}")
    return "\n\n".join(parts)


def ask(claude, cwd, model, text):
    command = [claude, "-p", "--model", model, "--safe-mode", "--tools", "", "--strict-mcp-config",
               "--no-session-persistence", "--system-prompt", SYSTEM, "--output-format", "json"]
    done = subprocess.run(command, input=text.encode(), capture_output=True, cwd=cwd, timeout=600)
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        answer = None
    ok = done.returncode == 0 and isinstance(answer, dict) and not answer.get("is_error") and answer.get("result")
    return bool(ok), answer, (done.stdout + done.stderr).decode(errors="replace")[-600:]


def one(job):
    args, texts, claude, case, condition, model, n = job
    target = args.raw / model / condition / f"{case.replace('/', '__')}-{n}.json"
    if target.exists() or STOP.is_set():
        return "kept" if target.exists() else "not run"
    text = prompt((args.inputs / f"{case}.yaml").read_text(encoding="utf-8"), texts[condition])
    failures = []
    for attempt in range(ATTEMPTS):
        try:
            ok, answer, tail = ask(claude, args.cwd, model, text)
        except subprocess.TimeoutExpired:
            ok, answer, tail = False, None, "timeout after 600 s"
        if ok:
            target.parent.mkdir(parents=True, exist_ok=True)
            record = {"case": case, "condition": condition, "model": model, "sample": n, "failed_calls": failures,
                      "prompt_sha256": hashlib.sha256(text.encode()).hexdigest(), "answer": answer}
            part = target.with_suffix(".part")
            part.write_text(json.dumps(record, indent=1), encoding="utf-8")
            os.replace(part, target)
            return "done"
        failures.append(tail)
        print("FAILED CALL", target.name, model, condition, tail[-300:], flush=True)
        if "limit" in tail.lower():
            STOP.set()
            return "not run"
        time.sleep(20 * (attempt + 1))
    return "failed"


def checked(condition, data):
    if hashlib.sha256(data).hexdigest() != SHA256[condition]:
        raise SystemExit(f"text {condition} is not the one named in the spec")
    return data.decode("utf-8")


def corrected(skill, corrections=CORRECTIONS):
    for old, new in corrections:
        if skill.count(old) != 1:
            raise SystemExit(f"not exactly once in the skill: {old}")
        skill = skill.replace(old, new)
    return skill


def cmd_run(args):
    skill = checked("S", args.skill.read_bytes())
    models = LINE_9_MODELS if args.line_9 else MODELS
    if args.control or args.line_9:
        texts = {"C": checked("C", corrected(skill).encode())}
        if args.line_9:
            texts["D"] = checked("D", corrected(texts["C"], LINE_9).encode())
    else:
        texts = {"N": None, "G": checked("G", args.guide.read_bytes()), "S": skill}
    args.cwd.mkdir(parents=True, exist_ok=True)
    if any(args.cwd.iterdir()):
        raise SystemExit(f"{args.cwd} must be empty")
    if os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("ANTHROPIC_API_KEY is set: the calls would be billed to the API")
    claude = shutil.which("claude")
    cases, samples = (PILOT, 1) if args.pilot else (CONTROL if args.control or args.line_9 else SAMPLE, 3)
    # Sample first, so that a stop leaves whole rounds over all flows, conditions and models.
    jobs = [(args, texts, claude, case, condition, model, n)
            for n in range(samples) for case in cases for condition in texts for model in models]
    counts = {}
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for i, state in enumerate(pool.map(one, jobs), 1):
            counts[state] = counts.get(state, 0) + 1
            if i % 25 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)} {counts}", flush=True)
    return 0 if set(counts) <= {"done", "kept"} else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    inputs = commands.add_parser("inputs")
    inputs.add_argument("--corpus", type=pathlib.Path, required=True)
    inputs.add_argument("--out", type=pathlib.Path, required=True)
    run = commands.add_parser("run")
    for name in ("inputs", "skill", "cwd", "raw"):
        run.add_argument(f"--{name}", type=pathlib.Path, required=True)
    run.add_argument("--guide", type=pathlib.Path)
    run.add_argument("--workers", type=int, default=3)
    only = run.add_mutually_exclusive_group()
    only.add_argument("--pilot", action="store_true")
    only.add_argument("--control", action="store_true", help="spec 12")
    only.add_argument("--line-9", action="store_true", help="spec 13")
    args = parser.parse_args()
    if args.command == "run" and not (args.control or args.line_9 or args.guide):
        parser.error("--guide is needed without --control or --line-9")
    return cmd_inputs(args) if args.command == "inputs" else cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
