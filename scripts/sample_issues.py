"""Select migration issues that show a flow, and write cases/SAMPLE_ISSUES.md.

Spec: docs/specs/03-real-cases.md, Amendment 1. The pool and the mechanical filter are fixed
before any issue is read; the class and reason of each issue that passes are written by hand in
CLASSIFICATION below. Raw API responses are cached, so the table is regenerated from the cache
byte for byte. An issue that passes the filter and is not in CLASSIFICATION is needs-review.

Usage (needs the gh CLI, logged in): python scripts/sample_issues.py
"""
import importlib.util
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "issues"
REPOS = ["kestra-io/kestra", "kestra-io/agent-skills"]
TERMS = ["migration", "upgrade", "migrate"]
CREATED = "2026-09-07"  # the v2.0.0 release
PAGE = 100  # the search API returns at most 100 per page

# Reuse the gh helper from the blueprint sampler instead of a second copy.
_spec = importlib.util.spec_from_file_location("sample_blueprints", ROOT / "scripts" / "sample_blueprints.py")
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)

CLASSES = ["in scope", "out of scope", "already a case", "needs-review"]

# Filled by hand after reading each whole thread. key -> (class, one-line reason, no '|').
# Rule 3: in scope if (a) a flow behaved differently, failed or needed a change from 1.x to 2.x
# and (b) the flow can be rebuilt from the issue text without inventing tasks.
CLASSIFICATION = {
    "agent-skills#68": ("already a case", "cases/sequential_order: ForEach renamed to Loop without concurrencyLimit: 1"),
    "agent-skills#80": ("already a case", "cases/nested_parents: the parents[n] mapping in the agent skill"),
    "kestra#19225": ("needs-review", "1.x flow shown (trigger conditions dropped on a stored flow), but the effect needs an in-place database upgrade and a firing trigger; no 2.x YAML exists to be the bad variant"),
    "kestra#19502": ("out of scope", "2.x Schedule flow shown, the 1.x DateTimeBetween flow is not; trigger flow, and the failure is the scheduler evaluating when:"),
    "kestra#19673": ("out of scope", "server behaviour of the Disable toggle, the same on 1.3 and 2.0; not a flow that changed between versions"),
    "kestra#19700": ("needs-review", "flow shown, Fetch ignores level on 2.0 and not on 1.3 (regression, fixed in plugin-kestra 2.4.0); the YAML is the same on both and the effect is a log read, not a recorder call"),
    "kestra#19873": ("out of scope", "regression of a 2.x Flow trigger with dependsOn; the 1.x flow (preconditions) is only described, not shown, and triggers never fire in the probe"),
    "kestra#20504": ("needs-review", "same flow on 1.3 and 2.0, wait=true response lost flow outputs (maintainer: regression, fixed); the difference is in an API response, not in a recorder effect"),
    "kestra#20946": ("out of scope", "feature request for WebSocket tasks, no 1.x to 2.x change"),
    "kestra#21109": ("needs-review", "flow shown, 1.3.35 ends FAILED and runs errors, 2.0.6 hangs RUNNING (maintainer: regression); the YAML is the same on both, it uses Log and Fail only so it records no effect, and a hang never reaches a terminal state"),
    "kestra#21131": ("out of scope", "three bugs found by reading code, no 1.x to 2.x flow comparison; split into #21343, #21344, #21345"),
    "kestra#21426": ("out of scope", "error-message wording for unknown properties and types, no flow behaviour difference"),
    "kestra#21512": ("out of scope", "docs bug: the Parallel example uses CANCELLED; no 1.x flow is shown, the example records no effect, the guide page already covers it"),
    "kestra#21712": ("out of scope", "executions in flight across a server upgrade need a 1.3 server and its database, not a flow YAML change"),
    "kestra#21785": ("out of scope", "regression between 1.3.34 and 1.3.44, not 1.x to 2.x; MailSend needs SMTP and secrets"),
    "kestra#22510": ("out of scope", "Kafka polling trigger locked after a gRPC GOAWAY on 2.0.9; no 1.x comparison, needs Kafka"),
    "kestra#22954": ("out of scope", "reported on 1.3.33 (plugin-kestra 1.11.4 bug fixed in 2.1.0), not a 2.x break; needs the Kestra API and secrets"),
    "kestra#23154": ("out of scope", "wrong sibling id in a log line on develop; 2.0.x does not write that line, no 1.x flow change"),
    "kestra#23944": ("out of scope", "UI export of a draft flow, no 1.x to 2.x flow change"),
}


