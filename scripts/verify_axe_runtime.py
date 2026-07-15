from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.accessibility.external_engine import run_axe_on_page


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        print(json.dumps({"valid": False, "error": str(error)}, indent=2))
        return 1

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_content('<html><body><main><img src="missing-alt.png"><button></button></main></body></html>')
            result = run_axe_on_page(page, "https://controlled.local/")
            browser.close()
    except Exception as error:  # noqa: BLE001 - verification script reports runtime restrictions.
        print(
            json.dumps(
                {
                    "valid": False,
                    "error": str(error),
                    "note": (
                        "The axe-core dependency may be installed even if the current execution "
                        "environment blocks Chromium process launch."
                    ),
                },
                indent=2,
            )
        )
        return 1

    payload = {
        "valid": result.get("status") in {"pass", "partial", "fail"},
        "status": result.get("status"),
        "engine": result.get("engine"),
        "engine_version": result.get("engine_version"),
        "summary": result.get("summary"),
    }
    print(json.dumps(payload, indent=2))
    return 0 if payload["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
