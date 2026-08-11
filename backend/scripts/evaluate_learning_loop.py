from __future__ import annotations

import json
from pathlib import Path

from services.evaluation.interview import score_case


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    cases = json.loads((ROOT / "evaluations/interview_cases.json").read_text(encoding="utf-8"))
    results = [score_case(case) for case in cases]
    output = {"case_count": len(results), "evidence_coverage": round(sum(item["evidence_coverage"] for item in results) / len(results), 4) if results else 0.0, "results": results}
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
