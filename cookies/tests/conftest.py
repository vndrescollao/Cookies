import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from cookies.core import config, db
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "RESEND_API_KEY", "")
    for k in ("BRAVE_API_KEY", "TAVILY_API_KEY", "HIBP_API_KEY", "MERCADOPUBLICO_TICKET"):
        monkeypatch.setattr(config, k, "")
    db.reset_for_tests(tmp_path / "test.db")
    yield
