"""Select real Kestra blueprints that use a construct changed in 2.x, and write cases/SAMPLE.md.

Spec: docs/specs/03-real-cases.md. Nothing is picked by hand: the construct list below is data,
every entry cites the file and section of a source that names it, and the rest is mechanical.
Where a rule cannot decide, the flow is marked needs-review instead of being guessed.

Usage (needs the gh CLI, logged in): python scripts/sample_blueprints.py
"""
import base64
import json
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
BLUEPRINTS = "kestra-io/blueprints"
SOURCE_COMMIT = "f4973437f402c055ce87f81e7d202a14c54b9370"  # last commit before blueprints#265 / #277
UPSTREAM_COMMIT = "da4f83501129db3f6e7328c81b95e47b14b4ac24"  # after #265 and #277
SKILLS_COMMIT = "1366d3cda23092cd28c8b2cd7370eba148e65912"
GUIDE_URL = "https://kestra.io/docs/migration-guide/v2.0.0/"
GUIDE_READ = "2026-12-21"
SEED = 20261221
LIMIT = 15

_REF = "agent-skills `skills/upgrading-instances/references/"
FOREACH = _REF + "foreach-to-loop.md`"
REMOVED = _REF + "removed-constructs.md`"
DEFAULTS = _REF + "plugin-defaults.md`"
TRIGGERS = _REF + "trigger-conditions.md`"
INDEX = "migration guide index"

# (name, regex over the flow YAML, source, section, certain)
# certain=False: the regex is a text match that cannot tell whether the construct is really used
# in the changed way (for example `read(` on a non-ION output). A flow matched only by uncertain
# constructs is marked needs-review.
CONSTRUCTS = [
    ("ForEach", r"flow\.ForEach(?!Item)\b", FOREACH, "Pattern mapping", True),
    ("ForEachItem", r"flow\.ForEachItem\b", FOREACH, "ForEachItem", True),
    ("EachSequential", r"flow\.EachSequential\b", FOREACH, "Pattern mapping", True),
    ("EachParallel", r"flow\.EachParallel\b", FOREACH, "Pattern mapping", True),
    ("taskrun.value", r"\btaskrun\.value\b", FOREACH, "Expression mapping", True),
    ("taskrun.iteration", r"\btaskrun\.iteration\b", FOREACH, "Expression mapping", True),
    ("parents[n]", r"\bparents\[", FOREACH, "Expression mapping", True),
    ("subflowOutputs", r"\bsubflowOutputs\b", FOREACH, "Pattern mapping", True),
    ("ForEach > AllowFailure", r"(?s)flow\.(?:ForEach|EachSequential|EachParallel)\b.*flow\.AllowFailure\b",
     FOREACH, "Pattern mapping", True),
    ("execution.Count", r"core\.execution\.Count\b", REMOVED, "Removed types", True),
    ("execution.Resume", r"core\.execution\.Resume\b", REMOVED, "Removed types", True),
    ("trigger.Toggle", r"core\.trigger\.Toggle\b", REMOVED, "Removed types", True),
    ("log.Fetch", r"core\.log\.Fetch\b", REMOVED, "Removed types", True),
    ("listeners", r"(?m)^listeners:", REMOVED, "Removed types", True),
    ("git.Push", r"plugin\.git\.Push\b", REMOVED, "Removed types", True),
    ("nashorn Eval/FileTransform", r"scripts\.nashorn\.(?:Eval|FileTransform)\b", REMOVED, "Removed types", True),
    ("jython", r"scripts\.jython\.", REMOVED, "Removed types", True),
    ("runner property", r"(?m)^\s+runner:", REMOVED, "Removed types", True),
    ("windowAdvance", r"\bwindowAdvance\b", REMOVED, "Removed types", True),
    ("json()", r"\bjson\(", REMOVED, "Mechanical fixes", True),
    ("json filter", r"\|\s*json\b", INDEX, "Flows: json() function and | json filter", True),
    ("read(version=)", r"\bread\([^)]*\bversion\s*=", REMOVED, "Mechanical fixes", True),
    ("checks condition", r"(?sm)^checks:.*?^\s+-?\s*condition:", REMOVED, "Mechanical fixes", True),
    ("ION read()", r"\bread\(", REMOVED, "Mechanical fixes (ION binary read())", False),
    ("fs.local.Delete", r"plugin\.fs\.local\.Delete\b", REMOVED, "Mechanical fixes", True),
    ("pluginDefaults", r"(?m)^\s*pluginDefaults:", DEFAULTS, "whole file", True),
    ("trigger conditions", r"(?sm)^triggers:.*?^\s+conditions:", TRIGGERS, "1. conditions on any trigger", True),
    ("preconditions", r"(?m)^\s+preconditions:", TRIGGERS, "2. Flow trigger preconditions", True),
    ("multipleConditions", r"\bmultipleConditions\b", TRIGGERS, "2. Flow trigger multipleConditions", True),
    ("onChildFailure", r"\bonChildFailure\b", INDEX, "Flows: Parallel and Dag onChildFailure", True),
    ("CANCELED state", r"\bCANCELED\b", INDEX, "Flows: CANCELED state name", True),
    ("http sslOptions", r"\bsslOptions\b", INDEX, "HTTP task and trigger properties", True),
    ("http basicAuthUser/Password", r"\bbasicAuth(?:User|Password)\b", INDEX, "HTTP task and trigger properties", True),
    ("http connectTimeout", r"\bconnectTimeout\b", INDEX, "HTTP task and trigger properties", False),
    ("http readTimeout", r"\breadTimeout\b", INDEX, "HTTP task and trigger properties", False),
    ("http proxy options", r"\bproxy(?:Type|Address|Port|Username|Password)\b", INDEX,
     "HTTP task and trigger properties", True),
    ("http logLevel", r"\blogLevel\b", INDEX, "HTTP task and trigger properties", False),
    ("http allowFailed", r"\ballowFailed\b", INDEX, "HTTP task and trigger properties", False),
    ("http removed options", r"\b(?:readIdleTimeout|connectionPoolIdleTimeout|maxContentLength)\b", INDEX,
     "HTTP task and trigger properties", False),
    ("git Sync/PushDashboards", r"plugin\.git\.(?:SyncDashboards|PushDashboards)\b", INDEX,
     "Governance and plugins", True),
    ("ee.git.Clone", r"plugin\.ee\.git\.Clone\b", INDEX, "Governance and plugins", True),
]
_COMPILED = [(n, re.compile(rx), src, sec, ok) for n, rx, src, sec, ok in CONSTRUCTS]

