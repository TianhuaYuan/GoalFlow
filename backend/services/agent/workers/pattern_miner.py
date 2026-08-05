"""PatternMiner Worker — MRI 认知盲点挖掘。

外壳：调用 `mri.run_mri_parallel`（分类阶段 asyncio.gather 并行，落库/聚合与
`run_mri` 共享 helper）。业务逻辑不重写，见 services/mri.py。
"""
from services.agent.workers.base import BaseWorker
from services.mri import run_mri_parallel


class PatternMinerWorker(BaseWorker):
    role = "pattern_miner"
    system_prompt = (
        "你是认知模式挖掘器：从学习者的错误作答中识别反复出现的认知缺口模式。"
        "只做确定性的画像聚合与更新，不做教学干预。"
    )

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        self._emit(events, "开始收集低分作答并分类", pct=10)
        profiles = await run_mri_parallel(db, self.llm_client)
        if not profiles:
            self._emit(events, "暂无低分作答，无盲点更新", pct=100)
        else:
            self._emit(events, f"完成，更新 {len(profiles)} 个盲点画像", pct=100)
        return {"profiles": profiles, "count": len(profiles)}
