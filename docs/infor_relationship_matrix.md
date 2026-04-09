# INFOR Relationship Matrix

This document captures the current inferred ERD for `INFOR` data in this repository.

The model is inferred primarily from:

- repeated field names across tables
- observed table grain from profiling and duplicate review
- candidate business keys in [config/infor_duplicate_key_catalog.json](/c:/PCR/repos/pcr-etl-framework/config/infor_duplicate_key_catalog.json)
- synthesis index intent in [sql/14_create_zen_analysis_indexes.sql](/c:/PCR/repos/pcr-etl-framework/sql/14_create_zen_analysis_indexes.sql)

This is not a strict source-system ERD.
It is a practical analytics ERD intended to support downstream synthesis, denormalization, and relationship-driven analysis.

## Hub Tables

The current strongest synthesis hubs are:

- `Apinvoice`: AP invoice hub
- `Purchorder`: PO hub
- `Apvenmast` and `Povendor`: vendor hubs
- `Itemmast` and `Itemloc`: item hubs
- `Apcompany`: company / payables policy hub

## Confidence Scale

- `high`: repeated field names, table grain, and existing analysis/index strategy all align
- `medium`: relationship is likely real but may be optional, temporal, or need client-specific validation
- `low`: unresolved or structurally suspect; do not automate heavily yet

## Relationship Matrix

