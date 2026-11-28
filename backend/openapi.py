"""Export management OpenAPI without starting lifespan, storage or HTTP clients."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from fastapi import FastAPI

from backend.api import build_management_router


def export_schema() -> str:
    application = FastAPI(title="Ferry management API", version="0.1.0")
    application.include_router(build_management_router())
    return json.dumps(application.openapi(), ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export Ferry management OpenAPI without I/O services"
    )
    parser.add_argument("--output", type=Path, help="UTF-8 output file; stdout when omitted")
    options = parser.parse_args(argv)
    schema = export_schema()
    if options.output is None:
        # Use UTF-8 even when stdout is redirected from a Windows console.
        sys.stdout.buffer.write(schema.encode("utf-8"))
    else:
        options.output.write_text(schema, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
