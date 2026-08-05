"""编排 Workers：把既有函数式服务包装为 Agent 化外壳（业务不重写）。

- pattern_miner：MRI 盲点挖掘（run_mri_parallel，分类并行）
- meta_coach：策略演化（evolve_policy）
- mastery_judge：重判代码判分的弱作答（quiz_grader.grade）
- planner：生成计划草稿（generate_plan → status=draft，供 plan_gate 审批）
- researcher：方向调研（research_topic）
- vault：Obsidian 库导出（generate_vault）
- stats：确定性学习统计
"""
