#!/usr/bin/env python3
"""End-to-end synthetic test for atomic claims and nanopublication export."""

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
    document.setFont("Helvetica-Bold", 17)
    document.drawString(72, height - 70, "Atomic Claims for Porous Diffusion")
    document.setFont("Helvetica", 10)
    document.drawString(72, height - 92, "Ada Example and Lin Trial")
    document.setFont("Helvetica", 9)
    document.drawString(72, height - 112, "Journal of Synthetic Evidence, 2026")
    document.drawString(72, height - 128, "doi: 10.1234/nano.test")
    document.setFont("Helvetica", 11)
    document.drawString(72, height - 160, "Results")
    document.setFont("Helvetica", 9)
    y = height - 182
    lines = [
        "The diffusion coefficient increased to 2.5 × 10^-5 m2 s-1 at 298 K in this study.",
        "Sample B showed a higher diffusion coefficient of 3.1 × 10^-5 m2 s-1 at 303 K.",
        "Pore geometry was associated with increased diffusion [2].",
        "The result may not generalize to all synthetic samples.",
    ]
    for line in lines:
        document.drawString(72, y, line)
        y -= 16
    document.showPage()
    document.save()


def find_block(parse_result: dict, quote: str) -> dict:
    for document in parse_result["documents"]:
        for block in document["blocks"]:
            if quote in block.get("text", ""):
                return block
    raise AssertionError(f"Missing source quote: {quote}")


