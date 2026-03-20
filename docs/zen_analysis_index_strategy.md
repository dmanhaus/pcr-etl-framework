# Zen Analysis Index Strategy

This project now has two distinct zen concerns:

1. Dup-out integrity
2. Cross-table analytical synthesis

The dup-out keys live in [config/zen_dupout_keys.json](/c:/PCR/repos/pcr-etl-framework/config/zen_dupout_keys.json).
Those keys answer "which row wins when we intentionally collapse duplicates?"

The analysis indexes in [sql/14_create_zen_analysis_indexes.sql](/c:/PCR/repos/pcr-etl-framework/sql/14_create_zen_analysis_indexes.sql)
answer a different question:

- "How do we join zen tables together quickly?"
- "How do we support building one wide analysis table without table scans?"

## Why indexes instead of foreign keys

We are intentionally using nonclustered indexes, not hard foreign key constraints.

Reasons:

- `zen` loads are append-first.
- Dup-out is a separate HITL process.
- Some relationships are temporal, optional, or many-to-many.
- Hard FK enforcement would make loads more fragile and slower without giving us the flexibility we need.

## Main synthesis hubs

For downstream analytics, the strongest hubs are:

- `zen.Apinvoice`
  - Best AP-centered join anchor
  - Connects well to `Apdistrib`, `Appayment`, `Maaocdtl`, `Mainvdtl`, `Poreceive`, `Porecline`, and vendor tables

- `zen.Purchorder`
  - Best PO-centered join anchor
  - Connects well to `Poreceive`, `Porecline`, `Poaocdtl`, `Poitemven`, agreement tables, and vendor/item tables

- `zen.Apvenmast` and `zen.Povendor`
  - Best vendor-side dimension anchors

- `zen.Itemmast` and `zen.Itemloc`
  - Best item-side dimension anchors

## Practical join paths

Typical AP analysis path:

- `Apinvoice`
- `Apdistrib`
- `Appayment`
- `Maaocdtl`
- `Mainvdtl`
- `Apvenmast`
- `Apvenloc`
- `Apvenclass`
- `Apcompany`

Typical PO / receiving analysis path:

- `Purchorder`
- `Poreceive`
- `Porecline`
- `Poaocdtl`
- `Poitemven`
- `Povagrmthd`
- `Povagrmtln`
- `Povendor`
- `Itemmast`
- `Itemloc`

Returns / messaging / cash sidecars:

- `Pomessage`
- `Poreturnhd`
- `Poreturnln`
- `Cbcheck`
- `Cbtrans`

## Important note on INVOICE

The dup-out process uses binary collation for `INVOICE` comparisons so visually similar but distinct Unicode values are not collapsed.

That rule is a dup-out safety rule. The analysis index script does not add computed binary-collation columns yet.
If future reporting workloads join very heavily on binary `INVOICE` comparisons, the next optimization step would be:

- add persisted computed binary `INVOICE` helper columns
- index those helper columns specifically for binary joins

## Recommended rollout

1. Run [sql/14_create_zen_analysis_indexes.sql](/c:/PCR/repos/pcr-etl-framework/sql/14_create_zen_analysis_indexes.sql)
2. Benchmark the denormalized analysis query or synthesis table build
3. If one or two joins dominate runtime, add targeted covering indexes rather than broadly increasing includes everywhere
