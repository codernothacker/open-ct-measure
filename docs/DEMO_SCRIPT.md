# Two-minute demo video: script

> Research use only. Not for diagnosis.

Before recording: run `make weights` and `make up`. Measuring the scan takes several minutes, so run
`make demo` once first and cut the wait out of the video. Say in the video that you cut it.

| Time | Show | Say |
|---|---|---|
| 0:00 | README, first screen | "This measures muscle, fat, liver, spleen and lesions on CT scans with open models. The main part is testing how good those models are. It is for research only." |
| 0:15 | Terminal: `make demo` | "I send one public CT scan to Orthanc, an open imaging server. The worker sees it and starts. I cut the wait here." |
| 0:30 | `report.pdf`, L3 picture | "It found the third lumbar vertebra and coloured the muscle and fat, so a person can check them." |
| 0:45 | `report.pdf`, liver and spleen | "The liver reads about 22 HU, below the published cutoff of 40. The flag only appears because the aorta shows no contrast. Nobody has checked how accurate this flag is." |
| 1:00 | `report.json`, then `audit.json` | "Every value has its unit in the name. Anything skipped has a reason. The audit file holds hashes of the scan, the weights and the report." |
| 1:15 | Muscle chart in RESULTS.md | "A good result: on 148 scans, Comp2Comp overlaps the expert's muscle outline at 0.96, once the fat inside muscle is left out on both sides." |
| 1:30 | `results/lesions/fixed_box.png` | "A failure: with the same 50 mm box around every lesion, MedSAM is 20 mm off on average. Always guessing the typical size is 13 mm off." |
| 1:45 | Same chart, 100 mm panel | "The reason: the model mostly fills the box it is given. Its good numbers come from boxes that already fit the lesion." |
| 1:55 | Limits in `docs/VALIDATION.md` | "The limits are all written down here. Thank you." |

The demo scan comes from ACRIN-FLT-Breast (TCIA, CC BY 3.0). Name the source in the video description.
