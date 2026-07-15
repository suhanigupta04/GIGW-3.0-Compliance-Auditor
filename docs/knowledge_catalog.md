# GIGW Knowledge Catalog

The clause catalog is the source of truth for the auditor. RAG should index this
catalog; it should not replace it.

The automation matrix is the engineering control layer for how each official
clause can be tested. It references the catalog by `clause_id`; it does not
change or override official GIGW text.

Important policy:

```text
Evaluator Action saying "manual test" does not make a clause manual-only.
It means the official evaluator is the final authority.
Our tool still targets maximum defensible automation first.
Manual review is a confidence/authenticity gate, not the default method.
```

Current flow:

```text
Official GIGW source
-> structured clause catalog
-> automation matrix defines target automation, evidence, tools, AI role and confidence ceiling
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

Current target automation split:

```text
Manual primary method: 0
AI-assisted: 32
External tool / browser / accessibility engine: 38
Deterministic automated rule: 9
Backend evidence automation required: 9
```

Current primary method split:

```text
Browser automation: 27
Retrieval-grounded NLP judgement: 21
VLM judgement: 11
Accessibility engine: 10
Rule: 9
Backend evidence audit: 9
Passive security: 1
```

Current implementation split:

```text
Implemented in code: 5
Partially implemented signal checks: 13
Backend evidence workflow required: 8
Planned, not yet implemented: 62
```

Important distinction:

```text
Target automation = what the system is designed to automate with defensible evidence.
Current implementation = what the code actually checks today.
```

Several current checks intentionally return `partial`, not `pass`, when the
scanner only proves a shallow signal. For example, a Contact Us link proves that
a contact path exists; it does not prove that address, phone, email, timings and
page coverage satisfy the official clause. This conservative behavior is
deliberate.

Run validation:

```powershell
cd C:\Users\suhan\gigw-auditor
.\.venv\Scripts\python.exe scripts\validate_clause_catalog.py
.\.venv\Scripts\python.exe scripts\validate_automation_matrix.py
```

The catalog is marked `official_full`, so the validator treats missing expected
clauses and missing provenance as errors.

Catalog provenance has two deliberately separate integrity concepts:

```text
catalog_record_hash
  = SHA-256 of the normalized catalog transcription, official references,
    guideline version and source-location metadata.

source_text_hash
  = SHA-256 of a separately stored and verified raw official-source excerpt.
```

Every current clause has a validated `catalog_record_hash`. `source_text_hash`
remains null because raw official-source excerpts have not yet been ingested
and independently verified. The system must not present a catalog-record hash
as proof that the transcription is identical to the external official page.

After an intentional, reviewed catalog transcription change, recompute the
record hashes and re-run validation:

```powershell
.\.venv\Scripts\python.exe scripts\update_catalog_record_hashes.py
.\.venv\Scripts\python.exe scripts\validate_clause_catalog.py
```

RAG comes after this catalog foundation:

1. Validate `app/knowledge/gigw_clauses.json`.
2. Validate `app/knowledge/automation_matrix.json`.
3. Convert each clause into a retrievable document.
4. Build a vector index from clause text and actions.
5. Retrieve clauses for scanner findings and report explanations.
6. Constrain local LLM output to retrieved clauses plus observed evidence.

Automation principles:

```text
AI is a core audit layer: NLP, VLM, RAG mapping, document/OCR judgement,
confidence scoring, explanations and fixes.
AI must not invent compliance requirements.
Compliance labels must be grounded in observed evidence and official clauses.
Backend-only requirements cannot be marked pass from public crawl evidence.
Confidence ceilings in the matrix cap AI-assisted conclusions.
Page-level evidence must be preserved before site-level aggregation.
```
