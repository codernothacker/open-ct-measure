# Results

> Research use only. Not for diagnosis.

Every table names the file it comes from. Brackets show 95% confidence intervals, made by resampling
scans or patients. "Bias" is the average of model minus expert. "Limits" are the limits of agreement:
about 95% of single differences fall between them. Dice is overlap, from 0 (none) to 1 (perfect).
Model versions are in [docs/VERSIONS.md](docs/VERSIONS.md), and the scripts are in `eval/`.

## Summary

| Measurement | Model | Verdict |
|---|---|---|
| Muscle and fat at L3 | Comp2Comp | Good agreement once muscle is defined the same way |
| Muscle and fat at L3 | TotalSegmentator `tissue_types` | Weaker: it leaves out some muscles |
| Lesion size | MedSAM | Works only when the box already fits the lesion. Fails otherwise |
| Liver and spleen volume | TotalSegmentator | Good on contrast scans |
| Liver-fat flag | 40 HU cutoff | Not validated: there are no correct answers to compare with |

## 1. Muscle and fat at L3

**Method.** 166 SAROS scans were chosen at random, with at most 20 patients per source collection. 18 were
left out: 14 with an uncertain vertebra level, 3 with L3 cut off, and 1 without a labelled slice at L3
(`manifests/saros_l3.csv`). Both models were scored on the same slice of the other 148.

| Tissue | Model | Dice | Area bias (cm²) | Limits (cm²) |
|---|---|---|---|---|
| Muscle, as labelled | Comp2Comp | 0.874 [0.867, 0.882] | -28.3 | -55.1 to -1.5 |
| | TotalSegmentator | 0.830 [0.822, 0.837] | -37.8 | -71.2 to -4.5 |
| Muscle without the fat inside it | Comp2Comp | 0.964 [0.959, 0.969] | -2.0 | -12.6 to 8.6 |
| | TotalSegmentator | 0.888 [0.881, 0.895] | -18.8 | -45.0 to 7.3 |
| Fat under the skin | Comp2Comp | 0.900 [0.884, 0.912] | -12.0 | -29.5 to 5.6 |
| | TotalSegmentator | 0.881 [0.866, 0.893] | -10.8 | -29.5 to 7.8 |
| Fat under the skin, label without its outer 2 mm | Comp2Comp | 0.934 [0.919, 0.945] | 5.4 | -12.0 to 22.9 |
| | TotalSegmentator | 0.921 [0.908, 0.931] | 6.5 | -11.9 to 24.9 |
| Visceral fat, proxy | Comp2Comp | 0.923 [0.909, 0.935] | -4.3 | -19.5 to 11.0 |
| | TotalSegmentator | 0.866 [0.850, 0.879] | -9.6 | -32.5 to 13.4 |

Source: `results/bodycomp/summary.csv`, scope "whole".

- **Why muscle reads low.** The SAROS muscle label includes the fat between muscle fibres. Both models
  leave it out. Keeping only -29 to 150 HU on both sides removes that difference. This comparison was
  added after a two-scan trial, so it is a check and not the planned main result.
- **Why fat under the skin reads low.** The label includes the skin. The models do not.
- **Visceral fat is a proxy.** SAROS has no label for it. The proxy is every pixel in the labelled
  abdominal cavity between -190 and -30 HU.

![Muscle area: model against label](results/bodycomp/bland_altman_muscle.png)

### Subgroups

Mean Dice for Comp2Comp. Groups under 20 scans are too small to conclude anything.

| Group | Scans | Muscle without fat | Fat under the skin | Visceral fat, proxy |
|---|---|---|---|---|
| Contrast in the aorta | 62 | 0.974 | 0.923 | 0.941 |
| No contrast in the aorta | 68 | 0.953 | 0.875 | 0.899 |
| Female | 95 | 0.965 | 0.909 | 0.918 |
| Male | 53 | 0.963 | 0.883 | 0.933 |
| Siemens | 83 | 0.966 | 0.897 | 0.928 |
| GE | 40 | 0.955 | 0.894 | 0.902 |

