"""Run the deterministic offline Judge evaluation dataset.

Usage:
    python scripts/evaluate_agent_judges.py
    python scripts/evaluate_agent_judges.py --dataset evaluations/judge_cases.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.agent.offline_eval import JudgeCase, evaluate_cases


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate Agent Judge decisions offline")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "evaluations" / "judge_cases.json",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    cases = [
        JudgeCase.model_validate(item)
        for item in json.loads(args.dataset.read_text(encoding="utf-8"))
    ]
    report = evaluate_cases(cases)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
