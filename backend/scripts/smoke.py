"""Cortex 端到端 smoke 脚本（开发用）：用 httpx 走完整旅程。

用法：uv run python scripts/smoke.py
要求：后端已在本机 8087 启动（uv run uvicorn main:app）
"""

from __future__ import annotations

import sys

import httpx

from core.config import settings

BASE = f"http://127.0.0.1:{settings.port}/api"


def p(label: str, resp: httpx.Response) -> None:
    ok = "[OK]  " if resp.status_code < 400 else "[FAIL]"
    print(f"{ok} {label} [{resp.status_code}] {resp.text[:200]}")


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=60) as c:
        p("初始状态", c.get("/onboarding/status"))

        # 配置 provider（若已存在则复用）
        providers = c.get("/llm/providers").json()["providers"]
        if not providers:
            created = c.post(
                "/llm/providers",
                json={
                    "name": "DeepSeek",
                    "provider_type": "deepseek",
                    "api_key": "sk-demo",
                    "model": "deepseek-v4-flash",
                },
            )
            p("创建 provider", created)
            provider_id = created.json()["id"]
            has_provider = True
        else:
            provider_id = providers[0]["id"]
            has_provider = True

        p("完成 onboarding", c.post(
            "/onboarding/complete",
            json={
                "goal": "半年入门 Python AI Agent 应用开发",
                "nickname": "Tianhua",
                "background": "2027届软工大三",
                "provider_id": provider_id,
            },
        ))
        p("onboarding 状态", c.get("/onboarding/status"))
        p("目标列表", c.get("/targets"))
        p("激活目标", c.get("/targets/active"))
        p("画像", c.get("/profile"))

        # 对话（需要真实 LLM key 才能成功；无 key 时预期 provider 级报错）
        if has_provider:
            conv = c.post("/conversations", json={}).json()["conversation"]
            p("创建会话", c.get(f"/conversations/{conv['id']}"))
            print("\n注意：对话/判卷等 LLM 调用需要真实可用的 provider key 才会成功。")

    return 0


if __name__ == "__main__":
    sys.exit(main())
