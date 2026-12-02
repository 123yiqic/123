#!/usr/bin/env python3
"""Validate and render method, setup, parameter, reproducibility, and limitation sections."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any


VERSION = "1.0.0"
NUMBER_RE = re.compile(
    r"(?<![A-Za-z])\d+(?:\.\d+)*(?:\s*[×x]\s*10\^?[-+]?\d+)?"
    r"(?:\s*(?:%|‰|°C|K|Pa|kPa|MPa|GPa|mM|μM|nM|mol|kg|mg|km|cm|mm|μm|nm|"
    r"ms|μs|ns|s|min|h|Hz|kHz|MHz|GHz|V|mV|A|mA|W|kW|J|kJ|N|m/s|m2/s|"
    r"mol/L|mg/L|eV|Da|kDa|ppm|ppb))?(?![A-Za-z])"
)
GENERIC_LIMITATION_RE = re.compile(
    r"^(?:more work is needed|future work|further research|data are limited)$",
    re.I,
)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/experiment_work.json")
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args()
    output_dir = Path(args.output).resolve()
    work = load_json(Path(args.work).resolve())
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    evidence = {item["evidence_id"]: item for item in work.get("evidence_catalog", [])}
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "methods": True,
        "steps": True,
        "parameters": True,
        "data": True,
        "environment": True,
        "baselines": True,
        "metrics": True,
        "reproducibility": True,
        "limitations": True,
        "numeric_support": True,
    }

    def require_evidence(ids: list[str], label: str) -> str:
        if not ids:
            errors.append({"code": "evidence_missing", "target": label})
            return ""
        text = ""
        for evidence_id in ids:
            item = evidence.get(evidence_id)
            if not item:
                errors.append(
                    {"code": "unknown_evidence", "target": label, "evidence_id": evidence_id}
                )
                continue
            text += "\n" + str(item.get("text", ""))
        return text

    def validate_numbers(value: str, evidence_text: str, label: str) -> None:
        normalized_value = re.sub(r"\s+", " ", value)
        normalized_evidence = re.sub(r"\s+", " ", evidence_text)
        missing = set(NUMBER_RE.findall(normalized_value)) - set(
            NUMBER_RE.findall(normalized_evidence)
        )
        if missing:
            checks["numeric_support"] = False
            errors.append(
                {"code": "unsupported_number", "target": label, "numbers": sorted(missing)}
            )

    methods = work.get("methods", {})
    overview = methods.get("overview", {})
    overview_text = str(overview.get("text") or "")
    if not overview_text:
        checks["methods"] = False
        errors.append({"code": "methods_overview_missing"})
    overview_evidence = require_evidence(
        overview.get("evidence_ids", []), "methods.overview"
    )
    validate_numbers(overview_text, overview_evidence, "methods.overview")

    steps = methods.get("steps", [])
    if len(steps) < 3:
        checks["steps"] = False
        errors.append({"code": "too_few_steps", "count": len(steps)})
    for step in steps:
        for field in ("title", "operation", "inputs", "outputs"):
            if not str(step.get(field) or "").strip():
                checks["steps"] = False
                errors.append(
                    {
                        "code": "step_field_missing",
                        "step_id": step.get("step_id"),
                        "field": field,
                    }
                )
        evidence_text = require_evidence(
            step.get("evidence_ids", []), f"step.{step.get('step_id')}"
        )
        validate_numbers(
            " ".join(
                str(step.get(field, ""))
                for field in ("title", "operation", "inputs", "outputs", "decision")
            ),
            evidence_text,
            f"step.{step.get('step_id')}",
        )

    parameters = work.get("parameter_table", [])
    if len(parameters) < 3:
        checks["parameters"] = False
        errors.append({"code": "too_few_parameters", "count": len(parameters)})
    seen_names: dict[str, str] = {}
    for parameter in parameters:
        parameter_id = parameter.get("parameter_id")
        name = str(parameter.get("name") or "")
        value = str(parameter.get("value") or "")
        if not parameter_id or not name or value == "" or not parameter.get("applies_to"):
            checks["parameters"] = False
            errors.append({"code": "parameter_field_missing", "parameter_id": parameter_id})
        evidence_text = require_evidence(
            [parameter.get("source_evidence_id")], f"parameter.{parameter_id}"
        )
        validate_numbers(value, evidence_text, f"parameter.{parameter_id}")
        previous = seen_names.get(name.lower())
        if previous is not None and previous != value:
            checks["parameters"] = False
            errors.append(
                {
                    "code": "conflicting_parameter_values",
                    "name": name,
                    "values": [previous, value],
                }
            )
        seen_names[name.lower()] = value
        parameter["source_text"] = evidence_text.strip()

    datasets = work.get("data", [])
    if not datasets:
        checks["data"] = False
        errors.append({"code": "data_missing"})
    for dataset in datasets:
        for field in ("name", "version", "split", "usage"):
            if not str(dataset.get(field) or "").strip():
                checks["data"] = False
                errors.append(
                    {"code": "data_field_missing", "data_id": dataset.get("data_id"), "field": field}
                )
        evidence_text = require_evidence(
            dataset.get("evidence_ids", []), f"data.{dataset.get('data_id')}"
        )
        validate_numbers(
            " ".join(str(dataset.get(field, "")) for field in ("size", "split", "preprocessing", "usage")),
            evidence_text,
            f"data.{dataset.get('data_id')}",
        )
        percentages = [
            float(value)
            for value in re.findall(r"(\d+(?:\.\d+)?)\s*%", str(dataset.get("split", "")))
        ]
        if percentages and abs(sum(percentages) - 100.0) > 1e-6:
            checks["data"] = False
            errors.append(
                {
                    "code": "data_split_does_not_sum_to_100",
                    "data_id": dataset.get("data_id"),
                    "sum_percent": sum(percentages),
                }
            )
        if str(dataset.get("size", "")).strip() in {"", "not reported", "unknown"}:
            warnings.append(
                {
                    "code": "dataset_size_not_reported",
                    "data_id": dataset.get("data_id"),
                }
            )

    environment = work.get("environment", {})
    for field in ("hardware", "software", "repetitions"):
        if not str(environment.get(field) or "").strip():
            checks["environment"] = False
            errors.append({"code": "environment_field_missing", "field": field})
    if not environment.get("seeds"):
        checks["environment"] = False
        errors.append({"code": "random_seed_missing"})
    if not environment.get("commands"):
        checks["environment"] = False
        errors.append({"code": "reproduction_command_missing"})
    environment_evidence = require_evidence(
        environment.get("evidence_ids", []), "environment"
    )
    validate_numbers(
        " ".join(
            [
                str(environment.get("hardware", "")),
                str(environment.get("software", "")),
                str(environment.get("repetitions", "")),
                " ".join(str(item) for item in environment.get("seeds", [])),
                " ".join(str(item) for item in environment.get("commands", [])),
            ]
        ),
        environment_evidence,
        "environment",
    )

    baselines = work.get("baselines", [])
    if not baselines:
        checks["baselines"] = False
        errors.append({"code": "baseline_missing"})
    for baseline in baselines:
        for field in ("name", "version", "conditions"):
            if not str(baseline.get(field) or "").strip():
                checks["baselines"] = False
                errors.append(
                    {"code": "baseline_field_missing", "baseline_id": baseline.get("baseline_id"), "field": field}
                )
        require_evidence(baseline.get("evidence_ids", []), f"baseline.{baseline.get('baseline_id')}")

    metrics = work.get("metrics", [])
    if not metrics:
        checks["metrics"] = False
        errors.append({"code": "metric_missing"})
    for metric in metrics:
        if not metric.get("name") or not metric.get("definition"):
            checks["metrics"] = False
            errors.append({"code": "metric_field_missing", "metric_id": metric.get("metric_id")})
        require_evidence(metric.get("evidence_ids", []), f"metric.{metric.get('metric_id')}")

    checklist = work.get("reproducibility_checklist", [])
    if len(checklist) < 3:
        checks["reproducibility"] = False
        errors.append({"code": "too_few_reproducibility_items", "count": len(checklist)})
    for item in checklist:
        if not item.get("item") or not item.get("status"):
            checks["reproducibility"] = False
            errors.append({"code": "checklist_item_incomplete", "check_id": item.get("check_id")})
        require_evidence(item.get("evidence_ids", []), f"check.{item.get('check_id')}")

    limitations = work.get("limitations", [])
    if len(limitations) < 2:
        checks["limitations"] = False
        errors.append({"code": "too_few_limitations", "count": len(limitations)})
    for limitation in limitations:
        text = str(limitation.get("text") or "")
        if not text or GENERIC_LIMITATION_RE.match(text):
            checks["limitations"] = False
            errors.append({"code": "limitation_too_generic", "limitation_id": limitation.get("limitation_id")})
        require_evidence(limitation.get("evidence_ids", []), f"limitation.{limitation.get('limitation_id')}")

    status = "success" if not errors and not warnings else "partial"
    lines = ["# Methods and Experimental Setup", "", "## Methods", "", overview_text, ""]
    for index, step in enumerate(steps, start=1):
        lines.extend(
            [
                f"### Step {index}: {step.get('title', '')}",
                "",
                f"Inputs: {step.get('inputs', '')}",
                "",
                step.get("operation", ""),
                "",
                f"Outputs: {step.get('outputs', '')}",
                "",
            ]
        )
        if step.get("decision"):
            lines.extend([f"Decision rule: {step['decision']}", ""])
    lines.extend(["## Experimental Setup", "", "### Dataset", ""])
    for dataset in datasets:
        lines.append(
            f"- **{dataset.get('name')}** ({dataset.get('version')}), size {dataset.get('size', 'not reported')}; "
            f"split {dataset.get('split')}; usage {dataset.get('usage')}."
        )
    lines.extend(["", "### Environment", ""])
    lines.extend(
        [
            f"- Hardware: {environment.get('hardware')}",
            f"- Software: {environment.get('software')}",
            f"- Seeds: {', '.join(str(item) for item in environment.get('seeds', []))}",
            f"- Repetitions: {environment.get('repetitions')}",
            f"- Command: `{'; '.join(str(item) for item in environment.get('commands', []))}`",
            "",
            "### Parameter table",
            "",
            "| Parameter | Value | Unit | Applies to | Source |",
            "|---|---|---|---|---|",
        ]
    )
    for parameter in parameters:
        lines.append(
            f"| {parameter.get('name')} | {parameter.get('value')} | {parameter.get('unit', '')} | "
            f"{parameter.get('applies_to')} | {parameter.get('source_evidence_id')} |"
        )
    lines.extend(["", "### Baselines and metrics", ""])
    for baseline in baselines:
        lines.append(
            f"- Baseline **{baseline.get('name')}** ({baseline.get('version')}): {baseline.get('conditions')}."
        )
    for metric in metrics:
        lines.append(f"- Metric **{metric.get('name')}**: {metric.get('definition')}.")
    lines.extend(["", "### Reproduction checklist", ""])
    for item in checklist:
        lines.append(f"- [{item.get('status')}] {item.get('item')}")
    lines.extend(["", "### Limitations", ""])
    for limitation in limitations:
        lines.append(f"- {limitation.get('text')}")
    manuscript = "\n".join(lines) + "\n"
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    contract_values = {}
    if isinstance(contract, dict):
        for field in contract:
            lower = field.lower()
            if "method" in lower or "manuscript" in lower or "text" in lower:
                contract_values[field] = manuscript
            elif "parameter" in lower:
                contract_values[field] = parameters
            elif "setup" in lower or "experiment" in lower:
                contract_values[field] = {
                    "data": datasets,
                    "environment": environment,
                    "baselines": baselines,
                    "metrics": metrics,
                }
            elif "status" in lower:
                contract_values[field] = status
    contract_values.update(work.get("contract_values", {}))
    result = {
        "schema": "methods-experiment-writer/v1",
        "case_id": work.get("case_id"),
        "status": status,
        "identity": {"created_at": utc_now(), "skill_version": VERSION},
        "output_contract": contract,
        "contract_values": contract_values,
        "summary": {
            "steps": len(steps),
            "parameters": len(parameters),
            "datasets": len(datasets),
            "baselines": len(baselines),
            "metrics": len(metrics),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "manuscript": manuscript,
        "methods": methods,
        "parameter_table": parameters,
        "data": datasets,
        "environment": environment,
        "baselines": baselines,
        "metrics": metrics,
        "reproducibility_checklist": checklist,
        "limitations": limitations,
        "verification": {"checks": checks, "errors": errors, "warnings": warnings},
        "sources": work.get("evidence_catalog", []),
        "uncertainties": work.get("uncertainties", []),
    }
    write_json(output_dir / "result.json", result)
    write_json(output_dir / "verification.json", result["verification"])
    write_json(output_dir / "experiment_matrix.json", result)
    (output_dir / "methods.md").write_text(manuscript, encoding="utf-8")
    with (output_dir / "parameter_table.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["parameter", "value", "unit", "applies_to", "source_evidence_id"])
        for parameter in parameters:
            writer.writerow(
                [
                    parameter.get("name", ""),
                    parameter.get("value", ""),
                    parameter.get("unit", ""),
                    parameter.get("applies_to", ""),
                    parameter.get("source_evidence_id", ""),
                ]
            )
    (output_dir / "reproducibility_checklist.md").write_text(
        "# Reproducibility Checklist\n\n"
        + "\n".join(
            f"- [ ] {item.get('item')} ({item.get('status')})"
            for item in checklist
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": status,
                "case_id": result["case_id"],
                "steps": len(steps),
                "parameters": len(parameters),
                "errors": len(errors),
                "warnings": len(warnings),
                "result": str(output_dir / "result.json"),
                "manuscript": str(output_dir / "methods.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
