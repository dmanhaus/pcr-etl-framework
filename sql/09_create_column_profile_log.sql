IF OBJECT_ID('audit.ColumnProfileLog', 'U') IS NOT NULL
    DROP TABLE audit.ColumnProfileLog;

CREATE TABLE audit.ColumnProfileLog (
    RunID VARCHAR(50) NOT NULL,
    PipelineName VARCHAR(100) NOT NULL,
    TableName VARCHAR(200) NOT NULL,
    SourceFile VARCHAR(4000) NULL,
    SourceFolderPath VARCHAR(4000) NULL,
    CountStage VARCHAR(50) NOT NULL,
    OrdinalPosition INT NULL,
    ColumnName VARCHAR(200) NOT NULL,
    MinimumNonNullValue NVARCHAR(4000) NULL,
    MaximumNonNullValue NVARCHAR(4000) NULL,
    MaxStringLength INT NULL,
    BlankRowCount INT NOT NULL,
    NonNullRowCount INT NOT NULL,
    NullableFlag BIT NOT NULL,
    Nullability VARCHAR(10) NOT NULL,
    RecommendedSqlType VARCHAR(100) NULL,
    DefinedSqlType VARCHAR(100) NOT NULL,
    MinMaxValueTypeMismatchFlag BIT NOT NULL
        CONSTRAINT DF_ColumnProfileLog_MinMaxValueTypeMismatchFlag DEFAULT (0),
    CapturedAt DATETIME2 NOT NULL,
    AutoId BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY
);

CREATE UNIQUE INDEX UX_audit_ColumnProfileLog_AutoId
    ON audit.ColumnProfileLog (AutoId);
