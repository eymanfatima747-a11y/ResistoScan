import os
import random
import sys
import tempfile
from pathlib import Path

import pytest

# use a throw-away data folder so tests never touch real results
os.environ["RESISTOSCAN_DATA_DIR"] = tempfile.mkdtemp(prefix="resistoscan_test_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.detection import ResistanceModel  # noqa: E402
from app import config  # noqa: E402


@pytest.fixture(scope="session")
def model():
    return ResistanceModel.load(config.MODEL_DIR)


@pytest.fixture(scope="session")
def tet_a(model):
    genes = model.genes
    return genes.loc[genes["gene_name"] == "tet(A)", "sequence"].iloc[0]


@pytest.fixture(scope="session")
def background():
    return "".join(random.Random(42).choices("ACGT", k=200_000))
