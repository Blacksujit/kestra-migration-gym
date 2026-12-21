"""C11(a): send the kestra-migrate corpus output to POST /flows/validate and count what is rejected.

classify() and count_a() are pure. The CLI has three commands: `pool` (CI, builds pool.json from the
tool's runs), `validate` (one server version) and `count` (both versions).
"""
import argparse
import contextlib
import hashlib
import json
import pathlib
import re
import sys

from kmgym import probe

PLUGINS_BASE = "http://localhost:8080/api/v1"
INVALID_TYPE = re.compile(r"Invalid type: ([\w.$-]+)")
CORE_PREFIXES = ("io.kestra.plugin.core.", "io.kestra.core.")
# The red "  ✗ " line of `kestra-migrate --check` is the only place the tool shows V2Incompatible;
# the default mode prints every warning with the same yellow prefix.
V2_INCOMPATIBLE_LINE = re.compile(r"^\x1b\[31m {2}✗ ", re.M)
CLASSES = ("accepted", "rejected", "excluded_plugin_missing", "excluded_broken_input", "error")


def group_of(type_id):
    """io.kestra.plugin.slack.X -> io.kestra.plugin.slack. Other roots keep their first three segments."""
    parts = type_id.split(".")
    return ".".join(parts[:4] if type_id.startswith("io.kestra.plugin.") else parts[:3])


def is_core(type_id):
    return type_id.startswith(CORE_PREFIXES)


def has_v2_incompatible(check_log):
    return bool(V2_INCOMPATIBLE_LINE.search(check_log or ""))


def installed_types(plugins):
    """Every task, trigger, etc. class (and alias) of a /plugins reply."""
    found = set()
    for plugin in plugins:
        for value in plugin.values():
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict) and item.get("cls"):
                        found.add(item["cls"])
                        found.update(item.get("aliases") or [])
    return sorted(found)


def _documents(side):
    """The list of per-document results of one validate reply, or None if it is not a usable reply."""
    if side.get("error") or not isinstance(side.get("status"), int) or not 200 <= side["status"] < 300:
        return None
    response = side.get("response")
    if not isinstance(response, list) or not response or not all(isinstance(d, dict) for d in response):
        return None
    return response


def _error_lines(document):
    """The error texts of one document: 2.1.1 `errors[].detail`, else the 1.3.52 `constraints` string."""
    errors = [e.get("detail") or "" for e in document.get("errors") or [] if isinstance(e, dict)]
    if errors:
        return errors
    return [line for line in (document.get("constraints") or "").splitlines() if line.strip()]


def _rejected(documents):
    return any(_error_lines(d) for d in documents)


def invalid_types(side):
    documents = _documents(side) or []
    found = []
    for document in documents:
        for line in _error_lines(document):
            found.extend(INVALID_TYPE.findall(line))
    return list(dict.fromkeys(found))


def _only_invalid_type_errors(documents):
    lines = [line for d in documents for line in _error_lines(d)]
    return bool(lines) and all(INVALID_TYPE.search(line) for line in lines)


def classify(record, installed):
    """record: {"v1": side, "v2": side}, a side being {"status", "response", "error"}.
    installed: the 2.1.1 server's type list."""
    v1, v2 = _documents(record["v1"]), _documents(record["v2"])
    if v1 is None or v2 is None:
        return "error"
    if _rejected(v1):
        return "excluded_broken_input"
    if not _rejected(v2):
        return "accepted"
    types = invalid_types(record["v2"])
    installed_groups = {group_of(t) for t in installed}
    if (types and _only_invalid_type_errors(v2)
            and all(not is_core(t) and group_of(t) not in installed_groups for t in types)):
        return "excluded_plugin_missing"
    return "rejected"


def _install_notice(record):
    return any("will be installed automatically" in info
               for d in _documents(record["v2"]) or [] for info in d.get("infos") or [])


def _short(record, limit=300):
    lines = [line for d in _documents(record["v2"]) or [] for line in _error_lines(d)]
    return " | ".join(lines)[:limit]


def count_a(records, installed):
    counts = {"n": len(records), **{name: 0 for name in CLASSES},
              "rejected_warned": 0, "rejected_silent": 0, "accepted_with_install_notice": 0}
    details = []
    for record in records:
        kind = classify(record, installed)
        counts[kind] += 1
        if kind == "accepted" and _install_notice(record):
            counts["accepted_with_install_notice"] += 1
        if kind == "rejected":
            counts["rejected_warned" if record.get("warned") else "rejected_silent"] += 1
        if kind in ("rejected", "excluded_plugin_missing", "excluded_broken_input", "error"):
            details.append({"path": record["path"], "class": kind, "warned": bool(record.get("warned")),
                            "error": _short(record if kind != "excluded_broken_input" else
                                            {"v2": record["v1"]})})
    return {**counts, "details": details}


def missing_groups(records, side, installed):
    """Plugin groups named by invalid types of one version's replies that have no installed type."""
    installed_groups = {group_of(t) for t in installed}
    return sorted({group_of(t) for r in records for t in invalid_types(r[side])
                   if not is_core(t) and group_of(t) not in installed_groups})


def join(pool, v1, v2):
    """One record per pool flow. A pool flow missing from either run is an error, not a skipped flow."""
    records = []
    for row in pool:
        if not row["rewritten"]:
            continue
        path = row["path"]
        for name, run in (("c11a-v1", v1), ("c11a-v2", v2)):
            if path not in run["flows"]:
                raise SystemExit(f"{name} has no record for pool flow {path}")
        records.append({"path": path, "v1": v1["flows"][path], "v2": v2["flows"][path],
                        "warned": has_v2_incompatible(row.get("check_log"))})
    return records


