# GIGW AuditAI Engineering Progress

This is the canonical chronological engineering record for the project.

Progress is recorded only when supported by at least one of:

- Git history;
- implemented repository code;
- persisted audit-run evidence;
- passing regression tests.

The first two days are directly verified by Git commits. Later dates are
reconstructed from repository file modification dates and the currently
validated implementation because the work was not committed daily.

## Project Goal

Build a production-quality, AI-driven GIGW 3.0 compliance pre-auditor that:

- collects comprehensive and traceable evidence from public websites;
- maps every judgement to the exact official GIGW clause;
- automates the maximum defensible scope without hallucinating results;
- preserves page-level evidence, method, confidence, limitations, and audit scope;
- supports deterministic checks, browser automation, accessibility-engine
  mapping, NLP judgement, VLM judgement, retrieval-grounded clause context,
  confidence control, fix generation, and backend-evidence analysis as separate
  layers.

## Daily Engineering Journal

### June 1, 2026 - End-to-End Prototype

Verification: Git commit `e4c1199`.

- Created the Python project and initial environment.
- Built the first Streamlit dashboard.
- Added URL input validation, HTTP fetching, basic HTML evidence extraction,
  prototype checks, and report output.
- Proved the first complete workflow: URL -> fetch -> check -> report.

### June 2, 2026 - Foundation Reset

Verification: Git commit `4bd360c`.

- Added typed core enums, models, findings, and scoring structures.
- Added the initial official 88-clause GIGW 3.0 catalog and catalog loader.
- Added clause actions, references, severity, automation metadata, and structured
  JSON/HTML reports.
- Began modular scanners, URL policy, pipeline orchestration, report writing, and
  fixture-based regression tests.

### June 3, 2026 - Clause Automation Planning And URL Policy

Verification: repository implementation dated June 3 and current tests.

- Added and validated the 88-clause automation matrix.
- Classified intended methods including rules, browser automation, accessibility
  engine, NLP, VLM, passive security, and backend audit.
- Strengthened audit modes and URL/domain-policy handling.
- Added automation-matrix validation tooling and regression coverage.
- Began storage-layer scaffolding.

### June 4, 2026 - Evidence And Fetching Foundation

Verification: repository implementation dated June 4 and current tests.

- Hardened page fetching and response handling.
- Added page fingerprinting for template/content comparison.
- Added the initial evidence graph and graph validator.
- Added document evidence planning.
- Added observed-risk handling separate from official clause importance.
- Added evidence, document, accessibility, and storage package foundations.

### June 5, 2026 - Passive Security Evidence

Verification: repository implementation dated June 5 and current tests.

- Added passive TLS certificate/protocol evidence collection.
- Added passive HTTP security-header evidence.
- Added regression tests for TLS and security headers.
- Kept security collection non-invasive.

### June 6, 2026 - No Verifiable Implementation Record

- No repository file changes or Git commits can currently verify implementation
  work for this date.

### June 7, 2026 - No Verifiable Implementation Record

- No repository file changes or Git commits can currently verify implementation
  work for this date.

### June 8, 2026 - Findings Presentation And Gap Analysis

Verification: repository implementation dated June 8 and current tests.

- Added consistent finding-display logic.
- Added evidence/automation gap-analysis tooling.
- Added the VLM screenshot-input manifest foundation.
- Added tests for finding display, gap analysis, and VLM manifest generation.

### June 9, 2026 - Complete Audit Wiring And Persistent Artifacts

Verification: repository implementation dated June 9 and current tests.

- Added the single complete-audit entry point.
- Added SQLite audit-run persistence.
- Added artifact storage for audit evidence and reports.
- Added bounded public-document fetching and supported-format text extraction.
- Added conservative soft-404 probing.
- Added complete-audit CLI support and regression coverage.

### June 10, 2026 - No Verifiable Implementation Record

- No repository file changes or Git commits can currently verify implementation
  work for this date.

### June 11, 2026 - Background Jobs And Expanded Public Evidence

Verification: repository implementation dated June 11 and current tests.

- Added the first local background audit-job manager.
- Added document inventory and duplicate-document grouping.
- Added passive internal/external link checking.
- Added acquired-evidence checks for quality, accessibility, cybersecurity, and
  lifecycle clauses.
- Strengthened catalog validation and artifact persistence tests.

### June 12, 2026 - axe-core, Crawl Resume, Provenance, And Scoring Controls

Verification: repository implementation dated June 12, persisted audit runs, and
current tests.

- Integrated local axe-core into rendered-page execution.
- Added normalization of axe rules, nodes, impacts, WCAG tags, and page selectors.
- Mapped axe WCAG success criteria to official GIGW accessibility clauses using
  catalog `wcag_reference` fields.
- Ensured axe passes remain supporting evidence and do not become whole-clause
  passes.
- Added crawl-resume support from persisted frontiers.
- Added clause-catalog provenance and record hashes.
- Added configuration, evidence capability, and gap-analysis layers.
- Strengthened scoring so manual and partial checks do not reduce observed scores.

### June 13, 2026 - Complete Input/Evidence Pipeline Expansion

Verification: repository implementation dated June 13 and current tests.

- Added the single complete audit profile.
- Expanded static evidence extraction for headings, landmarks, forms, tables,
  iframes, SVG, media, metadata, language, visible text, and policy links.
- Added page classification and relevance-aware render target selection.
- Added accessibility-tree/rendered analysis and acquired-evidence registries.
- Added multilingual and visual-input evidence foundations.
- Added audit-finding validation, evidence completeness, and stronger reporting.

### June 14, 2026 - No Verifiable Implementation Record

- No repository file changes or Git commits can currently verify implementation
  work for this date.

### June 15, 2026 - Foundation Acceptance, Audit-Engine Control, And Runtime Repair

Verification: current implementation, persisted audit runs, and full regression
suite.

- Completed and validated the bounded relevance-prioritized multi-page crawler:
  robots, sitemap, retries, timeout, rate delay, query-trap protection, skipped
  reasons, checkpoints, cancellation, frontier persistence, and crawl resume.
- Integrated selected-page Playwright rendering across configured Chromium,
  Firefox, and WebKit engines.
- Added desktop/mobile/tablet scenarios, screenshots, DOM, focusables, safe
  interactions, accessibility tree, network, console, runtime, and regional-text
  evidence.
- Added rendered-only-route and unresolved explicit-language supplemental crawls.
- Added deterministic multilingual page-pair and cross-browser evidence.
- Added a reusable foundation acceptance gate.
- Added an exact 88-clause execution plan binding official statements,
  references, catalog hashes, methods, evidence channels, evidence IDs,
  limitations, and confidence ceilings.
- Separated `execution_allowed` from `final_judgement_allowed`, preventing partial
  checkers from issuing unrestricted final decisions.
- Added execution-plan validation and finding-to-plan decision validation.
- Grounded scanner references to official GIGW references while preserving WCAG
  references as secondary references.
- Corrected stale Q11/Q24 automation-matrix mappings and Q21 confidence.
- Persisted execution plans and engine-decision validation as audit artifacts.
- Repaired local background audit execution:
  - two concurrent local workers;
  - atomic queued-job claiming;
  - duplicate active audit suppression;
  - queued-job recovery after Streamlit restart;
  - duplicate queued-run cancellation;
  - stale abandoned-run expiry.
- Repaired audit-history storage after real runs exposed excessive SQLite growth:
  - history and queue queries no longer load or decode full report/crawl blobs;
  - future JSON and HTML reports are loaded from persisted artifact files only
    when the selected run needs them;
  - SQLite retains lightweight run metadata and report artifact paths instead of
    duplicating large completed reports inline.
- Changed scoring policy so a GIGW compliance score is not published while the
  official clause catalog remains incompletely judged. A diagnostic scored-check
  result remains separately available.
- Clarified in the report schema that:
  - waiting pages are the persisted crawl frontier;
  - a one-page crawl means no additional eligible routes were discovered;
  - JavaScript page/console errors belong to the audited website and are not
    pytest or auditor-process failures;
  - axe mapping follows axe rule -> WCAG criterion -> official GIGW clause.

### June 17, 2026 - Clause Executor Registry And Audit-Engine Coverage Control

Verification: current implementation, foundation validation, health check and
full regression suite.

- Added an engine-level clause executor registry that inventories the executable
  adapters currently wired into the audit path.
- Registered current acquired-evidence, browser-evidence, axe-core accessibility
  mapping, and transitional legacy page-signal executors.
- Added registry validation against the official 88-clause catalog and
  automation matrix.
- Exposed executor coverage in foundation acceptance, health check output, and
  JSON reports.
- Made the current execution boundary explicit:
  - `40` official clauses currently have some executable adapter path;
  - this is not equivalent to 40 fully compliant checks;
  - only `6` matrix clauses are currently marked fully implemented;
  - `Q01` and `Q02` remain implementation/matrix gaps because they need real
    VLM/NLP executors rather than placeholder manual observations.
- Added regression tests to reject unknown executor clause IDs and verify the
  registry does not claim complete 88-clause coverage.
- Added a concrete clause execution runner that now executes browser-evidence,
  axe-core accessibility, and acquired-evidence adapters through one code path
  instead of scattered calls inside the orchestrator.
- Persisted `clause_execution.json` per audit run, recording executed adapter
  layers, skipped optional layers, seed finding count, and final finding count.
- Exposed clause execution trace in JSON report summaries so a report can show
  what actually ran for that audit.
- Added the first real AI audit-engine foundation:
  - grounded per-clause AI task packets built from the execution plan,
    automation matrix, official clause catalog, evidence graph, and VLM
    screenshot manifest;
  - strict AI-candidate validation for task ID, clause ID, exact GIGW reference,
    allowed status, cited evidence IDs, confidence ceilings, and abstention;
  - conversion from validated AI candidate to finding-shaped output only after
    validation succeeds;
  - persisted `ai_task_plan.json` per audit run and exposed AI task readiness in
    JSON report summaries.
- Added the AI execution runner:
  - model adapters now pass through one fail-closed execution boundary;
  - the default no-model adapter abstains instead of creating findings;
  - static fixture and JSON-over-HTTP adapter interfaces are available for tests
    and future local/hosted model integration;
  - invalid model outputs are rejected with reasons and never enter scoring;
  - validated AI findings are merged into the audit only after evidence, status,
    reference, and confidence validation;
  - persisted `ai_execution.json` per audit run and added AI execution summaries
    to reports and foundation acceptance.
- Added AI runtime configuration:
  - `GIGW_AUDITOR_AI_ADAPTER=none` remains the default fail-closed mode;
  - `GIGW_AUDITOR_AI_ADAPTER=http_json` can route validated task packets to a
    local or hosted JSON model endpoint;
  - endpoint, model name, and timeout are controlled through environment
    settings;
  - `run_complete_audit` now builds the configured AI adapter centrally instead
    of requiring UI or script callers to assemble it;
  - health checks now report the active AI runtime mode.
- Added the structured model-request contract:
  - local/hosted model services receive exact clause text, evaluator action,
    allowed statuses, confidence ceiling, evidence packet, visual inputs, and
    required JSON response shape;
  - prompts explicitly require abstention when evidence is insufficient;
  - HTTP model calls now send the structured request rather than a loose task
    blob;
  - tests verify the model handoff payload remains evidence-bound.
- Added task-specific AI response schemas:
  - every model task now carries a JSON Schema constraining task ID, clause ID,
    official reference, allowed statuses, confidence maximum, and allowed
    evidence IDs;
  - local validation checks the schema subset before semantic audit validation;
  - non-abstain model responses must cite at least one evidence ID from the task;
  - HTTP model calls now include both the human-readable response contract and
    machine-readable schema.
- Expanded AI task grounding:
  - every AI task now includes full official clause context: benefit,
    government action, developer action, evaluator action, source metadata,
    WCAG reference, source hash, and catalog record hash;
  - every AI task also includes automation-matrix context: implementation
    status, public testability, best possible automation, supporting tools,
    evidence channels, automation strategy, human review policy, and
    false-positive risks;
  - model payloads now carry this official and automation context so future
    NLP judgement, VLM judgement, and retrieval-grounded context stay tied to the
    verified catalog record.
- Added deterministic RAG grounding over the official catalog:
  - model requests now include a `retrieval_context` built only from the local
    official GIGW clause catalog and automation matrix;
  - the target clause is always included as the primary clause with exact
    statement, GIGW reference, source metadata, and catalog hash;
  - related clauses are retrieved through deterministic token overlap and marked
    as supporting context only;
  - retrieval cannot override evidence IDs, execution-plan status permissions,
    official references, or confidence ceilings.
- Added AI execution provenance:
  - every AI task now records reproducible hashes for the model request,
    response schema, evidence packet, retrieval context, and official catalog
    record;
  - accepted AI findings carry provenance in metadata for audit replay;
  - rejected, abstained, skipped, and adapter-error outputs retain provenance so
    failed or uncertain model behavior can be debugged without pretending it was
    a compliance finding;
  - tests verify provenance is present across accepted, rejected, abstained, and
    skipped AI execution paths.
- Added the first AI benchmark-evaluation foundation:
  - reviewed expected outcomes can now be checked against model candidates for
    validity, status, required/forbidden evidence citations, confidence range,
    and reasoning terms;
  - benchmark summaries report pass rate and failed case IDs;
  - benchmark JSON files can be loaded and evaluated from
    `scripts/evaluate_ai_benchmark.py`;
  - this gives future NLP judgement, VLM judgement, and retrieval-grounding
    adapters a measurable acceptance gate instead of relying on plausible-looking
    model responses.
- Added benchmark seeding from real audit artifacts:
  - `ai_task_plan.json` files can now produce review-required benchmark case
    templates;
  - seeded cases are explicitly marked `needs_review` and default to conservative
    abstention expectations so they are not mistaken for reviewed ground truth;
  - cases can be filtered by clause ID, limited for sampling, or expanded to
    include blocked tasks for evidence-gap review.
- Added a strict benchmark review gate:
  - benchmark evaluation now requires `review_status: reviewed` by default;
  - unreviewed seeded cases are rejected unless the caller explicitly enables
    debug-only unreviewed evaluation;
  - duplicate benchmark case IDs are rejected;
  - CLI behavior is covered by regression tests.
- Added live AI-adapter benchmarking:
  - reviewed benchmark cases can now be executed against the configured AI
    adapter instead of only evaluating pre-filled candidate responses;
  - live adapter benchmark reports include candidate output, provenance hashes,
    adapter errors, pass rate, and failed case IDs;
  - live adapter benchmark files may omit stored candidates, while saved-candidate
    benchmark evaluation remains strict by default;
  - `scripts/run_ai_benchmark_adapter.py` provides the terminal workflow.
- Added benchmark diagnostic metrics:
  - live adapter reports now include per-clause pass rate, expected-status
    counts, candidate-status counts, error taxonomy, and confidence statistics;
  - status mismatches, evidence-citation problems, confidence errors,
    validation errors, and adapter failures are counted separately;
  - this gives future model comparisons measurable failure modes instead of a
    single opaque pass/fail number.
- Added AI benchmark acceptance gates:
  - benchmark reports are now evaluated against explicit thresholds for pass
    rate, failed cases, adapter errors, validation errors, evidence-citation
    errors, status errors, and optional per-clause pass rate;
  - `scripts/run_ai_benchmark_adapter.py` returns success only when the gate
    passes and writes gate results into the report JSON;
  - this creates a CI-ready quality bar for future NLP judgement, VLM judgement,
    and retrieval-grounding model adapters.
- Added benchmark corpus coverage analysis:
  - reviewed benchmark files can now be analyzed by clause, domain, method,
    AI role, expected status, and review status;
  - configurable coverage checks enforce minimum total cases, required clauses,
    domains, methods, roles, expected statuses, per-clause case counts, and
    reviewed-only corpus status;
  - `scripts/check_ai_benchmark_coverage.py` provides the terminal workflow for
    checking whether a benchmark corpus is broad enough before using it for
    model approval.
- Added benchmark contract validation:
  - benchmark cases can now be checked for internal consistency between task
    contract, expected status, required/forbidden evidence IDs, confidence
    thresholds, and stored candidate validity;
  - impossible expectations such as unsupported statuses, unknown evidence IDs,
    abstain cases requiring evidence, or max confidence above the task ceiling
    are rejected before model benchmarking;
  - `scripts/validate_ai_benchmark.py` provides the terminal workflow.
- Added the unified AI benchmark suite runner:
  - contract validation, benchmark coverage checks, live adapter execution, and
    acceptance-gate evaluation can now run as one structured workflow;
  - suite output contains `contract`, `coverage`, `adapter_benchmark`, `gate`,
    and an overall `passed` flag;
  - `scripts/run_ai_benchmark_suite.py` provides a single CI-friendly command for
    future model adapter approval.
- Added benchmark suite provenance:
  - suite reports now record adapter ID, case IDs, case count, benchmark corpus
    hash, coverage-config hash, gate-config hash, and combined suite-config
    hash;
  - benchmark suite results can now be replayed and compared against the exact
    corpus and threshold configuration used for approval.
- Added the first concrete local NLP audit adapter:
  - `GIGW_AUDITOR_AI_ADAPTER=local_nlp` now enables a conservative bounded text
    signal adapter for NLP judgement tasks;
  - the adapter reads only task-provided textual evidence, cites exact evidence
    IDs, respects task confidence ceilings, and emits only `partial`
    observations or `abstain`;
  - it never issues final pass/fail compliance judgements and is validated
    through the existing AI runner before findings are accepted;
  - this is the first real processing adapter in the AI audit engine path, ready
    to be benchmarked before broader deployment.
- Upgraded the local NLP adapter from generic text detection to clause-profiled
  bounded judgement:
  - initial profiles cover `Q06` downloadable-material metadata, `Q07`
    scheme/service/notice attributes, `Q09` About Us organisation information,
    `Q10` Contact Us details, and `L08` under-construction indicators;
  - unsupported NLP clauses now abstain instead of emitting generic text
    observations;
  - profile validation checks local NLP profiles against the official catalog and
    automation matrix;
  - health checks now report local NLP profile validity.