Source: `results/bodycomp/subgroups.csv`, which also has TotalSegmentator, age and slice thickness.
Fat overlap is lower without contrast. The two groups may differ in other ways too, so this does not
show that contrast is the cause.

### Failures

The 20 scans with the largest muscle area error were reviewed for each model. The review was done by eye,
not by a radiologist.

| Main cause | Comp2Comp | TotalSegmentator |
|---|---|---|
| The label includes fat that the model leaves out | 18 | 8 |
| The model misses muscle | 0 | 12 |
| Arms in view | 2 | 0 |

Source: `results/bodycomp/failures.csv`.

- TotalSegmentator often leaves out the quadratus lumborum and the inner abdominal wall.
- Arms beside the body can be counted as muscle, up to 66 cm² with TotalSegmentator and 24 cm² with
  Comp2Comp (`results/bodycomp/metrics.csv`). This can cancel out missed muscle and hide an error.

## 2. Lesion size

**Method.** MedSAM needs a box around the lesion. It was tested on 4,912 DeepLesion lesions from 663
patients. The longest diameter (long axis) was compared with the radiologist's.

### Main finding: MedSAM does not find the size by itself

Every lesion got the same square, so the box says where the lesion is but not how big. "Guess" always
answers with the typical lesion size and uses no model. The 50 mm square was named the main result before
the run.

| Square | Method | Mean error (mm) | Median error (mm) | Rank correlation with the radiologist |
|---|---|---|---|---|
| 30 mm | MedSAM | 9.4 | 3.0 | 0.71 |
| **50 mm** | **MedSAM** | **20.0** | **18.9** | **0.05** |
| 100 mm | MedSAM | 75.3 | 80.1 | -0.14 |
| any | Guess | 13.1 | 8.1 | -0.05 |

Source: `results/lesions/fixed_box.csv`, long axis, all lesions. Ignore its `medsam_corrected` rows: that
correction pulls sizes far too low when the box says little about size.

At 50 and 100 mm, MedSAM is worse than guessing. At 30 mm it does see size, but only for
lesions small enough to fit the square. In practice someone has to know the rough size first.

![Three fixed box sizes](results/lesions/fixed_box.png)

### With a box made from the answer

These numbers look much better, but **the box was made from the radiologist's own measurement**, then
moved and enlarged at random. It gives most of the answer away. "Box alone" reads the size from the box
without a model, after removing its predictable error.

| Method | Long axis: mean error (mm) | Long axis: median (mm) | Short axis: mean error (mm) |
|---|---|---|---|
| MedSAM | 4.4 | 2.2 | 2.8 |
| MedSAM, predictable error removed | 3.0 | 2.1 | 2.3 |
| Box alone, predictable error removed | 2.5 | 1.7 | 2.6 |

Source: `results/lesions/diameter_metrics.csv`, jittered box. For the long axis, the box alone beats
MedSAM. MedSAM does better on the short axis. For lesions over 50 mm, MedSAM reads 16.4 mm too long on
average (`results/lesions/by_group.csv`).

### Would it change a RECIST call?

This is a simulation in which **nothing really changed** between two scans. It counts how often the
measurement error alone would look like a change.

| Target lesions | False progression | False partial response |
|---|---|---|
| 1 | 10.7% | 3.6% |
| 2 | 9.3% | 0.9% |
| 3 | 6.0% | 0.2% |
| 5 | 2.6% | 0.0% |

Source: `results/lesions/recist_flips.csv`, MedSAM, jittered box. It assumes that errors on the two scans
are independent. It measures consistency, not accuracy: a method that is always wrong by the same percentage
never flips a call. It also uses the box that gives the size away, so real use could be worse.

### Compared with how much radiologists disagree

274 lung nodules from 125 LIDC-IDRI patients. The box came from a reader's outline, so it also gives the
size away.

| Comparison | Dice | Long axis difference (mm) |
|---|---|---|
| Reader and reader | 0.823 | 1.36 |
| MedSAM and reader | 0.818 | 1.29 |
| Oval drawn in the box, no model, and reader | 0.790 | 1.02 |

