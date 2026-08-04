"""学习路线生成器（tutor-mcp 思路：确定性内核 + LLM 外壳）。

- LLM 可用：结构化输出路线（JSON），解析失败自动降级到模板
- 无 LLM / 无 key：确定性模板路线，保证首周任务可演示
- 落库：Plan → Stages → Tasks，任务按阶段顺序摊排日期
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import NotFoundError
from models.target import LearningPlan, LearningTarget, LearningTask, PlanStage
from schemas.plan import PlanSpec
from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

_TASKS_PER_DAY = 1  # 每日任务数（摊排）

_PLAN_PROMPT = """你是学习路线规划专家。根据用户目标，生成一份结构化学习路线。
只输出 JSON，不要任何解释文字。JSON 结构：
{{
  "plan_title": "路线标题",
  "description": "路线说明",
  "stages": [
    {{
      "title": "阶段名",
      "description": "阶段说明",
      "duration_days": 7,
      "tasks": [
        {{"title": "任务名", "description": "任务说明", "task_type": "learn|quiz|review|feynman"}}
      ]
    }}
  ]
}}
要求：
- 3-6 个阶段，每阶段 3-8 个任务，总时长 4-8 周
- task_type: learn=学习资料/教程，quiz=自测，review=复习，feynman=费曼讲回去
- 任务具体、可执行，不要空泛

用户目标：{goal}
用户背景：{background}
"""


def _extract_json(text: str) -> dict:
    """从 LLM 输出中稳健提取 JSON（容忍 markdown 围栏/前后缀）。"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    # 提取最外层 { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("未找到 JSON 对象")
    return json.loads(text[start : end + 1])


def _template_plan(goal: str) -> dict:
    """确定性 fallback 路线（无 LLM 时演示用）。"""
    short = goal[:24] + ("…" if len(goal) > 24 else "")
    return {
        "plan_title": f"{short} 学习路线",
        "description": "基于模板生成的通用学习路线（未使用 LLM，可配置 provider 后重新生成更个性化）。",
        "stages": [
            {
                "title": "基础夯实",
                "description": "掌握方向所需的入门基础",
                "duration_days": 7,
                "tasks": [
                    {"title": "梳理知识地图", "description": "列出该方向的核心知识点与学习顺序", "task_type": "learn"},
                    {"title": "学习入门教程（上）", "description": "跟随一门入门课程/文档学习基础概念", "task_type": "learn"},
                    {"title": "学习入门教程（下）", "description": "完成剩余章节，边学边写代码", "task_type": "learn"},
                    {"title": "基础自测", "description": "做 5 道基础题检验掌握度", "task_type": "quiz"},
                ],
            },
            {
                "title": "核心进阶",
                "description": "深入核心技能，动手实践",
                "duration_days": 7,
                "tasks": [
                    {"title": "核心主题专项学习", "description": "针对目标主题深入研究", "task_type": "learn"},
                    {"title": "迷你项目实践", "description": "用所学完成一个小型实践项目", "task_type": "learn"},
                    {"title": "项目复盘 + 费曼讲解", "description": "复盘项目，用费曼方法讲给他人", "task_type": "feynman"},
                ],
            },
            {
                "title": "巩固冲刺",
                "description": "综合演练与查漏补缺",
                "duration_days": 7,
                "tasks": [
                    {"title": "综合练习", "description": "完成综合练习题/真题", "task_type": "quiz"},
                    {"title": "薄弱点复习", "description": "针对薄弱环节专项复习", "task_type": "review"},
                    {"title": "总结输出", "description": "整理学习笔记，输出总结", "task_type": "learn"},
                ],
            },
        ],
    }


