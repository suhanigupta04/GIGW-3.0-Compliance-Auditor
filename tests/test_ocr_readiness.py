from __future__ import annotations

from types import SimpleNamespace

from app.documents.ocr import check_ocr_readiness


def test_ocr_readiness_blocks_when_adapter_and_runtime_are_missing() -> None:
    def missing_import(_module_name: str):
        raise ImportError("missing")

    result = check_ocr_readiness(
        module_importer=missing_import,
        which=lambda _binary: None,
    )

    assert result.ready_for_ocr is False
    assert result.python_adapter_available is False
    assert result.native_runtime_available is False
    assert any("Python OCR adapter is unavailable" in error for error in result.errors)
    assert any("Native OCR runtime is unavailable" in error for error in result.errors)


def test_ocr_readiness_passes_when_adapter_and_runtime_are_available() -> None:
    def fake_import(module_name: str):
        return SimpleNamespace(__name__=module_name)

    def fake_runner(*_args, **_kwargs):
        return SimpleNamespace(returncode=0, stdout="tesseract 5.3.0\n", stderr="")

    result = check_ocr_readiness(
        module_importer=fake_import,
        which=lambda _binary: "C:\\Tools\\tesseract.exe",
        command_runner=fake_runner,
    )

    assert result.ready_for_ocr is True
    assert result.python_adapter_available is True
    assert result.native_runtime_available is True
    assert result.native_version == "tesseract 5.3.0"
    assert result.errors == []
