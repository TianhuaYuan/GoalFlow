"""usage：request_id 幂等去重 + summary by_model 按模型明细（M1/Cortex 批次升级）。"""

from __future__ import annotations

from sqlalchemy import select


async def test_record_usage_dedup_by_request_id(client):
    from core.database import AsyncSessionLocal
    from models.usage_record import UsageRecord
    from services.llm.usage import record_usage

    async with AsyncSessionLocal() as db:
        # 同 request_id 幂等：第二次返回既有记录，不重复记账
        r1 = await record_usage(db, feature="测试", request_id="req-1", prompt_tokens=10, completion_tokens=5)
        r2 = await record_usage(db, feature="测试", request_id="req-1", prompt_tokens=100, completion_tokens=50)
        assert r2.id == r1.id
        assert r2.prompt_tokens == 10
        assert r2.completion_tokens == 5

        # 不同 request_id 各自记账
        r3 = await record_usage(db, feature="测试", request_id="req-2", prompt_tokens=1, completion_tokens=1)
        assert r3.id != r1.id

        # 缺省自动生成 request_id（uuid4 hex）
        r4 = await record_usage(db, feature="测试", prompt_tokens=2, completion_tokens=2)
        assert r4.request_id
        assert len(r4.request_id) == 32

    # 落库只有 3 条（req-1 被去重）
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(UsageRecord))).scalars().all()
        assert len(rows) == 3

    # 查询接口兼容：records 含 request_id 字段
    records = (await client.get("/api/usage/records?feature=测试")).json()["records"]
    assert len(records) == 3
    assert all("request_id" in r for r in records)

    summary = (await client.get("/api/usage/summary")).json()
    feat = next(f for f in summary["by_feature"] if f["feature"] == "测试")
    assert feat["calls"] == 3
    assert feat["total_tokens"] == (10 + 5) + (1 + 1) + (2 + 2)


async def test_usage_summary_by_model(client):
    """summary by_model 按模型明细（additive，兼容既有字段）。

    设计自 lobe-chat UsageCounter.accumulateLLM 的 byModel 分模型记账：
    provider+model 分组、token/cost 累加。
    """
    from core.database import AsyncSessionLocal
    from services.llm.usage import record_usage

    async with AsyncSessionLocal() as db:
        await record_usage(db, feature="对话", provider="deepseek", model="deepseek-v4-flash",
                           prompt_tokens=100, completion_tokens=50, request_id="by-model-1")
        await record_usage(db, feature="对话", provider="deepseek", model="deepseek-v4-flash",
                           prompt_tokens=20, completion_tokens=10, request_id="by-model-2")
        await record_usage(db, feature="判卷", provider="openai", model="gpt-4o-mini",
                           prompt_tokens=40, completion_tokens=20, request_id="by-model-3")

    summary = (await client.get("/api/usage/summary")).json()
    # 兼容性：既有字段保留
    assert "total_tokens" in summary
    assert "budget_used_percent" in summary
    assert "alert" in summary
    assert summary["by_feature"]  # 既有 by_feature 非空
    # additive 新字段
    assert "by_model" in summary

    ds = next(m for m in summary["by_model"] if m["model"] == "deepseek-v4-flash")
    assert ds["provider"] == "deepseek"
    assert ds["calls"] == 2
    assert ds["prompt_tokens"] == 120
    assert ds["completion_tokens"] == 60
    assert ds["total_tokens"] == 180
    assert ds["percentage"] == round(180 / (180 + 60) * 100, 1)

    gpt = next(m for m in summary["by_model"] if m["model"] == "gpt-4o-mini")
    assert gpt["provider"] == "openai"
    assert gpt["calls"] == 1
    assert gpt["total_tokens"] == 60