def strip_docs(text):
    """Drop comment lines and `description:` values (inline or block scalar).

    Blueprint descriptions are prose that mention constructs and secrets without using them.
    """
    out, skip_above = [], None
    for line in text.splitlines():
        indent = len(line) - len(line.lstrip())
        if skip_above is not None:
            if not line.strip() or indent > skip_above:
                continue
            skip_above = None
        if line.lstrip().startswith("#"):
            continue
        if re.match(r"\s*(?:- )?description:", line):
            skip_above = indent
            continue
        out.append(line)
    return "\n".join(out) + "\n"


def constructs(text):
    """Return [(name, certain)] for every construct whose regex matches, in list order."""
    text = strip_docs(text)
    return [(n, ok) for n, rx, _, _, ok in _COMPILED if rx.search(text)]


CORE_PREFIX = "io.kestra.plugin.core."
# Notification tasks end in one outbound webhook call, which the adaptation replaces with a
# GET to the recorder, so neither the plugin nor its webhook secret is needed to run the flow.
STAND_IN_PREFIXES = ("io.kestra.plugin.notifications.", "io.kestra.plugin.slack.", "io.kestra.plugin.discord.")


def non_core_types(text):
    """Plugin types outside io.kestra.plugin.core, sorted. Task types are text-matched."""
    text = strip_docs(text)
    found = set(re.findall(r"^\s*(?:-\s*)?type:\s*[\"']?(io\.kestra\.[\w.]+)", text, re.M))
    return sorted(t for t in found if not t.startswith(CORE_PREFIX))


