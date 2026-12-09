import os
from pathlib import Path

import pytest

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("SSP_ROOT", str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="session")
def learned():
    """One dev store and its month of logs; built once, it takes a few seconds."""
    from ssp.lab.run import learn

    return learn("dev", 0)
