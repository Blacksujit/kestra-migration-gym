Notebooks:

0. `00_how_it_works.ipynb`: start here. Follows one flow through the whole system, from the original file to the verdict. Replay only. Ready.
1. `01_the_problem.ipynb`: a migrated flow that Kestra 2.x accepts and runs to `SUCCESS`, yet behaves differently. Ready.
2. `02_the_grader.ipynb`: which grader checks matter. Five graders, each adding one check, scored on the stored run, plus a mutation analysis of the grader. Replay only. Ready.
3. `03_the_official_tool.ipynb`: how flows rewritten by `kestra-migrate` behave on 2.1.1, recounted from the raw records of seven CI runs. Replay only. Ready.
4. `04_before_you_upgrade.ipynb`: nine things to check in your own 1.3 flows before you upgrade, with the evidence for each and a scan you can point at a folder. Replay only. Ready.
5. `05_coding_agents.ipynb`: how flows migrated by two Claude models behave on 2.1.1, with no text, with Kestra's guide and with its skill for agents, recounted from the raw records of three CI runs. Replay only. Ready.

## Run

Install once from the repo root: `pip install -e .[notebooks] jupyterlab`, then open the notebook with `jupyter lab`.

- **Replay (default):** reads the stored output of real CI runs in `results/`. Needs only Python.
- **Live (notebook 01 only):** `KMGYM_LIVE=1 jupyter lab`. Needs Docker on Linux (the containers use host networking, as in CI). Starts `kestra/kestra:v1.3.52`, then `kestra/kestra:v2.1.1`, runs `python -m kmgym.probe` against each, stops the container, and writes `v1.json` and `v2.json` to a temporary folder. Colab and Kaggle have no Docker, so only replay works there.