# ---- the mechanical filter ----

_FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})")
_TASKS = re.compile(r"^tasks:(\s|$)")


def _blocks(text):
    """Yield the lines of every fenced block and every indented block, dedented."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if m:
            indent, fence = len(m.group(1)), m.group(2)
            block, i = [], i + 1
            while i < len(lines):
                close = _FENCE.match(lines[i])
                if close and close.group(2)[0] == fence[0] and len(close.group(2)) >= len(fence):
                    break
                block.append(lines[i][indent:] if lines[i][:indent].strip() == "" else lines[i])
                i += 1
            yield block
        elif lines[i].startswith(("    ", "\t")):
            block = []
            while i < len(lines) and (lines[i].startswith(("    ", "\t")) or not lines[i].strip()):
                block.append(lines[i][4:] if lines[i].startswith("    ") else lines[i][1:])
                i += 1
            yield block
            continue
        i += 1


def has_tasks_block(text):
    """True if a fenced or indented block has a top-level `tasks:` key."""
    if not text:
        return False
    return any(_TASKS.match(line) for block in _blocks(text) for line in block)


def passes_filter(issue, comments):
    return has_tasks_block(issue.get("body")) or any(has_tasks_block(c.get("body")) for c in comments)


def where_found(issue, comments):
    spots = []
    if has_tasks_block(issue.get("body")):
        spots.append("body")
    spots += [f"comment {i}" for i, c in enumerate(comments, 1) if has_tasks_block(c.get("body"))]
    return ", ".join(spots)


# ---- pool ----

def union(pages):
    """Union of issues by URL, in first-seen order. Pull requests are not issues."""
    seen, out = set(), []
    for page in pages:
        for item in page:
            if "pull_request" in item or item["html_url"] in seen:
                continue
            seen.add(item["html_url"])
            out.append(item)
    return out


def case_key(issue):
    return f"{issue['html_url'].split('/')[4]}#{issue['number']}"


def _short(repo):
    return repo.split("/")[1].replace("kestra-io", "kestra")


# ---- GitHub access, cached under .cache/issues/ ----

def _cached(path, endpoint):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(sb.gh(endpoint)), encoding="utf-8", newline="\n")
    return json.loads(path.read_text(encoding="utf-8"))


def search_all(repo, term, cache=CACHE):
    """Every page of one search. Returns (items, total_count reported by the API)."""
    q = quote(f"repo:{repo} is:issue {term} created:>={CREATED}", safe="")
    items, total, page = [], 0, 1
    while True:
        name = f"search-{repo.replace('/', '_')}-{term}-p{page}.json"
        data = _cached(cache / name, f"search/issues?q={q}&per_page={PAGE}&page={page}")
        total = data["total_count"]
        items += data["items"]
        if len(data["items"]) < PAGE or len(items) >= total:
            return items, total
        page += 1


def comments_for(issue, cache=CACHE):
    repo = "/".join(issue["html_url"].split("/")[3:5])
    out, page = [], 1
    while True:
        name = f"comments-{_short(repo)}_{issue['number']}-p{page}.json"
        data = _cached(cache / name, f"repos/{repo}/issues/{issue['number']}/comments?per_page={PAGE}&page={page}")
        out += data
        if len(data) < PAGE:
            return out
        page += 1


def fetch(cache=CACHE):
    """Run every search and every comment fetch; the cache then holds all of build()'s input."""
    meta = cache / "meta.json"
    if not meta.exists():
        cache.mkdir(parents=True, exist_ok=True)
        meta.write_text(json.dumps({"mined": date.today().isoformat()}), encoding="utf-8", newline="\n")
    for repo in REPOS:
        for term in TERMS:
            for issue in search_all(repo, term, cache)[0]:
                comments_for(issue, cache)


