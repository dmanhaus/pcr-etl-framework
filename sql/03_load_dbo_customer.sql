IF OBJECT_ID('dbo.Customer', 'U') IS NOT NULL
    DROP TABLE dbo.Customer;

SELECT
    CustomerID,
    FullName,
    City,
    CAST(LoadDate AS DATE) AS LoadDate
INTO dbo.Customer
FROM stg.Customer;