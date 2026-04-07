/*
Create a ZenBox stored procedure that dynamically truncates all existing
tables in the raw and stg schemas for a target database.

Run in sqlcmd / SSMS:
    USE ZenBox;
    :r .\sql\19_create_zenbox_truncate_raw_stg_proc.sql

Examples:
    EXEC dbo.usp_truncate_raw_stg_tables @TargetDatabase = N'McLaren', @PreviewOnly = 1;
    EXEC dbo.usp_truncate_raw_stg_tables @TargetDatabase = N'McLaren', @PreviewOnly = 0;
    EXEC dbo.usp_truncate_raw_stg_tables @TargetDatabase = N'UofM_Sparrow', @PreviewOnly = 0;
*/

USE ZenBox;
GO

CREATE OR ALTER PROCEDURE dbo.usp_truncate_raw_stg_tables
    @TargetDatabase SYSNAME,
    @PreviewOnly BIT = 1
AS
BEGIN
    SET NOCOUNT ON;

    IF NULLIF(LTRIM(RTRIM(@TargetDatabase)), N'') IS NULL
    BEGIN
        THROW 50010, 'Target database name is required.', 1;
    END;

    IF DB_ID(@TargetDatabase) IS NULL
    BEGIN
        THROW 50011, 'Target database does not exist.', 1;
    END;

    CREATE TABLE #tables_to_truncate
    (
        execution_order INT NOT NULL,
        schema_name SYSNAME NOT NULL,
        table_name SYSNAME NOT NULL
    );

    DECLARE @discovery_sql NVARCHAR(MAX);

    SET @discovery_sql = N'
        INSERT INTO #tables_to_truncate (execution_order, schema_name, table_name)
        SELECT
            CASE s.name
                WHEN N''stg'' THEN 1
                WHEN N''raw'' THEN 2
            END AS execution_order,
            s.name AS schema_name,
            t.name AS table_name
        FROM ' + QUOTENAME(@TargetDatabase) + N'.sys.tables AS t
        INNER JOIN ' + QUOTENAME(@TargetDatabase) + N'.sys.schemas AS s
            ON s.schema_id = t.schema_id
        WHERE s.name IN (N''stg'', N''raw'')
        ORDER BY
            CASE s.name
                WHEN N''stg'' THEN 1
                WHEN N''raw'' THEN 2
            END,
            t.name;';

    EXEC sys.sp_executesql @discovery_sql;

    IF NOT EXISTS (SELECT 1 FROM #tables_to_truncate)
    BEGIN
        PRINT N'No raw or stg tables were found in ' + QUOTENAME(@TargetDatabase) + N'.';
        RETURN;
    END;

    IF @PreviewOnly = 1
    BEGIN
        SELECT
            execution_order,
            schema_name,
            table_name,
            QUOTENAME(@TargetDatabase) + N'.' + QUOTENAME(schema_name) + N'.' + QUOTENAME(table_name) AS truncate_target
        FROM #tables_to_truncate
        ORDER BY execution_order, schema_name, table_name;

        PRINT N'Preview only. No tables were truncated.';
        RETURN;
    END;

    DECLARE
        @schema_name SYSNAME,
        @table_name SYSNAME,
        @qualified_table NVARCHAR(776),
        @truncate_sql NVARCHAR(MAX);

    DECLARE truncate_cursor CURSOR LOCAL FAST_FORWARD FOR
    SELECT
        schema_name,
        table_name
    FROM #tables_to_truncate
    ORDER BY execution_order, schema_name, table_name;

    OPEN truncate_cursor;

    FETCH NEXT FROM truncate_cursor INTO @schema_name, @table_name;

    WHILE @@FETCH_STATUS = 0
    BEGIN
        SET @qualified_table =
            QUOTENAME(@TargetDatabase) + N'.' +
            QUOTENAME(@schema_name) + N'.' +
            QUOTENAME(@table_name);

        PRINT N'Truncating ' + @qualified_table;

        SET @truncate_sql = N'TRUNCATE TABLE ' + @qualified_table + N';';
        EXEC sys.sp_executesql @truncate_sql;

        FETCH NEXT FROM truncate_cursor INTO @schema_name, @table_name;
    END;

    CLOSE truncate_cursor;
    DEALLOCATE truncate_cursor;

    PRINT N'Completed raw/stg truncate pass for ' + QUOTENAME(@TargetDatabase) + N'.';
END;
GO
