import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from src.audit_logger import insert_load_execution_log
from src.db_connection import get_connection
from src.stg_loader import STAGING_IDENTITY_COLUMN

METADATA_COLUMNS = {"SourceVariant", "SourceTable", "LoadDate", "SFileName"}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build reviewed stg tables from hrm tables using anomaly review decisions."
    )
    parser.add_argument(
        "--review-csv",
        required=True,
        help="harmonization_anomaly_review CSV with accepted decisions.",
    )
    parser.add_argument(
        "--entity",
        action="append",
        help="Entity to load. Repeatable. Default: all entities in the review CSV/hrm schema.",
    )
    parser.add_argument(
        "--drop-hrm",
        action="store_true",
        help="Drop hrm tables after stg tables are built successfully.",
    )
    args = parser.parse_args()

    result = load_reviewed_staging_tables(
        review_csv_path=Path(args.review_csv),
        entities=set(args.entity or []),
        drop_hrm=args.drop_hrm,
    )
    print(json.dumps(result, indent=2))


def load_reviewed_staging_tables(
    review_csv_path: Path,
    entities: set[str] | None = None,
    drop_hrm: bool = False,
) -> dict[str, object]:
    review = _load_review(review_csv_path)
    requested_entities = {entity.upper() for entity in entities or set()}
    hrm_entities = _get_hrm_entities()
    if requested_entities:
        hrm_entities = [entity for entity in hrm_entities if entity.upper() in requested_entities]

    results = []
    built_entities = []
    for entity_name in hrm_entities:
        entity_review = review.get(entity_name, _empty_entity_review())
        result = load_reviewed_staging_table(
            entity_name=entity_name,
            entity_review=entity_review,
        )
        results.append(result)
        built_entities.append(entity_name)

    if drop_hrm and built_entities:
        _drop_hrm_tables(built_entities)

    return {
        "table_count": len(results),
        "drop_hrm": drop_hrm,
        "tables": results,
    }


def load_reviewed_staging_table(
    entity_name: str,
    entity_review: dict[str, object],
    run_id: str | None = None,
) -> dict[str, object]:
    hrm_table = f"hrm.{entity_name}"
    stg_table = f"stg.{entity_name}"
    hrm_columns = _get_table_columns(hrm_table)
    if not hrm_columns:
        raise ValueError(f"No columns found for {hrm_table}.")

    output_columns = build_reviewed_output_columns(
        hrm_columns=hrm_columns,
        drop_columns=set(entity_review["drop_columns"]),
        rename_pairs=dict(entity_review["rename_pairs"]),
    )
    create_sql = build_create_stg_sql(stg_table, output_columns)
    insert_sql = build_insert_stg_sql(
        stg_table=stg_table,
        hrm_table=hrm_table,
        output_columns=output_columns,
        rename_pairs=dict(entity_review["rename_pairs"]),
    )

    started_at = datetime.now()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        _ensure_schema_exists(cursor, "stg")
        cursor.execute(create_sql)
        cursor.execute(insert_sql)
        conn.commit()
        row_count = _get_table_row_count(cursor, stg_table)
        finished_at = datetime.now()
        insert_load_execution_log(
            run_id=run_id,
            pipeline_name=entity_name,
            table_name=stg_table,
            source_file=hrm_table,
            load_method="HRM_REVIEW_TO_STG",
            load_status="SUCCESS",
            chunk_row_count=row_count,
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=int((finished_at - started_at).total_seconds() * 1000),
            detail_message=(
                f"Built {stg_table} from {hrm_table}; "
                f"dropped {len(entity_review['drop_columns'])} columns; "
                f"coalesced {len(entity_review['rename_pairs'])} rename pairs."
            ),
        )
        return {
            "entity_name": entity_name,
            "source_table": hrm_table,
            "staging_table": stg_table,
            "row_count": row_count,
            "column_count": len(output_columns) + 1,
            "dropped_columns": sorted(entity_review["drop_columns"]),
            "coalesced_pairs": dict(entity_review["rename_pairs"]),
        }
    except Exception as exc:
        conn.rollback()
        finished_at = datetime.now()
        insert_load_execution_log(
            run_id=run_id,
            pipeline_name=entity_name,
            table_name=stg_table,
            source_file=hrm_table,
            load_method="HRM_REVIEW_TO_STG",
            load_status="FAILED",
            chunk_row_count=0,
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=int((finished_at - started_at).total_seconds() * 1000),
            detail_message=str(exc),
        )
        raise
    finally:
        conn.close()


