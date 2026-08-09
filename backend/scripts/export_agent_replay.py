"""导出 AgentRun 的事件日志，供离线 replay / 评估使用。

用法：
    python scripts/export_agent_replay.py --run-id 42 --output replay.json

导出的 JSON 保留事件顺序、因果链、attempt、token 和 latency 字段，
不重新执行 LLM，也不修改线上数据。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.database import AsyncSessionLocal
from models.agent import AgentEvent, AgentRun


def _json_default(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


async def load_replay(run_id: int) -> dict[str, Any]:
    """按持久化顺序读取一个 run 的完整 replay 快照。"""
    async with AsyncSessionLocal() as session:
        run = await session.get(AgentRun, run_id)
        if run is None:
            raise ValueError(f"AgentRun {run_id} not found")

        result = await session.execute(
            select(AgentEvent)
            .where(AgentEvent.run_id == run_id)
            .order_by(AgentEvent.id.asc())
        )
        events = result.scalars().all()

        return {
            "schema_version": "agent-replay.v1",
            "run": {
                "id": run.id,
                "thread_id": run.thread_id,
                "intent": run.intent,
                "status": run.status,
                "attempt": run.attempt,
                "created_at": run.created_at,
                "updated_at": run.updated_at,
            },
            "events": [
                {
                    "sequence": index,
                    "id": event.id,
                    "event_id": event.event_id,
                    "parent_event_id": event.parent_event_id,
                    "cause_by": event.cause_by,
                    "event_type": event.event_type,
                    "schema_version": event.schema_version,
                    "idempotency_key": event.idempotency_key,
                    "attempt": event.attempt,
                    "latency_ms": event.latency_ms,
                    "prompt_tokens": event.prompt_tokens,
                    "completion_tokens": event.completion_tokens,
                    "created_at": event.created_at,
                    "payload": event.payload,
                }
                for index, event in enumerate(events, start=1)
            ],
        }


async def export_replay(run_id: int, output: Path) -> None:
    snapshot = await load_replay(run_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2, default=_json_default),
        encoding="utf-8",
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export an AgentRun event replay")
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    asyncio.run(export_replay(args.run_id, args.output))


if __name__ == "__main__":
    main()
