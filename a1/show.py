import json

for name in ("v1.json", "v2.json"):
    with open(name, encoding="utf-8") as f:
        records = json.load(f)
    for key, runs in records.items():
        if key.startswith("orders_"):
            for r in runs:
                print(name, key, r["save_status"], r["outcome"], r.get("effects"), str(r.get("detail", ""))[:300])
