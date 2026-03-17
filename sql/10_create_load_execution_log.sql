IF OBJECT_ID('audit.LoadExecutionLog', 'U') IS NOT NULL
    DROP TABLE audit.LoadExecutionLog;

CREATE TABLE audit.LoadExecutionLog (
    LoadExecutionLogID INT IDENTITY(1,1) PRIMARY KEY,
    RunID VARCHAR(50) NULL,
    PipelineName VARCHAR(100) NULL,
    TableName VARCHAR(200) NOT NULL,
    SourceFile VARCHAR(4000) NULL,
    LoadMethod VARCHAR(50) NOT NULL,
    LoadStatus VARCHAR(50) NOT NULL,
    ChunkRowCount INT NOT NULL,
    StartedAt DATETIME2 NOT NULL,
    FinishedAt DATETIME2 NOT NULL,
    DurationMs INT NOT NULL,
    ServerName VARCHAR(255) NULL,
    ExecutablePath VARCHAR(4000) NULL,
    ExitCode INT NULL,
    DetailMessage NVARCHAR(4000) NULL,
    BcpErrorRowCount INT NULL,
    BcpErrorSummary NVARCHAR(4000) NULL,
    StdOut NVARCHAR(4000) NULL,
    StdErr NVARCHAR(4000) NULL
);
