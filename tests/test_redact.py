import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from _env import redact


def test_redact_removes_env_secrets_and_home(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Some Person someone@example.com")
    monkeypatch.setenv("ALPACA_API_KEY_ID", "PKTESTKEY123")
    text = f"bad UA Some Person someone@example.com key PKTESTKEY123 at {Path.home()}/x"
    out = redact(text)
    assert "someone@example.com" not in out and "PKTESTKEY123" not in out
    assert str(Path.home()) not in out
