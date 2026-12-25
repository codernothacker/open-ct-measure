# Validation card

> Research use only. Not for diagnosis. Written in the style of a validation report, without claiming
> compliance with any standard.

Full tables are in [RESULTS.md](../RESULTS.md). Data sources are in [DATA.md](DATA.md).

## What was tested

| Module | Data | Compared with | Main measures | Results file |
|---|---|---|---|---|
| Body composition | SAROS, 148 scans | Labels on one slice at L3 | Dice, area bias and limits | `results/bodycomp/summary.csv` |
| Lesion size | DeepLesion, 4,912 lesions, 663 patients | A radiologist's long and short axis | Error in mm, false change in a simulation | `results/lesions/fixed_box.csv`, `diameter_metrics.csv`, `recist_flips.csv` |
| Lesion outline | LIDC-IDRI, 274 nodules, 125 patients | Several readers | Dice, difference in mm | `results/lesions/lidc_summary.csv` |
| Organ volume | Decathlon, 40 livers and 41 spleens | Expert outlines | Dice, volume error | `results/organs/volume_agreement.csv` |
| Liver-fat flag | SAROS, 68 scans without contrast | **Nothing** | Listed only | `results/organs/liver_fat.csv` |

## Is the result good enough?

| Module | Answer |
|---|---|
| Body composition, Comp2Comp | Good agreement for research on groups of scans. Single scans can be off: see the limits of agreement |
| Lesion size, MedSAM | **No**, unless a person draws a box that already fits the lesion |
| Organ volume | Good on contrast scans like the ones tested |
| Liver-fat flag | Unknown |

## Known failures

| Failure | Evidence |
|---|---|
| MedSAM returns the size of the box | `results/lesions/fixed_box.csv` |
| MedSAM reads large lesions too long | `results/lesions/by_group.csv` |
| Muscle reads low against labels that include fat between the fibres | `results/bodycomp/summary.csv`, `failures.csv` |
| Arms beside the body counted as muscle | `results/bodycomp/metrics.csv`, column `area_on_arms` |
| Part of the left liver lobe, or tumours, missed | `results/organs/msd_cases.csv`, `liver_46` |
| Streaks or noise change the density | [LOG.md](../LOG.md), 2026-12-25, `case_659` and `case_742` |

## Limits

- **Public data only.** The scans come from research collections, mostly of cancer patients. Results in
  other hospitals and patients may differ.
- **No radiologist took part.** L3 levels and failures were checked by eye by a non-radiologist.
- **Uneven groups.** 95 of the 148 body composition scans are of women. 83 are from Siemens and 40 from GE.
  Only 5 are from other known makers, and 20 have no maker recorded (`results/bodycomp/subgroups.csv`).
- **Thin slices are barely covered.** Only 13 scans had slices of 2 mm or less.
- **Organ volumes were tested only on contrast scans** in one phase (portal venous).
- **Visceral fat was compared with a proxy**, not with a label.
- **The best lesion numbers used boxes made from the answer.** Only the fixed-box test is fair.
- **Difficult scans were removed.** 18 of 166 scans were left out for L3 problems. The service refuses the
  same kinds of scan, but its checks were not validated separately.
- **The evaluation and the service differ a little.** The evaluation used the labelled slice nearest to the
  middle of L3. The service averages 5 mm at the middle of L3.
- **Overlap with training data** can't be fully excluded for TotalSegmentator, whose version 2 used scans
  that were not published.
- **Children were not tested.**

## What to validate next with hospital data

1. The L3 level, checked by a radiologist.
2. Muscle, fat and organ results on scans the models can't have seen, by scanner and by contrast phase.
3. The same patient scanned twice in a short time, to measure repeatability.
4. Lesion boxes drawn by different people, to see how much the result depends on who draws.
5. Liver density against MRI fat measurements.
6. How often the service refuses a scan, and if it was right to.
