#!/usr/bin/env python3
"""Create a small two-column PDF and verify parser ordering and provenance."""

from __future__ import annotations

import argparse
import contextlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def make_fixture(pdf_path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    styles = getSampleStyleSheet()
    story = [
        Paragraph("A Synthetic Paper on Ion Transport", styles["Title"]),
        Paragraph("Ada Example and Lin Trial", styles["Normal"]),
        Spacer(1, 12),
        Paragraph(
            "Abstract. The measured diffusion coefficient is 2.5 x 10^-5 m2 s-1.",
            styles["Normal"],
        ),
        Spacer(1, 12),
        Table(
            [
                ["Sample", "Temperature (K)", "D (m2 s-1)"],
                ["A", "298", "2.5 x 10^-5"],
                ["B", "303", "3.1 x 10^-5"],
            ],
            colWidths=[90, 130, 130],
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ]
            ),
        ),
    ]
    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter)
    doc.build(story)

    from reportlab.pdfgen import canvas

    output = canvas.Canvas(str(pdf_path), pagesize=letter)
    width, height = letter

    def footer(page: int) -> None:
        output.setFont("Helvetica", 8)
        output.drawString(72, 32, "Synthetic Journal of Transport")
        output.drawRightString(width - 72, 32, str(page))

    output.setFont("Helvetica-Bold", 18)
    output.drawString(72, height - 70, "A Synthetic Paper on Ion Transport")
    output.setFont("Helvetica", 11)
    output.drawString(72, height - 92, "Ada Example and Lin Trial")
    output.setFont("Helvetica", 9)
    output.drawString(
        72, height - 116, "Abstract. This paper reports transport measurements and a compact model."
    )
    footer(1)
    output.showPage()

    output.setFont("Helvetica-Bold", 12)
    output.drawString(72, height - 72, "2 Results")
    output.setFont("Helvetica", 9)
    left = [
        "LEFT COLUMN FIRST. Sample A has a diffusion coefficient of",
        "2.5 x 10^-5 square metres per second at 298 kelvin.",
        "The left column reports the primary measurement and its",
        "temperature uncertainty of one kelvin.",
    ]
    right = [
        "RIGHT COLUMN SECOND. Sample B has a diffusion coefficient",
        "of 3.1 x 10^-5 square metres per second at 303 kelvin.",
        "This value is a replicate and should remain distinct from",
        "the primary result in the left column.",
    ]
    y = height - 105
    for text in left:
        output.drawString(72, y, text)
        y -= 14
        if y < height - 185:
            break
    y = height - 105
    for text in right:
        output.drawString(330, y, text)
        y -= 14
    output.setFont("Courier", 10)
    output.drawString(72, 190, "D = D0 exp(-Ea / (R T))    (1)")

    output.setFont("Helvetica", 9)
    output.drawString(72, 145, "Table 1. Summary of transport measurements.")
    rows = [
        ["Sample", "T (K)", "D (m2 s-1)"],
        ["A", "298", "2.5 x 10^-5"],
        ["B", "303", "3.1 x 10^-5"],
    ]
    x_positions = [72, 240, 330]
    y_table = 125
    for row_index, row in enumerate(rows):
        for x, value in zip(x_positions, row):
            output.drawString(x, y_table - 18 * row_index, value)
    output.line(70, y_table + 8, 450, y_table + 8)
    output.line(70, y_table - 46, 450, y_table - 46)
    footer(2)
    output.showPage()

    from PIL import Image, ImageDraw
    from reportlab.lib.utils import ImageReader

    scan_path = pdf_path.with_name("image-only-page.png")
    image = Image.new("RGB", (1200, 500), "white")
    draw = ImageDraw.Draw(image)
    draw.text((40, 40), "IMAGE-ONLY PAGE BOUNDARY", fill="black")
    draw.text((40, 100), "This text exists only as pixels.", fill="black")
    image.save(scan_path)
    output.drawImage(
        ImageReader(str(scan_path)),
        72,
        height - 330,
        width=468,
        height=195,
        preserveAspectRatio=True,
        mask="auto",
    )
    footer(3)
    output.showPage()
    output.save()


