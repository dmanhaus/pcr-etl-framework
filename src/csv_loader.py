import csv
from pathlib import Path

from src.db_connection import get_connection
from src.logger import get_logger

logger = get_logger()


def load_csv_to_table(table_name: str, profile_config: dict, run_id: str | None = None) -> None:
    source_file = Path(profile_config["source_file"])
    column_mappings = profile_config["column_mappings"]
    source_columns = list(column_mappings.keys())
    target_columns = list(column_mappings.values())
    delimiter = profile_config["delimiter"]
    has_header = profile_config["has_header"]

    if not source_file.exists():
        raise FileNotFoundError(f"Source file not found: {source_file}")

    with open(source_file, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=delimiter) if has_header else None

        if reader is None:
            raise ValueError("CSV loading requires has_header=True for the current implementation.")

        rows = []
        for row in reader:
            rows.append(tuple((row.get(column) or "").strip() for column in source_columns))

    if not rows:
        raise ValueError("CSV file has no data rows to load.")

    prefix = f"[run_id={run_id}] " if run_id else ""
    logger.info(f"{prefix}Preparing {table_name} for CSV load from {source_file}")

    quoted_columns = ", ".join(f"[{column}]" for column in target_columns)
    column_definitions = ", ".join(f"[{column}] NVARCHAR(4000) NULL" for column in target_columns)
    placeholders = ", ".join("?" for _ in target_columns)
    schema_name, object_name = table_name.split(".", maxsplit=1)

    conn = get_connection()
    try:
        cursor = conn.cursor()

        cursor.execute(
            f"""
            IF OBJECT_ID('{schema_name}.{object_name}', 'U') IS NOT NULL
                DROP TABLE {schema_name}.{object_name};

            CREATE TABLE {schema_name}.{object_name} (
                {column_definitions}
            );
            """
        )

        cursor.fast_executemany = True
        cursor.executemany(
            f"INSERT INTO {schema_name}.{object_name} ({quoted_columns}) VALUES ({placeholders})",
            rows,
        )
        conn.commit()

        logger.info(f"{prefix}Loaded {len(rows)} rows from {source_file} into {table_name}")

    except Exception:
        conn.rollback()
        logger.exception(f"{prefix}Failed loading CSV into {table_name}")
        raise

    finally:
        conn.close()
