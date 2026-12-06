import os
import tempfile
from pathlib import Path

# Set before the app is imported. load_dotenv never overrides what's already set, so these
# keep the real database, phone, calendar and Claude account out of reach of every test.
_scratch = tempfile.mkdtemp(prefix="starship-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_scratch) / 'test.db'}"
for name in ("CALDAV_USERNAME", "CALDAV_PASSWORD", "ANTHROPIC_API_KEY", "APP_PASSWORD"):
    os.environ[name] = ""

import pytest  # noqa: E402

from app import db  # noqa: E402

assert "starship.db" not in db.DATABASE_URL
db.init_db()


@pytest.fixture(autouse=True)
def nothing_leaves_the_machine(monkeypatch):
    """Tests never reach the real Anthropic API or a real device; a test that needs a key sets a fake one."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("STARSHIP_WEATHER", "off")  # a test that fetches weather turns it on with a stand-in reply

    def no_push(*args, **kwargs):
        raise AssertionError("A test tried to send a real push notification.")

    monkeypatch.setattr("pywebpush.webpush", no_push)
