#!/usr/bin/env python3
"""Evidence-preserving PDF/scientific-document parser for agent workflows.

The parser never invents unreadable text. It records page images and explicit
uncertainties when a text layer or OCR engine cannot recover a page.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


VERSION = "1.0.2"
SCHEMA = "literature-document-parser/v1"
HEADER_FOOTER_MARGIN = 0.12
MIN_OCR_CHARS = 30
FORMULA_RE = re.compile(
    r"(?:[=<>≤≥≈∑∫∂∇√±×÷^_]|\\[a-zA-Z]+|"
    r"\([A-Za-z][A-Za-z0-9 ,;:'\-]{0,80}\)\s*[,.]?\s*\(\d+[a-z]?\))"
)
CAPTION_RE = re.compile(
    r"^\s*(?:(?:fig(?:ure)?|图)\s*[.\-:]?\s*([A-Za-z]?\d+[A-Za-z]?)|"
    r"(?:table|表)\s*[.\-:]?\s*([A-Za-z]?\d+[A-Za-z]?))",
    re.IGNORECASE,
)
HEADING_RE = re.compile(
    r"^\s*(?:"
    r"\d+(?:\.\d+){0,4}\s+\S|"
    r"(?:abstract|摘要|introduction|引言|methods?|方法|results?|结果|"
    r"discussion|讨论|conclusions?|结论|references?|参考文献|"
    r"supplementary|补充材料)\b"
    r")",
    re.IGNORECASE,
)
FOOTNOTE_RE = re.compile(r"^\s*(?:[*†‡§¶]|\d+[.)]?\s+[A-Z])")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def clean_text(text: str) -> str:
    text = text.replace("\u00ad", "")
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def safe_rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def recursive_values(value: Any, keys: set[str]) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key.lower() in keys:
                if isinstance(item, str) and item.strip():
                    found.append(item.strip())
                elif isinstance(item, list):
                    for entry in item:
                        if isinstance(entry, str) and entry.strip():
                            found.append(entry.strip())
            found.extend(recursive_values(item, keys))
    elif isinstance(value, list):
        for item in value:
            found.extend(recursive_values(item, keys))
    return found


def find_pdfs(path: Path) -> list[Path]:
    if path.is_file() and path.suffix.lower() == ".pdf":
        return [path]
    if path.is_dir():
        return sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    if path.is_file() and path.name.lower() == "case.json":
        try:
            data = read_json(path)
        except Exception:
            return []
        candidates = recursive_values(
            data, {"pdf", "pdf_path", "document", "document_path", "file", "path"}
        )
        pdfs: list[Path] = []
        for candidate in candidates:
            possible = (path.parent / candidate).resolve()
            if possible.is_file() and possible.suffix.lower() == ".pdf":
                pdfs.append(possible)
        return list(dict.fromkeys(pdfs))
    return []


def pdf_reader_open(path: Path, password: str | None) -> tuple[Any, str | None]:
    """Return a pypdf reader and the password that opened it."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("pypdf is required for PDF validation") from exc

    reader = PdfReader(str(path))
    if not reader.is_encrypted:
        return reader, None

    attempts: list[str] = []
    if password:
        attempts.append(password)
    if "" not in attempts:
        attempts.append("")
    for candidate in attempts:
        try:
            result = reader.decrypt(candidate)
            if result:
                return reader, candidate
        except Exception:
            continue
    raise PermissionError("PDF is encrypted and no supplied password works")


