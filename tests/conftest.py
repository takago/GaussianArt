"""Keep tests independent of the operator's live GaussianArt settings."""
import pytest
from gaussianart.settings import KEYS


@pytest.fixture(autouse=True)
def isolate_operator_settings(monkeypatch, tmp_path):
    # Default dotenv lookup uses cwd. Tests create their own .env as needed.
    monkeypatch.chdir(tmp_path)
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)
