#!/usr/bin/env python3
"""End-to-end synthetic test for translation preparation and validation."""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def make_pdf(path: Path) -> None:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    document = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter

    def footer(page: int) -> None:
        document.setFont("Helvetica", 8)
        document.drawString(72, 30, "Synthetic Journal")
        document.drawRightString(width - 72, 30, str(page))

    document.setFont("Helvetica-Bold", 17)
    document.drawString(72, height - 70, "Diffusion Measurements in Porous Media")
    document.setFont("Helvetica", 10)
    document.drawString(72, height - 92, "Ada Example and Lin Trial")
    document.setFont("Helvetica", 9)
    document.drawString(
        72,
        height - 118,
        "Abstract. The diffusion coefficient may increase at high temperature [1].",
    )
    footer(1)
    document.showPage()

    document.setFont("Helvetica-Bold", 12)
    document.drawString(72, height - 72, "2. Results")
    document.setFont("Helvetica", 9)
    left = [
        "LEFT COLUMN FIRST. The diffusion coefficient was not",
        "constant: it reached 2.5 × 10^-5 m2 s-1 at 298 K [2].",
        "This value is therefore reported only for Sample A.",
    ]
    right = [
        "RIGHT COLUMN SECOND. Sample B may show a higher",
        "diffusion coefficient of 3.1 × 10^-5 m2 s-1 at 303 K.",
        "This comparison is limited to the present study.",
    ]
    y = height - 105
    for line in left:
        document.drawString(72, y, line)
        y -= 14
    y = height - 105
    for line in right:
        document.drawString(330, y, line)
        y -= 14
    document.setFont("Courier", 10)
    document.drawString(72, 180, "D = D0 exp(-Ea / (R T))    (1)")
    document.setFont("Helvetica", 9)
    document.drawString(72, 145, "Table 1. Diffusion coefficients.")
    rows = [
        ["Sample", "T (K)", "D (m2 s-1)"],
        ["A", "298", "2.5 × 10^-5"],
        ["B", "303", "3.1 × 10^-5"],
    ]
    for row_index, row in enumerate(rows):
        for x, value in zip([72, 240, 330], row):
            document.drawString(x, 125 - 18 * row_index, value)
    document.line(70, 133, 450, 133)
    document.line(70, 75, 450, 75)
    footer(2)
    document.showPage()
    document.save()


