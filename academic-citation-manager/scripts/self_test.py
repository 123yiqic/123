#!/usr/bin/env python3
"""End-to-end test for citation parsing, deduplication, renumbering, and output."""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser_args = argparse.ArgumentParser(description=__doc__)
    parser_args.add_argument("--workdir")
    args = parser_args.parse_args(argv)
    context = (
        contextlib.nullcontext(args.workdir)
        if args.workdir
        else tempfile.TemporaryDirectory(prefix="citation-manager-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        manuscript = root / "manuscript.md"
        bib = root / "references.bib"
        case_path = root / "case.json"
        task_path = root / "task.md"
        output = root / "output"
        manuscript.write_text(
            "# Results\n\n"
            "Pore geometry may affect transport [1,2].\n\n"
            "A second result provides additional background without an existing citation.\n\n"
            "The measured coefficient was higher under the stated conditions [3].\n",
            encoding="utf-8",
        )
        bib.write_text(
            """@article{a1,
  author = {Ada Example and Lin Trial},
  title = {Pore Geometry and Transport},
  journal = {Journal of Examples},
  year = {2026},
  volume = {12},
  number = {3},
  pages = {10--20},
  doi = {10.1234/paper.a}
}
@misc{a2,
  author = {Ada Example and Lin Trial},
  title = {Pore Geometry and Transport},
  year = {2026},
  doi = {10.48550/arXiv.2601.00001}
}
@article{b1,
  author = {Lin Trial},
  title = {Diffusion in Narrow Pores},
  journal = {Example Letters},
  year = {2025},
  volume = {4},
  pages = {100--110},
  doi = {10.1234/paper.b}
}
""",
            encoding="utf-8",
        )
        case_path.write_text(
            json.dumps(
                {
                    "case_id": "citation-synthetic-001",
                    "manuscript": manuscript.name,
                    "references": bib.name,
                    "output_contract": {
                        "manuscript": "complete synchronized manuscript",
                        "bibliography": "formatted references",
                        "changes": "citation change log",
                    },
                }
            ),
            encoding="utf-8",
        )
        task_path.write_text(
            "Convert citations to IEEE numeric style, deduplicate the library, update numbering and bibliography, preserve source records.",
            encoding="utf-8",
        )
        scripts = Path(__file__).resolve().parent
        prepared = subprocess.run(
            [
                sys.executable,
                str(scripts / "prepare_citations.py"),
                str(case_path),
                "--case",
                str(case_path),
                "--task",
                str(task_path),
                "--manuscript",
                str(manuscript),
                "--references",
                str(bib),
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
        verified = subprocess.run(
            [
                sys.executable,
                str(scripts / "verify_references.py"),
                "--work",
                str(output / "citation_work.json"),
                "--output",
                str(output / "reference_verification.json"),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(verified.stdout)
        if verified.returncode != 0:
            return verified.returncode
        work = json.loads((output / "citation_work.json").read_text(encoding="utf-8"))
        references = work["references"]
        reference_a = references[0]["reference_id"]
        reference_b = references[1]["reference_id"]
        units_patch = []
        inserted = False
        for unit in work["units"]:
            annotated = unit["text_template"]
            groups = unit["citation_groups"]
            status = "verified" if groups else "no_citation"
            if not groups and not inserted and unit.get("kind") != "heading":
                annotated = annotated + " [[CITE:cnew]]"
                groups["cnew"] = {
                    "original_marker": "",
                    "reference_ids": [reference_b],
                    "status": "inserted",
                    "rationale": "The sentence needs the supplied background reference.",
                }
                status = "verified"
                inserted = True
            units_patch.append(
                {
                    "unit_id": unit["unit_id"],
                    "annotated_text": annotated,
                    "citation_groups": groups,
                    "status": status,
                    "claim_note": "Citation reviewed against the supplied library.",
                }
            )
        patch = {"units": units_patch}
        patch_path = root / "citation-patch.json"
        patch_path.write_text(json.dumps(patch, ensure_ascii=False, indent=2), encoding="utf-8")
        applied = subprocess.run(
            [
                sys.executable,
                str(scripts / "apply_citations.py"),
                "--work",
                str(output / "citation_work.json"),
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
        finalized = subprocess.run(
            [
                sys.executable,
                str(scripts / "finalize_citations.py"),
                "--work",
                str(output / "citation_work.json"),
                "--case",
                str(case_path),
                "--output",
                str(output),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(finalized.stdout)
        if finalized.returncode != 0:
            return finalized.returncode
        result = json.loads((output / "result.json").read_text(encoding="utf-8"))
        work_final = json.loads((output / "citation_work.json").read_text(encoding="utf-8"))
        bad_work = copy.deepcopy(work_final)
        for unit in bad_work["units"]:
            for group in unit["citation_groups"].values():
                group["reference_ids"] = ["missing-ref"]
                break
            else:
                continue
            break
        bad_work_path = root / "bad-citation-work.json"
        bad_work_path.write_text(json.dumps(bad_work, ensure_ascii=False, indent=2), encoding="utf-8")
        bad_output = root / "bad-output"
        bad_finalized = subprocess.run(
            [
                sys.executable,
                str(scripts / "finalize_citations.py"),
                "--work",
                str(bad_work_path),
                "--case",
                str(case_path),
                "--output",
                str(bad_output),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        bad_result = json.loads((bad_output / "result.json").read_text(encoding="utf-8"))
        checks = {
            "deduplicated": len(references) == 2,
            "merge_recorded": bool(result["merge_decisions"]),
            "citations_resolve": result["verification"]["checks"]["citation_targets"],
            "manuscript_sync": result["verification"]["checks"]["manuscript_sync"],
            "numbering": result["verification"]["checks"]["numbering"],
            "bibliography": result["verification"]["checks"]["bibliography"],
            "source_snapshot": result["verification"]["checks"]["source_snapshot"],
            "manuscript_file": (output / "manuscript.md").is_file(),
            "bibtex_file": (output / "references.bib").is_file(),
            "ris_file": (output / "references.ris").is_file(),
            "citations_inserted": any(
                change["change_type"] == "insert" for change in result["citation_changes"]
            ),
            "contract_preserved": result["output_contract"]
            == json.loads(case_path.read_text(encoding="utf-8"))["output_contract"],
            "missing_target_detected": bad_finalized.returncode == 1
            and not bad_result["verification"]["checks"]["citation_targets"],
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
