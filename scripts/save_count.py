"""Send every ORIGINAL corpus flow to one server: validate, then really save it, then delete it."""
import json, pathlib, sys
from kmgym import probe
major, corpus, out = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3]
probe.wait_ready()
files = sorted(p for p in corpus.rglob("*") if p.suffix in (".yaml", ".yml"))
rows = {}
for i, path in enumerate(files):
    rel = path.relative_to(corpus).as_posix()
    source = path.read_bytes().decode("utf-8")
    row = {}
    try:
        row["validate"] = probe.call("POST", "/flows/validate", source.encode(), "application/x-yaml")
        body = probe.with_id(source, f"count-{i}")
        row["save"] = probe.call("POST", "/flows", body.encode(), "application/x-yaml")
        if row["save"][0] < 300 and isinstance(row["save"][1], dict):
            f = row["save"][1]
            row["delete"] = probe.call("DELETE", f"/flows/{f['namespace']}/{f['id']}")[0]
            row["save"] = [row["save"][0], "saved"]
    except OSError as error:
        row["error"] = repr(error)
    rows[rel] = row
json.dump(rows, open(out, "w", encoding="utf-8"), indent=1)
print(major, len(rows), "files, saved", sum(r.get("save", [999])[0] < 300 for r in rows.values()))
