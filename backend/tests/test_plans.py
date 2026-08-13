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
    import services.llm.client as llm_client_svc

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
    monkeypatch.setattr(llm_client_svc, "LLMClient", FakeLLMClient)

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


async def _mock_provider(client):
    await client.post(
        "/api/llm/providers",
        json={"name": "DeepSeek", "provider_type": "deepseek", "api_key": "sk-x", "model": "m", "is_active": True},
    )


async def test_research_web_search_success_sources(client, monkeypatch):
    """联网搜索成功 → 返回真实来源，资源 URL 可溯源（无 LLM 时模板方向 + 来源填充）。"""
    import services.research as research_svc

    fake_sources = [
        {"title": "Python 官方文档", "url": "https://docs.python.org/3/"},
        {"title": "PyTorch 官方教程", "url": "https://pytorch.org/tutorials/"},
        {"title": "入门课程", "url": "https://example.com/course"},
    ]

    async def fake_search(query, limit=8):
        return fake_sources

    monkeypatch.setattr(research_svc, "_web_search", fake_search)

    target_id = await _setup_target(client, title="入门 AI 开发")
    resp = await client.post("/api/plans/research", json={"target_id": target_id})
    assert resp.status_code == 200
    body = resp.json()
    assert body["used_web"] is True
    assert body["used_llm"] is False
    data = body["research"]
    assert data["sources"] == fake_sources
    # 资源 URL 来自真实来源（可溯源），而非 LLM 自述
    urls = [r["url"] for d in data["directions"] for r in d["resources"]]
    assert any(urls)
    assert urls[0] == fake_sources[0]["url"]


async def test_research_web_search_success_with_llm(client, monkeypatch):
    """联网搜索成功 + LLM 可用 → LLM 基于真实来源提炼，资源带溯源 URL。"""
    import services.research as research_svc
    import services.llm.client as llm_client_svc
    from tests.fakes import FakeLLMClient

    fake_sources = [{"title": "官方文档", "url": "https://docs.python.org/3/"}]

    async def fake_search(query, limit=8):
        return fake_sources

    monkeypatch.setattr(research_svc, "_web_search", fake_search)

    research_json = (
        '```json\n{"summary": "先学基础", '
        '"directions": [{"name": "Python 基础", "description": "语法与数据结构", '
        '"resources": [{"title": "官方文档", "platform": "官方", "url": "https://docs.python.org/3/"}]}], '
        '"order_advice": "先基础后实战"}\n```'
    )

    async def fake_chat(self, messages, temperature=0.6):
        from services.llm.client import LLMUsage

        return research_json, LLMUsage(prompt_tokens=50, completion_tokens=30)

    monkeypatch.setattr(FakeLLMClient, "chat", fake_chat)
    monkeypatch.setattr(llm_client_svc, "LLMClient", FakeLLMClient)
    await _mock_provider(client)

    target_id = await _setup_target(client, title="三个月入行 AI")
    resp = await client.post("/api/plans/research", json={"target_id": target_id})
    body = resp.json()
    assert body["used_llm"] is True
    assert body["used_web"] is True
    data = body["research"]
    assert data["sources"] == fake_sources
    assert data["directions"][0]["resources"][0]["url"] == "https://docs.python.org/3/"


async def test_research_web_fallback_llm(client, monkeypatch):
    """联网搜索失败/无结果 → 降级 LLM 自述路径（无来源，used_web=False）。"""
    import services.research as research_svc
    import services.llm.client as llm_client_svc
    from tests.fakes import FakeLLMClient

    async def fake_search(query, limit=8):
        return []

    monkeypatch.setattr(research_svc, "_web_search", fake_search)

    research_json = (
        '```json\n{"summary": "AI 开发分三块", '
        '"directions": [{"name": "机器学习", "description": "算法基础", '
        '"resources": [{"title": "某书", "platform": "出版社", "url": ""}]}], '
        '"order_advice": "先机器学习"}\n```'
    )

    async def fake_chat(self, messages, temperature=0.6):
        from services.llm.client import LLMUsage

        return research_json, LLMUsage(prompt_tokens=10, completion_tokens=10)

    monkeypatch.setattr(FakeLLMClient, "chat", fake_chat)
    monkeypatch.setattr(llm_client_svc, "LLMClient", FakeLLMClient)
    await _mock_provider(client)

    target_id = await _setup_target(client, title="入门 AI 开发")
    resp = await client.post("/api/plans/research", json={"target_id": target_id})
    assert resp.status_code == 200
    body = resp.json()
    assert body["used_llm"] is True
    assert body["used_web"] is False
    data = body["research"]
    assert data["sources"] == []
    assert data["directions"][0]["name"] == "机器学习"


async def test_research_web_fallback_template(client, monkeypatch):
    """联网搜索失败 + 无 LLM → 模板路径（结构兼容，sources 为空）。"""
    import services.research as research_svc

    async def fake_search(query, limit=8):
        return []

    monkeypatch.setattr(research_svc, "_web_search", fake_search)

    target_id = await _setup_target(client, title="入门 AI 开发")
    resp = await client.post("/api/plans/research", json={"target_id": target_id})
    body = resp.json()
    assert body["used_llm"] is False
    assert body["used_web"] is False
    data = body["research"]
    assert data["sources"] == []
    assert len(data["directions"]) >= 2
    assert "order_advice" in data


async def test_plan_approve_records_diff(client):
    """审批（三门控之一）：首次审批无上一版 → diff 为全新增，status draft→active。"""
    target_id = await _setup_target(client)
    plan = (await client.post("/api/plans/generate", json={"target_id": target_id})).json()["plan"]
    assert plan["status"] == "draft"

    resp = await client.post(f"/api/plans/{plan['id']}/approve")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "active"
    diff = body["diff"]
    assert {"route", "weekly_plan", "tasks", "summary"} <= set(diff)
    assert diff["route"]["changed"] is True
    assert len(diff["route"]["added_stages"]) > 0
    assert diff["tasks"]["added"] > 0


async def test_plan_approve_diff_against_previous(client):
    """重新生成后审批：diff 对比上一版（active 优先），三处门控结构完整。"""
    target_id = await _setup_target(client)
    first = (await client.post("/api/plans/generate", json={"target_id": target_id})).json()["plan"]
    assert (await client.post(f"/api/plans/{first['id']}/approve")).json()["status"] == "active"

    second = (await client.post("/api/plans/generate", json={"target_id": target_id})).json()["plan"]
    resp = await client.post(f"/api/plans/{second['id']}/approve")
    assert resp.status_code == 200
    diff = resp.json()["diff"]
    assert {"route", "weekly_plan", "tasks", "summary"} <= set(diff)
    # 模板确定性：同目标同标题 → 与上一版内容一致，route 无变化
    assert diff["route"]["changed"] is False
    assert diff["summary"] == "与上一版计划一致，无实质变更"
