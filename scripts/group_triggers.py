"""Group the K2 and K3 cases whose triggers (and upstream flows) are identical."""
import collections
import hashlib
import json
import pathlib
import sys

import yaml

ROOT = pathlib.Path(sys.argv[1])


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf8"))


for part in ("k2", "k3"):
    groups = collections.defaultdict(list)
    for case in sorted((ROOT / "corpus" / part).iterdir()):
        if not (case / "v1.yaml").exists() or not (case / "v2_observed_kestra_migrate.yaml").exists():
            continue
        triggers = [{k: v for k, v in t.items() if k not in ("id", "description")} for t in load(case / "v1.yaml")["triggers"]]
        upstreams = [load(case / u) for u in ("upstream.yaml", "upstream_neg.yaml", "upstream_2.yaml") if (case / u).exists()]
        key = json.dumps([triggers, upstreams], sort_keys=True, default=str)
        groups[hashlib.sha1(key.encode()).hexdigest()].append(case.name)
    print(part, "groups", len(groups), "cases", sum(map(len, groups.values())))
    for names in groups.values():
        print("  ", names)
