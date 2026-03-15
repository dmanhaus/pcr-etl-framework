-- Add UNIQUE constraint on RunID to prevent duplicate audit entries
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = 'UX_PipelineRunLog_RunID'
      AND object_id = OBJECT_ID('audit.PipelineRunLog')
)
BEGIN
    ALTER TABLE audit.PipelineRunLog
        ADD CONSTRAINT UX_PipelineRunLog_RunID UNIQUE (RunID);
END;

-- Add index on RunID for fast lookups (covered by the UNIQUE constraint above,
-- but made explicit here for documentation purposes)

-- Widen row count columns from INT to BIGINT to avoid overflow on large tables
IF EXISTS (
    SELECT 1 FROM sys.columns
    WHERE object_id = OBJECT_ID('audit.PipelineRunLog')
      AND name = 'SourceRowCount'
      AND system_type_id = TYPE_ID('int')
)
BEGIN
    ALTER TABLE audit.PipelineRunLog
        ALTER COLUMN SourceRowCount BIGINT NULL;
END;

IF EXISTS (
    SELECT 1 FROM sys.columns
    WHERE object_id = OBJECT_ID('audit.PipelineRunLog')
      AND name = 'TargetRowCount'
      AND system_type_id = TYPE_ID('int')
)
BEGIN
    ALTER TABLE audit.PipelineRunLog
        ALTER COLUMN TargetRowCount BIGINT NULL;
END;

-- Widen ErrorMessage to prevent truncation of long stack traces
IF EXISTS (
    SELECT 1 FROM sys.columns
    WHERE object_id = OBJECT_ID('audit.PipelineRunLog')
      AND name = 'ErrorMessage'
      AND max_length <> -1  -- -1 means MAX (NVARCHAR(MAX) / VARCHAR(MAX))
)
BEGIN
    ALTER TABLE audit.PipelineRunLog
        ALTER COLUMN ErrorMessage NVARCHAR(MAX) NULL;
END;
