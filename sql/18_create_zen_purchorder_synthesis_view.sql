/*
Purpose:
  Create a first-pass INFOR PO synthesis view anchored on zen.Purchorder.

Design notes:
  - Keep one row per purchase order hub key.
  - Aggregate many-side tables before joining to avoid row explosion.
  - This is intentionally narrow and additive. Do not turn it into a full denormalized
    warehouse object in the first iteration.
  - Agreement-line data is intentionally excluded because Covenant currently has a
    structural anomaly in Povagmtln.
*/

CREATE OR ALTER VIEW zen.vw_PurchorderSynthesis
AS
WITH poline_agg AS (
    SELECT
        [COMPANY],
        [PO-NUMBER],
        [PO-RELEASE],
        COUNT(*) AS poline_line_count,
        COUNT(DISTINCT [ITEM]) AS distinct_item_count
    FROM zen.Poline
    GROUP BY
        [COMPANY],
        [PO-NUMBER],
        [PO-RELEASE]
),
poreceive_agg AS (
    SELECT
        [COMPANY],
        [PO-NUMBER],
        [PO-RELEASE],
        COUNT(*) AS receipt_header_count,
        MAX([REC-NUMBER]) AS latest_receipt_number,
        MAX([INVOICE]) AS latest_receipt_invoice
    FROM zen.Poreceive
    GROUP BY
        [COMPANY],
        [PO-NUMBER],
        [PO-RELEASE]
),
porecline_agg AS (
    SELECT
        [COMPANY],
        [PO-NUMBER],
        [PO-RELEASE],
        COUNT(*) AS receipt_line_count
    FROM zen.Porecline
    GROUP BY
        [COMPANY],
        [PO-NUMBER],
        [PO-RELEASE]
),
poaocdtl_agg AS (
    SELECT
        [COMPANY],
        [PO-NUMBER],
        [PO-RELEASE],
        COUNT(*) AS poaocdtl_line_count
    FROM zen.Poaocdtl
    GROUP BY
        [COMPANY],
        [PO-NUMBER],
        [PO-RELEASE]
),
poitemven_agg AS (
    SELECT
        l.[COMPANY],
        l.[PO-NUMBER],
        l.[PO-RELEASE],
        COUNT(DISTINCT piv.[ITEM]) AS poitemven_item_count
    FROM zen.Poline l
    INNER JOIN zen.Poitemven piv
        ON piv.[VENDOR] = l.[VENDOR]
       AND piv.[ITEM] = l.[ITEM]
    GROUP BY
        l.[COMPANY],
        l.[PO-NUMBER],
        l.[PO-RELEASE]
),
povagrmthd_agg AS (
    SELECT
        [VENDOR],
        [PO-NUMBER],
        [PO-CODE],
        MAX([VEN-AGRMT-REF]) AS ven_agrmt_ref,
        MAX([PROCURE-GROUP]) AS procure_group,
        MAX([REQ-COMPANY]) AS req_company,
        MAX([REQ-LOCATION]) AS req_location
    FROM zen.Povagrmthd
    GROUP BY
        [VENDOR],
        [PO-NUMBER],
        [PO-CODE]
)
SELECT
    p.[COMPANY],
    p.[PO-NUMBER],
    p.[PO-RELEASE],
    p.[VENDOR],
    p.[LOCATION],
    p.[PO-CODE],
    p.[PO-OBJ-ID],
    p.[RETURN-NUMBER],
    pv.[VENDOR-CONTCT],
    pv.[BUYER-CODE],
    pv.[EDI-NUMBER],
    pv.[REV-EDI-NUMBER],
    ag.ven_agrmt_ref,
    ag.procure_group,
    ag.req_company,
    ag.req_location,
    ISNULL(pl.poline_line_count, 0) AS poline_line_count,
    ISNULL(pl.distinct_item_count, 0) AS distinct_item_count,
    ISNULL(pr.receipt_header_count, 0) AS receipt_header_count,
    ISNULL(prl.receipt_line_count, 0) AS receipt_line_count,
    ISNULL(pa.poaocdtl_line_count, 0) AS poaocdtl_line_count,
    ISNULL(piv.poitemven_item_count, 0) AS poitemven_item_count,
    pr.latest_receipt_number,
    pr.latest_receipt_invoice
FROM zen.Purchorder p
LEFT JOIN poline_agg pl
    ON pl.[COMPANY] = p.[COMPANY]
   AND pl.[PO-NUMBER] = p.[PO-NUMBER]
   AND pl.[PO-RELEASE] = p.[PO-RELEASE]
LEFT JOIN poreceive_agg pr
    ON pr.[COMPANY] = p.[COMPANY]
   AND pr.[PO-NUMBER] = p.[PO-NUMBER]
   AND pr.[PO-RELEASE] = p.[PO-RELEASE]
LEFT JOIN porecline_agg prl
    ON prl.[COMPANY] = p.[COMPANY]
   AND prl.[PO-NUMBER] = p.[PO-NUMBER]
   AND prl.[PO-RELEASE] = p.[PO-RELEASE]
LEFT JOIN poaocdtl_agg pa
    ON pa.[COMPANY] = p.[COMPANY]
   AND pa.[PO-NUMBER] = p.[PO-NUMBER]
   AND pa.[PO-RELEASE] = p.[PO-RELEASE]
LEFT JOIN poitemven_agg piv
    ON piv.[COMPANY] = p.[COMPANY]
   AND piv.[PO-NUMBER] = p.[PO-NUMBER]
   AND piv.[PO-RELEASE] = p.[PO-RELEASE]
LEFT JOIN povagrmthd_agg ag
    ON ag.[VENDOR] = p.[VENDOR]
   AND ag.[PO-NUMBER] = p.[PO-NUMBER]
   AND ag.[PO-CODE] = p.[PO-CODE]
LEFT JOIN zen.Povendor pv
    ON pv.[VENDOR] = p.[VENDOR];