def pseudo_translation(source: str, relations: dict, required_terms: list[str]) -> str:
    target = "中文译文：" + source
    for term in required_terms:
        count = source.lower().count(term.lower())
        if count:
            target += "；术语：" + ("；".join([f"{term}译"] * count))
    markers = {
        "negation": "不",
        "hedging": "可能",
        "causality": "因此",
        "limitation": "仅",
        "comparison": "相比",
    }
    for category in relations:
        target += markers[category]
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", help="Keep the generated test workspace")
    args = parser.parse_args(argv)
    context = (
        contextlib.nullcontext(args.workdir)
        if args.workdir
        else tempfile.TemporaryDirectory(prefix="translation-skill-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        pdf = root / "paper.pdf"
        case = root / "case.json"
        task = root / "task.md"
        output = root / "output"
        make_pdf(pdf)
        case.write_text(
            json.dumps(
                {
                    "case_id": "translation-synthetic-001",
                    "pdf": pdf.name,
                    "output_contract": {
                        "translation": "bilingual paragraph array",
                        "glossary": "terminology array",
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        task.write_text(
            "请将全文翻译为中文，保留术语、数字、单位、公式和引用，并给出逐段依据。",
            encoding="utf-8",
        )
        script_dir = Path(__file__).resolve().parent
        prepared = subprocess.run(
            [
                sys.executable,
                str(script_dir / "prepare_translation.py"),
                str(case),
                "--case",
                str(case),
                "--task",
                str(task),
                "--output",
                str(output),
                "--ocr",
                "never",
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(prepared.stdout)
        if prepared.returncode != 0:
            return prepared.returncode
        work_path = output / "translation_work.json"
        work = json.loads(work_path.read_text(encoding="utf-8"))
        required_terms = [
            item["source_term"] for item in work["glossary"] if item.get("required")
        ]
        patch = {"glossary": [], "units": []}
        for term in work["glossary"]:
            if term.get("required"):
                patch["glossary"].append(
                    {
                        "source_term": term["source_term"],
                        "target_term": f"{term['source_term']}译",
                        "translation_status": "chosen",
                        "note": "Synthetic test term.",
                    }
                )

        source_units = {
            item["unit_id"]: item
            for item in json.loads((output / "translation_units.json").read_text(encoding="utf-8"))
        }
        for entry in work["units"]:
            source = source_units[entry["unit_id"]]
            if source["kind"] == "formula":
                patch["units"].append(
                    {
                        "unit_id": entry["unit_id"],
                        "translated_text": source["source_text"],
                        "status": "not_applicable",
                    }
                )
                continue
            translated_rows = []
            if source["kind"] == "table":
                translated_rows = [row[:] for row in source["table_rows"]]
            relation_checks = {}
            for category in source.get("relations", {}):
                relation_checks[category] = f"Preserved {category} in the test translation."
            patch["units"].append(
                {
                    "unit_id": entry["unit_id"],
                    "translated_text": pseudo_translation(
                        source["source_text"],
                        source.get("relations", {}),
                        required_terms,
                    ),
                    "translated_rows": translated_rows,
                    "status": "translated",
                    "relation_checks": relation_checks,
                    "translation_rationale": "Synthetic parity test.",
                }
            )
        patch_path = root / "translation-patch.json"
        patch_path.write_text(
            json.dumps(patch, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        applied = subprocess.run(
            [
                sys.executable,
                str(script_dir / "apply_translation.py"),
                "--work",
                str(work_path),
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
        work = json.loads(work_path.read_text(encoding="utf-8"))

        finalized = subprocess.run(
            [
                sys.executable,
                str(script_dir / "finalize_translation.py"),
                "--work",
                str(work_path),
                "--units",
                str(output / "translation_units.json"),
                "--manifest",
                str(output / "translation_manifest.json"),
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
        print(finalized.stdout)
        if finalized.returncode != 0:
            return finalized.returncode
        result = json.loads((output / "result.json").read_text(encoding="utf-8"))
        bad_work = copy.deepcopy(work)
        for entry in bad_work["units"]:
            if "2.5 × 10^-5 m2 s-1" in entry.get("translated_text", ""):
                entry["translated_text"] = entry["translated_text"].replace(
                    "2.5 × 10^-5 m2 s-1", "约 2.5 乘十的负五次方平方米每秒"
                )
                break
        bad_work_path = root / "bad-work.json"
        bad_work_path.write_text(
            json.dumps(bad_work, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        bad_output = root / "bad-output"
        bad_validation = subprocess.run(
            [
                sys.executable,
                str(script_dir / "finalize_translation.py"),
                "--work",
                str(bad_work_path),
                "--units",
                str(output / "translation_units.json"),
                "--manifest",
                str(output / "translation_manifest.json"),
                "--case",
                str(case),
                "--output",
                str(bad_output),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        bad_result = json.loads((bad_output / "result.json").read_text(encoding="utf-8"))
        unit_text = "\n".join(item["source_text"] for item in source_units.values())
        texts = "\n".join(
            item["source_text"] + " " + item["translated_text"]
            for item in result["translation"]
        )
        checks = {
            "all_units_completed": result["summary"]["completed_units"]
            == result["summary"]["translation_units"],
            "glossary_complete": result["verification"]["checks"]["glossary_complete"],
            "glossary_consistent": result["verification"]["checks"]["glossary_consistency"],
            "protected_tokens_preserved": result["verification"]["checks"]["protected_tokens"],
            "relations_preserved": result["verification"]["checks"]["relations"],
            "coverage_complete": result["verification"]["checks"]["coverage"],
            "contract_preserved": result["output_contract"]
            == json.loads(case.read_text(encoding="utf-8"))["output_contract"],
            "two_column_source_present": "LEFT COLUMN FIRST" in unit_text
            and "RIGHT COLUMN SECOND" in texts,
            "number_unit_present": "2.5 × 10^-5 m2 s-1" in texts,
            "citation_present": "[2]" in texts,
            "formula_present": "D = D0 exp(-Ea / (R T))" in texts,
            "bilingual_file": (output / "bilingual.md").is_file(),
            "corruption_detected": bad_validation.returncode == 1
            and not bad_result["verification"]["checks"]["protected_tokens"],
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
