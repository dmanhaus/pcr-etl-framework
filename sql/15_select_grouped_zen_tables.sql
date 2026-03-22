/*
  Convenience query set for the current Lawson/INFOR model loaded in the
  UofM_Sparrow database. This is an ERP-model inspection script, not a
  cross-ERP universal query surface.
*/

USE UofM_Sparrow;
GO

/* AP company and control */
SELECT * FROM UofM_Sparrow.zen.Apcompany;
GO

/* AP vendor master and reference */
SELECT * FROM UofM_Sparrow.zen.Apvenmast;
GO
SELECT * FROM UofM_Sparrow.zen.Apvenloc;
GO
SELECT * FROM UofM_Sparrow.zen.Apvenaddr;
GO
SELECT * FROM UofM_Sparrow.zen.Apvenclass;
GO

/* AP invoice lifecycle */
SELECT * FROM UofM_Sparrow.zen.Apinvoice;
GO
SELECT * FROM UofM_Sparrow.zen.Apdistrib;
GO
SELECT * FROM UofM_Sparrow.zen.Appayment;
GO

/* Matching / AP-to-PO bridge */
SELECT * FROM UofM_Sparrow.zen.Maaocdtl;
GO
SELECT * FROM UofM_Sparrow.zen.Mainvdtl;
GO

/* PO vendor and sourcing master */
SELECT * FROM UofM_Sparrow.zen.Povendor;
GO
SELECT * FROM UofM_Sparrow.zen.Poitemven;
GO

/* Purchasing agreements */
SELECT * FROM UofM_Sparrow.zen.Povagrmthd;
GO
SELECT * FROM UofM_Sparrow.zen.Povagrmtln;
GO

/* Item master and inventory dimensions */
SELECT * FROM UofM_Sparrow.zen.Itemmast;
GO
SELECT * FROM UofM_Sparrow.zen.Itemloc;
GO

/* Purchase order and receiving execution */
SELECT * FROM UofM_Sparrow.zen.Purchorder;
GO
SELECT * FROM UofM_Sparrow.zen.Poreceive;
GO
SELECT * FROM UofM_Sparrow.zen.Porecline;
GO
SELECT * FROM UofM_Sparrow.zen.Poaocdtl;
GO

/* Returns and purchasing communications */
SELECT * FROM UofM_Sparrow.zen.Poreturnhd;
GO
SELECT * FROM UofM_Sparrow.zen.Poreturnln;
GO
SELECT * FROM UofM_Sparrow.zen.Pomessage;
GO

/* Cash / disbursement sidecars */
SELECT * FROM UofM_Sparrow.zen.Cbcheck;
GO
SELECT * FROM UofM_Sparrow.zen.Cbtrans;
GO
