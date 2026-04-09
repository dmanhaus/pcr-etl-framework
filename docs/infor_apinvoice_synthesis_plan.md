# INFOR Apinvoice Synthesis Plan

This document defines the first narrow synthesis family for `INFOR` data, anchored on `Apinvoice`.

The goal is to move from profiling and duplicate review into analysis-ready structure without overbuilding too early.

## Anchor Grain

The anchor grain is:

- one row per `Apinvoice` business key

Current working invoice key:

- `COMPANY`
- `VENDOR`
- `PAY-VENDOR`
- `INVOICE`
- `SUFFIX`
- `OBJ-ID`

For synthesis joins, the most practical shared hub key is usually:

- `COMPANY`
- `VENDOR`
- `INVOICE`
- `SUFFIX`

That hub key is broader than the duplicate key on purpose.
It gives us a stable invoice-centered analysis grain while still allowing subordinate tables to roll up many-to-one into the invoice record.

## AP Synthesis Family

Primary AP-family tables:

- `Apinvoice`
- `Apdistrib`
- `Appayment`
- `Maaocdtl`
- `Mainvdtl`

Supporting dimensions:

- `Apvenmast`
- `Apvenloc`
- `Apvenclass`
- `Apvenaddr`
- `Apcompany`

Optional sidecars for later phases:

- `Poreceive`
- `Porecline`
- `Pomessage`
- `Cbcheck`
- `Cbtrans`

## Join Design

### Core joins

- `Apinvoice` -> `Apdistrib`
  - Join on `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX`
  - Expected cardinality: `1 to many`
  - Use aggregate subquery before joining

- `Apinvoice` -> `Appayment`
  - Join on `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX`
  - Expected cardinality: `1 to many`
  - Use aggregate subquery before joining

- `Apinvoice` -> `Maaocdtl`
  - Join on `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX`
  - Expected cardinality: `1 to many`
  - Use aggregate subquery before joining

- `Apinvoice` -> `Mainvdtl`
  - Join on `COMPANY`, `VENDOR`, `INVOICE`, `SUFFIX`
  - Expected cardinality: `1 to many`
  - Use aggregate subquery before joining

### Dimension joins

- `Apinvoice` -> `Apvenmast`
  - Join on `VENDOR`, `VENDOR-GROUP`
  - Usually many invoices to one vendor master row

- `Apvenmast` -> `Apvenclass`
  - Join on `VENDOR-GROUP`, `VEN-CLASS`

- `Apvenmast` -> `Apvenloc`
  - Join on `VENDOR-GROUP`, `VENDOR`
  - Location-level duplication risk means this may need later `CITL` narrowing

- `Apvenmast` -> `Apvenaddr`
  - Join on `VENDOR-GROUP`, `VENDOR`
  - Effective-date handling should be explicit in later refinement

- `Apinvoice` -> `Apcompany`
  - Join on `COMPANY`

## First-Pass Metrics

The first analysis view should expose:

- invoice identity fields
- vendor identity fields
- company identity fields
- one-row invoice-level aggregates from detail tables

Recommended metrics:

- `distrib_line_count`
- `payment_line_count`
- `maaocdtl_line_count`
- `mainvdtl_line_count`
- `distrib_amount_total`
- `payment_amount_total`
- `maaocdtl_amount_total`
- `mainvdtl_amount_total`
- `latest_check_date`
- `latest_match_or_distrib_date`

## First-Pass Output Columns

Recommended output groups:

### Invoice identity

- `COMPANY`
- `VENDOR`
- `PAY-VENDOR`
- `INVOICE`
- `SUFFIX`
- `OBJ-ID`
- `PO-NUMBER`
- `PO-RELEASE`
- `PO-CODE`
- `LOCATION`

### Vendor context

- `VENDOR-GROUP`
- `INVOICE-GROUP`
- `REMIT-TO-CODE`
- `VEN-CLASS`
- `VENDOR-STATUS`
- `VENDOR-VNAME`

### Company context

- `company_name`
- `company_pay_group`
- `company_tax_code`
- `company_cash_code`

### Aggregated AP measures

- `distrib_line_count`
- `distrib_amount_total`
- `payment_line_count`
- `payment_amount_total`
- `maaocdtl_line_count`
- `maaocdtl_amount_total`
- `mainvdtl_line_count`
- `mainvdtl_amount_total`
- `latest_payment_check_date`

## Index Recommendations

These are the first-wave synthesis indexes for the AP family:

- `Apinvoice (VENDOR, INVOICE, SUFFIX, COMPANY)`
- `Apdistrib (VENDOR, INVOICE, SUFFIX, COMPANY)`
- `Appayment (VENDOR, INVOICE, SUFFIX, COMPANY)`
- `Maaocdtl (VENDOR, INVOICE, SUFFIX, SEQ-NBR, ITEM, COMPANY)`
- `Mainvdtl (VENDOR, INVOICE, SUFFIX, PO-NUMBER, LINE-NBR, SEQ-NBR, ITEM, COMPANY)`
- `Apvenmast (VENDOR, VENDOR-GROUP)`
- `Apvenclass (VEN-CLASS, VENDOR-GROUP)`
- `Apvenloc (VENDOR, VENDOR-GROUP, LOCATION-CODE)`
- `Apvenaddr (VENDOR, VENDOR-GROUP, LOCATION-CODE, EFFECTIVE-DATE)`
- `Apcompany (COMPANY)`

These already align with [sql/14_create_zen_analysis_indexes.sql](/c:/PCR/repos/pcr-etl-framework/sql/14_create_zen_analysis_indexes.sql).

## Known Risks

- `INVOICE` should be treated carefully when duplicate integrity matters.
- `Apvenloc` and `Apvenaddr` may create row multiplication if joined directly without additional tie-breaking logic.
- `Mainvdtl` is currently the only validated INFOR table in Covenant with a live duplicate signal and should stay on the watchlist.
- Some amount fields differ by semantic meaning across tables. Totals should be labeled carefully rather than blended too early.

## Delivery Order

1. Materialize AP-family synthesis indexes in the active final-layer schema.
2. Create a narrow invoice synthesis view with aggregated detail subqueries.
3. Validate row counts against `Apinvoice`.
4. Add optional PO/receiving sidecars only after the narrow AP view is stable.
