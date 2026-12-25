"""What went in, what ran and what came out, so a result can be traced and repeated."""

import datetime
import json
from pathlib import Path

from ctmeasure.service import models


def write(out: Path, inputs: list[Path], boxes: Path | None, seconds: dict) -> Path:
    outputs = [p for p in sorted(out.iterdir()) if p.is_file() and p.name != "audit.json"]
    record = {
        "finished_utc": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "device": models.DEVICE,
        "models": {
            name: {"version": version, "weights_sha256": models.weight_hashes(name)}
            for name, version in models.VERSIONS.items()
        },
        "seconds": seconds,
        "inputs_sha256": {p.name: models.sha256(p) for p in sorted(inputs)},
        "boxes_sha256": models.sha256(boxes) if boxes and boxes.exists() else None,
        "outputs_sha256": {p.name: models.sha256(p) for p in outputs},
    }
    path = out / "audit.json"
    path.write_text(json.dumps(record, indent=2))
    return path
