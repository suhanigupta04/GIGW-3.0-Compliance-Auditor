# Dashboard Runbook

## Start

```powershell
cd C:\Users\suhan\gigw-auditor
.\.venv\Scripts\python.exe -m streamlit run app\ui\dashboard.py
```

Open `http://127.0.0.1:8501`.

## What The Dashboard Does

- submits one complete audit,
- shows crawl progress,
- displays the audit findings,
- exposes the audit scope and major acquisition failures,
- allows JSON and HTML report download,
- lists stored recent runs.

## Important Boundary

The dashboard runs the evidence pipeline, implemented deterministic checks, and
the configured fail-closed AI adapter. By default, the adapter is `none`, so AI
tasks abstain instead of producing findings. Detailed technical acquisition data
is preserved in the downloadable JSON report and audit artifacts.

## Optional AI Adapter Modes

Local catalog-grounded NLP judgement:

```powershell
$env:GIGW_AUDITOR_AI_ADAPTER = "local_rag"
```

Local VLM judgement through Ollama-compatible vision model:

```powershell
$env:GIGW_AUDITOR_AI_ADAPTER = "ollama_vision_json"
$env:GIGW_AUDITOR_AI_MODEL = "llava"
$env:GIGW_AUDITOR_AI_ENDPOINT_URL = "http://127.0.0.1:11434"
```

Layered local routing, where NLP and VLM tasks go to separate adapters:

```powershell
$env:GIGW_AUDITOR_AI_ADAPTER = "layered_local"
$env:GIGW_AUDITOR_AI_MODEL = "llava"
$env:GIGW_AUDITOR_AI_ENDPOINT_URL = "http://127.0.0.1:11434"
```

## Seed Q01/Q02 Visual Benchmark Review Cases

After a completed audit, locate the persisted `ai_task_plan.json` under the run
artifact folder. Then seed review cases for visual clauses:

```powershell
.\.venv\Scripts\python.exe scripts\seed_ai_benchmark.py data\audit_artifacts\<audit_id>\ai_task_plan.json -o data\benchmarks\q01_q02_visual_seed.json --visual-only --clause Q01 --clause Q02 --source-label <audit_id>
```

The generated file is a review template, not ground truth. Mark cases as
`reviewed` only after manually confirming expected status, required evidence IDs,
required visual input IDs, confidence limits, and rubric-specific reasoning.

## Troubleshooting

Run:

```powershell
.\.venv\Scripts\python.exe scripts\health_check.py
.\.venv\Scripts\python.exe -m pytest -q
```

Audit data is stored under `data\audit_artifacts` and
`data\audit_runs.sqlite3`.
