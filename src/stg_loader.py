from datetime import datetime

from src.audit_logger import insert_load_execution_log
from src.db_connection import get_connection
from src.logger import get_logger

logger = get_logger()


def load_raw_to_staging(
    source_table: str,
    staging_table: str,
    pipeline_name: str | None = None,
    run_id: str | None = None,
) -> None:
    prefix = f"[run_id={run_id}] " if run_id else ""
    profile_rows = _get_latest_column_profiles(source_table)

    if not profile_rows:
        raise RuntimeError(
            f"Staging load failed for {staging_table}: no ColumnProfileLog rows found for {source_table}."
        )

    column_definitions = ",\n".join(
        f"    [{row['column_name']}] {row['defined_sql_type']} {row['nullability']}"
        for row in profile_rows
    )
    insert_columns = ", ".join(f"[{row['column_name']}]" for row in profile_rows)
    select_columns = ",\n".join(
        f"    {_build_select_expression(row['column_name'], row['defined_sql_type'])} AS [{row['column_name']}]"
        for row in profile_rows
    )

    schema_name, object_name = staging_table.split(".", maxsplit=1)

    conn = get_connection()
    started_at = datetime.now()
    try:
        cursor = conn.cursor()
        logger.info(f"{prefix}Rebuilding staging table {staging_table} from {source_table}")

        cursor.execute(
            f"""
            IF OBJECT_ID('{schema_name}.{object_name}', 'U') IS NOT NULL
                DROP TABLE {schema_name}.{object_name};

            CREATE TABLE {schema_name}.{object_name} (
{column_definitions}
            );

            INSERT INTO {schema_name}.{object_name} ({insert_columns})
            SELECT
{select_columns}
            FROM {source_table};
            """
        )
        conn.commit()
        finished_at = datetime.now()
        row_count = _get_table_row_count(cursor, staging_table)
        insert_load_execution_log(
            run_id=run_id,
            pipeline_name=pipeline_name,
            table_name=staging_table,
            source_file=source_table,
            load_method="RAW_TO_STG",
            load_status="SUCCESS",
            chunk_row_count=row_count,
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=int((finished_at - started_at).total_seconds() * 1000),
            detail_message=f"Rebuilt {staging_table} from {source_table}.",
        )
        logger.info(f"{prefix}Loaded staging table {staging_table} from {source_table}")
    except Exception as e:
        conn.rollback()
        finished_at = datetime.now()
        insert_load_execution_log(
            run_id=run_id,
            pipeline_name=pipeline_name,
            table_name=staging_table,
            source_file=source_table,
            load_method="RAW_TO_STG",
            load_status="FAILED",
            chunk_row_count=0,
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=int((finished_at - started_at).total_seconds() * 1000),
            detail_message=str(e),
        )
        logger.exception(f"{prefix}Failed loading staging table {staging_table}")
        raise RuntimeError(
            f"Staging load failed for {staging_table} from {source_table}: {e}"
        ) from e
    finally:
        conn.close()


def _get_latest_column_profiles(source_table: str) -> list[dict[str, str]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            WITH latest_run AS (
                SELECT TOP 1 RunID
                FROM audit.ColumnProfileLog
                WHERE TableName = ?
                  AND CountStage = 'PRELOAD_CSV'
                ORDER BY AutoId DESC
            )
            SELECT
                c.ColumnName,
                c.DefinedSqlType
            FROM audit.ColumnProfileLog c
            INNER JOIN latest_run lr
                ON c.RunID = lr.RunID
            WHERE c.TableName = ?
              AND c.CountStage = 'PRELOAD_CSV'
            ORDER BY c.AutoId
            """,
            source_table,
            source_table,
        )
        return [
            {
                "column_name": row[0],
                "defined_sql_type": row[1],
                "nullability": _get_nullability_for_type(row[1]),
            }
            for row in cursor.fetchall()
        ]
    finally:
        conn.close()


def _get_table_row_count(cursor, table_name: str) -> int:
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    row = cursor.fetchone()
    return int(row[0]) if row else 0


def _build_select_expression(column_name: str, defined_sql_type: str) -> str:
    quoted_column = f"[{column_name}]"
    normalized_value = f"NULLIF(LTRIM(RTRIM({quoted_column})), '')"
    upper_type = defined_sql_type.upper()

    if _is_date_like_type(upper_type):
        return f"TRY_CAST({normalized_value} AS {defined_sql_type})"

    if _is_numeric_type(upper_type):
        return (
            f"COALESCE("
            f"TRY_CAST({normalized_value} AS {defined_sql_type}), "
            f"CAST(0 AS {defined_sql_type})"
            f")"
        )

    if _is_varchar_type(upper_type):
        return f"COALESCE({quoted_column}, '')"

    return f"TRY_CAST({normalized_value} AS {defined_sql_type})"


def _get_nullability_for_type(defined_sql_type: str) -> str:
    upper_type = defined_sql_type.upper()

    if _is_date_like_type(upper_type):
        return "NULL"

    if _is_numeric_type(upper_type) or _is_varchar_type(upper_type):
        return "NOT NULL"

    return "NULL"


def _is_date_like_type(defined_sql_type: str) -> bool:
    return defined_sql_type.startswith(("DATE", "DATETIME", "SMALLDATETIME"))


def _is_numeric_type(defined_sql_type: str) -> bool:
    return defined_sql_type.startswith(
        ("DECIMAL", "NUMERIC", "INT", "BIGINT", "SMALLINT", "TINYINT", "MONEY")
    )


def _is_varchar_type(defined_sql_type: str) -> bool:
    return defined_sql_type.startswith(("VARCHAR", "NVARCHAR", "CHAR", "NCHAR"))
