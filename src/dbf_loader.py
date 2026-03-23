import argparse
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from src.audit_logger import insert_load_execution_log
from src.csv_loader import (
    RAW_METADATA_COLUMNS,
    _ensure_raw_table_metadata_columns,
    _ensure_raw_table_text_column_types,
    _get_table_columns,
    _normalize_loaded_raw_columns,
    _table_exists,
)
from src.db_connection import get_connection
from src.logger import get_logger

logger = get_logger()
PYODBC_BATCH_SIZE = 1000
MAX_RAW_TEXT_LENGTH = 4000


def load_dbf_to_table(
    table_name: str,
    source_file: str | Path,
    run_id: str | None = None,
    encoding: str | None = None,
    batch_size: int = PYODBC_BATCH_SIZE,
    normalize_loaded_columns: bool = True,
    allow_metadata_backfill: bool = True,
) -> dict[str, int | str]:
    try:
        from dbfread import DBF
    except ModuleNotFoundError as e:
        raise ModuleNotFoundError(
            "DBF dependency missing: install 'dbfread' in the active Python "
            "environment before running DBF load commands."
        ) from e

    source_path = Path(source_file)
    if not source_path.exists():
        raise FileNotFoundError(f"DBF load failed: source file not found: {source_path}")

    prefix = f"[run_id={run_id}] " if run_id else ""
    logger.info(f"{prefix}Preparing {table_name} for DBF load from {source_path}")

    started_at = datetime.now()
    source_file_string = str(source_path)
    source_folder_path = str(source_path.parent)
    dbf_table = DBF(
        str(source_path),
        load=False,
        encoding=encoding,
        char_decode_errors="ignore",
    )
    target_columns = [field.name for field in dbf_table.fields]
    _validate_dbf_columns(target_columns, table_name)

    if batch_size < 1:
        raise ValueError("DBF load failed: batch_size must be at least 1.")

    schema_name, object_name = table_name.split(".", maxsplit=1)
    column_definitions = ", ".join(f"[{column}] VARCHAR(4000) NULL" for column in target_columns)
    insert_columns = target_columns + ["LoadDate", "SFileName"]
    quoted_columns = ", ".join(f"[{column}]" for column in insert_columns)
    placeholders = ", ".join("?" for _ in insert_columns)
    insert_sql = f"INSERT INTO {table_name} ({quoted_columns}) VALUES ({placeholders})"

    conn = get_connection()
    try:
        cursor = conn.cursor()

        if _table_exists(cursor, schema_name, object_name):
            if allow_metadata_backfill:
                _ensure_raw_table_metadata_columns(cursor, schema_name, object_name)
            actual_columns = _get_table_columns(cursor, schema_name, object_name)
            expected_columns = target_columns + RAW_METADATA_COLUMNS
            if actual_columns != expected_columns:
                raise RuntimeError(
                    f"DBF load failed for {table_name}: existing table schema drift detected. "
                    f"Expected columns: {expected_columns}. Actual columns: {actual_columns}."
                )
        else:
            cursor.execute(
                f"""
                CREATE TABLE {schema_name}.{object_name} (
                    {column_definitions},
                    [LoadDate] DATETIME NOT NULL,
                    [SFileName] VARCHAR(255) NOT NULL,
                    [AutoId] INT IDENTITY(1,1) NOT NULL
                );
                """
            )

        cursor.execute(f"TRUNCATE TABLE {schema_name}.{object_name}")
        conn.commit()
        _ensure_raw_table_text_column_types(cursor, schema_name, object_name, target_columns)
        conn.commit()

        inserted_row_count = 0
        load_timestamp = datetime.now()
        load_timestamp_text = load_timestamp.strftime("%Y-%m-%d %H:%M:%S")
        batch_rows: list[tuple[str | None, ...]] = []
        cursor.fast_executemany = True

        for row_number, record in enumerate(dbf_table, start=1):
            batch_row = tuple(
                _serialize_dbf_value(record.get(column), column, row_number) for column in target_columns
            ) + (load_timestamp_text, source_file_string)
            batch_rows.append(batch_row)

            if len(batch_rows) >= batch_size:
                cursor.executemany(insert_sql, batch_rows)
                inserted_row_count += len(batch_rows)
                batch_rows.clear()

        if batch_rows:
            cursor.executemany(insert_sql, batch_rows)
            inserted_row_count += len(batch_rows)

        if inserted_row_count == 0:
            raise ValueError(f"DBF load failed: source file has no data rows to load: {source_path}")

        if normalize_loaded_columns:
            _normalize_loaded_raw_columns(cursor, schema_name, object_name, target_columns)

        conn.commit()
        finished_at = datetime.now()
        insert_load_execution_log(
            run_id=run_id,
            pipeline_name=_pipeline_name_from_table(table_name),
            table_name=table_name,
            source_file=source_file_string,
            load_method="DBF_PYODBC",
            load_status="SUCCESS",
            chunk_row_count=inserted_row_count,
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=int((finished_at - started_at).total_seconds() * 1000),
            detail_message=(
                f"Loaded DBF file with {len(target_columns)} source columns"
                + (f" using encoding {encoding}." if encoding else ".")
            ),
        )
        logger.info(f"{prefix}Loaded {inserted_row_count} rows from {source_path} into {table_name}")
        return {
            "source_file": source_file_string,
            "source_folder_path": source_folder_path,
            "inserted_row_count": inserted_row_count,
        }
    except Exception as exc:
        conn.rollback()
        finished_at = datetime.now()
        insert_load_execution_log(
            run_id=run_id,
            pipeline_name=_pipeline_name_from_table(table_name),
            table_name=table_name,
            source_file=source_file_string,
            load_method="DBF_PYODBC",
            load_status="FAILED",
            chunk_row_count=0,
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=int((finished_at - started_at).total_seconds() * 1000),
            detail_message=str(exc),
        )
        logger.exception(f"{prefix}Failed loading DBF into {table_name}")
        raise RuntimeError(f"DBF load failed for {table_name} from {source_path}: {exc}") from exc
    finally:
        conn.close()


