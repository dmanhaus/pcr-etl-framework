import csv
from pathlib import Path

from src.csv_row_repair import iter_repaired_csv_rows
from src.logger import get_logger

logger = get_logger()


def profile_csv_file(profile_config: dict, run_id: str | None = None) -> dict:
    source_file = Path(profile_config["source_file"])
    delimiter = profile_config["delimiter"]
    has_header = profile_config["has_header"]
    column_mappings = profile_config["column_mappings"]
    required_columns = profile_config.get("required_columns", list(column_mappings.keys()))
    required_non_null_columns = profile_config.get("required_non_null_columns", [])
    max_malformed_rows = profile_config.get("max_malformed_rows", 0)
    row_repair_strategy = profile_config.get("row_repair_strategy")
    prefix = f"[run_id={run_id}] " if run_id else ""

    if not source_file.exists():
        raise FileNotFoundError(f"Pre-load profile failed: source file not found: {source_file}")

    with open(source_file, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=delimiter)

        try:
            first_row = next(reader)
        except StopIteration as e:
            raise ValueError(f"Pre-load profile failed: CSV file is empty: {source_file}") from e

        if not has_header:
            raise ValueError("Pre-load profile failed: CSV profiling requires has_header=True.")

        actual_columns = [column.strip() for column in first_row]
        duplicate_headers = sorted(
            {
                column
                for column in actual_columns
                if column and actual_columns.count(column) > 1
            }
        )
        missing = [col for col in required_columns if col not in actual_columns]

        if missing:
            raise ValueError(
                f"Pre-load profile failed: missing required columns in {source_file}: {missing}"
            )

        blank_required_counts = {column: 0 for column in required_non_null_columns}
        required_indexes = {
            column: actual_columns.index(column)
            for column in required_non_null_columns
            if column in actual_columns
        }
        expected_column_count = len(actual_columns)
        data_row_count = 0
        malformed_row_count = 0

        for _, repaired_row in iter_repaired_csv_rows(
            reader, expected_column_count, row_repair_strategy
        ):
            if repaired_row is None:
                malformed_row_count += 1
                continue

            data_row_count += 1

            for column, index in required_indexes.items():
                if not (repaired_row[index] or "").strip():
                    blank_required_counts[column] += 1

    if data_row_count == 0:
        raise ValueError(f"Pre-load profile failed: CSV file has no data rows: {source_file}")

    if malformed_row_count > max_malformed_rows:
        raise ValueError(
            f"Pre-load profile failed: malformed row count {malformed_row_count} exceeds "
            f"allowed threshold {max_malformed_rows} in {source_file}"
        )

    if duplicate_headers:
        logger.warning(
            f"{prefix}Pre-load profile warning: duplicate headers found in {source_file}: "
            f"{duplicate_headers}"
        )

    if malformed_row_count:
        logger.warning(
            f"{prefix}Pre-load profile warning: malformed rows found in {source_file}: "
            f"{malformed_row_count}"
        )

    blank_required_warnings = {
        column: count for column, count in blank_required_counts.items() if count > 0
    }
    for column, count in blank_required_warnings.items():
        logger.warning(
            f"{prefix}Pre-load profile warning: blank values found in required column "
            f"'{column}' in {source_file}: {count}"
        )

    return {
        "source_file": str(source_file),
        "row_count": data_row_count,
        "malformed_row_count": malformed_row_count,
        "duplicate_headers": duplicate_headers,
        "blank_required_counts": blank_required_counts,
    }
