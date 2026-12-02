#!/usr/bin/env python3
"""End-to-end synthetic test for section-aligned evidence-linked notes."""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def draw_paragraph(canvas: object, x: float, y: float, lines: list[str]) -> float:
    for line in lines:
        canvas.drawString(x, y, line)
        y -= 14
    return y


def make_pdf(path: Path) -> None:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    document = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter

    def footer(page: int) -> None:
        document.setFont("Helvetica", 8)
        document.drawString(72, 28, "Synthetic Notes Journal")
        document.drawRightString(width - 72, 28, str(page))

    document.setFont("Helvetica-Bold", 18)
    document.drawString(72, height - 70, "A Synthetic Study of Porous Diffusion")
    document.setFont("Helvetica", 10)
    document.drawString(72, height - 92, "Ada Example and Lin Trial")
    document.setFont("Helvetica-Bold", 12)
    document.drawString(72, height - 125, "Abstract")
    document.setFont("Helvetica", 9)
    draw_paragraph(
        document,
        72,
        height - 145,
        [
            "This study investigates diffusion in porous media.",
            "The measured diffusion coefficient was 2.5 × 10^-5 m2 s-1 at 298 K.",
        ],
    )
    footer(1)
    document.showPage()

    y = height - 70
    document.setFont("Helvetica-Bold", 12)
    document.drawString(72, y, "1. Introduction")
    document.setFont("Helvetica", 9)
    y = draw_paragraph(
        document,
        72,
        y - 20,
        [
            "We investigate whether pore geometry controls ion transport.",
            "Prior work did not resolve transport in narrow pores [1].",
        ],
    )
    y -= 8
    document.setFont("Helvetica-Bold", 12)
    document.drawString(72, y, "2. Methods")
    document.setFont("Helvetica", 9)
    y = draw_paragraph(
        document,
        72,
        y - 20,
        [
            "We used a finite-volume model with 128 grid cells.",
            "The dataset contained 40 synthetic pore samples.",
        ],
    )
    y -= 8
    document.setFont("Helvetica-Bold", 12)
    document.drawString(72, y, "3. Results")
    document.setFont("Helvetica", 9)
    y = draw_paragraph(
        document,
        72,
        y - 20,
        [
            "We found that the diffusion coefficient reached 2.5 × 10^-5 m2 s-1.",
            "Sample B was higher at 3.1 × 10^-5 m2 s-1 under 303 K.",
        ],
    )
    footer(2)
    document.showPage()

    y = height - 70
    document.setFont("Helvetica-Bold", 12)
    document.drawString(72, y, "4. Discussion")
    document.setFont("Helvetica", 9)
    y = draw_paragraph(
        document,
        72,
        y - 20,
        [
            "A limitation is that the analysis used only synthetic samples.",
            "The result may not generalize to all porous materials.",
        ],
    )
    y -= 8
    document.setFont("Helvetica-Bold", 12)
    document.drawString(72, y, "5. Conclusions")
    document.setFont("Helvetica", 9)
    y = draw_paragraph(
        document,
        72,
        y - 20,
        [
            "In conclusion, pore geometry was associated with increased diffusion.",
            "Further work should test experimental samples.",
        ],
    )
    footer(3)
    document.showPage()
    document.save()


def find_block(parse_result: dict, phrase: str) -> dict:
    for document in parse_result["documents"]:
        for block in document["blocks"]:
            if phrase in block.get("text", ""):
                return block
    raise AssertionError(f"Synthetic source phrase not found: {phrase}")