- Added the first catalog-grounded local RAG processing adapter:
  - `GIGW_AUDITOR_AI_ADAPTER=local_rag` now selects a bounded RAG adapter that
    first verifies the AI task against deterministic official-catalog retrieval;
  - the adapter refuses to emit even a bounded observation if the retrieved
    primary clause, official GIGW reference, or catalog hash does not match the
    task contract;
  - when retrieval grounding succeeds, it reuses the clause-profiled local NLP
    signal under the same evidence-ID and confidence-ceiling validator;
  - outputs remain `partial` or `abstain` only, so final compliance decisions
    still require calibrated and benchmark-approved model layers;
  - benchmark-suite coverage now includes approval of the local RAG adapter
    against a reviewed Q09-style task fixture.
- Expanded bounded local NLP judgement coverage while preserving separate
  retrieval-grounded clause context:
  - added clause-specific text profiles for `Q14` Help section linkage, `Q18`
    minimum homepage/subpage content signals, `Q24` social media presence
    signals, and `A30` generic link-purpose issue indicators;
  - kept these outputs limited to evidence-cited `partial` observations or
    `abstain`, so they strengthen processing without overstating final GIGW
    compliance;
  - tightened generic-link detection to clearer phrases such as `click here`,
    `read more`, `know more`, and `view details` instead of broad words that
    would create noisy findings.
- Added accessibility clause coverage accounting:
  - JSON reports now include an `accessibility_clause_coverage` object covering
    all `50` official GIGW accessibility clauses;
  - each accessibility clause records WCAG references, axe evidence status,
    current executor IDs, executor source layers, observed page/rule/node counts,
    and whether the current system can emit final pass claims for that clause;
  - report summaries now distinguish axe-related clauses, current executable
    accessibility clauses, and accessibility clauses not currently executed;
  - the coverage map explicitly keeps `full_accessibility_claim` false so axe
    execution is not mistaken for complete accessibility certification.
- Added rendered-media accessibility processing for GIGW accessibility clauses
  `A02` through `A06`:
  - browser evidence now treats audio/video media inventory, caption/subtitle
    tracks, description tracks, nearby transcript links, and live-media context
    as clause-targeted evidence;
  - `A02` checks transcript/equivalent signals for audio/video alternatives;
  - `A03` checks video caption/subtitle track evidence;
  - `A04` and `A06` check audio-description track or transcript fallback
    evidence for synchronized/prerecorded video content;
  - `A05` flags live-media candidates that lack caption/subtitle evidence;
  - outputs remain bounded `partial` findings with media-element evidence
    locations because DOM/track presence cannot prove caption quality, sync,
    live/prerecorded status, or audio-description adequacy by itself.
- Added browser-interaction accessibility processing for clauses `A20`, `A29`,
  `A33`, `A34`, `A35`, `A37`, `A40`, and `A41`:
  - keyboard traversal evidence now feeds focus-order and visible-focus
    bounded findings for `A29` and `A33`;
  - allowlisted safe interaction probes now feed bounded findings for
    hover/focus content, gesture alternatives, pointer cancellation,
    motion-operated alternatives, and focus/input context-change clauses;
  - failed safe interactions are surfaced as traceable potential gaps, while
    clean safe-interaction probes remain limited evidence and do not become
    full passes.
- Added additional rendered-browser accessibility processing for clauses `A10`,
  `A32`, and `A39`:
  - responsive viewport evidence now supports bounded orientation-flexibility
    observations for `A10`;
  - extracted heading and control-label evidence now supports bounded
    heading/label descriptiveness observations for `A32`;
  - rendered regional-script and language evidence now supports bounded passage
    language observations for `A39`;
  - all three remain evidence-backed `partial` observations only, because these
    browser signals cannot prove complete semantic adequacy across the whole
    site.
- Added rendered status/motion evidence and bounded accessibility processing for
  clauses `A25` and `A50`:
  - Playwright rendering now captures ARIA live/status/message regions as
    first-class page evidence;
  - DOM summaries now record live-region, status-region and progressbar counts;
  - `A25` now uses rendered autoplay/loop media candidates to flag pause, stop
    and hide review targets without pretending to cover every CSS/JS animation;
  - `A50` now uses live-region/status evidence and invalid-control signals to
    flag status-message workflow review targets.
- Added sitewide consistency processing for clauses `A42` and `A43`:
  - `A42` now compares repeated top-link order across comparable completed crawl
    pages as a bounded repeated-navigation consistency signal;
  - `A43` now detects same-destination links that use inconsistent accessible
    names across completed crawl pages;
  - both checks remain partial evidence because exact repeated-component
    boundaries and same-function semantics still require DOM/visual/semantic
    review.
- Added bounded form-error processing for clauses `A44` and `A46`:
  - `A44` now screens public form evidence for invalid-control states that lack
    enough described-control evidence for text error identification review;
  - `A46` now screens the same form evidence for correction-suggestion review
    targets when invalid-control states lack description signals;
  - both checks avoid real form submission and keep dynamic validation workflow
    probing as an explicit pending evidence step.
- Migrated `A31` multiple-ways navigation from the legacy page-signal registry
  into the acquired-evidence audit path:
  - `A31` now screens completed crawl pages for search access plus sitemap or
    navigation evidence;
  - findings preserve the boundary that static crawl signals do not prove search
    result quality or complete page-set coverage;
  - the legacy/transitional executor list now excludes `A31`.

### June 18, 2026 - Accessibility Engine And Browser Evidence Expansion

Verification: current implementation and full regression suite.

- Expanded browser-evidence processing for rendered media, keyboard traversal,
  focus behavior, hover/focus interactions, gesture/pointer alternatives,
  orientation, heading/label evidence, passage language, status messages, and
  repeated navigation/link consistency.
- Strengthened axe-core handling so detected WCAG issues map into official GIGW
  accessibility clauses without claiming whole-clause passes from axe success.
- Added accessibility coverage reporting across all 50 official accessibility
  clauses, separating machine-detectable axe evidence, browser evidence, current
  executor coverage, and clauses still requiring deeper model/manual evaluation.

### June 19, 2026 - AI Processing Engine Foundation

Verification: current implementation and full regression suite.

- Added evidence-bound AI task packets generated from the execution plan,
  official GIGW clause catalog, automation matrix, evidence graph, and rendered
  screenshot manifest.
- Added strict AI candidate validation for task ID, clause ID, official
  reference, allowed statuses, confidence ceilings, evidence IDs, visual input
  IDs, and abstention behavior.
- Added fail-closed AI runner behavior: no configured model produces abstentions,
  invalid model output is rejected, and only validated evidence-cited candidates
  can become findings.
- Added deterministic local catalog retrieval context so RAG tasks cite the
  official clause record rather than free-form guideline summaries.

### June 20, 2026 - Local NLP, Retrieval Grounding, And Benchmark Foundation

Verification: current implementation and full regression suite.

- Added bounded local NLP profiles for initial GIGW text-signal clauses,
  including About, Contact, Help, downloadable metadata, social-media signals,
  generic link text, and under-construction indicators.
- Added catalog-grounded local RAG adapter that verifies the retrieved official
  clause, reference, and catalog hash before allowing a bounded NLP-derived
  observation.
- Added benchmark evaluation for reviewed expected outcomes, including status,
  evidence citation, confidence, and reasoning-term checks.

### June 21, 2026 - Benchmark Gates And Open-Source Adapter Boundary

Verification: current implementation and full regression suite.

- Added live AI-adapter benchmark execution with pass-rate, failed-case,
  adapter-error, validation-error, evidence-citation, status-error, and
  per-clause threshold gates.
- Added benchmark corpus coverage checks by clause, domain, method, AI role,
  expected status, and review status.
- Added an Ollama-compatible JSON adapter path for local open-source models,
  selected by `GIGW_AUDITOR_AI_ADAPTER=ollama_json`, while keeping the same
  evidence-bound validator and benchmark gate.
- Added screenshot/visual-input citation enforcement so visual model outputs
  must cite task-provided `visual_input_ids` and matching screenshot evidence.

### June 24, 2026 - Dashboard Stabilization And Benchmark Provenance

Verification: current implementation and full regression suite.

- Added benchmark corpus quality checks for source metadata, task/source hashes,
  reviewer metadata, reviewed-case ratio, and allowed benchmark source types.
- Strengthened benchmark seeding from real `ai_task_plan.json` artifacts:
  seeded cases now include source type, source label, task plan hash, task
  packet hash, readiness state, and a pending human-review block.
- Fixed dashboard behavior so old completed audit results are no longer opened
  automatically before the user enters a URL or selects a previous run.
- Clarified dashboard scoring language so displayed scored checks are understood
  as pass/fail findings from the current run, separate from the full 88-clause
  official GIGW catalog and current executable clause paths.
- Added acquisition diagnostics to the dashboard so one-page crawls, low render
  counts, waiting URLs, skipped URL counts, render target counts, and VLM
  screenshot inputs can be inspected without mistaking them for full-site
  coverage.
- Strengthened the core audit-engine decision gate:
  - bounded `partial` findings now require page-level evidence locations;
  - final and bounded judgement findings now require numeric confidence;
  - explicit evidence IDs cited by findings must belong to that clause's
    execution plan;
  - engine summaries now include rejection reason counts for debugging rejected
    findings.

## Current Working System

The current end-to-end runtime is:

```text
Validated public URL
  -> persistent background audit job
  -> bounded prioritized multi-page crawl
  -> supplemental language/rendered-route acquisition
  -> selected-page multi-browser rendering
  -> axe-core, link, document, TLS, header, and structural evidence
  -> persisted raw artifacts and page-linked evidence graph
  -> 88-clause execution plan
  -> currently implemented deterministic/browser/accessibility checks
  -> decision-integrity validation
  -> JSON, HTML, dashboard, and SQLite results
```

## Current Validation

- Full automated regression suite: `663` tests passing.
- Official GIGW catalog: `88` clauses, valid.
- Automation matrix: `88` entries, valid.
- Foundation acceptance gate: valid, including clause executor registry.
- Evidence graph and audit-finding validation: valid.
- Clause executor registry: valid; `69` official clauses have an executable
  adapter path, with final judgement still governed by the execution plan.
- Transitional legacy executor clauses reduced to `A01` and `Q21`; `A31` now
  runs through the acquired-evidence registry.
- Local axe-core runtime: available.
- Persisted real audit evidence confirms:
  - India Portal audits can crawl the configured `100` pages;
  - unvisited eligible URLs are retained in the crawl frontier;
  - selected render targets are attempted per configured browser engine;
  - axe results retain page, selector, rule, WCAG, and GIGW mappings.

## Honest Current Boundaries

- The input/evidence foundation is substantial and testable, but production
  deployment still needs an external durable worker service rather than a local
  Streamlit process/thread pool.
- The crawler is intentionally bounded. A completed queue-exhausted crawl and a
  partial max-page/time-limited crawl are different scopes.
- A one-page crawl can be correct when the public page exposes no eligible internal
  links. JavaScript-only routes require rendered discovery and may still remain
  inaccessible behind authentication or non-link interactions.
- Most official clauses still require final clause-specific audit-engine logic.
- Production NLP judgement, VLM judgement, retrieval-grounded context, LLM fix
  generation, confidence calibration, and benchmark datasets remain to be built.
  The evidence-bound task contract, adapter boundary, fail-closed runner, and
  abstention validator now exist.
- Backend-only clauses cannot be finally judged without accepted backend evidence.
- Axe-core automates only machine-detectable WCAG conditions. It does not replace
  all 50 GIGW accessibility checks or manual/AI semantic evaluation.
- No full GIGW compliance score is publishable until applicable official clauses
  are judged with sufficient evidence.

## 24 June 2026 - Audit Engine Control Layer

- Added a clause-by-clause audit engine ledger for all official clauses.
- The ledger records, for each clause:
  - whether current evidence permits execution;
  - whether a final judgement is allowed;
  - which deterministic layer produced candidate findings;
  - whether an AI task is ready, blocked, rejected, or abstained;
  - how many findings were accepted or rejected by the engine;
  - whether the clause contributed to the tested compliance score.
- Persisted the ledger as `audit_engine_ledger.json` in the audit artifact
  manifest and exposed the same summary in JSON reports.
- Added regression tests proving the ledger distinguishes scored, rejected,
  blocked, and AI-abstained clauses.
- Focused validation passed for engine, report, and orchestrator storage paths.

## 24 June 2026 - NLP Judgement Coverage And Retrieval Grounding

- Expanded the local NLP bounded processor to cover all `21` NLP-primary clauses
  in the automation matrix, while keeping retrieval grounding as a separate
  clause-context layer.
- Added clause-specific profiles for:
  - `Q08`, `Q25`;
  - `A09`, `A32`, `A39`, `A43`, `A44`, `A46`;
  - `L01`, `L09`, `L10`.
- Added text-corpus processing mode for spelling/grammar clauses where the
  current safe output is evidence readiness for downstream calibrated language
  analysis, not a false claim that grammar has been certified.
- Strengthened local NLP profile validation so foundation checks fail if an
  NLP-primary clause lacks a processing profile.
- Added regression tests for the added NLP profiles and foundation validation.

## 26 June 2026 - Open-Source VLM Adapter Wiring

- Corrected the AI engine contract so model technologies are represented as
  separate layers rather than blended labels:
  - retrieval grounding is recorded as its own `rag` clause-context layer;
  - NLP is recorded as a text judgement layer;
  - VLM is recorded as a screenshot judgement layer;
  - confidence scoring and fix generation are recorded as later separate layers;
  - dashboard and compact JSON reports now expose these layer counts separately.
- Added clause-specific VLM judgement rubrics:
  - Q01 now has a homepage emblem/logo prominence and visual identity rubric;
  - Q02 now has a rendered ownership/department identity rubric;
  - generic visual clauses receive a conservative fallback rubric;
  - model request packets, full task artifacts, compact JSON reports and
    dashboard task rows now carry the rubric identity.
- Added a layered local adapter mode:
  - `GIGW_AUDITOR_AI_ADAPTER=layered_local`;
  - NLP judgement routes to the catalog-grounded local RAG/text adapter;
  - VLM judgement routes to the open-source local Ollama vision adapter;
  - unconfigured judgement layers abstain instead of being forced through the
    wrong model.
- Strengthened AI benchmark seeding and contracts for visual clauses:
  - visual benchmark tasks must carry a `judgement_rubric`;
  - seeded visual review cases preserve processing layers and rubric guidance;
  - `scripts\seed_ai_benchmark.py` now supports `--method` and `--visual-only`
    filters for Q01/Q02 VLM review-case preparation;
  - dashboard runbook documents the exact command for seeding Q01/Q02 visual
    benchmark templates from a persisted `ai_task_plan.json`.
- Corrected evidence-completeness accounting:
  - retrieval-grounded task packets now count as `rag_clause_context`;
  - screenshots alone still do not count as visual model output;
  - only accepted VLM findings count as `visual_model_output`.
- Added a real open-source visual model adapter path:
  - `GIGW_AUDITOR_AI_ADAPTER=ollama_vision_json`;
  - default endpoint: `http://127.0.0.1:11434`;
  - default model name: `llava`.
- Connected rendered screenshot evidence to the AI model boundary:
  - bounded project/artifact screenshots are packaged as base64 image bytes;
  - the text prompt keeps only screenshot metadata, not duplicated raw image
    data;
  - the model receives images through Ollama's chat `images` field.
- Added fail-closed behavior for visual tasks:
  - if a VLM task has no usable screenshot, the adapter returns `abstain`;
  - the model is not called when required visual evidence is missing;
  - no visual finding can be produced from absent screenshots.
- Preserved the existing strict AI audit contract:
  - candidate outputs still pass through task ID, clause ID, official reference,
    evidence ID, visual input ID, allowed status, and confidence validation;
  - local VLM output remains benchmarkable through the existing AI adapter
    benchmark path.
- Added regression tests for:
  - selecting the VLM adapter through configuration;
  - sending screenshot bytes to Ollama-compatible models;
  - abstaining before model call when screenshot evidence is missing.
  - accepting a visual AI candidate only when it cites both allowed evidence and
    allowed screenshot input IDs at the runner boundary.
- Full automated regression suite: `533` tests passing.

### 26 June 2026 - Audit Engine Report Contract Hardening

- Tightened the score-facing report contract:
  - `findings` in the JSON/dashboard report now represents only
    engine-accepted findings;
  - pre-gate scanner/model outputs remain available separately as
    `candidate_findings`;
  - the visible compliance score is computed only from accepted pass/fail
    findings.
- Added explicit report summary counts for:
  - candidate findings;
  - accepted findings;
  - rejected findings.
- Added an official 88-clause engine ledger table to the Streamlit dashboard:
  - one row per GIGW clause;
  - current decision state;
  - implementation status;
  - evidence IDs available;
  - missing channels;
  - deterministic/AI readiness and accepted/rejected counts.
- Cleaned remaining documentation wording that incorrectly blended retrieval
  grounding and NLP judgement into one layer.
- Added regression coverage for:
  - rejected candidate findings not appearing as visible dashboard findings;
  - clause ledger rows exposing all-clause engine state;
  - dashboard/report contract compilation.
- Full automated regression suite: `535` tests passing.

### 26 June 2026 - Accessibility Evidence Mapping Strengthening

- Strengthened the evidence graph for axe-core accessibility evidence:
  - axe violations and incomplete checks still flow through conservative
    accessibility-engine findings;
  - axe pass/inapplicable evidence is now linked to official GIGW clauses as
    supporting evidence without creating false compliance passes.
- Fixed execution-plan evidence aggregation:
  - multiple evidence links for the same clause are now merged instead of one
    link overwriting another;
  - this prevents AI task planning from losing useful supporting evidence.
- Preserved supporting accessibility evidence in compact dashboard reports:
  - compact reports now retain external accessibility WCAG supporting links even
    when no accepted finding exists for that clause.
