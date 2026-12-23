"""Step 2.7: the body composition summary for each subgroup.

    uv run python eval/score_subgroups.py

Needs eval/score_bodycomp.py and eval/make_saros_subgroups.py first. Groups under 20 cases are
marked too_small and support no conclusion. Writes results/bodycomp/subgroups.csv.
"""

import pandas as pd
from make_saros_subgroups import GROUPS
from score_bodycomp import OUT, ROOT, summarise

from ctmeasure.bodycomp.subgroups import MIN_CASES


def score(rows: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    rows = rows[rows.scope == "whole"].merge(table[["id", *GROUPS]], on="id", validate="m:1")
    results = []
    for group in GROUPS:
        for (value, model, tissue), cases in rows.groupby([group, "model", "tissue"]):
            if len(cases) < 2:
                continue  # limits of agreement need at least two cases
            row = {"group": group, "value": value, "model": model, "tissue": tissue}
            results.append(row | {"too_small": len(cases) < MIN_CASES} | dict(summarise(cases)))
    return pd.DataFrame(results)


def main():
    table = pd.read_csv(ROOT / "manifests/saros_subgroups.csv")
    result = score(pd.read_csv(OUT / "metrics.csv"), table)
    result.round(3).to_csv(OUT / "subgroups.csv", index=False)
    print(f"{len(result)} rows, see {OUT / 'subgroups.csv'}")


if __name__ == "__main__":
    main()
