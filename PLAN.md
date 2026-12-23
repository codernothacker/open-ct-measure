# open-ct-measure: execution plan

An open-source pipeline that takes a CT study (DICOM) and returns a structured report with:

1. **Body composition** at L3: skeletal muscle, subcutaneous fat, visceral fat (area in cm² and mean HU)
2. **Lesion measurement**: RECIST long and short axis from a box prompt
3. **Organ measurements**: liver and spleen volume and density, plus a liver-fat flag on non-contrast CT

**The point of the project is the evaluation, not new models.** Use existing open models, then show how well they work on public labelled data, where they fail, and how they run as a service.

Working name: `open-ct-measure`. Rename it if you like, but don't use any company's name or product names.

---

## 0. Ground rules (read before starting)

- [ ] **Independent work.** Use only public code, data and model weights, and personal machines and accounts. Write the DICOM and service code from scratch.
- [ ] **Public data only**, and follow each dataset's license and citation rules (see section 2). Never commit images to git. Commit only case-ID lists, metrics and small figures.
- [ ] **No clinical claims.** Every output and the README say "research use only, not for diagnosis".
- [ ] **Report failures honestly.** A clear failure analysis is worth more than a high Dice score.
- [ ] Keep a `LOG.md`: one line per session with what you did, what broke and the decisions you made. It becomes the write-up.

---

## 1. Scope, deliverables and timeline

### Deliverables
1. GitHub repo with reproducible evaluation scripts and a Docker service
2. `RESULTS.md`: tables, charts and failure analysis for all three modules
3. `docs/`: intended use, risk table, model and validation card, data and licenses
4. A 2-minute demo video: send a study to Orthanc, get a report back, walk through one result and one failure

### Out of scope for v1
MRI, training new models, lesion tracking across time points, DICOM SR output, a web UI.

### Timeline (estimate, evenings and weekends)

| Phase | What | Effort | Output |
|---|---|---|---|
| 0 | Environment and model smoke tests | 1 session | 3 working model environments, `VERSIONS.md` |
| 1 | Data download and checks (start on day 1, runs in background) | 2 sessions | Data on disk, `DATA.md`, case manifests |
| 2 | Body composition evaluation | 3–4 sessions | `results/bodycomp/*` |
| 3 | Lesion and RECIST evaluation | 4–5 sessions | `results/lesions/*` |
| 4 | Organ measurements | 1–2 sessions | `results/organs/*` |
| 5 | Docker service (Orthanc → report) | 3 sessions | `docker compose up` demo |
| 6 | Intended use, risk and validation docs | 1 session | `docs/*.md` |
| 7 | Write-up, video, publish | 2 sessions | README, RESULTS.md, video |

**MVP if time runs short:** phases 0–3 plus a short RESULTS.md (about 2 weeks of evenings). The full plan is about 3 weeks.

---

## 2. Datasets

| Dataset | Used for | License | Notes |
|---|---|---|---|
| **SAROS** (TCIA) | Body composition ground truth | CC BY 4.0 | 900 CT series; labels for subcutaneous tissue, muscle, abdominal cavity and more. Only every 5th axial slice is annotated; other slices are 255 = ignore. The subcutaneous label **includes the skin**. CTs come from TCIA collections through their download script. |
| **DeepLesion** (NIH) | RECIST diameter ground truth | Check NIH's download page | 32,735 lesions with radiologist long and short axes. Very large; download only a few image zip parts plus `DL_info.csv`. |
| **LIDC-IDRI** (TCIA) | Reader-vs-reader disagreement on lung nodules | TCIA terms | Up to 4 radiologists outline each nodule. Large; use a subset of about 100–150 patients. Read it with `pylidc`. |
| **MSD Task03 Liver, Task09 Spleen** | Organ volume ground truth | Check (believed CC BY-SA 4.0) | Small and easy to download. |
| **ULS23** (optional) | 3D lesion masks, including 750 DeepLesion lesions | CC BY-NC-SA 4.0 | Lets you report Dice for lesions, not only diameters. |
| **Demo study** | End-to-end service demo | Same as its source | One full DICOM CT study from TCIA (e.g. one SAROS source study) |

