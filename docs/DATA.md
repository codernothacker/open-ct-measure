# Data

No images are committed. `manifests/` lists every case, so the test set can be rebuilt.

## SAROS (body composition)

| | |
|---|---|
| Source | https://doi.org/10.25737/SZ96-ZG60 (TCIA) |
| Labels | Version 2, 2024-03-07. It fixes bones labelled as muscle in 91 cases. CC BY 4.0 |
| Case list | `Segmentation-Info_09-29-2023.csv`, CC BY 4.0 |
| CTs | NCI Imaging Data Commons public S3 buckets, located with `idc-index-data` 26.0.0. Same SeriesInstanceUIDs as TCIA |
| CT licenses | CC BY 3.0 or CC BY 4.0, per case in the manifest |

SHA-256:

- labels zip: `b509ff70fa69673b0697dac711a92b0e04476780feadf089927a7c8fcd7037e5`
- case list: `66d932459fbb9c294fcd1322ae55b7609d302909d342658de4f641acfe96a92e`

### Rebuild

Put the labels zip and case list in `data/saros/download/`, unzip the labels into
`data/saros/labels/`, and copy `idc_index.parquet` from the `idc-index-data` 26.0.0 wheel to
`data/idc/idc_index_26.0.0.parquet`. Then:

```bash
uv run python eval/make_saros_manifest.py
uv run python eval/download_saros.py
uv run python eval/check_saros_alignment.py
```

### Cases

`manifests/saros.csv` has all 900 cases. The first matching reason is recorded.

| Code | Cases | Why |
|---|---|---|
| `RESTRICTED_ACCESS` | 174 | Needs a signed data agreement; not in the public buckets |
| `NONCOMMERCIAL_LICENSE` | 76 | CC BY-NC source collection |
| `CORRUPT_HU` | 3 | Impossible HU values, listed in the SAROS README |
| `THORAX_SCAN` | 226 | Chest scan, L3 not covered |
| eligible | 421 | |

166 cases (23.0 GB) are selected: one scan per patient and at most 20 patients per source
collection, drawn with seed 0. Without the cap, kidney tumour scans (C4KC-KiTS) would be about 40%
of the set. Phase 2 will exclude more cases once L3 is located.

### Limits

- **Few slices.** Labels are on a 5 mm grid with every fifth slice annotated, so annotated slices
  are 25 mm apart: about one per L3, sometimes none.
- **CTs are resampled to 5 mm** (linear, same method as the SAROS authors) to match the labels.
- **Sex is unbalanced** in the sample (108 female, 58 male), because of breast and uterine
  cancer collections.
- **Scanner is unknown for 29 cases**; 88 are Siemens, 41 GE and only 8 others. Toshiba and
  Philips are too few for subgroup conclusions.
- **Subcutaneous tissue includes skin**, and there is no visceral fat label.
- Version 2 lacks `body-parts` files for 91 chest cases. None are in our sample.

### Was any model trained on it?

| Model | Training data | Overlap |
|---|---|---|
| Comp2Comp `stanford_v0.0.1` | L3 slices from Stanford (arXiv 2302.06568 and its reference 28) | None known |
| TotalSegmentator 2.18.0 | University Hospital Basel, plus about 400 v2 scans from unnamed "other institutions" that were not published | None known, but the added scans can't be checked |

Earlier work compared TotalSegmentator with an internal tool on all of SAROS
(arXiv 2401.05294), with a muscle Dice of 83.2 over whole scans. That is a useful sanity check,
but not the same measurement as ours at L3.

### Citation

Koitka S, Baldini G, Kroll L, et al. SAROS: A dataset for whole-body region and organ segmentation
in CT imaging. Sci Data (2024). https://doi.org/10.1038/s41597-024-03337-6

Clark K, et al. The Cancer Imaging Archive (TCIA). J Digit Imaging 26 (2013).
https://doi.org/10.1007/s10278-013-9622-7

Each source collection also has its own citation; add these before publishing.

## Pancreas-CT (smoke test only)

Cases PANCREAS_0002 and PANCREAS_0080, CC BY 3.0. https://doi.org/10.7937/K9/TCIA.2016.tNB1kqBU

## Phase 3 plan: lesions (checked 2026-12-23, downloaded 2026-12-24)

| Dataset | License | Full size | What we need |
|---|---|---|---|
| DeepLesion | "The usage of the data set is unrestricted" (NIH FAQ, question 7) | 238 GB | Key slices of the test split: 4,817 images, about 1 GB |
| LIDC-IDRI | CC BY 3.0 (NCI Imaging Data Commons index) | 128 GB of CT, 1,010 patients | One slice per nodule for 125 patients; the readers' outlines come with pylidc |
| ULS23 part 1 (optional) | CC BY-NC-SA 4.0 (Zenodo 10035161) | 15.9 GB | All of it, since the archive is split; non-commercial |

- **DeepLesion test split:** 4,927 lesions, 4,912 after dropping those flagged as possibly noisy, from
  663 patients. By long axis: 786 up to 10 mm, 1,828 of 10 to 20, 1,825 of 20 to 50, 473 above 50.
  Lesion types are labelled in this split.
- **DeepLesion source:** NIH shares it as large zip files. A third-party copy on Hugging Face
  (`farrell236/DeepLesion`, branch `Images_png`) serves single images, which avoids the 238 GB. The
  copy states CC BY-SA 4.0, which is not NIH's wording. Checked 2026-12-24: 40 test images,
  5 from each of 8 of NIH's 56 zip files, are identical pixel for pixel.
- **LIDC-IDRI source:** NCI's public S3 buckets, like SAROS.

**Was MedSAM trained on them?** Its paper lists its CT training sets (Supplementary Table 1, Nature
Communications 2024, 10.1038/s41467-024-44824-z). Neither DeepLesion nor LIDC-IDRI is among them.
One risk remains: the list includes the CT Lymph Nodes collection (176 scans), which comes from the
NIH Clinical Center, as DeepLesion does. Some patients could be in both, and this can't be checked
from public data. Report DeepLesion results with and without its lymph node types (mediastinum and
abdomen) as a sensitivity check.

## Phase 4: organs (Medical Segmentation Decathlon)

| Dataset | License | Full size | What we use |
|---|---|---|---|
| MSD Task03 Liver | CC BY-SA 4.0 | 29 GB, 131 labelled scans | 40 labelled scans, drawn at random with a fixed seed |
| MSD Task09 Spleen | CC BY-SA 4.0 | 1.6 GB, 41 labelled scans | All 41 |

- **Source:** the public AWS bucket `msd-for-monai`. `eval/download_msd.py` reads single scans out of
  the archives; `manifests/msd.csv` lists every labelled scan and where it sits.
- **Labels:** liver and tumours by radiologists (from the LiTS challenge, several sites); spleen
  semi-automatic, then adjusted by an abdominal radiologist (Memorial Sloan Kettering).
- **All scans are portal venous phase**, so they cannot be used for the liver-fat flag.

**Was TotalSegmentator trained on it?** Not that we can find, but it can't be excluded. The paper
(arXiv 2208.05868) says its training CTs came from University Hospital Basel. Public models made first
drafts of some labels (Supplement S2); for liver and spleen that was a model trained on BTCV, not
MSD. Version 2, which we use, added scans that were not published, and their source is not stated.

**Citation:** Antonelli M, et al. The Medical Segmentation Decathlon. Nat Commun 13, 4128 (2022).
https://doi.org/10.1038/s41467-022-30695-9
