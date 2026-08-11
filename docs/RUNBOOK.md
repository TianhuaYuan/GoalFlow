# Operations runbook

- Inspect `/api/health` before diagnosing the UI.
- Check `CapabilityJob` and `CapabilityJobEvent` before restarting a worker.
- A stale `running` job becomes `recoverable`; retry it after confirming the external side effect is idempotent.
- If an SSE client disconnects, reconnect with `Last-Event-ID`.
- Back up `CORTEX_DATA_DIR` before schema or dependency upgrades.
- Never paste Provider API keys or raw user content into issue logs.
