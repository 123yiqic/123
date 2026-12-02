# Methods Work Schema

## Step

```json
{
  "step_id": "step-1",
  "title": "Preprocess data",
  "inputs": "raw dataset",
  "operation": "exact operation",
  "outputs": "processed dataset",
  "decision": "rule or threshold",
  "evidence_ids": ["ev-..."]
}
```

## Parameter

`parameter_id`, `name`, `value`, `unit`, `applies_to`, and `source_evidence_id` are required. The source text must contain the reported value.

## Dataset

`data_id`, `name`, `source`, `version`, `size`, `preprocessing`, `split`, `usage`, and `evidence_ids` are required. If source or size is not reported, mark it explicitly as unresolved.

## Environment

`hardware`, `software`, `seeds`, `repetitions`, `commands`, and `evidence_ids` are required.

## Baseline

Include baseline name, version, comparison conditions, metrics, and evidence.

## Metric

Include name, definition, direction if relevant, and evidence.

## Limitations

Each limitation requires concrete text and evidence. Generic future-work statements are rejected.
