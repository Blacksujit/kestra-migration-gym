import os
import pathlib

import pytest

nbformat = pytest.importorskip("nbformat")
nbclient = pytest.importorskip("nbclient")

NOTEBOOKS = pathlib.Path(__file__).resolve().parent.parent / "notebooks"
# Replay unless KMGYM_LIVE=1 (the kernel inherits it); live starts two Kestra servers, so it needs longer.
LIVE = os.environ.get("KMGYM_LIVE") == "1"


@pytest.mark.parametrize("path", sorted(NOTEBOOKS.glob("*.ipynb")), ids=lambda p: p.name)
def test_notebook_runs(path):
    nb = nbformat.read(path, as_version=4)
    nbclient.NotebookClient(nb, timeout=1500 if LIVE else 120, resources={"metadata": {"path": str(NOTEBOOKS)}}).execute()
    mode = next(o for c in nb.cells if c.cell_type == "code" for o in c.get("outputs", []) if "mode" in o.get("text", "").lower())
    # Only notebook 01 can run live. The others always replay the stored results, also in the live job.
    live = LIVE and path.name == "01_the_problem.ipynb"
    assert ("live" in mode["text"].lower()) == live, mode["text"]
