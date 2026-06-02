# GIGW Knowledge Catalog

The clause catalog is the source of truth for the auditor. RAG should index this
catalog; it should not replace it.

Current flow:

```text
Official GIGW source
-> structured clause catalog
-> scanner finding references clause_id
-> JSON/HTML report cites evidence and clause metadata
-> RAG retrieves catalog clauses for explanation and fix generation
```

The current catalog has official, provenance-backed Quality guidelines Q01-Q25,
Accessibility guidelines A01-A50, Cybersecurity guidelines S01-S03, and
Lifecycle guidelines L01-L10. The mandatory checkpoint catalog is complete:

```text
Expected mandatory checkpoints: 88
Quality: 25
Accessibility: 50
Cybersecurity: 3
Lifecycle: 10
```

Run validation:

```powershell
cd C:\Users\suhan\gigw-auditor
.\venv\Scripts\python.exe scripts\validate_clause_catalog.py
```

The catalog is marked `official_full`, so the validator treats missing expected
clauses and missing provenance as errors.

RAG comes after this catalog foundation:

1. Validate `app/knowledge/gigw_clauses.json`.
2. Convert each clause into a retrievable document.
3. Build a vector index from clause text and actions.
4. Retrieve clauses for scanner findings and report explanations.
5. Constrain local LLM output to retrieved clauses plus observed evidence.
