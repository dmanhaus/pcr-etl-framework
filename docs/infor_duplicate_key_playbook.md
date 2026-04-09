# INFOR Duplicate Key Playbook

This document captures the reusable approach for duplicate detection and future dup-out automation for `INFOR` clients.

## Goal

Build a repeatable path from:

1. file onboarding
2. profile and staging validation
3. candidate business key review
4. Chris-in-the-loop (`CITL`) duplicate verification
5. safe dup-out automation

The objective is not to guess a universal primary key for every `INFOR` table.
The objective is to accumulate a catalog of strong candidate business keys that can be confirmed client by client.

## Reusable Assets

- Candidate key seed catalog:
  [config/infor_duplicate_key_catalog.json](/c:/PCR/repos/pcr-etl-framework/config/infor_duplicate_key_catalog.json)
- Existing confirmed dup-out config:
  [config/zen_dupout_keys.json](/c:/PCR/repos/pcr-etl-framework/config/zen_dupout_keys.json)
- Duplicate count and delete runner:
  [src/zen_deduper.py](/c:/PCR/repos/pcr-etl-framework/src/zen_deduper.py)
- Analysis index strategy:
  [docs/zen_analysis_index_strategy.md](/c:/PCR/repos/pcr-etl-framework/docs/zen_analysis_index_strategy.md)

## Doctrine

- Refer to the ERP family as `INFOR` going forward.
- Treat duplicate detection keys as business-key candidates, not automatic truth.
- Keep `AutoId` as the deterministic winner selector.
- Compare `INVOICE` using binary collation when it is part of the duplicate key.
- Require `CITL` review before enabling delete automation for a new table or client.
- If a file has a header anomaly or ambiguous structure, stop and record the issue instead of forcing a key.

## Recommended Workflow

1. Load the file set through `raw` and `stg`.
2. Create the final-layer table with `AutoId` as the rightmost column.
3. Start with the candidate key from the INFOR catalog if one exists.
4. Run a dry-run duplicate count query against the final-layer table.
5. Review duplicate groups in `CITL`.
6. If the key is validated, promote it into `config/zen_dupout_keys.json`.
7. Only then run automated dup-out deletes.

## Confidence Levels

- `high`: candidate already validated in practice and behaved cleanly in duplicate scans
- `medium`: candidate required schema-aware adjustment for a specific client copy and still needs more repetitions
- `low`: structure anomaly or insufficient evidence; do not automate delete logic yet

## Current INFOR Lessons

- Most `INFOR` file dumps appear naturally duplicate-free when grouped by sensible business keys.
- `Mainvdtl` produced a real duplicate signal in Covenant and should remain a watchlist table.
- `Povagmtln` showed a header anomaly in Covenant and should not be automated until the source extract is corrected or better understood.
- Broader keys are safer for first-pass duplicate review; they can be narrowed later if `CITL` confirms the table grain.

## How To Extend

When onboarding another `INFOR` client:

1. Start from the candidate in the shared catalog.
2. Run dry-run duplicate checks against the new client's final-layer table.
3. Record observed duplicate counts.
4. Adjust confidence and notes if the schema differs.
5. Promote only confirmed keys into the active dup-out config.

This gives us antifragility:

- every new client teaches the model something
- edge cases are recorded instead of forgotten
- the automation surface grows only after human confirmation

