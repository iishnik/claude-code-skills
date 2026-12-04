import importlib.util
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parent.parent / "skills"


def load(rel: str):
    path = SKILLS / rel
    spec = importlib.util.spec_from_file_location(path.stem + "_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def ledger():
    return load("approval-ledger/ledger.py")

