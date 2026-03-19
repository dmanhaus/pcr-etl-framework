from src.zen_deduper import build_delete_sql, build_duplicate_count_sql


def test_build_duplicate_count_sql_uses_binary_collation_for_invoice():
    sql = build_duplicate_count_sql(
        "zen.Apinvoice",
        ["COMPANY", "INVOICE", "SUFFIX"],
        {"INVOICE": "Latin1_General_100_BIN2"},
    )

    assert "[INVOICE] COLLATE Latin1_General_100_BIN2" in sql
    assert "ROW_NUMBER() OVER" in sql


def test_build_delete_sql_orders_by_autoid_desc_for_latest_winner():
    sql = build_delete_sql(
        "zen.Apcompany",
        ["COMPANY", "DEFAULT-REF"],
        {},
    )

    assert "ORDER BY [AutoId] DESC" in sql
    assert "DELETE FROM ranked" in sql
