from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.knowledge.catalog_validator import validate_catalog_file


def main() -> int:
    catalog_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "app" / "knowledge" / "gigw_clauses.json"
    result = validate_catalog_file(catalog_path)
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0 if result.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())

