#!/usr/bin/env python3
"""Copy a LaTeX project to a work directory, inventory it, and preflight it."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
from pathlib import Path
from typing import Any

from latex_core import choose_engine, find_main, load_json, sha256_file, validate_source, write_json


VERSION = "1.0.0"


def copy_ignore(directory: str, names: list[str]) -> set[str]:
    ignored = {".git", "node_modules", "__pycache__", ".venv", "venv", "output", "work"}
    return {name for name in names if name in ignored or name.startswith(".")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="LaTeX root, .tex file, or case.json")
    parser.add_argument("--case")
    parser.add_argument("--task")
    parser.add_argument("--work", default="/app/work/latex-project")
    parser.add_argument("--output", default="/app/output")
    parser.add_argument("--main")
    args = parser.parse_args()
    input_path = Path(args.input).resolve()
    case_path = Path(args.case).resolve() if args.case else None
    if input_path.name.lower() == "case.json":
        case_path = case_path or input_path
    base = case_path.parent if case_path else (input_path if input_path.is_dir() else input_path.parent)
    case = load_json(case_path) if case_path and case_path.is_file() else {}
    task_path = Path(args.task).resolve() if args.task else base / "task.md"
    task_text = task_path.read_text(encoding="utf-8-sig") if task_path.is_file() else ""
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path(args.work).resolve()
    if work_dir.exists():
        safe_root = work_dir.parent.resolve()
        if not str(work_dir).startswith(str(safe_root) + str(Path("/"))):
            raise RuntimeError("Unsafe work directory")
        shutil.rmtree(work_dir)
    shutil.copytree(base, work_dir, ignore=copy_ignore)
    main_file = find_main(work_dir, args.main)
    if main_file is None:
        draft = {
            "schema": "latex-manuscript-builder/v1",
            "case_id": str(case.get("case_id") or case.get("id") or base.name)
            if isinstance(case, dict)
            else base.name,
            "status": "cannot_parse",
            "errors": [{"code": "main_tex_missing"}],
            "sources": [],
        }
        write_json(output_dir / "result.json", draft)
        return 2
    requested = "auto"
    for engine in ("xelatex", "lualatex", "pdflatex"):
        if engine in task_text.lower():
            requested = engine
            break
    engine = choose_engine(work_dir, requested)
    validation, errors, warnings = validate_source(work_dir, main_file)
    work = {
        "schema": "latex-build-work/v1",
        "case_id": str(case.get("case_id") or case.get("id") or base.name)
        if isinstance(case, dict)
        else base.name,
        "project_root": str(work_dir),
        "main_file": str(main_file.relative_to(work_dir)),
        "engine": engine,
        "passes": 3,
        "shell_escape": False,
        "inventory": validation["inventory"],
        "preflight": validation,
        "edits": [],
        "uncertainties": [],
    }
    sources = [
        {
            "path": str(path.relative_to(work_dir)),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in sorted(work_dir.rglob("*"))
        if path.is_file()
    ]
    write_json(output_dir / "latex_work.json", work)
    write_json(output_dir / "source_inventory.json", validation["inventory"])
    write_json(
        output_dir / "result.json",
        {
            "schema": "latex-manuscript-builder/v1",
            "case_id": work["case_id"],
            "status": "needs_latex_revision" if errors else "ready_to_compile",
            "identity": {
                "created_at": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
                "skill_version": VERSION,
            },
            "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
            "contract_values": {},
            "work_directory": str(work_dir),
            "main_file": work["main_file"],
            "engine": engine,
            "preflight": validation,
            "sources": sources,
            "uncertainties": [],
        },
    )
    print(
        json.dumps(
            {
                "status": "needs_latex_revision" if errors else "ready_to_compile",
                "case_id": work["case_id"],
                "work": str(work_dir),
                "main": work["main_file"],
                "engine": engine,
                "errors": len(errors),
                "warnings": len(warnings),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
