"""Step 2.7: subgroup of every downloaded SAROS case, from its scan header.

    uv run python eval/make_saros_subgroups.py

Run eval/measure_aorta.py first: contrast_measured comes from the aorta, for the cases that have a
usable L3 slice. Writes manifests/saros_subgroups.csv and prints the size of each group.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import pydicom

from ctmeasure.bodycomp.subgroups import MIN_CASES, age_bin, contrast, maker, thickness_bin

ROOT = Path(__file__).resolve().parents[1]
TAGS = ["ContrastBolusAgent", "SeriesDescription", "SliceThickness"]
GROUPS = ["contrast", "contrast_measured", "thickness", "maker", "sex", "age"]


def header(folder: Path) -> dict:
    found = pydicom.dcmread(next(folder.glob("*.dcm")), specific_tags=TAGS, stop_before_pixels=True)
    return {tag: "" if found.get(tag) is None else str(found.get(tag)) for tag in TAGS}


def main():
    cases = pd.read_csv(ROOT / "manifests/saros.csv", keep_default_na=False)
    cases = cases[cases.selected.astype(str) == "True"]
    folders = {c: ROOT / "data/saros/ct" / c for c in cases.id}
    cases = cases[[any(folders[c].glob("*.dcm")) for c in cases.id]]
    with ThreadPoolExecutor(4) as pool:
        headers = pd.DataFrame(list(pool.map(lambda c: header(folders[c]), cases.id)))
    thickness = pd.to_numeric(headers.SliceThickness, errors="coerce")
    table = pd.DataFrame({
        "id": cases.id.to_numpy(),
        "contrast": [
            contrast(a, s)
            for a, s in zip(headers.ContrastBolusAgent, headers.SeriesDescription, strict=True)
        ],
        "thickness": thickness.map(thickness_bin),
        "maker": [maker(m) for m in cases.Manufacturer],
        "sex": cases.gender.to_numpy(),
        "age": [age_bin(a) for a in cases.PatientAge],
        "contrast_agent": headers.ContrastBolusAgent,
        "series_description": headers.SeriesDescription,
        "slice_thickness_mm": thickness,
    })  # fmt: skip
    aorta = pd.read_csv(ROOT / "manifests/saros_aorta.csv")[["id", "aorta_hu", "contrast_measured"]]
    table = table.merge(aorta, on="id", how="left", validate="1:1")
    table["contrast_measured"] = table.contrast_measured.fillna("not measured")
    table.sort_values("id").to_csv(ROOT / "manifests/saros_subgroups.csv", index=False)
    print(f"{len(table)} cases")
    for group in GROUPS:
        counts = table[group].value_counts()
        print(group, {k: f"{n}{' (small)' if n < MIN_CASES else ''}" for k, n in counts.items()})


if __name__ == "__main__":
    main()