def _build_stages(spec: PlanSpec, start_date: date) -> list[tuple[PlanStage, list[LearningTask]]]:
    """把 spec 摊排为 stage + task 记录（任务从 start_date 起按天排）。"""
    stages: list[tuple[PlanStage, list[LearningTask]]] = []
    cursor = start_date

    for idx, stage_spec in enumerate(spec.stages):
        stage = PlanStage(
            title=stage_spec.title,
            description=stage_spec.description,
            order_index=idx,
            duration_days=stage_spec.duration_days,
        )
        tasks: list[LearningTask] = []
        task_date = cursor
        for task_spec in stage_spec.tasks:
            tasks.append(
                LearningTask(
                    title=task_spec.get("title", ""),
                    description=task_spec.get("description", ""),
                    task_type=task_spec.get("task_type", "learn"),
                    scheduled_date=task_date,
                    status="todo",
                )
            )
            # 同一阶段内每天一个任务，排满阶段天数
            if len(tasks) < stage_spec.duration_days:
                task_date = task_date + timedelta(days=1)
        stages.append((stage, tasks))
        cursor = task_date + timedelta(days=1)

    return stages


async def generate_plan(
    db: AsyncSession,
    target: LearningTarget,
    llm_client: LLMClient | None = None,
    *,
    total_days: int | None = None,
) -> LearningPlan:
    """为目标生成学习计划并落库（Plan + Stages + Tasks）。"""
    # 1. 尝试 LLM 生成路线
    data: dict | None = None
    if llm_client is not None:
        prompt = _PLAN_PROMPT.format(goal=target.description or target.title, background="")
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.5,
            )
            data = _extract_json(content)
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM 生成路线失败，降级模板: %s", e)

    if data is None:
        data = _template_plan(target.title)

    # 2. 解析校验（宽容：缺字段用默认）
    try:
        spec = PlanSpec.model_validate(data)
    except Exception as e:  # noqa: BLE001
        logger.warning("路线 spec 校验失败，使用模板: %s", e)
        spec = PlanSpec.model_validate(_template_plan(target.title))

    # 3. 落库（人类在环：默认 draft，需审批后才生效）
    plan = LearningPlan(target_id=target.id, title=spec.plan_title, description=spec.description, status="draft")
    db.add(plan)
    await db.flush()

    start_date = date.today()
    for stage, tasks in _build_stages(spec, start_date):
        stage.plan_id = plan.id
        db.add(stage)
        await db.flush()
        for task in tasks:
            task.plan_id = plan.id
            task.stage_id = stage.id
            db.add(task)

    await db.commit()
    await db.refresh(plan)
    return plan


async def get_plan_tree(db: AsyncSession, plan_id: int) -> dict:
    """计划详情树：plan + stages + tasks。"""
    plan = await db.get(LearningPlan, plan_id)
    if plan is None:
        raise NotFoundError("计划不存在")

    stages_result = await db.execute(
        select(PlanStage).where(PlanStage.plan_id == plan_id).order_by(PlanStage.order_index)
    )
    stages = stages_result.scalars().all()

    tasks_result = await db.execute(
        select(LearningTask).where(LearningTask.plan_id == plan_id).order_by(LearningTask.id)
    )
    tasks = list(tasks_result.scalars())

    stage_tree = []
    for stage in stages:
        stage_tasks = [t.to_dict() for t in tasks if t.stage_id == stage.id]
        stage_tree.append(
            {
                "id": stage.id,
                "title": stage.title,
                "description": stage.description,
                "order_index": stage.order_index,
                "duration_days": stage.duration_days,
                "status": stage.status,
                "tasks": stage_tasks,
            }
        )

    return {
        "id": plan.id,
        "target_id": plan.target_id,
        "title": plan.title,
        "description": plan.description,
        "status": plan.status,
        "created_at": plan.created_at.isoformat() if plan.created_at else None,
        "stages": stage_tree,
    }


def _week_key(iso_date: str | None) -> str:
    """任务所在周键（ISO 周），用于"周计划"维度对比；无日期归"未排期"。"""
    if not iso_date:
        return "未排期"
    try:
        year, week, _ = date.fromisoformat(iso_date).isocalendar()
        return f"{year}-W{week}"
    except ValueError:
        return iso_date


def _week_buckets(tree: dict | None) -> dict[str, int]:
    """计划树任务按周分桶（每周任务数），"周计划"维度的对比基础。"""
    buckets: dict[str, int] = {}
    for stage in (tree or {}).get("stages", []):
        for task in stage.get("tasks", []):
            wk = _week_key(task.get("scheduled_date"))
            buckets[wk] = buckets.get(wk, 0) + 1
    return buckets


