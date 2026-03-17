from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class InferenceCandidate:
    sql_type: str
    confidence_pct: float
    matched_value_count: int


def infer_column_schema(
    column_name: str,
    values: list[str],
    max_string_length: int | None,
    blank_row_count: int,
) -> dict[str, int | float | str | None]:
    non_blank_values = [value.strip() for value in values if value.strip()]
    non_null_count = len(non_blank_values)
    nullable_flag = 1 if blank_row_count > 0 else 0
    nullability = "NULL" if nullable_flag else "NOT NULL"

    if non_null_count == 0:
        return {
            "column_name": column_name,
            "defined_sql_type": _varchar_type(max_string_length),
            "inferred_sql_type": _varchar_type(max_string_length),
            "confidence_pct": 0.0,
            "matched_value_count": 0,
            "non_null_row_count": 0,
            "blank_row_count": blank_row_count,
            "max_string_length": max_string_length,
            "nullable_flag": nullable_flag,
            "nullability": nullability,
            "inference_reason": "all values blank",
        }

    candidates = [
        _infer_datetime2(non_blank_values),
        _infer_date(non_blank_values),
        _infer_int(non_blank_values),
        _infer_bigint(non_blank_values),
        _infer_decimal(non_blank_values),
    ]

    best_candidate = max(candidates, key=lambda candidate: candidate.confidence_pct)
    varchar_type = _varchar_type(max_string_length)

    if best_candidate.confidence_pct < 80.0:
        inferred_sql_type = varchar_type
        inference_reason = "fallback_to_varchar_low_confidence"
        confidence_pct = best_candidate.confidence_pct
        matched_value_count = best_candidate.matched_value_count
    else:
        inferred_sql_type = best_candidate.sql_type
        inference_reason = "high_confidence_match"
        confidence_pct = best_candidate.confidence_pct
        matched_value_count = best_candidate.matched_value_count

    return {
        "column_name": column_name,
        "defined_sql_type": inferred_sql_type,
        "inferred_sql_type": inferred_sql_type,
        "confidence_pct": round(confidence_pct, 2),
        "matched_value_count": matched_value_count,
        "non_null_row_count": non_null_count,
        "blank_row_count": blank_row_count,
        "max_string_length": max_string_length,
        "nullable_flag": nullable_flag,
        "nullability": nullability,
        "inference_reason": inference_reason,
    }


def compare_review_artifacts(
    current_review: dict,
    prior_review: dict,
) -> dict[str, object]:
    prior_files = {
        item["file_name"]: item
        for item in prior_review.get("files", [])
    }

    drift_summary = {
        "new_files": [],
        "removed_files": [],
        "changed_files": [],
    }

    current_file_names = {item["file_name"] for item in current_review.get("files", [])}
    prior_file_names = set(prior_files.keys())

    drift_summary["new_files"] = sorted(current_file_names - prior_file_names)
    drift_summary["removed_files"] = sorted(prior_file_names - current_file_names)

    for current_file in current_review.get("files", []):
        prior_file = prior_files.get(current_file["file_name"])
        if prior_file is None:
            continue

        file_drift = _compare_file_schema(current_file, prior_file)
        if file_drift["has_drift"]:
            drift_summary["changed_files"].append(file_drift)

    drift_summary["has_drift"] = bool(
        drift_summary["new_files"]
        or drift_summary["removed_files"]
        or drift_summary["changed_files"]
    )
    return drift_summary


def _compare_file_schema(current_file: dict, prior_file: dict) -> dict[str, object]:
    current_columns = {
        column["column_name"]: column
        for column in current_file.get("schema_review", {}).get("columns", [])
    }
    prior_columns = {
        column["column_name"]: column
        for column in prior_file.get("schema_review", {}).get("columns", [])
    }

    current_names = set(current_columns.keys())
    prior_names = set(prior_columns.keys())

    added_columns = sorted(current_names - prior_names)
    removed_columns = sorted(prior_names - current_names)
    changed_columns = []

    for column_name in sorted(current_names & prior_names):
        current_column = current_columns[column_name]
        prior_column = prior_columns[column_name]
        column_changes = {}

        for key in ("defined_sql_type", "nullability", "max_string_length"):
            if current_column.get(key) != prior_column.get(key):
                column_changes[key] = {
                    "current": current_column.get(key),
                    "prior": prior_column.get(key),
                }

        if column_changes:
            changed_columns.append(
                {
                    "column_name": column_name,
                    "changes": column_changes,
                }
            )

    has_drift = bool(added_columns or removed_columns or changed_columns)
    return {
        "file_name": current_file["file_name"],
        "table_name": current_file.get("table_name"),
        "has_drift": has_drift,
        "added_columns": added_columns,
        "removed_columns": removed_columns,
        "changed_columns": changed_columns,
    }


def _infer_int(values: list[str]) -> InferenceCandidate:
    matched = 0
    for value in values:
        try:
            parsed = int(value)
        except ValueError:
            continue

        if -(2**31) <= parsed <= (2**31 - 1):
            matched += 1

    return _build_candidate("INT", matched, len(values))


def _infer_bigint(values: list[str]) -> InferenceCandidate:
    matched = 0
    for value in values:
        try:
            parsed = int(value)
        except ValueError:
            continue

        if -(2**63) <= parsed <= (2**63 - 1):
            matched += 1

    return _build_candidate("BIGINT", matched, len(values))


def _infer_decimal(values: list[str]) -> InferenceCandidate:
    matched = 0
    for value in values:
        try:
            Decimal(value)
        except (InvalidOperation, ValueError):
            continue
        matched += 1

    return _build_candidate("DECIMAL(18,4)", matched, len(values))


def _infer_date(values: list[str]) -> InferenceCandidate:
    matched = 0
    for value in values:
        parsed = _parse_datetime_like(value)
        if parsed is None:
            continue
        if parsed.time() == datetime.min.time():
            matched += 1

    return _build_candidate("DATE", matched, len(values))


def _infer_datetime2(values: list[str]) -> InferenceCandidate:
    matched = 0
    for value in values:
        if _parse_datetime_like(value) is not None:
            matched += 1

    return _build_candidate("DATETIME2", matched, len(values))


def _parse_datetime_like(value: str) -> datetime | None:
    normalized = value.strip()
    if not normalized:
        return None

    patterns = (
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%m/%d/%Y",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %I:%M:%S %p",
    )
    for pattern in patterns:
        try:
            return datetime.strptime(normalized, pattern)
        except ValueError:
            continue
    return None


def _varchar_type(max_string_length: int | None) -> str:
    if max_string_length is None:
        return "VARCHAR(100)"
    if max_string_length <= 100:
        return "VARCHAR(100)"
    if max_string_length <= 255:
        return "VARCHAR(255)"
    if max_string_length <= 1000:
        return "VARCHAR(1000)"
    return "VARCHAR(4000)"


def _build_candidate(sql_type: str, matched_count: int, total_count: int) -> InferenceCandidate:
    confidence_pct = 0.0 if total_count == 0 else (matched_count / total_count) * 100.0
    return InferenceCandidate(
        sql_type=sql_type,
        confidence_pct=confidence_pct,
        matched_value_count=matched_count,
    )