Source: `results/lesions/lidc_summary.csv`. MedSAM matches the outline better than a plain oval. The oval
measures the diameter better. So this does not show that MedSAM measures as well as a radiologist.

## 3. Liver and spleen

**Method.** TotalSegmentator on 40 random liver scans and all 41 labelled spleen scans from the Medical
Segmentation Decathlon. The liver includes its tumours. One spleen is left out of the volume rows because
the scan cuts it off.

| | Liver | Spleen |
|---|---|---|
| Dice, mean | 0.960 [0.952, 0.965] | 0.950 [0.946, 0.954] |
| Dice, worst scan | 0.854 | 0.889 |
| Volume error, mean | 3.0% | 2.5% |
| Volume error, median | 2.1% | 2.0% |
| Volume bias | 24.6 ml | 0.8 ml |
| Limits | -74.8 to 123.9 ml | -12.1 to 13.7 ml |
| Density difference, mean | 0.5 HU | 0.5 HU |

Source: `results/organs/volume_agreement.csv`. The density row compares the model's outline with the
expert's on the same scan. It does not test the scanner.

![Volume: model against label](results/organs/bland_altman_volume.png)

**Failures** (`results/organs/msd_cases.csv`, looked at by eye):

- `liver_46`, 19% too small: part of the left lobe and several tumours are missed.
- `liver_31`, 9% too large: drawn too wide near the top of the liver.
- `liver_34`, 7% too large: a dark mass that the label leaves out is included, and part of the left lobe is
  missed. The two errors partly cancel.
- `spleen_44`, 10% too small: one edge is missed.

### Liver-fat flag

On 68 SAROS scans without contrast, 4 livers read below 40 HU (`results/organs/liver_fat.csv`). There are no
correct answers for this dataset, so **nothing can be said about how accurate the flag is**. One of the 4
reads 39.8 HU, right at the cutoff. Streaks and noise can move the value.

## 4. Speed and cost

**Method.** The four model calls the service makes for one study, timed on rented machines with three SAROS
scans of 247 to 727 slices. Times are for the whole command, with starting it and loading the weights.

| Seconds per study | T4 GPU, 4 cores | A10 GPU, 4 cores | No GPU, 8 cores |
|---|---|---|---|
| TotalSegmentator: vertebrae, liver, spleen, aorta | 98.1 | 74.9 | 153.4 |
| TotalSegmentator: vertebral bodies | 25.3 | 19.1 | 65.8 |
| Comp2Comp, one slice, always on the CPU | 9.7 | 8.2 | 10.6 |
| MedSAM, one lesion | 10.4 | 8.0 | 12.5 |
| **Total** | **143.5** | **110.1** | **242.3** |
| Price per hour (USD) | 0.857 | 1.307 | 0.505 |
| **Cost per 1,000 studies (USD)** | **34.15** | **39.96** | **34.00** |

Source: `results/service/speed_modal.csv` (first runs) and `results/service/cost.csv`. Prices are from
https://modal.com/pricing, read on 2026-12-25.

- The cost assumes one lesion per study and one study at a time. Starting the machine, moving files and
  building the report are not included.
- Memory peaked at about 12 GB of RAM and 3.6 GB on the GPU. Comp2Comp's memory on the machine without a
  GPU was not recorded correctly. On the GPU machines it was about 0.9 GB.
- A GPU saves time here, but not money.
- Three scans is a small sample.
- TotalSegmentator `tissue_types` was not timed there. It needs a personal license key, and the service does
  not use it.

## 5. Assumptions

- The public labels are treated as correct. Some of them are not perfect.
- Rules were set before results were seen, unless a section says otherwise. [LOG.md](LOG.md) records when.
- Overlap with training data can't be fully excluded. See [docs/DATA.md](docs/DATA.md).

## 6. What to do next

1. Test on scans from a hospital that none of the models have seen.
2. Have a radiologist review the failures and the vertebra levels.
3. Test a lesion model that needs only a click, on the same 4,912 lesions.
4. Check the liver-fat flag against MRI fat measurements.
5. Test volumes on scans without contrast.