### Phase 1 checklist
- [ ] Start the large downloads first (DeepLesion parts, LIDC subset, SAROS CTs). They can run while you do phase 0.
- [ ] `data/` is in `.gitignore` from the first commit.
- [ ] Write `docs/DATA.md`: source URL, version or date, license, citation, number of cases used, exclusions and why.
- [ ] Write a manifest CSV per dataset (`manifests/saros.csv` etc.) listing every case ID used and every exclusion with a reason code. Anyone should be able to rebuild your exact test set.
- [ ] **Alignment check before any metric:** overlay labels on images for 5 random cases per dataset and look at them. Orientation and spacing bugs are the most common cause of bad scores.
- [ ] **Leakage check:** read each model's paper or README for its training data. A test set the model was trained on doesn't count. Note what you found in `DATA.md`.

---

## 3. Repo layout

```
open-ct-measure/
  README.md  PLAN.md  LOG.md  LICENSE  pyproject.toml
  envs/                  # one environment file per model (see phase 0)
  manifests/             # case lists + exclusions (committed)
  data/                  # raw + interim data (gitignored)
  src/ctmeasure/
    io/                  # DICOM read, HU conversion, NIfTI, series selection
    bodycomp/            # L3 finder, model runners, tissue metrics
    lesions/             # DeepLesion + LIDC loaders, MedSAM runner, RECIST measurement
    organs/              # volume + HU stats, liver-fat flag
    report/              # JSON schema, PDF builder
    service/             # Orthanc listener, worker, audit manifest
  eval/                  # one script per experiment -> results/*.csv + figures
  results/               # metrics CSVs + figures (committed, small)
  docker/                # docker-compose.yml, Dockerfiles
  docs/                  # INTENDED_USE, RISKS, VALIDATION, DATA, VERSIONS
  tests/
```

---

## 4. Phase 0: environment

- [ ] **One environment per model** (`c2c`, `totalseg`, `medsam`), called from your code through subprocess or a thin wrapper. The models pin conflicting library versions; separate environments avoid that problem entirely.
- [ ] Shared tools environment: `pydicom`, `SimpleITK`, `nibabel`, `numpy`, `pandas`, `scikit-image`, `scipy`, `matplotlib`, `pylidc`, `pytest`, and a PDF library.
- [ ] GPU: use your own Colab, Kaggle or cloud GPU account. CPU works for smoke tests but is slow for 3D models.
- [ ] Install and smoke-test each model on one public CT:
  - **Comp2Comp**: `bin/C2C spine_muscle_adipose_tissue -i <dicom_folder>` (flag syntax differs between versions; follow the current GitHub README)
  - **TotalSegmentator**: `TotalSegmentator -i ct.nii.gz -o out/ --roi_subset vertebrae_L3 liver spleen --statistics`
  - **TotalSegmentator tissue types**: request the free non-commercial license, run `totalseg_set_license -l <key>`, then `--task tissue_types`
  - **MedSAM**: download `medsam_vit_b`, run the repo's tutorial notebook on one CT slice with a box
- [ ] Write `docs/VERSIONS.md`: git commit or package version, weights file name and SHA-256, Python and CUDA versions. Every result in RESULTS.md must trace back to these.

**Done when:** all three models produce a mask on the same test CT, and versions are recorded.

---

## 5. Phase 2: body composition

**Question:** how close are open body-composition models to radiologist labels at L3, and where do they fail?

### Steps
- [ ] **2.1 Load SAROS.** Convert to HU (RescaleSlope and RescaleIntercept) and check orientation and spacing against the label files.
- [ ] **2.2 Find L3.** Run TotalSegmentator with `--roi_subset vertebrae_L3` and take the axial slice through the middle of the L3 body.
- [ ] **2.3 Pick the evaluation slice.** Use the annotated SAROS slice (every 5th) nearest the L3 middle, as long as it's still inside the L3 body. Otherwise exclude the case with reason `NO_ANNOTATED_L3_SLICE`.
- [ ] **2.4 Run both models.**
  - Model A: Comp2Comp, using its 2D muscle and fat pipeline on the evaluation slice (check the README for the exact pipeline name and input format).
  - Model B: TotalSegmentator `tissue_types` (3D), then take the same slice. Check that `torso_fat` matches your visceral fat definition before you compare it.
