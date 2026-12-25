import os
import time

import pytest

from ctmeasure.service import models


@pytest.fixture
def fake_env(tmp_path, monkeypatch):
    folder = tmp_path / "envs/fake/.venv/bin"
    folder.mkdir(parents=True)
    (folder / "sh").symlink_to("/bin/sh")
    monkeypatch.setattr(models, "HOME", tmp_path)
    return tmp_path


def test_output_comes_back(fake_env):
    assert models.run("fake", "sh", "-c", "echo hello") == "hello\n"


def test_failure_carries_the_model_output(fake_env):
    with pytest.raises(RuntimeError, match="no such organ"):
        models.run("fake", "sh", "-c", "echo no such organ >&2; exit 3")


def test_killed_model_is_reported_at_once_and_helpers_are_stopped(fake_env):
    pid_file = fake_env / "helper"
    start = time.time()
    with pytest.raises(RuntimeError, match="out of memory"):
        models.run("fake", "sh", "-c", f"sleep 30 & echo $! > {pid_file}; kill -9 $$")
    assert time.time() - start < 10
    time.sleep(0.5)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)
