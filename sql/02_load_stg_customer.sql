IF OBJECT_ID('stg.Customer', 'U') IS NOT NULL
    DROP TABLE stg.Customer;

CREATE TABLE stg.Customer (
    CustomerID INT NULL,
    FullName NVARCHAR(100) NULL,
    City NVARCHAR(100) NULL,
    LoadDate DATE NULL
);

INSERT INTO stg.Customer (CustomerID, FullName, City, LoadDate)
SELECT
    CAST(CustomerID AS INT) AS CustomerID,
    FullName,
    City,
    CAST(CAST(LoadDate AS DATETIME) AS DATE) AS LoadDate
FROM raw.Customer;