| Left Table | Right Table | Candidate Join Columns | Likely Cardinality | Confidence | Recommended Index Focus |
| --- | --- | --- | --- | --- | --- |
| `Apcompany` | `Apinvoice` | `COMPANY` | 1 to many | high | `Apcompany(COMPANY)`; `Apinvoice(VENDOR, INVOICE, SUFFIX, COMPANY)` |
| `Apcompany` | `Apdistrib` | `COMPANY` | 1 to many | high | `Apcompany(COMPANY)`; `Apdistrib(VENDOR, INVOICE, SUFFIX, COMPANY)` |
| `Apcompany` | `Appayment` | `COMPANY` | 1 to many | high | `Apcompany(COMPANY)`; `Appayment(VENDOR, INVOICE, SUFFIX, COMPANY)` |
| `Apvenmast` | `Apvenloc` | `VENDOR-GROUP`, `VENDOR` | 1 to many | high | `Apvenmast(VENDOR, VENDOR-GROUP)`; `Apvenloc(VENDOR, VENDOR-GROUP, LOCATION-CODE)` |
| `Apvenmast` | `Apvenaddr` | `VENDOR-GROUP`, `VENDOR` | 1 to many | high | `Apvenmast(VENDOR, VENDOR-GROUP)`; `Apvenaddr(VENDOR, VENDOR-GROUP, LOCATION-CODE, EFFECTIVE-DATE)` |
| `Apvenmast` | `Apvenclass` | `VENDOR-GROUP`, `VEN-CLASS` | many to 1 | high | `Apvenmast(VENDOR, VENDOR-GROUP)` include `VEN-CLASS`; `Apvenclass(VEN-CLASS, VENDOR-GROUP)` |
| `Apvenmast` | `Povendor` | `VENDOR-GROUP`, `VENDOR` | 1 to 1 or 1 to many by client extract grain | high | `Apvenmast(VENDOR, VENDOR-GROUP)`; `Povendor(VENDOR, VENDOR-GROUP)` |
| `Apinvoice` | `Apdistrib` | `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX` | 1 to many | high | invoice hub index on both sides |
| `Apinvoice` | `Appayment` | `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX` | 1 to many | high | invoice hub index on both sides |
| `Apinvoice` | `Maaocdtl` | `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX`; then `SEQ-NBR`, `ITEM` for lower grain | 1 to many | high | invoice hub plus `SEQ-NBR`, `ITEM` |
| `Apinvoice` | `Mainvdtl` | `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX`; then `PO-NUMBER`, `LINE-NBR`, `SEQ-NBR`, `ITEM` | 1 to many | high | invoice hub plus PO/line extensions |
| `Apinvoice` | `Poreceive` | `COMPANY`, `VENDOR`, `INVOICE` | many to many or many to 1 depending on receiving/invoice behavior | medium | binary `INVOICE`; include `REC-NUMBER`, `PO-NUMBER`, `PO-RELEASE` |
| `Apinvoice` | `Porecline` | `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX` | many to many or many to 1 | medium | binary `INVOICE`; include `REC-NUMBER`, `PO-NUMBER`, `PO-LINE-NBR`, `ITEM` |
| `Purchorder` | `Poline` | `COMPANY`, `PO-NUMBER`, `PO-RELEASE` | 1 to many | high | `Purchorder(VENDOR, PO-NUMBER, PO-RELEASE, LOCATION, COMPANY)`; `Poline(COMPANY, PO-NUMBER, PO-RELEASE, LINE-NBR, ITEM, VENDOR, MATCH-DTL-KEY)` |
| `Purchorder` | `Poreceive` | `COMPANY`, `PO-NUMBER`, `PO-RELEASE`; often `VENDOR`, `LOCATION` too | 1 to many | high | PO hub on both sides |
| `Purchorder` | `Porecline` | `COMPANY`, `PO-NUMBER`, `PO-RELEASE`; then `PO-LINE-NBR` | 1 to many | high | PO hub on both sides |
| `Purchorder` | `Poaocdtl` | `COMPANY`, `PO-NUMBER`, `PO-RELEASE`, `LINE-NBR`, `VENDOR` | 1 to many | high | PO hub plus `LINE-NBR`, `MATCH-DTL-KEY` |
| `Purchorder` | `Poitemven` | `VENDOR`, plus `ITEM` at the line level through `Poline` | many to many via item/vendor context | medium | `Poitemven(VENDOR, ITEM)` and line bridge from `Poline` |
| `Purchorder` | `Povagrmthd` | `VENDOR`, `PO-NUMBER`, `PO-CODE` | many to 1 or optional | medium | agreement header index |
| `Poline` | `Porecline` | `COMPANY`, `PO-NUMBER`, `PO-RELEASE`, `LINE-NBR`/`PO-LINE-NBR`, `ITEM`, `VENDOR` | 1 to many | high | line-grain PO/receipt indexes |
| `Poline` | `Poaocdtl` | `COMPANY`, `PO-NUMBER`, `PO-RELEASE`, `LINE-NBR`, `VENDOR`, `MATCH-DTL-KEY` | 1 to many | high | line-grain PO/AOC index |
| `Poreceive` | `Porecline` | `COMPANY`, `REC-NUMBER`; often plus `PO-NUMBER`, `PO-RELEASE`, `VENDOR` | 1 to many | high | `Poreceive(VENDOR, INVOICE, REC-NUMBER, PO-NUMBER, PO-RELEASE, COMPANY)`; `Porecline(...)` |
| `Poreceive` | `Pomessage` | `COMPANY`, `REC-NUMBER`; often plus `PO-NUMBER`, `LINE-NBR`, `VENDOR`, `INVOICE`, `SUFFIX` | 1 to many or event sidecar | high | `Pomessage(VENDOR, INVOICE, SUFFIX, REC-NUMBER, PO-NUMBER, LINE-NBR, COMPANY)` |
| `Poreturnhd` | `Poreturnln` | `COMPANY`, `RETURN-NUMBER` | 1 to many | high | return header and return line indexes |
| `Poreturnln` | `Poreceive` | `REC-NUMBER`, `ITEM`; optionally `COMPANY` and original PO fields | many to 1 or optional | medium | return line include `REC-NUMBER`, `ITEM` |
| `Poreturnln` | `Poline` | `ORIG-PO-NBR`, `ORIG-PO-REL`, `ORIG-PO-LN-NBR`, `ITEM` | many to 1 | medium | return line on original PO columns |
| `Povagrmthd` | `Povagmtln` | `PROCURE-GROUP`, `VEN-AGRMT-REF`, `VENDOR`; then `LINE-NBR`, `ITEM` | 1 to many | medium | agreement header and line indexes |
| `Povendor` | `Poitemven` | `VENDOR`; optionally `VENDOR-GROUP` | 1 to many | high | `Povendor(VENDOR, VENDOR-GROUP)`; `Poitemven(VENDOR, ITEM)` |
| `Povendor` | `Purchorder` | `VENDOR`; optionally `LOCATION`, `BUYER-CODE`, `PO-CODE` as descriptive attributes | 1 to many | high | vendor and PO hub indexes |
| `Itemmast` | `Itemloc` | `ITEM` | 1 to many | high | `Itemmast(ITEM)`; `Itemloc(ITEM, LOCATION, COMPANY)` |
| `Itemmast` | `Poitemven` | `ITEM` | 1 to many | high | `Itemmast(ITEM)`; `Poitemven(VENDOR, ITEM)` |
| `Itemmast` | `Poline` | `ITEM` | 1 to many | medium | `Poline` line-grain item index |
| `Itemmast` | `Porecline` | `ITEM` | 1 to many | medium | `Porecline` item/receipt index |
| `Cbcheck` | `Cbtrans` | `CASH-CODE`, `BANK-INST-CODE`, `TRANS-NBR`; optionally `SUFFIX`, `COMPANY` | 1 to 1 or 1 to many by transaction detail | medium | cash-side transaction indexes |
| `Cbcheck` | `Appayment` | `COMPANY`, `CHECK-DATE`, `TRANS-NBR`; likely via vendor/payment context | many to many or optional | medium | cash/payment bridge indexes |

