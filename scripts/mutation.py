"""Mutation analysis of kmgym.compare: remove one check at a time and see if the attack tests notice.

Each mutant is a copy of src/ with one exact text substitution in compare.py. The repo is never
modified except for the output file. Exit 0 if every mutant is killed, 1 if one survives, 2 if the
analysis itself cannot be trusted (stale mutant, wrong module imported, unmutated code failing).
"""
import argparse
import datetime
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = Path("kmgym") / "compare.py"
ATTACKS = "tests/test_grader_attacks.py"

# (id, what is removed, exact old text, new text). Each old text must occur exactly once.
MUTANTS = [
    ("M1", "no save check", 'saved = all(r["save_status"] < 300 for r in runs)', "saved = True"),
    ("M2", "order compared as a set", 'same_order = all(r.get("effects") == want["effects"] for r in runs)', "same_order = same_set"),
    (
        "M3",
        "no end-state check on good variants",
        'if good and not (saved and same_order and states == KNOWN_STATE_CHANGES.get(case, want["outcome"])):',
        "if good and not (saved and same_order):",
    ),
    ("M4", "no pinned state", 'states == KNOWN_STATE_CHANGES.get(case, want["outcome"])', 'states == want["outcome"]'),
    (
        "M5",
        "no deterministic-reference check",
        'if len({json.dumps([r["outcome"], r.get("effects")]) for r in reference}) != 1:',
        'if len({json.dumps([r["outcome"], r.get("effects")]) for r in reference}) < 1:',
    ),
    ("M6", "no empty-reference check", 'if not want.get("effects"):', "if False:"),
    ("M7", "only the first repeat checked", "    for name, runs in new.items():\n        case, variant = name.split(\"/\")",
     "    for name, runs in ((n, r[:1]) for n, r in new.items()):\n        case, variant = name.split(\"/\")"),
    ("M8", "bad variants never flagged", 'if not good and same_order and states == want["outcome"]:', "if False:"),
    ("M9", "no input validation", "    _validate(old, new)\n    rows = []", "    rows = []"),
    ("M10", "no negative check on the variant", 'fired = any(_fired(r["negative"]) for r in runs if "negative" in r)', "fired = False"),
    (
        "M11",
        "no negative check on the reference",
        'if any(r["negative"]["outcome"] != "NOT_TRIGGERED" or r["negative"].get("effects") for r in reference if "negative" in r):',
        "if False:",
    ),
    ("M12", "no harness-error check", 'if r["outcome"] == "ERROR" or "error" in r:', "if False:"),
    ("M13", "no time-limit check", "if any(_timed_out(r) for r in [*reference, *runs]):", "if False:"),
]


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _env(src):
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("PYTEST_ADDOPTS", None)
    return env


def _assert_imports_from(src, env):
    out = subprocess.run(
        [sys.executable, "-c", "import kmgym.compare as c; print(c.__file__)"], cwd=ROOT, env=env, capture_output=True, text=True
    )
    imported = Path(out.stdout.strip()).resolve()
    if out.returncode != 0 or src.resolve() not in imported.parents:
        raise SystemExit(f"error: tests would import {out.stdout.strip() or out.stderr.strip()!r}, not the copy under {src}")


def _run_attacks(src):
    env = _env(src)
    _assert_imports_from(src, env)
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-x", "--tb=no", "-p", "no:cacheprovider", ATTACKS],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )
    first = next((ln[7:].split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith(("FAILED ", "ERROR "))), "")
    return r.returncode, first


def _mutant_copy(tmp, old, new):
    src = Path(tmp) / "src"
    shutil.copytree(ROOT / "src", src, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    path = src / TARGET
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise SystemExit(f"error: stale mutant, {old!r} occurs {text.count(old)} times in compare.py (need exactly 1)")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    return src


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    args = ap.parse_args()

    before = _git("status", "--porcelain")
    commit = _git("log", "-1", "--format=%h", "--", "src/kmgym/compare.py")
    dirty = bool(_git("status", "--porcelain", "--", "src/kmgym/compare.py"))
    if dirty:
        raise SystemExit("error: src/kmgym/compare.py has uncommitted changes, so the commit hash would be wrong")

    rc, _ = _run_attacks(ROOT / "src")
    if rc != 0:
        raise SystemExit("error: the attack tests fail on the unmutated grader; fix that first")

    rows, survivors = [], []
    for mid, what, old, new in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="kmgym-mut-") as tmp:
            rc, first = _run_attacks(_mutant_copy(tmp, old, new))
        if rc not in (0, 1):
            raise SystemExit(f"error: {mid}: pytest exited {rc}, not a test result")
        killed = rc == 1
        if killed and not first:
            raise SystemExit(f"error: {mid}: pytest reported failure but no failing test id")
        rows.append(f"| {mid} | {what} | {'yes' if killed else 'NO'} | {first.replace('tests/test_grader_attacks.py::', '') or '-'} |")
        if not killed:
            survivors.append(mid)

    out = [
        f"# Mutation analysis of kmgym.compare ({args.date})",
        "",
        f"Grader: `src/kmgym/compare.py` at commit `{commit}`. Tests: `{ATTACKS}`. Each mutant removes one check; killed means an attack test failed.",
        "",
        "| id | check removed | killed | first failing test |",
        "|---|---|---|---|",
        *rows,
        "",
        f"{len(MUTANTS) - len(survivors)} of {len(MUTANTS)} mutants killed." + (f" Survivors: {', '.join(survivors)}." if survivors else ""),
        "",
    ]
    dest = ROOT / "results" / "mutation" / f"{args.date}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(out), encoding="utf-8", newline="\n")
    print("\n".join(out))

    after = _git("status", "--porcelain")
    expected = {ln for ln in before.splitlines()} | {ln for ln in after.splitlines() if ln.endswith(f"results/mutation/{args.date}.md") or ln.endswith("results/mutation/")}
    if set(after.splitlines()) - expected:
        raise SystemExit(f"error: the run changed the repo:\n{after}")
    sys.exit(1 if survivors else 0)


if __name__ == "__main__":
    main()
