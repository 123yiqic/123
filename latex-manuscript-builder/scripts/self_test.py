#!/usr/bin/env python3
"""Compile a small LaTeX project and verify PDF, preview, and diagnostics."""

from __future__ import annotations

import argparse
import contextlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from latex_core import find_main, validate_source


def main(argv: list[str] | None = None) -> int:
    parser_args = argparse.ArgumentParser(description=__doc__)
    parser_args.add_argument("--workdir")
    args = parser_args.parse_args(argv)
    context = (
        contextlib.nullcontext(args.workdir)
        if args.workdir
        else tempfile.TemporaryDirectory(prefix="latex-builder-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        project = root / "project"
        project.mkdir()
        main_file = project / "main.tex"
        refs = project / "refs.bib"
        output = root / "output"
        case = root / "case.json"
        task = root / "task.md"
        work = root / "latex-work"
        main_file.write_text(
            r"""\documentclass{article}
\usepackage{amsmath}
\usepackage{booktabs}
\begin{document}
\title{Compilation Test}
\author{Ada Example}
\maketitle
\section{Method}\label{sec:method}
The energy relation is shown in Eq.~\eqref{eq:energy} and follows prior work~\cite{refA}.
\begin{equation}
E = mc^2
\label{eq:energy}
\end{equation}
\begin{table}[h]
\centering
\caption{Measured values.}
\begin{tabular}{lr}
\toprule
Item & Value\\
\midrule
A & 2.5\\
\bottomrule
\end{tabular}
\end{table}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
""",
            encoding="utf-8",
        )
        refs.write_text(
            """@article{refA,
  author = {Ada Example},
  title = {A Verified Reference},
  journal = {Journal of Tests},
  year = {2026}
}
""",
            encoding="utf-8",
        )
        case.write_text(
            json.dumps(
                {
                    "case_id": "latex-synthetic-001",
                    "output_contract": {"tex_source": "editable LaTeX", "pdf": "compiled PDF"},
                }
            ),
            encoding="utf-8",
        )
        task.write_text(
            "Compile the project with the specified template and deliver editable source plus PDF.",
            encoding="utf-8",
        )
        scripts = Path(__file__).resolve().parent
        prepared = subprocess.run(
            [
                sys.executable,
                str(scripts / "prepare_latex.py"),
                str(case),
                "--case",
                str(case),
                "--task",
                str(task),
                "--work",
                str(work),
                "--output",
                str(output),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(prepared.stdout)
        if prepared.returncode != 0:
            return prepared.returncode
        work_meta = json.loads((output / "latex_work.json").read_text(encoding="utf-8"))
        main_relative = work_meta["main_file"]
        patch = {
            "edits": [
                {
                    "file": main_relative,
                    "find": "The energy relation is shown",
                    "replace": "The energy relation is summarized",
                    "category": "clarity",
                    "reason": "Synthetic source edit test.",
                }
            ]
        }
        patch_path = root / "patch.json"
        patch_path.write_text(json.dumps(patch, indent=2), encoding="utf-8")
        applied = subprocess.run(
            [
                sys.executable,
                str(scripts / "apply_latex.py"),
                "--project",
                str(work),
                "--patch",
                str(patch_path),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(applied.stdout)
        if applied.returncode != 0:
            return applied.returncode
        built = subprocess.run(
            [
                sys.executable,
                str(scripts / "build_latex.py"),
                str(work),
                "--main",
                main_relative,
                "--engine",
                "auto",
                "--passes",
                "3",
                "--timeout",
                "300",
                "--case",
                str(case),
                "--output",
                str(output),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(built.stdout)
        if built.returncode != 0:
            return built.returncode
        result = json.loads((output / "result.json").read_text(encoding="utf-8"))
        bad_project = root / "bad-project"
        import shutil

        shutil.copytree(project, bad_project)
        bad_main = bad_project / "main.tex"
        bad_main.write_text(
            bad_main.read_text(encoding="utf-8").replace(
                "\\end{document}", "See missing Section~\\ref{missing-label}.\\n\\end{document}"
            ),
            encoding="utf-8",
        )
        validation, bad_errors, _ = validate_source(
            bad_project, find_main(bad_project, "main.tex")
        )
        checks = {
            "compiled": result["compiler"]["exit_code"] == 0,
            "pdf_valid": result["verification"]["checks"]["pdf_valid"],
            "page_count": result["page_count"] >= 1,
            "preview": bool(result["previews"]),
            "source_delivered": (output / result["source"]).is_file(),
            "static_checks": not result["verification"]["errors"],
            "missing_reference_detected": bool(bad_errors)
            and not validation["checks"]["references"],
            "contract_preserved": result["output_contract"]
            == json.loads(case.read_text(encoding="utf-8"))["output_contract"],
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
