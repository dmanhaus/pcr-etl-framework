TRUNCATE TABLE stg.Customer;

INSERT INTO stg.Customer (CustomerID, FullName, City, LoadDate)
SELECT
    CustomerID,
    FullName,
    City,
    LoadDate
FROM raw.CustomerRaw;