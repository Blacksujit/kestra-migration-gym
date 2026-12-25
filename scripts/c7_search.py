"""Run the literature search of docs/specs/05-c7-search.md and write papers/search/records.json.

Raw responses are cached in .cache/c7, so a rerun does not hit the network.
Usage: python scripts/c7_search.py
"""
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "c7"
OUT = ROOT / "papers" / "search" / "records.json"
ARXIV_CAP = 200
OPENALEX_CAP = 100
SINCE = "2015-01-01"

# Each query is an AND of groups; each group is an OR of terms.
QUERIES = {
    "Q1": [["workflow", "dag", "pipeline"], ["migration", "migrating", "upgrade"],
           ["equivalence", '"behavior preservation"', '"differential testing"', "benchmark", '"behavioral equivalence"']],
    "Q2": [['"workflow engine"', '"workflow orchestration"', '"workflow management system"', '"data pipeline"', "airflow"],
           ["migration", "migrate", "translation", "conversion", "upgrade"]],
    "Q3": [['"configuration migration"', '"infrastructure as code"', '"CI/CD"', '"GitHub Actions"'],
           ["migration", "migrating", "translation"], ["execution", "equivalence", "validation", "benchmark"]],
    "Q4": [['"code migration"', '"repository migration"', '"library migration"', '"version upgrade"', '"code modernization"'],
           ["benchmark"], ["execution", "test", "behavior", "runtime"]],
    "Q5": [['"differential testing"', '"shadow testing"', '"traffic replay"', '"record and replay"'],
           ["migration", "upgrade", '"version upgrade"', "modernization"]],
    "Q6": [['"side effects"', '"external effects"', '"state-based"', '"final state"'], ["benchmark", "evaluation"],
           ["workflow", "migration"], ['"language model"', "LLM", "agent"]],
    "Q7": [['"workflow generation"', '"low-code"', '"workflow automation"'], ["benchmark"], ["execution", "executable"]],
    "Q8": [['"DSL"', '"domain-specific language"', '"breaking changes"'], ["migration", "upgrade"],
           ['"language model"', "LLM", "automated"], ["semantic", "behavior", "equivalence"]],
}


def fetch(url):
    path = CACHE / hashlib.sha256(url.encode()).hexdigest()
    if path.exists():
        return path.read_text(encoding="utf-8")
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "literature-search/1.0"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                text = resp.read().decode("utf-8")
            break
        except (urllib.error.URLError, TimeoutError) as err:
            if attempt == 5:
                raise RuntimeError(f"gave up after 6 tries: {url}") from err
            time.sleep(10 * (attempt + 1))
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    time.sleep(3.2)  # arXiv asks for 3 seconds between calls
    return text


def boolean(groups, prefix=""):
    return " AND ".join("(" + " OR ".join(prefix + t for t in g) + ")" for g in groups)


def squash(text):
    return " ".join((text or "").split())


def arxiv(groups):
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": boolean(groups, "abs:"), "max_results": ARXIV_CAP})
    ns = {"a": "http://www.w3.org/2005/Atom", "o": "http://a9.com/-/spec/opensearch/1.1/"}
    root = ET.fromstring(fetch(url))
    rows = [{"arxiv": re.sub(r"v\d+$", "", e.findtext("a:id", "", ns).rsplit("/abs/", 1)[-1]), "doi": None,
             "title": squash(e.findtext("a:title", "", ns)), "year": int(e.findtext("a:published", "0", ns)[:4]),
             "abstract": squash(e.findtext("a:summary", "", ns))} for e in root.findall("a:entry", ns)]
    return int(root.findtext("o:totalResults", "0", ns)), rows


def openalex(groups):
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode({
        "per-page": OPENALEX_CAP, "select": "doi,title,publication_year,abstract_inverted_index",
        "filter": f"from_publication_date:{SINCE},title_and_abstract.search:{boolean(groups)}"})
    data = json.loads(fetch(url))
    rows = []
    for w in data["results"]:
        words = sorted((i, t) for t, at in (w["abstract_inverted_index"] or {}).items() for i in at)
        doi = (w["doi"] or "").replace("https://doi.org/", "").lower() or None
        m = re.match(r"10\.48550/arxiv\.(.+)", doi or "")
        rows.append({"arxiv": m.group(1) if m else None, "doi": doi, "title": squash(w["title"]),
                     "year": w["publication_year"], "abstract": squash(" ".join(t for _, t in words))})
    return data["meta"]["count"], rows


def merge(found):
    """Merge rows that share an arXiv id, a DOI or a normalised title."""
    records, index = [], {}
    for source, query, row in found:
        title = re.sub(r"[^a-z0-9]", "", row["title"].lower())
        keys = [k for k in (row["arxiv"] and "a:" + row["arxiv"], row["doi"] and "d:" + row["doi"], title and "t:" + title) if k]
        rec = next((index[k] for k in keys if k in index), None)
        if rec is None:
            rec = {"n": len(records) + 1, **row, "hits": []}
            records.append(rec)
        for field in ("arxiv", "doi", "abstract"):
            rec[field] = rec[field] or row[field]
        if f"{source}:{query}" not in rec["hits"]:
            rec["hits"].append(f"{source}:{query}")
        for k in keys:
            index.setdefault(k, rec)
    return records


def main():
    found, counts = [], {}
    for name, groups in QUERIES.items():
        for source, run in (("arxiv", arxiv), ("openalex", openalex)):
            total, rows = run(groups)
            counts[f"{source}:{name}"] = {"total": total, "read": len(rows)}
            found += [(source, name, r) for r in rows]
            print(source, name, total, len(rows), flush=True)
    records = merge(found)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"searched": time.strftime("%Y-%m-%d"), "counts": counts, "rows": len(found),
                               "records": records}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(found), "rows,", len(records), "after merging")


if __name__ == "__main__":
    main()
