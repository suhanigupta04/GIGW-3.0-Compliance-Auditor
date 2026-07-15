# GIGW AuditAI

GIGW AuditAI is an evidence-first GIGW 3.0 pre-audit system. It collects
auditable public-website evidence, runs the checks that are currently
implemented, and reports only observed results. It is not yet a complete GIGW
compliance determination and it does not currently run a production AI model.

## Current Runtime

```text
URL validation
  -> persistent local background audit job
  -> prioritized multi-page crawl
  -> selected-page browser rendering
  -> accessibility, link, document and passive-security acquisition
  -> persisted artifacts and page-linked evidence graph
  -> 88-clause execution plan
  -> implemented deterministic/browser/accessibility clause checks
  -> decision-integrity validation
  -> JSON and HTML reports
```

The official 88-clause catalog and automation matrix define the target system.
Each current finding is linked directly to its exact catalog clause ID. Planned
methods in the automation matrix describe intended engineering direction; they
do not claim that those methods already run.

The clause executor registry reports which official clauses currently have an
executable adapter path. Executor coverage is not the same as a full compliance
judgement; final results still pass through the execution plan and audit-engine
integrity gate.

The orchestrator runs current clause adapters through a single execution path
and stores a per-run `clause_execution.json` trace showing which adapter layers
ran and which optional layers were skipped because evidence was unavailable.

## Run

```powershell
.\.venv\Scripts\python.exe -m streamlit run app\ui\dashboard.py
```

## Validate

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\health_check.py
```

## Main Areas

- `app/crawler`: HTTP crawl, robots/sitemap handling, prioritization, rendered acquisition and link checks.
- `app/accessibility`: rendered and axe-core accessibility evidence.
- `app/documents`: bounded public-document download and extraction.
- `app/security`: passive TLS and response-header evidence.
- `app/evidence`: evidence graph, completeness assessment and VLM input manifest.
- `app/knowledge`: official clause catalog, automation matrix and validation.
- `app/scanners`: currently implemented clause checks.
- `app/pipeline`: audit orchestration, validation, jobs and crawl resume.
- `app/storage`: SQLite audit history and evidence artifact persistence.
- `app/reports`: machine-readable JSON and human-readable HTML reports.
- `app/ui`: Streamlit dashboard.

## Project Truth

Useful acquisition infrastructure is working and tested. Most final
clause-specific judgements, production OCR, multilingual comparison, and the
production NLP/VLM/LLM layer remain to be built and validated. See
`progress.md` for the canonical chronological engineering record and current status.

The accessibility engine is active in the default audit: axe-core runs on each
rendered page, maps WCAG-tagged violations to official GIGW accessibility
clauses, and creates page-and-selector-linked findings. Incomplete axe checks
remain review items, and axe passes are not overstated as whole-site passes.

The dashboard local worker manager runs two audits concurrently, recovers queued
work after a Streamlit restart, suppresses duplicate active submissions, and
marks abandoned running jobs as errors. A production deployment still requires
an external durable worker queue.

Audit-history and queue queries load only lightweight SQLite metadata. Large
completed JSON and HTML reports are retained in per-run artifact files and
loaded only when a selected run needs them.

A GIGW compliance score is not published while the official clause catalog is
incompletely judged. Diagnostic results across currently scored checks remain
available separately.
