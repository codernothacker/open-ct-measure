# Versions

Every result must trace back to this file. Exact package versions are in each `envs/*/uv.lock`.

| Model | Code | Python | Key packages |
|---|---|---|---|
| Comp2Comp | commit `fa617e2d0d2d02f59c7d8322e4ffc5375213eb7b` | 3.11.9 | tensorflow(-macos) 2.12.0, numpy 1.23.5 |
| TotalSegmentator | PyPI 2.18.0 | 3.12.12 | torch 2.16.0, nnunetv2 2.9.2 |
| MedSAM | segment-anything commit `dca509fe793f601edb92606367a655c15ac00fdf` + MedSAM weights | 3.12.12 | torch 2.16.0 |

Machine: Apple M4, 16 GB, macOS 26.6.2, no CUDA. TotalSegmentator and MedSAM ran on `mps`.

## Weights (SHA-256)

| File | Source | SHA-256 |
|---|---|---|
| `stanford_v0.0.1.h5` | Hugging Face `stanfordmimi/stanford_abct_v0.0.1` | `5b49c0f215865476ac6e4511e582fd48d3d6216a7c49c2b996ba216bf6f9e29f` |
| `medsam_vit_b.pth` | Zenodo record 10689643 | `34b34b78c1d18cb8c6bf84cf9c00e135d6d6c965699f3c0e31ef1bc9dcb5be74` |
| TotalSegmentator 291 (organs) | downloaded by the package | `98c429f89fd9b3b08890fbb2b4c08c365ad4655fdcadb45efaa29380129fd890` |
| TotalSegmentator 292 (vertebrae) | downloaded by the package | `7022f71829ef00aa14d790a7667bc18eb1691f2fe5b0a38c475862abc84c2457` |
| TotalSegmentator 293 (aorta and other vessels) | downloaded by the package | `189010ac67fec3f1704df7547306d0067eabaaf620e0a46a1bdd183afa0800e4` |
| TotalSegmentator 297 (3 mm, `--fast`, aorta only) | downloaded by the package | `1e38e40356adc2706a662e365405a97f862d62a7da65f6bf81d025aee1b979ac` |
| TotalSegmentator 298 (6 mm crop) | downloaded by the package | `3489323a4b759506ab46b489eb78b72142f2143aea6e6d828604d754bd7a9270` |
| TotalSegmentator 481 (`tissue_types`) | downloaded by the package, licensed | `db8e662244716fc61d62cca56a164780c46ecc0bf9e255ec3a62336f6910b553` |
| TotalSegmentator 305 (`vertebrae_body`) | downloaded by the package, open license | `dfa728d147ef64c531be3eea21ef06c8bd1bedeba8d33146ac3bd7a03c73d968` |

## Service

| Part | Version |
|---|---|
| Orthanc | Docker image `orthancteam/orthanc:26.12.0` |
| Worker | `docker/Dockerfile`: the same model versions as above, with PyTorch 2.16.0 for CPU |

## Notes

- **Comp2Comp model choice.** v0.0.1 (2D Keras) is used here. Comp2Comp's end-to-end spine
  pipeline defaults to v0.0.2 (nnU-Net). Say which one in every result.
- **Comp2Comp channel order.** At this commit `post_process()` does not select tissue channels for
  v0.0.1, so "muscle" would be channel 0, which is background. `envs/c2c/run.py` selects them.
- **Comp2Comp HU.** Its DICOM reader ignores `RescaleSlope`. We pass in HU instead.
- **TotalSegmentator usage statistics** are on by default. `eval/smoke_test.py` turns them off
  through `weights/totalseg/config.json`; set `TOTALSEG_HOME_DIR` to that folder for manual runs.
- **TotalSegmentator `tissue_types`** needs a free non-commercial license, set with
  `totalseg_set_license`. The key stays in the gitignored config; never commit it.

## Smoke test

Pancreas-CT (TCIA, CC BY 3.0) cases PANCREAS_0002 and PANCREAS_0080, from the NCI Imaging Data
Commons S3 bucket. `uv run python eval/smoke_test.py data/smoke/<case>`. Not an accuracy evaluation.
