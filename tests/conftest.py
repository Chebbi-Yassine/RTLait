import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtlait.data.loader import load_dataset  # noqa: E402


@pytest.fixture(scope="session")
def petit():
    return load_dataset(ROOT / "data" / "sample" / "petit")


@pytest.fixture(scope="session")
def moyen():
    return load_dataset(ROOT / "data" / "sample" / "moyen")
