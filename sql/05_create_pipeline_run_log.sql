IF OBJECT_ID('audit.PipelineRunLog', 'U') IS NOT NULL
    DROP TABLE audit.PipelineRunLog;

CREATE TABLE audit.PipelineRunLog (
    PipelineRunID INT IDENTITY(1,1) PRIMARY KEY,
    RunID VARCHAR(50) NOT NULL,
    PipelineName VARCHAR(100) NOT NULL,
    StartTime DATETIME2 NOT NULL,
    EndTime DATETIME2 NULL,
    Status VARCHAR(20) NOT NULL,
    SourceTable VARCHAR(200) NULL,
    TargetTable VARCHAR(200) NULL,
    SourceRowCount INT NULL,
    TargetRowCount INT NULL,
    ErrorMessage VARCHAR(4000) NULL
);
