"""Validate the checked-in Worker replay dataset without running workers."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.agent.replay import ReplayCase, validate_replay_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Worker replay cases")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=ROOT / "evaluations" / "worker_replay_cases.json",
    )
    args = parser.parse_args()
    cases = [
        ReplayCase.model_validate(item)
        for item in json.loads(args.dataset.read_text(encoding="utf-8"))
    ]
    report = validate_replay_dataset(cases)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
