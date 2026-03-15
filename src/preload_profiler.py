from pathlib import Path
import csv

def profile_csv_file(profile_config: dict) -> None:
    source_file = Path(profile_config["source_file"])

    if not source_file.exists():
        raise FileNotFoundError(f"Source file not found: {source_file}")
    
    with open(source_file, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=profile_config["delimiter"])
        rows = list(reader)

    if len(rows) < 2:
        raise ValueError("CSV file has no data rows.")
    
    if profile_config["has_header"]:
        actual_columns = rows[0]
        expected_columns = list(profile_config["column_mappings"].keys())

        missing = [col for col in expected_columns if col not in actual_columns]

        if missing:
            raise ValueError(f"Missing expected columns: {missing}")
