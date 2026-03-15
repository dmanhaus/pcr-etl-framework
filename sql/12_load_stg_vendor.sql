IF OBJECT_ID('stg.Vendor', 'U') IS NOT NULL
    DROP TABLE stg.Vendor;

CREATE TABLE stg.Vendor (
    VendorID INT NULL,
    VendorName NVARCHAR(100) NULL,
    City NVARCHAR(100) NULL,
    LoadDate DATE NULL
);

INSERT INTO stg.Vendor (VendorID, VendorName, City, LoadDate)
SELECT
    CAST(VendorID AS INT) AS VendorID,
    VendorName,
    City,
    CAST(CAST(LoadDate AS DATETIME) AS DATE) AS LoadDate
FROM raw.Vendor;
