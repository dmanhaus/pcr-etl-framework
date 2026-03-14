IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'zen')
BEGIN
    EXEC('CREATE SCHEMA zen')
END;
