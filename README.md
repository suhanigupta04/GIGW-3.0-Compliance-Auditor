# GIGW AuditAI

GIGW AuditAI is an AI-driven GIGW 3.0 public website pre-audit system. It
accepts a website URL, collects public evidence, maps that evidence to the
official 88-clause GIGW catalog, runs deterministic/browser/accessibility/
document/security/AI-assisted judgement layers, and produces JSON plus HTML
reports with clause-linked findings.

The project is designed as a pre-audit tool, not a replacement for an official
STQC/NIC certification process. Public evidence is scored when it is available;
backend-only and owner-evidence requirements are tracked separately so the tool
does not invent unsupported failures.

## Runtime Pipeline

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

## Fresh Setup

Use the project-local virtual environment. From PowerShell:

```powershell
cd C:\Users\suhan\gigw-auditor
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm install
.\.venv\Scripts\python.exe -m playwright install chromium
```

Useful dependency commands:

```powershell
.\.venv\Scripts\python.exe -m pip list
.\.venv\Scripts\python.exe -m pip freeze
.\.venv\Scripts\python.exe -m pip check
```

If a developer intentionally wants to regenerate a fully pinned local freeze
file for their own machine, run:

```powershell
.\.venv\Scripts\python.exe -m pip freeze > requirements-freeze.txt
```

`requirements.txt` remains the reviewed project dependency input. The freeze
file is machine/environment output and should be reviewed before committing.

## Run Dashboard

```powershell
cd C:\Users\suhan\gigw-auditor
.\.venv\Scripts\streamlit.exe run app\ui\dashboard.py --server.port 8506 --server.address 127.0.0.1
```

Open: <http://127.0.0.1:8506>

## Validate Before Handoff

```powershell
.\.venv\Scripts\python.exe scripts\health_check.py
.\.venv\Scripts\python.exe scripts\verify_axe_runtime.py
.\.venv\Scripts\python.exe -m pytest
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

The current system has a working evidence pipeline, background audit queue,
multi-page crawler, selected-page Playwright rendering, axe-core integration,
document inventory/extraction, passive security evidence, evidence graph,
official clause catalog, automation matrix, AI task planning, local AI
adapters, scoring gate, dashboard, audit history, and report generation. See
`progress.md` for the chronological engineering record.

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

The dashboard and HTML report now use one shared 88-clause public pre-audit
summary. Accepted failures are counted as failures; accepted passes are counted
as passes; accepted feature-absent public checks are counted as passed.
Backend/manual, unsupported, and partial-evidence rows are accounted for but
are not counted as pass. Detailed technical accounting remains available in
JSON and dashboard expanders.
