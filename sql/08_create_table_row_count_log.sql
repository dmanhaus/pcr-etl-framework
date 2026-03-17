IF OBJECT_ID('audit.TableRowCountLog', 'U') IS NOT NULL
    DROP TABLE audit.TableRowCountLog;

CREATE TABLE audit.TableRowCountLog (
    TableRowCountLogID INT IDENTITY(1,1) PRIMARY KEY,
    RunID VARCHAR(50) NOT NULL,
    PipelineName VARCHAR(100) NOT NULL,
    TableName VARCHAR(200) NOT NULL,
    SourceFile VARCHAR(4000) NULL,
    SourceFolderPath VARCHAR(4000) NULL,
    CountStage VARCHAR(50) NOT NULL,
    ProperRowCount INT NOT NULL,
    MalformedRowCount INT NOT NULL,
    CapturedAt DATETIME2 NOT NULL
);
