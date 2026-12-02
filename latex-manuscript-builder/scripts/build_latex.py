#!/usr/bin/env python3
"""Compile a LaTeX project, parse diagnostics, render previews, and emit results."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from latex_core import find_main, load_json, parse_compile_log, sha256_file, validate_source, write_json


VERSION = "1.0.0"


def run_command(
    command: list[str], cwd: Path, timeout: int, extra_env: dict[str, str] | None = None
) -> tuple[int, str]:
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
            env={
                **os.environ,
                "SOURCE_DATE_EPOCH": "0",
                **(extra_env or {}),
            },
        )
        return completed.returncode, completed.stdout
    except FileNotFoundError:
        return 127, f"Executable not found: {command[0]}"
    except subprocess.TimeoutExpired as exc:
        return 124, f"Compilation timed out after {timeout}s.\n{exc.stdout or ''}"


def compile_project(
    project: Path,
    main_file: Path,
    engine: str,
    passes: int,
    timeout: int,
    build_dir: Path,
) -> tuple[str, int, list[dict[str, Any]], str]:
    build_dir.mkdir(parents=True, exist_ok=True)
    tectonic_cache = Path(
        os.environ.get("TECTONIC_CACHE_DIR", str(build_dir / ".tectonic-cache"))
    ).resolve()
    tectonic_cache.mkdir(parents=True, exist_ok=True)
    commands: list[list[str]] = []
    actual_engine = engine
    tectonic = shutil.which("tectonic")
    direct = shutil.which(engine)
    if engine == "tectonic":
        direct = None
    if direct:
        for index in range(max(1, passes)):
            commands.append(
                [
                    direct,
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "-no-shell-escape",
                    f"-output-directory={build_dir}",
                    str(main_file),
                ]
            )
            if index == 0:
                aux = build_dir / (main_file.stem + ".aux")
                if any(project.rglob("*.bib")):
                    bib_argument = str((build_dir / main_file.stem).relative_to(project))
                    commands.append(
                        [shutil.which("biber") or "biber", bib_argument]
                        if "biblatex" in main_file.read_text(encoding="utf-8-sig")
                        else [shutil.which("bibtex") or "bibtex", bib_argument]
                    )
    elif tectonic:
        actual_engine = "tectonic"
        commands.append(
            [
                tectonic,
                "--keep-logs",
                "--keep-intermediates",
                "--untrusted",
                "--color",
                "never",
                "--reruns",
                str(max(1, passes - 1)),
                "--outdir",
                str(build_dir),
                str(main_file),
            ]
        )
    else:
        return "unavailable", 127, [], "No LaTeX compiler is installed."
    transcript: list[str] = []
    final_code = 0
    run_log: list[dict[str, Any]] = []
    for command in commands:
        code, output = run_command(
            command,
            project,
            timeout,
            {
                "TECTONIC_CACHE_DIR": str(tectonic_cache),
                "XDG_CACHE_HOME": str(tectonic_cache),
            },
        )
        run_log.append(
            {
                "command": command,
                "exit_code": code,
                "output_tail": output[-4000:],
            }
        )
        transcript.append(
            f"$ {' '.join(command)}\nexit_code={code}\n{output}\n"
        )
        executable_name = Path(command[0]).name.lower()
        if executable_name in {"bibtex", "biber"} or executable_name.endswith(".exe") and executable_name.split(".")[0] in {"bibtex", "biber"}:
            # Bibliography tools often return nonzero when no citations are present.
            continue
        if code != 0:
            final_code = code
            break
    return actual_engine, final_code, run_log, "\n".join(transcript)


def copy_source(project: Path, output: Path) -> None:
    source_dir = output / "source"
    if source_dir.exists():
        shutil.rmtree(source_dir)
    shutil.copytree(
        project,
        source_dir,
        ignore=shutil.ignore_patterns("build", ".git", "__pycache__", "*.aux", "*.log", "*.pdf"),
    )


def render_previews(pdf_path: Path, output: Path, page_count: int) -> list[str]:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return []
    preview_dir = output / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    indexes = sorted(set([0, page_count - 1] + list(range(min(page_count, 3)))))
    document = pdfium.PdfDocument(str(pdf_path))
    paths: list[str] = []
    try:
        for index in indexes:
            if not 0 <= index < page_count:
                continue
            page = document[index]
            image = page.render(scale=1.5).to_pil()
            target = preview_dir / f"page-{index + 1:03d}.png"
            image.save(target, "PNG")
            paths.append(str(target))
    finally:
        document.close()
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("--main")
    parser.add_argument("--engine", choices=["auto", "pdflatex", "xelatex", "lualatex"], default="auto")
    parser.add_argument("--passes", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args()
    project = Path(args.project).resolve()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    main_file = find_main(project, args.main)
    if main_file is None:
        write_json(
            output / "result.json",
            {
                "schema": "latex-manuscript-builder/v1",
                "status": "failed",
                "errors": [{"code": "main_tex_missing"}],
            },
        )
        return 2
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    engine = args.engine
    if engine == "auto":
        work_path = output / "latex_work.json"
        engine = load_json(work_path).get("engine", "pdflatex") if work_path.is_file() else "pdflatex"
    build_dir = project / "build"
    actual_engine, exit_code, runs, transcript = compile_project(
        project,
        main_file,
        engine,
        max(1, min(args.passes, 5)),
        args.timeout,
        build_dir,
    )
    if exit_code != 0 and actual_engine != "tectonic" and shutil.which("tectonic"):
        fallback_engine, fallback_code, fallback_runs, fallback_transcript = compile_project(
            project,
            main_file,
            "tectonic",
            max(1, min(args.passes, 5)),
            args.timeout,
            build_dir,
        )
        actual_engine = fallback_engine
        exit_code = fallback_code
        runs.extend(
            [{"fallback_from": engine, **run} for run in fallback_runs]
        )
        transcript += "\n--- Tectonic fallback ---\n" + fallback_transcript
    log_path = build_dir / (main_file.stem + ".log")
    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
    diagnostics = parse_compile_log(log_text + "\n" + transcript, project)
    unresolved_messages = [
        item
        for item in diagnostics["warnings"]
        if re.search(
            r"(?:undefined references|Citation .* undefined|Reference .* undefined)",
            item.get("message", ""),
            re.I,
        )
    ]
    diagnostics["errors"].extend(
        [{"message": item["message"], "kind": "unresolved_cross_reference"} for item in unresolved_messages]
    )
    static_validation, static_errors, static_warnings = validate_source(project, main_file)
    pdf_path = build_dir / (main_file.stem + ".pdf")
    pdf_valid = False
    page_count = 0
    if pdf_path.is_file() and pdf_path.read_bytes()[:5] == b"%PDF-":
        pdf_valid = True
        try:
            from pypdf import PdfReader

            page_count = len(PdfReader(str(pdf_path)).pages)
        except Exception:
            pass
    all_errors = static_errors + diagnostics["errors"]
    if not pdf_valid:
        all_errors.append({"code": "pdf_not_produced"})
    status = (
        "success"
        if exit_code == 0
        and pdf_valid
        and not static_errors
        and not diagnostics["errors"]
        else "partial"
        if transcript
        else "failed"
    )
    if exit_code != 0:
        status = "failed"
    copy_source(project, output)
    if pdf_path.is_file():
        shutil.copy2(pdf_path, output / "manuscript.pdf")
    previews = render_previews(output / "manuscript.pdf", output, page_count) if pdf_path.is_file() and page_count else []
    if not previews:
        warnings = [{"code": "pdf_preview_unavailable"}]
    else:
        warnings = diagnostics["warnings"] + static_warnings
    (output / "compile.log").write_text(transcript + "\n\n--- TeX log ---\n" + log_text, encoding="utf-8")
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    contract_values = {}
    if isinstance(contract, dict):
        for field in contract:
            lower = field.lower()
            if "source" in lower or ".tex" in lower or "latex" in lower:
                contract_values[field] = "source/" + str(main_file.relative_to(project))
            elif "pdf" in lower or "document" in lower:
                contract_values[field] = "manuscript.pdf"
            elif "status" in lower:
                contract_values[field] = status
    result = {
        "schema": "latex-manuscript-builder/v1",
        "case_id": case.get("case_id") if isinstance(case, dict) else None,
        "status": status,
        "identity": {
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": contract_values,
        "compiler": {
            "requested_engine": engine,
            "actual_engine": actual_engine,
            "exit_code": exit_code,
            "runs": runs,
            "shell_escape": False,
        },
        "source": f"source/{main_file.relative_to(project)}",
        "pdf": "manuscript.pdf" if pdf_path.is_file() else None,
        "pdf_sha256": sha256_file(pdf_path) if pdf_path.is_file() else None,
        "page_count": page_count,
        "previews": [str(Path(path).relative_to(output)) for path in previews],
        "inventory": static_validation["inventory"],
        "verification": {
            "checks": {
                **static_validation["checks"],
                "compiler_exit": exit_code == 0,
                "pdf_valid": pdf_valid,
            },
            "errors": all_errors,
            "warnings": warnings,
        },
        "uncertainties": [],
        "changes": load_json(project / ".latex-edits.json")
        if (project / ".latex-edits.json").is_file()
        else [],
    }
    write_json(output / "result.json", result)
    write_json(output / "verification.json", result["verification"])
    write_json(output / "compile_report.json", result["compiler"])
    print(
        json.dumps(
            {
                "status": status,
                "case_id": result["case_id"],
                "engine": actual_engine,
                "exit_code": exit_code,
                "pdf": result["pdf"],
                "pages": page_count,
                "errors": len(all_errors),
                "warnings": len(warnings),
                "result": str(output / "result.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if status == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
