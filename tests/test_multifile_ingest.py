import shutil
from pathlib import Path

from src.csv_loader import _build_aggregate_source_file_label as build_raw_label
from src.csv_loader import _get_common_parent as get_raw_common_parent
from src.csv_loader import _resolve_source_files as resolve_raw_source_files
from src.generate_multifile_raw_pipeline_config import build_pipeline_config, extract_entity_name
from src.preload_profiler import _build_aggregate_source_file_label as build_profile_label
from src.preload_profiler import _get_common_parent as get_profile_common_parent
from src.preload_profiler import _merge_column_profiles
from src.preload_profiler import _resolve_source_files as resolve_profile_source_files


def test_resolve_source_files_supports_single_and_multiple_entries() -> None:
    single_path = r"C:\data\entity.csv"
    multi_paths = [r"C:\data\b.csv", r"C:\data\a.csv"]

    assert resolve_raw_source_files({"source_file": single_path}) == [Path(single_path)]
    assert resolve_profile_source_files({"source_file": single_path}) == [Path(single_path)]
    assert resolve_raw_source_files({"source_files": multi_paths}) == [
        Path(r"C:\data\a.csv"),
        Path(r"C:\data\b.csv"),
    ]
    assert resolve_profile_source_files({"source_files": multi_paths}) == [
        Path(r"C:\data\a.csv"),
        Path(r"C:\data\b.csv"),
    ]


def test_common_parent_and_label_use_shared_folder_for_multifile() -> None:
    source_files = [
        Path(r"C:\data\Mclaren\BatchA\VOUCHER_1.csv"),
        Path(r"C:\data\Mclaren\BatchB\VOUCHER_2.csv"),
    ]

    expected_parent = Path(r"C:\data\Mclaren")
    assert get_raw_common_parent(source_files) == expected_parent
    assert get_profile_common_parent(source_files) == expected_parent
    assert build_raw_label(source_files) == "MULTI_FILE::2 files::C:\\data\\Mclaren"
    assert build_profile_label(source_files) == "MULTI_FILE::2 files::C:\\data\\Mclaren"


def test_merge_column_profiles_accumulates_counts_and_extremes() -> None:
    aggregate_profile = {
        "BUSINESS_UNIT": {
            "ordinal_position": 1,
            "minimum_non_null_value": "BAY10",
            "maximum_non_null_value": "BAY20",
            "max_string_length": 5,
            "blank_row_count": 1,
            "non_null_row_count": 3,
            "nullable_flag": 1,
            "nullability": "NULL",
            "defined_sql_type": "VARCHAR(100)",
        }
    }
    next_profile = {
        "BUSINESS_UNIT": {
            "ordinal_position": 1,
            "minimum_non_null_value": "BAY05",
            "maximum_non_null_value": "BAY30",
            "max_string_length": 7,
            "blank_row_count": 0,
            "non_null_row_count": 2,
            "nullable_flag": 0,
            "nullability": "NOT NULL",
            "defined_sql_type": "VARCHAR(100)",
        }
    }

    _merge_column_profiles(aggregate_profile, next_profile, Path(r"C:\data\VOUCHER.csv"))

    merged = aggregate_profile["BUSINESS_UNIT"]
    assert merged["blank_row_count"] == 1
    assert merged["non_null_row_count"] == 5
    assert merged["minimum_non_null_value"] == "BAY05"
    assert merged["maximum_non_null_value"] == "BAY30"
    assert merged["max_string_length"] == 7


def test_extract_entity_name_uses_prefix_before_date_ranges() -> None:
    assert extract_entity_name("VOUCHER_LINE_01012024_06302024_1.csv") == "VOUCHER_LINE"
    assert extract_entity_name("PAYMENT_TBL_01012022_09302024.csv") == "PAYMENT_TBL"
    assert extract_entity_name("custom_name.csv") == "custom_name"


def test_build_pipeline_config_groups_duplicate_entities_across_folders() -> None:
    inbound_root = Path("tmp") / "test_multifile_ingest"
    if inbound_root.exists():
        shutil.rmtree(inbound_root)
    folder_a = inbound_root / "PCR Audit Data"
    folder_b = inbound_root / "PCR Audit Data 01202025"
    folder_a.mkdir(parents=True)
    folder_b.mkdir(parents=True)

    header = "BUSINESS_UNIT,VOUCHER_ID\nA,1\n"
    (folder_a / "VOUCHER_01012024_09302024.csv").write_text(header, encoding="utf-8")
    (folder_b / "VOUCHER_01012024_09302024.csv").write_text(header, encoding="utf-8")
    (folder_a / "VENDOR_01012022_09302024.csv").write_text(
        "SETID,VENDOR_ID\nSHARE,100\n",
        encoding="utf-8",
    )

    try:
        config = build_pipeline_config(inbound_root)

        assert sorted(config.keys()) == ["VENDOR", "VOUCHER"]
        assert config["VOUCHER"]["source_table"] == "raw.VOUCHER"
        assert len(config["VOUCHER"]["preload_profile"]["source_files"]) == 2
        assert config["VOUCHER"]["preload_profile"]["column_mappings"] == {
            "BUSINESS_UNIT": "BUSINESS_UNIT",
            "VOUCHER_ID": "VOUCHER_ID",
        }
    finally:
        if inbound_root.exists():
            shutil.rmtree(inbound_root)
