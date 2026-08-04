"""M3：路线生成（模板/LLM）+ 计划详情 + 任务打卡。"""

from __future__ import annotations

from datetime import date


async def _setup_target(client, title="半年入门 AI 开发") -> int:
    resp = await client.post("/api/targets", json={"title": title, "description": title, "is_active": True})
    return resp.json()["id"]


async def test_generate_plan_fallback_template(client):
    """无 provider 时走确定性模板路线，首周任务可渲染。"""
    target_id = await _setup_target(client)
    resp = await client.post("/api/plans/generate", json={"target_id": target_id})
    assert resp.status_code == 200
    body = resp.json()
    assert body["used_llm"] is False

    plan = body["plan"]
    assert len(plan["stages"]) >= 3
    all_tasks = [t for stage in plan["stages"] for t in stage["tasks"]]
    assert len(all_tasks) >= 7  # 至少覆盖一周
    # 任务日期从今天开始摊排
    assert all(t["scheduled_date"] >= date.today().isoformat() for t in all_tasks)
    # 存在 quiz 类型任务（自测）
    assert any(t["task_type"] == "quiz" for t in all_tasks)


async def test_generate_plan_with_llm(client, monkeypatch):
    """有 provider 时走 LLM，输出结构化解解析落库。"""
    from tests.fakes import FakeLLMClient
    import routers.plans as plans_router

    llm_json = (
        '```json\n{"plan_title": "AI 开发三个月路线", "description": "定制路线", '
        '"stages": [{"title": "Python 基础", "description": "打好基础", "duration_days": 7, '
        '"tasks": [{"title": "装环境", "task_type": "learn"}, {"title": "测一下", "task_type": "quiz"}]}, '
        '{"title": "AI 核心", "duration_days": 7, '
        '"tasks": [{"title": "LangGraph 入门", "task_type": "learn"}]}]}\n```'
    )
    # FakeLLM 默认 chat 返回"连接成功"，这里覆写为返回路线 JSON
    async def fake_chat(self, messages, temperature=0.3):
        from services.llm.client import LLMUsage
        return llm_json, LLMUsage(prompt_tokens=50, completion_tokens=30)

    monkeypatch.setattr(FakeLLMClient, "chat", fake_chat)
    monkeypatch.setattr(plans_router, "LLMClient", FakeLLMClient)

    # 配置 provider 激活
    await client.post(
        "/api/llm/providers",
        json={"name": "DeepSeek", "provider_type": "deepseek", "api_key": "sk-x", "model": "m", "is_active": True},
    )

    target_id = await _setup_target(client, title="三个月入行 AI")
    resp = await client.post("/api/plans/generate", json={"target_id": target_id})
    assert resp.status_code == 200
    body = resp.json()
    assert body["used_llm"] is True

    plan = body["plan"]
    assert plan["title"] == "AI 开发三个月路线"
    assert len(plan["stages"]) == 2
    stage_titles = [s["title"] for s in plan["stages"]]
    assert "Python 基础" in stage_titles


async def test_plan_list_and_detail(client):
    target_id = await _setup_target(client)
    plan = (await client.post("/api/plans/generate", json={"target_id": target_id})).json()["plan"]

    # 列表
    listing = (await client.get("/api/plans")).json()
    assert any(p["id"] == plan["id"] and p["target_title"] == "半年入门 AI 开发" for p in listing["plans"])

    # 详情
    detail = (await client.get(f"/api/plans/{plan['id']}")).json()
    assert len(detail["stages"]) == len(plan["stages"])


async def test_task_complete_checkin(client):
    """打卡：完成任务 → completed_at 记录。"""
    target_id = await _setup_target(client)
    plan = (await client.post("/api/plans/generate", json={"target_id": target_id})).json()["plan"]
    first_task = plan["stages"][0]["tasks"][0]

    # 今日任务
    today = (await client.get("/api/tasks/today")).json()
    assert len(today["tasks"]) > 0
    assert today["overdue_count"] == 0

    # 完成任务
    resp = await client.put(f"/api/tasks/{first_task['id']}", json={"status": "done"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "done"

    # 按状态过滤
    done = (await client.get("/api/tasks", params={"status": "done"})).json()
    assert any(t["id"] == first_task["id"] for t in done["tasks"])
