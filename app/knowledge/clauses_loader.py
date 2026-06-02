from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Iterable

from app.core.enums import Domain
from app.core.models import Clause


DEFAULT_CATALOG_PATH = Path(__file__).with_name("gigw_clauses.json")


class ClauseCatalogError(ValueError):
    pass


class ClauseCatalog:
    def __init__(self, metadata: dict, clauses: Iterable[Clause]) -> None:
        clauses_list = list(clauses)
        self.metadata = metadata
        self._clauses = {clause.clause_id: clause for clause in clauses_list}
        if len(self._clauses) != len(clauses_list):
            raise ClauseCatalogError("Duplicate clause IDs found in GIGW catalog.")

    @classmethod
    def load(cls, path: Path = DEFAULT_CATALOG_PATH) -> "ClauseCatalog":
        payload = json.loads(path.read_text(encoding="utf-8"))
        clauses = [Clause.from_dict(item) for item in payload.get("clauses", [])]
        if not clauses:
            raise ClauseCatalogError(f"No clauses found in {path}.")
        return cls(metadata=payload.get("metadata", {}), clauses=clauses)

    def get(self, clause_id: str) -> Clause | None:
        return self._clauses.get(clause_id)

    def require(self, clause_id: str) -> Clause:
        clause = self.get(clause_id)
        if clause is None:
            raise ClauseCatalogError(f"Clause {clause_id} is not present in the catalog.")
        return clause

    def all(self) -> list[Clause]:
        return list(self._clauses.values())

    def by_domain(self, domain: Domain) -> list[Clause]:
        return [clause for clause in self._clauses.values() if clause.domain == domain]


@lru_cache(maxsize=1)
def get_clause_catalog() -> ClauseCatalog:
    return ClauseCatalog.load()
