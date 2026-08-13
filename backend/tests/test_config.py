from pathlib import Path


def test_local_mode_data_dir(tmp_path, monkeypatch):
    """本地模式：CORTEX_DATA_DIR 覆盖数据根目录，ensure_dirs 建齐子目录。"""
    from core.config import Settings

    monkeypatch.setenv("CORTEX_DATA_DIR", str(tmp_path / "cortex-data"))
    configured = Settings()
    assert configured.app_env == "local"
    assert configured.data_dir == Path(tmp_path / "cortex-data")
    configured.ensure_dirs()
    assert configured.data_dir.joinpath("data").is_dir()
    assert configured.data_dir.joinpath("knowledge", "index").is_dir()


def test_database_url_defaults_to_sqlite(tmp_path, monkeypatch):
    """本地模式默认 SQLite 数据文件位于 {data_dir}/data/app.db。"""
    from core.config import Settings

    monkeypatch.setenv("CORTEX_DATA_DIR", str(tmp_path))
    configured = Settings()
    assert configured.database_url == f"sqlite+aiosqlite:///{(tmp_path / 'data' / 'app.db').as_posix()}"
