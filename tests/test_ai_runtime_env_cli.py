import json

import pytest

from scripts.print_ai_runtime_env import build_powershell_commands, run_cli


def _readiness_report(path):
    path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "layers": {
                    "nlp_judgement": {
                        "ready_for_scoring": True,
                        "violations": [],
                    }
                },
                "summary": {
                    "layer_count": 1,
                    "ready_layer_count": 1,
                    "blocked_layer_ids": [],
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def test_build_powershell_commands_attach_readiness_report(tmp_path) -> None:
    report = _readiness_report(tmp_path / "model_layer_readiness_summary.json")

    commands = build_powershell_commands(readiness_report=report)

    assert commands[0].startswith("$env:GIGW_AUDITOR_AI_LAYER_READINESS_REPORT")
    assert str(report.resolve()) in commands[0]
    assert '$env:GIGW_AUDITOR_AI_ADAPTER = "layered_local"' in commands
    assert '$env:GIGW_AUDITOR_AI_MODEL = "llava"' in commands


def test_build_powershell_commands_rejects_bad_readiness_report(tmp_path) -> None:
    report = tmp_path / "bad.json"
    report.write_text(json.dumps({"schema_version": "1.0"}), encoding="utf-8")

    with pytest.raises(ValueError, match="valid AI layer readiness"):
        build_powershell_commands(readiness_report=report)


def test_print_ai_runtime_env_cli_outputs_dashboard_command(tmp_path, capsys) -> None:
    report = _readiness_report(tmp_path / "model_layer_readiness_summary.json")

    exit_code = run_cli(["--readiness-report", str(report), "--adapter", "local_rag"])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "GIGW_AUDITOR_AI_LAYER_READINESS_REPORT" in output
    assert "streamlit run app\\ui\\dashboard.py" in output
