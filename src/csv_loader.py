import csv
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from tempfile import NamedTemporaryFile

from src.csv_row_repair import iter_repaired_csv_rows
from src.db_connection import get_connection_settings, get_connection
from src.logger import get_logger
from src.project_paths import PROJECT_ROOT

logger = get_logger()
RAW_METADATA_COLUMNS = ["LoadDate", "SFileName", "AutoId"]
BCP_FIELD_TERMINATOR = "\x1f"
BCP_BATCH_SIZE = 50000
BCP_PACKET_SIZE = 65535
BCP_MIN_ROW_COUNT = 1000
BCP_TIMEOUT_SECONDS = 300
PYODBC_FALLBACK_BATCH_SIZE = 5000
BCP_DISABLED_REASON: str | None = None
BCP_EXE_CANDIDATES = [
    Path(r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\bcp.exe"),
    Path(r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\180\Tools\Binn\bcp.exe"),
]


def _resolve_bcp_executable() -> str:
    for candidate in BCP_EXE_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    return "bcp"


def _get_bcp_connection_flags(bcp_executable: str) -> list[str]:
    normalized = bcp_executable.lower()
    if "\\170\\" in normalized:
        return []
    return ["-Yo", "-u"]


def _resolve_bcp_server_name(server: str) -> str:
    normalized = server.strip().lower()
    if normalized in {"localhost", ".", "(local)", "127.0.0.1", "::1"}:
        return "tcp:localhost,1433"
    return server


def load_csv_to_table(table_name: str, profile_config: dict, run_id: str | None = None) -> None:
    global BCP_DISABLED_REASON
    BCP_DISABLED_REASON = None

    source_file = Path(profile_config["source_file"])
    column_mappings = profile_config["column_mappings"]
    source_columns = list(column_mappings.keys())
    target_columns = list(column_mappings.values())
    delimiter = profile_config["delimiter"]
    has_header = profile_config["has_header"]
    chunk_size_mb = profile_config.get("chunk_size_mb")
    row_repair_strategy = profile_config.get("row_repair_strategy")
    max_malformed_rows = profile_config.get("max_malformed_rows", 0)

    if not source_file.exists():
        raise FileNotFoundError(f"Raw load failed: source file not found: {source_file}")

    source_file_string = str(source_file)
    if len(source_file_string) > 255:
        raise ValueError(
            f"Raw load failed: source file path exceeds 255 characters for {source_file}"
        )

    prefix = f"[run_id={run_id}] " if run_id else ""
    logger.info(f"{prefix}Preparing {table_name} for CSV load from {source_file}")
    input_files, chunk_dir = _prepare_input_files(
        source_file=source_file,
        delimiter=delimiter,
        has_header=has_header,
        chunk_size_mb=chunk_size_mb,
        row_repair_strategy=row_repair_strategy,
        max_malformed_rows=max_malformed_rows,
        prefix=prefix,
    )

    insert_columns = target_columns + ["LoadDate", "SFileName"]
    quoted_columns = ", ".join(f"[{column}]" for column in insert_columns)
    column_definitions = ", ".join(f"[{column}] NVARCHAR(4000) NULL" for column in target_columns)
    placeholders = ", ".join("?" for _ in insert_columns)
    schema_name, object_name = table_name.split(".", maxsplit=1)
    load_timestamp = datetime.now()

    conn = get_connection()
    try:
        cursor = conn.cursor()

        if _table_exists(cursor, schema_name, object_name):
            _ensure_raw_table_metadata_columns(cursor, schema_name, object_name)
            actual_columns = _get_table_columns(cursor, schema_name, object_name)
            expected_columns = target_columns + RAW_METADATA_COLUMNS
            if actual_columns != expected_columns:
                raise RuntimeError(
                    f"Raw load failed for {table_name}: existing table schema drift detected. "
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

        inserted_row_count = 0
        malformed_row_count = 0

        cursor.execute(f"TRUNCATE TABLE {schema_name}.{object_name}")
        # bcp runs through a separate connection, so the truncate must be committed
        # before bulk load begins or the new session can block on our open transaction.
        conn.commit()

        for input_file in input_files:
            inserted_count, malformed_count = _load_chunk_with_bcp(
                cursor=cursor,
                table_name=table_name,
                target_columns=target_columns,
                input_file=input_file,
                source_columns=source_columns,
                delimiter=delimiter,
                has_header=has_header,
                row_repair_strategy=row_repair_strategy,
                max_malformed_rows=max_malformed_rows,
                load_timestamp=load_timestamp,
                source_file_string=source_file_string,
                prefix=prefix,
            )
            inserted_row_count += inserted_count
            malformed_row_count += malformed_count

        _normalize_loaded_raw_columns(cursor, schema_name, object_name, target_columns)

        if inserted_row_count == 0:
            raise ValueError(f"Raw load failed: CSV file has no data rows to load: {source_file}")

        conn.commit()

        if malformed_row_count:
            logger.warning(
                f"{prefix}Raw load warning: skipped malformed rows in {source_file}: "
                f"{malformed_row_count}"
            )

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


def _load_chunk_with_bcp(
    cursor,
    table_name: str,
    target_columns: list[str],
    input_file: Path,
    source_columns: list[str],
    delimiter: str,
    has_header: bool,
    row_repair_strategy: str | None,
    max_malformed_rows: int,
    load_timestamp: datetime,
    source_file_string: str,
    prefix: str,
) -> tuple[int, int]:
    global BCP_DISABLED_REASON
    if not has_header:
        raise ValueError("Raw load failed: CSV loading requires has_header=True.")

    with open(input_file, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=delimiter)

        try:
            header = next(reader)
        except StopIteration as e:
            raise ValueError(f"Raw load failed: CSV file has no data rows to load: {input_file}") from e

        header_indexes = {column: header.index(column) for column in source_columns}
        load_timestamp_text = load_timestamp.strftime("%Y-%m-%d %H:%M:%S")
        row_count = 0
        malformed_row_count = 0
        expected_column_count = len(header)

        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            suffix=".txt",
            delete=False,
            dir=PROJECT_ROOT / "tmp",
        ) as bulk_file:
            bulk_file_path = Path(bulk_file.name)
            try:
                for row_number, repaired_row in iter_repaired_csv_rows(
                    reader, expected_column_count, row_repair_strategy
                ):
                    if repaired_row is None:
                        malformed_row_count += 1
                        if malformed_row_count > max_malformed_rows:
                            raise ValueError(
                                f"Raw load failed: malformed row count {malformed_row_count} "
                                f"exceeds allowed threshold {max_malformed_rows} in {input_file}"
                            )
                        continue

                    values = [
                        _normalize_bcp_value(
                            _normalize_csv_value(repaired_row[header_indexes[column]])
                        )
                        for column in source_columns
                    ]
                    values.extend([load_timestamp_text, source_file_string])
                    bulk_file.write(BCP_FIELD_TERMINATOR.join(values) + "\n")
                    row_count += 1
            finally:
                bulk_file.flush()

    if row_count == 0:
        os.remove(bulk_file_path)
        return 0, malformed_row_count

    use_bcp = row_count >= BCP_MIN_ROW_COUNT and BCP_DISABLED_REASON is None

    if use_bcp:
        logger.info(
            f"{prefix}Using bcp bulk load for {table_name} chunk with {row_count} rows"
        )
        try:
            _run_bcp_load(table_name, bulk_file_path, prefix)
        except RuntimeError as exc:
            BCP_DISABLED_REASON = str(exc)
            logger.warning(
                f"{prefix}BCP unavailable; falling back to direct insert for current and subsequent chunks. Reason: {BCP_DISABLED_REASON}"
            )
            _load_chunk_with_pyodbc(cursor, table_name, target_columns, bulk_file_path)
    else:
        if BCP_DISABLED_REASON:
            logger.info(
                f"{prefix}Using direct insert for {table_name} chunk with {row_count} rows because BCP is disabled"
            )
        else:
            logger.info(
                f"{prefix}Using direct insert for {table_name} chunk with {row_count} rows"
            )
        _load_chunk_with_pyodbc(cursor, table_name, target_columns, bulk_file_path)

    os.remove(bulk_file_path)
    return row_count, malformed_row_count


def _normalize_bcp_value(value: str | None) -> str:
    if value is None:
        return ""

    cleaned = value.replace("\r", " ").replace("\n", " ").replace(BCP_FIELD_TERMINATOR, " ")
    return cleaned


def _run_bcp_load(table_name: str, bulk_file_path: Path, prefix: str) -> None:
    settings = get_connection_settings()
    bcp_executable = _resolve_bcp_executable()
    server = settings["server"] or ""
    bcp_server = _resolve_bcp_server_name(server)
    database = settings["database"] or ""
    username = settings["username"] or ""
    password = settings["password"] or ""

    if bcp_server != server:
        logger.info(
            f"{prefix}Using explicit TCP server '{bcp_server}' for bcp because '{server}' "
            "can resolve to an incompatible local protocol on this machine"
        )

    command = [
        bcp_executable,
        table_name,
        "in",
        str(bulk_file_path),
        "-S",
        bcp_server,
        "-d",
        database,
        "-U",
        username,
        "-P",
        password,
        "-l",
        "15",
        "-c",
        "-C",
        "65001",
        "-t",
        BCP_FIELD_TERMINATOR,
        "-r",
        "\n",
        "-q",
        "-b",
        str(BCP_BATCH_SIZE),
        "-a",
        str(BCP_PACKET_SIZE),
        "-h",
        "TABLOCK",
    ]
    command.extend(_get_bcp_connection_flags(bcp_executable))

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=BCP_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"{prefix}BCP load timed out for {table_name} after {BCP_TIMEOUT_SECONDS} seconds"
        ) from exc

    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        stdout = (result.stdout or "").strip()
        detail = stderr or stdout or "Unknown bcp error"
        raise RuntimeError(f"{prefix}BCP load failed for {table_name}: {detail}")


def _load_chunk_with_pyodbc(
    cursor,
    table_name: str,
    target_columns: list[str],
    bulk_file_path: Path,
) -> None:
    insert_columns = target_columns + ["LoadDate", "SFileName"]
    quoted_columns = ", ".join(f"[{column}]" for column in insert_columns)
    placeholders = ", ".join("?" for _ in insert_columns)
    insert_sql = f"INSERT INTO {table_name} ({quoted_columns}) VALUES ({placeholders})"
    batch_rows: list[tuple[str, ...]] = []
    has_rows = False

    cursor.fast_executemany = True

    with open(bulk_file_path, encoding="utf-8", newline="") as bulk_file:
        for line in bulk_file:
            line = line.rstrip("\n")
            batch_rows.append(tuple(line.split(BCP_FIELD_TERMINATOR)))
            if len(batch_rows) >= PYODBC_FALLBACK_BATCH_SIZE:
                cursor.executemany(insert_sql, batch_rows)
                batch_rows.clear()
                has_rows = True

    if batch_rows:
        cursor.executemany(insert_sql, batch_rows)
        has_rows = True

    if not has_rows:
        return


def _normalize_loaded_raw_columns(
    cursor,
    schema_name: str,
    object_name: str,
    target_columns: list[str],
) -> None:
    if not target_columns:
        return

    set_clause = ", ".join(
        f"[{column}] = NULLIF(LTRIM(RTRIM([{column}])), '')" for column in target_columns
    )
    cursor.execute(
        f"""
        UPDATE {schema_name}.{object_name}
        SET {set_clause};
        """
    )


def _prepare_input_files(
    source_file: Path,
    delimiter: str,
    has_header: bool,
    chunk_size_mb: int | float | None,
    row_repair_strategy: str | None,
    max_malformed_rows: int,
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
    malformed_row_count = 0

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
                malformed_row_count += 1
                if malformed_row_count > max_malformed_rows:
                    raise ValueError(
                        f"Raw load failed: malformed row count {malformed_row_count} exceeds "
                        f"allowed threshold {max_malformed_rows} in {source_file}"
                    )
                continue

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
    if malformed_row_count:
        logger.warning(
            f"{prefix}Raw load warning: skipped malformed rows during chunking in "
            f"{source_file}: {malformed_row_count}"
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


def _ensure_raw_table_metadata_columns(cursor, schema_name: str, object_name: str) -> None:
    qualified_table = f"{schema_name}.{object_name}"

    if not _column_exists(cursor, schema_name, object_name, "LoadDate"):
        cursor.execute(
            f"""
            ALTER TABLE {qualified_table}
            ADD [LoadDate] DATETIME NULL;
            """
        )
        cursor.execute(
            f"""
            UPDATE {qualified_table}
            SET [LoadDate] = GETDATE()
            WHERE [LoadDate] IS NULL;
            """
        )
        cursor.execute(
            f"""
            ALTER TABLE {qualified_table}
            ALTER COLUMN [LoadDate] DATETIME NOT NULL;
            """
        )

    if not _column_exists(cursor, schema_name, object_name, "SFileName"):
        cursor.execute(
            f"""
            ALTER TABLE {qualified_table}
            ADD [SFileName] VARCHAR(255) NULL;
            """
        )
        cursor.execute(
            f"""
            UPDATE {qualified_table}
            SET [SFileName] = ''
            WHERE [SFileName] IS NULL;
            """
        )
        cursor.execute(
            f"""
            ALTER TABLE {qualified_table}
            ALTER COLUMN [SFileName] VARCHAR(255) NOT NULL;
            """
        )

    if not _column_exists(cursor, schema_name, object_name, "AutoId"):
        cursor.execute(
            f"""
            ALTER TABLE {qualified_table}
            ADD [AutoId] INT IDENTITY(1,1) NOT NULL;
            """
        )


def _column_exists(cursor, schema_name: str, object_name: str, column_name: str) -> bool:
    cursor.execute(
        """
        SELECT 1
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? AND COLUMN_NAME = ?
        """,
        schema_name,
        object_name,
        column_name,
    )
    return cursor.fetchone() is not None
