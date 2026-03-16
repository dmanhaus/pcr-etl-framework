import csv
import shutil
from pathlib import Path

from src.csv_row_repair import iter_repaired_csv_rows
from src.db_connection import get_connection
from src.logger import get_logger
from src.project_paths import PROJECT_ROOT

logger = get_logger()
BATCH_SIZE = 5000


def load_csv_to_table(table_name: str, profile_config: dict, run_id: str | None = None) -> None:
    source_file = Path(profile_config["source_file"])
    column_mappings = profile_config["column_mappings"]
    source_columns = list(column_mappings.keys())
    target_columns = list(column_mappings.values())
    delimiter = profile_config["delimiter"]
    has_header = profile_config["has_header"]
    chunk_size_mb = profile_config.get("chunk_size_mb")
    row_repair_strategy = profile_config.get("row_repair_strategy")

    if not source_file.exists():
        raise FileNotFoundError(f"Raw load failed: source file not found: {source_file}")

    prefix = f"[run_id={run_id}] " if run_id else ""
    logger.info(f"{prefix}Preparing {table_name} for CSV load from {source_file}")
    input_files, chunk_dir = _prepare_input_files(
        source_file=source_file,
        delimiter=delimiter,
        has_header=has_header,
        chunk_size_mb=chunk_size_mb,
        row_repair_strategy=row_repair_strategy,
        prefix=prefix,
    )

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

        cursor.fast_executemany = True

        for input_file in input_files:
            with open(input_file, newline="", encoding="utf-8-sig") as f:
                reader = csv.reader(f, delimiter=delimiter) if has_header else None

                if reader is None:
                    raise ValueError("Raw load failed: CSV loading requires has_header=True.")

                try:
                    header = next(reader)
                except StopIteration as e:
                    raise ValueError(
                        f"Raw load failed: CSV file has no data rows to load: {source_file}"
                    ) from e

                header_indexes = {column: header.index(column) for column in source_columns}
                expected_column_count = len(header)
                batch_rows = []
                for row_number, repaired_row in iter_repaired_csv_rows(
                    reader, expected_column_count, row_repair_strategy
                ):
                    if repaired_row is None:
                        raise ValueError(
                            f"Raw load failed: malformed row {row_number} in {input_file}"
                        )

                    batch_rows.append(
                        tuple(
                            _normalize_csv_value(repaired_row[header_indexes[column]])
                            for column in source_columns
                        )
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
        _cleanup_chunk_dir(chunk_dir)


def _normalize_csv_value(value: str | None) -> str | None:
    if value is None:
        return None

    stripped_value = value.strip()
    if stripped_value == "":
        return None

    return stripped_value


def _prepare_input_files(
    source_file: Path,
    delimiter: str,
    has_header: bool,
    chunk_size_mb: int | float | None,
    row_repair_strategy: str | None,
    prefix: str,
) -> tuple[list[Path], Path | None]:
    if not has_header:
        raise ValueError("Raw load failed: CSV loading requires has_header=True.")

    if not chunk_size_mb or source_file.stat().st_size <= chunk_size_mb * 1024 * 1024:
        return [source_file], None

    chunk_dir = PROJECT_ROOT / "tmp" / "csv_chunks" / source_file.stem
    if chunk_dir.exists():
        shutil.rmtree(chunk_dir)
    chunk_dir.mkdir(parents=True, exist_ok=True)

    target_chunk_bytes = int(chunk_size_mb * 1024 * 1024)
    chunk_paths = []

    with open(source_file, newline="", encoding="utf-8-sig") as source:
        reader = csv.reader(source, delimiter=delimiter)

        try:
            header = next(reader)
        except StopIteration:
            return [source_file], None

        chunk_index = 1
        chunk_path, chunk_handle, writer = _open_chunk_file(
            chunk_dir, source_file.stem, chunk_index, delimiter, header
        )
        chunk_paths.append(chunk_path)
        rows_in_chunk = 0
        expected_column_count = len(header)
        for row_number, repaired_row in iter_repaired_csv_rows(
            reader, expected_column_count, row_repair_strategy
        ):
            if repaired_row is None:
                raise ValueError(f"Raw load failed: malformed row {row_number} in {source_file}")

            writer.writerow(repaired_row)
            rows_in_chunk += 1

            if rows_in_chunk % 1000 == 0:
                chunk_handle.flush()
                if chunk_path.stat().st_size >= target_chunk_bytes:
                    chunk_handle.close()
                    chunk_index += 1
                    chunk_path, chunk_handle, writer = _open_chunk_file(
                        chunk_dir, source_file.stem, chunk_index, delimiter, header
                    )
                    chunk_paths.append(chunk_path)
                    rows_in_chunk = 0

        chunk_handle.close()

    logger.info(
        f"{prefix}Split {source_file.name} into {len(chunk_paths)} chunk file(s) "
        f"using target size {chunk_size_mb} MB"
    )
    return chunk_paths, chunk_dir


def _open_chunk_file(
    chunk_dir: Path, file_stem: str, chunk_index: int, delimiter: str, header: list[str]
) -> tuple[Path, object, csv.writer]:
    chunk_path = chunk_dir / f"{file_stem}_chunk_{chunk_index:03d}.csv"
    chunk_handle = open(chunk_path, "w", newline="", encoding="utf-8-sig")
    writer = csv.writer(chunk_handle, delimiter=delimiter)
    writer.writerow(header)
    return chunk_path, chunk_handle, writer


def _cleanup_chunk_dir(chunk_dir: Path | None) -> None:
    if chunk_dir is not None and chunk_dir.exists():
        shutil.rmtree(chunk_dir)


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
