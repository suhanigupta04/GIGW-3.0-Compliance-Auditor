from __future__ import annotations

import importlib
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class OCRReadinessResult:
    """Runtime readiness report for OCR support.

    OCR is not a pure Python feature in this project. A working OCR path needs
    both a Python adapter and a native OCR executable, so this gate keeps scanned
    document handling explicit instead of silently pretending OCR ran.
    """

    ready_for_ocr: bool
    python_adapter_available: bool
    native_runtime_available: bool
    adapter_module: str = "pytesseract"
    native_binary: str = "tesseract"
    native_binary_path: str | None = None
    native_version: str | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0",
            "ready_for_ocr": self.ready_for_ocr,
            "python_adapter_available": self.python_adapter_available,
            "native_runtime_available": self.native_runtime_available,
            "adapter_module": self.adapter_module,
            "native_binary": self.native_binary,
            "native_binary_path": self.native_binary_path,
            "native_version": self.native_version,
            "errors": self.errors,
            "warnings": self.warnings,
            "readiness_note": (
                "OCR output may be used only when both the Python adapter and native "
                "OCR runtime are available. PDF text-layer extraction remains separate "
                "from OCR and must not be reported as OCR."
            ),
        }


def check_ocr_readiness(
    *,
    adapter_module: str = "pytesseract",
    native_binary: str = "tesseract",
    module_importer: Callable[[str], Any] = importlib.import_module,
    which: Callable[[str], str | None] = shutil.which,
    command_runner: Callable[..., Any] = subprocess.run,
) -> OCRReadinessResult:
    errors: list[str] = []
    warnings: list[str] = []

    try:
        module_importer(adapter_module)
        python_adapter_available = True
    except Exception as error:  # noqa: BLE001 - reported as readiness evidence.
        python_adapter_available = False
        errors.append(f"Python OCR adapter is unavailable: {adapter_module} ({error}).")

    binary_path = which(native_binary)
    native_runtime_available = bool(binary_path)
    native_version: str | None = None
    if not binary_path:
        errors.append(f"Native OCR runtime is unavailable: {native_binary}.")
    else:
        try:
            completed = command_runner(
                [binary_path, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            output = " ".join(
                str(part or "").strip()
                for part in (getattr(completed, "stdout", ""), getattr(completed, "stderr", ""))
                if str(part or "").strip()
            )
            native_version = output.splitlines()[0] if output else None
            if getattr(completed, "returncode", 1) != 0:
                native_runtime_available = False
                errors.append(
                    f"Native OCR runtime did not pass version check: return code {completed.returncode}."
                )
        except Exception as error:  # noqa: BLE001 - runtime check failures are evidence.
            native_runtime_available = False
            errors.append(f"Native OCR runtime version check failed: {error}.")

    if python_adapter_available and native_runtime_available:
        warnings.append(
            "OCR runtime is available, but OCR results still require bounded extraction, confidence accounting and tests before scoring."
        )

    return OCRReadinessResult(
        ready_for_ocr=python_adapter_available and native_runtime_available,
        python_adapter_available=python_adapter_available,
        native_runtime_available=native_runtime_available,
        adapter_module=adapter_module,
        native_binary=native_binary,
        native_binary_path=binary_path,
        native_version=native_version,
        errors=errors,
        warnings=warnings,
    )