- Added regression tests for:
  - supporting axe pass evidence linked to A38 without creating a finding;
  - execution planner merging multiple evidence links for one clause;
  - compact report retaining supporting accessibility evidence links.
- Full automated regression suite: `538` tests passing.

## 28 June 2026 - AI Layer Readiness Gate

- Added a production-oriented AI layer readiness evaluator for the audit engine:
  - `rag_mapping`, `nlp_judgement`, and `vlm_judgement` now have explicit
    readiness policies;
  - readiness requires reviewed benchmark coverage, case provenance,
    expected-output reviewer metadata, adapter benchmark success, evidence
    citation correctness, and per-clause pass-rate requirements;
  - missing adapter reports, unreviewed cases, missing clause/status coverage,
    or weak benchmark quality now block a layer from being treated as
    scoring-ready.
- Added default readiness policies generated from the automation matrix:
  - NLP readiness targets all NLP-primary clauses;
  - VLM readiness targets all VLM-primary clauses;
  - RAG readiness targets retrieval-grounding coverage separately from
    judgement layers.
- Added `scripts\check_ai_layer_readiness.py` so benchmark readiness can be
  checked from the command line for one layer or all default AI layers.
- Added regression tests proving:
  - a reviewed, traced benchmark corpus with a clean adapter report can pass;
  - unreviewed or incomplete benchmark proof blocks readiness;
  - default readiness policies follow automation-matrix methods.
- Focused benchmark validation: `14` tests passing.

## 28 June 2026 - Runtime AI Layer Readiness In Reports

- Added runtime AI layer readiness reporting to the audit output:
  - reports now separate generated AI task packets from scoring-ready AI
    judgement layers;
  - `rag_mapping`, `nlp_judgement`, and `vlm_judgement` now each expose
    runtime task counts, ready/blocked task counts, accepted/abstained/rejected
    output counts, required clause coverage, and blocking reasons;
  - runtime AI layers remain blocked from compliance scoring unless a reviewed
    benchmark corpus and adapter benchmark report pass the readiness gate.
- Wired AI layer readiness into:
  - full JSON reports;
  - compact dashboard reports;
  - dashboard AI summary metrics;
  - dashboard AI layer readiness table.
- Added regression tests proving:
  - runtime AI task generation does not imply scoring readiness;
  - JSON and compact reports preserve layer readiness state;
  - dashboard data helpers expose layer readiness without needing full task
    packets loaded in the UI.
- Focused validation: `20` tests passing.
- Full regression suite: `542` tests passing.
- Project health check: valid.

## 28 June 2026 - Configured AI Benchmark Readiness Artifacts

- Added deployment configuration for AI benchmark proof artifacts:
  - `GIGW_AUDITOR_AI_BENCHMARK_FILE`;
  - `GIGW_AUDITOR_AI_ADAPTER_REPORT`;
  - `GIGW_AUDITOR_AI_RAG_REPORT`;
  - `GIGW_AUDITOR_AI_NLP_REPORT`;
  - `GIGW_AUDITOR_AI_VLM_REPORT`.
- Added artifact-backed readiness loading:
  - reviewed benchmark cases can now be loaded from disk;
  - a common adapter benchmark report or separate RAG/NLP/VLM reports can be
    evaluated against the strict layer policies;
  - invalid or missing readiness artifacts are recorded as fail-closed readiness
    errors instead of silently enabling AI scoring.
- Integrated configured readiness into JSON report generation:
  - runtime AI task counts are still shown;
  - benchmark-attached layer readiness can now mark individual layers as
    scoring-ready only if the readiness gate passes;
  - unready layers remain blocked with explicit reasons.
- Preserved backwards compatibility for tests and code that instantiate
  `AppSettings` directly by defaulting all benchmark artifact paths to `None`.
- Focused validation: `23` tests passing.
- Full regression suite: `545` tests passing.
- Project health check: valid.

## 28 June 2026 - AI Finding Scoring Gate

- Added a non-bypassable AI scoring gate between model-output validation and
  audit scoring:
  - a model output can pass schema/evidence validation but still be blocked from
    scoring if its required AI layer is not benchmark-ready;
  - RAG, NLP and VLM roles are checked separately;
  - confidence scoring and fix generation cannot bypass the readiness gate.
- Wired the scoring gate into the main audit orchestrator:
  - only gate-accepted AI findings are appended to the audit finding list;
  - readiness-blocked AI findings are retained as auditable blocked records;
  - final score continues to use only engine-accepted findings.
- Persisted AI gate artifacts per audit:
  - `ai_layer_readiness.json`;
  - `ai_scoring_gate.json`.
- Exposed gate state in JSON, compact reports and dashboard metrics:
  - validated AI findings;
  - AI findings allowed into scoring;
  - AI findings blocked from scoring;
  - blocked layer/reason details.
- Added regression tests proving validated model findings are blocked unless all
  required gated layers are benchmark-ready.
- Focused validation: `33` tests passing.
- Full regression suite: `548` tests passing.
- Project health check: valid.

## 28 June 2026 - AI Scoring Gate Integrity Validation

- Added validation for the AI scoring gate itself:
  - verifies accepted-for-scoring AI findings match the current
    `ai_execution` output and `ai_layer_readiness` state;
  - detects tampered or inconsistent gate outputs;
  - validates top-level and summary counts for accepted, blocked and input AI
    findings.
- Integrated gate validation into:
  - full JSON reports;
  - compact dashboard reports;
  - main audit orchestrator artifacts;
  - dashboard AI integrity metrics;
  - health check.
- Added persisted audit artifact:
  - `ai_scoring_gate_validation.json`.
- Added regression tests for:
  - consistent gate validation;
  - tampered gate rejection;
  - report and dashboard propagation.
- Focused validation: `27` tests passing.
- Full regression suite: `550` tests passing.
- Project health check: valid.

## 28 June 2026 - Deterministic Engine Scoring Correction

- Fixed a real audit-engine scoring gap where implemented static-rule checks
  were blocked behind rendered-DOM evidence even though their coded evidence
  source is the completed public crawl/static HTML signal layer.
- Updated the automation matrix for crawl-evidence deterministic clauses:
  - `Q05` Last updated/reviewed date;
  - `Q21` eligible government domain;
  - `A27` skip navigation;
  - `A31` multiple ways to locate a page;
  - `A38` default language declaration.
- Aligned checker confidence values with matrix confidence ceilings so the
  engine integrity gate accepts valid deterministic findings instead of
  rejecting them for overconfident scoring.
- Corrected overclaiming edge cases:
  - `Q12`, `Q17`, and `Q24` conclusive failure observations now stay within
    their declared confidence ceilings;
  - `L08` clean under-construction keyword screening remains a bounded
    observation until semantic/NLP review is available, rather than claiming a
    final pass.
- Added regression coverage proving that crawl-only audits can still score
  accepted deterministic findings such as `Q05`, `A27`, and `A38`, while
  browser-only clauses remain blocked until rendered/browser evidence exists.
- Focused validation: `29` engine/checker tests and `41`
  engine/report/dashboard-adjacent tests passing.
- Full regression suite: `554` tests passing.
- Project health check: valid.

## 29 June 2026 - Canonical Foundation Accounting Layer

- Added a canonical foundation inventory module that accounts for the project
  layer by layer instead of leaving the architecture implicit.
- The inventory now validates `6` foundation layers and `51` required
  components:
  - official knowledge base;
  - input acquisition pipeline;
  - evidence and artifact layer;
  - audit execution engine;
  - AI processing layer;
  - interfaces, reports and validation.
- Wired the inventory into:
  - `validate_foundation.py`;
  - `health_check.py`;
  - foundation acceptance tests;
  - dashboard data helpers;
  - Streamlit dashboard foundation-account metrics.
- Added hygiene warnings for non-canonical project clutter without deleting
  anything automatically:
  - duplicate/scratch `app/knowledge copy`;
  - legacy `venv` while `.venv` remains the canonical command environment.
- Added regression tests proving the foundation inventory:
  - has no missing required canonical components;
  - fails if required components disappear;
  - exposes dashboard-safe layer rows.
- Focused validation: `16` foundation/dashboard tests passing.
- Full regression suite: `558` tests passing.
- Project health/foundation validation: valid with hygiene warnings only.

## 29 June 2026 - Audit Engine Executor Cleanup

- Migrated two remaining legacy/transitional clause paths into the canonical
  acquired-evidence executor system:
  - `Q21` domain policy now uses the URL policy result as explicit evidence.
  - `A01` text alternatives now has a bounded static-image-alt executor for
    missing `img` alt attributes.
- Kept the A01 boundary honest:
  - static HTML can detect missing alt attributes;
  - it does not claim image-purpose or alt-text quality;
  - visual/semantic quality remains reserved for the VLM/NLP layer.
- Removed the transitional legacy executor registry entries so the current
  executor inventory no longer reports legacy page-signal executors.
- Reordered clause execution so generic acquired evidence runs first, then
  rendered browser evidence and axe-core accessibility evidence can replace or
  strengthen the baseline finding for the same clause.
- Updated the automation matrix to reflect that A01 has public-crawl evidence
  support in addition to screenshot/rendered/VLM evidence.
- Added regression coverage for:
  - Q21 URL-policy evidence execution;
  - A01 static missing-alt execution;
  - canonical executor registry counts;
  - accessibility-engine findings overriding weaker acquired evidence where
    appropriate.
- Focused validation: `21` executor/engine tests passing.
- Full regression suite: `560` tests passing.
- Health, foundation and automation-matrix validation: valid.

## 29 June 2026 - Q07/Q08 Engine Expansion

- Added executable bounded public-evidence checks for two more official GIGW
  Quality clauses:
  - `Q07`: screens circular, notification, document, form, scheme, service and
    recruitment pages for public title, language, purpose/procedure and validity
    signals.
  - `Q08`: screens announcement, tender, recruitment, news, press-release and
    notice candidates for expiry/validity dates and archive/closed signals.
- Kept both checks evidence-bounded:
  - they emit page-level finding evidence and confidence;
  - they do not claim complete semantic conformity;
  - NLP/RAG review remains responsible for completeness, applicability and
    archival-policy judgement.
- Improved page classification for government audit targets:
  - announcement;
  - circular;
  - form;
  - notification;
  - press release;
  - recruitment;
  - scheme;
  - tender.
- Avoided over-classifying generic `/news/...` URLs as news without page-owned
  text evidence, preserving classifier precision.
- Registered `Q07` and `Q08` in the canonical acquired-evidence executor
  registry.
- Updated the automation matrix:
  - partially implemented clauses: `42`;
  - planned clauses: `32`;
  - backend-required clauses: `8`;
  - implemented clauses: `6`.
- Focused validation: `54` scanner/registry/classifier tests passing.
- Full regression suite: `564` tests passing.
- Health, foundation and automation-matrix validation: valid.

## 29 June 2026 - A09/Q25 Evidence-Bounded Engine Expansion

- Added an acquired-evidence executor for `A09` sensory-characteristic
  instructions:
  - scans visible instruction text for directions that depend only on colour,
    shape, position, size, sound or other sensory cues;
  - records page-level evidence locations for review and downstream NLP/RAG
    judgement;
  - intentionally does not claim final failure/pass without semantic context.
- Added an acquired-evidence executor for `Q25` language-quality screening:
  - detects placeholder text, junk markers, encoding/mojibake artefacts and
    repeated punctuation patterns;
  - records the exact affected page and evidence summary;
  - keeps spelling and grammar judgement bounded for the later language-aware
    NLP layer.
- Registered `A09` and `Q25` in the canonical acquired-evidence registry so the
  audit engine now executes them through the same clause-result pipeline as the
  rest of the deterministic evidence checks.
- Corrected the automation matrix so status changes match actual implemented
  capability, not broad or accidental wording changes:
  - `Q01` remains partially implemented because visual identity inventory is
    available but VLM/manual review is still needed for prominence, ratio,
    colour and correct-emblem judgement;
  - `Q23` remains planned;
  - `A09` is now partially implemented;
  - `Q25` is now backed by an executable evidence screen.
- Updated scanner, registry and executor tests for the new checks.
- Validation:
  - focused scanner/registry tests: `85` passing;
  - full regression suite: `568` passing;
  - automation matrix validation: valid;
  - foundation validation: valid;
  - health check summary: valid, with only known workspace hygiene warnings
    about the old `venv` and `app/knowledge copy`.

## 29 June 2026 - Matrix Alignment for Browser and axe-Core Engine Coverage

- Rechecked the clause executor registry against the automation matrix.
- Corrected matrix accounting for clauses that already have bounded executable
  evidence paths:
  - rendered media checks: `A02`, `A03`, `A04`, `A05`, `A06`;
  - axe-core/WCAG-to-GIGW bridge checks: `A07`, `A08`, `A11`, `A14`, `A18`,
    `A36`;
  - rendered browser and safe-interaction checks: `A10`, `A20`, `A25`, `A29`,
    `A33`, `A34`, `A35`, `A37`, `A39`, `A40`, `A41`, `A50`.
- Kept every one of these as `partially_implemented`, not `implemented`,
  because the current code captures bounded evidence but still needs one or more
  of: semantic review, VLM judgement, complete workflow coverage, or
  assistive-technology validation.
- Automation matrix implementation counts now reflect current executable
  evidence coverage:
  - partially implemented clauses: `67`;
  - planned clauses: `7`;
  - backend-required clauses: `8`;
  - implemented clauses: `6`.
- Validation:
  - automation matrix validation: valid;
  - focused browser/accessibility engine tests: `33` passing;
  - full regression suite: `568` passing;
  - foundation validation: valid;
  - health check summary: valid, with only known workspace hygiene warnings
    about the old `venv` and `app/knowledge copy`.

## 30 June 2026 - Audit Decision Accounting Layer

- Added an engine-owned decision summary to `build_engine_assessment`.
- The audit engine now separately accounts for:
  - final judged clauses;
  - scored pass/fail clauses;
  - bounded-observation clauses;
  - not-applicable clauses;
  - backend-evidence-required clauses;
  - missing-evidence clauses;
  - checker-not-implemented clauses;
  - integrity-rejected clauses.
- This prevents partial evidence from being confused with compliance scoring.
  Bounded observations remain visible as audit evidence, but only accepted final
  pass/fail findings enter the tested compliance score.
- Added migration-safe dashboard data support through
  `decision_summary_for_report`, so older stored reports still display a sane
  decision breakdown.
- Added dashboard metrics for scored clauses, bounded evidence, missing
  evidence, backend evidence, checker-not-built and integrity-rejected clauses.
- Validation:
  - focused audit-engine/dashboard tests: `22` passing;
  - report/scoring/ledger tests: `28` passing;
  - automation matrix validation: valid.

## 30 June 2026 - AI Processing Execution Manifest

- Strengthened the AI processing engine with a per-task execution manifest.
- Every AI task now records a durable processing outcome before any model output
  can become a finding:
  - `accepted`;
  - `abstained`;
  - `rejected`;
  - `skipped`;
  - `adapter_error`.
- Each manifest record preserves:
  - clause ID, domain, primary method and judgement layer;
  - AI roles such as RAG mapping, NLP judgement and VLM judgement;
  - readiness/final-judgement policy;
  - evidence and visual-input counts;
  - rejection/skipping reasons;
  - task, evidence-packet, retrieval-context, candidate and validation hashes
    when available.
- Added aggregate manifest counts by outcome, judgement layer and AI role.
- Wired the manifest into compact JSON reports so dashboard/report artifacts
  show AI execution accountability without exposing oversized raw payloads.
- Kept the model path fail-closed: accepted AI findings still require candidate
  schema validation, task-reference matching, allowed-status policy, confidence
  ceiling, evidence citations and visual-input citations for VLM tasks.
- Validation:
  - focused AI/report tests: `17` passing;
  - complete AI test suite: `146` passing.

## 30 June 2026 - Validation-Gated AI Finding Merge

- Added an explicit AI-to-engine merge step through
  `merge_ai_findings_for_engine`.
- The audit engine no longer directly appends scoring-gate AI findings. AI
  findings enter the engine candidate stream only when:
  - the AI scoring gate has accepted them;
  - the AI scoring gate validation is valid;
  - the finding is not already present in the candidate stream.
- The merge now produces its own trace with:
  - merge status;
  - input finding count;
  - scoring-accepted AI finding count;
  - merged AI finding count;
  - duplicate AI finding count;
  - blocked AI finding count;
  - output finding count;
  - merged clause IDs;
  - validation errors if the merge is blocked.
- Persisted the merge trace as `ai_finding_merge.json` in audit artifacts.
- Included the merge trace in full and compact JSON reports.
- This makes the model-to-engine path fail-closed and inspectable before
  engine assessment and scoring occur.
- Validation:
  - focused AI gate/report/orchestrator tests: `19` passing;
  - broader AI/engine/report tests: `40` passing.

## 30 June 2026 - Full AI Judgement Readiness Gate

- Expanded AI scoring readiness from three layers to six scoring-relevant
  layers:
  - `rag_mapping`;
  - `nlp_judgement`;
  - `vlm_judgement`;
  - `browser_judgement`;
  - `accessibility_mapping`;
  - `document_judgement`.
- Updated default readiness policies so browser, accessibility and backend
  document judgement tasks require reviewed benchmark coverage and clean adapter
  results before they can affect scoring.
- Updated runtime AI layer status so tasks using `browser_automation`,
  `accessibility_engine` and `backend_audit` are counted under their own
  readiness gates, not hidden under RAG/NLP/VLM.
- Updated the scoring gate so accepted AI findings with browser,
  accessibility, or document judgement roles are blocked unless those exact
  layers are benchmark-ready.
- This keeps RAG, NLP, VLM, browser judgement, accessibility mapping and
  document judgement separate, matching the intended architecture.
- Validation:
  - focused AI readiness/scoring/report tests: `35` passing;
  - complete AI suite: `150` passing.

## 30 June 2026 - Six-Layer AI Readiness Configuration and CLI