def secret_types(text):
    """Plugin types of the blocks that call secret(), sorted ('?' when the block has no type).

    A block runs from one `- id:` / `- type:` / top-level key line to the next. A secret that
    sits after a nested task of the same parent is attributed to that nested task, which is
    a known limit of reading YAML as text.
    """
    blocks, current = [], []
    for line in strip_docs(text).splitlines():
        if re.match(r"^\s*- (?:id|type):|^\S", line):
            blocks.append(current)
            current = []
        current.append(line)
    blocks.append(current)
    types = set()
    for block in blocks:
        body = "\n".join(block)
        if "secret(" in body:
            m = re.search(r"^\s*(?:-\s*)?type:\s*[\"']?(io\.kestra\.[\w.]+)", body, re.M)
            types.add(m.group(1) if m else "?")
    return sorted(types)


def classify(text):
    """Return (outcome, reason) for a flow that uses at least one construct.

    outcome is selected, excluded or needs-review. Exclusions follow the spec's rule 4 only.
    """
    if not (re.search(r"^id:", text, re.M) and re.search(r"^tasks:", text, re.M)):
        return "excluded", "not a runnable flow: no top-level id or tasks"
    needy = [t for t in secret_types(text) if not t.startswith(STAND_IN_PREFIXES)]
    if needy:
        return "excluded", "needs a secret with no recorder stand-in: " + ", ".join(needy)
    found = constructs(text)
    if not any(ok for _, ok in found):
        return "needs-review", "only uncertain constructs matched: " + ", ".join(n for n, _ in found)
    types = [t for t in non_core_types(text) if not t.startswith(STAND_IN_PREFIXES)]
    if types:
        return "needs-review", "plugins outside core, check the test images and the recorder stand-in: " + ", ".join(types)
    if re.search(r"(?m)^triggers:", text):
        return "needs-review", "has triggers: probe starts executions by hand, triggers never fire there"
    return "selected", "uses a changed construct; core plugins and webhook notifications only"


# Judged by hand after reading each sampled flow, because the adaptation rules (spec 03,
# "Building a case") allow no other change. Keyed by path at SOURCE_COMMIT.
ADAPTATION_EXCLUSIONS = {
    "flows/parallel-subflows.yaml":
        "cannot adapt: runs Subflow tasks for flow1, flow2 and flow3, which do not exist in the gym; "
        "creating them is not an allowed adaptation, and the recorder sees no effect",
    "flows/patch-orchestration-uat-prod.yaml":
        "cannot adapt: runs two Subflow tasks for ssh-patch-vm-approval-rollback, which is not in the gym, "
        "and its logic depends on that child's outputs",
    "flows/purge-disk-space-interactively.yaml":
        "cannot adapt: PurgeLogs and PurgeExecutions act on the server's own data, make no external call "
        "to replace with a recorder request (gate 2 needs one recorded effect), and would delete the gym's "
        "own run records",
}


def seeded_sample(paths, limit=LIMIT, seed=SEED):
    paths = sorted(paths)
    if len(paths) <= limit:
        return paths
    return sorted(random.Random(seed).sample(paths, limit))


def upstream_status(path, old_sha, new_tree):
    new_sha = new_tree.get(path)
    if new_sha is None:
        return "missing"
    return "unchanged" if new_sha == old_sha else "changed"


# ---- GitHub access, cached under .cache/ ----

def gh(endpoint):
    out = subprocess.run(["gh", "api", endpoint], capture_output=True, text=True, encoding="utf-8")
    if out.returncode:
        raise SystemExit(f"gh api {endpoint} failed: {out.stderr.strip()}")
    return json.loads(out.stdout)


def tree(commit):
    cached = CACHE / f"tree-{commit}.json"
    if not cached.exists():
        CACHE.mkdir(exist_ok=True)
        data = gh(f"repos/{BLUEPRINTS}/git/trees/{commit}?recursive=1")
        if data.get("truncated"):
            raise SystemExit(f"tree for {commit} is truncated; cannot scan it all")
        cached.write_text(json.dumps(data), encoding="utf-8", newline="\n")
    items = json.loads(cached.read_text(encoding="utf-8"))["tree"]
    return {i["path"]: i["sha"] for i in items if i["type"] == "blob"}


