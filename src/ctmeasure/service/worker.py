"""Watch Orthanc, measure every new CT study once, and send the report back.

    python -m ctmeasure.service.worker

Settings come from the environment: ORTHANC_URL, ORTHANC_USER, ORTHANC_PASSWORD, REPORTS (output
folder), BOXES (folder with <StudyInstanceUID>.json files). A study is measured again if its CT
images or its box file change. Uploading the report makes Orthanc announce the study once more;
its CT images are the same then, so it is not measured twice. A slow transfer can be announced
half-way: the study is measured again when the rest arrives, and the outdated report is removed.
"""

import hashlib
import json
import logging
import os
import re
import tempfile
import time
from pathlib import Path

import requests

from ctmeasure.service import models
from ctmeasure.service.orthanc import Orthanc
from ctmeasure.service.pipeline import measure_study

log = logging.getLogger("ctmeasure")
WAIT_S = 5
ATTEMPTS = 2


class Worker:
    def __init__(self, orthanc: Orthanc, reports: Path, boxes: Path, measure=measure_study):
        self.orthanc, self.reports, self.boxes, self.measure = orthanc, reports, boxes, measure
        self.path = reports / "state.json"
        reports.mkdir(parents=True, exist_ok=True)
        self.state = {"last": 0, "done": {}, "failed": {}, "reports": {}}
        if self.path.exists():
            self.state |= json.loads(self.path.read_text())

    def save(self) -> None:
        partial = self.path.with_suffix(".part")
        partial.write_text(json.dumps(self.state, indent=2))
        partial.replace(self.path)

    def handle(self, study: str) -> bool:
        """True if the study was measured now."""
        images = self.orthanc.ct_instances(study)
        if not images:
            log.info("%s has no CT images", study)
            return False
        uid = self.orthanc.study_uid(study)
        if not re.fullmatch(r"[0-9.]{1,64}", uid):  # it becomes a folder name
            raise ValueError("invalid StudyInstanceUID")
        box = self.boxes / f"{uid}.json"
        content = "\n".join(images).encode() + (box.read_bytes() if box.exists() else b"")
        key = hashlib.sha256(content).hexdigest()
        if self.state["done"].get(uid) == key:
            return False
        out = self.reports / uid
        out.mkdir(parents=True, exist_ok=True)
        for path in out.iterdir():  # files of an earlier run must not mix with this one
            path.unlink()
        with tempfile.TemporaryDirectory() as name:
            self.orthanc.download(study, Path(name))
            report = self.measure(Path(name), out, box if box.exists() else None)
        if report["study_instance_uid"] != uid:
            raise ValueError("the report belongs to another study")
        old = self.state["reports"].get(uid)  # only ever a report this worker uploaded
        self.state["reports"][uid] = self.orthanc.upload(out / "report.dcm")
        if old:
            self.orthanc.delete(old)
        self.state["done"][uid] = key
        self.state["failed"].pop(study, None)
        log.info("%s measured, report in %s", uid, out)
        return True

    def step(self) -> bool:
        """Handle one page of changes. True if there was nothing left to read."""
        studies, last, done = self.orthanc.stable_studies(self.state["last"])
        for study in studies:
            for attempt in range(1, ATTEMPTS + 1):
                try:
                    self.handle(study)
                    break
                except Exception as error:  # one bad study must not stop the queue
                    log.exception("%s failed, attempt %d", study, attempt)
                    self.state["failed"][study] = f"{type(error).__name__}: {error}"[:500]
            self.save()
        self.state["last"] = last
        self.save()
        return done


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    models.disable_usage_statistics()
    env = os.environ
    orthanc = Orthanc(env.get("ORTHANC_URL", "http://localhost:8042"),
                      env.get("ORTHANC_USER", ""), env.get("ORTHANC_PASSWORD", ""))  # fmt: skip
    worker = Worker(orthanc, Path(env.get("REPORTS", "reports")), Path(env.get("BOXES", "boxes")))
    log.info("watching %s", orthanc.url)
    while True:
        try:
            if worker.step():
                time.sleep(WAIT_S)
        except requests.RequestException as error:
            log.warning("Orthanc cannot be reached: %s", error)
            time.sleep(WAIT_S)


if __name__ == "__main__":
    main()
