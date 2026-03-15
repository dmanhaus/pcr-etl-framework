IF OBJECT_ID('zen.Vendor', 'U') IS NOT NULL
    DROP TABLE zen.Vendor;

SELECT
    VendorID,
    VendorName,
    City,
    CAST(LoadDate AS DATE) AS LoadDate
INTO zen.Vendor
FROM stg.Vendor;
