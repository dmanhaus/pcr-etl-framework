import argparse
import csv
import json
import re
from datetime import datetime
from pathlib import Path

from src.db_connection import get_connection
from src.project_paths import LOGS_DIR

DEFAULT_SAMPLE_GROUP_LIMIT = 25
REVIEW_DIR = LOGS_DIR / "duplicate_review"


def load_duplicate_config(config_path: Path) -> dict:
    with config_path.open(encoding="utf-8") as file:
        return json.load(file)


def build_incomplete_key_condition(key_columns: list[str]) -> str:
    return " OR ".join(
        f"NULLIF(LTRIM(RTRIM(CAST([{column}] AS VARCHAR(4000)))), '') IS NULL"
        for column in key_columns
    )


def build_header_like_condition(key_columns: list[str]) -> str:
    return " OR ".join(
        (
            "LOWER(REPLACE(REPLACE(REPLACE(REPLACE("
            f"CAST([{column}] AS VARCHAR(4000)), '.', ''), '_', ''), ' ', ''), CHAR(9), '')) "
            f"= '{_normalize_header_token(column)}'"
        )
        for column in key_columns
    )


def build_duplicate_stats_sql(
    table_name: str,
    key_columns: list[str],
    exclude_incomplete_keys: bool = True,
    exclude_header_like_keys: bool = True,
) -> str:
    where_clause = build_evaluation_where_clause(
        key_columns=key_columns,
        exclude_incomplete_keys=exclude_incomplete_keys,
        exclude_header_like_keys=exclude_header_like_keys,
    )
    key_list = ", ".join(f"[{column}]" for column in key_columns)
    return f"""
WITH grouped AS (
    SELECT
        {key_list},
        COUNT(*) AS row_count
    FROM {table_name}
    {where_clause}
    GROUP BY {key_list}
    HAVING COUNT(*) > 1
)
SELECT
    COUNT(*) AS duplicate_group_count,
    COALESCE(SUM(row_count), 0) AS rows_in_duplicate_groups,
    COALESCE(SUM(row_count - 1), 0) AS duplicate_excess_row_count,
    COALESCE(MAX(row_count), 0) AS max_group_size
FROM grouped;
""".strip()


def build_duplicate_sample_sql(
    table_name: str,
    key_columns: list[str],
    limit: int = DEFAULT_SAMPLE_GROUP_LIMIT,
    exclude_incomplete_keys: bool = True,
    exclude_header_like_keys: bool = True,
) -> str:
    where_clause = build_evaluation_where_clause(
        key_columns=key_columns,
        exclude_incomplete_keys=exclude_incomplete_keys,
        exclude_header_like_keys=exclude_header_like_keys,
    )
    key_list = ", ".join(f"[{column}]" for column in key_columns)
    return f"""
SELECT TOP ({int(limit)})
    {key_list},
    COUNT(*) AS row_count,
    MIN([AutoId]) AS min_auto_id,
    MAX([AutoId]) AS max_auto_id
FROM {table_name}
{where_clause}
GROUP BY {key_list}
HAVING COUNT(*) > 1
ORDER BY COUNT(*) DESC, MIN([AutoId]);
""".strip()


def build_evaluation_where_clause(
    key_columns: list[str],
    exclude_incomplete_keys: bool,
    exclude_header_like_keys: bool,
) -> str:
    filters = []
    if exclude_incomplete_keys:
        filters.append(f"NOT ({build_incomplete_key_condition(key_columns)})")
    if exclude_header_like_keys:
        filters.append(f"NOT ({build_header_like_condition(key_columns)})")
    if not filters:
        return ""
    return "WHERE " + "\n      AND ".join(filters)


def evaluate_duplicate_config(config_path: Path, sample_group_limit: int) -> dict[str, object]:
    config = load_duplicate_config(config_path)
    client_name = config.get("client_name") or "unknown_client"
    evaluations = config.get("evaluations", [])
    if not evaluations:
        raise ValueError(f"No duplicate evaluations found in {config_path}.")

    with get_connection() as conn:
        cursor = conn.cursor()
        results = []
        sample_rows = []
        for evaluation in evaluations:
            result, samples = evaluate_table(
                cursor=cursor,
                evaluation=evaluation,
                sample_group_limit=sample_group_limit,
            )
            results.append(result)
            sample_rows.extend(samples)

    payload = {
        "client_name": client_name,
        "run_timestamp": datetime.now().isoformat(timespec="seconds"),
        "config_path": str(config_path),
        "results": results,
    }
    output_paths = write_review_outputs(client_name, payload, sample_rows)
    payload["outputs"] = {key: str(value) for key, value in output_paths.items()}
    return payload


