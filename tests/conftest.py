import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "backend"))

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from main import app

    # Hôte local : l'hôte « testserver » par défaut est refusé par la protection de l'API (voulu)
    return TestClient(app, base_url="http://127.0.0.1")
