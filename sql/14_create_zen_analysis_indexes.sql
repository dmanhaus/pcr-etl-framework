/*
Purpose:
  Add nonclustered indexes to zen.* tables so they can be joined together efficiently
  for analysis and downstream synthesis into a denormalized reporting table.

Design notes:
  - These are join/performance indexes, not foreign key constraints.
  - We intentionally avoid hard FK enforcement because zen loads are append-first,
    dup-out is a separate HITL process, and some relationships are temporal or
    many-to-many.
  - Column order below is intentionally analysis-first, favoring likely business
    join predicates (for example VENDOR, INVOICE, ITEM) over dup-out keys.
*/

/* =========================
   Vendor / Company / Item
   ========================= */

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Apcompany_Company' AND object_id = OBJECT_ID('zen.Apcompany'))
    DROP INDEX IX_zen_Apcompany_Company ON zen.Apcompany;
CREATE NONCLUSTERED INDEX IX_zen_Apcompany_Company
ON zen.Apcompany ([COMPANY])
INCLUDE ([VENDOR-GROUP], [DEFAULT-REF], [PAY-GROUP], [TAX-CODE], [DIST-CODE], [CASH-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Apvenclass_VendorGroupVenClass' AND object_id = OBJECT_ID('zen.Apvenclass'))
    DROP INDEX IX_zen_Apvenclass_VendorGroupVenClass ON zen.Apvenclass;
CREATE NONCLUSTERED INDEX IX_zen_Apvenclass_VendorGroupVenClass
ON zen.Apvenclass ([VEN-CLASS], [VENDOR-GROUP])
INCLUDE ([DESCRIPTION], [RULE-GROUP], [TAX-CODE], [DIST-CODE], [CASH-CODE], [INCOME-CODE], [CURRENCY-CODE], [ZERO-PMT-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Apvenmast_Vendor' AND object_id = OBJECT_ID('zen.Apvenmast'))
    DROP INDEX IX_zen_Apvenmast_Vendor ON zen.Apvenmast;
CREATE NONCLUSTERED INDEX IX_zen_Apvenmast_Vendor
ON zen.Apvenmast ([VENDOR], [VENDOR-GROUP])
INCLUDE ([VEN-CLASS], [PAY-VENDOR], [VENDOR-STATUS], [INVOICE-GROUP], [REMIT-TO-CODE], [TAX-CODE], [CASH-CODE], [TERM-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Apvenloc_VendorLocation' AND object_id = OBJECT_ID('zen.Apvenloc'))
    DROP INDEX IX_zen_Apvenloc_VendorLocation ON zen.Apvenloc;
CREATE NONCLUSTERED INDEX IX_zen_Apvenloc_VendorLocation
ON zen.Apvenloc ([VENDOR], [VENDOR-GROUP], [LOCATION-CODE])
INCLUDE ([VENDOR-VNAME], [VENDOR-CONTCT], [INVOICE-GROUP], [TAX-CODE], [TERM-CODE], [CASH-CODE], [BANK-CODE], [REMIT-TO-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Apvenaddr_VendorLocationEffectiveDate' AND object_id = OBJECT_ID('zen.Apvenaddr'))
    DROP INDEX IX_zen_Apvenaddr_VendorLocationEffectiveDate ON zen.Apvenaddr;
CREATE NONCLUSTERED INDEX IX_zen_Apvenaddr_VendorLocationEffectiveDate
ON zen.Apvenaddr ([VENDOR], [VENDOR-GROUP], [LOCATION-CODE], [EFFECTIVE-DATE])
INCLUDE ([ADDR1], [ADDR2], [ADDR3], [CITY-ADDR5], [STATE-PROV], [POSTAL-CODE], [COUNTRY-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Povendor_Vendor' AND object_id = OBJECT_ID('zen.Povendor'))
    DROP INDEX IX_zen_Povendor_Vendor ON zen.Povendor;
CREATE NONCLUSTERED INDEX IX_zen_Povendor_Vendor
ON zen.Povendor ([VENDOR], [VENDOR-GROUP])
INCLUDE ([BUYER-CODE], [PO-CODE], [EDI-NUMBER], [REV-EDI-NUMBER], [VENDOR-CONTCT]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Itemmast_Item' AND object_id = OBJECT_ID('zen.Itemmast'))
    DROP INDEX IX_zen_Itemmast_Item ON zen.Itemmast;
CREATE NONCLUSTERED INDEX IX_zen_Itemmast_Item
ON zen.Itemmast ([ITEM])
INCLUDE ([ITEM-GROUP], [MANUF-NBR], [DESCRIPTION], [ICCLASS], [REPLACE-ITEM], [CTW-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Itemloc_CompanyLocationItem' AND object_id = OBJECT_ID('zen.Itemloc'))
    DROP INDEX IX_zen_Itemloc_CompanyLocationItem ON zen.Itemloc;
CREATE NONCLUSTERED INDEX IX_zen_Itemloc_CompanyLocationItem
ON zen.Itemloc ([ITEM], [LOCATION], [COMPANY])
INCLUDE ([UOM], [BUYER-CODE], [MANUF-CODE], [STORAGE-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Poitemven_ItemVendor' AND object_id = OBJECT_ID('zen.Poitemven'))
    DROP INDEX IX_zen_Poitemven_ItemVendor ON zen.Poitemven;
CREATE NONCLUSTERED INDEX IX_zen_Poitemven_ItemVendor
ON zen.Poitemven ([VENDOR], [ITEM])
INCLUDE ([PROCURE-GROUP], [VEN-ITEM], [VBUY-UOM], [MANUF-CODE], [MANUF-NBR], [DEFAULT-FLG]);

/* =========================
   AP invoice synthesis hub
   ========================= */

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Apinvoice_InvoiceHub' AND object_id = OBJECT_ID('zen.Apinvoice'))
    DROP INDEX IX_zen_Apinvoice_InvoiceHub ON zen.Apinvoice;
CREATE NONCLUSTERED INDEX IX_zen_Apinvoice_InvoiceHub
ON zen.Apinvoice ([VENDOR], [INVOICE], [SUFFIX], [COMPANY])
INCLUDE ([OBJ-ID], [PAY-VENDOR], [PO-NUMBER], [PO-RELEASE], [PO-CODE], [LOCATION], [VENDOR-GROUP], [INVOICE-GROUP], [REMIT-TO-CODE], [MATCH-OBJ-ID]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Apdistrib_InvoiceHub' AND object_id = OBJECT_ID('zen.Apdistrib'))
    DROP INDEX IX_zen_Apdistrib_InvoiceHub ON zen.Apdistrib;
CREATE NONCLUSTERED INDEX IX_zen_Apdistrib_InvoiceHub
ON zen.Apdistrib ([VENDOR], [INVOICE], [SUFFIX], [COMPANY])
INCLUDE ([API-OBJ-ID], [DIST-SEQ-NBR], [PO-NUMBER], [PO-RELEASE], [PO-CODE], [DIST-COMPANY]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Appayment_InvoiceHub' AND object_id = OBJECT_ID('zen.Appayment'))
    DROP INDEX IX_zen_Appayment_InvoiceHub ON zen.Appayment;
CREATE NONCLUSTERED INDEX IX_zen_Appayment_InvoiceHub
ON zen.Appayment ([VENDOR], [INVOICE], [SUFFIX], [COMPANY])
INCLUDE ([PAY-VENDOR], [PAY-COMPANY], [SEQ-NBR], [TRANS-NBR], [CHK-SUFFIX], [CHECK-DATE], [CASH-CODE], [BANK-INST-CODE], [PAY-GROUP], [REMIT-TO-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Maaocdtl_InvoiceHub' AND object_id = OBJECT_ID('zen.Maaocdtl'))
    DROP INDEX IX_zen_Maaocdtl_InvoiceHub ON zen.Maaocdtl;
CREATE NONCLUSTERED INDEX IX_zen_Maaocdtl_InvoiceHub
ON zen.Maaocdtl ([VENDOR], [INVOICE], [SUFFIX], [SEQ-NBR], [ITEM], [COMPANY])
INCLUDE ([PO-NUMBER], [LINE-NBR], [AOC-CODE], [LOCATION]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Mainvdtl_InvoiceHub' AND object_id = OBJECT_ID('zen.Mainvdtl'))
    DROP INDEX IX_zen_Mainvdtl_InvoiceHub ON zen.Mainvdtl;
CREATE NONCLUSTERED INDEX IX_zen_Mainvdtl_InvoiceHub
ON zen.Mainvdtl ([VENDOR], [INVOICE], [SUFFIX], [PO-NUMBER], [LINE-NBR], [SEQ-NBR], [ITEM], [COMPANY])
INCLUDE ([PO-RELEASE], [LOCATION], [API-OBJ-ID], [MATCH-DTL-KEY], [MATCH-SEQ-NBR]);

/* =========================
   PO synthesis hub
   ========================= */

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Purchorder_POHub' AND object_id = OBJECT_ID('zen.Purchorder'))
    DROP INDEX IX_zen_Purchorder_POHub ON zen.Purchorder;
CREATE NONCLUSTERED INDEX IX_zen_Purchorder_POHub
ON zen.Purchorder ([VENDOR], [PO-NUMBER], [PO-RELEASE], [LOCATION], [COMPANY])
INCLUDE ([PO-CODE], [PO-OBJ-ID], [RETURN-NUMBER]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Poreceive_POReceiptHub' AND object_id = OBJECT_ID('zen.Poreceive'))
    DROP INDEX IX_zen_Poreceive_POReceiptHub ON zen.Poreceive;
CREATE NONCLUSTERED INDEX IX_zen_Poreceive_POReceiptHub
ON zen.Poreceive ([VENDOR], [INVOICE], [REC-NUMBER], [PO-NUMBER], [PO-RELEASE], [COMPANY])
INCLUDE ([LOCATION], [PO-CODE], [XREF-VENDOR]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Porecline_POReceiptLineHub' AND object_id = OBJECT_ID('zen.Porecline'))
    DROP INDEX IX_zen_Porecline_POReceiptLineHub ON zen.Porecline;
CREATE NONCLUSTERED INDEX IX_zen_Porecline_POReceiptLineHub
ON zen.Porecline ([VENDOR], [INVOICE], [SUFFIX], [REC-NUMBER], [LINE-NBR], [PO-NUMBER], [PO-RELEASE], [PO-LINE-NBR], [ITEM], [COMPANY])
INCLUDE ([LOCATION], [MATCH-DTL-KEY], [MATCH-SEQ-NBR], [MATCH-OBJ-ID], [VEN-ITEM]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Poaocdtl_POHub' AND object_id = OBJECT_ID('zen.Poaocdtl'))
    DROP INDEX IX_zen_Poaocdtl_POHub ON zen.Poaocdtl;
CREATE NONCLUSTERED INDEX IX_zen_Poaocdtl_POHub
ON zen.Poaocdtl ([VENDOR], [PO-NUMBER], [PO-RELEASE], [LINE-NBR], [MATCH-DTL-KEY], [COMPANY])
INCLUDE ([AOC-CODE], [LOCATION], [PO-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Povagrmthd_AgreementHeader' AND object_id = OBJECT_ID('zen.Povagrmthd'))
    DROP INDEX IX_zen_Povagrmthd_AgreementHeader ON zen.Povagrmthd;
CREATE NONCLUSTERED INDEX IX_zen_Povagrmthd_AgreementHeader
ON zen.Povagrmthd ([VENDOR], [VEN-AGRMT-REF], [PROCURE-GROUP])
INCLUDE ([PO-NUMBER], [PO-CODE], [REQ-COMPANY], [REQ-LOCATION]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Povagrmtln_AgreementLine' AND object_id = OBJECT_ID('zen.Povagrmtln'))
    DROP INDEX IX_zen_Povagrmtln_AgreementLine ON zen.Povagrmtln;
CREATE NONCLUSTERED INDEX IX_zen_Povagrmtln_AgreementLine
ON zen.Povagrmtln ([VENDOR], [VEN-AGRMT-REF], [LINE-NBR], [ITEM], [PROCURE-GROUP])
INCLUDE ([VEN-ITEM], [REQ-COMPANY], [REQ-LOCATION]);

/* =========================
   Messaging / returns / cash
   ========================= */

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Pomessage_InvoiceReceiptMessage' AND object_id = OBJECT_ID('zen.Pomessage'))
    DROP INDEX IX_zen_Pomessage_InvoiceReceiptMessage ON zen.Pomessage;
CREATE NONCLUSTERED INDEX IX_zen_Pomessage_InvoiceReceiptMessage
ON zen.Pomessage ([VENDOR], [INVOICE], [SUFFIX], [REC-NUMBER], [PO-NUMBER], [LINE-NBR], [COMPANY])
INCLUDE ([MSG-SEQ], [MSG-DATE], [MSG-TIME], [LOCATION]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Poreturnhd_ReturnHeader' AND object_id = OBJECT_ID('zen.Poreturnhd'))
    DROP INDEX IX_zen_Poreturnhd_ReturnHeader ON zen.Poreturnhd;
CREATE NONCLUSTERED INDEX IX_zen_Poreturnhd_ReturnHeader
ON zen.Poreturnhd ([VENDOR], [RETURN-NUMBER], [COMPANY])
INCLUDE ([RMA-NUMBER], [RET-PO-NUMBER], [RET-PO-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Poreturnln_ReturnLine' AND object_id = OBJECT_ID('zen.Poreturnln'))
    DROP INDEX IX_zen_Poreturnln_ReturnLine ON zen.Poreturnln;
CREATE NONCLUSTERED INDEX IX_zen_Poreturnln_ReturnLine
ON zen.Poreturnln ([VENDOR], [RETURN_NUMBER], [RET_LINE_NBR], [ORIG_PO_NBR], [ORIG_PO_REL], [ORIG_PO_LN_NBR], [REC_NUMBER], [ITEM], [COMPANY])
INCLUDE ([MATCH_DTL_KEY], [RETURN_FRM_LOC], [CREATION_DATE], [AUTHORIZE_DATE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Cbcheck_VendorPayment' AND object_id = OBJECT_ID('zen.Cbcheck'))
    DROP INDEX IX_zen_Cbcheck_VendorPayment ON zen.Cbcheck;
CREATE NONCLUSTERED INDEX IX_zen_Cbcheck_VendorPayment
ON zen.Cbcheck ([PAID-VENDOR], [CHECK-DATE], [TRANS-NBR], [COMPANY])
INCLUDE ([CASH-CODE], [BANK-INST-CODE], [PAY-GROUP], [REMIT-TO-CODE]);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_zen_Cbtrans_VendorCashTxn' AND object_id = OBJECT_ID('zen.Cbtrans'))
    DROP INDEX IX_zen_Cbtrans_VendorCashTxn ON zen.Cbtrans;
CREATE NONCLUSTERED INDEX IX_zen_Cbtrans_VendorCashTxn
ON zen.Cbtrans ([VENDOR], [ISSUE-DATE], [TRANS-NBR], [SUFFIX], [COMPANY])
INCLUDE ([CASH-CODE], [BANK-INST-CODE], [TRANS-IDENT], [PAY-GROUP]);