def main(argv: list[str] | None = None) -> int:
    parser_args = argparse.ArgumentParser(description=__doc__)
    parser_args.add_argument("--workdir", help="Keep fixtures and outputs in this directory")
    parser_args.add_argument("--report", help="Write the self-test checks as JSON")
    args = parser_args.parse_args(argv)
    context = (
        contextlib.nullcontext(args.workdir)
        if args.workdir
        else tempfile.TemporaryDirectory(prefix="litpdf-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        pdf_path = root / "fixture.pdf"
        case_path = root / "case.json"
        task_path = root / "task.md"
        output_dir = root / "output"
        make_fixture(pdf_path)
        case_path.write_text(
            json.dumps(
                {
                    "case_id": "synthetic-001",
                    "pdf": pdf_path.name,
                    "output_contract": {
                        "sample_a_diffusion": "number in m2 s-1",
                        "evidence": "array of page citations",
                    },
                    "questions": ["What diffusion coefficient is reported for Sample A?"],
                }
            ),
            encoding="utf-8",
        )
        task_path.write_text(
            "What diffusion coefficient is reported for Sample A?", encoding="utf-8"
        )
        parser = Path(__file__).with_name("parse_document.py")
        completed = subprocess.run(
            [
                sys.executable,
                str(parser),
                str(case_path),
                "--case",
                str(case_path),
                "--task",
                str(task_path),
                "--output",
                str(output_dir),
                "--ocr",
                "never",
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(completed.stdout)
        if completed.returncode != 0:
            return completed.returncode
        result = json.loads((output_dir / "result.json").read_text(encoding="utf-8"))
        document = json.loads((output_dir / "document.json").read_text(encoding="utf-8"))
        text = "\n".join(block.get("text", "") for block in document["blocks"])
        left = text.find("LEFT COLUMN FIRST")
        right = text.find("RIGHT COLUMN SECOND")
        checks = {
            "three_pages": document["page_count"] == 3,
            "left_before_right": 0 <= left < right,
            "table_detected": len(document["tables"]) >= 1,
            "formula_detected": len(document["formulas"]) >= 1,
            "empty_page_honest": document["coverage"]["empty_pages"] == [3],
            "partial_status_honest": result["status"] == "partial",
            "page_preview_kept": (output_dir / "pages" / "page-0003.png").is_file(),
            "contract_preserved": result["output_contract"]
            == json.loads(case_path.read_text(encoding="utf-8"))["output_contract"],
            "question_has_evidence": bool(result["questions"])
            and bool(result["questions"][0]["evidence"]),
        }
        validator = Path(__file__).with_name("validate_output.py")
        validation = subprocess.run(
            [
                sys.executable,
                str(validator),
                str(output_dir / "result.json"),
                "--case",
                str(case_path),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        checks["validator_passed"] = validation.returncode == 0
        if not checks["validator_passed"]:
            print(validation.stdout)

        from pypdf import PdfReader, PdfWriter

        encrypted_path = root / "encrypted.pdf"
        encrypted_writer = PdfWriter()
        encrypted_writer.append(PdfReader(str(pdf_path)))
        encrypted_writer.encrypt("secret")
        with encrypted_path.open("wb") as handle:
            encrypted_writer.write(handle)
        locked_output = root / "locked-output"
        locked = subprocess.run(
            [
                sys.executable,
                str(parser),
                str(encrypted_path),
                "--output",
                str(locked_output),
                "--ocr",
                "never",
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        opened_output = root / "opened-output"
        opened = subprocess.run(
            [
                sys.executable,
                str(parser),
                str(encrypted_path),
                "--password",
                "secret",
                "--output",
                str(opened_output),
                "--ocr",
                "never",
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        checks["encrypted_pdf_refuses_without_password"] = locked.returncode == 2
        checks["encrypted_pdf_opens_with_supplied_password"] = opened.returncode == 0
        report = {"self_test": checks}
        if args.report:
            report_path = Path(args.report).resolve()
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