# ---- report ----

def _read_cache(cache):
    """Rebuild every stage from the cache files alone (no network)."""
    stages, pages = {}, []
    for repo in REPOS:
        for term in TERMS:
            items = []
            page = 1
            while (cache / f"search-{repo.replace('/', '_')}-{term}-p{page}.json").exists():
                items += json.loads((cache / f"search-{repo.replace('/', '_')}-{term}-p{page}.json")
                                    .read_text(encoding="utf-8"))["items"]
                page += 1
            stages[(repo, term)] = len(union([items]))
            pages.append(items)
    return stages, union(pages)


def _comments_from_cache(issue, cache):
    repo = "/".join(issue["html_url"].split("/")[3:5])
    out, page = [], 1
    while (cache / f"comments-{_short(repo)}_{issue['number']}-p{page}.json").exists():
        out += json.loads((cache / f"comments-{_short(repo)}_{issue['number']}-p{page}.json").read_text(encoding="utf-8"))
        page += 1
    return out


def _cell(text):
    return " ".join(str(text).split()).replace("|", "/")


def build(cache=CACHE):
    mined = json.loads((cache / "meta.json").read_text(encoding="utf-8"))["mined"]
    per_search, pool = _read_cache(cache)
    passed = []
    for issue in pool:
        comments = _comments_from_cache(issue, cache)
        if passes_filter(issue, comments):
            passed.append((issue, where_found(issue, comments), len(comments)))
    n_comments = sum(len(_comments_from_cache(i, cache)) for i in pool)
    rows, tally = [], {c: 0 for c in CLASSES}
    for issue, spot, n in sorted(passed, key=lambda t: (case_key(t[0]).split("#")[0], t[0]["number"])):
        key = case_key(issue)
        cls, reason = CLASSIFICATION.get(key, ("needs-review", "not classified yet"))
        tally[cls] += 1
        rows.append(f"| [{key}]({issue['html_url']}) | {_cell(issue['title'])} | {spot} | {n} | {cls} | {_cell(reason)} |")
    lines = [
        "# Sample of migration issues (spec 03, amendment 1)",
        "",
        "Written by `scripts/sample_issues.py` from the cached API responses. The class and reason columns",
        "come from the hand-written `CLASSIFICATION` in that script. Do not edit by hand.",
        "",
        f"- Mined: {mined}",
        f"- Repos: {', '.join(f'`{r}`' for r in REPOS)}",
        f"- Searches: `is:issue <term> created:>={CREATED}` for each term in {', '.join(f'`{t}`' for t in TERMS)}",
        "- Filter: a fenced or indented block with a top-level `tasks:` key in the body or any comment",
        "- Class: rule 3 of amendment 1. In scope if (a) a flow behaved differently, failed or needed a change",
        "  from 1.x to 2.x, and (b) it can be rebuilt from the issue text without inventing tasks.",
        "",
        "## Totals",
        "",
        "| stage | count |",
        "|---|---|",
    ]
    lines += [f"| search `{t}` in `{r}` | {per_search[(r, t)]} |" for r in REPOS for t in TERMS]
    lines += [f"| issues in the pool (union by URL) | {len(pool)} |",
              f"| comments fetched | {n_comments} |",
              f"| pass the mechanical filter | {len(passed)} |"]
    passed_keys = {case_key(i) for i, _, _ in passed}
    behind = sorted(case_key(i) for i in pool
                    if case_key(i) not in passed_keys and CLASSIFICATION.get(case_key(i), ("",))[0] == "already a case")
    lines.append(f"| in the pool, already behind a case, not passing the filter | {len(behind)} ({', '.join(behind)}) |")
    lines += [f"| class: {c} | {tally[c]} |" for c in CLASSES]
    lines += ["", "## Issues that passed the filter", "",
              "| issue | title | yaml in | comments | class | reason |", "|---|---|---|---|---|---|"]
    lines += rows
    return "\n".join(lines) + "\n"


def main():
    fetch()
    out = ROOT / "cases" / "SAMPLE_ISSUES.md"
    out.write_text(build(), encoding="utf-8", newline="\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    sys.exit(main())
