import argparse
import csv
import json
import re
from pathlib import Path

ENTITY_PATTERN = re.compile(
    r"^(?P<entity>.+?)_(?P<from>\d{8})_(?P<to>\d{8})(?:_(?P<part>\d+))?\.csv$",
    re.IGNORECASE,
)
ENCODING_CANDIDATES = ["utf-8-sig", "utf-8", "cp1252", "latin-1"]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate raw-only multi-file pipeline config from a folder tree of CSV extracts."
    )
    parser.add_argument("folder", help="Root folder containing inbound CSV files")
    parser.add_argument(
        "--output",
        required=True,
        help="Path to write the generated pipeline config JSON.",
    )
    args = parser.parse_args()

    folder = Path(args.folder)
    if not folder.exists():
        raise FileNotFoundError(f"Folder not found: {folder}")

    config = build_pipeline_config(folder)
    output_path = Path(args.output)
    output_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    print(json.dumps({"output_path": str(output_path), "pipeline_count": len(config)}, indent=2))


def build_pipeline_config(folder: Path) -> dict[str, dict]:
    csv_files = sorted(folder.rglob("*.csv"))
    grouped_files: dict[str, list[Path]] = {}

    for file_path in csv_files:
        entity_name = extract_entity_name(file_path.name)
        grouped_files.setdefault(entity_name, []).append(file_path)

    config: dict[str, dict] = {}
    for entity_name, files in sorted(grouped_files.items()):
        sample_file = sorted(files)[0]
        encoding = detect_encoding(sample_file)
        columns = read_header_columns(sample_file, encoding, ",")
        config[entity_name] = {
            "source_table": f"raw.{entity_name}",
            "preload_profile": {
                "source_files": [str(path) for path in sorted(files)],
                "column_mappings": {column: column for column in columns},
                "max_malformed_rows": 0,
                "has_header": True,
                "delimiter": ",",
            },
        }

    return config


def extract_entity_name(file_name: str) -> str:
    match = ENTITY_PATTERN.match(file_name)
    if not match:
        return Path(file_name).stem
    return match.group("entity")


def read_header_columns(file_path: Path, encoding: str, delimiter: str) -> list[str]:
    with open(file_path, newline="", encoding=encoding) as f:
        reader = csv.reader(f, delimiter=delimiter)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValueError(f"Sample CSV file is empty: {file_path}") from exc

    columns = [column.strip() for column in header]
    if not columns:
        raise ValueError(f"Sample CSV file has no usable header columns: {file_path}")
    return columns


def detect_encoding(file_path: Path, sample_bytes: int = 16384) -> str:
    raw_sample = file_path.read_bytes()[:sample_bytes]
    if raw_sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"

    for encoding in ENCODING_CANDIDATES:
        try:
            raw_sample.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue

    return "latin-1"


if __name__ == "__main__":
    main()
