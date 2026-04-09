/*
Purpose:
  Create a first-pass INFOR AP synthesis view anchored on zen.Apinvoice.

Design notes:
  - Keep one row per invoice hub key.
  - Aggregate many-side tables before joining to avoid row explosion.
  - This is intentionally narrow and additive. Do not turn it into a full denormalized
    warehouse object in the first iteration.
  - The current join design is optimized for analysis and exploration, not strict OLTP
    referential enforcement.
*/

CREATE OR ALTER VIEW zen.vw_ApinvoiceSynthesis
AS
WITH apdistrib_agg AS (
    SELECT
        [COMPANY],
        [VENDOR],
        [INVOICE],
        [SUFFIX],
        COUNT(*) AS distrib_line_count
    FROM zen.Apdistrib
    GROUP BY
        [COMPANY],
        [VENDOR],
        [INVOICE],
        [SUFFIX]
),
appayment_agg AS (
    SELECT
        [COMPANY],
        [VENDOR],
        [INVOICE],
        [SUFFIX],
        COUNT(*) AS payment_line_count,
        MAX([CHECK-DATE]) AS latest_payment_check_date
    FROM zen.Appayment
    GROUP BY
        [COMPANY],
        [VENDOR],
        [INVOICE],
        [SUFFIX]
),
maaocdtl_agg AS (
    SELECT
        [COMPANY],
        [VENDOR],
        [INVOICE],
        [SUFFIX],
        COUNT(*) AS maaocdtl_line_count
    FROM zen.Maaocdtl
    GROUP BY
        [COMPANY],
        [VENDOR],
        [INVOICE],
        [SUFFIX]
),
mainvdtl_agg AS (
    SELECT
        [COMPANY],
        [VENDOR],
        [INVOICE],
        [SUFFIX],
        COUNT(*) AS mainvdtl_line_count,
        MAX([DISTRIB-DATE]) AS latest_mainvdtl_distrib_date
    FROM zen.Mainvdtl
    GROUP BY
        [COMPANY],
        [VENDOR],
        [INVOICE],
        [SUFFIX]
)
SELECT
    i.[COMPANY],
    i.[VENDOR],
    i.[PAY-VENDOR],
    i.[INVOICE],
    i.[SUFFIX],
    i.[OBJ-ID],
    i.[PO-NUMBER],
    i.[PO-RELEASE],
    i.[PO-CODE],
    i.[LOCATION],
    i.[VENDOR-GROUP],
    i.[INVOICE-GROUP],
    i.[REMIT-TO-CODE],
    vm.[VEN-CLASS],
    vm.[VENDOR-STATUS],
    vl.[VENDOR-VNAME],
    ac.[NAME] AS company_name,
    ac.[PAY-GROUP] AS company_pay_group,
    ac.[TAX-CODE] AS company_tax_code,
    ac.[CASH-CODE] AS company_cash_code,
    ISNULL(d.distrib_line_count, 0) AS distrib_line_count,
    ISNULL(p.payment_line_count, 0) AS payment_line_count,
    ISNULL(m.maaocdtl_line_count, 0) AS maaocdtl_line_count,
    ISNULL(md.mainvdtl_line_count, 0) AS mainvdtl_line_count,
    p.latest_payment_check_date,
    md.latest_mainvdtl_distrib_date
FROM zen.Apinvoice i
LEFT JOIN apdistrib_agg d
    ON d.[COMPANY] = i.[COMPANY]
   AND d.[VENDOR] = i.[VENDOR]
   AND d.[INVOICE] = i.[INVOICE]
   AND d.[SUFFIX] = i.[SUFFIX]
LEFT JOIN appayment_agg p
    ON p.[COMPANY] = i.[COMPANY]
   AND p.[VENDOR] = i.[VENDOR]
   AND p.[INVOICE] = i.[INVOICE]
   AND p.[SUFFIX] = i.[SUFFIX]
LEFT JOIN maaocdtl_agg m
    ON m.[COMPANY] = i.[COMPANY]
   AND m.[VENDOR] = i.[VENDOR]
   AND m.[INVOICE] = i.[INVOICE]
   AND m.[SUFFIX] = i.[SUFFIX]
LEFT JOIN mainvdtl_agg md
    ON md.[COMPANY] = i.[COMPANY]
   AND md.[VENDOR] = i.[VENDOR]
   AND md.[INVOICE] = i.[INVOICE]
   AND md.[SUFFIX] = i.[SUFFIX]
LEFT JOIN zen.Apvenmast vm
    ON vm.[VENDOR] = i.[VENDOR]
   AND vm.[VENDOR-GROUP] = i.[VENDOR-GROUP]
LEFT JOIN zen.Apvenloc vl
    ON vl.[VENDOR] = i.[VENDOR]
   AND vl.[VENDOR-GROUP] = i.[VENDOR-GROUP]
LEFT JOIN zen.Apcompany ac
    ON ac.[COMPANY] = i.[COMPANY];