def evaluate_table(cursor, evaluation: dict, sample_group_limit: int) -> tuple[dict, list[dict]]:
    table_name = evaluation["table_name"]
    key_columns = list(evaluation["key_columns"])
    exclude_incomplete = bool(evaluation.get("exclude_incomplete_keys", True))
    exclude_header_like = bool(evaluation.get("exclude_header_like_keys", True))
    label = evaluation.get("label") or table_name

    _validate_table_has_columns(cursor, table_name, [*key_columns, "AutoId"])

    total_row_count = _fetch_scalar(cursor, f"SELECT COUNT(*) FROM {table_name};")
    incomplete_condition = build_incomplete_key_condition(key_columns)
    header_like_condition = build_header_like_condition(key_columns)
    incomplete_key_row_count = _fetch_scalar(
        cursor,
        f"SELECT COUNT(*) FROM {table_name} WHERE {incomplete_condition};",
    )
    header_like_key_row_count = _fetch_scalar(
        cursor,
        f"SELECT COUNT(*) FROM {table_name} WHERE {header_like_condition};",
    )
    evaluated_where_clause = build_evaluation_where_clause(
        key_columns=key_columns,
        exclude_incomplete_keys=exclude_incomplete,
        exclude_header_like_keys=exclude_header_like,
    )
    evaluated_row_count = _fetch_scalar(
        cursor,
        f"SELECT COUNT(*) FROM {table_name} {evaluated_where_clause};",
    )

    cursor.execute(
        build_duplicate_stats_sql(
            table_name=table_name,
            key_columns=key_columns,
            exclude_incomplete_keys=exclude_incomplete,
            exclude_header_like_keys=exclude_header_like,
        )
    )
    stats = cursor.fetchone()
    duplicate_group_count = int(stats[0] or 0)
    rows_in_duplicate_groups = int(stats[1] or 0)
    duplicate_excess_row_count = int(stats[2] or 0)
    max_group_size = int(stats[3] or 0)

    cursor.execute(
        build_duplicate_sample_sql(
            table_name=table_name,
            key_columns=key_columns,
            limit=sample_group_limit,
            exclude_incomplete_keys=exclude_incomplete,
            exclude_header_like_keys=exclude_header_like,
        )
    )
    samples = []
    for row in cursor.fetchall():
        key_values = {
            key_columns[index]: row[index]
            for index in range(len(key_columns))
        }
        samples.append(
            {
                "label": label,
                "table_name": table_name,
                "key_columns": "|".join(key_columns),
                "key_values": json.dumps(key_values, default=str, ensure_ascii=False),
                "row_count": int(row[len(key_columns)] or 0),
                "min_auto_id": int(row[len(key_columns) + 1] or 0),
                "max_auto_id": int(row[len(key_columns) + 2] or 0),
            }
        )

    result = {
        "label": label,
        "table_name": table_name,
        "key_columns": key_columns,
        "total_row_count": total_row_count,
        "evaluated_row_count": evaluated_row_count,
        "incomplete_key_row_count": incomplete_key_row_count,
        "header_like_key_row_count": header_like_key_row_count,
        "duplicate_group_count": duplicate_group_count,
        "rows_in_duplicate_groups": rows_in_duplicate_groups,
        "duplicate_excess_row_count": duplicate_excess_row_count,
        "max_group_size": max_group_size,
        "delete_ready": False,
        "review_status": _review_status(
            duplicate_group_count=duplicate_group_count,
            incomplete_key_row_count=incomplete_key_row_count,
            header_like_key_row_count=header_like_key_row_count,
        ),
        "notes": evaluation.get("notes", ""),
    }
    return result, samples


def write_review_outputs(
    client_name: str,
    payload: dict[str, object],
    sample_rows: list[dict],
) -> dict[str, Path]:
    output_dir = REVIEW_DIR / client_name
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    summary_path = output_dir / f"duplicate_key_review_{timestamp}.csv"
    samples_path = output_dir / f"duplicate_key_review_samples_{timestamp}.csv"
    json_path = output_dir / f"duplicate_key_review_{timestamp}.json"

    summary_fields = [
        "label",
        "table_name",
        "key_columns",
        "total_row_count",
        "evaluated_row_count",
        "incomplete_key_row_count",
        "header_like_key_row_count",
        "duplicate_group_count",
        "rows_in_duplicate_groups",
        "duplicate_excess_row_count",
        "max_group_size",
        "delete_ready",
        "review_status",
        "notes",
    ]
    with summary_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=summary_fields)
        writer.writeheader()
        for result in payload["results"]:
            row = dict(result)
            row["key_columns"] = "|".join(row["key_columns"])
            writer.writerow({field: row.get(field, "") for field in summary_fields})

    sample_fields = [
        "label",
        "table_name",
        "key_columns",
        "key_values",
        "row_count",
        "min_auto_id",
        "max_auto_id",
    ]
    with samples_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=sample_fields)
        writer.writeheader()
        writer.writerows(sample_rows)

    with json_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, default=str)

    return {"summary_csv": summary_path, "samples_csv": samples_path, "json": json_path}


def _fetch_scalar(cursor, sql: str) -> int:
    cursor.execute(sql)
    row = cursor.fetchone()
    return int(row[0] or 0) if row else 0


def _validate_table_has_columns(cursor, table_name: str, columns: list[str]) -> None:
    schema_name, object_name = table_name.split(".", maxsplit=1)
    cursor.execute(
        """
SELECT COLUMN_NAME
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = ?
  AND TABLE_NAME = ?;
""",
        schema_name,
        object_name,
    )
    existing_columns = {row[0] for row in cursor.fetchall()}
    missing_columns = [column for column in columns if column not in existing_columns]
    if missing_columns:
        raise ValueError(f"{table_name} is missing duplicate evaluation columns: {missing_columns}")


def _review_status(
    duplicate_group_count: int,
    incomplete_key_row_count: int,
    header_like_key_row_count: int,
) -> str:
    if header_like_key_row_count:
        return "DATA_QUALITY_REVIEW_REQUIRED"
    if duplicate_group_count:
        return "DUPLICATE_REVIEW_REQUIRED"
    if incomplete_key_row_count:
        return "NO_DUPLICATES_WITH_INCOMPLETE_KEYS"
    return "NO_DUPLICATES_OBSERVED"


def _normalize_header_token(column_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", column_name.lower())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate duplicate-key candidates without deleting rows."
    )
    parser.add_argument("--config", required=True, help="Duplicate candidate config JSON.")
    parser.add_argument(
        "--sample-group-limit",
        type=int,
        default=DEFAULT_SAMPLE_GROUP_LIMIT,
        help="Maximum duplicate groups to write to the sample CSV per table.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = evaluate_duplicate_config(
        config_path=Path(args.config),
        sample_group_limit=args.sample_group_limit,
    )
    print(json.dumps(payload, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