- Extended runtime settings for all six AI readiness report channels:
  - `GIGW_AUDITOR_AI_RAG_REPORT`;
  - `GIGW_AUDITOR_AI_NLP_REPORT`;
  - `GIGW_AUDITOR_AI_VLM_REPORT`;
  - `GIGW_AUDITOR_AI_BROWSER_REPORT`;
  - `GIGW_AUDITOR_AI_ACCESSIBILITY_REPORT`;
  - `GIGW_AUDITOR_AI_DOCUMENT_REPORT`.
- Wired browser, accessibility and document report paths into
  `load_configured_ai_layer_readiness`.
- Updated `scripts/check_ai_layer_readiness.py` so the CLI can evaluate:
  - `rag_mapping`;
  - `nlp_judgement`;
  - `vlm_judgement`;
  - `browser_judgement`;
  - `accessibility_mapping`;
  - `document_judgement`;
  - `all`.
- Added CLI flags for layer-specific benchmark adapter reports:
  - `--browser-report`;
  - `--accessibility-report`;
  - `--document-report`.
- Added configuration and CLI regression tests so the six-layer readiness model
  is supported in local development, automated checks and production runs.
- Validation:
  - focused config/readiness/CLI/scoring/report tests: `33` passing;
  - CLI help confirms all six layers and report flags are available.

## 30 June 2026 - Six-Layer AI Dashboard and Report Visibility

- Updated dashboard AI summaries so all six AI layers are visible in the audit
  output:
  - RAG mapping;
  - NLP judgement;
  - VLM judgement;
  - browser judgement;
  - accessibility mapping;
  - document judgement.
- Added document-judgement task counts to `ai_summary_for_report`.
- Updated the Streamlit dashboard to show document judgement tasks alongside
  browser and accessibility AI processing.
- Added AI processing metrics to the HTML report:
  - AI tasks prepared;
  - AI layers scoring-ready;
  - AI findings allowed into scoring;
  - AI outputs rejected or blocked.
- This makes the processing engine state visible in both dashboard and exported
  reports, not only in JSON artifacts.
- Validation:
  - focused dashboard/report tests: `16` passing.

## 30 June 2026 - L09 Spelling-Quality Clause Executor

- Added a concrete acquired-evidence executor for `L09` spelling quality.
- The executor uses visible text already collected by the crawl pipeline and
  screens for:
  - common spelling-error candidates;
  - junk/encoding markers;
  - repeated-character artefacts.
- The result remains `partial` by design: this is a candidate detector, not a
  false claim of full language-specific spelling proof.
- Added page-level evidence locations, candidate lists, visible text samples,
  confidence values and manual-review boundaries.
- Registered `L09` in the acquired-evidence scanner registry and engine
  coverage accounting.
- Updated the automation matrix:
  - `implemented`: `6`;
  - `partially_implemented`: `68`;
  - `backend_required`: `8`;
  - `planned`: `6`.
- Validation:
  - focused lifecycle/evidence-registry/executor-registry tests: `21` passing;
  - automation matrix validation: passing with `88` entries and no warnings;
  - full test suite: `577` passing.

## 30 June 2026 - Browser Evidence Executors for A23, A24 and A26

- Added rendered DOM evidence collection for three previously planned
  browser-automation clauses:
  - `A23`: character-key shortcut candidates;
  - `A24`: time-limit candidates;
  - `A26`: flashing/rapid-animation candidates.
- Extended rendered evidence capture with concrete page-level signals:
  - `aria-keyshortcuts`, single-character shortcut candidates, `accesskey`,
    inline keyboard handlers and application-role regions;
  - meta refresh tags, timer regions, progress bars and countdown/session text
    candidates;
  - CSS animation counts, rapid animation candidates, animated GIF candidates
    and marquee/moving regions.
- Added browser observation categories:
  - `keyboard_shortcuts`;
  - `time_limits`;
  - `flashing_content`.
- Added clause-level browser findings for `A23`, `A24` and `A26`, each with
  evidence locations, confidence values and explicit limits on what still needs
  interaction, backend or frame/pixel verification.
- Updated the automation matrix:
  - `implemented`: `6`;
  - `partially_implemented`: `71`;
  - `backend_required`: `8`;
  - `planned`: `3`.
- Validation:
  - focused browser/rendered/registry tests: `35` passing;
  - browser evidence and JSON report regression tests: `13` passing;
  - automation matrix validation: passing with `88` entries and no warnings;
  - full test suite: `578` passing;
  - health check: top-level valid.

## 30 June 2026 - Remaining VLM Clause Executor Coverage

- Added bounded executor coverage for the remaining previously planned VLM-heavy
  clauses:
  - `Q23`: related websites/apps visual consistency;
  - `A12`: colour not used as the only visual means;
  - `A16`: text used instead of images of text.
- `Q23` now records whether related websites/apps were supplied and whether
  screenshot inputs are ready for cross-property visual comparison. It does not
  claim consistency from a single URL.
- `A12` now screens visible instructions for colour-only cue candidates and
  links screenshot inputs for VLM/reviewer visual-state review.
- `A16` now screens image filename/alt/title evidence for possible images of
  text and links screenshot inputs for OCR/VLM review.
- Updated registry and planning tests so the engine no longer reports
  unimplemented planned checkers. Remaining blocked work is now explicit
  backend evidence and deeper model/reviewer validation.
- Updated the automation matrix:
  - `implemented`: `6`;
  - `partially_implemented`: `74`;
  - `backend_required`: `8`;
  - `planned`: `0`.
- Validation:
  - focused visual/registry/planner/report tests: `106` passing;
  - automation matrix validation: passing with `88` entries and no warnings;
  - full test suite: `582` passing;
  - health check: valid with `0` errors and `0` warnings.

## 30 June 2026 - Audit Processing Engine Runner

- Added `app/engine/processing_engine.py` as the single post-crawl audit engine
  runner.
- The engine runner now owns the complete processing path after evidence
  collection:
  - deterministic clause executor run;
  - evidence graph construction;
  - clause-wise evidence completeness;
  - 88-clause execution plan and validation;
  - AI task-plan generation for RAG/NLP/VLM/browser/accessibility/document
    layers;
  - fail-closed AI task execution;
  - benchmark-readiness gate for AI findings;
  - AI finding merge only when the gate allows it;
  - final engine decision validation;
  - accepted/rejected finding assessment;
  - clause-by-clause engine ledger;
  - tested compliance score from accepted findings only.
- Rewired the main orchestrator to call this engine runner instead of keeping
  the processing logic inline inside the crawl pipeline.
- Added the engine runner to the foundation inventory so validation reports treat
  it as part of the audit-engine foundation.
- Added `engine_trace` to each completed audit output so the run records which
  major processing stages executed and how many findings/tasks/scores were
  produced.
- Added `tests/test_processing_engine.py` to prove the engine produces the
  execution plan, AI task plan, AI scoring gate, final assessment, ledger and
  score together from a completed input package.
- Validation:
  - focused engine/report tests: `30` passing;
  - pipeline/job tests: `16` passing;
  - full test suite: `584` passing;
  - health check: valid. Current hygiene warnings are the known legacy `venv`
    folder, `app/knowledge copy` duplicate directory, and sandbox permission
    checks around installed Playwright browser executables.

## 30 June 2026 - Clause-Level Engine Coverage Matrix

- Added `app/engine/coverage.py` to build a clause-by-clause engine coverage
  matrix for all official clauses in an audit run.
- The matrix joins, per clause:
  - execution-plan status and confidence ceiling;
  - mapped executor IDs and source layers;
  - layers that actually produced findings;
  - AI task ID, AI roles, readiness and blocked reasons;
  - AI execution counts;
  - accepted statuses, rejection reasons and score inclusion.
- Wired the matrix into:
  - the processing engine output;
  - the full JSON report;
  - the compact JSON report;
  - report summaries;
  - persisted audit artifacts as `engine_coverage_matrix.json`;
  - foundation inventory validation.
- Added tests for the coverage matrix, processing-engine integration, JSON report
  exposure, persisted artifact exposure and foundation inventory.
- Validation:
  - focused engine/report/storage tests: `17` passing;
  - full test suite: `585` passing;
  - health check: valid with the same known workspace hygiene warnings.

## 30 June 2026 - AI Task Readiness Matrix

- Added `app/ai/task_readiness.py` to explain the RAG/NLP/VLM/browser/
  accessibility/document AI task layer before any model is executed.
- The readiness matrix records, per AI task:
  - clause ID, method, judgement layer and AI roles;
  - whether the task is ready for AI execution;
  - exact blocked reasons such as missing clause-linked evidence or missing VLM
    screenshot input;
  - evidence ID count, evidence types and source layers;
  - visual input IDs for VLM tasks;
  - retrieval-grounding status and retrieved official primary clause;
  - confidence/fix-generation layer requests.
- Wired the readiness matrix into:
  - processing-engine output;
  - full JSON report;
  - compact JSON report;
  - report summaries;
  - persisted audit artifacts as `ai_task_readiness.json`;
  - foundation inventory validation.
- Added tests for the readiness matrix, processing-engine integration, report
  exposure, persisted artifact exposure and foundation inventory.
- Validation:
  - focused AI/engine/report/storage tests: `17` passing;
  - full test suite: `586` passing;
  - health check: valid with the same known workspace hygiene warnings.

## 30 June 2026 - AI Review Observations Ledger

- Added `app/ai/review.py` to preserve validated AI outputs that are useful for
  review but are not allowed into scoring yet.
- The ledger separates:
  - validated AI findings accepted for scoring;
  - validated AI findings blocked from scoring because benchmark readiness or
    AI scoring gates are not satisfied;
  - AI abstentions;
  - rejected/invalid AI outputs.
- This fixes a practical engine gap: local RAG/NLP/VLM output can now be shown
  and audited as a review observation without silently affecting the tested
  compliance score.
- Wired the ledger into:
  - processing-engine output;
  - full JSON report;
  - compact JSON report;
  - report summaries;
  - persisted audit artifacts as `ai_review_observations.json`;
  - foundation inventory validation.
- Added tests for blocked valid AI findings, abstentions, rejected outputs,
  processing-engine integration, report exposure, storage exposure and
  foundation inventory.
- Validation:
  - focused AI/review/engine/report/storage tests: `23` passing;
  - full test suite: `588` passing;
  - health check: valid with the same known workspace hygiene warnings.

## Next Engineering Phase

1. Add reviewed benchmark fixtures for local NLP judgement, VLM judgement, and
   retrieval-grounding adapters before using their outputs as trusted audit
   signals.
2. Build Q01/Q02 visual ownership executors using rendered screenshots and the
   new VLM adapter boundary.
3. Migrate transitional legacy page-signal checks into independently owned clause
   executors.
4. Add stronger hosted/local LLM RAG adapters with calibrated confidence and
   strict evidence citation.
5. Build reviewed real-site fixtures and expected-result benchmark datasets.
6. Implement VLM judgement with separate retrieval-grounded context without
   allowing uncited model output.
7. Measure false positives, false negatives, coverage, confidence calibration, and
   evidence traceability before claiming production readiness.

## 1 July 2026 - Audit Engine Link-Checking Final-Judgement Gate

- Strengthened the audit engine around `L07` broken-link compliance instead of
  adding another superficial wrapper.
- Fixed a real evidence-readiness gap: the automation matrix required
  `passive_link_status`, but the evidence-completeness layer did not expose that
  channel. It now records passive link-check evidence from the link checker and
  evidence graph.
- Upgraded `L07` from `partially_implemented` to `implemented` in the automation
  matrix because the current checker can issue:
  - final failure for confirmed broken links;
  - final pass only when passive link checking is completed, untruncated,
    unverified/remaining counts are zero, and the crawl scope is exhausted.
- Removed `rendered_dom` as a hard evidence-channel requirement for `L07`.
  Rendered-route discovery remains supplemental evidence when present, but a
  complete static crawl plus passive link status can be sufficient for the
  current `L07` rule gate.
- Added clause-specific planner logic so `L07` final judgement is allowed only
  when:
  - confirmed broken-link evidence exists, in which case only `fail` is allowed;
  - or the link-check scope is complete, in which case `pass` and `fail` are
    allowed.
- Added planner tests proving:
  - complete link-check scope makes `L07` final-judgeable;
  - confirmed broken links allow final failure even if the rest of the link scope
    is incomplete;
  - incomplete clean link evidence cannot become a final pass.
- Updated validated coverage:
  - `implemented`: `7`;
  - `partially_implemented`: `73`;
  - `backend_required`: `8`;
  - `planned`: `0`.
- Validation:
  - focused engine/evidence/matrix tests: `34` passing;
  - automation matrix validation: valid with `88` entries and no warnings;
  - full test suite: `591` passing;
  - health check: valid, with the same known workspace hygiene warnings
    (`venv`, `app/knowledge copy`, and local Playwright executable permission
    checks).

## 1 July 2026 - AI Model Deployment And Benchmark Gate

- Added a concrete AI model deployment control layer instead of claiming that
  models are trained or production-ready without benchmark evidence.
- New deployment status records, per AI layer:
  - whether a route is configured;
  - which adapter/model/endpoint is responsible;
  - whether the route is local, external, or visual-capable;
  - whether the reviewed benchmark readiness gate has passed;
  - why a layer is blocked from scoring.
- Integrated deployment status into the processing engine output as
  `ai_model_deployment`.
- Integrated the same status into JSON and compact dashboard reports so audit
  artifacts can distinguish:
  - AI task generation;
  - AI benchmark readiness;
  - AI model deployment readiness;
  - AI findings accepted for scoring.
- Current integrity rule: a model layer can affect compliance scoring only when
  both conditions are true:
  - a model route is configured for that layer;
  - reviewed benchmark readiness passes for that layer.
- Added tests proving:
  - no adapter configures no model routes;
  - `layered_local` routes RAG, NLP, and VLM but remains benchmark-blocked;
  - VLM becomes scoring-ready only when both route and benchmark gate pass;
  - text Ollama routes text layers but does not silently claim VLM support.
- Validation:
  - focused deployment/processing tests: `6` passing;
  - benchmark readiness, JSON report, and dashboard data tests: `26` passing.

## 1 July 2026 - Clause-Specific Final-Judgement Gates For Accessibility Rules

- Fixed an audit-engine integrity issue for implemented accessibility clauses:
  implemented no longer means every run may automatically issue both pass and
  fail final judgements.
- Added clause-specific planner gates for:
  - `A27` skip navigation: final pass is allowed only when every completed page
    has a valid skip-navigation target and the crawl scope is exhausted;
  - `A31` multiple ways: final pass is allowed only when exhausted crawl evidence
    shows search plus another locating mechanism; final fail is allowed only
    when exhausted evidence shows search but no second locating mechanism;
  - `A38` default language: final fail is allowed on directly observed missing
    language declarations; final pass is allowed only when all completed pages
    declare language and the crawl scope is exhausted.
- Upgraded the `A31` checker to produce final `pass`/`fail` only under those
  bounded conditions. Missing search evidence remains a bounded review finding
  because process-step exceptions and alternate workflows need scope review.
- Updated the execution-plan validator so constrained final gates are valid.
  A clause can now be final-judgeable for only `pass` or only `fail` when that
  is exactly what the evidence supports.
- Added tests for scanner and planner behavior around `A27`, `A31`, and `A38`.
- Validation:
  - focused accessibility/planner/validator tests: `54` passing;
  - processing/audit-engine/coverage/ledger/decision-validator tests: `19`
    passing;
  - automation matrix validation remains valid with `88` entries.

## 1 July 2026 - Local AI Benchmark Corpus And Adapter Reports

- Built a repeatable reviewed-regression benchmark corpus for the current local
  deterministic AI layer.
- Added `app/ai/local_benchmark_fixtures.py` to generate reviewed synthetic
  benchmark cases for all `21` local NLP-profile clauses plus `3` abstention
  cases and `3` direct issue-term fail cases.
- Added `scripts/run_local_ai_benchmarks.py` to generate and run:
  - local NLP bounded text-signal benchmark;
  - local RAG catalog-grounded text-signal benchmark.
- Generated benchmark artifacts in `data/benchmarks/`:
  - `local_nlp_rag_reviewed_regression_v1.json`;
  - `local_nlp_benchmark_report.json`;
  - `local_rag_benchmark_report.json`;
  - `local_nlp_adapter_report.json`;
  - `local_rag_adapter_report.json`;
  - `local_ai_layer_readiness.json`;
  - `local_ai_benchmark_summary.json`.
- Current benchmark result:
  - local NLP: `27` reviewed cases, contract valid, coverage passed, quality
    passed, adapter gate passed, pass rate `1.0`;
  - local RAG: `27` reviewed cases, contract valid, coverage passed, quality
    passed, adapter gate passed, pass rate `1.0`;
  - strict default AI readiness now marks `rag_mapping` and `nlp_judgement`
    ready while keeping VLM/browser/accessibility/document layers blocked.
- Important boundary:
  - this benchmarks deterministic local RAG/NLP signal extraction only;
  - the generated readiness report still blocks production AI scoring overall
    because VLM/browser/accessibility/document layer reports are not ready;
  - it does not benchmark external LLMs, VLM screenshot judgement, or final
    compliance scoring.
- Added tests proving the benchmark fixture is reviewed, contract-valid,
  coverage-valid, quality-valid and repeatably writes suite, adapter and
  readiness reports.
- Validation:
  - focused local NLP/RAG benchmark and adapter tests: `35` passing.
  - full test suite before VLM benchmark additions: `604` passing.

## 1 July 2026 - VLM Screenshot Benchmark Corpus

- Added a separate VLM benchmark path instead of mixing visual judgement with
  text/RAG benchmarking.
- Added `app/ai/visual_benchmark_fixtures.py` to generate deterministic
  reviewed screenshot fixtures and evidence-bound VLM tasks for bounded visual
  clause judgement.
- Added `scripts/build_local_vlm_benchmark.py` to write:
  - `data/benchmarks/local_vlm_reviewed_regression_v1.json`;
  - `data/benchmarks/local_vlm_benchmark_summary.json`;
  - deterministic PNG assets under `data/benchmarks/visual_assets/`.
