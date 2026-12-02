#!/usr/bin/env python3
"""End-to-end test for evidence-linked introduction and related work writing."""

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
        else tempfile.TemporaryDirectory(prefix="intro-related-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        paper = root / "paper.md"
        bib = root / "references.bib"
        case_path = root / "case.json"
        task_path = root / "task.md"
        output = root / "output"
        paper.write_text(
            "# Methods\n\n"
            "We propose Method M using a finite-volume model with 128 grid cells.\n\n"
            "# Results\n\n"
            "Method M achieved an accuracy metric of 0.81 on Sample A.\n",
            encoding="utf-8",
        )
        bib.write_text(
            r"""@article{a,
  author = {Ada Example},
  title = {Steady-State Pore Diffusion},
  journal = {Journal A},
  year = {2022},
  doi = {10.1234/ref.a},
  abstract = {This method models steady-state pore diffusion but assumes fixed pore geometry and is limited to room temperature.}
}
@article{b,
  author = {Lin Trial},
  title = {Data-Driven Diffusion Prediction},
  journal = {Journal B},
  year = {2024},
  doi = {10.1234/ref.b},
  abstract = {This model predicts diffusion from a benchmark dataset, yet it does not model dynamic pore evolution.}
}
@article{c,
  author = {Ming Chen},
  title = {Finite Volume Transport},
  journal = {Journal C},
  year = {2023},
  doi = {10.1234/ref.c},
  abstract = {A finite-volume approach improves transport simulation, but its computational cost is high in large domains.}
}
""",
            encoding="utf-8",
        )
        case_path.write_text(
            json.dumps(
                {
                    "case_id": "intro-related-synthetic-001",
                    "manuscript": paper.name,
                    "references": bib.name,
                    "output_contract": {
                        "introduction": "complete section",
                        "related_work": "grouped comparison",
                        "contributions": "evidence-linked list",
                    },
                }
            ),
            encoding="utf-8",
        )
        task_path.write_text(
            "Write an introduction and related work in IEEE style. Organize prior work by comparison axes, derive the gap from cited limitations, and map each contribution to the current paper evidence.",
            encoding="utf-8",
        )
        scripts = Path(__file__).resolve().parent
        prepared = subprocess.run(
            [
                sys.executable,
                str(scripts / "prepare_writing.py"),
                str(case_path),
                "--case",
                str(case_path),
                "--task",
                str(task_path),
                "--manuscript",
                str(paper),
                "--references",
                str(bib),
                "--output",
                str(output),
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(prepared.stdout)
        if prepared.returncode != 0:
            return prepared.returncode
        work = json.loads((output / "writing_work.json").read_text(encoding="utf-8"))
        references = work["references"]
        reference_ids = [ref["reference_id"] for ref in references]
        evidence_by_ref = {}
        for item in work["evidence_catalog"]:
            evidence_by_ref.setdefault(item["reference_id"], []).append(item["evidence_id"])
        own_ids = [item["evidence_id"] for item in work["own_evidence"]]
        own_method = next(
            item["evidence_id"] for item in work["own_evidence"] if "128 grid cells" in item["quote"]
        )
        own_result = next(
            item["evidence_id"] for item in work["own_evidence"] if "0.81" in item["quote"]
        )
        patch = {
            "background": [
                {
                    "paragraph_id": "bg-1",
                    "text": "Pore-scale transport models differ in their treatment of geometry and operating conditions [[CITE:c1]].",
                    "evidence_ids": [evidence_by_ref[reference_ids[0]][0]],
                    "citation_groups": {
                        "c1": {"reference_ids": [reference_ids[0]], "status": "verified", "rationale": "Directly supported by the cited abstract."}
                    },
                },
                {
                    "paragraph_id": "bg-2",
                    "text": "Recent data-driven approaches broaden prediction capabilities but introduce different data and evaluation constraints [[CITE:c2]].",
                    "evidence_ids": [evidence_by_ref[reference_ids[1]][0]],
                    "citation_groups": {
                        "c2": {"reference_ids": [reference_ids[1]], "status": "verified", "rationale": "Supported by the cited abstract."}
                    },
                },
            ],
            "related_work": {
                "groups": [
                    {
                        "group_id": "rw-method",
                        "axis": "Modeling route",
                        "comparison_dimension": "physical constraint versus data dependence",
                        "text": "Physics-based models represent transport mechanisms but may assume fixed geometry, whereas data-driven models learn from benchmarks [[CITE:c3]].",
                        "evidence_ids": evidence_by_ref[reference_ids[0]] + evidence_by_ref[reference_ids[1]],
                        "reference_ids": [reference_ids[0], reference_ids[1]],
                        "citation_groups": {
                            "c3": {"reference_ids": [reference_ids[0], reference_ids[1]], "status": "verified", "rationale": "Synthesizes the cited method limitations."}
                        },
                    },
                    {
                        "group_id": "rw-cost",
                        "axis": "Computational trade-off",
                        "comparison_dimension": "accuracy versus simulation cost",
                        "text": "Finite-volume transport improves mechanistic fidelity but can be expensive at large scales [[CITE:c4]].",
                        "evidence_ids": evidence_by_ref[reference_ids[2]],
                        "reference_ids": [reference_ids[2]],
                        "citation_groups": {
                            "c4": {"reference_ids": [reference_ids[2]], "status": "verified", "rationale": "The cited abstract states the cost limitation."}
                        },
                    },
                ]
            },
            "research_gap": {
                "paragraph": "Existing approaches therefore either constrain geometry or incur high computational cost; a method that preserves mechanistic structure with practical evaluation is still needed [[CITE:c5]].",
                "citation_groups": {
                    "c5": {"reference_ids": reference_ids, "status": "verified", "rationale": "The gap follows from the cited limitations."}
                },
                "prior_evidence_ids": [item for ids in evidence_by_ref.values() for item in ids],
                "own_evidence_ids": own_ids,
            },
            "contributions": [
                {
                    "contribution_id": "ct-1",
                    "statement": "We propose Method M using a finite-volume model with 128 grid cells.",
                    "own_evidence_ids": [own_method],
                    "citation_groups": {},
                },
                {
                    "contribution_id": "ct-2",
                    "statement": "Method M achieved an accuracy metric of 0.81 on Sample A.",
                    "own_evidence_ids": [own_result],
                    "citation_groups": {},
                },
            ],
        }
        patch_path = root / "writing-patch.json"
        patch_path.write_text(json.dumps(patch, ensure_ascii=False, indent=2), encoding="utf-8")
        applied = subprocess.run(
            [
                sys.executable,
                str(scripts / "apply_writing.py"),
                "--work",
                str(output / "writing_work.json"),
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
                str(scripts / "finalize_writing.py"),
                "--work",
                str(output / "writing_work.json"),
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
        bad_work = copy.deepcopy(work)
        bad_work["writing"] = json.loads(json.dumps(result["writing"]))
        bad_work["writing"]["related_work"]["groups"][0]["citation_groups"]["c3"]["reference_ids"] = ["missing-ref"]
        bad_work_path = root / "bad-writing-work.json"
        bad_work_path.write_text(json.dumps(bad_work, ensure_ascii=False, indent=2), encoding="utf-8")
        bad_output = root / "bad-output"
        bad_finalized = subprocess.run(
            [
                sys.executable,
                str(scripts / "finalize_writing.py"),
                "--work",
                str(bad_work_path),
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
            "four_sections": result["verification"]["checks"]["four_sections"],
            "related_groups": result["verification"]["checks"]["related_grouping"],
            "gap_derivation": result["verification"]["checks"]["gap_derivation"],
            "contributions": result["verification"]["checks"]["contributions_mapped"],
            "evidence": result["verification"]["checks"]["evidence_links"],
            "citations": result["verification"]["checks"]["citation_targets"],
            "numbers_supported": result["verification"]["checks"]["numbers_supported"],
            "manuscript": (output / "writing.md").is_file(),
            "contract_preserved": result["output_contract"]
            == json.loads(case_path.read_text(encoding="utf-8"))["output_contract"],
            "missing_reference_detected": bad_finalized.returncode == 1
            and not bad_result["verification"]["checks"]["citation_targets"],
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
