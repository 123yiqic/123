# Evidence and Cross-Paper Alignment

## Identity

The same label does not establish identity. A method name, dataset name, sample identifier, or model name can refer to different instances in different papers. Merge only when the source gives shared identifiers, definitions, or explicit statements of identity.

The validator requires alias decisions when separate nodes with the same label come from different sources. A shared generic concept may be merged with a `merge_basis`; paper-specific samples, datasets, and model instances normally remain separate.

## Conditions

Keep conditions on the edge that uses them:

- temperature, pressure, time, or medium;
- sample/population and dataset split;
- model configuration and hyperparameters;
- evaluation metric and comparison baseline;
- evidence strength and whether it is direct or inferred.

Do not aggregate values from different conditions into one edge or conclusion.

## Source Isolation

- Each direct edge cites one `source_id`.
- Cross-paper edges must be `inferred` and explain the bridge.
- The root DOI/title/authors belong only to the paper named in the manifest, not to every source in `material.json`.
- A figure or supplementary artifact that is not present cannot be used as evidence.
