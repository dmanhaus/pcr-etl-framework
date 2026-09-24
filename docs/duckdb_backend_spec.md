# DuckDB Backend Specification

## Overview

This document specifies how to add DuckDB as an optional local database backend alongside the existing SQL Server backend. The goal is to enable full pipeline execution against a local DuckDB file with zero server infrastructure, while leaving every existing SQL Server behavior unchanged.

**Primary use cases for DuckDB backend:**
- Local development and experimentation without a SQL Server instance
- CI/CD pipeline testing without database credentials
- Offline data exploration on exported CSV files

---

## Guiding Principles

1. **No existing behavior changes.** SQL Server remains the default. Nothing changes for users who do not opt in to DuckDB.
2. **Minimal new abstraction.** Prefer adding branches to existing modules over new layers. Only introduce a new module where the separation is clean and necessary.
3. **DuckDB DB-API 2.0 compliance.** DuckDB's Python driver supports PEP 249, so `conn.cursor()` / `cursor.execute()` / `conn.commit()` works identically to pyodbc for all generic SQL. Dialect differences are handled explicitly.

---

## New Dependency

```bash
pip install duckdb
```

DuckDB is an optional dependency. It is only imported when the DuckDB backend is active. If `duckdb` is not installed and the DuckDB backend is requested, the framework raises a `ModuleNotFoundError` with a clear install message (matching the existing pattern used for `pyodbc`).

---

## Configuration

### Environment Variables (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `DB_BACKEND` | `sqlserver` | Set to `duckdb` to activate the DuckDB backend |
| `DUCKDB_PATH` | `./pcr.duckdb` | File path for the DuckDB database file. Use `:memory:` for an ephemeral in-memory database |

**Example `.env` for DuckDB:**
```
DB_BACKEND=duckdb
DUCKDB_PATH=./local_dev.duckdb
```

All existing `SQL_SERVER`, `SQL_DATABASE`, `SQL_USERNAME`, `SQL_PASSWORD` variables are ignored when `DB_BACKEND=duckdb`.

### CLI Override

`run_customer_pipeline.py` gains an optional `--db-backend` flag that overrides the `DB_BACKEND` environment variable. This allows one-off DuckDB runs without modifying `.env`:

```bash
python -m src.run_customer_pipeline Customer --db-backend duckdb
```

---

## Architecture

### Connection Factory Changes (`src/db_connection.py`)

`get_connection()` becomes backend-aware. A new helper `get_backend()` reads `DB_BACKEND` from the environment (defaulting to `sqlserver`) and is used by all callers that need to branch on backend type.

```python
def get_backend() -> str:
    load_dotenv(dotenv_path=".env", override=False)
    return os.getenv("DB_BACKEND", "sqlserver").lower()

def get_connection(autocommit: bool = False):
    backend = get_backend()
    if backend == "duckdb":
        return _get_duckdb_connection()
    return _get_sqlserver_connection(autocommit=autocommit)
```

**`_get_sqlserver_connection()`** — the existing `get_connection()` body, unchanged.

**`_get_duckdb_connection()`** — new function:

```python
def _get_duckdb_connection():
    try:
        import duckdb
    except ModuleNotFoundError as e:
        raise ModuleNotFoundError(
            "Database dependency missing: install 'duckdb' in the active Python "
            "environment before running pipeline commands against DuckDB."
        ) from e

    load_dotenv(dotenv_path=".env", override=False)
    db_path = os.getenv("DUCKDB_PATH", "./pcr.duckdb")
    return duckdb.connect(db_path)
```

DuckDB connections are lightweight file handles. There is no network latency or startup wait, so the retry loop from the SQL Server path is not needed. If the file path is invalid or the process lacks write permission, DuckDB raises immediately — no retry is appropriate.

**`autocommit` parameter:** DuckDB's Python driver does not accept `autocommit` at connect time. DuckDB auto-commits by default for DDL statements, and data-modification statements are committed via `conn.commit()` as with pyodbc. The `autocommit` parameter is silently ignored for DuckDB connections.

### `get_connection_settings()` remains unchanged

It reads SQL Server settings from the environment. It is only called by `_get_sqlserver_connection()`.

---

## Module-by-Module Changes

### `src/sql_runner.py`

**Problem:** T-SQL scripts use `GO` as a batch separator. DuckDB does not recognize `GO` and raises a parse error.

**Fix:** Before executing any SQL file or text, split the content on `GO` (case-insensitive, on its own line) and execute each non-empty batch separately. Apply this splitting only when the DuckDB backend is active.

