"""Worker 注册表 + intent → worker 映射（决策点单一来源）。

INTENT_PLAN：intent → {workers 并行 fan-out, gate?}
- gate="plan_approve" 时 aggregate 后走 plan_gate 打断（人类在环审批）
- 其余 intent 无 gate，aggregate 后直达 END
"""
from services.agent.workers.base import BaseWorker
from services.agent.workers.mastery_judge import MasteryJudgeWorker
from services.agent.workers.meta_coach import MetaCoachWorker
from services.agent.workers.pattern_miner import PatternMinerWorker
from services.agent.workers.planner import PlannerWorker
from services.agent.workers.researcher import ResearcherWorker
from services.agent.workers.stats import StatsWorker
from services.agent.workers.vault import VaultWorker
from services.learning.capabilities import CAPABILITY_BY_ROLE

WORKERS: dict[str, type[BaseWorker]] = {
    "pattern_miner": PatternMinerWorker,
    "meta_coach": MetaCoachWorker,
    "mastery_judge": MasteryJudgeWorker,
    "planner": PlannerWorker,
    "researcher": ResearcherWorker,
    "vault": VaultWorker,
    "stats": StatsWorker,
}

CAPABILITIES = {role: CAPABILITY_BY_ROLE[role] for role in WORKERS}

INTENT_PLAN: dict[str, dict] = {
    "plan_generate": {
        "workers": ["researcher", "planner"],
        "gate": "plan_approve",
    },
    "mri": {
        "workers": ["pattern_miner"],
        "gate": None,
    },
    "weekly_report": {
        "workers": ["stats", "meta_coach", "pattern_miner", "mastery_judge"],
        "gate": None,
    },
    "obsidian_export": {
        "workers": ["vault"],
        "gate": None,
    },
}


def get_worker_class(role: str) -> type[BaseWorker]:
    if role not in WORKERS:
        raise KeyError(f"未知 worker: {role}")
    return WORKERS[role]
