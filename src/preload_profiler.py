import csv
from pathlib import Path

from src.csv_row_repair import iter_repaired_csv_rows
from src.logger import get_logger

logger = get_logger()


def profile_csv_file(
    profile_config: dict,
    run_id: str | None = None,
    enforce_malformed_threshold: bool = True,
) -> dict:
    source_file = Path(profile_config["source_file"])
    delimiter = profile_config["delimiter"]
    has_header = profile_config["has_header"]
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
        column_length_profile = {
            column: _build_initial_column_profile(index + 1)
            for index, column in enumerate(actual_columns)
        }
        expected_column_count = len(actual_columns)
        data_row_count = 0
        malformed_row_count = 0
        repaired_row_count = 0

        for _, repaired_row, was_repaired in iter_repaired_csv_rows(
            reader, expected_column_count, row_repair_strategy
        ):
            if repaired_row is None:
                malformed_row_count += 1
                continue

            data_row_count += 1
            if was_repaired:
                repaired_row_count += 1

            for column_index, column_name in enumerate(actual_columns):
                value = (repaired_row[column_index] or "").strip()
                profile = column_length_profile[column_name]

                if value == "":
                    profile["blank_row_count"] += 1
                    continue

                profile["non_null_row_count"] += 1
                value_length = len(value)
                current_max = profile["max_string_length"]

                if current_max is None or value_length > current_max:
                    profile["max_string_length"] = value_length

                _update_profile_values(profile, value)

    if data_row_count == 0:
        raise ValueError(f"Pre-load profile failed: CSV file has no data rows: {source_file}")

    malformed_threshold_exceeded = malformed_row_count > max_malformed_rows

    if malformed_threshold_exceeded and enforce_malformed_threshold:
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

    finalized_column_profile = {
        column_name: _finalize_column_profile(profile)
        for column_name, profile in column_length_profile.items()
    }

    return {
        "source_file": str(source_file),
        "source_folder_path": str(source_file.parent),
        "row_count": data_row_count,
        "malformed_row_count": malformed_row_count,
        "repaired_row_count": repaired_row_count,
        "max_malformed_rows": max_malformed_rows,
        "malformed_threshold_exceeded": malformed_threshold_exceeded,
        "duplicate_headers": duplicate_headers,
        "column_length_profile": finalized_column_profile,
    }


def _build_initial_column_profile(ordinal_position: int) -> dict[str, int | bool | str | None]:
    return {
        "ordinal_position": ordinal_position,
        "minimum_non_null_value": None,
        "maximum_non_null_value": None,
        "max_string_length": None,
        "blank_row_count": 0,
        "non_null_row_count": 0,
    }


def _update_profile_values(profile: dict[str, int | bool | str | None], value: str) -> None:
    normalized = value.strip()
    current_minimum_value = profile["minimum_non_null_value"]
    current_maximum_value = profile["maximum_non_null_value"]

    if current_minimum_value is None or normalized < current_minimum_value:
        profile["minimum_non_null_value"] = normalized

    if current_maximum_value is None or normalized > current_maximum_value:
        profile["maximum_non_null_value"] = normalized


def _finalize_column_profile(
    profile: dict[str, int | str | None]
) -> dict[str, int | str | None]:
    blank_row_count = int(profile["blank_row_count"] or 0)
    non_null_row_count = int(profile["non_null_row_count"] or 0)
    max_string_length = profile["max_string_length"]

    nullable = blank_row_count > 0
    nullability = "NULL" if nullable else "NOT NULL"

    defined_sql_type = "VARCHAR(4000)" if (max_string_length or 0) > 100 else "VARCHAR(100)"

    return {
        "ordinal_position": int(profile["ordinal_position"] or 0),
        "minimum_non_null_value": profile["minimum_non_null_value"],
        "maximum_non_null_value": profile["maximum_non_null_value"],
        "max_string_length": max_string_length,
        "blank_row_count": blank_row_count,
        "non_null_row_count": non_null_row_count,
        "nullable_flag": 1 if nullable else 0,
        "nullability": nullability,
        "defined_sql_type": defined_sql_type,
    }
