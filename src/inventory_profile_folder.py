import argparse
import csv
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inventory and profile CSV files in a folder for onboarding."
    )
    parser.add_argument("folder", help="Folder containing inbound CSV files")
    parser.add_argument(
        "--delimiter",
        default=",",
        help="CSV delimiter to use while profiling. Default is ','.",
    )
    parser.add_argument(
        "--sample-rows",
        type=int,
        default=5,
        help="Number of sample data rows to capture per file. Default is 5.",
    )
    parser.add_argument(
        "--output",
        help="Optional path to write the profiling summary as JSON.",
    )
    args = parser.parse_args()

    folder = Path(args.folder)
    if not folder.exists():
        raise FileNotFoundError(f"Folder not found: {folder}")

    if not folder.is_dir():
        raise ValueError(f"Path is not a folder: {folder}")

    summaries = profile_folder(folder, args.delimiter, args.sample_rows)

    result = {
        "folder": str(folder),
        "file_count": len(summaries),
        "files": summaries,
    }

    output_text = json.dumps(result, indent=2)
    print(output_text)

    if args.output:
        output_path = Path(args.output)
        output_path.write_text(output_text, encoding="utf-8")


def profile_folder(folder: Path, delimiter: str, sample_rows: int) -> list[dict]:
    summaries = []
    for file_path in sorted(folder.glob("*.csv")):
        summaries.append(profile_csv_file(file_path, delimiter, sample_rows))
    return summaries


def profile_csv_file(file_path: Path, delimiter: str, sample_rows: int) -> dict:
    stat = file_path.stat()
    summary = {
        "file_name": file_path.name,
        "full_path": str(file_path),
        "size_bytes": stat.st_size,
        "last_modified": stat.st_mtime,
        "is_empty": stat.st_size == 0,
        "delimiter": delimiter,
        "has_header": True,
        "column_count": 0,
        "columns": [],
        "data_row_count": 0,
        "malformed_row_count": 0,
        "blank_row_count": 0,
        "sample_rows": [],
    }

    if stat.st_size == 0:
        summary["status"] = "empty_file"
        return summary

    with open(file_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=delimiter)

        try:
            header = next(reader)
        except StopIteration:
            summary["status"] = "empty_file"
            return summary

        columns = [column.strip() for column in header]
        expected_column_count = len(columns)

        summary["columns"] = columns
        summary["column_count"] = expected_column_count

        for row in reader:
            if not any((value or "").strip() for value in row):
                summary["blank_row_count"] += 1
                continue

            if len(row) != expected_column_count:
                summary["malformed_row_count"] += 1
                continue

            summary["data_row_count"] += 1

            if len(summary["sample_rows"]) < sample_rows:
                summary["sample_rows"].append(row)

    if summary["malformed_row_count"] > 0:
        summary["status"] = "warning"
    else:
        summary["status"] = "ok"

    return summary


if __name__ == "__main__":
    main()