def table(counts):
    rows = [("pool (n)", counts["n"])] + [(name, counts[name]) for name in CLASSES] + [
        ("rejected, warned", counts["rejected_warned"]), ("rejected, silent", counts["rejected_silent"]),
        ("accepted with auto-install notice", counts["accepted_with_install_notice"])]
    return "\n".join(["| class | flows |", "|---|---|"] + [f"| {k} | {v} |" for k, v in rows])


def _read(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def cmd_count(args):
    v1, v2, pool = _read(args.v1), _read(args.v2), _read(args.pool)
    records = join(pool, v1, v2)
    counts = count_a(records, v2["installed_types"])
    result = {"counts": counts,
              "missing_groups_v1": missing_groups(records, "v1", v1["installed_types"]),
              "missing_groups_v2": missing_groups(records, "v2", v2["installed_types"]),
              "pool_rows": len(pool), "pool_not_matching_committed": [r["path"] for r in pool
                                                                    if not r["matches_committed_output"]]}
    pathlib.Path(args.out).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(table(counts))
    print()
    for d in counts["details"]:
        print(f"- {d['class']}: {d['path']} (warned: {d['warned']}): {d['error']}")
    print(f"\nmissing plugin groups, 1.3.52: {result['missing_groups_v1']}")
    print(f"missing plugin groups, 2.1.1: {result['missing_groups_v2']}")


@contextlib.contextmanager
def _base(url):
    old, probe.BASE = probe.BASE, url
    try:
        yield
    finally:
        probe.BASE = old


def fetch_installed_types():
    """GET /api/v1/plugins: a list on 1.3.52, a paged {"results", "total"} on 2.1.1. Any failure stops the run."""
    plugins, page = [], 1
    with _base(PLUGINS_BASE):
        while True:
            status, body = probe.call("GET", f"/plugins?page={page}&size=1000")
            if status != 200:
                raise SystemExit(f"cannot read the installed plugin list: HTTP {status}: {str(body)[:300]}")
            if isinstance(body, list):
                plugins = body
                break
            if not isinstance(body, dict) or not isinstance(body.get("results"), list):
                raise SystemExit(f"cannot read the installed plugin list: unexpected reply {str(body)[:300]}")
            plugins += body["results"]
            if not body["results"] or len(plugins) >= body.get("total", 0):
                break
            page += 1
    types = installed_types(plugins)
    if not types:
        raise SystemExit("the server's plugin list holds no types; refusing to continue")
    return types


def validate_file(path):
    try:
        status, body = probe.call("POST", "/flows/validate", path.read_bytes(), "application/x-yaml")
    except OSError as error:
        return {"status": None, "response": None, "error": repr(error)}
    return {"status": status, "response": body, "error": None}


def cmd_validate(args):
    pool_file = pathlib.Path(args.pool)
    pool = _read(pool_file)
    folder = pool_file.parent / ("inputs" if args.major == "v1" else "outputs")
    probe.wait_ready()
    installed = fetch_installed_types()
    flows = {}
    for row in pool:
        if row["rewritten"]:
            flows[row["path"]] = validate_file(folder / row["path"])
    pathlib.Path(args.out).write_text(json.dumps({"major": args.major, "installed_types": installed,
                                                  "flows": flows}, indent=2), encoding="utf-8")
    print(f"{args.major}: {len(flows)} flows validated, {len(installed)} installed types")


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def cmd_pool(args):
    """Build pool.json from the per-file runs written by the corpus-migrate job.
    work/<n>/{path,stderr.log,check.log,out/}: path is relative to the corpus's input-flows/."""
    corpus, work, dest = pathlib.Path(args.corpus), pathlib.Path(args.work), pathlib.Path(args.dest)
    rows = []
    for folder in sorted(work.iterdir(), key=lambda p: int(p.name)):
        rel = (folder / "path").read_text(encoding="utf-8").strip()
        source = corpus / "input-flows" / rel
        produced = [p for p in (folder / "out").rglob("*") if p.is_file()]
        output = produced[0] if len(produced) == 1 else None
        log = (folder / "stderr.log").read_text(encoding="utf-8", errors="replace")
        exit_code = re.findall(r"^exit=(\d+)$", log, re.M)
        rewritten = output is not None and output.read_bytes() != source.read_bytes()
        committed = corpus / "output-flows" / rel
        rows.append({"path": rel, "input_sha256": _sha(source), "output_sha256": _sha(output) if output else None,
                     "output_files": len(produced), "rewritten": rewritten,
                     "matches_committed_output": output is not None and committed.is_file()
                     and output.read_bytes() == committed.read_bytes(),
                     "exit": int(exit_code[-1]) if exit_code else None, "log": log,
                     "check_log": (folder / "check.log").read_text(encoding="utf-8", errors="replace")})
        if rewritten:
            for sub, src in (("inputs", source), ("outputs", output)):
                target = dest / sub / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(src.read_bytes())
    (dest / "pool.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"{len(rows)} corpus files, pool (rewritten) = {sum(r['rewritten'] for r in rows)}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kmgym.c11")
    commands = parser.add_subparsers(dest="command", required=True)
    pool = commands.add_parser("pool")
    pool.add_argument("--corpus", required=True)
    pool.add_argument("--work", required=True)
    pool.add_argument("--dest", required=True)
    validate = commands.add_parser("validate")
    validate.add_argument("--major", choices=["v1", "v2"], required=True)
    validate.add_argument("--pool", required=True)
    validate.add_argument("--out", required=True)
    count = commands.add_parser("count")
    count.add_argument("v1")
    count.add_argument("v2")
    count.add_argument("pool")
    count.add_argument("--out", default="c11a-count.json")
    args = parser.parse_args(argv)
    {"pool": cmd_pool, "validate": cmd_validate, "count": cmd_count}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
