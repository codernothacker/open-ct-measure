# Intended use

> Research use only. Not for diagnosis.

This page follows the style of medical software documents. **It is not a claim that the software meets any
standard or regulation.** It has not been cleared or approved by any authority.

## What it does

It takes a CT study and returns these measurements, with pictures to check them:

| Module | Measures | Model |
|---|---|---|
| Body composition | Areas of muscle, fat under the skin and visceral fat on one slice at L3; muscle density | Comp2Comp v0.0.1; TotalSegmentator finds L3 |
| Organs | Volume and density of the liver and spleen; a flag if a liver without contrast reads below 40 HU | TotalSegmentator |
| Lesion | Long and short axis of a lesion, **only if a person supplies a box** | MedSAM |

## Who it is for

Researchers and engineers who study CT measurements and can check each result against the pictures.

## What it is not for

- Diagnosis, treatment decisions, or deciding if a cancer has grown or shrunk
- Finding lesions, or measuring them without a box that fits closely
- Diagnosing fatty liver: the flag is a density reading and has not been validated
- Children: scans marked as under 18 are refused
- MRI, PET or other kinds of scan
- Any use without a person checking the result

## Input it needs

| Need | If not met |
|---|---|
| A CT series | `NOT_CT` |
| Axial slices | `NOT_AXIAL` |
| Slices up to 5 mm thick | `SLICES_TOO_THICK` |
| Enough slices, with none missing | `TOO_FEW_SLICES`, `MISSING_SLICES` |
| Patient aged 18 or over. A placeholder age of 0 is refused too; a scan with no age or birth date is accepted | `UNDER_18` |
| At least one suitable series | `NO_SUITABLE_SERIES` |
| L3 fully in view, with a clear level | `L3_NOT_IN_FOV`, `L3_CUT_OFF`, `L3_LEVEL_UNCLEAR` |
| The whole organ in view, for its volume | `ORGAN_CUT_OFF`, `ORGAN_NOT_FOUND` |
| No contrast, for the liver-fat flag | `CONTRAST_PRESENT_NO_FAT_FLAG`, `CONTRAST_UNCLEAR_NO_FAT_FLAG` |
| A valid box, for a lesion | `NO_LESION_BOX`, `LESION_BOX_INVALID` |

If a module breaks for another reason, the report says `MODULE_FAILED`. A module that can't run is never
left out silently.

## Who the tests cover

Adults in public research collections, mostly people with cancer. See
[VALIDATION.md](VALIDATION.md) for the numbers and gaps.

## What the user must do

1. Look at the pictures in the report. Check the L3 level and the outlines.
2. Check that the report belongs to the right patient and study.
3. Draw lesion boxes close to the lesion. MedSAM largely follows the box.
4. Do not compare results from different software versions.
