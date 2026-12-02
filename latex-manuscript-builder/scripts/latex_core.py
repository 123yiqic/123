#!/usr/bin/env python3
"""LaTeX project inventory, static checks, and compiler-log parsing."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


COMMENT_RE = re.compile(r"(?<!\\)%.*$", re.M)
LABEL_RE = re.compile(r"\\label\s*\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:ref|eqref|pageref|autoref|cref|Cref)\s*\{([^}]+)\}")
CITE_RE = re.compile(r"\\[A-Za-z]*cite[A-Za-z]*\*?(?:\s*\[[^\]]*\])*\s*\{([^}]+)\}")
PACKAGE_RE = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}")
INPUT_RE = re.compile(r"\\(?:input|include)\s*\{([^}]+)\}")
BIB_RE = re.compile(r"\\(?:bibliography|addbibresource)\s*\{([^}]+)\}")
DOCUMENTCLASS_RE = re.compile(r"\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}")
BIB_ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def strip_comments(text: str) -> str:
    return COMMENT_RE.sub("", text)


def tex_files(project: Path) -> list[Path]:
    excluded = {".git", "build", ".tectonic-cache", "__pycache__", ".venv", "venv"}
    return sorted(
        path
        for path in project.rglob("*.tex")
        if path.is_file()
        and not any(part in excluded for part in path.relative_to(project).parts)
    )


def bib_files(project: Path) -> list[Path]:
    excluded = {".git", "build", ".tectonic-cache", "__pycache__", ".venv", "venv"}
    return sorted(
        path
        for path in project.rglob("*.bib")
        if path.is_file()
        and not any(part in excluded for part in path.relative_to(project).parts)
    )


def find_main(project: Path, requested: str | None = None) -> Path | None:
    if requested:
        path = (project / requested).resolve()
        return path if path.is_file() else None
    candidates = []
    for path in tex_files(project):
        text = strip_comments(path.read_text(encoding="utf-8-sig"))
        if "\\documentclass" in text and "\\begin{document}" in text:
            score = 0
            if path.name.lower() in {"main.tex", "paper.tex", "manuscript.tex"}:
                score += 10
            score += len(text)
            candidates.append((score, path))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def bib_keys(project: Path) -> set[str]:
    keys: set[str] = set()
    for path in bib_files(project):
        keys.update(match.group(2) for match in BIB_ENTRY_RE.finditer(path.read_text(encoding="utf-8-sig")))
    return keys


def source_inventory(project: Path, main: Path) -> dict[str, Any]:
    labels: list[dict[str, Any]] = []
    refs: list[dict[str, Any]] = []
    citations: list[dict[str, Any]] = []
    packages: Counter[str] = Counter()
    inputs: list[dict[str, Any]] = []
    sections: list[dict[str, Any]] = []
    counters = {
        "equations": 0,
        "tables": 0,
        "figures": 0,
    }
    document_class = ""
    files = []
    for path in tex_files(project):
        text = path.read_text(encoding="utf-8-sig")
        clean = strip_comments(text)
        files.append(
            {
                "path": str(path.relative_to(project)),
                "sha256": sha256_file(path),
                "lines": len(text.splitlines()),
                "bytes": path.stat().st_size,
            }
        )
        class_match = DOCUMENTCLASS_RE.search(clean)
        if class_match:
            document_class = class_match.group(1)
        for match in PACKAGE_RE.finditer(clean):
            for package in match.group(1).split(","):
                packages[package.strip()] += 1
        for match in LABEL_RE.finditer(clean):
            labels.append(
                {
                    "label": match.group(1),
                    "file": str(path.relative_to(project)),
                    "line": clean[: match.start()].count("\n") + 1,
                }
            )
        for match in REF_RE.finditer(clean):
            for label in match.group(1).split(","):
                refs.append(
                    {
                        "label": label.strip(),
                        "file": str(path.relative_to(project)),
                        "line": clean[: match.start()].count("\n") + 1,
                    }
                )
        for match in CITE_RE.finditer(clean):
            for key in match.group(1).split(","):
                citations.append(
                    {
                        "key": key.strip(),
                        "file": str(path.relative_to(project)),
                        "line": clean[: match.start()].count("\n") + 1,
                    }
                )
        for match in INPUT_RE.finditer(clean):
            inputs.append(
                {
                    "path": match.group(1),
                    "file": str(path.relative_to(project)),
                    "line": clean[: match.start()].count("\n") + 1,
                }
            )
        for match in re.finditer(
            r"\\(?:part|chapter|section|subsection|subsubsection)\*?(?:\s*\[[^\]]*\])?\s*\{([^}]*)\}",
            clean,
        ):
            sections.append(
                {
                    "title": match.group(1),
                    "file": str(path.relative_to(project)),
                    "line": clean[: match.start()].count("\n") + 1,
                }
            )
        counters["equations"] += len(re.findall(r"\\begin\{(?:equation|align|gather|multline)\*?\}", clean))
        counters["tables"] += len(re.findall(r"\\begin\{(?:table|table\*)\}", clean))
        counters["figures"] += len(re.findall(r"\\begin\{(?:figure|figure\*)\}", clean))
    return {
        "main_file": str(main.relative_to(project)),
        "document_class": document_class,
        "packages": dict(sorted(packages.items())),
        "files": files,
        "bib_files": [str(path.relative_to(project)) for path in bib_files(project)],
        "labels": labels,
        "refs": refs,
        "citations": citations,
        "inputs": inputs,
        "sections": sections,
        "counts": counters,
    }


def validate_source(project: Path, main: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    inventory = source_inventory(project, main)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "main_file": True,
        "balanced_braces": True,
        "labels": True,
        "references": True,
        "citations": True,
        "inputs": True,
        "shell_escape": True,
    }
    text = strip_comments(main.read_text(encoding="utf-8-sig"))
    if "\\begin{document}" not in text or "\\end{document}" not in text:
        checks["main_file"] = False
        errors.append({"code": "document_boundary_missing", "file": str(main)})
    for path in tex_files(project):
        clean = strip_comments(path.read_text(encoding="utf-8-sig"))
        # Ignore escaped braces and braces in common macro syntax only for a crude imbalance check.
        opens = len(re.findall(r"(?<!\\)\{", clean))
        closes = len(re.findall(r"(?<!\\)\}", clean))
        if opens != closes:
            checks["balanced_braces"] = False
            errors.append(
                {
                    "code": "brace_imbalance",
                    "file": str(path.relative_to(project)),
                    "open": opens,
                    "close": closes,
                }
            )
        if re.search(r"\\(?:write18|immediate\\write18|openout|input\|)", clean):
            checks["shell_escape"] = False
            errors.append(
                {"code": "unsafe_tex_command", "file": str(path.relative_to(project))}
            )
    label_counts = Counter(item["label"] for item in inventory["labels"])
    for label, count in label_counts.items():
        if count > 1:
            checks["labels"] = False
            errors.append({"code": "duplicate_label", "label": label, "count": count})
    labels = set(label_counts)
    for item in inventory["refs"]:
        if item["label"] not in labels:
            checks["references"] = False
            errors.append(
                {
                    "code": "undefined_reference",
                    **item,
                }
            )
    available_keys = bib_keys(project)
    for item in inventory["citations"]:
        if available_keys and item["key"] not in available_keys:
            checks["citations"] = False
            errors.append({"code": "undefined_citation", **item})
    if inventory["citations"] and not available_keys:
        checks["citations"] = False
        errors.append({"code": "bibliography_missing_for_citations"})
    for item in inventory["inputs"]:
        target = (project / item["path"]).resolve()
        if not target.exists() and not target.with_suffix(".tex").exists():
            checks["inputs"] = False
            errors.append({"code": "missing_input", **item})
    return (
        {
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
            "inventory": inventory,
        },
        errors,
        warnings,
    )


def parse_compile_log(text: str, project: Path) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    current_error: dict[str, Any] | None = None
    for line_number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("!") or "LaTeX Error:" in line or re.search(
            r"\.tex:\d+:\s*(?:LaTeX Error|Undefined control sequence)", line
        ):
            if current_error:
                errors.append(current_error)
            current_error = {
                "message": line,
                "log_line": line_number,
                "source_file": "",
                "source_line": None,
            }
        elif current_error and re.match(r"^l\.\d+", line):
            current_error["source_line"] = int(re.search(r"\d+", line).group(0))
        elif current_error and re.search(r"\.tex", line):
            match = re.search(r"([^():\s]+\.tex)", line)
            if match:
                current_error["source_file"] = match.group(1)
        if re.search(r"(?:LaTeX|Package \w+|Class \w+) Warning:", line):
            warnings.append(
                {
                    "message": line,
                    "log_line": line_number,
                    "kind": "warning",
                }
            )
        if "Overfull \\hbox" in line:
            warnings.append(
                {"message": line, "log_line": line_number, "kind": "overfull_hbox"}
            )
        if "Underfull \\hbox" in line:
            warnings.append(
                {"message": line, "log_line": line_number, "kind": "underfull_hbox"}
            )
        if "undefined references" in line.lower():
            warnings.append(
                {"message": line, "log_line": line_number, "kind": "rerun_needed"}
            )
    if current_error:
        errors.append(current_error)
    return {
        "errors": errors,
        "warnings": warnings,
        "rerun_needed": any(
            item.get("kind") == "rerun_needed" for item in warnings
        ),
    }


def choose_engine(project: Path, requested: str = "auto") -> str:
    if requested != "auto":
        return requested
    text = "\n".join(
        strip_comments(path.read_text(encoding="utf-8-sig"))
        for path in tex_files(project)
    )
    if re.search(r"\\usepackage(?:\[[^\]]*\])?\{(?:fontspec|xeCJK|ctex)\}", text):
        return "xelatex"
    if "unicode-math" in text or "luatexja" in text:
        return "lualatex"
    return "pdflatex"
