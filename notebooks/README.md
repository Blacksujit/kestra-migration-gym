Notebooks:

1. `01_the_problem.ipynb`: a migrated flow that Kestra 2.x accepts and runs to `SUCCESS`, yet behaves differently. Ready.
2. `02_the_grader.ipynb`: which grader checks matter. Five graders, each adding one check, scored on the stored run, plus a mutation analysis of the grader. Replay only. Ready.
3. `03_baselines.ipynb` (planned)
4. `04_results.ipynb` (planned)

## Run

Install once from the repo root: `pip install -e .[notebooks] jupyterlab`, then open the notebook with `jupyter lab`.

- **Replay (default):** reads `results/2026-12-21_run50784414100/` (real output of CI run 50784414100). Needs only Python.
- **Live:** `KMGYM_LIVE=1 jupyter lab`. Needs Docker on Linux (the containers use host networking, as in CI). Starts `kestra/kestra:v1.3.52`, then `kestra/kestra:v2.1.1`, runs `python -m kmgym.probe` against each, stops the container, and writes `v1.json` and `v2.json` to a temporary folder. Colab and Kaggle have no Docker, so only replay works there.
