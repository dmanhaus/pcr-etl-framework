# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running Pipelines

```bash
python -m src.run_customer_pipeline <PipelineName>
```

`PipelineName` must match a key in `config/pipeline_config.json`. Examples: `Customer`, `Vendor`, `Apcompany`.

## Environment Setup

Requires a `.env` file (not tracked in git) with SQL Server credentials:
```
SQL_SERVER=...
SQL_DATABASE=...
SQL_USERNAME=...
SQL_PASSWORD=...
```

Install dependencies:
```bash
pip install pyodbc python-dotenv
```

## Architecture

This is a metadata-driven ETL framework for SQL Server. All pipeline behavior is driven by `config/pipeline_config.json` — adding a new pipeline requires only a config entry and corresponding SQL files, no code changes.

### Two Pipeline Modes

**Full pipeline (RAW → STG → ZEN):** Used for Customer, Vendor. Has `staging_sql_file` and `target_sql_file` in config.

**Raw-only pipeline (CSV → RAW only):** Used for UMH/ERP master data tables (Apcompany, Povendor, Apvenclass, Apvenloc, Apvenmast). Omit `staging_sql_file` from config to skip staging and zen loads.

### Orchestration Flow (`src/run_customer_pipeline.py`)

1. If `preload_profile` in config: validate CSV structure, then load CSV → raw table
2. If no `staging_sql_file`: mark SUCCESS and exit (raw-only mode)
3. Otherwise: run staging SQL (raw → stg), validate row counts, run target SQL (stg → zen)
4. Audit every run in `audit.PipelineRunLog`

### Core Modules

- **`src/csv_loader.py`** — Batched CSV→raw table loader (5000 rows/batch). Truncates before load. Validates schema drift (raises `RuntimeError` if raw table columns don't match expected). Normalizes whitespace and converts empty strings to NULL.
- **`src/preload_profiler.py`** — Pre-load CSV validation: checks file exists, has data, required columns present, malformed row count within threshold, blank values in non-null columns.
- **`src/sql_runner.py`** — Executes SQL files or inline SQL with transaction management.
- **`src/validators.py`** — Row count validation between source and target tables.
- **`src/audit_logger.py`** — Writes to `audit.PipelineRunLog`: RunID, PipelineName, StartTime, EndTime, Status (RUNNING/SUCCESS/FAILED), SourceRowCount, TargetRowCount, DurationMs, ErrorMessage.
- **`src/config_loader.py`** — Loads `config/pipeline_config.json`.
- **`src/db_connection.py`** — Builds pyodbc connections from `.env`.

### Pipeline Config Structure

```json
{
  "PipelineName": {
    "source_table": "raw.TableName",
    "staging_table": "stg.TableName",
    "target_table": "zen.TableName",
    "staging_sql_file": "file.sql",
    "target_sql_file": "file.sql",
    "preload_profile": {
      "source_file": "C:\\path\\to\\file.csv",
      "column_mappings": { "SourceColName": "TargetColName" },
      "required_columns": ["Col1"],
      "required_non_null_columns": ["Col1"],
      "max_malformed_rows": 0,
      "has_header": true,
      "delimiter": ","
    }
  }
}
```

`staging_table`, `target_table`, `staging_sql_file`, `target_sql_file`, and `preload_profile` are all optional. Omit `staging_sql_file` for raw-only pipelines.

### Database Schemas

| Schema | Purpose |
|--------|---------|
| `raw`  | Source data ingested from CSV or external systems |
| `stg`  | Intermediate staging/transformation layer |
| `zen`  | Final target tables |
| `audit`| Pipeline run audit trail |

### SQL Scripts

`sql/` contains numbered migration scripts applied in order to set up schema. Run once against the target database before executing pipelines.

### Adding a New Pipeline

1. Add entry to `config/pipeline_config.json` with table names and SQL file references
2. Create SQL transformation files in `sql/` (if not raw-only)
3. For CSV-based pipelines, populate `preload_profile` with file path, column mappings, and validation rules
4. See `docs/erp_file_onboarding_template.md` for a structured checklist when defining new file contracts