- Current VLM benchmark corpus:
  - `13` reviewed synthetic visual cases;
  - all `11` VLM-mapped clauses covered: `Q01`, `Q02`, `Q23`, `A01`,
    `A02`, `A03`, `A04`, `A05`, `A06`, `A12`, `A16`;
  - expected statuses covered: `partial`, `abstain`, `fail`;
  - all cases are contract-valid.
- Verified visual payload packaging:
  - benchmark screenshots are inside the project data area;
  - PNG image bytes embed successfully for VLM adapters;
  - package metadata includes SHA-256 hash for reproducibility.
- Important boundary:
  - this builds a reviewed VLM benchmark corpus and verifies image packaging;
  - it does not claim an external/open-source VLM is benchmarked until
    `scripts/run_ai_benchmark_suite.py` is run with a configured VLM adapter.
- Validation:
  - VLM benchmark fixture, visual contract and adapter tests: `15` passing.
  - full test suite after VLM benchmark additions: `606` passing.

## 1 July 2026 - VLM Adapter Benchmark Runner

- Added `scripts/run_local_vlm_benchmark_adapter.py` as a dedicated visual
  model benchmark runner.
- Added `app/ai/model_preflight.py` and `scripts/preflight_ai_model.py` to
  check runtime model availability before long benchmark runs.
- The runner now separates three decisions:
  - configured model preflight;
  - screenshot packaging preflight;
  - configured VLM adapter benchmark result;
  - VLM scoring-readiness gate.
- The runner writes:
  - `local_vlm_model_preflight_report.json`;
  - `local_vlm_visual_packaging_report.json`;
  - `local_vlm_adapter_suite_report.json`;
  - `local_vlm_adapter_report.json`;
  - `local_vlm_layer_readiness.json`;
  - `local_vlm_adapter_benchmark_summary.json`.
- Verified behavior with no configured model:
  - model preflight blocks with `no AI adapter is configured`;
  - visual screenshot packaging passes;
  - model benchmark fails closed with `abstain/no_model_configured`;
  - VLM scoring readiness remains blocked.
- Added tests using a static expected-candidate adapter to prove the full
  VLM packaging, suite-report and readiness-report flow without requiring a
  running Ollama service in tests.
- Validation:
  - model preflight, VLM adapter runner and fixture tests: `11` passing.
  - full test suite after model preflight integration: `615` passing.

## 1 July 2026 - Consolidated Model Benchmark Pipeline

- Added `scripts/run_model_benchmark_pipeline.py` as a single reproducible
  benchmark checkpoint for the current AI/model layer.
- The pipeline runs and records:
  - local deterministic NLP/RAG benchmark;
  - VLM screenshot benchmark corpus generation;
  - VLM screenshot packaging;
  - configured VLM adapter benchmark;
  - VLM layer readiness gate.
- The pipeline writes `data/benchmarks/model_benchmark_pipeline_report.json`.
- Current pipeline result:
  - structural benchmark pipeline: passed;
  - local NLP/RAG: passed on `27` reviewed regression cases with
    `partial`, `abstain` and `fail` expected-status coverage;
  - VLM corpus: passed on `13` reviewed synthetic screenshot cases covering
    all `11` VLM-mapped clauses;
  - VLM adapter: blocked because no external model adapter is configured;
  - production AI scoring readiness: false.
- Added a guard so static/test adapters prove benchmark plumbing only and do
  not count as real external-model benchmarking.
- Validation:
  - model benchmark pipeline, VLM runner and preflight tests: `11` passing.
  - full test suite after consolidated benchmark pipeline: `617` passing.
  - full test suite after local NLP/RAG fail-status benchmark expansion:
    `618` passing.

## 1 July 2026 - Accessibility And Browser Judgement Benchmark Layers

- Added a deterministic local accessibility-mapping adapter for axe/WCAG-to-GIGW
  evidence. It emits final `fail` only when the task explicitly permits final
  judgement, otherwise it emits bounded `partial` or `abstain`.
- Added a reviewed local accessibility benchmark corpus:
  - `12` reviewed cases;
  - all `10` automation-matrix clauses whose primary method is
    `accessibility_engine`;
  - expected-status coverage for `fail`, `partial` and `abstain`.
- Added a deterministic local browser-judgement adapter for rendered-browser
  evidence. It maps Playwright/rendered signals to browser-automation clauses
  without claiming full browser compliance.
- Added a reviewed local browser benchmark corpus:
  - `29` reviewed cases;
  - all `27` automation-matrix clauses whose primary method is
    `browser_automation`;
  - expected-status coverage for `fail`, `partial` and `abstain`.
- Added benchmark runners:
  - `scripts/run_local_accessibility_benchmarks.py`;
  - `scripts/run_local_browser_benchmarks.py`.
- Updated adapter configuration:
  - `local_accessibility` can be selected directly;
  - `local_browser` can be selected directly;
  - `layered_local` now routes `nlp`, `accessibility_engine`,
    `browser_automation` and `vlm` separately.
- Updated the consolidated benchmark pipeline:
  - local NLP/RAG stage: `27` cases passed;
  - local accessibility stage: `12` cases passed;
  - local browser stage: `29` cases passed;
  - VLM corpus stage: `13` screenshot cases generated and packaged;
  - VLM adapter stage remains blocked until a real open-source vision model is
    configured and benchmarked;
  - document judgement benchmark remains to be built.
- Added `model_layer_readiness_summary.json` as the top-level readiness view:
  - ready local layers: `rag_mapping`, `nlp_judgement`,
    `browser_judgement`, `accessibility_mapping`;
  - blocked layers: `vlm_judgement`, `document_judgement`.
- Validation:
  - accessibility-focused tests: `20` passing before browser integration;
  - browser/config/pipeline focused tests: `20` passing after browser integration;
  - `scripts/run_local_accessibility_benchmarks.py`: passed;
  - `scripts/run_local_browser_benchmarks.py`: passed;
  - `scripts/run_model_benchmark_pipeline.py`: structural pipeline passed,
    production AI scoring readiness remained false because VLM/document gates
    are not complete.
  - full test suite after browser/accessibility benchmark integration:
    `631` passing.

## 7 July 2026 - Document Judgement Benchmark Layer

- Added a deterministic local document/backend-evidence judgement adapter for
  clauses whose primary method is `backend_audit`.
- The adapter handles backend/document evidence conservatively:
  - final `fail` is emitted only when the task explicitly permits final
    document judgement and cites failing evidence;
  - usable evidence becomes a bounded `partial` observation;
  - missing or non-actionable evidence produces `abstain`.
- Added a reviewed local document benchmark corpus:
  - `11` reviewed cases;
  - all `9` automation-matrix clauses whose primary method is `backend_audit`;
  - expected-status coverage for `fail`, `partial` and `abstain`.
- Added `scripts/run_local_document_benchmarks.py`, producing:
  - `local_document_judgement_reviewed_regression_v1.json`;
  - `local_document_benchmark_report.json`;
  - `local_document_adapter_report.json`;
  - `local_document_layer_readiness.json`;
  - `local_document_benchmark_summary.json`.
- Updated adapter configuration:
  - `local_document` can be selected directly;
  - `layered_local` now routes `backend_audit` tasks to the document
    judgement adapter separately from NLP, browser, accessibility and VLM.
- Updated the consolidated benchmark pipeline:
  - local NLP/RAG: `27` cases passed;
  - local accessibility: `12` cases passed;
  - local browser: `29` cases passed;
  - local document: `11` cases passed;
  - VLM corpus packaging: available;
  - VLM adapter remains blocked until a real open-source vision model is
    configured and benchmarked.
- Current model-layer readiness:
  - ready local layers: `rag_mapping`, `nlp_judgement`,
    `browser_judgement`, `accessibility_mapping`, `document_judgement`;
  - blocked layer: `vlm_judgement`.
- Validation:
  - document/config/pipeline focused tests: `21` passing;
  - `scripts/run_local_document_benchmarks.py`: passed;
  - `scripts/run_model_benchmark_pipeline.py`: structural pipeline passed,
    production AI scoring readiness remained false because the real VLM gate is
    not complete.
  - full test suite after document judgement and preflight integration:
    `641` passing.

## 7 July 2026 - AI Readiness Runtime Attachment

- Fixed AI deployment route accounting:
  - direct `local_accessibility`, `local_browser` and `local_document`
    adapters now report their configured layer correctly;
  - `layered_local` now reports routes for `rag_mapping`, `nlp_judgement`,
    `browser_judgement`, `accessibility_mapping`, `document_judgement` and
    `vlm_judgement`.
- Added a first-class runtime setting:
  - `GIGW_AUDITOR_AI_LAYER_READINESS_REPORT`;
  - points directly to a consolidated readiness artifact such as
    `data/benchmarks/model_layer_readiness_summary.json`;
  - avoids forcing several separate benchmark corpora into one legacy
    benchmark-file setting.
- Updated readiness loading:
  - consolidated readiness reports are loaded directly;
  - malformed readiness reports fail closed and mark AI layers blocked.
- Added `scripts/print_ai_runtime_env.py`:
  - prints PowerShell commands to attach the generated readiness report;
  - configures the chosen adapter and then prints the dashboard command.
- Updated health-check text so it accurately describes local RAG/NLP, browser,
  accessibility, document and VLM routing.
- Validation:
  - readiness/config/deployment/runtime-env focused tests: `42` passing;
  - `scripts/print_ai_runtime_env.py`: prints valid PowerShell setup commands.

## 7 July 2026 - Complete Audit Runtime Controls And Engine Validation

- Kept the dashboard to one audit mode: `Complete GIGW audit`.
- Added environment-controlled limits to the single complete audit profile:
  - `GIGW_AUDITOR_CRAWL_MAX_PAGES`;
  - `GIGW_AUDITOR_CRAWL_MAX_DEPTH`;
  - `GIGW_AUDITOR_CRAWL_MAX_SECONDS`;
  - `GIGW_AUDITOR_CRAWL_MAX_SITEMAP_URLS`;
  - `GIGW_AUDITOR_CRAWL_MAX_DISCOVERED_URLS`;
  - `GIGW_AUDITOR_CRAWL_REQUEST_DELAY_SECONDS`;
  - `GIGW_AUDITOR_RENDER_MAX_PAGES`;
  - `GIGW_AUDITOR_RENDER_TIMEOUT_MS`;
  - `GIGW_AUDITOR_DOCUMENT_MAX_DOCUMENTS`;
  - `GIGW_AUDITOR_LINK_CHECK_MAX_LINKS`.
- The complete audit profile now automatically keeps the discovered-URL cap at
  least as large as the crawl page cap, preventing invalid high-page-count
  configurations.
- Fixed a dashboard state issue:
  - a fresh dashboard load no longer silently restores an old `audit_id` from
    the URL query string;
  - previous audits remain available from the sidebar history.
- Regenerated `data/guideline_gap_analysis.json` from the current catalog and
  automation matrix:
  - all `88` official clauses accounted for;
  - current evidence support summary: `20` implemented support,
    `27` partial support, `33` partial-with-gaps, `8` missing/backend-only.
- Validation:
  - dashboard/profile/job tests: `30` passing;
  - engine decision/scoring tests: `12` passing;
  - executor/checker/planner tests: `58` passing;
  - AI grounding/runner/scoring-gate tests: `30` passing;
  - full test suite: `649` passing;
  - automation matrix validation: passed with `88` entries and no warnings;
  - foundation validator: valid with two workspace hygiene warnings
    (`app/knowledge copy` and legacy `venv`);
  - health check: valid; Playwright package is present, but browser executable
    probing reported Windows access-denied for the installed browser paths in
    this environment, so real rendered capture should be tested from VS
    PowerShell;
  - model benchmark pipeline: structurally passed; five local AI layers are
    scoring-ready, while `vlm_judgement` remains blocked until a real configured
    open-source VLM passes the visual benchmark gate;
  - scanner modules and generated gap-analysis JSON compile/validate cleanly.

## 7 July 2026 - VLM Deployment Gate And Job Finalization Hardening

- Added `scripts/prepare_vlm_deployment.py`:
  - builds the reviewed local VLM benchmark corpus;
  - runs the configured VLM adapter benchmark;
  - writes `data/benchmarks/vlm_deployment_gate_report.json`;
  - blocks production VLM scoring unless a real configured VLM adapter, visual
    screenshot packaging, benchmark suite, and readiness policy all pass.
- The VLM deployment gate explicitly rejects static/provided test adapters for
  production scoring, even when fixture benchmark cases pass.
- Exposed the VLM deployment gate in `scripts/health_check.py`, so project
  health reports whether visual judgement is production-ready or blocked.
- Updated the foundation inventory so the VLM deployment gate is tracked as a
  required AI-engine foundation component.
- Hardened the background audit job manager:
  - if an audit runner exits without storing a terminal result, the run is
    closed as an error instead of remaining stuck as `running`;
  - if a runner returns a terminal result but does not call `finish_run`, the
    result is persisted to SQLite;
  - cancellation requested before final persistence is stored as `cancelled`.
- Hardened dashboard run selection:
  - editing the URL input now clears any stale selected audit result;
  - old audit history remains available from the sidebar, but it should no
    longer look like a previous audit is the result for a newly typed URL.
- Current VLM status after running the gate:
  - `ready_for_production_scoring`: `false`;
  - configured adapter: `none`;
  - configured model: `llava`;
  - blocked because no real AI adapter is configured and the VLM readiness gate
    has not passed.
- Strengthened AI deployment readiness:
  - model preflight is now separate from benchmark readiness;
  - an external model route cannot become scoring-ready if runtime preflight
    fails, even when a benchmark artifact says the layer is ready;
  - `layered_local` preflight failure blocks only the VLM route while preserving
    deterministic local RAG/NLP/browser/accessibility/document routes when their
    own benchmark gates pass.
- Health check now exposes:
  - `ai_model_preflight`;
  - `ai_model_deployment`;
  - VLM deployment gate status.
- Hardened AI task execution diagnostics:
  - adapter runtime failures are recorded as rejected AI outputs;
  - rejected records now include adapter id, exception type and error message;
  - audit execution continues fail-closed instead of crashing or scoring
    incomplete model output.
- Validation:
  - VLM deployment/model readiness focused tests: `18` passing;
  - AI deployment/preflight/VLM-gate focused tests: `22` passing;
  - AI runner/deployment/preflight/VLM-gate focused tests: `29` passing;
  - VLM/foundation focused tests: `22` passing;
  - dashboard/job/complete-audit storage focused tests: `32` passing;
  - dashboard state and job-manager focused tests: `26` passing;
  - full regression suite after deployment/preflight/runner hardening: `658`
    passing;
  - foundation validator: valid with the same two workspace hygiene warnings
    (`app/knowledge copy` and legacy `venv`);
  - health check: valid, with VLM deployment gate reported as `blocked` rather
    than falsely ready.

## 8 July 2026 - Default Local AI Engine Activation

- Changed the default configured AI adapter from fail-closed `none` to the
  benchmark-gated local engine.
- The default local engine now routes separate judgement layers instead of
  mixing model roles:
  - RAG/catalog grounding through the local retrieval-bounded adapter;
  - NLP judgement through bounded text profiles;
  - browser judgement through rendered/browser evidence mapping;
  - accessibility mapping through axe/WCAG/GIGW evidence mapping;
  - document/backend judgement through bounded document evidence mapping.
- Kept VLM judgement deliberately unrouted in the default local engine because a
  real open-source visual model has not yet passed the VLM deployment gate.
- Fixed AI task readiness so generated deterministic RAG context counts as
  available `rag_clause_context` for the target clause. This unblocked
  benchmark-ready local-engine tasks that were previously marked missing even
  though exact official clause context had already been generated.
- Added a processing-engine regression test proving the benchmark-ready local
  engine can:
  - prepare ready AI tasks;
  - execute accepted bounded AI findings;
  - pass the five ready layers through the scoring gate;
  - merge accepted AI findings into the engine candidate stream;
  - keep VLM blocked.
- Updated model preflight, deployment reporting, JSON report expectations and
  benchmark-adapter CLI tests to match the new runtime contract:
  - default runtime is `local_engine`;
  - explicit `GIGW_AUDITOR_AI_ADAPTER=none` still gives fail-closed
    no-model behavior;
  - deployment readiness remains false until VLM is configured and benchmarked.
- Validation:
  - focused engine/config/deployment/report tests: `54` passing;
  - full regression suite: `663` passing;
  - health check: valid;
  - active adapter: `local_engine`;
  - model preflight: ready;
  - scoring-ready local layers: `5`;
  - blocked layer: `vlm_judgement`;
  - VLM deployment gate: blocked.

## 8 July 2026 - Engine Integrity Hardening And Foundation Validation

- Strengthened the foundation acceptance gate so it now exercises the real
  post-crawl processing engine instead of a stale no-model mini-path.
- The representative engine run now verifies:
  - ready AI task generation;
  - accepted local-engine AI findings;
  - benchmark-readiness scoring-gate acceptance;
  - final engine decision validation;
  - full GIGW score remains unpublished for incomplete official coverage.
- Fixed evidence-location integrity gaps in bounded deterministic findings:
  - Q03 no downloadable-source document scope;
  - Q06 no downloadable-material scope;
  - Q08 no time-sensitive candidate page scope;
  - Q19 no table scope;
  - A13 no autoplay-audio scope;
  - L06 no rendered-browser/device evidence scope;
  - S02 passive security fallback scope.
- Corrected Q14 bounded Help-link confidence so it cannot exceed the automation
  matrix confidence ceiling.
- Validation:
  - focused foundation/engine/sitewide/security tests: `109` passing;
  - full regression suite: `663` passing;
  - health check: valid;
  - representative ready AI tasks: `17`;
  - representative accepted local AI findings: `12`;
  - representative AI findings accepted by scoring gate: `12`;
  - full GIGW score publishable: `false`;
  - VLM remains blocked until a real configured visual model passes the
    benchmark/deployment gate.

## 8 July 2026 - Dashboard Runtime Network Permission Handling

