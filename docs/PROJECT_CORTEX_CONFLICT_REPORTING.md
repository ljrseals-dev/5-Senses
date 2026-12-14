# Project Cortex conflict reporting

## Scope

`report_feature_disagreements()` examines events already grouped by the
bounded temporal alignment layer. It compares only feature keys explicitly
declared by the caller in `comparison_keys`. Matching key names alone do
not establish common semantics; the caller is responsible for selecting keys
whose values are meaningfully comparable across the participating producers.

## Output semantics

A report item means only that two or more supplied events contain different
JSON values for the same explicitly selected key. It is labeled
`UNRESOLVED` and retains `truth_status=UNKNOWN` and
`confidence=None`. Missing values are skipped. Equal values do not
generate a report item.

The component does not:
- decide which event is correct;
- infer semantic equivalence from different feature names;
- promote truth status or calculate confidence;
- infer causation from temporal proximity;
- access media payloads, invoke models, or use network services.

## Integration

Call temporal alignment first, then pass its result and the same event batch
to `report_feature_disagreements`. A downstream reviewer may use the
result as a queue for human or independently governed review. It is not a
verified fact, conflict resolution, or probabilistic sensor-fusion result.

## Validation

Tests cover explicit-key comparison, equal values, ignored keys, missing
values, duplicate IDs, missing association events, and invalid comparison-key
sets. Local test execution is not claimed unless separately performed.
