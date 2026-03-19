import argparse
import json
from datetime import datetime
from pathlib import Path

from src.db_connection import get_connection
from src.project_paths import CONFIG_DIR, LOGS_DIR


DEDUP_RUNS_DIR = LOGS_DIR / "zen_dedup_runs"


def load_dedup_config() -> dict:
    config_path = CONFIG_DIR / "zen_dupout_keys.json"
    with open(config_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def build_partition_expressions(
    key_columns: list[str], binary_collation_columns: dict[str, str]
) -> list[str]:
    expressions = []
    for column in key_columns:
        collation = binary_collation_columns.get(column)
        if collation:
            expressions.append(f"[{column}] COLLATE {collation}")
        else:
            expressions.append(f"[{column}]")
    return expressions


def build_duplicate_count_sql(
    table_name: str, key_columns: list[str], binary_collation_columns: dict[str, str]
) -> str:
    partition_by = ", ".join(build_partition_expressions(key_columns, binary_collation_columns))
    return f"""
WITH ranked AS (
    SELECT
        [AutoId],
        ROW_NUMBER() OVER (
            PARTITION BY {partition_by}
            ORDER BY [AutoId] DESC
        ) AS rn
    FROM {table_name}
)
SELECT COUNT(*) AS duplicate_row_count
FROM ranked
WHERE rn > 1;
""".strip()


def build_delete_sql(
    table_name: str, key_columns: list[str], binary_collation_columns: dict[str, str]
) -> str:
    partition_by = ", ".join(build_partition_expressions(key_columns, binary_collation_columns))
    return f"""
;WITH ranked AS (
    SELECT
        [AutoId],
        ROW_NUMBER() OVER (
            PARTITION BY {partition_by}
            ORDER BY [AutoId] DESC
        ) AS rn
    FROM {table_name}
)
DELETE FROM ranked
WHERE rn > 1;
""".strip()


def run_dedup(
    apply_changes: bool, include_hitl_required: bool, table_filters: list[str] | None
) -> dict:
    config = load_dedup_config()
    global_rules = config.get("_global_rules", {})
    default_binary_columns = global_rules.get("binary_collation_key_columns", {})

    requested_tables = set(table_filters or [])
    results = []

    with get_connection(autocommit=False) as conn:
        cursor = conn.cursor()

        for key, spec in config.items():
            if key.startswith("_"):
                continue

            table_name = spec["table_name"]
            simple_name = table_name.split(".", 1)[1]
            if requested_tables and table_name not in requested_tables and simple_name not in requested_tables:
                continue

            hitl_required = spec.get("delete_phase") == "HITL_REQUIRED"
            if hitl_required and not include_hitl_required:
                results.append(
                    {
                        "table_name": table_name,
                        "status": "skipped_hitl_required",
                        "duplicate_row_count": None,
                        "deleted_row_count": 0,
                    }
                )
                continue

            binary_columns = dict(default_binary_columns)
            binary_columns.update(spec.get("binary_collation_key_columns", {}))
            key_columns = spec["confirmed_key_columns"]

            count_sql = build_duplicate_count_sql(table_name, key_columns, binary_columns)
            cursor.execute(count_sql)
            duplicate_row_count = int(cursor.fetchone()[0] or 0)

            deleted_row_count = 0
            status = "dry_run"

            if apply_changes and duplicate_row_count > 0:
                delete_sql = build_delete_sql(table_name, key_columns, binary_columns)
                cursor.execute(delete_sql)
                deleted_row_count = max(cursor.rowcount, 0)
                status = "deleted"
            elif apply_changes:
                status = "no_duplicates"

            results.append(
                {
                    "table_name": table_name,
                    "status": status,
                    "duplicate_row_count": duplicate_row_count,
                    "deleted_row_count": deleted_row_count,
                }
            )

        if apply_changes:
            conn.commit()

    payload = {
        "run_timestamp": datetime.now().isoformat(timespec="seconds"),
        "mode": "apply" if apply_changes else "dry_run",
        "include_hitl_required": include_hitl_required,
        "results": results,
    }
    write_run_report(payload)
    return payload


def write_run_report(payload: dict) -> Path:
    DEDUP_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = DEDUP_RUNS_DIR / f"zen_dedup_{timestamp}.json"
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Dry-run or apply duplicate cleanup for zen tables using confirmed HITL keys."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually delete duplicate rows. Without this flag, the command only reports counts.",
    )
    parser.add_argument(
        "--include-hitl-required",
        action="store_true",
        help="Allow processing tables marked HITL_REQUIRED in the dedupe config.",
    )
    parser.add_argument(
        "--table",
        action="append",
        help="Optional table filter, e.g. zen.Apcompany or Apcompany. Can be supplied multiple times.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = run_dedup(
        apply_changes=args.apply,
        include_hitl_required=args.include_hitl_required,
        table_filters=args.table,
    )
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
