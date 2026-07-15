from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.knowledge.catalog_provenance import (
    CATALOG_RECORD_HASH_ALGORITHM,
    compute_catalog_record_hash,
)
from app.knowledge.clauses_loader import DEFAULT_CATALOG_PATH


def update_catalog_record_hashes(path: Path = DEFAULT_CATALOG_PATH) -> int:
    """Recompute catalog-record hashes after an intentional catalog text update."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    metadata = payload.setdefault("metadata", {})
    metadata["catalog_record_hash_algorithm"] = CATALOG_RECORD_HASH_ALGORITHM
    clauses = payload.get("clauses") or []
    for clause in clauses:
        clause["catalog_record_hash"] = compute_catalog_record_hash(clause)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(clauses)


if __name__ == "__main__":
    updated_count = update_catalog_record_hashes()
    print(f"Updated catalog_record_hash for {updated_count} clauses.")