def card(value: object, block: dict, quote: str) -> dict:
    return {
        "value": value,
        "status": "supported",
        "evidence": [{"block_id": block["block_id"], "quote": quote}],
        "boundary": [],
        "uncertainty": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser_args = argparse.ArgumentParser(description=__doc__)
    parser_args.add_argument("--workdir")
    args = parser_args.parse_args(argv)
    context = (
        contextlib.nullcontext(args.workdir)
        if args.workdir
        else tempfile.TemporaryDirectory(prefix="structured-notes-test-")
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
                    "case_id": "notes-synthetic-001",
                    "pdf": pdf.name,
                    "output_contract": {
                        "paper_card": "structured object",
                        "section_notes": "array in source order",
                        "knowledge_points": "evidence-linked array",
                    },
                    "questions": [
                        "What diffusion coefficient was reported for the main experiment?"
                    ],
                }
            ),
            encoding="utf-8",
        )
        task.write_text(
            "请按论文原章节制作结构化笔记，包含研究问题、数据、方法、发现、局限和结论，并给出精确证据。\n"
            "1. 阅读论文原文。\n"
            "2. 按原章节顺序整理笔记。\n"
            "3. 为关键结论附上精确证据。",
            encoding="utf-8",
        )
        scripts = Path(__file__).resolve().parent
        built = subprocess.run(
            [
                sys.executable,
                str(scripts / "build_notes.py"),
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
        print(built.stdout)
        if built.returncode != 0:
            return built.returncode

        parse_result = json.loads((output / "parse" / "result.json").read_text(encoding="utf-8"))
        structure = json.loads((output / "paper_structure.json").read_text(encoding="utf-8"))
        blocks = {
            block["block_id"]: block
            for document in parse_result["documents"]
            for block in document["blocks"]
        }
        section_for = {
            block_id: section["section_id"]
            for section in structure
            for block_id in section["block_ids"]
        }
        phrases = {
            "research": "We investigate whether pore geometry controls ion transport.",
            "data": "The dataset contained 40 synthetic pore samples.",
            "methods": "We used a finite-volume model with 128 grid cells.",
            "finding": "We found that the diffusion coefficient reached 2.5 × 10^-5 m2 s-1.",
            "limitation": "A limitation is that the analysis used only synthetic samples.",
            "conclusion": "In conclusion, pore geometry was associated with increased diffusion.",
        }
        evidence = {key: find_block(parse_result, phrase) for key, phrase in phrases.items()}
        title_block = next(
            block for block in blocks.values() if "A Synthetic Study" in block.get("text", "")
        )
        patch = {
            "paper_card": {
                "title": card("A Synthetic Study of Porous Diffusion", title_block, "A Synthetic Study of Porous Diffusion"),
                "research_question": card(
                    "Whether pore geometry controls ion transport.",
                    evidence["research"],
                    phrases["research"],
                ),
                "data": card(
                    "40 synthetic pore samples.",
                    evidence["data"],
                    phrases["data"],
                ),
                "methods": card(
                    "Finite-volume model with 128 grid cells.",
                    evidence["methods"],
                    phrases["methods"],
                ),
                "main_findings": card(
                    ["Diffusion coefficient reached 2.5 × 10^-5 m2 s-1."],
                    evidence["finding"],
                    phrases["finding"],
                ),
                "limitations": card(
                    "Only synthetic samples were analyzed.",
                    evidence["limitation"],
                    phrases["limitation"],
                ),
                "conclusions": card(
                    "Pore geometry was associated with increased diffusion.",
                    evidence["conclusion"],
                    phrases["conclusion"],
                ),
            },
            "section_notes": [],
            "knowledge_points": [
                {
                    "point_id": "kp-source-question",
                    "type": "research_question",
                    "statement": "The study tests whether pore geometry controls ion transport.",
                    "evidence": [{"block_id": evidence["research"]["block_id"], "quote": phrases["research"]}],
                    "section_id": section_for[evidence["research"]["block_id"]],
                    "terms": ["pore geometry", "ion transport"],
                    "status": "supported",
                    "uncertainty": [],
                },
                {
                    "point_id": "kp-source-method",
                    "type": "method",
                    "statement": "The authors used a finite-volume model with 128 grid cells.",
                    "evidence": [{"block_id": evidence["methods"]["block_id"], "quote": phrases["methods"]}],
                    "section_id": section_for[evidence["methods"]["block_id"]],
                    "terms": ["finite-volume model"],
                    "status": "supported",
                    "uncertainty": [],
                },
                {
                    "point_id": "kp-source-finding",
                    "type": "finding",
                    "statement": "The reported diffusion coefficient reached 2.5 × 10^-5 m2 s-1.",
                    "evidence": [{"block_id": evidence["finding"]["block_id"], "quote": phrases["finding"]}],
                    "section_id": section_for[evidence["finding"]["block_id"]],
                    "terms": ["diffusion coefficient"],
                    "status": "supported",
                    "uncertainty": [],
                },
                {
                    "point_id": "kp-source-limitation",
                    "type": "limitation",
                    "statement": "The analysis used only synthetic samples.",
                    "evidence": [{"block_id": evidence["limitation"]["block_id"], "quote": phrases["limitation"]}],
                    "section_id": section_for[evidence["limitation"]["block_id"]],
                    "terms": [],
                    "status": "supported",
                    "uncertainty": [],
                },
            ],
            "questions": [
                {
                    "question_id": "q001",
                    "answer": "The reported diffusion coefficient was 2.5 × 10^-5 m2 s-1.",
                    "status": "answered",
                    "evidence": [
                        {
                            "block_id": evidence["finding"]["block_id"],
                            "quote": phrases["finding"],
                        }
                    ],
                    "uncertainty": [],
                }
            ],
        }
        for section in structure:
            section_blocks = [blocks[block_id] for block_id in section["block_ids"]]
            content = next(
                (
                    block
                    for block in section_blocks
                    if block.get("type") != "heading" and block.get("text")
                ),
                section_blocks[0] if section_blocks else None,
            )
            if content is None:
                continue
            patch["section_notes"].append(
                {
                    "section_id": section["section_id"],
                    "summary": f"{section['heading']} presents source-supported content for this synthetic test.",
                    "key_claims": [],
                    "evidence_block_ids": [content["block_id"]],
                    "status": "supported",
                    "uncertainty": [],
                }
            )
        patch_path = root / "notes-patch.json"
        patch_path.write_text(json.dumps(patch, ensure_ascii=False, indent=2), encoding="utf-8")
        applied = subprocess.run(
            [
                sys.executable,
                str(scripts / "apply_notes.py"),
                "--work",
                str(output / "note_work.json"),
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
                str(scripts / "finalize_notes.py"),
                "--work",
                str(output / "note_work.json"),
                "--structure",
                str(output / "paper_structure.json"),
                "--parse",
                str(output / "parse" / "result.json"),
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
        work = json.loads((output / "note_work.json").read_text(encoding="utf-8"))
        bad_work = copy.deepcopy(work)
        supported_point = next(
            point
            for point in bad_work["knowledge_points"]
            if point.get("status") == "supported"
        )
        supported_point["statement"] += " The sample count was 42."
        bad_work_path = root / "bad-note-work.json"
        bad_work_path.write_text(
            json.dumps(bad_work, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        bad_output = root / "bad-output"
        bad_finalized = subprocess.run(
            [
                sys.executable,
                str(scripts / "finalize_notes.py"),
                "--work",
                str(bad_work_path),
                "--structure",
                str(output / "paper_structure.json"),
                "--parse",
                str(output / "parse" / "result.json"),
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
        checks = {
            "section_order": result["verification"]["checks"]["section_order_preserved"],
            "all_sections": result["verification"]["checks"]["section_coverage"],
            "paper_card_complete": result["verification"]["checks"]["paper_card_complete"],
            "evidence_resolves": result["verification"]["checks"]["evidence_resolves"],
            "quotes_exact": result["verification"]["checks"]["quotes_exact"],
            "numbers_supported": result["verification"]["checks"]["numbers_supported"],
            "knowledge_points": result["verification"]["checks"]["knowledge_points_present"],
            "questions_answered": result["verification"]["checks"]["questions_answered"],
            "workflow_steps_not_questions": len(work.get("questions", [])) == 1,
            "contract_preserved": result["output_contract"]
            == json.loads(case.read_text(encoding="utf-8"))["output_contract"],
            "markdown_written": (output / "notes.md").is_file(),
            "unsupported_number_detected": bad_finalized.returncode == 1
            and not bad_result["verification"]["checks"]["numbers_supported"],
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