- [ ] **2.5 Map labels.**
  - Muscle: SAROS muscle vs model skeletal muscle.
  - Subcutaneous fat: SAROS includes skin, so expect the models to read lower. Report it as-is, then again after removing a thin outer rim of about 2 mm from the label (a sensitivity check). Explain the difference in RESULTS.md.
  - Visceral fat: SAROS has no visceral-fat label. Build a proxy from SAROS abdominal-cavity pixels with HU between −190 and −30, and call it a proxy everywhere.
- [ ] **2.6 Metrics, per tissue, per model:**
  - Dice
  - Area in cm² = pixel count × spacing_x × spacing_y / 100
  - Bland–Altman: bias and 95% limits of agreement for area
  - Mean muscle HU difference (a muscle-quality marker)
  - 95% confidence intervals by bootstrapping over cases
- [ ] **2.7 Subgroups.**
  - Contrast vs non-contrast (DICOM `ContrastBolusAgent`, or Comp2Comp `contrast_phase`)
  - Slice thickness: ≤2 mm, 2–5 mm, >5 mm
  - Scanner manufacturer
  - Sex and age, if present
  - Mark any subgroup with n < 20 as too small to conclude anything.
- [ ] **2.8 Failure review.**
  - Sort cases by worst area error and look at the worst 20.
  - Tag each one: wrong vertebral level, arms in field of view, body cut off at the edge of the scan, metal artifact, ascites or edema, label error in the ground truth, or other.
  - Count the tags.
  - Make one figure with 6 examples.
- [ ] **2.9 Speed.** Seconds per case and peak memory, on GPU and CPU, for each model.

### Outputs
`results/bodycomp/metrics.csv`, `bland_altman_*.png`, `subgroups.csv`, `failures.csv`, `failure_gallery.png`

**Done when:** you have a table of Dice, bias and limits of agreement with confidence intervals for muscle, subcutaneous fat and the visceral-fat proxy, for both models, plus a counted failure list.

---

## 6. Phase 3: lesions and RECIST

**Questions:**
1. How close are automatic RECIST diameters to the radiologist's?
2. How often would measurement error alone change a RECIST call?
3. Is the model's disagreement with radiologists within their disagreement with each other?

### 3A. DeepLesion diameter agreement
- [ ] **3.1 Load the data.** Parse `DL_info.csv`.
  - Use the official test split and drop rows flagged as possibly noisy.
  - Images are 16-bit PNG; HU = pixel − 32768 (confirm in the dataset README).
  - In-plane spacing comes from the spacing column.
- [ ] **3.2 Ground truth.** Long and short axis in mm = pixel diameters × in-plane spacing.
- [ ] **3.3 Prompts. This is the main validity trap.** The dataset's bounding boxes are built from the RECIST endpoints, so a tight box gives the model the answer. Run three settings:
  - (a) **Dataset box**: an upper bound. Report it, but label it as leaking the answer.
  - (b) **Jittered box**: expand each side by a random 10–30% and shift the box slightly, with a fixed seed. This simulates a radiologist dragging a box. **This is your main result.**
  - (c) Optional: the ULS23 baseline model on lesion-centred volumes, for a 3D comparison.
- [ ] **3.4 Inference.**
  - Window the slice using the dataset's window column (or soft tissue, W400/L40; lung window for lung lesions).
  - Scale to the model's input size, run MedSAM and keep the largest connected component.
- [ ] **3.5 Measure.**
  - Long axis = maximum Feret diameter of the mask.
  - Short axis = longest diameter perpendicular to the long axis: rotate the mask so the long axis is horizontal, then take the tallest column.
  - **Unit-test this on synthetic shapes** (circles, ellipses and rotated rectangles with known answers) before using it on real data.
- [ ] **3.6 Metrics.**
  - Absolute error (mm) and relative error (%) for both axes
  - Bland–Altman
  - Breakdowns by lesion type (column available for the test split; check) and size: <10, 10–20, 20–50 and >50 mm
  - Optional: Dice on the 750 DeepLesion lesions that have ULS23 3D masks

### 3B. RECIST call simulation
- [ ] **3.7 Simulate a lesion that hasn't changed.**
  - Sample two errors (baseline and follow-up) from the observed relative-error distribution for the same type and size bin, and compute the apparent change.
  - Count how often it crosses:
    - **Progression** under RECIST 1.1: sum of diameters up ≥20% from the smallest earlier measurement **and** up ≥5 mm in absolute terms
    - **Partial response**: down ≥30% from baseline
  - Repeat for 1, 2, 3 and 5 target lesions, since errors partly cancel in the sum.
  - State the assumptions:
    - Errors at the two time points are treated as independent, which likely overstates how often the call flips.
    - The "ground truth" is a single radiologist's measurement, so it has its own noise.
  - Output: one chart of false-flip rate vs number of target lesions. This is the headline figure.

### 3C. LIDC-IDRI reader disagreement
- [ ] **3.8 Load the data.** Use `pylidc`: group annotations into nodules and keep nodules with at least 3 readers.
- [ ] **3.9 Pick the slice.** For each nodule, use the axial slice with the largest consensus area (`pylidc` consensus at 50%).
- [ ] **3.10 Compare readers.** Compute pairwise Dice and long-axis differences between readers.
- [ ] **3.11 Compare the model.** Run MedSAM with a jittered box from the consensus mask, using a lung window, and compute Dice and long-axis difference against each reader.
- [ ] **3.12 Plot.** Side-by-side box plots of reader vs reader and model vs reader. The claim to test: the model's disagreement sits within, or outside, the readers' own spread.

### Outputs
`results/lesions/diameter_metrics.csv`, `bland_altman_long_axis.png`, `error_by_size_type.png`, `recist_flip_simulation.png`, `lidc_reader_vs_model.png`

**Done when:** you have the error table by type and size, the flip-rate chart and the LIDC comparison chart, each with a 2–3 sentence interpretation.

---

## 7. Phase 4: organ measurements

- [ ] **4.1 Run the model.** TotalSegmentator with `--roi_subset liver spleen --statistics` gives volume and mean HU per organ.
- [ ] **4.2 Validate volumes** on MSD Liver and Spleen: Dice, volume % error and Bland–Altman. First confirm MSD wasn't in the model's training data.
- [ ] **4.3 Measure density robustly.** Shrink each organ mask by about 3 mm to avoid edges, and drop pixels outside the organ's plausible HU range (vessels, calcification).
- [ ] **4.4 Liver-fat flag.**
  - Run it **only on non-contrast CT** (use the phase check from 2.7).
  - Report liver HU, spleen HU and their difference.
  - Apply a published threshold and cite it (for example, unenhanced liver attenuation below 40 HU suggests moderate-to-severe fat).
  - There's no ground truth here, so present it as a measurement, not a validated diagnosis.

**Outputs:** `results/organs/volume_agreement.csv`, `bland_altman_volume.png`, one example report section.

---

## 8. Phase 5: the service

Goal: a fresh clone, `docker compose up`, send one study, get a report back. Write all of it from scratch.

- [ ] **5.1 Architecture.** Orthanc (Docker) receives the study, then a worker:
  1. Watches Orthanc's changes feed for stable studies
  2. Selects the series
  3. Runs the modules
  4. Builds the report
  5. Uploads an encapsulated-PDF DICOM back to Orthanc and saves the JSON
- [ ] **5.2 Series selection and refusals.** Accept only series that are:
  - CT and axial
  - Slice thickness ≤5 mm, with a minimum slice count
  - Soft-tissue kernel preferred

  Each module checks its own needs (e.g. L3 must be in the field of view). If a check fails, skip that module with an explicit reason code (`L3_NOT_IN_FOV`, `CONTRAST_PRESENT_NO_FAT_FLAG`, ...). Never fail silently.
- [ ] **5.3 Report (PDF and JSON).**
  - Values for each module, with QC overlay images (L3 tissue overlay; lesion with drawn axes)
  - Reason codes for skipped modules
  - Model versions
  - "Research use only" banner
