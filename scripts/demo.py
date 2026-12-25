"""Send one public CT scan to Orthanc, wait for the report and print where it is.

    make demo

The scan is SAROS case_711, a CT without contrast from ACRIN-FLT-Breast (TCIA, CC BY 3.0),
fetched from the NCI Imaging Data Commons. The box in the demo is around the spleen. It is not a
lesion: it only shows how a box is passed in.
"""

import argparse
import json
import os
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from ctmeasure.service.orthanc import Orthanc

BUCKET = "https://idc-open-data.s3.amazonaws.com"
SERIES = "b59ae1cd-eee3-4cad-a165-ff88bd58c158"
STUDY = "1.3.6.1.4.1.14519.5.2.1.7009.2401.226276578303996662733239819106"
BOX = {
    "id": "demo box around the spleen, not a lesion",
    "sop_instance_uid": "1.3.6.1.4.1.14519.5.2.1.7009.2401.193695129683954423465188223089",
    "box_px": [305, 271, 413, 366],
}
COUNT = 215


def fetch(url: str, **params) -> bytes:
    for attempt in range(4):
        try:
            response = requests.get(url, params=params, timeout=60)
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=3600, help="seconds to wait")
    args = parser.parse_args()
    env = os.environ
    reports, boxes = Path(env.get("REPORTS", "reports")), Path(env.get("BOXES", "boxes"))
    orthanc = Orthanc(env.get("ORTHANC_URL", "http://localhost:8042"),
                      env.get("ORTHANC_USER", ""), env.get("ORTHANC_PASSWORD", ""))  # fmt: skip
    (boxes / f"{STUDY}.json").write_text(json.dumps({"lesions": [BOX]}, indent=2))

    page = ET.fromstring(fetch(f"{BUCKET}/", **{"list-type": "2", "prefix": f"{SERIES}/"}))
    keys = [e.text for e in page.iter() if e.tag.endswith("}Key")]
    if len(keys) != COUNT:
        raise SystemExit(f"expected {COUNT} images, the source lists {len(keys)}")
    print(f"downloading {COUNT} images (113 MB)", flush=True)
    with ThreadPoolExecutor(8) as pool:
        images = list(pool.map(lambda key: fetch(f"{BUCKET}/{key}"), keys))
    folder, start = reports / STUDY, time.time()
    for image in images:
        response = orthanc.session.post(f"{orthanc.url}/instances", data=image, timeout=300)
        response.raise_for_status()
    print("sent to Orthanc. Measuring takes several minutes on a CPU", flush=True)
    while time.time() - start < args.timeout:
        # The audit file is written last. An interrupted earlier try may have left a report on
        # only some of the images, so the number of images is checked.
        if (folder / "audit.json").exists():
            audit = json.loads((folder / "audit.json").read_text())
            if len(audit["inputs_sha256"]) == COUNT:
                report = json.loads((folder / "report.json").read_text())
                for name, module in report["modules"].items():
                    print(f"{name}: {module['status']} {' '.join(module['reasons'])}")
                print(f"\nreport: reports/{STUDY}/report.pdf")
                print(f"measured in {audit['seconds']['total']:.0f} s")
                print("It is also in Orthanc, next to the scan: http://localhost:8042")
                return
        time.sleep(3)
    raise SystemExit("no report yet. See: docker compose -f docker/docker-compose.yml logs worker")


if __name__ == "__main__":
    main()
