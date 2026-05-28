from src.duplicate_key_evaluator import (
    build_duplicate_sample_sql,
    build_duplicate_stats_sql,
    build_header_like_condition,
    build_incomplete_key_condition,
)


def test_build_incomplete_key_condition_treats_blank_strings_as_missing() -> None:
    condition = build_incomplete_key_condition(["CoCd", "DocumentNo"])

    assert "NULLIF(LTRIM(RTRIM(CAST([CoCd] AS VARCHAR(4000)))), '') IS NULL" in condition
    assert "NULLIF(LTRIM(RTRIM(CAST([DocumentNo] AS VARCHAR(4000)))), '') IS NULL" in condition


def test_build_header_like_condition_normalizes_column_names() -> None:
    condition = build_header_like_condition(["Pur_Doc"])

    assert "= 'purdoc'" in condition
    assert "REPLACE(REPLACE(REPLACE(REPLACE(CAST([Pur_Doc] AS VARCHAR(4000))" in condition


def test_build_duplicate_stats_sql_excludes_incomplete_and_header_like_keys() -> None:
    sql = build_duplicate_stats_sql("stg.EKKO", ["Pur_Doc"])

    assert "FROM stg.EKKO" in sql
    assert "NOT (NULLIF" in sql
    assert "NOT (LOWER" in sql
    assert "HAVING COUNT(*) > 1" in sql
    assert "duplicate_excess_row_count" in sql


def test_build_duplicate_sample_sql_orders_largest_groups_first() -> None:
    sql = build_duplicate_sample_sql("stg.PAYR", ["CoCd", "Payment"], limit=10)

    assert "SELECT TOP (10)" in sql
    assert "GROUP BY [CoCd], [Payment]" in sql
    assert "ORDER BY COUNT(*) DESC, MIN([AutoId])" in sql
