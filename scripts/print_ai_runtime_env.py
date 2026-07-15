from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import DEFAULT_DATA_DIR


DEFAULT_READINESS_REPORT = DEFAULT_DATA_DIR / "benchmarks" / "model_layer_readiness_summary.json"


def _quote(value: str) -> str:
    return '"' + value.replace('"', '`"') + '"'


def _load_summary(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("layers"), dict):
        raise ValueError(f"{path} is not a valid AI layer readiness report.")
    return payload


def build_powershell_commands(
    *,
    readiness_report: Path = DEFAULT_READINESS_REPORT,
    adapter: str = "layered_local",
    endpoint_url: str = "http://127.0.0.1:11434",
    model_name: str = "llava",
) -> list[str]:
    """Build PowerShell commands for attaching benchmark readiness to runtime."""

    report = readiness_report.resolve()
    if not report.exists():
        raise FileNotFoundError(
            f"AI layer readiness report not found: {report}. "
            "Run scripts\\run_model_benchmark_pipeline.py first."
        )
    _load_summary(report)
    commands = [
        f"$env:GIGW_AUDITOR_AI_LAYER_READINESS_REPORT = {_quote(str(report))}",
        f"$env:GIGW_AUDITOR_AI_ADAPTER = {_quote(adapter)}",
    ]
    if adapter in {"layered_local", "ollama_json", "ollama_vision_json", "http_json"}:
        commands.append(f"$env:GIGW_AUDITOR_AI_ENDPOINT_URL = {_quote(endpoint_url)}")
    if adapter in {"layered_local", "ollama_json", "ollama_vision_json", "http_json"}:
        commands.append(f"$env:GIGW_AUDITOR_AI_MODEL = {_quote(model_name)}")
    return commands


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print PowerShell commands for attaching AI readiness artifacts to runtime.",
    )
    parser.add_argument(
        "--readiness-report",
        default=str(DEFAULT_READINESS_REPORT),
        help="Path to model_layer_readiness_summary.json.",
    )
    parser.add_argument(
        "--adapter",
        default="layered_local",
        choices=[
            "layered_local",
            "local_accessibility",
            "local_browser",
            "local_document",
            "local_nlp",
            "local_rag",
            "ollama_json",
            "ollama_vision_json",
            "http_json",
        ],
        help="AI adapter to configure.",
    )
    parser.add_argument(
        "--endpoint-url",
        default="http://127.0.0.1:11434",
        help="Endpoint URL for adapters that require one.",
    )
    parser.add_argument(
        "--model",
        default="llava",
        help="Model name for adapters that require one.",
    )
    args = parser.parse_args(argv)
    commands = build_powershell_commands(
        readiness_report=Path(args.readiness_report),
        adapter=args.adapter,
        endpoint_url=args.endpoint_url,
        model_name=args.model,
    )
    print("# Run these in the same PowerShell session before starting Streamlit:")
    for command in commands:
        print(command)
    print(".\\.venv\\Scripts\\python.exe -m streamlit run app\\ui\\dashboard.py")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())