def _validate_dbf_columns(columns: list[str], table_name: str) -> None:
    if not columns:
        raise ValueError(f"DBF load failed for {table_name}: source file has no columns.")

    blank_columns = [column for column in columns if not str(column).strip()]
    if blank_columns:
        raise ValueError(f"DBF load failed for {table_name}: source file contains blank column names.")

    duplicate_columns = sorted({column for column in columns if columns.count(column) > 1})
    if duplicate_columns:
        raise ValueError(
            f"DBF load failed for {table_name}: duplicate column names found: {duplicate_columns}"
        )

    reserved_columns = sorted(set(columns) & set(RAW_METADATA_COLUMNS))
    if reserved_columns:
        raise ValueError(
            f"DBF load failed for {table_name}: source columns collide with reserved raw metadata "
            f"columns: {reserved_columns}"
        )


def _serialize_dbf_value(value: object, column_name: str, row_number: int) -> str | None:
    if value is None:
        return None

    if isinstance(value, bytes):
        text_value = value.decode("utf-8", errors="replace").strip()
    elif isinstance(value, datetime):
        text_value = value.isoformat(sep=" ")
    elif isinstance(value, date):
        text_value = value.isoformat()
    elif isinstance(value, bool):
        text_value = "1" if value else "0"
    elif isinstance(value, Decimal):
        text_value = format(value, "f")
    else:
        text_value = str(value).strip()

    if text_value == "":
        return None

    if len(text_value) > MAX_RAW_TEXT_LENGTH:
        raise ValueError(
            f"DBF load failed: column '{column_name}' exceeds {MAX_RAW_TEXT_LENGTH} characters "
            f"at row {row_number}."
        )

    return text_value


def _pipeline_name_from_table(table_name: str) -> str:
    return table_name.split(".", maxsplit=1)[1]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load a DBF file into a SQL Server raw table.")
    parser.add_argument("table_name", help="Target SQL Server table, for example raw.Customer.")
    parser.add_argument("source_file", help="Path to the source .dbf file.")
    parser.add_argument(
        "--encoding",
        help="Optional DBF character encoding override, for example cp1252.",
    )
    parser.add_argument("--run-id", help="Optional audit run identifier to stamp on log rows.")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=PYODBC_BATCH_SIZE,
        help=f"Rows per pyodbc batch insert. Default is {PYODBC_BATCH_SIZE}.",
    )
    parser.add_argument(
        "--skip-normalize",
        action="store_true",
        help="Do not trim raw text fields to NULL after load.",
    )
    parser.add_argument(
        "--skip-metadata-backfill",
        action="store_true",
        help="Do not add missing raw metadata columns to an existing target table.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    result = load_dbf_to_table(
        table_name=args.table_name,
        source_file=args.source_file,
        run_id=args.run_id,
        encoding=args.encoding,
        batch_size=args.batch_size,
        normalize_loaded_columns=not args.skip_normalize,
        allow_metadata_backfill=not args.skip_metadata_backfill,
    )
    print(
        f"Loaded {result['inserted_row_count']} rows from {result['source_file']} into {args.table_name}",
        flush=True,
    )