## Synthesis Paths

### AP Synthesis Path

Use `Apinvoice` as the anchor:

- `Apinvoice`
- `Apdistrib`
- `Appayment`
- `Maaocdtl`
- `Mainvdtl`
- `Apvenmast`
- `Apvenloc`
- `Apvenclass`
- `Apvenaddr`
- `Apcompany`

### PO / Receiving Synthesis Path

Use `Purchorder` as the anchor:

- `Purchorder`
- `Poline`
- `Poreceive`
- `Porecline`
- `Poaocdtl`
- `Poitemven`
- `Povagrmthd`
- `Povagmtln`
- `Povendor`
- `Itemmast`
- `Itemloc`

### Operational Sidecars

- `Pomessage`
- `Poreturnhd`
- `Poreturnln`
- `Cbcheck`
- `Cbtrans`

These tables likely enrich the core AP / PO synthesis rather than define the primary grain.

## First-Wave Index Recommendations

The first synthesis index wave should stay narrow and hub-driven.

### AP Hub

- `Apinvoice (VENDOR, INVOICE, SUFFIX, COMPANY)`
- `Apdistrib (VENDOR, INVOICE, SUFFIX, COMPANY)`
- `Appayment (VENDOR, INVOICE, SUFFIX, COMPANY)`
- `Maaocdtl (VENDOR, INVOICE, SUFFIX, SEQ-NBR, ITEM, COMPANY)`
- `Mainvdtl (VENDOR, INVOICE, SUFFIX, PO-NUMBER, LINE-NBR, SEQ-NBR, ITEM, COMPANY)`

### PO Hub

- `Purchorder (VENDOR, PO-NUMBER, PO-RELEASE, LOCATION, COMPANY)`
- `Poreceive (VENDOR, INVOICE, REC-NUMBER, PO-NUMBER, PO-RELEASE, COMPANY)`
- `Porecline (VENDOR, INVOICE, SUFFIX, REC-NUMBER, LINE-NBR, PO-NUMBER, PO-RELEASE, PO-LINE-NBR, ITEM, COMPANY)`
- `Poaocdtl (VENDOR, PO-NUMBER, PO-RELEASE, LINE-NBR, MATCH-DTL-KEY, COMPANY)`

### Dimensions

- `Apvenmast (VENDOR, VENDOR-GROUP)`
- `Povendor (VENDOR, VENDOR-GROUP)`
- `Itemmast (ITEM)`
- `Itemloc (ITEM, LOCATION, COMPANY)`
- `Poitemven (VENDOR, ITEM)`

## Known Exceptions

- `Povagmtln` is still a structural anomaly in Covenant and should not drive automation until the source extract is corrected or better understood.
- `Mainvdtl` already showed one duplicate signal in Covenant under the current business key candidate and should remain on the watchlist.
- `INVOICE` joins should continue to use binary comparison rules where duplicate integrity matters.

## Recommended Next Steps

1. Confirm the highest-confidence join edges in `CITL`.
2. Materialize first-wave synthesis indexes in the active final-layer schema.
3. Build one narrow AP synthesis view anchored on `Apinvoice`.
4. Build one narrow PO synthesis view anchored on `Purchorder`.
5. Measure which joins dominate runtime before expanding indexes further.
