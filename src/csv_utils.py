import csv
import sys


def ensure_max_csv_field_size() -> int:
    limit = sys.maxsize

    while True:
        try:
            return csv.field_size_limit(limit)
        except OverflowError:
            limit = limit // 10
            if limit <= 0:
                raise RuntimeError("Unable to configure CSV field size limit.")


def trim_trailing_blank_header_columns(header: list[str]) -> list[str]:
    normalized_header = [column.strip() for column in header]
    last_named_index = -1

    for index, column_name in enumerate(normalized_header):
        if column_name:
            last_named_index = index

    if last_named_index == -1:
        return normalized_header

    return normalized_header[: last_named_index + 1]


def trim_trailing_blank_row_values(row: list[str], expected_column_count: int) -> list[str]:
    if len(row) <= expected_column_count:
        return row

    trailing_values = row[expected_column_count:]
    if all(not (value or "").strip() for value in trailing_values):
        return row[:expected_column_count]

    return row
