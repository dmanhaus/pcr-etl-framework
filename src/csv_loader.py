import csv
from pathlib import Path

from src.db_connection import get_connection
from src.logger import get_logger

logger = get_logger()
BATCH_SIZE = 5000


def load_csv_to_table(table_name: str, profile_config: dict, run_id: str | None = None) -> None:
    source_file = Path(profile_config["source_file"])
    column_mappings = profile_config["column_mappings"]
    source_columns = list(column_mappings.keys())
    target_columns = list(column_mappings.values())
    delimiter = profile_config["delimiter"]
    has_header = profile_config["has_header"]

    if not source_file.exists():
        raise FileNotFoundError(f"Raw load failed: source file not found: {source_file}")

    prefix = f"[run_id={run_id}] " if run_id else ""
    logger.info(f"{prefix}Preparing {table_name} for CSV load from {source_file}")

    quoted_columns = ", ".join(f"[{column}]" for column in target_columns)
    column_definitions = ", ".join(f"[{column}] NVARCHAR(4000) NULL" for column in target_columns)
    placeholders = ", ".join("?" for _ in target_columns)
    schema_name, object_name = table_name.split(".", maxsplit=1)

    conn = get_connection()
    try:
        cursor = conn.cursor()

        if _table_exists(cursor, schema_name, object_name):
            actual_columns = _get_table_columns(cursor, schema_name, object_name)
            if actual_columns != target_columns:
                raise RuntimeError(
                    f"Raw load failed for {table_name}: existing table schema drift detected. "
                    f"Expected columns: {target_columns}. Actual columns: {actual_columns}."
                )
        else:
            cursor.execute(
                f"""
                CREATE TABLE {schema_name}.{object_name} (
                    {column_definitions}
                );
                """
            )

        cursor.execute(f"TRUNCATE TABLE {schema_name}.{object_name}")

        inserted_row_count = 0
        insert_sql = (
            f"INSERT INTO {schema_name}.{object_name} ({quoted_columns}) VALUES ({placeholders})"
        )

        with open(source_file, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, delimiter=delimiter) if has_header else None

            if reader is None:
                raise ValueError("Raw load failed: CSV loading requires has_header=True.")

            cursor.fast_executemany = True
            batch_rows = []

            for row in reader:
                batch_rows.append(
                    tuple(_normalize_csv_value(row.get(column)) for column in source_columns)
                )

                if len(batch_rows) >= BATCH_SIZE:
                    cursor.executemany(insert_sql, batch_rows)
                    inserted_row_count += len(batch_rows)
                    batch_rows.clear()

            if batch_rows:
                cursor.executemany(insert_sql, batch_rows)
                inserted_row_count += len(batch_rows)

        if inserted_row_count == 0:
            raise ValueError(f"Raw load failed: CSV file has no data rows to load: {source_file}")

        conn.commit()

        logger.info(f"{prefix}Loaded {inserted_row_count} rows from {source_file} into {table_name}")

    except Exception as e:
        conn.rollback()
        logger.exception(f"{prefix}Failed loading CSV into {table_name}")
        raise RuntimeError(
            f"Raw load failed for {table_name} from {source_file}: {e}"
        ) from e

    finally:
        conn.close()


def _normalize_csv_value(value: str | None) -> str | None:
    if value is None:
        return None

    stripped_value = value.strip()
    if stripped_value == "":
        return None

    return stripped_value


def _table_exists(cursor, schema_name: str, object_name: str) -> bool:
    cursor.execute(
        """
        SELECT 1
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?
        """,
        schema_name,
        object_name,
    )
    return cursor.fetchone() is not None


def _get_table_columns(cursor, schema_name: str, object_name: str) -> list[str]:
    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?
        ORDER BY ORDINAL_POSITION
        """,
        schema_name,
        object_name,
    )
    return [row[0] for row in cursor.fetchall()]
