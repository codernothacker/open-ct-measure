"""Choose the SAROS cases for the body composition evaluation.

    uv run python eval/make_saros_manifest.py

Writes manifests/saros.csv with all 900 cases. Each has an exclusion code or is eligible, and
`selected` marks the sample to download. Sources and versions are in docs/DATA.md.

L3 coverage is not checked here because it needs the CT; phase 2 adds those exclusions.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import SimpleITK as sitk

ROOT = Path(__file__).resolve().parents[1]
SAROS = ROOT / "data/saros"
IGNORE = 255
MUSCLE, ABDOMINAL_CAVITY = 2, 3
# HU values far outside the CT range, according to the SAROS README.
CORRUPT_HU = {"case_609", "case_623", "case_816"}
IDC_COLUMNS = [
    "SeriesInstanceUID", "PatientAge", "Manufacturer", "ManufacturerModelName", "instanceCount",
    "license_short_name", "aws_bucket", "crdc_series_uuid", "series_size_MB",
]  # fmt: skip


def label_summary(folder: Path) -> dict:
    """Count annotated slices, and those that show both the abdominal cavity and muscle."""
    regions = sitk.GetArrayFromImage(sitk.ReadImage(str(folder / "body-regions.nii.gz")))
    annotated = ~(regions == IGNORE).all(axis=(1, 2))
    abdomen = annotated & (regions == ABDOMINAL_CAVITY).any(axis=(1, 2))
    abdomen &= (regions == MUSCLE).any(axis=(1, 2))
    return {
        "annotated_slices": int(annotated.sum()),
        "abdomen_slices": int(abdomen.sum()),
        # Version 2 of the labels lacks this file for some cases; version 1 has it.
        "body_parts_in_v2": (folder / "body-parts.nii.gz").exists(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--info", default=SAROS / "download/Segmentation-Info_09-29-2023.csv")
    parser.add_argument("--index", default=ROOT / "data/idc/idc_index_26.0.0.parquet")
    parser.add_argument("--labels", type=Path, default=SAROS / "labels")
    parser.add_argument("--out", type=Path, default=ROOT / "manifests/saros.csv")
    parser.add_argument("--per-collection", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    cases = pd.read_csv(args.info)
    folders = {p.parent.name: p.parent for p in args.labels.rglob("body-regions.nii.gz")}
    missing = set(cases["id"]) - set(folders)
    if missing:
        raise SystemExit(f"{len(missing)} cases have no label file, e.g. {sorted(missing)[:3]}")

    uids = cases["tcia_series_instance_uid"].tolist()
    index = pd.read_parquet(
        args.index, columns=IDC_COLUMNS, filters=[("SeriesInstanceUID", "in", uids)]
    )
    cases = cases.merge(
        index, left_on="tcia_series_instance_uid", right_on="SeriesInstanceUID", how="left",
        validate="one_to_one",
    ).drop(columns="SeriesInstanceUID")  # fmt: skip

    with ThreadPoolExecutor(4) as pool:
        summaries = list(pool.map(lambda case: label_summary(folders[case]), cases["id"]))
    cases = pd.concat([cases, pd.DataFrame(summaries)], axis=1)

    # The first matching reason wins.
    reasons = [
        ("RESTRICTED_ACCESS", cases["crdc_series_uuid"].isna()),
        ("NONCOMMERCIAL_LICENSE", cases["license_short_name"].str.contains("NC", na=False)),
        ("CORRUPT_HU", cases["id"].isin(CORRUPT_HU)),
        ("THORAX_SCAN", cases["anatomic_region"].eq("thorax")),
        ("NO_ANNOTATED_ABDOMEN", cases["abdomen_slices"].eq(0)),
    ]
    cases["exclusion"] = np.select([m for _, m in reasons], [r for r, _ in reasons], default="")

    # One scan per patient, at most `per_collection` patients per source collection.
    eligible = cases[cases["exclusion"].eq("")].sample(frac=1, random_state=args.seed)
    chosen = eligible.drop_duplicates("tcia_case_id").groupby("tcia_collection")
    cases["selected"] = cases.index.isin(chosen.head(args.per_collection).index)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    cases.to_csv(args.out, index=False, lineterminator="\n")

    print(cases["exclusion"].replace("", "eligible").value_counts().to_string())
    selected = cases[cases["selected"]]
    print(f"\nselected {len(selected)}, {selected['series_size_MB'].sum() / 1000:.1f} GB")
    for column in ("tcia_collection", "anatomic_region", "gender", "split", "Manufacturer"):
        print(selected[column].fillna("unknown").value_counts().to_string(), "\n")
    print("without body-parts labels in v2:", (~selected["body_parts_in_v2"]).sum())


if __name__ == "__main__":
    main()
