"""The headline numbers in the README must match the result files they come from."""

from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
README = " ".join((ROOT / "README.md").read_text().split())


def row(file: str, **where) -> pd.Series:
    table = pd.read_csv(ROOT / "results" / file)
    for column, value in where.items():
        table = table[table[column] == value]
    assert len(table) == 1, f"{file}: {len(table)} rows match {where}"
    return table.iloc[0]


def muscle(tissue: str) -> pd.Series:
    return row("bodycomp/summary.csv", model="c2c", tissue=tissue, scope="whole")


def fixed_box(method: str) -> pd.Series:
    where = {"prompt": "50 mm", "lesion_group": "all", "axis": "long"}
    return row("lesions/fixed_box.csv", method=method, **where)


def test_organ_volume():
    liver, spleen = (row("organs/volume_agreement.csv", organ=o) for o in ("liver", "spleen"))
    name = "volume_abs_error_pct_median"
    assert (
        f"**{liver[name]:.1f}%** off for the liver ({liver.cases_volume} scans) and "
        f"**{spleen[name]:.1f}%** off for the spleen ({spleen.cases_volume} scans)"
    ) in README


def test_muscle():
    lean = muscle("muscle_lean")
    assert (
        f"Dice of **{lean.dice_mean:.3f}** and an area bias of **{lean.bias:.1f} cm²** "
        f"(limits of agreement {lean.loa_low:.1f} to {lean.loa_high:.1f}; {lean.n:.0f} scans)"
    ) in README
    assert f"the bias is **{muscle('muscle').bias:.1f} cm²**" in README


def test_fixed_box():
    medsam, guess = fixed_box("medsam"), fixed_box("constant")
    assert f"off by **{medsam.abs_error_mean:.1f} mm** on average" in README
    assert f"only **{guess.abs_error_mean:.1f} mm** ({medsam.lesions:,} lesions)" in README


@pytest.mark.parametrize("file", ["README.md", "RESULTS.md", "docs/RISKS.md", "docs/VALIDATION.md"])
def test_says_research_use_only(file):
    assert "Research use only. Not for diagnosis." in (ROOT / file).read_text()