def build_reviewed_output_columns(
    hrm_columns: list[str],
    drop_columns: set[str],
    rename_pairs: dict[str, str],
) -> list[str]:
    output_columns = []
    seen = set()
    source_rename_columns = set(rename_pairs)
    for column_name in hrm_columns:
        if column_name == STAGING_IDENTITY_COLUMN:
            continue
        if column_name in drop_columns:
            continue
        if column_name in source_rename_columns:
            continue
        if column_name in seen:
            continue
        seen.add(column_name)
        output_columns.append(column_name)
    return output_columns


def build_create_stg_sql(stg_table: str, output_columns: list[str]) -> str:
    schema_name, object_name = stg_table.split(".", maxsplit=1)
    definitions = []
    for column_name in output_columns:
        if column_name == "LoadDate":
            definitions.append(f"    [{column_name}] DATETIME NOT NULL")
        elif column_name in METADATA_COLUMNS:
            definitions.append(f"    [{column_name}] VARCHAR(4000) NOT NULL")
        else:
            definitions.append(f"    [{column_name}] VARCHAR(4000) NULL")
    definitions.append(f"    [{STAGING_IDENTITY_COLUMN}] INT IDENTITY(1,1) NOT NULL")
    definition_sql = ",\n".join(definitions)
    return f"""
IF OBJECT_ID('{schema_name}.{object_name}', 'U') IS NOT NULL
    DROP TABLE {schema_name}.{object_name};

CREATE TABLE {schema_name}.{object_name} (
{definition_sql}
);
"""


def build_insert_stg_sql(
    stg_table: str,
    hrm_table: str,
    output_columns: list[str],
    rename_pairs: dict[str, str],
) -> str:
    source_by_target: dict[str, list[str]] = defaultdict(list)
    for source_column, target_column in rename_pairs.items():
        source_by_target[target_column].append(source_column)

    select_expressions = []
    for column_name in output_columns:
        coalesce_sources = [column_name, *source_by_target.get(column_name, [])]
        existing_sources = [
            source_column
            for source_column in coalesce_sources
            if source_column in output_columns or source_column in rename_pairs
        ]
        if len(existing_sources) > 1 and column_name not in METADATA_COLUMNS:
            expression = "COALESCE(" + ", ".join(
                f"NULLIF(LTRIM(RTRIM([{source_column}])), '')"
                for source_column in existing_sources
            ) + f") AS [{column_name}]"
        else:
            expression = f"[{column_name}] AS [{column_name}]"
        select_expressions.append(f"    {expression}")
    select_sql = ",\n".join(select_expressions)

    return f"""
INSERT INTO {stg_table} ({", ".join(f"[{column}]" for column in output_columns)})
SELECT
{select_sql}
FROM {hrm_table};
"""


def _load_review(review_csv_path: Path) -> dict[str, dict[str, object]]:
    review_by_entity: dict[str, dict[str, object]] = defaultdict(_empty_entity_review)
    with review_csv_path.open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            entity_name = row["entity_name"].upper()
            if row["anomaly_type"] == "unnamed_source_column_with_values":
                review_by_entity[entity_name]["drop_columns"].add(row["hrm_column_name"])
            elif row["anomaly_type"] == "possible_rename_pair":
                review_by_entity[entity_name]["rename_pairs"][
                    row["hrm_column_name"]
                ] = row["candidate_column_name"]
    return dict(review_by_entity)


def _empty_entity_review() -> dict[str, object]:
    return {
        "drop_columns": set(),
        "rename_pairs": {},
    }


def _get_hrm_entities() -> list[str]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT TABLE_NAME
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA = 'hrm'
              AND TABLE_TYPE = 'BASE TABLE'
            ORDER BY TABLE_NAME
            """
        )
        return [str(row[0]) for row in cursor.fetchall()]
    finally:
        conn.close()


def _get_table_columns(table_name: str) -> list[str]:
    schema_name, object_name = table_name.split(".", maxsplit=1)
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT COLUMN_NAME
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = ?
              AND TABLE_NAME = ?
            ORDER BY ORDINAL_POSITION
            """,
            schema_name,
            object_name,
        )
        return [str(row[0]) for row in cursor.fetchall()]
    finally:
        conn.close()


def _ensure_schema_exists(cursor, schema_name: str) -> None:
    cursor.execute(
        """
        SELECT 1
        FROM sys.schemas
        WHERE name = ?
        """,
        schema_name,
    )
    if cursor.fetchone() is None:
        cursor.execute(f"EXEC('CREATE SCHEMA [{schema_name}]')")


def _get_table_row_count(cursor, table_name: str) -> int:
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    row = cursor.fetchone()
    return int(row[0]) if row else 0


def _drop_hrm_tables(entity_names: list[str]) -> None:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        for entity_name in sorted(entity_names):
            cursor.execute(
                f"IF OBJECT_ID('hrm.{entity_name}', 'U') IS NOT NULL DROP TABLE hrm.[{entity_name}];"
            )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
