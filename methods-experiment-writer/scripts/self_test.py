#!/usr/bin/env python3
"""End-to-end test for evidence-grounded methods and experiment writing."""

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
        else tempfile.TemporaryDirectory(prefix="methods-experiment-test-")
    )
    with context as temporary:
        root = Path(temporary)
        root.mkdir(parents=True, exist_ok=True)
        config = root / "config.json"
        log = root / "train.log"
        readme = root / "README.md"
        case_path = root / "case.json"
        task_path = root / "task.md"
        output = root / "output"
        config.write_text(
            json.dumps(
                {
                    "training": {
                        "learning_rate": 0.001,
                        "batch_size": 32,
                        "epochs": 50,
                        "seed": 42,
                    },
                    "data": {
                        "dataset": "PorousBench",
                        "dataset_version": "v1.2",
                        "train_split": "70%",
                        "validation_split": "15%",
                        "test_split": "15%",
                    },
                    "software": "PyTorch 2.4.0",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        log.write_text(
            "device=NVIDIA A100\n"
            "seed=42\n"
            "repeats=3\n"
            "command=python train.py --config config.json\n"
            "baseline=FiniteVolume-v2\n"
            "metric=accuracy\n",
            encoding="utf-8",
        )
        readme.write_text(
            "# Reproduction\n\n"
            "Preprocess samples by filtering incomplete cases and normalizing the input channels.\n\n"
            "The method solves transport on a 128-cell grid.\n\n"
            "A limitation is that only room-temperature samples are included.\n\n"
            "Another limitation is that the test set contains synthetic pores only.\n",
            encoding="utf-8",
        )
        case_path.write_text(
            json.dumps(
                {
                    "case_id": "methods-synthetic-001",
                    "output_contract": {
                        "methods": "complete methods section",
                        "parameters": "traceable parameter table",
                        "setup": "reproducible experiment setup",
                    },
                }
            ),
            encoding="utf-8",
        )
        task_path.write_text(
            "Write methods and experimental setup from the supplied code/config/log materials. Include executable steps, data splits, seeds, baselines, reproducibility commands, and concrete limitations.",
            encoding="utf-8",
        )
        scripts = Path(__file__).resolve().parent
        prepared = subprocess.run(
            [
                sys.executable,
                str(scripts / "prepare_experiments.py"),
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
        print(prepared.stdout)
        if prepared.returncode != 0:
            return prepared.returncode
        work = json.loads((output / "experiment_work.json").read_text(encoding="utf-8"))
        evidence = work["evidence_catalog"]

        def ev(match: str) -> str:
            return next(item["evidence_id"] for item in evidence if match in item["text"])

        ev_method = ev("128-cell grid")
        ev_preprocess = ev("Preprocess samples")
        ev_seed = ev("seed=42")
        ev_repeats = ev("repeats=3")
        ev_device = ev("device=NVIDIA A100")
        ev_command = ev("command=python train.py")
        ev_baseline = ev("baseline=FiniteVolume-v2")
        ev_metric = ev("metric=accuracy")
        ev_dataset = ev("dataset: PorousBench")
        ev_version = ev("dataset_version: v1.2")
        ev_split = ev("train_split: 70%")
        ev_val_split = ev("validation_split: 15%")
        ev_test_split = ev("test_split: 15%")
        ev_lr = ev("learning_rate: 0.001")
        ev_batch = ev("batch_size: 32")
        ev_epoch = ev("epochs: 50")
        ev_software = ev("software: PyTorch 2.4.0")
        ev_lim1 = ev("only room-temperature samples")
        ev_lim2 = ev("synthetic pores only")
        patch = {
            "methods": {
                "overview": {
                    "text": "The method solves transport on a 128-cell grid using a deterministic preprocessing pipeline.",
                    "evidence_ids": [ev_method, ev_preprocess],
                },
                "steps": [
                    {
                        "step_id": "step-1",
                        "title": "Preprocess data",
                        "inputs": "Raw PorousBench records",
                        "operation": "Preprocess samples by filtering incomplete cases and normalizing input channels.",
                        "outputs": "Clean normalized records",
                        "decision": "Incomplete cases are excluded.",
                        "evidence_ids": [ev_preprocess, ev_dataset],
                    },
                    {
                        "step_id": "step-2",
                        "title": "Train model",
                        "inputs": "Normalized training split",
                        "operation": "Train the finite-volume model with a learning rate of 0.001 for 50 epochs.",
                        "outputs": "Trained model checkpoint",
                        "decision": "Use batch size 32 and seed 42.",
                        "evidence_ids": [ev_method, ev_lr, ev_epoch, ev_batch, ev_seed],
                    },
                    {
                        "step_id": "step-3",
                        "title": "Evaluate model",
                        "inputs": "Test split",
                        "operation": "Evaluate the model and compare it with the FiniteVolume-v2 baseline using accuracy.",
                        "outputs": "Model and baseline metrics",
                        "decision": "Repeat the evaluation three times.",
                        "evidence_ids": [ev_baseline, ev_metric, ev_split, ev_repeats],
                    },
                ],
            },
            "parameter_table": [
                {"parameter_id": "p-lr", "name": "learning_rate", "value": "0.001", "unit": "", "applies_to": "training", "source_evidence_id": ev_lr},
                {"parameter_id": "p-batch", "name": "batch_size", "value": "32", "unit": "samples", "applies_to": "training", "source_evidence_id": ev_batch},
                {"parameter_id": "p-epochs", "name": "epochs", "value": "50", "unit": "epochs", "applies_to": "training", "source_evidence_id": ev_epoch},
                {"parameter_id": "p-seed", "name": "seed", "value": "42", "unit": "", "applies_to": "all runs", "source_evidence_id": ev_seed},
            ],
            "data": [
                {
                    "data_id": "data-1",
                    "name": "PorousBench",
                    "version": "v1.2",
                    "size": "not reported",
                    "preprocessing": "Filter incomplete cases; normalize input channels.",
                    "split": "70% train, 15% validation, 15% test",
                    "usage": "training, validation, and testing",
                    "evidence_ids": [ev_dataset, ev_version, ev_split, ev_val_split, ev_test_split, ev_preprocess],
                }
            ],
            "environment": {
                "hardware": "NVIDIA A100",
                "software": "PyTorch 2.4.0",
                "seeds": ["42"],
                "repetitions": "3",
                "commands": ["python train.py --config config.json"],
                "evidence_ids": [ev_device, ev_software, ev_seed, ev_repeats, ev_command],
            },
            "baselines": [
                {
                    "baseline_id": "base-1",
                    "name": "FiniteVolume-v2",
                    "version": "v2",
                    "conditions": "same test split and accuracy metric",
                    "metrics": ["accuracy"],
                    "evidence_ids": [ev_baseline, ev_split, ev_metric],
                }
            ],
            "metrics": [
                {
                    "metric_id": "metric-1",
                    "name": "accuracy",
                    "definition": "Accuracy reported by the training log.",
                    "evidence_ids": [ev_metric],
                }
            ],
            "reproducibility_checklist": [
                {"check_id": "c-data", "item": "Dataset version and splits are specified.", "status": "complete", "evidence_ids": [ev_version, ev_split]},
                {"check_id": "c-seed", "item": "Random seed is fixed.", "status": "complete", "evidence_ids": [ev_seed]},
                {"check_id": "c-command", "item": "Training command is provided.", "status": "complete", "evidence_ids": [ev_command]},
            ],
            "limitations": [
                {"limitation_id": "l1", "text": "Only room-temperature samples are included.", "evidence_ids": [ev_lim1]},
                {"limitation_id": "l2", "text": "The test set contains synthetic pores only.", "evidence_ids": [ev_lim2]},
            ],
        }
        patch_path = root / "methods-patch.json"
        patch_path.write_text(json.dumps(patch, ensure_ascii=False, indent=2), encoding="utf-8")
        applied = subprocess.run(
            [
                sys.executable,
                str(scripts / "apply_experiments.py"),
                "--work",
                str(output / "experiment_work.json"),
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
                str(scripts / "finalize_experiments.py"),
                "--work",
                str(output / "experiment_work.json"),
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
        bad_work = copy.deepcopy(json.loads((output / "experiment_work.json").read_text(encoding="utf-8")))
        bad_work["parameter_table"][0]["value"] = "0.999"
        bad_work_path = root / "bad-method-work.json"
        bad_work_path.write_text(json.dumps(bad_work, ensure_ascii=False, indent=2), encoding="utf-8")
        bad_output = root / "bad-output"
        bad_finalized = subprocess.run(
            [
                sys.executable,
                str(scripts / "finalize_experiments.py"),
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
            "steps": result["verification"]["checks"]["steps"],
            "parameters": result["verification"]["checks"]["parameters"],
            "data": result["verification"]["checks"]["data"],
            "environment": result["verification"]["checks"]["environment"],
            "baselines": result["verification"]["checks"]["baselines"],
            "metrics": result["verification"]["checks"]["metrics"],
            "reproducibility": result["verification"]["checks"]["reproducibility"],
            "limitations": result["verification"]["checks"]["limitations"],
            "numbers": result["verification"]["checks"]["numeric_support"],
            "methods_file": (output / "methods.md").is_file(),
            "parameter_csv": (output / "parameter_table.csv").is_file(),
            "contract_preserved": result["output_contract"]
            == json.loads(case_path.read_text(encoding="utf-8"))["output_contract"],
            "bad_number_detected": bad_finalized.returncode == 1
            and not bad_result["verification"]["checks"]["numeric_support"],
        }
        print(json.dumps({"self_test": checks}, ensure_ascii=False, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
