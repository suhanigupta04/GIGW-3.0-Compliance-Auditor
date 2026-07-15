from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.model_preflight import preflight_ai_model


def main() -> int:
    result = preflight_ai_model().to_dict()
    print(json.dumps(result, indent=2))
    return 0 if result["ready_to_benchmark"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
