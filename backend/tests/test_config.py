from pathlib import Path

import pytest


def test_web_mode_requires_explicit_data_dir(monkeypatch, tmp_path):
    from core.config import Settings

    monkeypatch.setenv("CORTEX_APP_ENV", "web_private")
    monkeypatch.setenv("CORTEX_DATA_DIR", str(tmp_path / "cortex-data"))
    monkeypatch.setenv("CORTEX_AUTH_SECRET", "test-only-secret-that-is-long-enough")
    configured = Settings()
    assert configured.app_env == "web_private"
    assert configured.data_dir == Path(tmp_path / "cortex-data")
    configured.ensure_dirs()
    assert configured.data_dir.joinpath("data").is_dir()


def test_web_mode_without_data_dir_fails(monkeypatch):
    from core.config import Settings

    monkeypatch.setenv("CORTEX_APP_ENV", "web_private")
    monkeypatch.delenv("CORTEX_DATA_DIR", raising=False)
    with pytest.raises(RuntimeError, match="CORTEX_DATA_DIR"):
        Settings().ensure_dirs()