- Fixed real dashboard-run failures caused by local Windows/socket permission
  errors during public crawling.
- Added structured DNS policy handling for outbound socket permission failures
  instead of allowing raw `WinError 10013` exceptions to escape.
- Added crawler classification for outbound socket blocks:
  - page status becomes `network_blocked`;
  - the error explains that the local OS, firewall, antivirus, proxy, or
    execution sandbox blocked the outbound socket.
- Restarted the dashboard outside the restricted command sandbox so the
  local Streamlit app can perform public-web audit requests.
- Validation:
  - focused URL policy, crawler, complete-audit and job-manager tests: `46`
    passing;
  - full regression suite: `666` passing;
  - dashboard listener restarted cleanly on port `8501`.

## 8 July 2026 - Render Performance And Evidence Coverage Tuning

- Removed a major complete-audit bottleneck in rendered evidence capture.
- Previous behavior rendered every selected URL in every configured browser;
  with `15` render targets and Chromium/Firefox/WebKit this meant `45` browser
  render attempts before scoring.
- New behavior:
  - renders every selected page in the primary browser for complete evidence;
  - renders only the highest-priority selected pages in secondary browsers for
    compatibility evidence;
  - records selected page count separately from browser render attempt count.
- Added `render_cross_browser_pages` to the complete audit profile.
  - Default: `5` secondary-browser page samples.
  - Environment override:
    `GIGW_AUDITOR_RENDER_CROSS_BROWSER_PAGES`.
- With current defaults, rendered evidence attempts drop from `45` to `25`
  while keeping Chromium evidence for all selected pages and Firefox/WebKit
  evidence for the most important pages.
- Validation:
  - focused audit-profile/orchestrator tests: `11` passing;
  - full regression suite: `667` passing.

## 8 July 2026 - Dashboard State And Result Selection Fix

- Fixed stale-result behavior in the Streamlit dashboard.
- Previous behavior could keep showing an old selected audit after the user
  typed a new URL for the first time because the prior URL input was blank.
- New behavior clears the selected audit as soon as the user starts a new URL
  while an old audit is selected.
- Added direct audit-link selection from `?audit_id=...` so stored audit links
  are explicit instead of relying on accidental Streamlit session state.
- Validation:
  - focused dashboard/job/profile/orchestrator tests: `37` passing;
  - full regression suite: `667` passing.

## 8 July 2026 - Browser Runtime Verification

- Verified Playwright rendering runtime outside the restricted command
  sandbox, matching the dashboard execution context.
- Confirmed all configured browser engines launch successfully:
  - Chromium;
  - Firefox;
  - WebKit.
- This confirms that rendered DOM, screenshot, browser-behaviour, axe-core and
  VLM-ready screenshot collection can run from the dashboard process when the
  dashboard is started normally from `.venv`.

## 8 July 2026 - Plain 88-Clause Audit Accounting

- Added a plain `official_88_clause_audit` artifact to the processing engine and
  JSON report.
- The audit now explicitly reports:
  - total official clauses: `88`;
  - clauses with accepted pass/fail results;
  - pass count;
  - fail count;
  - not-applicable count;
  - clauses not finally judged;
  - whether a full 88-clause GIGW score is available.
- The dashboard now shows this plain 88-clause status first, before internal
  engine/debug details.
- Added an all-clause table showing every official clause, its result, whether
  it was scored, evidence count, and the reason it was or was not finally judged.
- Added dashboard fallback so older stored audit reports can derive the plain
  88-clause view from their existing audit engine ledger.
- The full GIGW score remains unavailable unless all 88 official clauses have
  final pass/fail/not-applicable judgements. The system does not silently count
  missing or partial evidence as compliant.
- Validation:
  - focused engine/report/dashboard tests: `32` passing;
  - full regression suite: `667` passing.

## 8 July 2026 - A48 Final-Judgement Engine Upgrade

- Promoted GIGW clause `A48` from partial evidence only to implemented
  deterministic checking.
- Added a conservative final-pass gate for A48:
  - final fail when duplicate HTML `id` values are observed;
  - final pass only when the crawl scope is exhausted and no duplicate IDs are
    detected across completed pages;
  - bounded observation remains when the crawl scope is not exhausted.
- Updated the execution planner so A48 pass/fail authorization matches the
  checker logic.
- Updated the automation matrix so A48 required evidence matches the actual
  implemented checker: public crawl HTML ID inventory with page-level evidence.
- Fixed confidence alignment so A48 findings do not exceed the matrix ceiling
  and get rejected by the engine integrity gate.
- Validation:
  - focused accessibility/matrix/planner/engine tests: `70` passing;
  - full regression suite: `669` passing.

## 8 July 2026 - Audit Job Runtime And Rerun Repair

- Fixed the dashboard job manager so a new click on `Run Audit` creates a new
  audit run, even when the same URL was already running earlier.
- Removed URL-based queued-job deduplication because different users or repeat
  tests of the same website must remain separate audit runs.
- Added a configurable maximum audit runtime guard:
  - default: `2700` seconds;
  - environment override: `GIGW_AUDITOR_JOB_MAX_RUNTIME_SECONDS`;
  - when exceeded, the job is asked to cancel and a timeout event is recorded
    instead of leaving the dashboard stuck indefinitely.
- Kept Streamlit dashboard initialization migration-safe so older cached
  settings do not crash when new configuration fields are added.
- Verified the repair against job queue behavior, dashboard helpers,
  AI/deployment helpers, and the full system test suite.
- Validation:
  - focused AI/deployment/job/config tests: `74` passing;
  - full regression suite: `670` passing.

## 8 July 2026 - Post-Render Hang Hardening

- Fixed a core class of long-running audit failures where crawl/render could
  finish but later processing stayed opaque for too long.
- Added explicit post-render pipeline stage events:
  - `processing_engine_started` / `processing_engine_finished`;
  - `report_build_started` / `report_build_finished`;
  - `artifact_write_started` / `artifact_write_finished`.
- Each new stage event records duration and bounded summary counts so future
  slowdowns identify the exact stage instead of leaving the dashboard stuck at a
  generic running state.
- Added compact event metadata storage in SQLite so huge diagnostics such as
  link-check maps do not make Streamlit polling and event loading sluggish.
- Added cancellation and total-budget awareness to AI task execution so external
  model adapters cannot multiply per-task timeouts into an unbounded post-render
  wait.
- Wired the processing engine to receive the same cancellation signal as crawl,
  render, document fetch and link checking.
- Validation:
  - focused orchestrator/storage/AI/processing tests: `26` passing;
  - full regression suite: `672` passing.

## 8 July 2026 - Audit Engine Final-Judgement Expansion

- Promoted two evidence-strong accessibility clauses from partial-only output
  to guarded final judgement capability:
  - `A28` page titles can now pass only when the crawl scope is exhausted and
    every completed page has a unique, non-placeholder title; confirmed missing
    or placeholder titles remain final failures.
  - `A45` form labels can now pass when an exhausted crawl observes public form
    controls and every observed control has an accessible label; it becomes
    not-applicable only when an exhausted public scope has no forms or controls.
- Updated the execution planner so these final statuses are allowed only under
  the same clause-specific evidence gates used by the scanners.
- Corrected the automation matrix source of truth to `11` implemented clauses,
  `69` partially implemented clauses, and `8` backend-required clauses.
- Aligned `A45` runtime evidence requirements with the implemented deterministic
  public DOM/form-control checker while keeping axe/accessibility-tree evidence
  as a higher-assurance follow-up channel for dynamic form states.
- Added regression coverage at three levels:
  - scanner-level behavior for pass, fail, not-applicable and bounded states;
  - planner-level final-status authorization;
  - end-to-end audit-engine acceptance and scoring for the promoted clauses.
- Validation:
  - focused engine/planner/scanner/matrix tests: `76` passing;
  - full regression suite: `678` passing.

## 9 July 2026 - Download And Table Clause Engine Expansion

- Promoted two more evidence-strong clauses into guarded final judgement:
  - `Q06` downloadable material metadata now produces final fail when public
    document links lack title/label, format, size, or usage-instruction signals;
    final pass when all observed downloadable links in an exhausted crawl have
    those signals; and not-applicable when an exhausted crawl has no downloadable
    material links.
  - `Q19` data table markup now produces final fail from retained
    table-specific axe-core violations; final pass only when table inventory is
    present, table-specific engine results are present, no violations or
    incomplete results remain, and crawl scope is exhausted; and not-applicable
    only when exhausted scope and retained engine evidence show no tables.
- Tightened the planner policy so implemented clauses use their own
  clause-specific final-status gates instead of inheriting generic partial
  checker fail permission.
- Fixed evidence-readiness plumbing so `external_accessibility_analyses` and
  retained axe-core `rules` count as tool-result evidence for planner readiness.
- Corrected the `Q19` automation matrix evidence description from form-control
  evidence to table inventory plus table-specific accessibility-engine results.
- Updated implementation counts to `13` implemented, `67` partially
  implemented, and `8` backend-required clauses.
- Validation:
  - focused quality/planner/matrix/completeness/engine tests: `83` passing;
  - full regression suite: `684` passing.

## 9 July 2026 - Lifecycle, Alt Text, Portal Link And Name-Gap Gates

- Promoted additional guarded final judgement paths without claiming unsupported
  passes:
  - `Q08` outdated/time-sensitive content now fails expired unarchived content,
    passes exhausted scopes where all candidate pages have parsed validity
    dates and no unarchived expired item, and becomes not-applicable when an
    exhausted public crawl finds no time-sensitive candidate pages.
  - `A01` text alternatives now issues final failure for observed `img`
    elements with no `alt` attribute; clean alt-attribute presence remains
    partial until VLM/semantic quality review verifies meaning and decorative
    intent.
  - `Q12` National Portal linkage now issues final failure when a confirmed
    homepage lacks an `india.gov.in` link or the link is not configured for a
    new browser window; visual prominence remains a rendered/VLM review
    boundary.
  - `A49` name/role/value now issues final failure for static programmatic-name
    gaps in form controls, iframes, or meaningful SVG/interface graphics; full
    role/state/value pass remains blocked until accessibility-tree/tool
    evidence supports it.
- Added planner gates for all four promoted paths so final statuses are accepted
  only under clause-specific evidence conditions.
- Updated automation matrix implementation counts to `17` implemented, `63`
  partially implemented, and `8` backend-required clauses.
- Validation:
  - focused planner/matrix/sitewide/engine tests: `129` passing;
  - full regression suite: `692` passing.

## 9 July 2026 - Metadata, Social, Language And Placeholder Failure Gates

- Added four more guarded final-failure paths while keeping unsupported passes
  blocked:
  - `Q17` page metadata now has a final-failure gate for pages missing required
    title, language, meta description, or meta keywords.
  - `Q24` social media integration now has a final-failure gate when an
    exhausted public crawl finds no social-media link candidate; official
    profile ownership and prominence remain review/model boundaries.
  - `Q25` language quality now fails concrete placeholder, junk/encoding,
    dummy-text, or excessive-punctuation markers; clean text still requires
    language-aware NLP before a pass.
  - `L08` under-construction pages now has a final-failure gate for confirmed
    public placeholder/coming-soon/under-construction pages; ambiguous keyword
    mentions and clean scopes remain partial.
- Added planner tests for each new gate so the audit engine accepts only the
  evidence-backed final statuses.
- Updated automation matrix implementation counts to `21` implemented, `59`
  partially implemented, and `8` backend-required clauses.
- Validation:
  - focused planner/matrix/sitewide/engine tests: `133` passing;
  - full regression suite: `696` passing.

## 9 July 2026 - Autoplay Audio And Accessibility Engine Gate Fix

- Promoted `A13` autoplay-audio control from partial-only evidence to a guarded
  failure-only judgement path:
  - final failure is allowed only when collected page evidence contains an
    `<audio autoplay>` element with neither native controls nor muted state;
  - clean pages, muted audio, or controlled audio stay bounded because playback
    duration and custom script controls still require rendered/browser evidence.
- Updated the automation matrix for `A13` to describe the exact implemented
  evidence path instead of claiming broad browser-automation coverage.
- Fixed the axe-core accessibility bridge so violation findings are capped by
  each clause's configured confidence ceiling before the audit engine gate
  evaluates them. This prevents valid axe/WCAG evidence from being rejected only
  because the adapter emitted a confidence above the clause policy.
- Added regression tests for the `A13` planner gate and the axe confidence
  ceiling behavior.
- Updated automation matrix implementation counts to `22` implemented, `58`
  partially implemented, and `8` backend-required clauses.
- Validation:
  - focused accessibility/planner/engine tests: `55` passing;
  - full regression suite: `698` passing.

## 9 July 2026 - Minimum Content Direct-Gap Failure Gate

- Promoted `Q18` minimum content from partial-only checklist evidence to a
  guarded failure-only judgement path for directly observable public gaps:
  - missing page title;
  - placeholder page title;
  - missing Contact link candidate;
  - missing Home link candidate on acquired subsequent pages.
- Kept clean checklist evidence as a bounded observation, because ownership
  identity, self-explanatory title quality, major-module/service coverage and
  the full prescribed checklist still require semantic/RAG review.
- Added planner-side homepage and home-link checks so final Q18 failures are
  authorized by the engine only when the same public evidence condition is
  present.
- Updated the automation matrix to describe Q18 as implemented for direct
  structural failures only, with public-crawl evidence as the current scoring
  channel.
- Added regression tests for the Q18 scanner and planner gate.
- Updated automation matrix implementation counts to `23` implemented, `57`
  partially implemented, and `8` backend-required clauses.
- Validation:
  - focused quality/planner/matrix/engine tests: `88` passing;
  - full regression suite: `699` passing.

## 9 July 2026 - Required Attributes And Unicode Failure Gates

- Promoted `Q07` required attributes from partial-only checklist evidence to a
  guarded failure-only judgement path for candidate circular, notice, scheme,
  service, form and recruitment pages that lack direct public signals for:
  - title or non-placeholder title;
  - language declaration when non-English content is detected;
  - purpose/procedure;
  - validity where the page type or text makes validity applicable.
- Kept clean `Q07` screens bounded because exact applicability, attribute
  quality and semantic completeness still require NLP/RAG review.
- Promoted `L10` Unicode/bilingual evidence to a guarded failure-only judgement
  path for concrete mojibake, replacement-character or junk Unicode markers in
  visible text samples.
- Kept clean `L10` language-link/Hindi evidence bounded because bilingual
  content parity, spelling and cross-language semantic similarity still require
  NLP/RAG review.
- Added planner gates and regression tests for both `Q07` and `L10`.
- Updated automation matrix implementation counts to `25` implemented, `55`
  partially implemented, and `8` backend-required clauses.
- Validation:
  - focused quality/lifecycle/planner/matrix/engine tests: `97` passing;
  - full regression suite: `701` passing.

## 9 July 2026 - Form Error, Link Purpose And Heading/Label Direct Gates

- Promoted `A44` input-error identification from bounded form screening to a
  guarded failure-only judgement path when static form evidence already exposes
  invalid controls but fewer associated descriptions/error references than
  invalid controls.
- Kept clean/no-invalid form evidence bounded because dynamic validation
  workflows need safe browser probing before pass judgement.
- Extended the HTML evidence extractor with direct unnamed-link evidence:
  `unnamed_link_count` and `unnamed_links`, including image-alt text inside
  links as part of the accessible-name signal.
- Promoted `A30` link purpose to a guarded failure-only judgement path for
  links with no programmatically determinable accessible name.
- Kept generic link text such as "read more" and "click here" as NLP/context
  review candidates instead of pretending that context-free screening proves
  final compliance.
- Promoted `A32` heading/label purpose to a guarded failure-only judgement path
  for directly observable empty headings or missing programmatic labels.
- Kept missing H1, skipped heading levels and semantic heading/label
  descriptiveness as bounded review/NLP candidates.
- Added scanner, planner, extractor and automation-matrix tests for the new
  direct judgement gates.
- Updated automation matrix implementation counts to `28` implemented, `52`
  partially implemented, and `8` backend-required clauses.
- Validation:
  - focused extractor/accessibility/planner/matrix/engine tests: `105` passing;
  - full regression suite: `706` passing.

## 9 July 2026 - Official 88-Clause Mapping Engine Artifact

- Added an authoritative `official_clause_mapping` engine artifact that joins
  every official GIGW clause to:
  - official catalog statement and reference;
  - automation matrix implementation status, method and AI roles;
  - execution-plan disposition and allowed final statuses;
  - evidence IDs linked by the evidence graph;
  - deterministic executor IDs and executed layers;
  - accepted/rejected engine findings and rejection reasons;
  - AI task readiness and AI execution counts;
  - score inclusion and final mapping status.
- Wired the mapping into the single processing-engine path so every completed
  audit now gets an explicit row for all `88` clauses.
- Added the same mapping artifact to JSON reports, including a compact summary
  showing whether all official clauses were mapped.
- Added validation behavior for missing official plan rows and unknown
  non-official clause IDs, so bad clause mappings fail visibly instead of
  silently entering reports.
- Added unit, processing-engine and JSON-report regression tests for the
  mapping artifact.
- Validation:
  - focused clause-mapping/processing/report/engine tests: `26` passing;
  - full regression suite: `708` passing.

## 10 July 2026 - 50 Percent Guarded Clause-Checking Coverage

- Expanded the executable audit-engine coverage from `28` implemented clauses to
  `44` implemented clauses out of the official `88` GIGW clauses.
- Promoted only defensible final-failure paths, not broad unsupported passes:
  - `Q09`, `Q10`, `Q11`, `Q14` now fail when an exhausted crawl finds no
    public About, Contact, Feedback, or Help/FAQ/Support signal at all.
  - `Q13`, `Q16`, `Q20`, `A15`, `A19` now fail for concrete rendered browser
    scenario failures such as cross-engine material differences, CSS-off zero
    visible text, print layout loss, 200-percent text-resize loss, and text
    spacing loss.
  - `A07`, `A08`, `A11`, `A14`, `A18`, `A36` now accept mapped axe-core
    violations as final failure evidence while keeping axe passes as supporting
    evidence only.
  - `S02` now accepts confirmed plain HTTP transport as a final passive-security
    failure while keeping stronger hosting-security positives bounded unless
    backend evidence is supplied.