```python
def _split_batches(sql_text: str) -> list[str]:
    """Split T-SQL GO-delimited text into individual batches."""
    import re
    batches = re.split(r'^\s*GO\s*$', sql_text, flags=re.IGNORECASE | re.MULTILINE)
    return [b.strip() for b in batches if b.strip()]
```

Both `run_sql_file()` and `run_sql_text()` call `_split_batches()` when `get_backend() == "duckdb"` and execute each batch in sequence through the same cursor. If any batch fails, the transaction is rolled back and the error is raised as today.

**No change for SQL Server path.** pyodbc handles `GO` via the ODBC driver natively, so the existing single `cursor.execute()` call is preserved for the SQL Server path.

### `src/csv_loader.py`

**BCP (bulk copy program):** BCP is a SQL Server command-line utility. It is not available in a DuckDB context. When `get_backend() == "duckdb"`, the loader skips all BCP branches and uses the pyodbc-style batched insert path exclusively (already present as the fallback path).

**DuckDB `COPY` optimization (optional, phase 2):** DuckDB supports `COPY table FROM 'file.csv' (HEADER TRUE, DELIMITER ',')` for high-throughput ingestion. This could replace the batched insert path for DuckDB in a future enhancement, but it is out of scope for this initial implementation. The existing 5000-row batched insert path works correctly with DuckDB's DB-API 2.0 cursor and is sufficient.

