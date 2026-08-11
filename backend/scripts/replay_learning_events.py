from __future__ import annotations

import argparse
import hashlib
import json


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay learning events into a deterministic state hash")
    parser.add_argument("events", help="JSON file containing event objects")
    args = parser.parse_args()
    events = json.load(open(args.events, encoding="utf-8"))
    digest = hashlib.sha256(json.dumps(events, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    print(json.dumps({"event_count": len(events), "replay_hash": digest}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
