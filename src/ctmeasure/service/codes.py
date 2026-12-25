"""Every reason the service can give for not reporting something."""

REASONS = {
    "NOT_CT": "The series is not CT.",
    "NOT_AXIAL": "The slices are not axial, or the series is a scout or reformat.",
    "SLICES_TOO_THICK": "Slices are thicker or further apart than 5 mm.",
    "TOO_FEW_SLICES": "The series has too few slices.",
    "MISSING_SLICES": "Slices are missing, or two share one position.",
    "UNDER_18": "The recorded age is under 18. None of the validation covers children.",
    "NO_SUITABLE_SERIES": "No series in the study passed the checks.",
    "L3_NOT_IN_FOV": "The third lumbar vertebra was not found in the scan.",
    "L3_CUT_OFF": "The third lumbar vertebra reaches the end of the scan.",
    "L3_LEVEL_UNCLEAR": "The vertebra labels around L3 are not plausible.",
    "ORGAN_NOT_FOUND": "The organ was not found, or too little of it for a density.",
    "ORGAN_CUT_OFF": "The organ reaches the end of the scan, so its volume is not given.",
    "CONTRAST_PRESENT_NO_FAT_FLAG": "The aorta shows contrast, which hides liver fat.",
    "CONTRAST_UNCLEAR_NO_FAT_FLAG": "It is unclear if the scan has contrast.",
    "NO_LESION_BOX": "Nobody supplied a box around a lesion.",
    "LESION_BOX_INVALID": "The box does not fit an image of this study.",
    "MODULE_FAILED": "The module stopped with an error. See the log.",
}


class Skip(Exception):
    """A module cannot give a value, for a known reason."""

    def __init__(self, code: str, detail: str = ""):
        assert code in REASONS
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail
