"""Subgroups for the body composition results, from scan headers and the case list."""

import re

MIN_CASES = 20  # fewer than this is too small to conclude anything

IODINE = r"OMNI|IOHEX|ISOVU|IOPAM|OPTI|IOVERS|VISI|IODIX|ULTRAV|IOPROM|OXILAN|XENETIX|IOMER|IMERON"
ENHANCED = r"ARTER|VENOUS|PORTAL|NEPHRO|ENHANCED|\bC\+|POST.?CONTRAST|WITH CONTRAST"
PLAIN = r"NATIVE|NON.?ENH|NON.?CON|UNENHANCED|WITHOUT|\bW/?O\b|\bC-"


def contrast(agent: str, series: str) -> str:
    """ "yes", "no" or "not recorded". An empty header does not mean there was no contrast.

    Oral agents alone (water, barium) say nothing about contrast in the blood.
    """
    agent, series = agent.upper(), series.upper()
    if re.search(PLAIN, series):
        return "no"
    if agent == "APPLIED" or re.search(IODINE, agent) or re.search(ENHANCED, series):
        return "yes"
    return "not recorded"


def contrast_from_aorta(hu: float) -> str:
    """ "yes", "no" or "unclear" from the median HU of the aorta.

    Blood without contrast is about 30 to 60 HU. Values from 70 to 100 can be late or weak
    contrast, or noise, so they are left undecided.
    """
    if not hu == hu:  # NaN: aorta not found
        return "unclear"
    return "no" if hu < 70 else "yes" if hu >= 100 else "unclear"


def thickness_bin(mm: float) -> str:
    if not mm > 0:
        return "not recorded"
    return "<=2 mm" if mm <= 2 else "2-5 mm" if mm <= 5 else ">5 mm"


def maker(name: str) -> str:
    for known in ("SIEMENS", "GE", "PHILIPS", "TOSHIBA", "CANON"):
        if re.match(rf"{known}\b", name.upper()):
            return {"SIEMENS": "Siemens", "GE": "GE"}.get(known, "Other")
    return "Other" if name.strip() else "not recorded"


def age_bin(age: str) -> str:
    """From a DICOM age such as 062Y."""
    match = re.fullmatch(r"(\d{3})Y", age.strip())
    if not match:
        return "not recorded"
    years = int(match[1])
    return "<50" if years < 50 else "50-69" if years < 70 else ">=70"
