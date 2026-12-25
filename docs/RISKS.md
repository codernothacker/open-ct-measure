# Risk table

> Research use only. Not for diagnosis.

This table borrows its layout from ISO 14971. **It does not claim compliance**, and no formal risk process was
followed. Severity is our own judgement of the harm if someone acted on a wrong result:
**low** (little effect), **medium** (a misleading measurement), **high** (could point to the wrong decision).

| ID | Hazard | Cause | Effect | Severity | Control | Evidence |
|---|---|---|---|---|---|---|
| R1 | Wrong vertebra level | L3 confused with L2 or L4, unusual spine | Muscle and fat measured at the wrong place | Medium | Checks on body height and on the gaps to L2 and L4; `L3_LEVEL_UNCLEAR`; picture in the report. **A spine numbered one level off throughout is not caught** | `tests/test_l3.py`, `tests/test_pipeline_rules.py`, `manifests/saros_l3.csv` |
| R2 | Part of the body is out of view | Short scan | Volume or area too small | Medium | `L3_NOT_IN_FOV`, `L3_CUT_OFF`, `ORGAN_CUT_OFF` | `tests/test_organs.py`, `tests/test_pipeline_rules.py` |
| R3 | Contrast changes the density | Contrast raises liver HU | Fatty liver hidden | High | No flag unless the aorta shows no contrast; `CONTRAST_PRESENT_NO_FAT_FLAG`, `CONTRAST_UNCLEAR_NO_FAT_FLAG` | `tests/test_organs.py`, `tests/test_subgroups.py`, `results/organs/liver_fat.csv` |
| R4 | Wrong series used | Scouts, coronal views or thick slices in the study | Meaningless values | High | Series rules; a reason code for each refused series; the chosen series is named in the report | `tests/test_series_selection.py` |
| R5 | Wrong size or density unit | Pixel spacing, slice gaps or HU scaling handled wrongly | All values wrong | High | Tests on shapes of known size; units in every field name; scans with missing slices refused | `tests/test_recist.py`, `tests/test_organs.py`, `tests/test_saros.py`, `tests/test_report.py` |
| R6 | Lesion box misplaced or too large | A person draws it badly | Wrong lesion size, false growth or shrinkage | High | `LESION_BOX_INVALID` for impossible boxes; picture with the box, outline and long axis. **A valid box that is too large is not caught, and the size will be wrong** | `tests/test_pipeline_rules.py`, `results/lesions/fixed_box.csv`, `results/lesions/recist_flips.csv` |
| R7 | Streaks, metal or noise | Implants, arms beside the body, low dose | Density wrong, arm counted as muscle | Medium | Organ edges and impossible HU values left out; pictures in the report. **There is no automatic check for artifacts** | `tests/test_organs.py`, `results/bodycomp/failures.csv` |
| R8 | Result attached to the wrong patient or study | Mix-up while uploading | Someone reads another patient's result | High | The report copies the patient and study IDs from the source scan; the audit file stores input and output hashes | `tests/test_orthanc.py`, `tests/test_pipeline_rules.py` |
| R9 | A model changes without notice | New package or weights | Results can't be compared or traced | Medium | Versions are pinned; the audit file stores the hash of the weights | `docs/VERSIONS.md`, `tests/test_report.py` |
| R10 | Scan of a child | The models were tested on adults | Unknown error | High | `UNDER_18`. **If the scan has no age, this can't be checked** | `tests/test_series_selection.py` |
| R11 | Module fails silently | Crash or missing file | A gap is read as "normal" | Medium | Every module has a status; `MODULE_FAILED` | `tests/test_pipeline_rules.py`, `tests/test_report.py` |
| R12 | Used for diagnosis | Report looks official | Decision based on an unvalidated number | High | "Research use only" on every page and in the JSON | `tests/test_report.py`, [INTENDED_USE.md](INTENDED_USE.md) |

## Risks that remain

The controls in **bold** have a gap. The most important one is R6: MedSAM largely returns the size of the box
it is given. A person has to check every picture, and the results should not be used for care.