**Schema/table auto-creation:** The existing `CREATE TABLE IF NOT EXISTS` DDL emitted by the loader uses SQL Server types (`NVARCHAR`, `DATETIME2`). When the DuckDB backend is active, the loader substitutes DuckDB-compatible equivalents per the dialect map in the [SQL Dialect Map](#sql-dialect-map) section below.

**Metadata columns (`LoadDate`, `SFileName`):** These are inserted as `GETDATE()` and a string literal respectively. For DuckDB, `GETDATE()` must be replaced with `NOW()` in any auto-generated DDL or inline SQL emitted by the loader.

The change in `csv_loader.py`:

```python
backend = get_backend()
use_bcp = (backend == "sqlserver") and chunk_meets_bcp_threshold and ...
```

All existing BCP logic is wrapped under `if use_bcp:` — the fallback path (`else:`) already handles the actual inserts and requires no further change since DuckDB's cursor supports `cursor.executemany()` identically.

### `src/audit_logger.py`

The audit logger auto-creates its tables via inline DDL strings containing SQL Server-specific types. Each DDL string requires a DuckDB-compatible variant.

**Approach:** Maintain two DDL strings per table (one per backend) selected at table-creation time:

```python
backend = get_backend()
ddl = DUCKDB_DDL_MAP[table_name] if backend == "duckdb" else SQLSERVER_DDL_MAP[table_name]
```

The runtime DML (`INSERT`, `SELECT`, `UPDATE`) uses standard SQL compatible with both backends, with two targeted substitutions:

| T-SQL expression | DuckDB expression |
|---|---|
| `NEWID()` | `gen_random_uuid()` |
| `GETDATE()` | `NOW()` |
| `ISNULL(x, y)` | `COALESCE(x, y)` |

These substitutions are applied only in dynamically composed SQL strings inside `audit_logger.py`. The audit logger emits these expressions in a small number of `INSERT` calls; each call site is patched with a backend-conditional helper:

```python
def _now() -> str:
    return "NOW()" if get_backend() == "duckdb" else "GETDATE()"

def _new_guid() -> str:
    return "gen_random_uuid()" if get_backend() == "duckdb" else "NEWID()"
```

### `src/validators.py`

No changes required. `SELECT COUNT(*) FROM table_name` is valid in both SQL Server and DuckDB. The module calls `get_connection()`, which now returns the appropriate backend connection transparently.

### `src/preload_profiler.py`

No changes required. This module performs pure Python CSV analysis with no database interaction.

### `src/config_loader.py`

No changes required.

### `src/run_customer_pipeline.py`

Add `--db-backend` CLI argument:

```python
parser.add_argument(
    "--db-backend",
    choices=["sqlserver", "duckdb"],
    default=None,
    help="Database backend override. If omitted, reads DB_BACKEND from .env (default: sqlserver).",
)
```

If `--db-backend` is provided, set `os.environ["DB_BACKEND"]` before any module-level `get_backend()` calls execute. This must happen before importing or calling any module that reads `DB_BACKEND`.

No other changes to orchestration logic are needed. All pipeline stages (profile, raw load, staging, target, audit) work through `get_connection()` and the modules described above.

---

## SQL Script Strategy

The existing `sql/` directory contains numbered migration scripts for SQL Server. These scripts set up schemas, audit tables, and transformation procedures. They use T-SQL syntax and cannot be run directly against DuckDB.

**New directory: `sql/duckdb/`**

Create DuckDB-compatible equivalents of the schema setup and audit table scripts. Transformation scripts (`02_load_stg_customer.sql`, `03_load_zen_customer.sql`, etc.) are user-maintained and may contain ERP-specific logic; users are responsible for maintaining DuckDB-compatible versions if they want to use those pipelines against DuckDB.

Scripts to provide in `sql/duckdb/`:

| File | Purpose |
|---|---|
| `00_create_schemas.sql` | `CREATE SCHEMA IF NOT EXISTS raw`, `stg`, `zen`, `audit` |
| `04_create_pipeline_audit_table.sql` | `audit.PipelineRunLog` with DuckDB types |
| `08_create_table_row_count_log.sql` | `audit.TableRowCountLog` with DuckDB types |
| `09_create_column_profile_log.sql` | `audit.ColumnProfileLog` with DuckDB types |
| `10_create_load_execution_log.sql` | `audit.LoadExecutionLog` with DuckDB types |

**Note:** Audit table DDL in `sql/duckdb/` is for reference only. The audit logger auto-creates tables at runtime via embedded DuckDB DDL (see `audit_logger.py` changes above), so the migration scripts are not required for pipeline operation — they are provided for documentation and manual setup.

---

## SQL Dialect Map

| SQL Server | DuckDB | Notes |
|---|---|---|
| `NVARCHAR(n)` | `VARCHAR(n)` | DuckDB `VARCHAR` is Unicode by default |
| `NVARCHAR(MAX)` | `VARCHAR` | Unbounded string |
| `DATETIME2` | `TIMESTAMP` | |
| `UNIQUEIDENTIFIER` | `UUID` | DuckDB has native UUID type |
| `BIT` | `BOOLEAN` | |
| `GETDATE()` | `NOW()` | |
| `NEWID()` | `gen_random_uuid()` | |
| `ISNULL(x, y)` | `COALESCE(x, y)` | |
| `LEN(x)` | `LENGTH(x)` | |
| `TOP n` | `LIMIT n` | |
| `GO` | _(batch separator, strip)_ | Split and execute separately |
| `CREATE SCHEMA x` | `CREATE SCHEMA IF NOT EXISTS x` | |

---

## Limitations

| Limitation | Impact |
|---|---|
| BCP not available | DuckDB loads use the batched insert path; large CSV loads are slower than the BCP path on SQL Server |
| Connection retry loop not applicable | DuckDB connects to a local file; transient startup waits are not a concern |
| No Windows integrated authentication | DuckDB is file-based; there is no auth concept |
| T-SQL transformation scripts not portable | `staging_sql_file` and `target_sql_file` scripts written for T-SQL will fail on DuckDB if they use T-SQL-specific syntax; users must maintain separate DuckDB versions |
| Stored procedures / `EXEC` | DuckDB does not support T-SQL stored procedures; `19_create_zenbox_truncate_raw_stg_proc.sql` has no DuckDB equivalent |
| Parallel pipeline execution | DuckDB supports multi-threaded access to a single file in read mode; concurrent writes from multiple threads in the same process require care. The existing `ThreadPoolExecutor` approach should be tested carefully against DuckDB; serialization to a single DuckDB connection may be required |

---

## Implementation Checklist

- [ ] Add `DB_BACKEND` and `DUCKDB_PATH` to `.env` documentation and `CLAUDE.md`
- [ ] Add `duckdb` to `requirements.txt` (or `pyproject.toml`) as an optional dependency
- [ ] `src/db_connection.py` — split into `_get_sqlserver_connection()`, `_get_duckdb_connection()`, `get_backend()`, updated `get_connection()`
- [ ] `src/sql_runner.py` — add `_split_batches()`, apply when backend is DuckDB
- [ ] `src/csv_loader.py` — gate BCP usage on `backend == "sqlserver"`, substitute DuckDB-safe DDL types in auto-generated table creation
- [ ] `src/audit_logger.py` — add DuckDB DDL variants for all four audit tables, add `_now()` / `_new_guid()` helpers, apply substitutions at each DML call site
- [ ] `src/run_customer_pipeline.py` — add `--db-backend` CLI flag, set `os.environ["DB_BACKEND"]` before pipeline start
- [ ] `sql/duckdb/` — add five schema/audit DDL files
- [ ] Manual test: run `Customer` pipeline end-to-end against DuckDB with a small CSV
- [ ] Manual test: run `Apcompany` raw-only pipeline against DuckDB
- [ ] Verify audit tables are auto-created in DuckDB on first run
- [ ] Verify SQL Server path unchanged: run existing pipeline against SQL Server after changes
