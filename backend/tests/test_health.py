"""M0 验证：健康检查可达、数据目录按规范创建。"""

from __future__ import annotations

from pathlib import Path


async def test_health_ok(client):
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["app"] == "Cortex"
    assert body["environment"] in {"desktop", "test", "web_private"}


async def test_data_dirs_created(client, app_data_dir):
    """lifespan ensure_dirs 按计划创建全部数据分类目录。"""
    expected = (
        "config",
        "data",
        "knowledge/materials",
        "knowledge/imported",
        "knowledge/index",
        "uploads",
        "vault",
        "exports",
        "logs",
        "cache",
    )
    for sub in expected:
        assert (Path(app_data_dir) / sub).is_dir(), f"缺少目录: {sub}"
