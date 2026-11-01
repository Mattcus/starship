import pytest


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    """Tests never reach the real Anthropic API; a test that needs a key sets a fake one."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
