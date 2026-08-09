# Agent Runtime Baseline

Recorded: 2026-08-09

- Backend regression: `180 passed` with `pytest -p no:cacheprovider`.
- Frontend production build: `npm.cmd run build` passed.
- Golden contract: `intent_golden.json` freezes the four intent node chains and result keys.
- Runtime metrics are persisted on `AgentEvent`: `latency_ms`, `prompt_tokens`, `completion_tokens`.
- Run-level aggregation is exposed by `GET /api/agent/runs/{run_id}` under `metrics`.

Production latency and token percentiles should be populated from exported replay files after real runs; no artificial numbers are recorded here.
