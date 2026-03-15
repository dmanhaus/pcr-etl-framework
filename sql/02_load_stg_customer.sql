TRUNCATE TABLE stg.Customer;

INSERT INTO stg.Customer (CustomerID, FullName, City, LoadDate)
SELECT
    CAST(CustomerID AS INT) AS CustomerID,
    FullName,
    City,
    CAST(CAST(LoadDate AS DATETIME) AS DATE) AS LoadDate
FROM raw.Customer;
