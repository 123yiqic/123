#!/usr/bin/env python3
"""End-to-end two-paper knowledge-graph and query test."""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser_args = argparse.ArgumentParser(description=__doc__)
    parser_args.add_argument("--workdir")
    args = parser_args.parse_args(argv)
    context = (
        contextlib.nullcontext(args.workdir)
        if args.workdir
        else tempfile.TemporaryDirectory(prefix="knowledge-graph-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        output = root / "output"
        case_path = root / "case.json"
        task_path = root / "task.md"
        manifest_path = root / "corpus-manifest.json"
        primary_path = root / "primary-material.json"
        secondary_path = root / "secondary-material.json"
        material_path = root / "material.json"
        case_path.write_text(
            json.dumps(
                {
                    "case_id": "kg-synthetic-001",
                    "output_contract": {
                        "graph": "nodes and edges",
                        "queries": "at least three executed queries",
                    },
                }
            ),
            encoding="utf-8",
        )
        task_path.write_text(
            "从两篇论文构建带证据的知识图谱，并执行至少三个查询。",
            encoding="utf-8",
        )
        manifest_path.write_text(
            json.dumps(
                {
                    "papers": [
                        {
                            "source_id": "paper-a",
                            "title": "Paper A on Porous Diffusion",
                            "doi": "10.1234/paper.a",
                            "authors": ["Ada Example"],
                            "year": "2026",
                            "license": "CC-BY-4.0",
                            "path": "primary-material.json",
                        },
                        {
                            "source_id": "paper-b",
                            "title": "Paper B on Diffusion Models",
                            "doi": "10.1234/paper.b",
                            "authors": ["Lin Trial"],
                            "year": "2026",
                            "license": "CC-BY-4.0",
                            "path": "secondary-material.json",
                        },
                    ]
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        primary = {
            "source_id": "paper-a",
            "paragraphs": [
                {
                    "paragraph_id": "A-p1",
                    "section": "Methods",
                    "text": "Paper A used Method M with 128 grid cells on Sample A.",
                },
                {
                    "paragraph_id": "A-p2",
                    "section": "Results",
                    "text": "Paper A reported an increased diffusion coefficient of 2.5 × 10^-5 m2 s-1 at 298 K.",
                },
                {
                    "paragraph_id": "A-p3",
                    "section": "Results",
                    "text": "Method M achieved an accuracy metric of 0.81 on Sample A.",
                },
            ],
        }
        secondary = {
            "source_id": "paper-b",
            "paragraphs": [
                {
                    "paragraph_id": "B-p1",
                    "section": "Experimental",
                    "text": "Paper B used Method M with 256 grid cells on Sample B.",
                },
                {
                    "paragraph_id": "B-p2",
                    "section": "Results",
                    "text": "Paper B found a lower diffusion coefficient of 1.9 × 10^-5 m2 s-1 at 310 K.",
                },
                {
                    "paragraph_id": "B-p3",
                    "section": "Results",
                    "text": "Method M achieved an accuracy metric of 0.76 on Sample B.",
                },
            ],
        }
        primary_path.write_text(json.dumps(primary, ensure_ascii=False, indent=2), encoding="utf-8")
        secondary_path.write_text(
            json.dumps(secondary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        material_path.write_text(
            json.dumps(
                {
                    "paragraphs": primary["paragraphs"] + secondary["paragraphs"]
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        scripts = Path(__file__).resolve().parent
        built = subprocess.run(
            [
                sys.executable,
                str(scripts / "build_graph.py"),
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
        print(built.stdout)
        if built.returncode != 0:
            return built.returncode

        def ev(source: str, paragraph: str, quote: str) -> dict:
            return {"source_id": source, "paragraph_id": paragraph, "quote": quote}

        nodes = [
            {
                "node_id": "concept-diffusion",
                "type": "concept",
                "label": "diffusion coefficient",
                "aliases": ["D"],
                "attributes": {},
                "evidence": [
                    ev("paper-a", "A-p2", "diffusion coefficient of 2.5 × 10^-5 m2 s-1"),
                    ev("paper-b", "B-p2", "diffusion coefficient of 1.9 × 10^-5 m2 s-1"),
                ],
                "merge_basis": "Both sources explicitly name the same measured scientific concept.",
            },
            {
                "node_id": "method-m-a",
                "type": "method",
                "label": "Method M",
                "aliases": [],
                "attributes": {"grid_cells": "128"},
                "evidence": [ev("paper-a", "A-p1", "Method M with 128 grid cells")],
            },
            {
                "node_id": "method-m-b",
                "type": "method",
                "label": "Method M",
                "aliases": [],
                "attributes": {"grid_cells": "256"},
                "evidence": [ev("paper-b", "B-p1", "Method M with 256 grid cells")],
            },
            {
                "node_id": "sample-a",
                "type": "sample",
                "label": "Sample A",
                "aliases": [],
                "attributes": {},
                "evidence": [ev("paper-a", "A-p1", "Sample A")],
            },
            {
                "node_id": "sample-b",
                "type": "sample",
                "label": "Sample B",
                "aliases": [],
                "attributes": {},
                "evidence": [ev("paper-b", "B-p1", "Sample B")],
            },
            {
                "node_id": "metric-accuracy",
                "type": "metric",
                "label": "accuracy metric",
                "aliases": [],
                "attributes": {},
                "evidence": [
                    ev("paper-a", "A-p3", "accuracy metric of 0.81"),
                    ev("paper-b", "B-p3", "accuracy metric of 0.76"),
                ],
                "merge_basis": "The metric name is shared, while paper-specific values remain separate edges.",
            },
            {
                "node_id": "finding-a",
                "type": "finding",
                "label": "Paper A diffusion finding",
                "aliases": [],
                "attributes": {},
                "evidence": [ev("paper-a", "A-p2", "increased diffusion coefficient")],
            },
            {
                "node_id": "finding-b",
                "type": "finding",
                "label": "Paper B diffusion finding",
                "aliases": [],
                "attributes": {},
                "evidence": [ev("paper-b", "B-p2", "lower diffusion coefficient")],
            },
        ]
        edges = [
            {
                "edge_id": "e-method-a-sample",
                "type": "evaluated_on",
                "source": "method-m-a",
                "target": "sample-a",
                "directed": True,
                "qualifiers": {"grid_cells": "128"},
                "evidence": [ev("paper-a", "A-p1", "Method M with 128 grid cells on Sample A")],
                "evidence_strength": "direct",
                "inference_rationale": "",
            },
            {
                "edge_id": "e-method-b-sample",
                "type": "evaluated_on",
                "source": "method-m-b",
                "target": "sample-b",
                "directed": True,
                "qualifiers": {"grid_cells": "256"},
                "evidence": [ev("paper-b", "B-p1", "Method M with 256 grid cells on Sample B")],
                "evidence_strength": "direct",
                "inference_rationale": "",
            },
            {
                "edge_id": "e-method-a-accuracy",
                "type": "measured_by",
                "source": "method-m-a",
                "target": "metric-accuracy",
                "directed": True,
                "qualifiers": {"value": "0.81", "condition": "Sample A"},
                "evidence": [ev("paper-a", "A-p3", "accuracy metric of 0.81 on Sample A")],
                "evidence_strength": "direct",
                "inference_rationale": "",
            },
            {
                "edge_id": "e-method-b-accuracy",
                "type": "measured_by",
                "source": "method-m-b",
                "target": "metric-accuracy",
                "directed": True,
                "qualifiers": {"value": "0.76", "condition": "Sample B"},
                "evidence": [ev("paper-b", "B-p3", "accuracy metric of 0.76 on Sample B")],
                "evidence_strength": "direct",
                "inference_rationale": "",
            },
            {
                "edge_id": "e-finding-a-diffusion",
                "type": "associated_with",
                "source": "finding-a",
                "target": "concept-diffusion",
                "directed": True,
                "qualifiers": {"temperature": "298 K"},
                "evidence": [ev("paper-a", "A-p2", "increased diffusion coefficient of 2.5 × 10^-5 m2 s-1 at 298 K")],
                "evidence_strength": "direct",
                "inference_rationale": "",
            },
            {
                "edge_id": "e-finding-b-diffusion",
                "type": "associated_with",
                "source": "finding-b",
                "target": "concept-diffusion",
                "directed": True,
                "qualifiers": {"temperature": "310 K"},
                "evidence": [ev("paper-b", "B-p2", "lower diffusion coefficient of 1.9 × 10^-5 m2 s-1 at 310 K")],
                "evidence_strength": "direct",
                "inference_rationale": "",
            },
        ]
        patch = {
            "nodes": nodes,
            "edges": edges,
            "alias_resolutions": [
                {
                    "label": "Method M",
                    "source_id": "paper-a",
                    "decision": "kept_separate",
                    "canonical_node_id": "method-m-a",
                    "reason": "Paper A configures 128 grid cells; it is not the same model instance as Paper B.",
                },
                {
                    "label": "Method M",
                    "source_id": "paper-b",
                    "decision": "kept_separate",
                    "canonical_node_id": "method-m-b",
                    "reason": "Paper B configures 256 grid cells; the name is too generic to merge instances.",
                },
            ],
            "conflicts": [
                {
                    "conflict_id": "conflict-diffusion-direction",
                    "description": "Paper A reports an increase and Paper B a lower coefficient under different temperatures.",
                    "node_ids": ["concept-diffusion", "finding-a", "finding-b"],
                    "status": "conditions_differ_do_not_pool",
                    "evidence": [
                        ev("paper-a", "A-p2", "increased diffusion coefficient"),
                        ev("paper-b", "B-p2", "lower diffusion coefficient"),
                    ],
                }
            ],
            "queries": [
                {"query_id": "q-neighbors", "type": "neighbors", "entity": "Method M"},
                {"query_id": "q-shared", "type": "shared_concepts"},
                {"query_id": "q-conflicts", "type": "conflicts"},
            ],
        }
        patch_path = root / "graph-patch.json"
        patch_path.write_text(json.dumps(patch, ensure_ascii=False, indent=2), encoding="utf-8")
        applied = subprocess.run(
            [
                sys.executable,
                str(scripts / "apply_graph.py"),
                "--work",
                str(output / "graph_work.json"),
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
                str(scripts / "finalize_graph.py"),
                "--work",
                str(output / "graph_work.json"),
                "--sources",
                str(output / "sources.json"),
                "--paragraphs",
                str(output / "paragraphs.json"),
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
        work = json.loads((output / "graph_work.json").read_text(encoding="utf-8"))
        bad_work = copy.deepcopy(work)
        bad_work["nodes"][0]["evidence"][0]["quote"] = "a fabricated quotation"
        bad_work_path = root / "bad-graph-work.json"
        bad_work_path.write_text(json.dumps(bad_work, ensure_ascii=False, indent=2), encoding="utf-8")
        bad_output = root / "bad-output"
        bad_finalized = subprocess.run(
            [
                sys.executable,
                str(scripts / "finalize_graph.py"),
                "--work",
                str(bad_work_path),
                "--sources",
                str(output / "sources.json"),
                "--paragraphs",
                str(output / "paragraphs.json"),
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
            "two_sources": result["summary"]["sources"] == 2,
            "nodes": result["summary"]["nodes"] >= 6,
            "edges": result["summary"]["edges"] >= 4,
            "queries": result["summary"]["queries"] >= 3,
            "query_results": result["summary"]["successful_queries"] >= 2,
            "evidence_links": result["verification"]["checks"]["evidence_binding"],
            "quotes_exact": result["verification"]["checks"]["quotes_exact"],
            "numbers_supported": result["verification"]["checks"]["numbers_supported"],
            "alias_decisions": result["verification"]["checks"]["alias_decisions"],
            "cross_source_isolation": result["verification"]["checks"]["cross_source_isolation"],
            "graph_jsonld": (output / "graph.jsonld").is_file(),
            "graph_turtle": (output / "graph.ttl").is_file(),
            "graph_dot": (output / "graph.dot").is_file(),
            "contract_preserved": result["output_contract"]
            == json.loads(case_path.read_text(encoding="utf-8"))["output_contract"],
            "fake_quote_detected": bad_finalized.returncode == 1
            and not bad_result["verification"]["checks"]["quotes_exact"],
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
