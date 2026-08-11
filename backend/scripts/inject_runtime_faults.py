from __future__ import annotations

import json


def main() -> None:
    cases = ["timeout", "invalid-json", "duplicate-delivery", "worker-restart", "sse-reconnect", "proposal-reject", "db-busy"]
    print(json.dumps({"faults": cases, "status": "described", "note": "Use the test harness to inject each fault against an isolated database."}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
