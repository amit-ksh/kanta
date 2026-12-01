"""Run an audit against DATABASE_URL without starting the API."""

import argparse
import json
import mimetypes
from pathlib import Path

from app.config import settings
from app.pipeline.entry import audit_documents
from app.schemas.audit import InputDoc


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit")
    audit.add_argument("case_dir", type=Path)
    audit.add_argument("--sender", default="")
    args = parser.parse_args()
    case = args.case_dir.resolve()
    if not (case / "input").is_dir():
        parser.error(f"missing input directory in {case}")
    docs = [
        InputDoc(path=str(file), mime=mimetypes.guess_type(file.name)[0])
        for file in sorted((case / "input").iterdir())
        if file.is_file() and not file.name.startswith(".")
        and (settings.offline or not file.name.endswith(".script.txt"))
    ]
    if not docs:
        parser.error(f"no input files in {case}")
    result = audit_documents(docs, args.sender)
    result.case_id = case.name
    print(json.dumps(result.model_dump(mode="json"), indent=2))


if __name__ == "__main__":
    main()