def _diff_summary(route: bool, weekly: bool, tasks: bool) -> str:
    if not (route or weekly or tasks):
        return "与上一版计划一致，无实质变更"
    parts = []
    if route:
        parts.append("路线")
    if weekly:
        parts.append("周计划")
    if tasks:
        parts.append("任务")
    return "、".join(parts) + "有变更"


def _diff_trees(prev: dict | None, curr: dict) -> dict:
    """对比两版计划树，产出三处门控维度（路线/周计划/任务）的变更 diff。

    无 prev（首次审批）时视为全新增。纯函数，便于测试。
    """
    prev_stages = {s["title"]: s for s in (prev or {}).get("stages", [])}
    curr_stages = {s["title"]: s for s in curr.get("stages", [])}

    added_stages = [t for t in curr_stages if t not in prev_stages]
    removed_stages = [t for t in prev_stages if t not in curr_stages]
    route_changed = bool(added_stages or removed_stages)

    def _task_key(stage_title: str, task: dict) -> tuple:
        return (stage_title, task.get("title", ""), task.get("task_type", ""))

    prev_tasks = {_task_key(s, t): t for s, st in prev_stages.items() for t in st.get("tasks", [])}
    curr_tasks = {_task_key(s, t): t for s, st in curr_stages.items() for t in st.get("tasks", [])}
    added_tasks = [k[1] for k in curr_tasks if k not in prev_tasks]
    removed_tasks = [k[1] for k in prev_tasks if k not in curr_tasks]
    changed_tasks = [
        k[1]
        for k, t in curr_tasks.items()
        if k in prev_tasks
        and (
            t.get("description", "") != prev_tasks[k].get("description", "")
            or t.get("status", "") != prev_tasks[k].get("status", "")
        )
    ]
    tasks_changed = bool(added_tasks or removed_tasks or changed_tasks)

    prev_weeks = _week_buckets(prev)
    curr_weeks = _week_buckets(curr)
    added_weeks = [w for w in curr_weeks if w not in prev_weeks]
    removed_weeks = [w for w in prev_weeks if w not in curr_weeks]
    changed_weeks = [w for w in curr_weeks if w in prev_weeks and curr_weeks[w] != prev_weeks[w]]
    weekly_changed = bool(added_weeks or removed_weeks or changed_weeks)

    return {
        "route": {
            "changed": route_changed,
            "added_stages": added_stages,
            "removed_stages": removed_stages,
            "summary": (
                f"路线新增阶段 {len(added_stages)} 个、移除 {len(removed_stages)} 个"
                if route_changed
                else "路线无变化"
            ),
        },
        "weekly_plan": {
            "changed": weekly_changed,
            "added_weeks": sorted(added_weeks),
            "removed_weeks": sorted(removed_weeks),
            "changed_weeks": sorted(changed_weeks),
            "summary": (
                f"周计划变化 {len(added_weeks) + len(changed_weeks)} 处" if weekly_changed else "周计划无变化"
            ),
        },
        "tasks": {
            "changed": tasks_changed,
            "added": len(added_tasks),
            "removed": len(removed_tasks),
            "changed_titles": changed_tasks,
            "summary": (
                f"任务新增 {len(added_tasks)}、移除 {len(removed_tasks)}、修改 {len(changed_tasks)}"
                if tasks_changed
                else "任务无变化"
            ),
        },
        "summary": _diff_summary(route_changed, weekly_changed, tasks_changed),
    }


async def plan_diff(db: AsyncSession, current_plan: LearningPlan) -> dict:
    """审批时计算当前 draft 计划 vs 同一目标上一版计划（active 优先）的 diff。

    无上一版（首次审批）时视为全新增。返回 {route, weekly_plan, tasks, summary}。
    """
    candidates_result = await db.execute(
        select(LearningPlan)
        .where(LearningPlan.target_id == current_plan.target_id, LearningPlan.id != current_plan.id)
        .order_by(LearningPlan.created_at.desc())
    )
    candidates = list(candidates_result.scalars())
    prev_plan = next((p for p in candidates if p.status == "active"), candidates[0] if candidates else None)
    prev_tree = await get_plan_tree(db, prev_plan.id) if prev_plan is not None else None
    curr_tree = await get_plan_tree(db, current_plan.id)
    return _diff_trees(prev_tree, curr_tree)
