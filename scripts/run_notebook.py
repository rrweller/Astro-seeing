"""Run a Jupyter notebook's code cells in order and store their outputs in the file.

The environment has no Jupyter kernel, so this runs the cells in one Python namespace,
as a kernel would, and writes what they print and the matplotlib figures they draw
back into the notebook (nbformat 4), so the notebook reads with its results on GitHub.
The file is written to a temporary name and renamed into place.

    pixi run python scripts/run_notebook.py notebooks/exp_overlap.ipynb
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import sys
import traceback
from pathlib import Path


def _figures() -> list[dict]:
    import matplotlib.pyplot as plt

    out = []
    for num in plt.get_fignums():
        buf = io.BytesIO()
        plt.figure(num).savefig(buf, format="png", dpi=90, bbox_inches="tight")
        out.append(
            {
                "output_type": "display_data",
                "data": {"image/png": base64.b64encode(buf.getvalue()).decode()},
                "metadata": {},
            }
        )
    plt.close("all")
    return out


def run(path: Path) -> int:
    import matplotlib

    matplotlib.use("Agg")
    nb = json.loads(path.read_text())
    ns: dict = {"__name__": "__main__"}
    count = 0
    os.chdir(path.parent)
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        count += 1
        src = "".join(cell["source"])
        buf = io.StringIO()
        outputs: list[dict] = []
        try:
            with contextlib.redirect_stdout(buf):
                exec(compile(src, f"<cell {count}>", "exec"), ns)
        except Exception:
            print(buf.getvalue(), end="")
            traceback.print_exc()
            return 1
        if buf.getvalue():
            outputs.append({"output_type": "stream", "name": "stdout", "text": buf.getvalue()})
        outputs += _figures()
        cell["outputs"] = outputs
        cell["execution_count"] = count
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        tmp.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")
        json.loads(tmp.read_text())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1]).resolve()))
