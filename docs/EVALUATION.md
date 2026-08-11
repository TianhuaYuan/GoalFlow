# Evaluation and replay

The project reports deterministic baseline behavior before any LLM-assisted behavior. The evaluation unit is an evidence chain: input case → event → evidence → state → intervention/job. `backend/scripts/evaluate_learning_loop.py` prints evidence coverage for the checked-in interview cases; `replay_learning_events.py` produces a stable hash for a captured event sequence. Fault cases are listed in `backend/evaluations/fault_cases.json` and are intentionally executed by the final test harness against an isolated database.
