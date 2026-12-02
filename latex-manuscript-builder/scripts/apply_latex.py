#!/usr/bin/env python3
"""Apply audited text replacements or file updates inside a LaTeX project."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def safe_project_path(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise RuntimeError(f"Path escapes project: {relative}")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--patch", required=True)
    args = parser.parse_args()
    project = Path(args.project).resolve()
    patch = load_json(Path(args.patch).resolve())
    applied = []
    errors = []
    for edit in patch.get("edits", []):
        path = safe_project_path(project, str(edit.get("file", "")))
        if not path.is_file():
            errors.append({"file": edit.get("file"), "error": "file_not_found"})
            continue
        text = path.read_text(encoding="utf-8-sig")
        before = str(edit.get("find", ""))
        after = str(edit.get("replace", ""))
        count = text.count(before)
        if count == 0:
            errors.append({"file": edit.get("file"), "error": "find_not_found"})
            continue
        if count > 1 and not edit.get("all"):
            errors.append(
                {"file": edit.get("file"), "error": "ambiguous_replacement", "count": count}
            )
            continue
        path.write_text(
            text.replace(before, after) if edit.get("all") else text.replace(before, after, 1),
            encoding="utf-8",
        )
        applied.append(
            {
                "file": edit.get("file"),
                "category": edit.get("category", "source"),
                "reason": edit.get("reason", ""),
            }
        )
    for update in patch.get("files", []):
        path = safe_project_path(project, str(update.get("path", "")))
        if "content" not in update:
            errors.append({"file": update.get("path"), "error": "content_missing"})
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(update["content"]), encoding="utf-8")
        applied.append(
            {
                "file": update.get("path"),
                "category": update.get("category", "file"),
                "reason": update.get("reason", ""),
            }
        )
    log_path = project / ".latex-edits.json"
    existing = json.loads(log_path.read_text(encoding="utf-8")) if log_path.is_file() else []
    log_path.write_text(
        json.dumps(existing + applied, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {"status": "success" if not errors else "partial", "edits": applied, "errors": errors},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
