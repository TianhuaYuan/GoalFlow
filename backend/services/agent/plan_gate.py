"""plan_gate：人类在环审批节点（自建，cr-agent 无此机制）。

- aggregate 后 `interrupt(payload)` 打断（payload 带计划摘要），图停在 awaiting_approval
- resume 后 `_apply_decision` 幂等守卫：仅 `status=="draft"` 置 active
  （防副作用双执行；planner 落 draft 在 interrupt 之前节点，resume 从本节点起点重跑）
"""
import logging

from langgraph.types import interrupt

from models.target import LearningPlan

logger = logging.getLogger(__name__)


def _make_plan_gate_node(db_factory):
    """构造 plan_gate 节点（闭包捕获 db_factory，session-per-node）。"""

    async def _plan_gate_node(state: dict) -> dict:
        result = state.get("result") or {}
        plan = result.get("plan") or {}
        plan_id = plan.get("plan_id")
        payload = {
            "type": "plan_approve",
            "plan_id": plan_id,
            "title": plan.get("title", ""),
            "summary": (plan.get("description") or "")[:300],
        }
        decision = interrupt(payload)  # 暂停，resume 时返回决策值
        approved = bool((decision or {}).get("approved"))
        note = (decision or {}).get("note", "")

        applied: dict = {"applied": False, "reason": "no_plan_id"}
        if plan_id:
            async with db_factory() as db:
                applied = await _apply_decision(db, plan_id, approved, note)
        return {"decision": {"approved": approved, "note": note, **applied}}

    _plan_gate_node.__name__ = "plan_gate"
    return _plan_gate_node


async def _apply_decision(
    db, plan_id: int, approved: bool, note: str = ""
) -> dict:
    """审批决策落地。幂等守卫：仅 draft → active；拒绝 / 非 draft 不改。

    对齐 routers/plans.py `POST /{plan_id}/approve` 的 `draft → active` 语义。
    """
    if not approved:
        return {"applied": False, "reason": "rejected", "note": note}
    plan = await db.get(LearningPlan, plan_id)
    if plan is None:
        return {"applied": False, "reason": "plan_not_found"}
    if plan.status != "draft":
        return {"applied": False, "reason": f"not_draft:{plan.status}"}
    plan.status = "active"
    await db.commit()
    return {"applied": True, "status": "active"}