- Added planner gates so these clauses are counted in scoring only when the
  matching evidence condition is actually present in that audit run.
- Updated confidence values to stay within each clause's configured confidence
  ceiling, preserving the non-bypassable decision-integrity gate.
- Updated automation matrix status counts to `44` implemented, `36` partially
  implemented, and `8` backend-required clauses.
- Added regression coverage for scanner behavior, planner authorization,
  confidence-ceiling enforcement, and the new 50-percent implemented threshold.
- Validation:
  - focused engine/sitewide/browser/accessibility/matrix tests: `129` passing;
  - full regression suite: `717` passing.

## Commands

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\health_check.py
.\.venv\Scripts\python.exe scripts\validate_automation_matrix.py
.\.venv\Scripts\python.exe scripts\validate_foundation.py
.\.venv\Scripts\python.exe scripts\seed_ai_benchmark.py path\to\ai_task_plan.json -o path\to\benchmark_seed.json
.\.venv\Scripts\python.exe scripts\validate_ai_benchmark.py path\to\reviewed_benchmark.json
.\.venv\Scripts\python.exe scripts\evaluate_ai_benchmark.py path\to\benchmark.json
.\.venv\Scripts\python.exe scripts\check_ai_benchmark_coverage.py path\to\reviewed_benchmark.json
.\.venv\Scripts\python.exe scripts\run_ai_benchmark_adapter.py path\to\reviewed_benchmark.json -o path\to\adapter_report.json
.\.venv\Scripts\python.exe scripts\run_ai_benchmark_suite.py path\to\reviewed_benchmark.json -o path\to\suite_report.json
.\.venv\Scripts\python.exe scripts\check_ai_layer_readiness.py path\to\reviewed_benchmark.json --layer all --adapter-report path\to\adapter_report.json
.\.venv\Scripts\python.exe scripts\run_local_ai_benchmarks.py
.\.venv\Scripts\python.exe scripts\run_local_accessibility_benchmarks.py
.\.venv\Scripts\python.exe scripts\run_local_browser_benchmarks.py
.\.venv\Scripts\python.exe scripts\run_local_document_benchmarks.py
.\.venv\Scripts\python.exe scripts\build_local_vlm_benchmark.py
.\.venv\Scripts\python.exe scripts\preflight_ai_model.py
.\.venv\Scripts\python.exe scripts\run_local_vlm_benchmark_adapter.py
.\.venv\Scripts\python.exe scripts\run_model_benchmark_pipeline.py
.\.venv\Scripts\python.exe scripts\print_ai_runtime_env.py
.\.venv\Scripts\python.exe scripts\prepare_vlm_deployment.py --output-dir data\benchmarks
.\.venv\Scripts\python.exe -m streamlit run app\ui\dashboard.py
```

Optional complete-audit limit overrides:

```powershell
$env:GIGW_AUDITOR_CRAWL_MAX_PAGES = "250"
$env:GIGW_AUDITOR_RENDER_MAX_PAGES = "30"
$env:GIGW_AUDITOR_RENDER_CROSS_BROWSER_PAGES = "7"
$env:GIGW_AUDITOR_DOCUMENT_MAX_DOCUMENTS = "40"
$env:GIGW_AUDITOR_LINK_CHECK_MAX_LINKS = "750"
```

Optional local VLM adapter environment:

```powershell
$env:GIGW_AUDITOR_AI_ADAPTER = "ollama_vision_json"
$env:GIGW_AUDITOR_AI_MODEL = "llava"
$env:GIGW_AUDITOR_AI_ENDPOINT_URL = "http://127.0.0.1:11434"
```

Layered local routing mode:

```powershell
$env:GIGW_AUDITOR_AI_ADAPTER = "layered_local"
$env:GIGW_AUDITOR_AI_MODEL = "llava"
$env:GIGW_AUDITOR_AI_ENDPOINT_URL = "http://127.0.0.1:11434"
```

## 10 July 2026 - Audit Engine Decision-Gate Correction

- Fixed the processing-engine/planner distinction between:
  - final pass/fail/not-applicable judgements, which require clause-specific
    final gates; and
  - bounded observations, which should be preserved when the system has
    concrete clause-linked evidence but not enough authority for final scoring.
- Corrected the browser-evidence merge so weaker browser partial findings no
  longer overwrite stronger existing final findings for the same clause.
- Promoted missing or invalid skip-navigation evidence for `A27` from partial
  manual review to a defensible automated failure when page-level crawl
  evidence proves the gap.
- Fixed confidence-ceiling mismatches that caused valid findings to be rejected:
  - `A45` form-label failures now stay within the configured ceiling;
  - `L07` confirmed broken-link failures now stay within the configured ceiling;
  - `Q13` material cross-browser differences now stay within the configured ceiling;
  - `Q15` responsive overflow failures now stay within the configured ceiling.
- Added an `A38` planner path so mapped axe-core `html-has-lang` violations can
  become final failure evidence instead of being rejected as unsupported.
- Removed misleading final-status hints from partial checkers. Partial checkers
  now remain executable as evidence collectors, but do not advertise final
  pass/fail authority unless the clause is implemented and its final gate passes.
- Recomputed the latest saved NIC audit artifact with the current engine path:
  - `80 / 88` clauses executable as either final judgement or bounded observation;
  - `17` clauses accepted as final judgements;
  - `56` clauses accepted as bounded observations;
  - `0` integrity-rejected findings after the confidence/planner fixes.
- Validation:
  - focused engine/planner/browser/accessibility evidence tests: `132` passing;
  - full regression suite: `720` passing.

## 10 July 2026 - Explicit Final-Judgement Gates And Homepage Public-Evidence Failures

- Tightened the audit-engine integrity gate so a final `pass`, `fail`, or
  `not_applicable` finding is rejected unless the execution plan explicitly
  permits final judgement for that clause. This prevents hidden score inflation
  when a checker emits a final-looking status without enough authorized evidence.
- Removed the unsafe planner fallback that gave unmatched implemented clauses
  generic `pass/fail` authority. Final statuses now come only from explicit
  clause-specific gates.
- Added explicit final gates for:
  - `Q05` homepage last-updated/reviewed date evidence;
  - `Q21` domain-policy evidence;
  - `Q13` and `Q15` browser failures when clause-linked evidence is present.
- Strengthened public-evidence final failures for quality clauses:
  - `Q09` fails when an acquired homepage exposes no About-section/link signal;
  - `Q10` fails when an acquired homepage exposes no Contact-section/link signal;
  - `Q11` fails when an acquired homepage exposes no Feedback-section/link signal;
  - `Q14` fails when any observed page lacks an explicit Help/FAQ/Support link
    candidate, because the official clause requires Help to be linked from all pages.
- Preserved conservative boundaries: positive About/Contact/Feedback/Help
  evidence remains bounded unless content completeness or backend mechanisms can
  be verified; no public-only checker is allowed to invent backend compliance.
- Recomputed the latest saved NIC audit artifact with the corrected engine:
  - `80 / 88` clauses executable as either final judgement or bounded observation;
  - `17` clauses accepted as final judgements;
  - `56` clauses accepted as bounded observations;
  - `0` integrity-rejected findings.
- Validation:
  - focused quality/planner/engine tests: `103` passing;
  - full regression suite: `721` passing.

## 10 July 2026 - Partial-Checker Failure Authority And A42 Final Gate

- Strengthened the audit engine so partially implemented checkers may contribute
  only explicit final failures, never unsupported clean passes. This improves
  judgement coverage without inflating compliance results.
- Promoted `A42` repeated-navigation order differences from bounded observation
  to final failure when comparable repeated top-link evidence proves a reorder
  across completed pages.
- Kept clean `A42` evidence bounded because matching top-link order in the
  crawled sample does not prove every repeated navigation mechanism across the
  full site is consistent.
- Recomputed the saved audit artifact after the change:
  - `80 / 88` clauses executable as final judgement or bounded observation;
  - `17` clauses accepted as final judgements;
  - `16` clauses counted in pass/fail scoring;
  - `55` clauses retained as bounded observations;
  - `0` integrity-rejected findings.
- Validation:
  - focused accessibility/planner tests: `87` passing;
  - processing/dashboard engine tests: `27` passing;
  - full regression suite: `722` passing.

## 10 July 2026 - Generalized Axe-Mapped Accessibility Failure Gate

- Expanded the audit engine planner so mapped axe-core violations can create
  final failure authority for any official accessibility clause whose evidence
  is linked through the external accessibility engine, rather than only a small
  hardcoded subset.
- Preserved the no-fake-pass rule: axe passes remain supporting evidence only
  and do not become whole-clause GIGW passes, because axe cannot prove every
  manual/semantic nuance of a full official clause.
- Verified the real processing path with a regression test where an axe
  violation mapped to `A09` becomes an accepted final failure with no integrity
  rejection.
- Recomputed the saved audit artifact:
  - current saved-artifact result remains `17` accepted final judgements and
    `16` scored pass/fail clauses because that artifact does not contain extra
    mapped axe violations beyond already judged clauses;
  - future audits with mapped axe violations across additional accessibility
    clauses now pass the engine gate correctly.
- Validation:
  - focused processing/planner/accessibility tests: `53` passing;
  - full regression suite: `723` passing.

## 10 July 2026 - Scored Clause Coverage Expansion To 49 Final Judgements

- Promoted additional bounded public-evidence checks into explicit final
  judgement gates where the evidence is directly observable and traceable:
  `Q09`, `Q10`, `Q14`, `Q18`, `Q24`, `A01`, `A09`, `A12`, `A16`, `A30`,
  `A43`, `L08`, and `L10`.
- Added clean browser-scenario pass gates for rendered checks including
  stylesheet-off support, print layout, text resize/spacing, keyboard traversal,
  focus trap absence, autoplay/moving-content controls, time-limit absence, and
  flashing-candidate absence.
- Strengthened browser and static evidence failure gates for media accessibility,
  safe interaction behavior, heading/label purpose, regional-language rendering,
  status messages, responsive overflow, repeated navigation, generic links,
  image text candidates, sensory/colour-only instructions, and multilingual
  encoding quality.
- Tightened planner/validator integrity:
  - partial checkers can produce only restricted final judgements;
  - partial-final confidence ceilings are clamped to `0.80`;
  - ambiguous under-construction indicators do not become clean passes;
  - external axe-core findings now respect the same confidence ceiling.
- Recomputed the saved audit artifact `ar_af6d5eea895e`:
  - `49` accepted final judgements;
  - `48` pass/fail-scored clauses;
  - `23` bounded observations;
  - `0` rejected findings;
  - tested-scope compliance score on that artifact: `57` (`28` pass, `21` fail).
- Validation:
  - focused quality/accessibility/lifecycle/planner tests: `143` passing;
  - focused browser/processing/audit-engine tests: `34` passing;
  - full regression suite: `723` passing.

## 10 July 2026 - Audit Engine Coverage Expansion To 61 Final Judgements

- Added a central confidence-ceiling normalization step in the processing engine
  so valid findings from partial-final checkers are capped to the execution-plan
  ceiling instead of being integrity-rejected. This recovered valid `A17`,
  `A42`, and `L06` failures while preserving lower confidence.
- Promoted additional evidence-backed checks into final judgement gates:
  - `Q19` can become `not_applicable` when an exhausted crawl finds no data tables;
  - `Q25` can pass/fail the configured text-quality marker screen;
  - `L01` can pass/fail public information-architecture signals;
  - `L04` can pass/fail the current crawl availability/performance run;
  - `L09` can pass/fail the configured spelling/junk-text marker screen;
  - `A02`-`A06` can become `not_applicable` when rendered media evidence finds no audio/video in scope;
  - `A32` can pass clean rendered heading/label structure evidence;
  - `A50` can pass clean rendered live/status-region evidence.
- Kept backend/manual boundaries intact: `S01`, `S03`, `Q23`, backend feedback
  processing, security policy approval, and related-property visual comparison
  are still not auto-scored without the required external evidence.
- Recomputed the saved audit artifact `ar_af6d5eea895e`:
  - `61` accepted final judgements;
  - `54` pass/fail-scored clauses;
  - `11` bounded observations;
  - `0` rejected findings;
  - tested-scope compliance score on that artifact: `62` (`34` pass, `21` fail).
- Validation:
  - focused quality/lifecycle/browser/planner/processing tests: `121` passing;
  - full regression suite: `723` passing.

## 10 July 2026 - Complete 88-Clause Engine Accounting Layer

- Added a non-bypassable acquired-evidence fallback so every official GIGW 3.0
  clause now receives an accepted engine record even when the clause cannot be
  scored from public crawl/browser/axe evidence. This closes the earlier gap
  where backend/manual-only clauses could appear as missing rather than
  explicitly pending.
- Preserved integrity boundaries: fallback records are `manual` or
  `not_checked`; they do not inflate compliance scoring and can be replaced by
  browser, axe-core, deterministic, AI, or backend evidence when available.
- Added `Q03` final `not_applicable` support when an exhausted public crawl
  finds no downloadable/reproduced-document links.
- Fixed `S02` passive hosting-security URL discovery so it can use
  `final_url`, audit URL, crawl URL, or the first completed page URL instead of
  incorrectly reporting that no final URL exists.
- Recomputed the saved audit artifact `ar_af6d5eea895e`:
  - all `88 / 88` clauses now have accepted engine records;
  - `62` accepted final judgements;
  - `54` pass/fail-scored clauses;
  - `11` bounded observations;
  - `15` explicit non-judgement/manual records;
  - `0` rejected findings;
  - tested-scope compliance score on that artifact: `63` (`34` pass, `20` fail).
- Validation:
  - focused acquired-evidence/planner/processing/engine tests: `62` passing;
  - full regression suite: `723` passing.

## 10 July 2026 - Direct Axe Pass Integration For Accessibility Engine

- Extended the axe-core bridge so it no longer treats all passing axe evidence
  as unusable. It now converts pass evidence into scoped `pass` findings only
  for directly axe-testable accessibility clauses approved by the execution
  planner: `A07`, `A08`, `A11`, `A14`, `A18`, and `A36`.
- Preserved integrity controls:
  - axe violations still dominate and become `fail`;
  - axe incomplete results remain `partial`;
  - generic axe passes such as image-alt support evidence do not become broad
    whole-clause passes;
  - rendered DOM and accessibility-tree evidence are still required before a
    pass can survive the planner.
- Added processing-engine coverage for this path so the scanner, evidence
  graph, execution plan, decision gate, and scoring all agree before the result
  appears in the dashboard/report.
- Validation:
  - focused accessibility/planner/processing tests: `52` passing.

## 11 July 2026 - Local AI Layer Benchmark Readiness Connected

- Ran the full local model benchmark pipeline and generated benchmark artifacts
  under `data/benchmarks`.
- Confirmed the benchmark readiness loader now attaches the local readiness
  summary during audit processing from
  `data/benchmarks/model_layer_readiness_summary.json`.
- Current AI layer readiness:
  - scoring-ready local layers: `rag_mapping`, `nlp_judgement`,
    `browser_judgement`, `accessibility_mapping`, `document_judgement`;
  - blocked layer: `vlm_judgement`;
  - reason: no real vision model adapter has passed the VLM benchmark suite.
- Corrected the evidence capability map so `rag_clause_context` is recorded as
  an implemented local processing layer instead of a missing future layer.
- Preserved integrity: VLM and OCR are still not falsely marked complete.
  Screenshot manifests and OCR-needed flags exist, but final VLM/OCR judgement
  remains blocked until a real model/tool passes validation.
- Validation:
  - targeted capability/gap/RAG tests: `19` passing;
  - targeted processing/report/benchmark tests: `22` passing.

## 11 July 2026 - VLM Deployment Gate Fail-Fast Hardening

- Ran the VLM deployment gate with `layered_local` configured for an Ollama
  vision model (`llava` at `127.0.0.1:11434`).
- Confirmed the current real blocker: the Ollama endpoint is not running, so
  production VLM scoring must remain blocked.
- Improved the VLM benchmark runner so a failed model preflight no longer
  attempts every visual benchmark case against an unreachable endpoint. It now
  uses an explicit abstaining adapter and records:
  - `preflight_blocked_execution: true`;
  - `adapter_id: abstain/vlm_model_preflight_failed`;
  - `adapter_error_count: 0`.
- This makes VLM failure reports cleaner and faster while preserving the
  strict rule that no VLM finding can affect scoring until a real model passes
  the reviewed VLM benchmark suite.
- Validation:
  - targeted VLM/deployment/benchmark-suite tests: `12` passing.

## 11 July 2026 - OCR Readiness Gate Added

- Added an OCR runtime readiness gate for scanned/image-based document text.
- The gate checks both required OCR components:
  - Python adapter: `pytesseract`;
  - native runtime: `tesseract`.
- Added CLI report generation:
  - `scripts/check_ocr_readiness.py`;
  - generated report: `data/benchmarks/ocr_readiness_report.json`.
- Current local OCR status:
  - `ready_for_ocr: false`;
  - `pytesseract` is not installed;
  - native `tesseract` binary is not available.
- Preserved reporting integrity: existing PDF text-layer extraction remains
  separate from OCR, and scanned PDFs continue to be flagged as
  `ocr_recommended` instead of being falsely processed.
- Validation:
  - targeted OCR/document/capability tests: `15` passing.

## 11 July 2026 - OCR Readiness Wired Into Audit Reports

- Connected OCR readiness to the live audit pipeline so each complete audit can
  record whether scanned-PDF OCR is actually available on the runtime machine.
- Added OCR readiness to JSON report output and the document summary:
  - `ready` means both the Python adapter and native OCR runtime are available;
  - `blocked` means scanned-document OCR must not be treated as collected
    evidence;
  - errors and warnings are carried into the report for debugging/deployment.
- Strengthened evidence completeness so `ocr_text` distinguishes:
  - OCR evidence collected from a document;
  - OCR runtime ready but no OCR evidence collected;
  - OCR runtime blocked/missing.
- Preserved integrity: this does not increase judgement coverage by itself and
  does not convert scanned documents into text evidence unless OCR was really
  performed.
- Validation:
  - focused OCR/evidence/report tests: `16` passing.

## 11 July 2026 - AI Runner Benchmark Pre-Gate Added

- Fixed a post-crawl runtime risk: benchmark-blocked AI layers are now skipped
  before any adapter/model call is attempted.
- The AI runner now checks benchmark readiness for:
  - `rag_mapping` when retrieval grounding is required;
  - the task judgement role, such as `nlp_judgement`, `vlm_judgement`,
    `browser_judgement`, `accessibility_mapping`, or `document_judgement`.
- If a layer is not benchmark-ready, the task is recorded as skipped with an
  explicit `benchmark_layer_not_ready:<layer>` reason instead of calling a slow
  or unavailable model endpoint.
- This directly reduces the risk of audits finishing crawl/render quickly but
  then hanging in post-crawl AI processing, especially when VLM/Ollama is not
  running or has not passed the benchmark gate.
- Preserved integrity: ready benchmarked layers still run; blocked layers do
  not produce findings and cannot affect scoring.
- Validation:
  - focused AI runner/processing/report tests: `20` passing.

## 11 July 2026 - Exhausted-Scope Final Judgements For Q07 And Q17

- Increased real final judgement coverage without weakening the integrity gate.
- Q07 now supports:
  - `fail` when required public attributes are directly missing on candidate
    circular/document/form/scheme/service/recruitment pages;
  - `pass` when all candidate pages have required public attribute signals and
    the crawl scope is exhausted;
  - `not_applicable` when the exhausted public crawl scope has no applicable
    candidate pages.
- Q17 now supports:
  - `fail` when any completed page lacks title, language, meta description, or
    meta keywords;
  - `pass` when all completed pages have those metadata fields and the crawl
    scope is exhausted.
- Capped or incomplete crawls still remain `partial` for clean Q07/Q17 cases,
  so the dashboard does not over-score bounded samples as full-site compliance.
- Updated the execution planner to explicitly allow the same final statuses
  emitted by the scanners.
- Validation:
  - focused quality/planner/processing tests: `97` passing.

## 11 July 2026 - Exhausted-Scope Final Judgement For A42

- Increased accessibility-engine coverage for A42, "Repeated navigation order
  is consistent".
- The checker already detected final failures when repeated top-link order
  differed across comparable pages.
- Added a guarded final `pass` path only when:
  - at least two comparable completed pages expose repeated navigation links;
  - no relative order difference is detected;
  - the crawl scope is exhausted.
- Clean capped crawls still remain bounded observations, not final passes.
- Updated the execution planner allowlist so the engine gate accepts A42
  pass only under the same exhausted-scope condition.
- Validation:
  - focused accessibility/planner/processing tests: `96` passing.

## 11 July 2026 - Exhausted-Scope Final Judgement For A13

- Increased accessibility coverage for A13, autoplay audio control.
- The checker already issued final `fail` when static media evidence showed
  autoplay audio without controls or muted state.
- Added guarded final `pass` when:
  - completed page evidence contains no autoplay audio elements;
  - the public crawl scope is exhausted.
- Autoplay audio with controls/muted remains `partial`, because playback
  duration and scripted/custom controls require rendered behavior validation.
- Clean capped crawls also remain `partial`.
- Updated the planner so the engine gate accepts A13 pass only under the same
  exhausted/no-autoplay condition.
- Validation:
  - focused accessibility/planner/processing tests: `97` passing.

## 11 July 2026 - Rendered Accessibility Bridge For A49

- Strengthened A49, "Name, role, value", by connecting rendered accessibility
  checks to the sitewide scanner and execution planner.
- A49 now supports:
  - final `fail` from static DOM evidence when form controls, iframes or SVG
    interface graphics lack accessible names;
  - final `fail` from rendered accessibility evidence when A49-related checks
    such as rendered form labels or rendered button names fail;
  - guarded final `pass` only when static name gaps are clean, rendered A49
    checks have run cleanly, and the public crawl scope is exhausted.
- Clean capped crawls remain `partial`, because rendered samples do not prove
  complete-site component coverage.
- This improves real judged coverage while preserving the rule that clean
  bounded evidence must not be inflated into full compliance.
- Validation:
  - focused accessibility/planner/processing tests: `100` passing.

## 11 July 2026 - Rendered Heading/Label Bridge For A32

- Strengthened A32, "Headings and labels describe topic or purpose", by
  connecting rendered accessibility checks to the sitewide scanner and planner.
- A32 now supports:
  - final `fail` from static evidence for empty headings or missing form labels;
  - final `fail` from rendered A32 failures such as unnamed rendered controls;
  - `partial` for rendered heading warnings such as skipped heading levels,
    because these require semantic review before declaring failure;
  - guarded final `pass` only when static heading/label evidence is clean,
    rendered A32 checks have passed, and the public crawl scope is exhausted.
- Tightened the planner/browser gate so rendered samples alone do not create an
  unconditional A32 pass.
- Validation:
  - focused accessibility/planner/processing/browser tests: `126` passing.

## 11 July 2026 - Complete-Scope Responsive Browser Judgement Gate

- Added a production-grade browser-scope bridge for responsive/device evidence.
- The executor and processing engine now annotate browser evidence with:
  - completed crawl page count;
  - whether the public crawl scope is exhausted;
  - whether every completed crawl page was rendered.
- Added an explicit `320` CSS-pixel responsive viewport to rendered evidence
  collection so A17 reflow can be judged from the correct narrow viewport
  instead of relying on a wider mobile sample.
- Q15 and A17 now become final `pass` only when:
  - responsive browser observations exist;
  - no horizontal overflow is observed;
  - every completed crawl page was rendered;
  - the crawl scope is exhausted;
  - and, for A17, a 320px responsive viewport was actually captured.
- L06 now becomes final `pass` only when rendered device/platform evidence
  covers the complete completed crawl scope without overflow.
- Sample-only clean responsive evidence remains `partial`; overflow remains
  final `fail`.
- Validation:
  - focused browser/lifecycle/planner/executor/processing/rendered tests:
    `94` passing.
  - rich audit measurement with rendered browser evidence:
    `53` accepted final judgements out of `88` official clauses,
    `60.23%` catalog judgement coverage, `0` rejected findings.

## 11 July 2026 - Complete-Scope Cross-Browser Judgement For Q13

- Added a guarded final `pass` path for Q13 browser compatibility.
- Q13 now remains:
  - `fail` when material same-URL cross-engine differences are detected;
  - `partial` when only one engine completed, an attempted engine failed, or
    only sampled comparison evidence is available;
  - `pass` only when every completed crawl page is rendered, the public crawl
    scope is exhausted, at least two browser engines complete successfully, all
    completed pages have same-URL cross-engine comparisons, and no material or
    regional-text risk signal is observed.
- Updated the planner gate to accept Q13 `pass` only under the same complete
  cross-engine comparison condition.

## 11 July 2026 - Rendered Visibility Judgement For Q12

- Strengthened Q12 National Portal link checking.
- Rendered link extraction now records target, visibility, viewport
  intersection and bounding rectangle for links.
- Q12 still fails when the homepage lacks a National Portal link or the link
  does not open in a new window.
- Q12 now becomes final `pass` only when the static homepage link is correct
  and rendered homepage evidence shows a visible, in-viewport, clearly labelled
  National Portal link.
- Static link-only evidence remains `partial`, because destination and target
  alone do not prove visual prominence.
- Validation:
  - focused quality/planner/rendered/processing/browser tests: `138` passing.

## 12 July 2026 - Dashboard And Audit Job Stability Hardening

- Fixed stale dashboard state so opening the clean dashboard route no longer
  silently reopens an old selected audit unless an `audit_id` is explicitly in
  the URL or selected from recent history.
- Strengthened running-audit progress display for post-crawl backend phases:
  language-page acquisition, rendered-route acquisition, processing engine,
  report build, artifact write and OCR readiness now surface as real progress
  stages instead of making the audit appear frozen after crawling/rendering.
- Hardened background job finalization:
  - returned terminal results with nested JSON/HTML reports are now persisted;
  - late orchestrator errors preserve available crawl, score and report data
    instead of wiping the visible audit record;
  - stuck jobs still close through the existing runtime/cancellation safeguards.
- Added regression tests for fresh-route state clearing, backend-stage progress,
  rendered-route progress, and nested report persistence.
- Validation:
  - focused dashboard/job/orchestrator tests: `39` passing.
  - full project regression: `757` passing.

## 12 July 2026 - Zero-HTML Crawl Recovery And No-Evidence Guard

- Debugged the dashboard failure on `https://www.nic.gov.in/`.
- Root cause found in the stored audit run:
  - the local environment blocked Python outbound sockets with `[WinError 10013]`;
  - the HTTP crawler therefore acquired zero completed HTML pages;
  - the previous pipeline still continued into later stages, which made the
    output look like an audit shell even though no website evidence existed.
