# INFOR Purchorder Synthesis Plan

This document defines the second narrow synthesis family for `INFOR` data, anchored on `Purchorder`.

The goal is to create a practical purchase-order-centered analysis layer that preserves a stable header grain while pulling in line, receipt, and agreement context in a controlled way.

## Anchor Grain

The anchor grain is:

- one row per `Purchorder` business key

Current working PO key:

- `COMPANY`
- `PO-NUMBER`
- `PO-RELEASE`
- `VENDOR`
- `LOCATION`
- `PO-CODE`
- `PO-OBJ-ID`

For synthesis joins, the most practical shared hub key is usually:

- `COMPANY`
- `PO-NUMBER`
- `PO-RELEASE`

That hub key is intentionally broader than the duplicate key.
It gives us a stable PO-centered analysis grain while allowing subordinate tables to roll up many-to-one into the purchase order record.

## PO Synthesis Family

Primary PO-family tables:

- `Purchorder`
- `Poline`
- `Poreceive`
- `Porecline`
- `Poaocdtl`

Supporting dimensions:

- `Povendor`
- `Itemmast`
- `Itemloc`
- `Poitemven`
- `Povagrmthd`

Optional sidecars for later phases:

- `Povagmtln`
- `Pomessage`
- `Poreturnhd`
- `Poreturnln`

## Join Design

### Core joins

- `Purchorder` -> `Poline`
  - Join on `COMPANY`, `PO-NUMBER`, `PO-RELEASE`
  - Expected cardinality: `1 to many`
  - Use aggregate subquery before joining

- `Purchorder` -> `Poreceive`
  - Join on `COMPANY`, `PO-NUMBER`, `PO-RELEASE`
  - Expected cardinality: `1 to many`
  - Use aggregate subquery before joining

- `Purchorder` -> `Porecline`
  - Join on `COMPANY`, `PO-NUMBER`, `PO-RELEASE`
  - Expected cardinality: `1 to many`
  - Use aggregate subquery before joining

- `Purchorder` -> `Poaocdtl`
  - Join on `COMPANY`, `PO-NUMBER`, `PO-RELEASE`
  - Expected cardinality: `1 to many`
  - Use aggregate subquery before joining

### Dimension joins

- `Purchorder` -> `Povendor`
  - Join on `VENDOR`
  - `VENDOR-GROUP` should be added when the source client exposes it consistently

- `Purchorder` -> `Povagrmthd`
  - Join on `VENDOR`, `PO-NUMBER`, `PO-CODE`
  - Usually optional agreement enrichment rather than mandatory dimensional context

- `Poline` -> `Itemmast`
  - Join on `ITEM`
  - Use aggregate subquery before joining to avoid header duplication

- `Poline` -> `Itemloc`
  - Join on `ITEM`, `LOCATION`, `COMPANY`
  - This should remain aggregated in first-pass synthesis to avoid multiplying header rows

- `Poline` -> `Poitemven`
  - Join on `VENDOR`, `ITEM`
  - Use aggregate subquery before joining

## First-Pass Metrics

The first analysis view should expose:

- purchase-order identity fields
- vendor identity fields
- agreement identity fields
- one-row PO-level aggregates from detail tables

Recommended metrics:

- `poline_line_count`
- `distinct_item_count`
- `receipt_header_count`
- `receipt_line_count`
- `poaocdtl_line_count`
- `poitemven_item_count`
- `latest_receipt_number`
- `latest_receipt_invoice`

## First-Pass Output Columns

Recommended output groups:

### Purchase order identity

- `COMPANY`
- `PO-NUMBER`
- `PO-RELEASE`
- `VENDOR`
- `LOCATION`
- `PO-CODE`
- `PO-OBJ-ID`
- `RETURN-NUMBER`

### Vendor context

- `VENDOR-CONTCT`
- `BUYER-CODE`
- `EDI-NUMBER`
- `REV-EDI-NUMBER`

### Agreement context

- `VEN-AGRMT-REF`
- `PROCURE-GROUP`
- `REQ-COMPANY`
- `REQ-LOCATION`

### Aggregated PO measures

- `poline_line_count`
- `distinct_item_count`
- `receipt_header_count`
- `receipt_line_count`
- `poaocdtl_line_count`
- `poitemven_item_count`
- `latest_receipt_number`
- `latest_receipt_invoice`

## Index Recommendations

These are the first-wave synthesis indexes for the PO family:

- `Purchorder (VENDOR, PO-NUMBER, PO-RELEASE, LOCATION, COMPANY)`
- `Poline (COMPANY, PO-NUMBER, PO-RELEASE, LINE-NBR, ITEM, VENDOR, MATCH-DTL-KEY)`
- `Poreceive (VENDOR, INVOICE, REC-NUMBER, PO-NUMBER, PO-RELEASE, COMPANY)`
- `Porecline (VENDOR, INVOICE, SUFFIX, REC-NUMBER, LINE-NBR, PO-NUMBER, PO-RELEASE, PO-LINE-NBR, ITEM, COMPANY)`
- `Poaocdtl (VENDOR, PO-NUMBER, PO-RELEASE, LINE-NBR, MATCH-DTL-KEY, COMPANY)`
- `Povendor (VENDOR, VENDOR-GROUP)`
- `Povagrmthd (VENDOR, VEN-AGRMT-REF, PROCURE-GROUP)`
- `Poitemven (VENDOR, ITEM)`
- `Itemmast (ITEM)`
- `Itemloc (ITEM, LOCATION, COMPANY)`

These already align with [sql/14_create_zen_analysis_indexes.sql](/c:/PCR/repos/pcr-etl-framework/sql/14_create_zen_analysis_indexes.sql).

## Known Risks

- `Povagmtln` remains structurally anomalous in Covenant and should not be used to drive automated synthesis yet.
- `Poreceive` and `Porecline` can create row multiplication if they are joined directly at receipt grain instead of being aggregated first.
- Agreement coverage may be sparse or optional depending on the client extract.
- Item-level dimensional joins should stay aggregated until we validate whether item location carries multiple active rows per company/location/item.

## Delivery Order

1. Materialize PO-family synthesis indexes in the active final-layer schema.
2. Create a narrow purchase-order synthesis view with aggregated detail subqueries.
3. Validate row counts against `Purchorder`.
4. Add returns, messages, and agreement-line sidecars only after the narrow PO view is stable.
