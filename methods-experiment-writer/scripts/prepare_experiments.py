#!/usr/bin/env python3
"""Extract method, parameter, data, environment, command, and baseline evidence."""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any


VERSION = "1.0.0"
TEXT_SUFFIXES = {
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
    ".py", ".sh", ".ps1", ".log", ".txt", ".md", ".markdown", ".csv", ".tex",
}
PARAM_NAME_RE = re.compile(
    r"(?:lr|learning[_ -]?rate|batch[_ -]?size|epochs?|steps?|seed|weight[_ -]?decay|"
    r"dropout|temperature|threshold|learning|hidden|layers?|heads?|dimension|"
    r"window|horizon|resolution|T|pressure|rate|concentration|alpha|beta|"
    r"momentum|optimizer|patience|folds?|split|repeat|trials?)",
    re.I,
)
UNIT_RE = re.compile(
    r"(?<![A-Za-z])\d+(?:\.\d+)?\s*(%|‰|°C|K|Pa|kPa|MPa|GPa|mM|μM|nM|mol|kg|mg|"
    r"km|cm|mm|μm|nm|ms|μs|ns|s|min|h|Hz|kHz|MHz|GHz|V|mV|A|mA|W|kW|J|kJ|N|"
    r"m/s|m2/s|mol/L|mg/L|ppm|ppb)\b"
)
COMMAND_RE = re.compile(
    r"^\s*(?:python(?:3)?|pip|uv|conda|bash|sh|powershell|pwsh|node|npm|"
    r"torchrun|accelerate|mpirun|sbatch|qsub)\b"
)
SEED_RE = re.compile(r"\bseed(?:\s*[:=]\s*|\s+)([0-9]+)\b", re.I)
REPEAT_RE = re.compile(r"\b(?:repeat|trial|run)s?(?:\s*[:=]\s*|\s+)([0-9]+)\b", re.I)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def file_sha(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def flatten_json(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    rows: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(item, (dict, list)):
                rows.extend(flatten_json(item, name))
            else:
                rows.append((name, item))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            if not isinstance(item, (dict, list)):
                rows.append((f"{prefix}[{index}]", item))
    return rows


def source_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf"}:
        return "config"
    if suffix in {".py", ".sh", ".ps1"}:
        return "code"
    if suffix == ".log":
        return "log"
    if suffix in {".md", ".markdown", ".tex"}:
        return "manuscript"
    if suffix in {".txt"}:
        return "text"
    return "other"


def evidence_id(source_id: str, line: int) -> str:
    return f"ev-{source_id}-L{line:05d}"


def extract_file(path: Path, root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    source_id = f"s{len(str(path))}-{file_sha(path)[:8]}"
    kind = source_kind(path)
    sources = [
        {
            "source_id": source_id,
            "path": str(path.relative_to(root)),
            "sha256": file_sha(path),
            "kind": kind,
        }
    ]
    evidence: list[dict[str, Any]] = []
    if path.suffix.lower() == ".json":
        try:
            data = load_json(path)
            for index, (name, value) in enumerate(flatten_json(data), start=1):
                lower_name = name.lower()
                kind = "parameter"
                if any(cue in lower_name for cue in ("dataset", "data_path", "split", "train", "validation", "test")):
                    kind = "data"
                elif any(cue in lower_name for cue in ("seed", "random_state")):
                    kind = "seed"
                elif any(cue in lower_name for cue in ("version", "software", "hardware", "device", "cuda")):
                    kind = "environment"
                elif "baseline" in lower_name:
                    kind = "baseline"
                evidence.append(
                    {
                        "evidence_id": f"ev-{source_id}-J{index:04d}",
                        "source_id": source_id,
                        "kind": kind,
                        "name": name,
                        "value": value,
                        "json_path": name,
                        "line": None,
                        "text": f"{name}: {value}",
                    }
                )
        except Exception:
            pass
    if path.suffix.lower() == ".py":
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    value_node = node.value
                    if isinstance(value_node, ast.Constant):
                        for target in targets:
                            if isinstance(target, ast.Name):
                                evidence.append(
                                    {
                                        "evidence_id": evidence_id(source_id, node.lineno),
                                        "source_id": source_id,
                                        "kind": "parameter",
                                        "name": target.id,
                                        "value": value_node.value,
                                        "line": node.lineno,
                                        "text": f"{target.id} = {value_node.value!r}",
                                    }
                                )
                elif isinstance(node, ast.Call):
                    for keyword in node.keywords:
                        if keyword.arg and isinstance(keyword.value, ast.Constant):
                            evidence.append(
                                {
                                    "evidence_id": evidence_id(source_id, node.lineno),
                                    "source_id": source_id,
                                    "kind": "parameter",
                                    "name": keyword.arg,
                                    "value": keyword.value.value,
                                    "line": node.lineno,
                                    "text": f"{keyword.arg}={keyword.value.value!r}",
                                }
                            )
        except Exception:
            pass
    if path.suffix.lower() not in {".json", ".py"}:
        for line_number, line in enumerate(
            path.read_text(encoding="utf-8-sig").splitlines(), start=1
        ):
            if not line.strip():
                continue
            entry = {
                "evidence_id": evidence_id(source_id, line_number),
                "source_id": source_id,
                "kind": kind,
                "line": line_number,
                "text": line.rstrip(),
            }
            if PARAM_NAME_RE.search(line):
                entry["kind"] = "parameter"
            if path.suffix.lower() in {".md", ".tex"}:
                entry["kind"] = "text"
            if SEED_RE.search(line):
                entry["kind"] = "seed"
                entry["value"] = SEED_RE.search(line).group(1)
            if REPEAT_RE.search(line):
                entry["kind"] = "repeat"
                entry["value"] = REPEAT_RE.search(line).group(1)
            if COMMAND_RE.search(line):
                entry["kind"] = "command"
            if re.search(r"\b(?:dataset|data set|train(?:ing)?|validation|test(?:ing)?)\b", line, re.I):
                entry["kind"] = "data"
            if re.search(r"\b(?:baseline|compared with|reference method)\b", line, re.I):
                entry["kind"] = "baseline"
            evidence.append(entry)
    # Keep JSON synthetic line locations stable while preserving key/value data.
    return sources, evidence


def result_draft(case: Any, case_id: str, task: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    fields = list(contract) if isinstance(contract, dict) else []
    return {
        "schema": "methods-experiment-writer/v1",
        "case_id": case_id,
        "status": "needs_methods",
        "task": task,
        "identity": {"created_at": utc_now(), "skill_version": VERSION},
        "output_contract": contract,
        "contract_values": {field: None for field in fields},
        "summary": {"sources": len(sources), "parameters": 0, "steps": 0},
        "methods": {},
        "parameters": [],
        "verification": {},
        "sources": sources,
        "uncertainties": [],
        "changes": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("--case")
    parser.add_argument("--task")
    parser.add_argument("--output", default="/app/output")
    parser.add_argument("--max-files", type=int, default=200)
    args = parser.parse_args(argv)
    input_path = Path(args.input).resolve()
    case_path = Path(args.case).resolve() if args.case else None
    if input_path.name.lower() == "case.json":
        case_path = case_path or input_path
    base = case_path.parent if case_path else (input_path if input_path.is_dir() else input_path.parent)
    case = load_json(case_path) if case_path and case_path.is_file() else {}
    task_path = Path(args.task).resolve() if args.task else base / "task.md"
    task_text = task_path.read_text(encoding="utf-8-sig") if task_path.is_file() else ""
    case_id = str((case.get("case_id") or case.get("id")) if isinstance(case, dict) else None or base.name)
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(
        path for path in base.rglob("*")
        if path.is_file()
        and path.suffix.lower() in TEXT_SUFFIXES
        and path.name.lower() not in {"case.json", "task.md"}
        and not any(part.startswith(".") for part in path.relative_to(base).parts)
    )[: max(1, args.max_files)]
    sources: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    for path in files:
        source_rows, evidence_rows = extract_file(path, base)
        sources.extend(source_rows)
        evidence.extend(evidence_rows)
    work = {
        "schema": "methods-experiment-work/v1",
        "case_id": case_id,
        "evidence_catalog": evidence,
        "methods": {
            "overview": {"text": "", "evidence_ids": []},
            "steps": [],
        },
        "parameter_table": [],
        "data": [],
        "environment": {
            "hardware": "",
            "software": "",
            "seeds": [],
            "repetitions": "",
            "commands": [],
            "evidence_ids": [],
        },
        "baselines": [],
        "metrics": [],
        "reproducibility_checklist": [],
        "limitations": [],
        "uncertainties": [],
        "contract_values": {},
        "revision_notes": [],
    }
    write_json(output_dir / "sources.json", sources)
    write_json(output_dir / "evidence_catalog.json", evidence)
    write_json(output_dir / "experiment_work.json", work)
    write_json(output_dir / "result.json", result_draft(case, case_id, task_text, sources))
    (output_dir / "evidence_review.md").write_text(
        "\n".join(
            [f"# Experiment Evidence: {case_id}", ""]
            + [
                f"- `{item['evidence_id']}` [{item['kind']}] {item['text']}"
                for item in evidence[:200]
            ]
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": "needs_methods",
                "case_id": case_id,
                "sources": len(sources),
                "evidence": len(evidence),
                "work_file": str(output_dir / "experiment_work.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if evidence else 2


if __name__ == "__main__":
    raise SystemExit(main())
