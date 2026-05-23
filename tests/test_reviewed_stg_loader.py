from src.reviewed_stg_loader import (
    build_insert_stg_sql,
    build_reviewed_output_columns,
)


def test_build_reviewed_output_columns_drops_unnamed_and_source_rename_columns() -> None:
    output_columns = build_reviewed_output_columns(
        hrm_columns=[
            "Amount_LC",
            "Amount_in_LC",
            "Column_031",
            "SourceVariant",
            "AutoId",
        ],
        drop_columns={"Column_031"},
        rename_pairs={"Amount_LC": "Amount_in_LC"},
    )

    assert output_columns == ["Amount_in_LC", "SourceVariant"]


def test_build_insert_stg_sql_coalesces_into_candidate_column() -> None:
    sql = build_insert_stg_sql(
        stg_table="stg.BSIK",
        hrm_table="hrm.BSIK",
        output_columns=["Amount_in_LC", "SourceVariant"],
        rename_pairs={"Amount_LC": "Amount_in_LC"},
    )

    assert (
        "COALESCE(NULLIF(LTRIM(RTRIM([Amount_in_LC])), ''), "
        "NULLIF(LTRIM(RTRIM([Amount_LC])), '')) AS [Amount_in_LC]"
    ) in sql
    assert "[SourceVariant] AS [SourceVariant]" in sql
    assert "[Amount_LC]" not in sql.split("INSERT INTO stg.BSIK", maxsplit=1)[1].split(
        "SELECT", maxsplit=1
    )[0]