def blob(sha):
    cached = CACHE / "blobs" / sha
    if not cached.exists():
        cached.parent.mkdir(parents=True, exist_ok=True)
        data = gh(f"repos/{BLUEPRINTS}/git/blobs/{sha}")
        cached.write_bytes(base64.b64decode(data["content"]))
    return cached.read_bytes().decode("utf-8")


# ---- report ----

def render(commits, rows, counts):
    lines = [
        "# Sample of real blueprints (spec 03, phase A)",
        "",
        "Written by `scripts/sample_blueprints.py`. Do not edit by hand.",
        "",
        f"- Blueprints commit: `{commits[0]}`",
        f"- Upstream (after #265 and #277) commit: `{commits[1]}`",
        f"- Agent-skills commit for the construct list: `{SKILLS_COMMIT}`",
        f"- Migration guide index read: {GUIDE_URL} on {GUIDE_READ}",
        f"- Sample: `random.Random({SEED}).sample` of {LIMIT} over sorted selected paths, when more are selected",
        "",
        "## Construct list",
        "",
        "| construct | source | section | certain |",
        "|---|---|---|---|",
    ]
    for n, _, src, sec, ok in CONSTRUCTS:
        lines.append(f"| `{n}` | {src} | {sec} | {'yes' if ok else 'no'} |")
    lines += ["", "## Totals", "", "| stage | flows |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in counts]
    lines += ["", "## Flows that use at least one construct", "",
              "| path | constructs | outcome | reason | upstream | sampled |", "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| `{path}` | {cons} | {outcome} | {reason} | {upstream} | {sampled} |".format(**r))
    return "\n".join(lines) + "\n"


def build():
    old, new = tree(SOURCE_COMMIT), tree(UPSTREAM_COMMIT)
    flows = sorted(p for p in old if p.startswith("flows/") and p.endswith((".yaml", ".yml")))
    rows, tally = [], {"selected": 0, "excluded": 0, "needs-review": 0}
    reasons = {}
    for path in flows:
        text = blob(old[path])
        found = constructs(text)
        if not found:
            continue
        outcome, reason = classify(text)
        tally[outcome] += 1
        if outcome != "selected":
            key = f"{outcome}: {reason.split(':')[0]}"
            reasons[key] = reasons.get(key, 0) + 1
        rows.append({"path": path, "cons": ", ".join(f"`{n}`" for n, _ in found), "outcome": outcome,
                     "reason": reason.replace("|", "/"), "upstream": upstream_status(path, old[path], new),
                     "sampled": "no"})
    selected = [r["path"] for r in rows if r["outcome"] == "selected"]
    picked = set(seeded_sample(selected))
    adapted_out = 0
    for r in rows:
        if r["outcome"] == "selected":
            r["sampled"] = "yes" if r["path"] in picked else "not run"
            if r["path"] in picked and r["path"] in ADAPTATION_EXCLUSIONS:
                r["outcome"], r["reason"] = "excluded-at-adaptation", ADAPTATION_EXCLUSIONS[r["path"]]
                adapted_out += 1
        else:
            r["sampled"] = "-"
    counts = [("scanned (yaml files under flows/)", len(flows)),
              ("use at least one construct", len(rows)),
              *[(f"excluded or held: {k}", v) for k, v in sorted(reasons.items())],
              ("excluded (rule 4)", tally["excluded"]),
              ("needs-review (not sampled)", tally["needs-review"]),
              ("selected", tally["selected"]),
              ("sampled", len(picked)),
              ("excluded at adaptation (hand judgement, see reason)", adapted_out),
              ("cases drafted", len(picked) - adapted_out)]
    return render((SOURCE_COMMIT, UPSTREAM_COMMIT), rows, counts)


def main():
    out = ROOT / "cases" / "SAMPLE.md"
    out.write_text(build(), encoding="utf-8", newline="\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    sys.exit(main())
