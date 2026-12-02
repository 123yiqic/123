#!/usr/bin/env python3
"""End-to-end test for auditable academic polishing."""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from finalize_polish import export_docx


def main(argv: list[str] | None = None) -> int:
    parser_args = argparse.ArgumentParser(description=__doc__)
    parser_args.add_argument("--workdir")
    args = parser_args.parse_args(argv)
    context = (
        contextlib.nullcontext(args.workdir)
        if args.workdir
        else tempfile.TemporaryDirectory(prefix="academic-polish-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        draft = root / "draft.txt"
        case_path = root / "case.json"
        task_path = root / "task.md"
        output = root / "output"
        draft.write_text(
            "We investigates how pore geometry effects diffusion; the result may be due to the fact that narrow pores limit transport [1].\n\n"
            "Method M was used on sample A and got an accuracy of 0.81.\n\n"
            "Table 1 shows that the diffusion coefficient reached 2.5 × 10^-5 m2 s-1 at 298 K.\n",
            encoding="utf-8",
        )
        case_path.write_text(
            json.dumps(
                {
                    "case_id": "polish-synthetic-001",
                    "manuscript": draft.name,
                    "output_contract": {
                        "polished_text": "complete revised manuscript",
                        "changes": "sentence-level change log",
                        "glossary": "terminology table",
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        task_path.write_text(
            "Polish the manuscript in concise academic English. Preserve claims, hedging, numbers, units, citations, and terminology.",
            encoding="utf-8",
        )
        scripts = Path(__file__).resolve().parent
        prepared = subprocess.run(
            [
                sys.executable,
                str(scripts / "prepare_polish.py"),
                str(case_path),
                "--case",
                str(case_path),
                "--task",
                str(task_path),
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
        work = json.loads((output / "polish_work.json").read_text(encoding="utf-8"))
        glossary_patch = []
        for term in work["glossary"]:
            if term.get("required"):
                glossary_patch.append(
                    {
                        "source_term": term["source_term"],
                        "target_term": term["source_term"],
                        "status": "chosen",
                        "note": "Required term retained in synthetic test.",
                    }
                )
        replacements = {
            "We investigates how pore geometry effects diffusion; the result may be due to the fact that narrow pores limit transport [1].":
                "We investigated how pore geometry affects diffusion because narrow pores may limit transport [1].",
            "Method M was used on sample A and got an accuracy of 0.81.":
                "Method M was applied to Sample A and achieved an accuracy of 0.81.",
            "Table 1 shows that the diffusion coefficient reached 2.5 × 10^-5 m2 s-1 at 298 K.":
                "Table 1 shows that the diffusion coefficient reached 2.5 × 10^-5 m2 s-1 at 298 K.",
        }
        unit_patch = []
        for entry in work["units"]:
            source = entry["source_text"]
            target = replacements.get(source)
            if target is None:
                continue
            changed = target != source
            change = []
            if changed:
                change = [
                    {
                        "before": source,
                        "after": target,
                        "type": "grammar" if "investigates" in source else "clarity",
                        "reason": "Correct grammar and remove redundant phrasing while preserving the hedged claim.",
                    }
                ]
            unit_patch.append(
                {
                    "unit_id": entry["unit_id"],
                    "polished_text": target,
                    "status": "changed" if changed else "unchanged",
                    "changes": change,
                    "glossary_terms": [term["source_term"] for term in glossary_patch],
                    "relation_checks": {
                        key: f"Preserved {key} relation." for key in entry.get("relation_checks", {})
                    },
                    "rationale": "Minimal academic-language revision.",
                    "uncertainty": [],
                }
            )
        patch = {"style_guide": work["style_guide"], "glossary": glossary_patch, "units": unit_patch}
        patch_path = root / "polish-patch.json"
        patch_path.write_text(json.dumps(patch, ensure_ascii=False, indent=2), encoding="utf-8")
        applied = subprocess.run(
            [
                sys.executable,
                str(scripts / "apply_polish.py"),
                "--work",
                str(output / "polish_work.json"),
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
                str(scripts / "finalize_polish.py"),
                "--work",
                str(output / "polish_work.json"),
                "--units",
                str(output / "polish_units.json"),
                "--sources",
                str(output / "sources.json"),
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
        finished_work = json.loads((output / "polish_work.json").read_text(encoding="utf-8"))
        bad_work = copy.deepcopy(finished_work)
        first_changed = next(
            item for item in bad_work["units"] if item["status"] == "changed"
        )
        first_changed["polished_text"] = first_changed["polished_text"].replace("[1]", "")
        bad_work_path = root / "bad-polish-work.json"
        bad_work_path.write_text(json.dumps(bad_work, ensure_ascii=False, indent=2), encoding="utf-8")
        bad_output = root / "bad-output"
        bad_finalized = subprocess.run(
            [
                sys.executable,
                str(scripts / "finalize_polish.py"),
                "--work",
                str(bad_work_path),
                "--units",
                str(output / "polish_units.json"),
                "--sources",
                str(output / "sources.json"),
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
        from docx import Document

        source_docx = root / "source.docx"
        source_document = Document()
        source_document.add_heading("Results", level=1)
        source_document.add_paragraph("The original sentence may be unclear.")
        source_document.save(source_docx)
        target_docx = root / "polished.docx"
        docx_export = export_docx(
            source_docx,
            [
                {
                    "paragraph_index": 2,
                    "sentence_index": 1,
                    "polished_text": "The revised sentence is clear.",
                }
            ],
            target_docx,
        )
        exported_document = Document(target_docx)
        checks = {
            "coverage": result["verification"]["checks"]["coverage"],
            "source_integrity": result["verification"]["checks"]["source_integrity"],
            "protected_tokens": result["verification"]["checks"]["protected_tokens"],
            "relations": result["verification"]["checks"]["relations"],
            "glossary": result["verification"]["checks"]["glossary_consistent"],
            "change_log": result["verification"]["checks"]["change_log"],
            "no_placeholders": result["verification"]["checks"]["no_placeholders"],
            "complete_text": bool(result["polished_text"].strip()),
            "change_file": (output / "change_log.md").is_file(),
            "contract_preserved": result["output_contract"]
            == json.loads(case_path.read_text(encoding="utf-8"))["output_contract"],
            "citation_removal_detected": bad_finalized.returncode == 1
            and not bad_result["verification"]["checks"]["protected_tokens"],
            "editable_docx": docx_export.get("status") == "success"
            and "revised sentence is clear"
            in "\n".join(paragraph.text for paragraph in exported_document.paragraphs).lower(),
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
