from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.knowledge.gap_analysis import build_guideline_gap_analysis


def main() -> None:
    output_path = Path("data/guideline_gap_analysis.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    analysis = build_guideline_gap_analysis()
    output_path.write_text(
        json.dumps(analysis, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "written": str(output_path),
                "clause_count": analysis["clause_count"],
                "summary": analysis["summary"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
