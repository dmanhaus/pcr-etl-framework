IF OBJECT_ID('stg.Customer', 'U') IS NOT NULL
    DROP TABLE stg.Customer;

CREATE TABLE stg.Customer (
    CustomerID INT NOT NULL,
    FullName NVARCHAR(100) NOT NULL,
    City NVARCHAR(100) NULL,
    LoadDate DATE NOT NULL
);