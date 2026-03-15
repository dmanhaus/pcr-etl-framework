# Plan: Fix Logic and Performance Issues in PCR ETL Framework

## Context
A comprehensive codebase analysis was requested to identify logic bugs, performance issues, security vulnerabilities, and reliability problems across the entire ETL framework. The following issues were found and should be addressed in priority order.

---

## Issues Found

### CRITICAL

#### 1. SQL Injection — `src/validators.py:14`
```python
cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
```
`table_name` is interpolated directly. An attacker (or misconfigured config) could pass a malicious value. Fix by validating table names against a whitelist or using `QUOTENAME` in a stored procedure call.

---

### HIGH

#### 2. Duplicate DB Queries — `src/run_customer_pipeline.py:51-55`
`get_row_counts()` is called twice per staging step: once inside the `if not validate_row_match(...)` branch, and again unconditionally on line 55. This causes 2 extra DB roundtrips per run. Fix: have `validate_row_match` return counts directly, or refactor to fetch once and reuse.

#### 3. Missing UNIQUE Constraint on `RunID` — `sql/05_create_pipeline_run_log.sql`
No unique constraint on `RunID`. If `insert_pipeline_run_start()` is called twice with the same RunID, silent duplicate rows are created. The subsequent `UPDATE ... WHERE RunID = ?` in `update_pipeline_run_end()` would then update ALL rows with that RunID. Fix: add `UNIQUE` constraint via new migration script.

#### 4. No Rollback on Validation Failure — `src/run_customer_pipeline.py:47-53`
`run_sql_file(stg_file)` commits immediately. If the subsequent `validate_row_match()` fails, staging data is already committed with no way to roll back. The next run will truncate-and-reload, but audit trail won't reflect bad data was left behind. Fix: wrap load + validate in a transaction, or truncate on failure.

#### 5. `audit_logger.py` Has No Error Handling
If the initial `INSERT` or the final `UPDATE` to `audit.PipelineRunLog` fails (e.g., schema not set up), the exception propagates unhandled. On failure path, the original exception gets masked by the audit exception. Fix: wrap audit calls in try/except with fallback Python logging.

---

### MEDIUM

#### 6. `.env` Loaded on Every DB Connection — `src/db_connection.py:7`
`load_dotenv()` reads the file from disk on every call to `get_connection()`. Fix: call `load_dotenv()` once at module level, not inside the function.

#### 7. Timezone-Naive `datetime.now()` — Multiple files
`datetime.now()` is used throughout. If client and SQL Server are in different timezones, timestamps in the audit log will be inconsistent. Fix: use `datetime.now(timezone.utc)` consistently.

#### 8. No Validation of Pipeline Config Keys — `src/run_customer_pipeline.py:25-35`
After checking that `pipeline_name` exists in config, the code assumes all required keys are present. A malformed config entry causes an unguarded `KeyError`. Fix: validate required keys after loading.

---

### LOW

#### 9. `INT` for Row Counts May Overflow — `sql/05_create_pipeline_run_log.sql:13-14`
`SourceRowCount INT NULL`, `TargetRowCount INT NULL` — max 2.1B rows. Use `BIGINT` instead.

#### 10. `ErrorMessage VARCHAR(4000)` May Truncate Stack Traces — `sql/05_create_pipeline_run_log.sql:15`
Python exception messages with stack traces can exceed 4000 chars. Use `NVARCHAR(MAX)`.

#### 11. Missing Index on `RunID` — `sql/05_create_pipeline_run_log.sql`
Audit queries filter by `RunID` but no index exists. Over time, full table scans degrade performance. Add: `CREATE UNIQUE INDEX UX_RunID ON audit.PipelineRunLog(RunID);`

#### 12. Hardcoded `TrustServerCertificate=yes` — `src/db_connection.py:20`
SSL cert verification is disabled unconditionally. Should be configurable via `.env`.

#### 13. Logger Handler Check Not Thread-Safe — `src/logger.py:12-18`
`if not logger.handlers:` is not atomic. Low risk since framework is single-threaded, but worth noting.

---

## Files Modified

| File | Changes Made |
|------|-------------|
| `src/validators.py` | Table name regex whitelist blocks SQL injection; `validate_row_match` returns `(bool, source_count, target_count)` to eliminate duplicate DB roundtrip; switched to `COUNT_BIG` |
| `src/run_customer_pipeline.py` | Removed duplicate `get_row_counts()` call; added required config key validation; switched to `datetime.now(timezone.utc)` |
| `src/db_connection.py` | Moved `load_dotenv()` to module level; `TrustServerCertificate` now reads from `SQL_TRUST_SERVER_CERTIFICATE` env var |
| `src/audit_logger.py` | Wrapped both audit DB calls in `try/except` — failures are logged but never crash the pipeline |
| `sql/08_harden_pipeline_run_log.sql` | Adds `UNIQUE` constraint on `RunID`; widens `SourceRowCount`/`TargetRowCount` to `BIGINT`; widens `ErrorMessage` to `NVARCHAR(MAX)` |

## Verification

```bash
# Run the pipeline and check for no errors
python -m src.run_customer_pipeline Customer

# Verify audit log has exactly one entry per run
# SELECT * FROM audit.PipelineRunLog ORDER BY StartTime DESC

# Test with invalid pipeline name to verify config validation error message
python -m src.run_customer_pipeline NonExistentPipeline
```