def main(argv: list[str] | None = None) -> int:
    parser_args = argparse.ArgumentParser(description=__doc__)
    parser_args.add_argument("--workdir")
    args = parser_args.parse_args(argv)
    context = (
        contextlib.nullcontext(args.workdir)
        if args.workdir
        else tempfile.TemporaryDirectory(prefix="nanopublication-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        pdf = root / "paper.pdf"
        case_path = root / "case.json"
        task_path = root / "task.md"
        output = root / "output"
        make_pdf(pdf)
        case_path.write_text(
            json.dumps(
                {
                    "case_id": "nanopub-synthetic-001",
                    "pdf": pdf.name,
                    "output_contract": {
                        "nanopublications": "array",
                        "publication": "source metadata",
                    },
                }
            ),
            encoding="utf-8",
        )
        task_path.write_text(
            "把论文中的关键结论拆成原子断言，为每条断言绑定最小证据并导出机器可读结果。",
            encoding="utf-8",
        )
        scripts = Path(__file__).resolve().parent
        built = subprocess.run(
            [
                sys.executable,
                str(scripts / "build_nanopubs.py"),
                str(case_path),
                "--case",
                str(case_path),
                "--task",
                str(task_path),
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
        print(built.stdout)
        if built.returncode != 0:
            return built.returncode

        parse_result = json.loads((output / "parse" / "result.json").read_text(encoding="utf-8"))
        quotes = [
            "The diffusion coefficient increased to 2.5 × 10^-5 m2 s-1 at 298 K in this study.",
            "Sample B showed a higher diffusion coefficient of 3.1 × 10^-5 m2 s-1 at 303 K.",
            "Pore geometry was associated with increased diffusion [2].",
            "The result may not generalize to all synthetic samples.",
        ]
        blocks = [find_block(parse_result, quote) for quote in quotes]
        claims = [
            {
                "claim_id": "np-test-1",
                "status": "supported",
                "assertion": {
                    "statement": "The diffusion coefficient increased to 2.5 × 10^-5 m2 s-1 at 298 K.",
                    "subject": {"label": "diffusion coefficient", "id": ""},
                    "predicate": {"label": "increased to", "relation": "increase", "id": ""},
                    "object": {"label": "2.5 × 10^-5 m2 s-1", "value": "2.5 × 10^-5", "unit": "m2 s-1", "id": ""},
                    "qualifiers": ["at 298 K", "in this study"],
                    "polarity": "positive",
                },
                "evidence": {
                    "block_id": blocks[0]["block_id"],
                    "page": blocks[0]["page"],
                    "bbox": blocks[0]["bbox"],
                    "quote": quotes[0],
                    "evidence_type": "direct",
                    "minimality_rationale": "The sentence contains the value and temperature.",
                    "status": "supported",
                },
                "confidence": {"level": "high", "basis": "Direct measured result in the source sentence."},
                "uncertainty": [],
            },
            {
                "claim_id": "np-test-2",
                "status": "supported",
                "assertion": {
                    "statement": "Sample B has a higher diffusion coefficient than Sample A.",
                    "subject": {"label": "Sample B", "id": ""},
                    "predicate": {"label": "is higher than", "relation": "comparison", "id": ""},
                    "object": {"label": "Sample A", "value": "", "unit": "", "id": ""},
                    "qualifiers": ["303 K", "baseline inferred from the paired result"],
                    "polarity": "positive",
                },
                "evidence": {
                    "block_id": blocks[1]["block_id"],
                    "page": blocks[1]["page"],
                    "bbox": blocks[1]["bbox"],
                    "quote": quotes[1],
                    "evidence_type": "direct",
                    "minimality_rationale": "The fragment reports the higher value and temperature.",
                    "status": "supported",
                },
                "confidence": {"level": "moderate", "basis": "Direct comparison with the reported numeric value."},
                "uncertainty": ["Sample A baseline is inferred from the preceding sentence."],
            },
            {
                "claim_id": "np-test-3",
                "status": "supported",
                "assertion": {
                    "statement": "Pore geometry is associated with increased diffusion.",
                    "subject": {"label": "pore geometry", "id": ""},
                    "predicate": {"label": "is associated with", "relation": "association", "id": ""},
                    "object": {"label": "increased diffusion", "value": "", "unit": "", "id": ""},
                    "qualifiers": [],
                    "polarity": "positive",
                },
                "evidence": {
                    "block_id": blocks[2]["block_id"],
                    "page": blocks[2]["page"],
                    "bbox": blocks[2]["bbox"],
                    "quote": quotes[2],
                    "evidence_type": "direct",
                    "minimality_rationale": "The sentence explicitly states association.",
                    "status": "supported",
                },
                "confidence": {"level": "moderate", "basis": "Direct association statement supported by citation [2]."},
                "uncertainty": [],
            },
            {
                "claim_id": "np-test-4",
                "status": "supported",
                "assertion": {
                    "statement": "The result may not generalize to all synthetic samples.",
                    "subject": {"label": "synthetic study result", "id": ""},
                    "predicate": {"label": "has limitation", "relation": "has_limitation", "id": ""},
                    "object": {"label": "all synthetic samples", "value": "", "unit": "", "id": ""},
                    "qualifiers": ["may"],
                    "polarity": "negative",
                },
                "evidence": {
                    "block_id": blocks[3]["block_id"],
                    "page": blocks[3]["page"],
                    "bbox": blocks[3]["bbox"],
                    "quote": quotes[3],
                    "evidence_type": "direct",
                    "minimality_rationale": "The sentence explicitly states the limitation.",
                    "status": "supported",
                },
                "confidence": {"level": "high", "basis": "Direct limitation statement with hedged modal."},
                "uncertainty": [],
            },
        ]
        patch_path = root / "claim-patch.json"
        patch_path.write_text(json.dumps({"claims": claims}, ensure_ascii=False, indent=2), encoding="utf-8")
        applied = subprocess.run(
            [
                sys.executable,
                str(scripts / "apply_claims.py"),
                "--work",
                str(output / "claim_work.json"),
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
                str(scripts / "finalize_nanopubs.py"),
                "--work",
                str(output / "claim_work.json"),
                "--parse",
                str(output / "parse" / "result.json"),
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
        work = json.loads((output / "claim_work.json").read_text(encoding="utf-8"))
        bad_work = copy.deepcopy(work)
        supported = next(
            claim for claim in bad_work["claims"] if claim.get("status") == "supported"
        )
        supported["assertion"]["statement"] += " The sample count was 99."
        bad_work_path = root / "bad-claim-work.json"
        bad_work_path.write_text(json.dumps(bad_work, ensure_ascii=False, indent=2), encoding="utf-8")
        bad_output = root / "bad-output"
        bad_finalized = subprocess.run(
            [
                sys.executable,
                str(scripts / "finalize_nanopubs.py"),
                "--work",
                str(bad_work_path),
                "--parse",
                str(output / "parse" / "result.json"),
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
            "claim_count": len(result["nanopublications"]) == 4,
            "metadata_complete": result["verification"]["checks"]["publication_metadata"],
            "assertions_complete": result["verification"]["checks"]["assertion_complete"],
            "evidence_resolves": result["verification"]["checks"]["evidence_resolves"],
            "quotes_exact": result["verification"]["checks"]["quotes_exact"],
            "numbers_supported": result["verification"]["checks"]["numbers_supported"],
            "qualifiers_preserved": result["verification"]["checks"]["qualifiers_preserved"],
            "relations_valid": result["verification"]["checks"]["relation_direction"],
            "subjects_resolved": result["verification"]["checks"]["subject_resolved"],
            "jsonld_written": (output / "nanopublications.jsonld").is_file(),
            "turtle_written": (output / "nanopublications.ttl").is_file(),
            "contract_preserved": result["output_contract"]
            == json.loads(case_path.read_text(encoding="utf-8"))["output_contract"],
            "unsupported_number_detected": bad_finalized.returncode == 1
            and not bad_result["verification"]["checks"]["numbers_supported"],
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