def normalize_repeat_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"\b(?:page|p\.?)\s*\d+\b", " page ", text)
    text = re.sub(r"\b\d+\b", " # ", text)
    text = re.sub(r"\b[ivxlcdm]+\b", " # ", text)
    text = re.sub(r"[^a-z\u4e00-\u9fff#]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def line_text(words: list[dict[str, Any]]) -> str:
    if not words:
        return ""
    words = sorted(words, key=lambda word: (as_float(word.get("x0")), as_float(word.get("x1"))))
    pieces: list[str] = []
    previous: dict[str, Any] | None = None
    for word in words:
        text = str(word.get("text", ""))
        if not text:
            continue
        if previous is not None:
            gap = as_float(word.get("x0")) - as_float(previous.get("x1"))
            char_width = max(
                1.0,
                (as_float(previous.get("x1")) - as_float(previous.get("x0")))
                / max(1, len(str(previous.get("text", "")))),
            )
            if gap > max(1.5, char_width * 0.18):
                pieces.append(" ")
        pieces.append(text)
        previous = word
    return clean_text("".join(pieces))


def group_words_to_lines(
    words: list[dict[str, Any]],
    page_number: int,
    source: str,
    y_offset: float = 0.0,
    y_scale: float = 1.0,
) -> list[dict[str, Any]]:
    if not words:
        return []
    heights = [
        max(1.0, as_float(word.get("bottom")) - as_float(word.get("top")))
        for word in words
    ]
    median_height = sorted(heights)[len(heights) // 2]
    tolerance = max(2.0, median_height * 0.48)
    ordered = sorted(
        words,
        key=lambda word: (
            as_float(word.get("top"), as_float(word.get("y", 0))) * y_scale + y_offset,
            as_float(word.get("x0")),
        ),
    )
    groups: list[list[dict[str, Any]]] = []
    anchors: list[float] = []
    for word in ordered:
        top = as_float(word.get("top"), as_float(word.get("y", 0))) * y_scale + y_offset
        if not groups or abs(top - anchors[-1]) > tolerance:
            groups.append([word])
            anchors.append(top)
        else:
            groups[-1].append(word)
            anchors[-1] = (
                anchors[-1] * (len(groups[-1]) - 1) + top
            ) / len(groups[-1])

    lines: list[dict[str, Any]] = []
    for group in groups:
        x0 = min(as_float(word.get("x0"), as_float(word.get("x", 0))) for word in group)
        x1 = max(
            as_float(word.get("x1"), as_float(word.get("x", 0)) + as_float(word.get("width", 0)))
            for word in group
        )
        top = min(
            as_float(word.get("top"), as_float(word.get("y", 0))) * y_scale + y_offset
            for word in group
        )
        bottom = max(
            as_float(word.get("bottom"), as_float(word.get("y", 0)) + as_float(word.get("height", 0)))
            * y_scale
            + y_offset
            for word in group
        )
        text = line_text(group)
        if not text:
            continue
        sizes = [as_float(word.get("size"), 0.0) for word in group if word.get("size")]
        fonts = [str(word.get("fontname", "")) for word in group if word.get("fontname")]
        confidences = [
            as_float(word.get("confidence"), 100.0)
            for word in group
            if "confidence" in word
        ]
        lines.append(
            {
                "text": text,
                "page": page_number,
                "x0": round(x0, 3),
                "x1": round(x1, 3),
                "top": round(top, 3),
                "bottom": round(bottom, 3),
                "font_size": round(Counter(sizes).most_common(1)[0][0], 3) if sizes else None,
                "font": Counter(fonts).most_common(1)[0][0] if fonts else "",
                "confidence": (
                    round(sum(confidences) / len(confidences), 2)
                    if confidences
                    else None
                ),
                "source": source,
                "kind": "text",
            }
        )
    return sorted(lines, key=lambda line: (line["top"], line["x0"]))


def inside_bbox(
    x: float, y: float, bbox: tuple[float, float, float, float], pad: float = 1.5
) -> bool:
    return bbox[0] - pad <= x <= bbox[2] + pad and bbox[1] - pad <= y <= bbox[3] + pad


def mark_page_furniture(
    pages: list[dict[str, Any]], page_count: int
) -> Counter[str]:
    candidates: Counter[str] = Counter()
    for page in pages:
        height = max(1.0, as_float(page.get("height"), 1.0))
        for line in page["lines"]:
            if line["top"] <= height * HEADER_FOOTER_MARGIN or line["bottom"] >= height * (
                1.0 - HEADER_FOOTER_MARGIN
            ):
                normalized = normalize_repeat_text(line["text"])
                if normalized and len(normalized) <= 120:
                    candidates[normalized] += 1
    threshold = max(2, math.ceil(page_count * 0.4))
    repeated = {key for key, count in candidates.items() if count >= threshold}
    for page in pages:
        height = max(1.0, as_float(page.get("height"), 1.0))
        for line in page["lines"]:
            normalized = normalize_repeat_text(line["text"])
            in_margin = line["top"] <= height * HEADER_FOOTER_MARGIN or line[
                "bottom"
            ] >= height * (1.0 - HEADER_FOOTER_MARGIN)
            if (
                normalized in repeated
                or (in_margin and re.fullmatch(r"(?:page\s*)?\d+", normalized or ""))
                or (in_margin and re.fullmatch(r"#", normalized or ""))
            ):
                line["layout_kind"] = (
                    "header" if line["top"] <= height * HEADER_FOOTER_MARGIN else "footer"
                )
    return Counter(
        line["layout_kind"]
        for page in pages
        for line in page["lines"]
        if line.get("layout_kind")
    )


def choose_gutter(
    lines: list[dict[str, Any]], page_width: float
) -> tuple[float, int, int, int] | None:
    usable = [line for line in lines if line["x1"] > line["x0"]]
    if len(usable) < 8:
        return None
    best: tuple[float, float, int, int, int] | None = None
    for step in range(33, 68):
        split = page_width * step / 100.0
        left = [line for line in usable if line["x1"] <= split + 2.0]
        right = [line for line in usable if line["x0"] >= split - 2.0]
        crossing = len(usable) - len(left) - len(right)
        if len(left) < 3 or len(right) < 3:
            continue
        crossing_ratio = crossing / len(usable)
        balance = min(len(left), len(right)) / max(len(left), len(right))
        if crossing_ratio > 0.18 or balance < 0.30:
            continue
        score = crossing_ratio * 5.0 + (1.0 - balance) + abs(step - 50) / 100.0
        candidate = (score, split, len(left), len(right), crossing)
        if best is None or candidate[0] < best[0]:
            best = candidate
    if best is None:
        return None
    return best[1], best[2], best[3], best[4]


def order_simple_region(
    lines: list[dict[str, Any]], page_width: float, depth: int = 0
) -> list[dict[str, Any]]:
    if len(lines) <= 1:
        return sorted(lines, key=lambda line: (line["top"], line["x0"]))
    gutter = choose_gutter(lines, page_width) if depth < 4 else None
    if gutter is None:
        return sorted(lines, key=lambda line: (line["top"], line["x0"]))
    split, _, _, _ = gutter
    left = [line for line in lines if line["x1"] <= split + 2.0]
    right = [line for line in lines if line["x0"] >= split - 2.0]
    crossing = [line for line in lines if line not in left and line not in right]
    if crossing:
        return sorted(lines, key=lambda line: (line["top"], line["x0"]))
    return order_simple_region(left, page_width, depth + 1) + order_simple_region(
        right, page_width, depth + 1
    )


def order_page_lines(
    lines: list[dict[str, Any]], page_width: float, depth: int = 0
) -> list[dict[str, Any]]:
    body = [line for line in lines if not line.get("layout_kind")]
    if len(body) <= 1:
        return sorted(body, key=lambda line: (line["top"], line["x0"]))
    gutter = choose_gutter(body, page_width) if depth < 3 else None
    if gutter is None:
        return sorted(body, key=lambda line: (line["top"], line["x0"]))
    split, _, _, _ = gutter
    spans = [
        line
        for line in body
        if line["x0"] < split - 2.0
        and line["x1"] > split + 2.0
        and line["x1"] - line["x0"] >= page_width * 0.55
    ]
    if not spans:
        left = [line for line in body if line["x1"] <= split + 2.0]
        right = [line for line in body if line["x0"] >= split - 2.0]
        crossing = [line for line in body if line not in left and line not in right]
        if crossing:
            return sorted(body, key=lambda line: (line["top"], line["x0"]))
        return order_simple_region(left, page_width, depth + 1) + order_simple_region(
            right, page_width, depth + 1
        )

    spans.sort(key=lambda line: (line["top"], line["x0"]))
    ordered: list[dict[str, Any]] = []
    cursor = -1.0
    for span in spans:
        if span["top"] < cursor:
            continue
        band = [
            line
            for line in body
            if line not in spans and cursor <= line["top"] < span["top"] - 1.0
        ]
        if band:
            ordered.extend(order_simple_region(band, page_width, depth + 1))
        ordered.append(span)
        cursor = span["bottom"] - 0.5
    tail = [line for line in body if line not in spans and line["top"] >= cursor]
    if tail:
        ordered.extend(order_simple_region(tail, page_width, depth + 1))
    seen: set[tuple[int, float, float, str]] = set()
    deduped: list[dict[str, Any]] = []
    for line in ordered:
        key = (line["page"], line["top"], line["x0"], line["text"])
        if key not in seen:
            deduped.append(line)
            seen.add(key)
    return deduped


def classify_line(
    text: str, font_size: float | None, median_font: float | None
) -> str:
    stripped = text.strip()
    if CAPTION_RE.match(stripped):
        return "caption"
    if FOOTNOTE_RE.match(stripped) and len(stripped) > 12:
        return "footnote"
    if HEADING_RE.match(stripped) and len(stripped) <= 160:
        return "heading"
    if formula_match_score(stripped) >= 2:
        return "formula"
    if (
        font_size
        and median_font
        and font_size >= median_font * 1.18
        and len(stripped) <= 180
    ):
        return "heading"
    return "text"


def formula_match_score(text: str) -> int:
    score = len(re.findall(r"[=<>≤≥≈∑∫∂∇√±×÷]", text))
    score += len(re.findall(r"\\(?:frac|sum|int|partial|alpha|beta|gamma|lambda|theta)", text))
    score += len(re.findall(r"[A-Za-z]\s*[_^]\s*(?:\{[^}]+\}|[A-Za-z0-9])", text))
    if re.search(r"\(\d+[a-z]?\)\s*$", text):
        score += 1
    return score


def merge_lines_to_blocks(
    ordered_lines: list[dict[str, Any]], page_width: float
) -> list[dict[str, Any]]:
    if not ordered_lines:
        return []
    sizes = [line["font_size"] for line in ordered_lines if line.get("font_size")]
    median_font = sorted(sizes)[len(sizes) // 2] if sizes else None
    gutter = choose_gutter(ordered_lines, page_width)
    split = gutter[0] if gutter else None
    for line in ordered_lines:
        line["block_kind"] = classify_line(line["text"], line.get("font_size"), median_font)
        center = (line["x0"] + line["x1"]) / 2.0
        line["column"] = (
            "left"
            if split and center < split
            else "right"
            if split
            else "full"
        )

    groups: list[list[dict[str, Any]]] = []
    for line in ordered_lines:
        if not groups:
            groups.append([line])
            continue
        previous = groups[-1][-1]
        vertical_gap = line["top"] - previous["bottom"]
        same_column = line.get("column") == previous.get("column")
        simple = line["block_kind"] == "text" and previous["block_kind"] == "text"
        gap_limit = max(5.0, (previous["bottom"] - previous["top"]) * 1.15)
        if same_column and simple and -2.0 <= vertical_gap <= gap_limit:
            groups[-1].append(line)
        else:
            groups.append([line])

    blocks: list[dict[str, Any]] = []
    for group in groups:
        kinds = Counter(line["block_kind"] for line in group)
        kind = kinds.most_common(1)[0][0]
        text_parts: list[str] = []
        for line in group:
            part = line["text"].strip()
            if text_parts and text_parts[-1].endswith("-") and part[:1].islower():
                text_parts[-1] = text_parts[-1][:-1] + part
            else:
                if text_parts and not text_parts[-1].endswith(("\n", " ")):
                    text_parts[-1] += " "
                text_parts.append(part)
        text = clean_text("".join(text_parts))
        if not text:
            continue
        blocks.append(
            {
                "type": kind,
                "text": text,
                "page": group[0]["page"],
                "bbox": [
                    round(min(line["x0"] for line in group), 3),
                    round(min(line["top"] for line in group), 3),
                    round(max(line["x1"] for line in group), 3),
                    round(max(line["bottom"] for line in group), 3),
                ],
                "column": group[0].get("column", "full"),
                "source": group[0]["source"],
                "confidence": (
                    round(
                        sum(
                            line["confidence"]
                            for line in group
                            if line.get("confidence") is not None
                        )
                        / max(
                            1,
                            sum(
                                line.get("confidence") is not None
                                for line in group
                            ),
                        ),
                        2,
                    )
                    if any(line.get("confidence") is not None for line in group)
                    else None
                ),
            }
        )
    return blocks


def table_html(rows: list[list[Any]]) -> str:
    if not rows:
        return ""
    pieces = ["<table>"]
    for row in rows:
        pieces.append("<tr>")
        for cell in row:
            value = "" if cell is None else str(cell)
            value = re.sub(r"\s+", " ", value).strip()
            pieces.append(f"<td>{html.escape(value)}</td>")
        pieces.append("</tr>")
    pieces.append("</table>")
    return "".join(pieces)


def extract_pdf_page(page: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    words = page.extract_words(
        x_tolerance=2.0,
        y_tolerance=2.5,
        keep_blank_chars=True,
        use_text_flow=False,
        extra_attrs=["fontname", "size"],
    )
    tables_raw: list[Any] = []
    for settings in (
        None,
        {
            "vertical_strategy": "text",
            "horizontal_strategy": "lines",
            "snap_tolerance": 3,
            "join_tolerance": 3,
        },
    ):
        try:
            found = page.find_tables(table_settings=settings) if settings else page.find_tables()
            if found:
                tables_raw = found
                break
        except Exception:
            continue

    tables: list[dict[str, Any]] = []
    table_boxes: list[tuple[float, float, float, float]] = []
    for index, table in enumerate(tables_raw, start=1):
        bbox = tuple(float(value) for value in table.bbox)
        rows = table.extract() or []
        if not rows:
            continue
        table_boxes.append(bbox)
        tables.append(
            {
                "type": "table",
                "table_index": index,
                "bbox": [round(value, 3) for value in bbox],
                "rows": rows,
                "html": table_html(rows),
                "source": "text_layer",
            }
        )

    filtered_words = []
    for word in words:
        center_x = (as_float(word.get("x0")) + as_float(word.get("x1"))) / 2.0
        center_y = (as_float(word.get("top")) + as_float(word.get("bottom"))) / 2.0
        if not any(inside_bbox(center_x, center_y, box) for box in table_boxes):
            filtered_words.append(word)

    images: list[dict[str, Any]] = []
    for index, image in enumerate(page.images, start=1):
        bbox = [
            as_float(image.get("x0")),
            as_float(image.get("top")),
            as_float(image.get("x1")),
            as_float(image.get("bottom")),
        ]
        if bbox[2] - bbox[0] < 20 or bbox[3] - bbox[1] < 20:
            continue
        images.append(
            {
                "type": "figure",
                "image_index": index,
                "bbox": [round(value, 3) for value in bbox],
                "source": "embedded_raster",
            }
        )
    return filtered_words, tables, images


def find_tesseract() -> str | None:
    configured = os.environ.get("TESSERACT_CMD")
    if configured and Path(configured).is_file():
        return configured
    return shutil.which("tesseract")


def tesseract_languages(command: str, requested: str) -> str:
    if requested and requested.lower() != "auto":
        return requested
    try:
        completed = subprocess.run(
            [command, "--list-langs"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=15,
        )
        languages = {
            line.strip()
            for line in completed.stdout.splitlines()
            if re.fullmatch(r"[A-Za-z0-9_+-]+", line.strip())
            and line.strip() not in {"List", "available", "languages:"}
        }
    except Exception:
        languages = set()
    selected = [language for language in ("eng", "chi_sim", "chi_tra") if language in languages]
    return "+".join(selected) if selected else "eng"


def render_page(page_index: int, pdf_path: Path, image_path: Path, dpi: int, password: str | None) -> None:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(pdf_path), password=password or "")
    try:
        page = document[page_index]
        bitmap = page.render(scale=dpi / 72.0)
        image = bitmap.to_pil().convert("RGB")
        image_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(image_path, "PNG", optimize=True)
    finally:
        document.close()


def ocr_page(
    image_path: Path,
    page_number: int,
    page_width: float,
    page_height: float,
    dpi: int,
    command: str,
    languages: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps

    with Image.open(image_path) as source:
        image = ImageOps.grayscale(source)
        image = ImageOps.autocontrast(image)
        image = ImageEnhance.Contrast(image).enhance(1.25)
        image = image.filter(ImageFilter.SHARPEN)
        with tempfile.TemporaryDirectory(prefix="litpdf-ocr-") as temp_dir:
            ocr_input = Path(temp_dir) / "page.png"
            image.save(ocr_input, "PNG")
            completed = subprocess.run(
                [
                    command,
                    str(ocr_input),
                    "stdout",
                    "-l",
                    languages,
                    "--oem",
                    "1",
                    "--psm",
                    "3",
                    "tsv",
                ],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=180,
            )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "tesseract failed")
    pixel_width, pixel_height = image.size
    x_scale = page_width / max(1, pixel_width)
    y_scale = page_height / max(1, pixel_height)
    words: list[dict[str, Any]] = []
    lines = completed.stdout.splitlines()
    if not lines:
        return [], [], {"engine": "tesseract", "languages": languages, "words": 0}
    headers = lines[0].split("\t")
    positions = {name: index for index, name in enumerate(headers)}
    for row in lines[1:]:
        fields = row.split("\t")
        if len(fields) < len(headers):
            continue
        try:
            confidence = float(fields[positions["conf"]])
        except (ValueError, KeyError):
            continue
        text = fields[positions["text"]].strip()
        if not text or confidence < 20:
            continue
        try:
            left = float(fields[positions["left"]]) * x_scale
            top = float(fields[positions["top"]]) * y_scale
            width = float(fields[positions["width"]]) * x_scale
            height = float(fields[positions["height"]]) * y_scale
        except (ValueError, KeyError):
            continue
        words.append(
            {
                "text": text,
                "x0": left,
                "x1": left + width,
                "top": top,
                "bottom": top + height,
                "size": height,
                "confidence": confidence,
            }
        )
    detected_lines = group_words_to_lines(words, page_number, "ocr")
    low_confidence = sum(
        1 for line in detected_lines if line.get("confidence") is not None and line["confidence"] < 70
    )
    return words, detected_lines, {
        "engine": "tesseract",
        "languages": languages,
        "words": len(words),
        "low_confidence_lines": low_confidence,
    }


def parse_pdf(
    pdf_path: Path,
    output_dir: Path,
    password: str | None,
    ocr_mode: str,
    ocr_languages: str,
    dpi: int,
    render_pages: str,
    max_pages: int | None,
) -> dict[str, Any]:
    import pdfplumber

    started = utc_now()
    warnings: list[str] = []
    changes: list[dict[str, Any]] = []
    reader, opened_password = pdf_reader_open(pdf_path, password)
    page_count = len(reader.pages)
    if max_pages and page_count > max_pages:
        warnings.append(
            f"Only the first {max_pages} of {page_count} pages were parsed due to --max-pages."
        )
        page_count_to_parse = max_pages
    else:
        page_count_to_parse = page_count
    metadata = {str(key).lower(): str(value) for key, value in (reader.metadata or {}).items()}

    tesseract = find_tesseract()
    tesseract_lang = tesseract_languages(tesseract, ocr_languages) if tesseract else None
    render_all = render_pages == "all" or (
        render_pages == "auto" and page_count_to_parse <= 20
    )
    page_dir = output_dir / "pages"
    pages: list[dict[str, Any]] = []
    parse_errors: list[dict[str, Any]] = []

    try:
        pdf_context = pdfplumber.open(str(pdf_path), password=opened_password or "")
    except TypeError:
        pdf_context = pdfplumber.open(str(pdf_path))
    with pdf_context as pdf:
        for page_index, page in enumerate(pdf.pages[:page_count_to_parse]):
            page_number = page_index + 1
            width = as_float(page.width, 612.0)
            height = as_float(page.height, 792.0)
            try:
                words, tables, images = extract_pdf_page(page)
                text_lines = group_words_to_lines(words, page_number, "text_layer")
                text_char_count = sum(len(word.get("text", "")) for word in words)
            except Exception as exc:
                words, tables, text_lines, images = [], [], [], []
                text_char_count = 0
                parse_errors.append(
                    {"page": page_number, "stage": "text_extraction", "error": str(exc)}
                )

            needs_ocr = ocr_mode == "force" or (
                ocr_mode == "auto" and text_char_count < MIN_OCR_CHARS
            )
            page_image = page_dir / f"page-{page_number:04d}.png"
            should_render = (
                render_all
                or needs_ocr
                or (render_pages == "auto" and len(tables) >= 2)
            )
            if should_render and not page_image.exists():
                try:
                    render_page(page_index, pdf_path, page_image, dpi, opened_password)
                except Exception as exc:
                    warnings.append(f"Page {page_number} could not be rendered: {exc}")

            ocr_metadata = None
            page_lines = text_lines
            source = "text_layer"
            if needs_ocr:
                if not tesseract:
                    warnings.append(
                        f"Page {page_number} has little/no text layer, but Tesseract is unavailable."
                    )
                elif not page_image.exists():
                    warnings.append(f"Page {page_number} could not be OCR-rendered.")
                else:
                    try:
                        ocr_words, ocr_lines, ocr_metadata = ocr_page(
                            page_image,
                            page_number,
                            width,
                            height,
                            dpi,
                            tesseract,
                            tesseract_lang or "eng",
                        )
                        if ocr_lines:
                            page_lines = ocr_lines
                            source = "ocr"
                            changes.append(
                                {
                                    "page": page_number,
                                    "change": "ocr_replaced_insufficient_text_layer",
                                    "text_layer_chars": text_char_count,
                                    "ocr_words": len(ocr_words),
                                }
                            )
                        else:
                            warnings.append(f"OCR produced no readable words on page {page_number}.")
                    except Exception as exc:
                        warnings.append(f"OCR failed on page {page_number}: {exc}")
                        parse_errors.append(
                            {"page": page_number, "stage": "ocr", "error": str(exc)}
                        )

            pages.append(
                {
                    "page": page_number,
                    "width": round(width, 3),
                    "height": round(height, 3),
                    "lines": page_lines,
                    "tables": [
                        {**table, "page": page_number, "source": source} for table in tables
                    ],
                    "figures": [{**figure, "page": page_number} for figure in images],
                    "text_layer_chars": text_char_count,
                    "source": source,
                    "page_image": safe_rel(page_image, output_dir) if page_image.exists() else None,
                    "ocr": ocr_metadata,
                }
            )

    furniture = mark_page_furniture(pages, page_count_to_parse)
    blocks: list[dict[str, Any]] = []
    block_counter = 0
    for page in pages:
        ordered_lines = order_page_lines(page["lines"], page["width"])
        page_blocks = merge_lines_to_blocks(ordered_lines, page["width"])
        parser_items: list[tuple[float, float, dict[str, Any]]] = []
        for item in page_blocks:
            parser_items.append((item["bbox"][1], item["bbox"][0], item))
        for item in page["tables"]:
            rows = item.get("rows", [])
            item["text"] = "\n".join(
                "\t".join("" if cell is None else str(cell) for cell in row) for row in rows
            )
            item["confidence"] = None
            parser_items.append((item["bbox"][1], item["bbox"][0], item))
        for item in page["figures"]:
            item["text"] = ""
            parser_items.append((item["bbox"][1], item["bbox"][0], item))

        page_blocks_for_output = merge_adjacent_page_items(parser_items, page["width"])
        for item in page_blocks_for_output:
            block_counter += 1
            block_id = f"p{page['page']}-b{len(blocks) + 1:04d}"
            item["block_id"] = block_id
            item["page"] = page["page"]
            item["page_size"] = [page["width"], page["height"]]
            item["source"] = item.get("source", page["source"])
            blocks.append(item)

    page_texts: dict[int, str] = defaultdict(str)
    for block in blocks:
        if block["type"] not in {"figure"}:
            page_texts[block["page"]] += block.get("text", "") + "\n"
    empty_pages = [
        page["page"] for page in pages if len(page_texts[page["page"]].strip()) < MIN_OCR_CHARS
    ]
    if empty_pages:
        warnings.append(
            "No reliable text was recovered on page(s): "
            + ", ".join(str(page) for page in empty_pages)
        )

    header_footer = [
        {
            "page": page["page"],
            "kind": line.get("layout_kind"),
            "text": line["text"],
            "bbox": [line["x0"], line["top"], line["x1"], line["bottom"]],
        }
        for page in pages
        for line in page["lines"]
        if line.get("layout_kind")
    ]
    tables = [block for block in blocks if block["type"] == "table"]
    figures = [block for block in blocks if block["type"] == "figure"]
    formulas = [block for block in blocks if block["type"] == "formula"]
    captions = [block for block in blocks if block["type"] == "caption"]
    document_title, authors = infer_title_authors(pages, blocks)

    status = "success"
    if empty_pages or parse_errors:
        status = "partial"
    return {
        "schema": SCHEMA,
        "parser_version": VERSION,
        "source_path": str(pdf_path),
        "source_sha256": sha256_file(pdf_path),
        "metadata": metadata,
        "page_count": page_count,
        "parsed_page_count": page_count_to_parse,
        "title": document_title,
        "authors": authors,
        "status": status,
        "started_at": started,
        "finished_at": utc_now(),
        "pages": pages,
        "blocks": blocks,
        "tables": tables,
        "figures": figures,
        "formulas": formulas,
        "captions": captions,
        "header_footer": header_footer,
        "furniture_counts": dict(furniture),
        "coverage": {
            "text_layer_chars": sum(page["text_layer_chars"] for page in pages),
            "ocr_pages": [page["page"] for page in pages if page["source"] == "ocr"],
            "empty_pages": empty_pages,
            "table_count": len(tables),
            "figure_count": len(figures),
            "formula_count": len(formulas),
            "caption_count": len(captions),
            "rendered_page_count": sum(bool(page["page_image"]) for page in pages),
        },
        "warnings": warnings,
        "errors": parse_errors,
        "changes": changes,
        "ocr": {
            "available": bool(tesseract),
            "command": tesseract,
            "languages": tesseract_lang,
            "mode": ocr_mode,
            "dpi": dpi,
        },
    }


def merge_adjacent_page_items(
    items: list[tuple[float, float, dict[str, Any]]], page_width: float
) -> list[dict[str, Any]]:
    """Keep source blocks separate while restoring geometry-based reading order."""
    if not items:
        return []
    pseudo_lines = []
    for _, _, item in items:
        pseudo = {
            "text": item.get("text", ""),
            "page": item.get("page", 1),
            "x0": item["bbox"][0],
            "x1": item["bbox"][2],
            "top": item["bbox"][1],
            "bottom": item["bbox"][3],
            "source": item.get("source", "text_layer"),
            "block_kind": item.get("type", "text"),
            "confidence": item.get("confidence"),
            "_item": item,
        }
        pseudo_lines.append(pseudo)
    ordered = order_page_lines(pseudo_lines, page_width)
    return [line["_item"] for line in ordered]


def infer_title_authors(
    pages: list[dict[str, Any]], blocks: list[dict[str, Any]]
) -> tuple[str, list[str]]:
    title = ""
    if pages:
        body = [
            line
            for line in pages[0]["lines"]
            if not line.get("layout_kind") and len(line["text"]) >= 8
        ]
        body.sort(key=lambda line: (-as_float(line.get("font_size"), 0), line["top"]))
        if body:
            title = body[0]["text"]
    first_page_text = "\n".join(
        block.get("text", "")
        for block in blocks
        if block["page"] == 1 and block["type"] in {"text", "heading"}
    )
    author_line = ""
    for line in first_page_text.splitlines():
        if (
            8 <= len(line) <= 300
            and re.search(r"[A-Z][a-z]+\s+[A-Z][a-z]+", line)
            and not re.search(r"\b(?:abstract|summary|keywords?)\b", line, re.I)
        ):
            author_line = line
            break
    authors = [
        part.strip(" ,;")
        for part in re.split(r"\s*(?:,|;|\band\b|&)\s*", author_line)
        if part.strip() and len(part.strip()) <= 100
    ]
    return title, authors[:20]


def markdown_for_document(document: dict[str, Any]) -> str:
    lines = [
        f"# {document.get('title') or Path(document['source_path']).stem}",
        "",
        f"> Input: `{document['source_path']}`  ",
        f"> SHA-256: `{document['source_sha256']}`  ",
        f"> Pages: {document['parsed_page_count']} / {document['page_count']}  ",
        f"> Status: **{document['status']}**",
        "",
    ]
    current_page = None
    for block in document["blocks"]:
        if block["page"] != current_page:
            current_page = block["page"]
            lines.extend(["", f"<!-- PAGE {current_page} -->", "", f"## Page {current_page}", ""])
        locator = (
            f"[{block['block_id']}; p.{block['page']}; "
            f"bbox={','.join(str(value) for value in block['bbox'])}]"
        )
        if block["type"] == "heading":
            lines.extend([f"### {block.get('text', '').strip()}", "", locator, ""])
        elif block["type"] == "table":
            lines.extend([locator, "", block.get("html", ""), ""])
        elif block["type"] == "figure":
            lines.extend(
                [
                    locator,
                    "",
                    f"![Figure from page {block['page']}](pages/page-{block['page']:04d}.png)",
                    "",
                ]
            )
        elif block["type"] == "caption":
            lines.extend([f"**Caption.** {block.get('text', '')}", "", locator, ""])
        elif block["type"] == "formula":
            lines.extend([f"```text\n{block.get('text', '')}\n```", "", locator, ""])
        else:
            lines.extend([block.get("text", ""), "", locator, ""])
    return "\n".join(lines).rstrip() + "\n"


def tokenized(text: str) -> set[str]:
    latin = {
        token.lower()
        for token in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", text)
        if token.lower()
        not in {
            "the",
            "and",
            "for",
            "with",
            "from",
            "that",
            "this",
            "what",
            "which",
            "where",
            "does",
            "dose",
            "how",
            "are",
            "was",
            "were",
            "into",
            "using",
            "used",
        }
    }
    numeric = set(re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?", text))
    chinese = set(re.findall(r"[\u4e00-\u9fff]{2,}", text))
    return latin | numeric | chinese


def evidence_candidates(
    question: str, blocks: list[dict[str, Any]], limit: int = 8
) -> list[dict[str, Any]]:
    query = tokenized(question)
    ranked: list[tuple[float, dict[str, Any]]] = []
    for block in blocks:
        text = block.get("text", "")
        if not text:
            continue
        tokens = tokenized(text)
        overlap = query & tokens
        score = float(len(overlap) * 3)
        if block["type"] in {"table", "caption"}:
            score += 0.5
        if overlap:
            score += sum(0.15 for token in overlap if re.fullmatch(r"\d+(?:\.\d+)?", token))
        ranked.append((score, block))
    ranked.sort(key=lambda item: (-item[0], item[1]["page"], item[1]["bbox"][1]))
    selected = [block for score, block in ranked if score > 0][:limit]
    if not selected:
        selected = [
            block
            for block in blocks
            if block["type"] in {"heading", "caption", "table"}
        ][:limit]
    return [
        {
            "block_id": block["block_id"],
            "page": block["page"],
            "bbox": block["bbox"],
            "type": block["type"],
            "text": block.get("text", "")[:1800],
        }
        for block in selected
    ]


def collect_questions(case: Any, task: str) -> list[str]:
    questions = recursive_values(
        case,
        {"question", "questions", "tasks", "task", "instructions", "prompt", "query"},
    )
    if task.strip():
        questions.extend(
            line.strip(" -*\t")
            for line in task.splitlines()
            if line.strip().endswith(("?", "？"))
            or re.match(r"^\s*(?:\d+[.)]|[-*])\s+", line)
        )
    unique: list[str] = []
    for question in questions:
        question = clean_text(question)
        if question and len(question) <= 4000 and question not in unique:
            unique.append(question)
    return unique


def output_contract(case: Any) -> dict[str, Any]:
    if isinstance(case, dict) and isinstance(case.get("output_contract"), dict):
        return case["output_contract"]
    return {}


def contract_fields(contract: Any) -> list[str]:
    if isinstance(contract, dict):
        return list(contract.keys())
    if isinstance(contract, list):
        return [
            item
            for item in contract
            if isinstance(item, str)
            or (isinstance(item, dict) and isinstance(item.get("name"), str))
        ]
    return []


def contract_values_skeleton(contract: Any) -> Any:
    """Preserve the contract's nested containers while leaving values unresolved."""
    if isinstance(contract, dict):
        return {key: contract_values_skeleton(value) for key, value in contract.items()}
    if isinstance(contract, list):
        return []
    return None


def result_payload(
    case: Any,
    task_text: str,
    case_id: str,
    documents: list[dict[str, Any]],
    status: str,
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    contract = output_contract(case)
    expected_fields = contract_fields(contract)
    questions = collect_questions(case, task_text)
    all_blocks = [block for document in documents for block in document["blocks"]]
    return {
        "schema": SCHEMA,
        "parser_version": VERSION,
        "case_id": case_id,
        "generated_at": utc_now(),
        "status": status,
        "summary": {
            "document_count": len(documents),
            "page_count": sum(document["parsed_page_count"] for document in documents),
            "table_count": sum(len(document["tables"]) for document in documents),
            "formula_count": sum(len(document["formulas"]) for document in documents),
            "figure_count": sum(len(document["figures"]) for document in documents),
            "question_count": len(questions),
        },
        "input": {
            "case": case,
            "task": task_text,
        },
        "output_contract": contract,
        "contract_fields": expected_fields,
        "contract_values": contract_values_skeleton(contract),
        "questions": [
            {
                "question": question,
                "status": "needs_agent_review",
                "answer": None,
                "evidence": evidence_candidates(question, all_blocks),
            }
            for question in questions
        ],
        "documents": documents,
        "sources": [
            {
                "kind": "pdf",
                "path": document["source_path"],
                "sha256": document["source_sha256"],
                "page_count": document["page_count"],
                "status": document["status"],
            }
            for document in documents
        ],
        "uncertainties": [
            {
                "kind": "parse",
                "document": document["source_path"],
                "message": warning,
                "page": None,
            }
            for document in documents
            for warning in document["warnings"]
        ],
        "errors": errors,
        "changes": [
            {
                "document": document["source_path"],
                **change,
            }
            for document in documents
            for change in document["changes"]
        ],
        "handoff": {
            "next_action": (
                "Answer the questions from document.md and evidence candidates. "
                "Copy every original output_contract value into contract_values only when "
                "supported by cited blocks; mark unsupported values unresolved."
            )
            if questions
            else "Inspect document.md and use the parsed structure for the requested task."
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="PDF, directory, or case.json")
    parser.add_argument("--case", help="Optional case.json")
    parser.add_argument("--task", help="Optional task.md")
    parser.add_argument("--output", default="output", help="Output directory")
    parser.add_argument("--password", help="PDF password when needed")
    parser.add_argument("--ocr", choices=["auto", "force", "never"], default="auto")
    parser.add_argument("--ocr-langs", default="auto", help="Tesseract language string")
    parser.add_argument("--dpi", type=int, default=220)
    parser.add_argument("--render-pages", choices=["auto", "all", "none"], default="auto")
    parser.add_argument("--max-pages", type=int)
    parser.add_argument("--pretty-json", action="store_true")
    args = parser.parse_args(argv)

    input_path = Path(args.input).resolve()
    case_path = Path(args.case).resolve() if args.case else None
    task_path = Path(args.task).resolve() if args.task else None
    if input_path.name.lower() == "case.json":
        case_path = case_path or input_path
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    case: Any = {}
    task_text = ""
    case_id = input_path.stem
    input_errors: list[dict[str, Any]] = []
    if case_path:
        try:
            case = read_json(case_path)
            if isinstance(case, dict):
                case_id = str(case.get("case_id") or case.get("id") or case_path.parent.name)
            if not task_path:
                possible_task = case_path.parent / "task.md"
                task_path = possible_task if possible_task.is_file() else task_path
        except Exception as exc:
            input_errors.append({"stage": "case_json", "error": str(exc)})
    if task_path:
        try:
            task_text = task_path.read_text(encoding="utf-8-sig")
        except Exception as exc:
            input_errors.append({"stage": "task_md", "error": str(exc)})

    pdfs = find_pdfs(input_path)
    if not pdfs and case_path:
        pdfs = find_pdfs(case_path)
    if not pdfs and input_path.is_dir():
        pdfs = find_pdfs(input_path)

    documents: list[dict[str, Any]] = []
    errors = list(input_errors)
    for pdf_index, pdf_path in enumerate(pdfs, start=1):
        try:
            documents.append(
                parse_pdf(
                    pdf_path,
                    output_dir,
                    args.password,
                    args.ocr,
                    args.ocr_langs,
                    max(72, args.dpi),
                    args.render_pages,
                    args.max_pages,
                )
            )
        except Exception as exc:
            errors.append(
                {
                    "stage": "pdf",
                    "document": str(pdf_path),
                    "error": str(exc),
                    "traceback": traceback.format_exc(limit=5),
                }
            )

    if not documents:
        status = "cannot_parse"
    elif errors or any(document["status"] != "success" for document in documents):
        status = "partial"
    else:
        status = "success"

    result = result_payload(case, task_text, case_id, documents, status, errors)
    combined_markdown_parts = []
    for index, document in enumerate(documents, start=1):
        doc_json = output_dir / (
            "document.json" if len(documents) == 1 else f"documents/document-{index}.json"
        )
        write_json(doc_json, document)
        markdown = markdown_for_document(document)
        doc_md = output_dir / (
            "document.md" if len(documents) == 1 else f"documents/document-{index}.md"
        )
        doc_md.write_text(markdown, encoding="utf-8")
        combined_markdown_parts.append(markdown)
    if len(documents) > 1:
        (output_dir / "document.md").write_text(
            "\n\n---\n\n".join(combined_markdown_parts), encoding="utf-8"
        )
    write_json(output_dir / "result.json", result)
    print(
        json.dumps(
            {
                "status": status,
                "case_id": case_id,
                "documents": len(documents),
                "pages": sum(document["parsed_page_count"] for document in documents),
                "tables": sum(len(document["tables"]) for document in documents),
                "formulas": sum(len(document["formulas"]) for document in documents),
                "questions": len(result["questions"]),
                "result": str(output_dir / "result.json"),
                "markdown": str(output_dir / "document.md"),
                "errors": len(errors),
            },
            ensure_ascii=False,
            indent=2 if args.pretty_json else None,
        )
    )
    return 0 if documents else 2


if __name__ == "__main__":
    raise SystemExit(main())
