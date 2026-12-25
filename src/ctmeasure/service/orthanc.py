"""The few Orthanc REST calls the worker needs."""

import io
import zipfile
from pathlib import Path

import requests

TIMEOUT = 300


class Orthanc:
    def __init__(self, url: str, user: str = "", password: str = ""):
        self.url, self.session = url.rstrip("/"), requests.Session()
        if user:
            self.session.auth = (user, password)

    def _get(self, path: str, **params) -> requests.Response:
        response = self.session.get(self.url + path, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        return response

    def stable_studies(self, since: int) -> tuple[list[str], int, bool]:
        """(studies that stopped receiving images, last change number, nothing left to read)."""
        page = self._get("/changes", since=since, limit=100).json()
        studies = [c["ID"] for c in page["Changes"] if c["ChangeType"] == "StableStudy"]
        return list(dict.fromkeys(studies)), page["Last"], page["Done"]

    def study_uid(self, study: str) -> str:
        return self._get(f"/studies/{study}").json()["MainDicomTags"]["StudyInstanceUID"]

    def ct_instances(self, study: str) -> list[str]:
        """Ids of the CT images, sorted. Our own report is not one, so it changes nothing here."""
        found = []
        for series in self._get(f"/studies/{study}/series").json():
            if series["MainDicomTags"].get("Modality") == "CT":
                found += series["Instances"]
        return sorted(found)

    def download(self, study: str, folder: Path) -> None:
        archive = zipfile.ZipFile(io.BytesIO(self._get(f"/studies/{study}/archive").content))
        # Names inside the archive come from the scan's headers, so they are not used.
        for number, item in enumerate(i for i in archive.infolist() if not i.is_dir()):
            (folder / f"{number:06d}.dcm").write_bytes(archive.read(item))

    def upload(self, path: Path) -> str:
        response = self.session.post(self.url + "/instances", data=path.read_bytes(),
                                     timeout=TIMEOUT)  # fmt: skip
        response.raise_for_status()
        return response.json()["ID"]

    def delete(self, instance: str) -> None:
        """Remove one file. Fine if it is already gone."""
        response = self.session.delete(f"{self.url}/instances/{instance}", timeout=TIMEOUT)
        if response.status_code != 404:
            response.raise_for_status()
