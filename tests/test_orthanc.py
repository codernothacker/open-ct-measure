"""The worker against a pretend Orthanc."""

import json

import pytest

from ctmeasure.service.worker import Worker


class FakeOrthanc:
    def __init__(self):
        self.images = {"s1": ["a", "b"]}
        self.changes = ["s1"]
        self.uploads, self.stored = [], []

    def stable_studies(self, since):
        return self.changes[since:], len(self.changes), True

    def study_uid(self, study):
        return {"s1": "1.2.3", "s2": "1.2.4", "evil": "../../x"}[study]

    def ct_instances(self, study):
        return self.images.get(study, [])

    def download(self, study, folder):
        (folder / "one.dcm").write_bytes(b"x")

    def upload(self, path):
        self.uploads.append(path)
        self.changes.append("s1")  # as Orthanc does when the report arrives
        self.stored.append(f"report-{len(self.uploads)}")
        return self.stored[-1]

    def delete(self, instance):
        self.stored.remove(instance)


@pytest.fixture
def setup(tmp_path):
    calls = []

    def measure(folder, out, boxes):
        calls.append(boxes)
        (out / "report.dcm").write_bytes(b"r")
        return {"study_instance_uid": out.name}

    orthanc = FakeOrthanc()
    make = lambda measure=measure: Worker(orthanc, tmp_path / "out", tmp_path / "boxes", measure)  # noqa: E731
    return orthanc, make, calls, tmp_path


def test_own_report_does_not_start_a_loop(setup):
    orthanc, make, calls, _ = setup
    worker = make()
    for _ in range(4):
        worker.step()
    assert len(calls) == 1 and len(orthanc.uploads) == 1


def test_restart_does_not_repeat_work(setup):
    _, make, calls, _ = setup
    make().step()
    make().step()
    assert len(calls) == 1


def test_new_images_or_a_box_are_measured_again(setup):
    orthanc, make, calls, tmp_path = setup
    worker = make()
    worker.step()
    orthanc.images["s1"].append("c")
    worker.step()
    assert calls == [None, None]
    assert orthanc.stored == ["report-2"]  # the outdated report is gone
    (tmp_path / "boxes").mkdir()
    (tmp_path / "boxes/1.2.3.json").write_text("{}")
    worker.step()
    assert len(calls) == 3 and calls[-1].name == "1.2.3.json"


def test_failure_is_recorded_and_queue_goes_on(setup):
    orthanc, make, calls, tmp_path = setup

    def measure(folder, out, boxes):
        calls.append(out.name)
        if out.name == "1.2.3":
            raise RuntimeError("broken")
        (out / "report.dcm").write_bytes(b"r")
        return {"study_instance_uid": out.name}

    orthanc.images["s2"], orthanc.changes = ["d"], ["s1", "s2"]
    make(measure).step()
    state = json.loads((tmp_path / "out/state.json").read_text())
    assert calls == ["1.2.3", "1.2.3", "1.2.4"]
    assert "broken" in state["failed"]["s1"] and "1.2.4" in state["done"]


def test_report_of_another_study_is_never_uploaded(setup):
    orthanc, make, _, _ = setup
    make(lambda folder, out, boxes: {"study_instance_uid": "9.9"}).step()
    assert orthanc.uploads == []


def test_strange_uid_cannot_leave_the_folder(setup):
    orthanc, make, calls, _ = setup
    orthanc.images["evil"], orthanc.changes = ["a"], ["evil"]
    make().step()
    assert calls == []
