"""Smoke test: the package and every subpackage import."""

import importlib

import pytest

SUBPACKAGES = ["io", "bodycomp", "lesions", "organs", "report", "service"]


def test_package_imports():
    import ctmeasure

    assert ctmeasure.__version__


@pytest.mark.parametrize("name", SUBPACKAGES)
def test_subpackage_imports(name):
    importlib.import_module(f"ctmeasure.{name}")
