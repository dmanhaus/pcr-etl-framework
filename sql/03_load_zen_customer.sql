IF OBJECT_ID('zen.Customer', 'U') IS NOT NULL
    DROP TABLE zen.Customer;

SELECT
    CustomerID,
    FullName,
    City,
    CAST(LoadDate AS DATE) AS LoadDate
INTO zen.Customer
FROM stg.Customer;