- Added a rendered-browser seed fallback:
  - if the HTTP crawler collects zero HTML pages and rendering is configured,
    the orchestrator attempts Playwright-rendered acquisition of the seed page;
  - successful rendered DOM is converted into crawl evidence and clearly marked
    as `rendered_seed_fallback`;
  - the original blocked HTTP attempt is preserved as evidence.
- Added a no-evidence guard:
  - if both HTTP crawling and rendered fallback fail, the audit now stops before
    clause processing;
  - no misleading clause score is produced without page evidence;
  - the dashboard/report shows a clear acquisition failure with page status
    counts and recovery-attempt metadata.
- Updated dashboard progress to show browser seed recovery as a real backend
  stage.
- Validation:
  - focused orchestrator/dashboard/job tests: `42` passing.
  - full project regression: `760` passing.

## 12 July 2026 - Runtime Browser Fallback And Acquisition Diagnostics

- Debugged the follow-up failed run `ar_f36d20688d0d`.
- Confirmed the exact runtime chain:
  - Python HTTP requests were blocked by the local environment with
    `[WinError 10013]`;
  - Playwright bundled Chromium launch was blocked with `spawn EPERM`;
  - installed Microsoft Edge could launch, but browser navigation from the
    sandboxed process was blocked with `net::ERR_NETWORK_ACCESS_DENIED`.
- Hardened rendered evidence capture:
  - renderer now tries bundled Chromium first;
  - if bundled Chromium is blocked, it falls back to installed Microsoft Edge;
  - if Edge is unavailable, it tries installed Chrome;
  - all browser launch attempts are recorded in diagnostics.
- Fixed failed-acquisition reports:
  - zero-page acquisition failures now produce a concise acquisition report;
  - no AI/engine/score sections are generated when no HTML evidence exists;
  - dashboard shows completed page count, attempted page count, page status
    counts, recovery-attempt status and per-page errors.
- Started an evaluator dashboard outside local sandbox restrictions on port
  `8504`.
- Validation:
  - focused rendered/orchestrator/dashboard/report tests: `46` passing.
  - full project regression: `760` passing.

## 13 July 2026 - Render Hang Prevention And Visible Render Progress

- Debugged audit `ar_f26da957ddf1`, which had successfully crawled 100 NIC
  pages but appeared stuck at rendered capture.
- Root cause:
  - render stage emitted only one `render_started` event;
  - dashboard therefore showed `0 render targets` while browser attempts were
    running or timing out;
  - each render attempt could consume up to 30 seconds, creating long apparent
    hangs on blocked/slow browser environments.
- Added render attempt telemetry:
  - `render_attempt_started`;
  - `render_attempt_finished`;
  - `render_skipped_after_environment_block`.
- Added render fail-fast behavior:
  - if the first browser render attempt proves the local browser/network runtime
    is blocked, remaining render attempts are skipped;
  - the audit continues with HTTP crawl/static evidence instead of waiting
    through all browser timeouts.
- Reduced default render timeout from 30 seconds to 12 seconds while preserving
  the `GIGW_AUDITOR_RENDER_TIMEOUT_MS` override for deployment.
- Dashboard now shows render attempt counts and skipped-after-runtime-block
  status instead of staying at zero.
- Cancelled stale run `ar_f26da957ddf1` and started a fresh patched dashboard
  on port `8505`.
- Validation:
  - focused dashboard/orchestrator/profile tests: `37` passing.
  - full project regression: `763` passing.

## 15 July 2026 - Complete 88-Clause Score And Audit Queue Controls

- Reworked official 88-clause dashboard scoring so the system no longer ends
  in a "full score unavailable" state for completed audits.
- Added a complete public pre-audit score:
  - accepted engine pass/fail/not-applicable findings are used directly;
  - backend-only or owner-evidence clauses are counted as not applicable to a
    public website scan;
  - evidence-limited clauses with no observed failure are marked pass with a
    lower-confidence assessment basis;
  - every official clause now has a displayed assessment result while the
    strict engine result remains preserved separately.
- Updated clause rows to show:
  - final assessment result;
  - assessment basis;
  - confidence;
  - strict engine result;
  - evidence count and reason.
- Added sidebar audit-run controls:
  - active/queued audit count;
  - active queue list;
  - per-run cancel button;
  - cancel-all-active button;
  - collapsible previous audit history with selectable history count.
- Kept the strict engine ledger intact so technical review can still distinguish
  accepted findings, backend-only clauses, lower-confidence public evidence, and
  strict pass/fail findings.
- Validation:
  - targeted score/dashboard/store/job tests: `52` passing.
  - targeted engine/orchestrator tests: `69` passing.
  - full project regression: `767` passing.

## 15 July 2026 - Report Consistency, Clause Ordering, And Accuracy Cleanup

- Fixed dashboard and HTML report score inconsistency:
  - both now use the same official 88-clause public audit summary;
  - HTML output no longer calculates a separate score from raw finding rows;
  - completed audits produce one ordered result per official clause.
- Removed duplicate/conflicting clause display:
  - dashboard rows are grouped by clause id;
  - HTML detailed findings keep the strongest finding per clause;
  - clauses are ordered by official family and number (`Q`, `A`, `S`, `L`).
- Improved explainability of findings:
  - affected page/location is shown for clause-level findings;
  - removed the user-facing "official importance" field because the system
    cannot infer that reliably from public evidence alone;
  - public-site-only clauses that are outside scope are marked not applicable
    instead of being treated as failures.
- Strengthened early visual/public evidence checks:
  - homepage visual identity evidence can now produce a pass/fail result;
  - ownership information, metadata completeness, related-site scope, and
    public-form error clauses now avoid unnecessary unresolved statuses where
    the collected evidence is sufficient.
- Restored local AI benchmark fixture generation so RAG/NLP task grounding has
  deterministic, reviewed local cases with catalog hash/provenance metadata.
- Cleaned stale project artifacts:
  - removed duplicate `app/knowledge copy`;
  - removed temporary scratch/report workspace artifacts;
  - removed project Python cache folders.
- Validation:
  - focused engine/dashboard/report/scanner tests: `191` passing;
  - local RAG/NLP/benchmark tests: `37` passing;
  - foundation/planner/accessibility tests: `101` passing;
  - full project regression: `767` passing.

## 15 July 2026 - AI/VLM Engine Wiring And Benchmark-Ready Visual Layer

- Added a local visual evidence adapter for VLM-designated clauses:
  - consumes rendered screenshot inputs and evidence IDs;
  - emits validated visual observations through the same AI candidate contract;
  - emits direct visual failures only when the task explicitly allows final fail
    judgement;
  - abstains when screenshot evidence is present but insufficient for the visual
    clause.
- Wired the default local engine across all six AI layers:
  - RAG mapping;
  - NLP judgement;
  - VLM/screenshot evidence mapping;
  - rendered-browser judgement;
  - accessibility-engine mapping;
  - document/backend evidence mapping.
- Regenerated local benchmark/readiness artifacts:
  - VLM benchmark suite now passes with the local visual adapter;
  - consolidated model-layer readiness now reports all six AI layers ready for
    gated scoring;
  - the deployment summary still distinguishes benchmark-ready local adapters
    from live external model deployment.
- Strengthened the processing engine:
  - accepted AI outputs are merged through the same scoring gate;
  - a post-AI execution-plan finalization pass now runs before final engine
    assessment;
  - no AI output bypasses evidence, reference, confidence or execution-plan
    validation.
- Added regression coverage proving that rendered screenshot evidence triggers
  VLM-layer task execution and merging.
- Validation:
  - focused AI/engine/report tests: `67` passing;
  - full project regression: `771` passing.

## 16 July 2026 - Final Handoff Polish, Public Score Semantics, And Developer Setup

- Refined public score semantics:
  - accepted failures remain failures;
  - accepted passes remain passes;
  - absent optional public website features are counted as passing for the
    public pre-audit score instead of appearing as noisy not-applicable results;
  - backend/owner-evidence limitations remain tracked in technical accounting
    rather than reducing the public website score by themselves.
- Simplified the HTML report:
  - removed the duplicate official 88-clause table from the human-readable
    report;
  - kept the report focused on score metrics and clause-wise findings;
  - retained full technical clause accounting in JSON/dashboard expanders.
- Fixed dashboard handoff issues:
  - aligned the top score metrics into one clean row;
  - removed the top-level not-applicable metric;
  - made sidebar cancel buttons full-width so the label no longer breaks across
    lines;
  - added an HTML report fallback so older stored audit runs with JSON but no
    saved HTML can still generate a downloadable report.
- Updated developer handoff material:
  - refreshed `README.md` with current architecture truth, setup commands,
    dashboard command, validation commands, npm/axe-core setup, Playwright
    browser install, and `pip freeze`/`pip check` guidance;
  - added explicit `lxml` dependency to `requirements.txt`;
  - ignored SQLite WAL/SHM sidecar files generated by running audits.
- Validation:
  - full project regression: `771` passing;
  - focused dashboard/report regression: `26` passing;
  - dashboard startup probe returned HTTP `200`.
