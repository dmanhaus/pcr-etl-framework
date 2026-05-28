# ERP-Agnostic Duplicate Protocol

This protocol separates duplicate-key discovery from duplicate deletion.
The first phase is always non-destructive.

## Principles

- Evaluate duplicate keys against the current working layer, usually `stg`.
- Treat every key as a candidate until reviewed.
- Exclude incomplete key rows from duplicate grouping, but report their count.
- Exclude header-like contaminated rows from duplicate grouping, but report their count.
- Keep `AutoId` as the deterministic row winner only after a key is confirmed.
- Promote a key to delete automation only after human review.

## Workflow

1. Load source data through the current protocol.
2. Ensure the target review layer has `AutoId` as the rightmost identity column.
3. Create a client/ERP candidate config under `config/duplicate_key_candidates_<client>.json`.
4. Run `src.duplicate_key_evaluator` against the candidate config.
5. Review the summary CSV and sample duplicate groups.
6. Classify each candidate:
   - `NO_DUPLICATES_OBSERVED`: candidate grain looks clean for this client.
   - `DUPLICATE_REVIEW_REQUIRED`: inspect sample groups before changing the key or deleting.
   - `DATA_QUALITY_REVIEW_REQUIRED`: fix or quarantine contaminated rows first.
   - `NO_DUPLICATES_WITH_INCOMPLETE_KEYS`: no duplicate signal among complete keys, but key coverage is imperfect.
7. Only after review, promote confirmed delete-ready keys into the active dup-out config.

## Arrowhead SAP First Pass

Config:
`config/duplicate_key_candidates_arrowhead_sap.json`

Run:

```powershell
$env:SQL_DATABASE='Arrowhead_sap'
.\.venv\Scripts\python.exe -m src.duplicate_key_evaluator --config config\duplicate_key_candidates_arrowhead_sap.json
```

Outputs are written to:
`logs/duplicate_review/<client>/`

Initial Arrowhead lessons:

- `BKPF`, `BSAK`, `BSEG`, `BSIK`, and `EKPO` were clean under their candidate grains.
- `EKKO` had no duplicate signal after excluding bad key rows, but had header-like contamination and incomplete keys.
- `EKBE` and `PAYR` need duplicate-group review before any delete logic is considered.
