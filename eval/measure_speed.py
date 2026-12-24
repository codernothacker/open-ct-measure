"""Step 2.9: seconds per case and peak memory of the two body composition models.

    uv run python eval/measure_speed.py [--cases ID ...] [--devices mps cpu]

One model at a time, on the same input as eval/run_bodycomp.py: Comp2Comp gets one slice,
TotalSegmentator the CT within 150 mm of it. Seconds are for the whole command, with starting the
program and loading weights, because that is what a user waits for. Memory is macOS's peak
footprint of the largest process, so helper processes come on top. Run it with nothing else busy:
the load average before each run is saved, so a disturbed run can be seen. Runs are added to
results/bodycomp/speed.csv.
"""

import argparse
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
import SimpleITK as sitk
from find_l3 import z_positions
from run_bodycomp import MARGIN_MM
from score_bodycomp import OUT
from smoke_test import ROOT, TOTALSEG_HOME, disable_totalseg_stats

from ctmeasure.io import saros

CASES = ["case_619", "case_690", "case_749"]


def timed(env: str, *args) -> dict:
    command = ["/usr/bin/time", "-l", ROOT / "envs" / env / ".venv/bin" / args[0], *args[1:]]
    environ = {**os.environ, "TOTALSEG_HOME_DIR": str(TOTALSEG_HOME)}
    load = os.getloadavg()[0]
    start = time.monotonic()
    done = subprocess.run([*map(str, command)], capture_output=True, text=True, env=environ)
    seconds = time.monotonic() - start
    if done.returncode:
        raise RuntimeError(done.stderr[-3000:])
    peak = int(re.search(r"(\d+)\s+peak memory footprint", done.stderr)[1])
    return {"seconds": seconds, "peak_gb": peak / 1e9, "load_before": load}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", nargs="+", default=CASES)
    parser.add_argument("--devices", nargs="+", default=["mps"], choices=["mps", "cpu"])
    args = parser.parse_args()
    disable_totalseg_stats()
    table = pd.read_csv(ROOT / "manifests/saros_l3.csv").set_index("id")
    out = OUT / "speed.csv"
    for case in args.cases:
        with tempfile.TemporaryDirectory() as name:
            tmp = Path(name)
            ct = sitk.DICOMOrient(saros.read_dicom_series(ROOT / "data/saros/ct" / case), "LPS")
            near = np.abs(z_positions(ct) - table.label_slice_mm[case]) <= MARGIN_MM
            first, last = np.flatnonzero(near)[[0, -1]].tolist()
            sitk.WriteImage(ct[:, :, first : last + 1], str(tmp / "ct.nii"))
            with np.load(ROOT / "data/saros/bodycomp" / case / "masks.npz") as saved:
                np.savez(tmp / "in.npz", hu=saved["hu"])
            runs = [
                ("c2c", "cpu", ["c2c", "python", ROOT / "envs/c2c/run.py", tmp / "in.npz",
                                tmp / "out.npz", "--weights-dir", ROOT / "weights/c2c"]),
            ] if "cpu" in args.devices else []  # fmt: skip
            runs += [
                ("totalseg", device, ["totalseg", "TotalSegmentator", "-i", tmp / "ct.nii", "-o",
                                      tmp / "tissue.nii", "--ml", "-ta", "tissue_types",
                                      "-d", device])
                for device in args.devices
            ]  # fmt: skip
            for model, device, command in runs:
                row = {"id": case, "model": model, "device": device, "slices": last - first + 1}
                row |= {k: round(v, 2) for k, v in timed(*command).items()}
                print(row, flush=True)
                pd.DataFrame([row]).to_csv(out, mode="a", header=not out.exists(), index=False)


if __name__ == "__main__":
    main()