- [ ] **5.4 JSON schema.** Version the schema (`schema_version`), use explicit units in every field name (`muscle_area_cm2`, `liver_volume_ml`) and give each module a `status` field.
- [ ] **5.5 Audit file.** For each run, write the input hashes, model versions with weight hashes, timings and output hash.
- [ ] **5.6 Performance.** Seconds per study per stage, on GPU and CPU. Convert to cost per 1,000 studies using a published hourly GPU price, and cite the price.
- [ ] **5.7 Tests.**
  - Unit tests: HU conversion, area and volume with spacing, RECIST measurement on synthetic shapes, series-selection rules, schema validation.
  - Integration test: one demo study end to end, run locally.
  - CI runs the unit tests only.
- [ ] **5.8 Demo script.** `make demo` sends the demo study to Orthanc (e.g. with dcmtk `storescu`) and prints where the report is.

**Done when:** someone else can clone the repo, run 2 commands and see a report.

---

## 9. Phase 6: intended use, risk and validation docs (one page each)

Write these *in the style of* ISO 14971 and IEC 62304, without claiming compliance.

- [ ] **`docs/INTENDED_USE.md`**: what it measures, input requirements, who the validation covers (and doesn't), and "not for diagnosis".
- [ ] **`docs/RISKS.md`**: a table with columns hazard → cause → effect → severity → control → evidence (a link to a test or result). About 8–10 rows:
  - Wrong vertebral level
  - Truncated field of view
  - Contrast changes HU
  - Wrong series selected
  - Spacing or units bug
  - Lesion box misplaced
  - Metal artifact
  - Results attached to the wrong patient or study
  - Model version drift
  - Pediatric scan
- [ ] **`docs/VALIDATION.md`**: datasets, metrics, subgroups, known failure modes and what you'd validate next with hospital data.
- [ ] Link each risk control to a test ID or a results file (traceability).

---

## 10. Phase 7: write-up and publish

- [ ] **README, first screen:**
  - One paragraph on what it is
  - **3 headline results with numbers** (e.g. muscle area bias ± limits of agreement; median long-axis error in mm; RECIST false-progression rate)
  - One figure
  - Quickstart
  - Link to limitations
- [ ] **RESULTS.md:** methods, tables, figures, failure analysis, assumptions, and "what I'd do next".
- [ ] **2-minute video:** send the study, show the report, show one good result and one failure, and explain why the failure happens.
- [ ] **Pre-publish checklist:**
  - [ ] No images or PHI in the repo; figures are allowed by each dataset's license, with attribution
  - [ ] Every number in the README matches a CSV in `results/`
  - [ ] Each results file is tagged with the commit and model versions that produced it
  - [ ] Licenses and citations listed for every dataset and model
  - [ ] No proprietary code, data or names anywhere

---

## 11. Risks to the plan

| Risk | Mitigation |
|---|---|
| Downloads are huge or slow | Start on day 1; use subsets (100–150 cases per dataset is enough for credible CIs) |
| Comp2Comp won't install | Drop to TotalSegmentator only for body composition; note it in the log |
| TotalSegmentator license delay | Use Comp2Comp first; add tissue_types when the key arrives |
| MedSAM does badly on small lesions | That's a finding: report it by size bin, and try ULS23 as the comparison |
| Time overrun | Ship the MVP (phases 0–3 plus RESULTS.md); add the service later |
| Orientation or spacing bugs | Visual overlay check (phase 1) before any metric; unit tests on spacing math |

---

## References

- Comp2Comp: https://github.com/stanfordmimi/comp2comp, paper https://arxiv.org/abs/2302.06568
- TotalSegmentator: https://github.com/wasserth/TotalSegmentator
- SAROS: https://pmc.ncbi.nlm.nih.gov/articles/PMC11087485
- TotalSegmentator vs SAROS body composition comparison: https://arxiv.org/html/2401.05294v2
- DeepLesion: https://pmc.ncbi.nlm.nih.gov/articles/PMC6052252, NIH release https://www.nih.gov/news-events/news-releases/nih-clinical-center-releases-dataset-32000-ct-images
- ULS23: https://arxiv.org/html/2406.05231v2, data https://zenodo.org/records/10035161
- MedSAM: https://github.com/bowang-lab/MedSAM
- LIDC-IDRI on TCIA, pylidc: https://pylidc.github.io
